"""Repair candidates are hints. Checks must stay on the original working pixels."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from inspection.repair_review import review, shortlist
from inspection.compare_views import ssim_map


class RepairReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "working.json"
        self.photo = np.full((128, 192, 3), 95, np.uint8)
        self.render = self.photo.copy()
        self.render[50:70, 121:141] = [225, 200, 20]
        Image.fromarray(self.photo).save(self.root / "photo.png")
        Image.fromarray(self.render).save(self.root / "render.png")
        ids = np.zeros(self.photo.shape[:2], np.uint8)
        ids[40:80, 110:155] = 1
        Image.fromarray(ids).save(self.root / "ids.png")
        self.view = dict(id="test-angle", role="fit", photo="photo.png", render="render.png",
                         render_ids="ids.png", baseline_render="photo.png", camera="cam")
        self.manifest = dict(parts={"door": {"index": 1}}, views=[
            self.view, dict(id="final", role="test"), dict(id="audit", role="review"),
            dict(id="context", role="fit", registration="visual_only"), dict(id="unused", role="unused")])
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.manifest))

    def test_repair_then_measure_same_crop(self):
        initial = review(self.path, self.root / "first")
        self.assertEqual(initial["inspected"], 1)
        row, = initial["items"]
        self.assertEqual(row["signal"], "regression")
        x, y, r, b = row["box"]
        self.assertTrue(x < 141 and r > 121 and y < 70 and b > 50)
        self.assertEqual(row["current"]["visible_error_share"][0]["part"], "door")
        self.assertAlmostEqual(row["current"]["ssim"], ssim_map(self.photo, self.render)[y:b, x:r].mean())
        self.view.update(render="photo.png")
        self.save()
        result = review(self.path, self.root / "after", recheck=self.root / "first/review.json")
        repaired, = result["items"]
        self.assertEqual(repaired["box"], row["box"])
        self.assertGreater(repaired["change"]["ssim"], 0)
        self.assertLess(repaired["change"]["delta_e_ok"], 0)
        self.assertEqual(review(self.path, self.root / "none")["items"], [])

    def test_exclude_and_no_ids(self):
        self.view.pop("render_ids")
        self.manifest["parts"] = {}
        mask = np.zeros(self.photo.shape[:2], np.uint8)
        mask[50:70, 121:141] = 255
        Image.fromarray(mask).save(self.root / "mask.png")
        self.view["motion_exclude"] = "mask.png"
        self.save()
        self.assertEqual(review(self.path, self.root / "a", edge=80)["items"], [])
        self.view.pop("motion_exclude")
        self.save()
        self.assertTrue(review(self.path, self.root / "b")["items"])

    def test_skip_does_not_repeat_and_recheck_rejects_changed_camera(self):
        q = self.root / "q"
        row, = review(self.path, q)["items"]
        skipped = review(self.path, self.root / "other", skip=[q / "review.json"])
        self.assertNotIn(row["box"], [r["box"] for r in skipped["items"]])
        self.view["camera"] = "wrong"
        self.save()
        with self.assertRaisesRegex(ValueError, "changed"):
            review(self.path, self.root / "bad", recheck=q / "review.json")

    def test_reserved_camera_bundle(self):
        self.view["camera_bundle"] = "camera.json"
        (self.root / "camera.json").write_text('{"role":"test"}')
        self.save()
        with self.assertRaisesRegex(ValueError, "reserved"):
            review(self.path, self.root / "bad")

    def test_group_diversity(self):
        rows = [dict(signal="structure", group=g, view=i, priority=10-i)
                for i, g in enumerate(["a", "a", "b"])]
        self.assertEqual([v["view"] for v in shortlist(rows, 3)], [0, 2, 1])
