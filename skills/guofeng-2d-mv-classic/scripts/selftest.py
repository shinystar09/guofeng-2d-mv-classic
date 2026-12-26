"""Exercise the supplied edit, actual H.264, optional audio and pixel rotation."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
from classic import Camera, output, render
from qa import verify
from timeline import Edit, current, rectangles, sample

DEMO = Path(__file__).resolve().parents[1] / "assets" / "demo" / "edit.json"


class Tests(unittest.TestCase):
    def test_cells(self):
        self.assertEqual(rectangles((1672, 941), [2, 2])[-1], (836, 470, 1672, 941))
        self.assertEqual(rectangles((100, 55), [2, 1], 2, 1)[-1], (52, 1, 99, 54))
        with self.assertRaises(ValueError):
            rectangles((12, 12), [4, 4], 0, 3)

    def test_exposure_and_clock(self):
        e = Edit(DEMO)
        vals = []
        for frame in [48, 49, 81, 82, 127, 128, 179, 180]:
            shot, at = e.at(frame)
            vals.append(current(shot["cels"], at))
        self.assertEqual(
            vals, ["face#0", "face#1", "face#1", "face#2", "face#2", "face#3", "face#3", "river"]
        )
        self.assertEqual(len(e.sheet().splitlines()), e.total + 1)
        self.assertIn("00:00:00,200", e.srt())
        self.assertEqual(sample([[0, 1, 2], [5, 6, 7]], 5), [6, 7])
        with self.assertRaises(ValueError):
            e.at(e.total)
        with self.assertRaises(ValueError):
            output(e.path, e)

    def test_rotation_and_independent_seek(self):
        e = Edit(DEMO, "draft")
        normal = Camera(e)
        im = np.asarray(normal.frame(201))
        normal.frame(49)
        np.testing.assert_array_equal(im, np.asarray(normal.frame(201)))
        e.size = e.size[::-1]
        e.turn = True
        np.testing.assert_array_equal(np.rot90(im, -1), np.asarray(Camera(e).frame(201)))

    def test_bad_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.json"
            d = json.loads(DEMO.read_text(encoding="utf8"))
            d["art"]["river"]["path"] = str(DEMO)
            p.write_text(json.dumps(d), encoding="utf8")
            with self.assertRaises(ValueError):
                Edit(p)

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            e = Edit(DEMO, "draft")
            e.total = 12
            e.size = (320, 180)
            # A non-musical calibration impulse with a short noise tail.
            x = np.zeros(9600, dtype=np.float32)
            x[200:550] = np.random.default_rng(10).normal(0, 0.12, 350)
            sf.write(d / "pulse.wav", x, 48000)
            e.audio = [dict(file=d / "pulse.wav", start=0, stop=e.total)]
            target = d / "test.mp4"
            render(Camera(e), target, False, 18, "veryfast")
            test = verify(e, target)
            self.assertEqual(test["errors"], [])
            self.assertEqual(test["frames"], 12)
            self.assertEqual(test["near_black"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
