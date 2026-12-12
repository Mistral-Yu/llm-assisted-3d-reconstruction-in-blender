"""Check the photo research report independently of scene fitting and Blender."""
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS / "appearance"))
from inspect_photos import main, measure


class PhotoResearch(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.out = self.root / "research" / "capture-measurements.md"
        self.photo = self.root / "試料 1.png"
        self.task = self.root / "task.json"
        self.fit = dict(id="front", photo=self.photo.name, camera="cam", role="fit",
                        registration="verified")
        Image.new("L", (8, 8), 64).save(self.photo)

    def run_task(self, *rows):
        self.task.write_text(json.dumps(dict(views=rows)), encoding="utf-8")
        main(["--task", str(self.task), "--out", str(self.out), "--lang", "ja"])

    def test_single_photo_no_pose_no_exif_and_preserve_note(self):
        args = ["--photos", str(self.photo), "--out", str(self.out)]
        main(args)
        text = self.out.read_text(encoding="utf-8")
        self.assertIn("| 試料 1.png | 64 | — | 64.0 | 64.0 | 64.0 | 0.0 |", text)
        self.assertNotIn(str(self.root), text)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(args)
        self.assertEqual(self.out.read_text(encoding="utf-8"), text)

    def test_native_channels_and_mask(self):
        raster = np.array([[[0, 0, 0], [255, 0, 0], [254, 254, 254], [1, 1, 1]]], dtype=np.uint8)
        Image.fromarray(raster).save(self.photo)
        mask = self.root / "mask.png"
        Image.fromarray(np.array([[0, 0, 0, 255]], dtype=np.uint8)).save(mask)
        n, ev, p05, p50, p95, span, dark, white, high, sat = measure(
            dict(id="color", photo=self.photo, exclude=mask))
        self.assertEqual(n, 3)
        self.assertAlmostEqual(p50, 54.213, places=3)
        self.assertEqual((dark, white, high, sat), (1/3, 1/3, 2/3, 1))
        Image.new("L", (4, 1), 255).save(mask)
        with self.assertRaisesRegex(ValueError, "unmasked"):
            measure(dict(id="color", photo=self.photo, exclude=mask))

    def test_report_uses_only_working_views(self):
        mask = self.root / "exclude.png"
        Image.new("L", (8, 8), 0).save(mask)
        self.run_task(dict(self.fit, exclude=mask.name),
                      dict(self.fit, id="other", photo="unread.jpg", camera="B", role="check"),
                      dict(self.fit, id="held", photo="missing.jpg", camera="C", role="test"),
                      dict(self.fit, id="unused", photo="skip.jpg", registration="visual_only"))
        text = self.out.read_text(encoding="utf-8")
        self.assertIn("制作写真", text)
        self.assertEqual([s.split("|")[1].strip() for s in text.splitlines()[4:] if s.startswith("|")],
                         ["front"])

    def test_no_output_on_invalid_split_or_mask(self):
        bad = self.root / "wrong.png"
        Image.new("L", (9, 9), 0).save(bad)
        for rows in ((self.fit, dict(self.fit, id="held", camera="B", role="test")),
                     (dict(self.fit, role="check"),), (dict(self.fit, exclude=bad.name),)):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.run_task(*rows)
            self.assertFalse(self.out.exists())

    def test_exif_exposure_and_privacy(self):
        meta = Image.Exif()
        meta[34665] = {33437: IFDRational(4, 1), 33434: IFDRational(1, 128), 34855: 200}
        meta[270] = "private capture description"
        file = self.root / "source.jpg"
        Image.new("RGB", (40, 32), "black").save(file, exif=meta)
        main(["--photos", str(file), "--out", str(self.out), "--lang", "zh"])
        text = self.out.read_text(encoding="utf-8")
        self.assertIn("1280 | 10.0 |", text)
        self.assertNotIn(meta[270], text)
        self.assertNotIn("nan", text.lower())
        self.assertIn("— |", text)

    def test_reproducible_bounded_sampling(self):
        gray = np.tile(np.arange(256, dtype=np.uint8), (1000, 5))
        Image.fromarray(gray).save(self.photo)
        row = dict(self.fit, photo=self.photo)
        values = measure(row)
        self.assertEqual(values, measure(row))
        self.assertEqual(values[0], 262144)
        self.assertAlmostEqual(values[3], 127.5, delta=1)
        self.assertAlmostEqual(values[6], 4/256, delta=.001)
        self.assertAlmostEqual(values[7], 4/256, delta=.001)
