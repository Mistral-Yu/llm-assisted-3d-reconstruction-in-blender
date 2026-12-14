"""Run with python -m unittest discover -s tests from the repository root."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from inspection import compare_views


class ComparisonTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.a = self.save("black.png", np.zeros((40, 60), dtype=np.uint8))
        self.b = self.save("white.png", np.full((40, 60), 255, dtype=np.uint8))

    def save(self, name, array):
        path = self.root / name
        Image.fromarray(array).save(path)
        return str(path)

    def run_cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            compare_views.main(list(args))
        return json.loads(buf.getvalue())

    def test_constants_and_grid(self):
        report = self.run_cli(self.a, self.b, "--grid", "7x3")
        expected = 0.01**2 / (1 + 0.01**2)
        self.assertAlmostEqual(report["overall"]["ssim"], expected)
        self.assertEqual(sum(g["window_centers"] for g in report["grid"]), 40 * 60)
        rng = np.random.default_rng(11)
        photo = self.save(
            "noise.png", rng.integers(0, 256, (40, 60, 3), dtype=np.uint8)
        )
        self.assertAlmostEqual(self.run_cli(photo, photo)["overall"]["ssim"], 1)

    def test_grid_aggregates_one_score_map(self):
        rgb = np.zeros((40, 60), dtype=np.uint8)
        rgb[:, 30:] = 160
        report = self.run_cli(self.a, self.save("step.png", rgb), "--grid", "2x1")
        left, right = report["grid"]
        self.assertLess(left["ssim"], 1)
        self.assertGreater(left["ssim"], right["ssim"])
        self.assertAlmostEqual(
            (left["ssim"] + right["ssim"]) / 2, report["overall"]["ssim"]
        )

    def test_excluded_pixels_do_not_leak_into_ssim(self):
        hole = np.zeros((40, 60), dtype=np.uint8)
        hole[20, 30] = 255
        patch = self.save("patch.png", hole)
        report = self.run_cli(
            self.a, patch, "--exclude", patch, "--region", "pin", patch
        )
        self.assertEqual(report["overall"], {"window_centers": 2400 - 121, "ssim": 1.0})
        self.assertIsNone(report["regions"]["pin"]["ssim"])

    def test_contours_and_overlay(self):
        a = np.zeros((40, 60), dtype=np.uint8)
        a[10:30, 10:20] = 255
        b = np.roll(a, 2, axis=1)
        dest = self.root / "overlay"
        report = self.run_cli(
            self.a,
            self.a,
            "--part",
            "test",
            self.save("a.png", a),
            self.save("b.png", b),
            "--overlay-dir",
            str(dest),
        )
        part = report["parts"]["test"]
        self.assertEqual(
            (part["missing_px"], part["excess_px"], part["boundary_p95_px"]),
            (40, 40, 2),
        )
        self.assertAlmostEqual(report["macro_iou"], 160 / 240)
        with Image.open(dest / part["overlay"]) as overlay:
            self.assertEqual(overlay.getpixel((10, 15)), (255, 70, 40))
            self.assertEqual(overlay.getpixel((21, 15)), (0, 180, 255))

    def test_shape_diagnostic_separates_scale_and_position(self):
        a = np.zeros((40, 60), dtype=np.uint8)
        a[4:10, 5:13] = 255
        a[4:7, 9:13] = 0
        b = np.zeros_like(a)
        b[16:28, 30:46] = np.repeat(np.repeat(a[4:10, 5:13], 2, axis=0), 2, axis=1)
        args = (self.a, self.b, "--part", "seat", self.save("a.png", a),
                self.save("b.png", b))
        original = self.run_cli(*args)
        out = self.root / "overlays"
        report = self.run_cli(*args, "--shape-diagnostic", "--overlay-dir", str(out))
        part = report["parts"]["seat"]
        diagnostic = part["shape_diagnostic"]
        self.assertEqual(diagnostic["iou"], 1)
        self.assertEqual(diagnostic["render_minus_photo_center_xy_px"], [29, 15])
        self.assertEqual(diagnostic["render_to_photo_height_ratio"], 2)
        self.assertEqual(report["macro_iou"], original["macro_iou"])
        self.assertEqual(report["macro_iou"], 0)
        self.assertEqual(report["overall"], original["overall"])
        with Image.open(out / diagnostic["overlay"]) as image:
            self.assertEqual(image.size, (8, 6))
            self.assertEqual(image.getpixel((0, 0)), (200, 200, 200))

        # Keep the bounding box but fill the missing corner.
        b[16:28, 30:46] = 255
        self.save("b.png", b)
        score = self.run_cli(*args, "--shape-diagnostic")["parts"]["seat"]
        self.assertEqual(score["shape_diagnostic"]["iou"], 0.75)
        b[16:28, 46:54] = 255
        self.save("b.png", b)
        score = self.run_cli(*args, "--shape-diagnostic")["parts"]["seat"]
        self.assertEqual(score["shape_diagnostic"]["iou"], 0.5)

    def test_shape_diagnostic_skips_ambiguous_extents(self):
        a = np.zeros((40, 60), dtype=np.uint8)
        a[10:25, 12:20] = 255
        ref = self.save("part.png", a)
        def check(candidate, reason, *extra):
            report = self.run_cli(self.a, self.a, "--part", "seat", ref, candidate,
                                  "--shape-diagnostic", *extra)
            result = report["parts"]["seat"]["shape_diagnostic"]
            self.assertEqual(result, {"iou": None, "reason": reason})
        check(self.a, "missing_visible_part")
        check(self.b, "touches_image_border")
        check(ref, "touches_exclusion", "--exclude", ref)

    def test_empty_and_one_sided_masks(self):
        report = self.run_cli(
            self.a,
            self.a,
            "--part",
            "absent",
            self.a,
            self.a,
            "--part",
            "missed",
            self.b,
            self.a,
        )
        self.assertIsNone(report["parts"]["absent"]["iou"])
        self.assertEqual(report["parts"]["missed"]["iou"], 0)
        self.assertIsNone(report["parts"]["missed"]["boundary_p95_px"])
        self.assertEqual(report["macro_iou"], 0)
        self.assertIsNone(
            self.run_cli(self.a, self.b, "--exclude", self.b)["overall"]["ssim"]
        )

    def test_alpha_and_mask_input(self):
        rgba = np.zeros((40, 60, 4), dtype=np.uint8)
        rgba[:, :, 3] = 255
        path = self.save("opaque.png", rgba)
        self.assertEqual(self.run_cli(self.a, path)["overall"]["ssim"], 1)
        rgba[0, 0, 3] = 127
        path = self.save("transparent.png", rgba)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_cli(self.a, path)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_cli(self.a, self.a, "--exclude", path)

    def test_size_mismatch_fails(self):
        small = self.save("small.png", np.zeros((12, 12), dtype=np.uint8))
        with (
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as error,
        ):
            self.run_cli(self.a, small)
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
