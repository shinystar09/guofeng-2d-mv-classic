"""Render classic pose-to-pose animation, camera curves and foreground planes on CPU."""

import argparse
import shutil
import subprocess
import tempfile
from functools import lru_cache
from math import cos, exp, pi, radians, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from timeline import Edit, current, require, sample


def affine(src, out, origin, target, scale, angle):
    """Inverse transform for a local anchor placed at a screen point."""
    a = cos(angle) / scale
    b = sin(angle) / scale
    x, y = target
    u, v = origin
    return src.transform(
        out,
        Image.Transform.AFFINE,
        (a, b, u - a * x - b * y, -b, a, v + b * x - a * y),
        resample=Image.Resampling.BICUBIC,
    )


def plate(src, size, x, y, zoom, degrees):
    """Rotate the output rectangle into source space and keep all corners on the plate."""
    w, h = size
    theta = radians(degrees)
    a, b = abs(cos(theta)), abs(sin(theta))
    dx = (w * a + h * b) / 2
    dy = (h * a + w * b) / 2
    scale = zoom * max(dx * 2 / (src.width - 1), dy * 2 / (src.height - 1))
    x = min(src.width - dx / scale, max(dx / scale, x * src.width))
    y = min(src.height - dy / scale, max(dy / scale, y * src.height))
    return affine(src, size, (x, y), (w / 2, h / 2), scale, theta)


def floating(frame, fps, img, count, kick):
    """A deterministic foreground field measured in seconds. No random state to seek."""
    if not count:
        return
    w, h = img.size
    time = frame / fps
    ink = ImageDraw.Draw(img, "RGBA")
    for i in range(count):
        depth = 0.35 + 0.65 * ((i * 0.75487) % 1)
        x = (i * 0.618034 + 0.08 * sin(time * 1.25 + i * 11.7) + time * 0.067 * depth) % 1
        y = (i * 0.414214 + 0.07 * cos(time * 0.9 - i * 0.49) - time * 0.19 * depth) % 1
        r = max(1.0, h * 0.0035 * depth)
        a = int(240 * depth * (0.65 + 0.35 * sin(time * 4 + i)) * sin(pi * y))
        ink.line(
            (x * w, y * h, x * w + r * (0.96 + kick * 5.0), y * h - 0.7 * r),
            fill=(255, 222, 148, a),
            width=max(1, round(r * 0.64)),
        )


class Camera:
    def __init__(self, edit, clean=False, burn=False):
        self.edit, self.clean = edit, clean
        self.size = edit.size[::-1] if edit.turn else edit.size
        self.page = lru_cache(maxsize=6)(self.page)
        self.cel = lru_cache(maxsize=16)(self.cel)
        self.font = None
        if burn:
            require(
                edit.font and edit.doc.get("captions"), "Burn-in needs captions and a local font"
            )
            self.font = ImageFont.truetype(str(edit.font), max(10, round(min(self.size) * 0.047)))

    def page(self, src):
        with Image.open(src) as im:
            return im.convert("RGBA")

    def cel(self, key, overlay):
        p, box = self.edit.cells[key]
        im = self.page(p).crop(box)
        require(min(im.size) >= 2, f"Cel too small: {key}")
        a = im.getchannel("A").getextrema()
        if not overlay:
            require(a[0] == 255, f"Background {key} needs an opaque plate. Put cutouts in layers.")
        require(a[1] > 0, f"Blank cel {key}")
        return im if overlay else im.convert("RGB")

    def frame(self, n):
        cut, t = self.edit.at(n)
        w, h = self.size
        light = shake = 0.0
        if not self.clean:
            for k, amount, impulse in self.edit.doc.get("hits", []):
                if cut["start"] <= k < cut["stop"]:
                    dt = (n - k) * 60 / self.edit.fps
                    light += amount * exp(-abs(dt) / (2.6 if dt > 0 else 0.93))
                    if dt >= 0:
                        shake += impulse * exp(-dt / 5.7)
        x, y, z, angle = sample(cut["camera"], t, cut.get("curve", "ease"))
        phase = n * 60 / self.edit.fps
        img = plate(
            self.cel(current(cut["cels"], t), False),
            self.size,
            x + 0.013 * shake * sin(1.7 * phase),
            y + 0.023 * shake * sin(1.41 * phase),
            z * (1 + 0.036 * shake),
            angle + 0.71 * shake * cos(phase),
        )
        for obj in cut.get("layers", []):
            if self.clean and obj.get("fx"):
                continue
            x, y, height, angle, opacity = sample(obj["pose"], t, obj.get("curve", "ease"))
            if opacity <= 0:
                continue
            im = self.cel(current(obj["cels"], t), True)
            px, py = obj.get("anchor", [0.5, 0.5])
            lay = affine(
                im,
                self.size,
                (px * im.width, py * im.height),
                (w * x, h * y),
                h * height / im.height,
                radians(angle),
            )
            mask = lay.getchannel("A")
            if opacity < 1:
                mask = mask.point(lambda p, strength=opacity: round(p * strength))
            img.paste(lay, (0, 0), mask)
        if not self.clean:
            floating(n, self.edit.fps, img, cut.get("motes", 0), shake)
            if light > 0.0005:
                ImageDraw.Draw(img, "RGBA").rectangle(
                    (0, 0, w, h), (255, 235, 192, round(min(1.0, light) * 255))
                )
        if self.font:
            for start, end, line in self.edit.doc["captions"]:
                if start <= n < end:
                    ink = ImageDraw.Draw(img)
                    pad = max(1, round(self.font.size / 14))
                    box = ink.multiline_textbbox(
                        (0, 0), line, font=self.font, stroke_width=pad, align="center"
                    )
                    require(
                        box[2] - box[0] <= w * 0.9 and box[3] - box[1] <= h * 0.35,
                        "Split this caption into shorter lines",
                    )
                    ink.multiline_text(
                        ((w - box[2] - box[0]) / 2, h * 0.88 - box[3]),
                        line,
                        font=self.font,
                        stroke_width=pad,
                        stroke_fill="#181722",
                        fill="#fff1d8",
                        align="center",
                    )
        return img.transpose(Image.Transpose.ROTATE_270) if self.edit.turn else img


