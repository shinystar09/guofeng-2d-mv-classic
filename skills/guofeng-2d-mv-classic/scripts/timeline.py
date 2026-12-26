"""Read and validate an exposure sheet. Frames are integers; zero starts the film."""

import csv
import io
import json
import re
from bisect import bisect_right
from math import isfinite
from pathlib import Path

from PIL import Image


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(value, low=0):
    return type(value) is int and value >= low


def number(value):
    return type(value) in (float, int) and isfinite(value)


def local(root, rel):
    require(
        isinstance(rel, str) and rel and not Path(rel).is_absolute(), "Use a relative local path"
    )
    path = (root / rel).resolve()
    require(path.is_relative_to(root) and path.is_file(), f"Missing or external asset {rel}")
    return path


def rectangles(size, grid, gap=0, inset=0):
    """Row-major, round cumulative boundaries once; inset removes bleed per cel."""
    w, h = size
    nx, ny = grid
    require(
        integer(nx, 1) and integer(ny, 1) and integer(gap) and integer(inset),
        "Invalid grid, gap or inset",
    )
    dx = (w - gap * (nx - 1)) / nx
    dy = (h - gap * (ny - 1)) / ny
    require(min(dx, dy) >= 2 * inset + 2, "No drawable area left")
    return [
        (
            round(x * dx) + x * gap + inset,
            round(y * dy) + y * gap + inset,
            round((x + 1) * dx) + x * gap - inset,
            round((y + 1) * dy) + y * gap - inset,
        )
        for y in range(ny)
        for x in range(nx)
    ]


def check_keys(rows, last, width, label):
    last_key = -1
    require(rows and rows[0][0] == 0, f"{label} must start at local frame zero")
    for row in rows:
        require(
            len(row) == width and integer(row[0]) and last_key < row[0] <= last,
            f"Invalid or unordered {label}: {row}",
        )
        last_key = row[0]


def sample(rows, at, curve="ease"):
    """Interpolate camera values only. The exposure level remains discrete."""
    i = bisect_right([p[0] for p in rows], at) - 1
    a = rows[max(i, 0)]
    if i < 0 or i == len(rows) - 1:
        return a[1:]
    b = rows[i + 1]
    u = (at - a[0]) / (b[0] - a[0])
    if curve == "ease":
        u = u * u * (3 - 2 * u)
    elif curve == "land":
        u = 0.72 * (1 - (1 - u) ** 4) + 0.28 * u
    elif curve == "launch":
        u = 0.8 * u**3 + 0.2 * u
    return [x + (y - x) * u for x, y in zip(a[1:], b[1:], strict=True)]


def current(rows, at):
    return rows[bisect_right([v[0] for v in rows], at) - 1][1]


def check_track(track, length, cells, overlay=False):
    check_keys(track["cels"], length - 1, 2, "cels")
    for _, key in track["cels"]:
        require(key in cells, f"Unknown cel {key}")
    param = "pose" if overlay else "camera"
    rows = track[param]
    check_keys(rows, length - 1, 6 if overlay else 5, param)
    for row in rows:
        require(all(map(number, row)) and row[3] > 0, f"Invalid {param} values")
        if overlay:
            require(0 <= row[5] <= 1, "Opacity must be in [0,1]")
        else:
            require(
                row[3] >= 1 and 0 <= row[1] <= 1 and 0 <= row[2] <= 1,
                "Camera needs a normalized center and zoom >= 1",
            )
    if overlay:
        anchor = track.get("anchor", [0.5, 0.5])
        require(len(anchor) == 2 and all(number(k) and 0 <= k <= 1 for k in anchor), "Bad anchor")
    require(track.get("curve", "ease") in ("ease", "linear", "launch", "land"), "Unknown easing")


