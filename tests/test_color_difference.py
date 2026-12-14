"""Check display-referred color independently of geometry and radiometric fitting."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from inspection.audit_parts import audit
from audit_evidence import compare_reports
from color_difference import differences, oklab, summarize
from appearance.fit_appearance import compare_checks, frame_errors
from inspection.inspection_views import shortlist
from appearance.photometry import IDENTITY


class ColorChecks(unittest.TestCase):
    def test_srgb_primaries_and_codes(self):
        values = np.array([[[0, 0, 0], [255, 255, 255], [255, 0, 0], [0, 255, 0], [0, 0, 255]]], np.uint8)
        expected = [[0, 0, 0], [1, 0, 0], [.627955, .224863, .125846],
                    [.866440, -.233888, .179498], [.452014, -.032457, -.311528]]
        np.testing.assert_allclose(oklab(values)[:, 0].T, expected, atol=1e-6)
        with self.assertRaises(ValueError):
            differences(values.astype(float), values)

    def test_direction_masks_and_magnitude(self):
        x = np.array([[[0, 0, 0], [255, 255, 255]]], np.uint8)
        delta = differences(x, x[:, ::-1])
        result = summarize(delta, np.array([[True, True]]))
        self.assertAlmostEqual(result["delta_e_ok"], 1, places=6)
        self.assertAlmostEqual(result["mean_abs_delta_l"], 1, places=6)
        self.assertAlmostEqual(result["bias_l"], 0)
        self.assertGreater(summarize(delta, np.array([[True, False]]))["bias_l"], .99)
        self.assertIsNone(summarize(delta, np.array([[False, False]]))["delta_e_ok"])
        np.testing.assert_allclose(differences(x, x), 0)

    def test_localized_color_error_and_old_baselines(self):
        import json
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            view = dict(id="front", role="fit", photo="src.png", render="model.png",
                        render_ids="ids.png", masks={"body": "mask.png"}, motion_exclude="moving.png")
            manifest = p / "audit.json"
            manifest.write_text(json.dumps(dict(parts={"body": {"index": 1}}, views=[view])))
            src = np.full((40, 60, 3), 128, dtype=np.uint8)
            mask = np.zeros((40, 60), dtype=np.uint8)
            mask[:, :30] = 1
            for name, array in (("src", src), ("model", src), ("ids", mask),
                                ("mask", mask*255), ("moving", (1-mask)*255)):
                Image.fromarray(array).save(p / (name + ".png"))
            old = audit(manifest, grid=(2, 1))
            src[:, :30] = [215, 101, 139]
            src[:, 30:] = 0
            Image.fromarray(src).save(p / "model.png")
            new = audit(manifest, grid=(2, 1))
            row = new["views"][0]
            self.assertEqual(row["color"]["pixels"], 1200)
            self.assertEqual(row["color"], row["parts"]["body"]["color"])
            self.assertGreater(row["color"]["bias_a"], 0)
            self.assertIsNone(row["grid"][1]["color"]["delta_e_ok"])
            self.assertEqual(new["color_budget_by_role"]["fit"]["regions"][0]["part"], "body")
            new["comparison"] = compare_reports(old, new)
            pick = shortlist(new, 1)["selected"][0]
            self.assertGreater(pick["delta_e_ok_change"], 0)
            self.assertEqual(pick["worst_color_cell_change"]["box_xyxy"], [0, 0, 30, 40])
            del old["views"][0]["color"]
            for cell in old["views"][0]["grid"]:
                del cell["color"]
            paired = compare_reports(old, new)
            self.assertIsNone(paired["views"][0]["delta_e_ok_change"])
            self.assertIsNone(paired["views"][0]["worst_color_cell"])

    def test_color_regression_is_not_a_control(self):
        from inspection.inspection_views import signals
        row = dict(id="right", ssim=.91, group="one", grid=[], parts={}, window_centers=4096,
                   color=dict(delta_e_ok=.12))
        changes = dict(ssim_delta=.02, delta_e_ok_change=.01,
                       worst_color_cell=dict(delta_e_ok_change=.03))
        priorities, info = signals(row, changes, True)
        self.assertNotIn("control", priorities)
        self.assertEqual(priorities["color_regression"], -.03)
        self.assertEqual(info["delta_e_ok_change"], .01)

    def test_display_guard_and_linear_bypass(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            candidate = d / "candidate"
            candidate.mkdir()
            info = {"views": [dict(id="side", role="check", registration="verified",
                                   photo=str(d / "src.png"), camera="Side", file="image.npz")]}
            for path, rgb in ((d/"src.png", (128,128,128)), (d/"image.png", (163,119,79)),
                              (candidate/"image.png", (119,123,184))):
                Image.new("RGB", (24, 24), rgb).save(path)
            report = compare_checks(d, info, IDENTITY, candidate)
            a, b = [report[k]["side"] for k in ("before", "after")]
            for key in ("rgb", "log_y"):
                self.assertLess(b[key], a[key])
            self.assertGreater(b["delta_e_ok"], a["delta_e_ok"])
            self.assertFalse(report["passed"])
            linear = np.ones((10, 10, 3))
            result = frame_errors(linear, 2*linear, np.ones((10, 10), bool), True)
            self.assertNotIn("delta_e_ok", result)