def mix(edit, target):
    """Place WAV/FLAC tracks at exact sample boundaries; reject cues that run off the source."""
    import numpy as np
    import soundfile as sf

    rate = 48000
    tick = lambda f: round(f * rate / edit.fps)
    master = np.zeros((tick(edit.total), 2), dtype="f4")
    for tr in edit.audio:
        a, b = tick(tr["start"]), tick(tr["stop"])
        with sf.SoundFile(tr["file"]) as f:
            require(
                f.samplerate == rate and f.channels in (1, 2),
                "Supply mono or stereo 48 kHz PCM/FLAC",
            )
            f.seek(round(tr.get("in", 0) * rate))
            pcm = f.read(b - a, dtype="float32", always_2d=True)
        require(len(pcm) == b - a, "Audio cue runs beyond source")
        fade = min(round(rate * tr.get("fade", 0)), (b - a) // 2)
        if fade:
            env = np.sin(np.linspace(0, pi / 2, fade))[:, None] ** 2
            pcm[:fade] *= env
            pcm[-fade:] *= env[::-1]
        master[a:b] += pcm * tr.get("gain", 1.0)
    peak = float(np.max(np.abs(master)))
    require(peak > 1e-7 and np.isfinite(peak), "Empty or invalid mix")
    sf.write(target, master * min(1.0, 0.88 / peak), rate, subtype="PCM_24")


def output(path, edit, suffix=None):
    path = Path(path).resolve()
    if suffix:
        require(path.suffix.lower() == suffix, f"Use a {suffix} output")
    require(not path.exists() and path not in edit.inputs, f"Output already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def render(cam, path, mute, crf, preset):
    edit = cam.edit
    encoder = shutil.which("ffmpeg")
    if not encoder:
        from imageio_ffmpeg import get_ffmpeg_exe

        encoder = get_ffmpeg_exe()
    w, h = edit.size
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".cel-") as d:
        tmp = Path(d) / "cut.mp4"
        audio = []
        if edit.audio and not mute:
            wav = Path(d) / "mix.wav"
            mix(edit, wav)
            audio = ["-i", str(wav), "-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
        command = [
            encoder,
            "-v",
            "error",
            "-nostdin",
            "-f",
            "rawvideo",
            "-s:v",
            f"{w}x{h}",
            "-pix_fmt",
            "rgb24",
            "-r",
            str(edit.fps),
            "-i",
            "pipe:0",
            *audio,
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_primaries",
            "bt709",
            "-c:v",
            "libx264",
            "-crf",
            str(crf),
            "-preset",
            preset,
            "-threads",
            "4",
            "-movflags",
            "+faststart",
            str(tmp),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            try:
                for i in range(edit.total):
                    proc.stdin.write(cam.frame(i).tobytes())
            finally:
                proc.stdin.close()
            if proc.wait():
                raise RuntimeError("FFmpeg failed")
        require(not path.exists(), "Destination appeared during render")
        tmp.rename(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edit", type=Path)
    p.add_argument("out", nargs="?", type=Path)
    p.add_argument("--view")
    p.add_argument("--clean", action="store_true", help="Disable motes, hits and fx layers")
    p.add_argument("--mute", action="store_true")
    p.add_argument(
        "--burn", action="store_true", help="Burn the local-font captions into the image"
    )
    p.add_argument("--stills", type=int, nargs="+")
    p.add_argument("--csv", type=Path)
    p.add_argument("--srt", type=Path)
    p.add_argument("--crf", type=int, default=15)
    p.add_argument("--preset", default="medium")
    args = p.parse_args()
    e = Edit(args.edit, args.view)
    require(0 <= args.crf <= 51 and (args.out or not args.stills), "Check output path or CRF")
    print(f"{e.total} frames / {e.fps} fps / {e.name} {e.size} / {len(e.shots)} shots", flush=True)
    if args.out:
        dest = output(args.out, e, None if args.stills else ".mp4")
        cam = Camera(e, args.clean, args.burn)
    if args.csv:
        output(args.csv, e, ".csv").write_text(e.sheet(), encoding="utf-8-sig")
    if args.srt:
        require(e.doc.get("captions"), "No captions in edit")
        output(args.srt, e, ".srt").write_text(e.srt(), encoding="utf-8")
    if not args.out:
        return
    if args.stills:
        require(all(0 <= i < e.total for i in args.stills), "Review frame outside edit")
        dest.mkdir()
        for i in args.stills:
            cam.frame(i).save(dest / f"{i:05}.png")
    else:
        render(cam, dest, args.mute, args.crf, args.preset)
    print(dest.name)


if __name__ == "__main__":
    main()