class Edit:
    def __init__(self, path, view=None):
        self.path = Path(path).resolve()
        self.root = self.path.parent
        self.doc = d = json.loads(self.path.read_text(encoding="utf-8-sig"))
        require(d.get("version") == 1, "Expected version 1")
        self.fps = d["fps"]
        require(integer(self.fps, 1) and self.fps <= 240, "Invalid FPS")
        require(d["views"], "Specify at least one view")
        self.name = view or next(iter(d["views"]))
        require(self.name in d["views"], f"Unknown view {self.name}")
        spec = d["views"][self.name]
        self.size = tuple(spec["size"])
        require(
            len(self.size) == 2 and all(integer(n, 2) and n % 2 == 0 for n in self.size),
            "Use two positive even dimensions",
        )
        self.turn = spec.get("clockwise", False)
        require(type(self.turn) is bool, "clockwise must be boolean")
        self.inputs = {self.path}
        self.cells = {}
        for name, info in d["art"].items():
            require(
                re.fullmatch(r"[\w-]+", name) and info.get("source"),
                f"Missing art ID/source: {name}",
            )
            p = local(self.root, info["path"])
            self.inputs.add(p)
            with Image.open(p) as im:
                w, h = im.size
                if "rects" in info:
                    require("grid" not in info, "Choose rects or grid")
                    boxes = info["rects"]
                else:
                    boxes = rectangles(
                        im.size, info.get("grid", [1, 1]), info.get("gap", 0), info.get("inset", 0)
                    )
                require(boxes, "Empty list of rectangles")
                for i, box in enumerate(boxes):
                    x, y, r, b = box
                    require(
                        all(integer(k) for k in box) and x + 2 <= r <= w and y + 2 <= b <= h,
                        f"Invalid rectangle for {name}#{i}",
                    )
                    self.cells[f"{name}#{i}"] = (p, tuple(box))
                if len(boxes) == 1:
                    self.cells[name] = self.cells[name + "#0"]
        start = 0
        self.shots = []
        labels = set()
        for raw in d["shots"]:
            require(set(raw.get("views", {})) <= d["views"].keys(), "Unknown view override")
            change = raw.get("views", {}).get(self.name, {})
            require(
                set(change) <= {"camera", "cels", "layers", "curve", "motes"},
                "Override changes timing",
            )
            shot = {**raw, **change}
            name = shot["id"]
            require(name and name not in labels and shot.get("action"), "Need unique id and action")
            labels.add(name)
            duration = shot["frames"]
            require(integer(duration, 1), "Need a positive number of frames")
            shot.setdefault("camera", [[0, 0.5, 0.5, 1, 0]])
            check_track(shot, duration, self.cells)
            for layer in shot.get("layers", []):
                check_track(layer, duration, self.cells, True)
            require(
                integer(shot.get("motes", 0)) and shot.get("motes", 0) <= 1000, "Too many particles"
            )
            shot["start"], shot["stop"] = start, start + duration
            start += duration
            self.shots.append(shot)
        require(start > 0, "Empty edit")
        self.total = start
        self.starts = [q["start"] for q in self.shots]
        for k, pulse, shake in d.get("hits", []):
            require(
                integer(k)
                and k < start
                and number(pulse)
                and number(shake)
                and 0 <= pulse <= 1
                and 0 <= shake <= 1,
                "Invalid hit",
            )
        self.audio = []
        for a in d.get("tracks", []):
            src = local(self.root, a["path"])
            self.inputs.add(src)
            require(
                a.get("source")
                and integer(a["start"])
                and integer(a["stop"])
                and a["start"] < a["stop"] <= start,
                "Invalid audio credit or range",
            )
            require(
                number(a.get("in", 0))
                and a.get("in", 0) >= 0
                and number(a.get("gain", 1))
                and 0 <= a.get("gain", 1) <= 8
                and number(a.get("fade", 0))
                and 0 <= a.get("fade", 0) <= (a["stop"] - a["start"]) / self.fps / 2,
                "Audio settings",
            )
            self.audio.append(dict(a, file=src))
        end = 0
        for cue in d.get("captions", []):
            a, b, line = cue
            require(
                integer(a)
                and integer(b)
                and end <= a < b <= start
                and isinstance(line, str)
                and line.strip(),
                "Overlapping or invalid captions",
            )
            end = b
        self.font = local(self.root, d["font"]) if d.get("font") else None
        if self.font:
            self.inputs.add(self.font)

    def at(self, frame):
        require(integer(frame) and frame < self.total, "Review frame outside edit")
        shot = self.shots[bisect_right(self.starts, frame) - 1]
        return shot, frame - shot["start"]

    def sheet(self):
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["frame", "seconds", "shot", "local", "main", "overlays"])
        for f in range(self.total):
            s, t = self.at(f)
            label = str(s["id"])
            if label.startswith(("=", "+", "-", "@")):
                label = "'" + label
            writer.writerow(
                [
                    f,
                    f"{f / self.fps:.6f}",
                    label,
                    t,
                    current(s["cels"], t),
                    "|".join(current(obj["cels"], t) for obj in s.get("layers", [])),
                ]
            )
        return out.getvalue()

    def srt(self):
        def stamp(frame):
            s, ms = divmod(round(frame * 1000 / self.fps), 1000)
            h, s = divmod(s, 3600)
            m, s = divmod(s, 60)
            return f"{h:02}:{m:02}:{s:02},{ms:03}"

        return "".join(
            f"{i}\n{stamp(a)} --> {stamp(b)}\n{line.strip()}\n\n"
            for i, (a, b, line) in enumerate(self.doc.get("captions", []), 1)
        )
