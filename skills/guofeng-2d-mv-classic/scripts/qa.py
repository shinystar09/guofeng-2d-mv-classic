"""Check the decoded edit. Stills and deliberately held exposures may repeat."""

import argparse
import json
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import av
import numpy as np
from timeline import Edit, require


def verify(edit, path, mute=False):
    errors = []
    repeats, dark, timing = [], [], []
    last = None
    total = 0
    with av.open(str(path)) as src:
        video = src.streams.video[0]
        codec = video.codec_context
        if (codec.width, codec.height) != edit.size or video.average_rate != edit.fps:
            errors.append("Unexpected frame rate or size")
        for i, f in enumerate(src.decode(video=0)):
            total += 1
            if f.pts is None or abs(f.pts * f.time_base - Fraction(i, edit.fps)) > Fraction(
                1, 50000
            ):
                timing.append(i)
            y = f.to_ndarray(format="gray")
            if last is not None and np.array_equal(y, last):
                repeats.append(i)
            if int(y[::4, ::4].max()) <= 12:
                dark.append(i)
            last = y
    if total != edit.total or timing:
        errors.append("Frame count or presentation timestamps")
    audio_sec = None
    with av.open(str(path)) as src:
        audio = src.streams.audio
        if bool(audio) != (bool(edit.audio) and not mute):
            errors.append("Unexpected audio stream count")
        if audio:
            stream = audio[0]
            samples = 0
            peak = 0.0
            for f in src.decode(audio=0):
                samples += f.samples
                peak = max(peak, float(np.max(np.abs(f.to_ndarray()))))
            rate = stream.codec_context.sample_rate
            audio_sec = samples / rate
            offset = float((stream.start_time or 0) * stream.time_base)
            if (
                peak < 1e-6
                or abs(offset) > 1 / edit.fps
                or abs(audio_sec - edit.total / edit.fps)
                > max(1 / edit.fps, 1024 / rate) + 0.001
            ):
                errors.append("Silent track or timing mismatch")
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(524288), b""):
            h.update(chunk)
    return dict(
        file=path.name,
        sha256=h.hexdigest(),
        frames=total,
        size=edit.size,
        fps=edit.fps,
        view=edit.name,
        clockwise=edit.turn,
        audio_seconds=audio_sec,
        irregular_pts=timing,
        repeated_luma=repeats,
        near_black=dark,
        errors=errors,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edit")
    p.add_argument("video", type=Path)
    p.add_argument("--view")
    p.add_argument("--mute", action="store_true")
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    r = verify(Edit(a.edit, a.view), a.video, a.mute)
    text = json.dumps(r, ensure_ascii=False, indent=2)
    if a.report:
        require(a.report.suffix.lower() == ".json", "Use a .json report")
        with a.report.open("x", encoding="utf-8") as stream:
            stream.write(text)
    print(text)
    if r["errors"]:
        raise SystemExit(1)
