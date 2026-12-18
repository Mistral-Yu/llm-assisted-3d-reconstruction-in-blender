"""Cause hints are conditional and must not change registration or baseline scores."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS
sys.path.insert(0, str(SKILL_SCRIPTS))
from inspection.diagnosis import diagnose, light_regions
from inspection.repair_review import review


class DiagnosisTest(unittest.TestCase):
    def setUp(self):
        self.photo = np.random.default_rng(13).integers(50, 210, (360, 420, 3), dtype=np.uint8)
        self.valid = np.ones(self.photo.shape[:2], bool)
        self.box = [150, 120, 270, 240]
        self.area = np.s_[120:240, 150:270]

    def classify(self, render, ids=None):
        return diagnose((self.photo, render, self.valid, ""), self.box, ids)["candidates"]

    def test_global_local_and_masked_shifts(self):
        shifted = np.roll(self.photo, (3, -4), (0, 1))
        self.assertEqual(self.classify(shifted), ["registration"])
        local = self.photo.copy()
        local[self.area] = shifted[self.area]
        self.assertIn("shape_or_pose", self.classify(local))
        self.valid[self.area] = False
        self.assertEqual(self.classify(local), [])

    def test_wide_search_and_controls(self):
        box = [180, 140, 244, 204]
        def check(render):
            return diagnose((self.photo, render, self.valid, ""), box)
        shifted = np.roll(self.photo, (8, -11), (0, 1))
        result = check(shifted)
        self.assertEqual(result["offset_px"], [-11, 8])
        self.assertGreater(result["attempted_search_px"], 11)
        boundary = check(np.roll(self.photo, (0, 15), (0, 1)))
        self.assertEqual(boundary["attempted_search_px"], 15)
        self.assertFalse(boundary["candidates"])
        self.assertEqual(result["candidates"], ["registration"])
        local = self.photo.copy()
        local[140:204,180:244] = shifted[140:204,180:244]
        self.assertIn("shape_or_pose", check(local)["candidates"])
        self.assertFalse(check(np.flipud(self.photo))["candidates"])
        self.valid[140:204,180:244] = False
        result = check(shifted)
        self.assertFalse(result["candidates"])
        self.assertNotIn("observation", result)

    def test_observations_do_not_assign_causes(self):
        self.photo.fill(100)
        for value, label in [(170,"render_lighter"), (60,"render_darker"), (255,"render_near_white")]:
            render = np.full_like(self.photo, value)
            result = diagnose((self.photo, render, self.valid, ""), self.box)
            self.assertEqual(result["observation"], label)
            self.assertEqual(result["candidates"], [])
        self.assertNotIn("observation", diagnose((self.photo, self.photo, self.valid, ""), self.box))

    def test_weak_matches_keep_directions_separate(self):
        flat = np.full_like(self.photo, 100)
        for a, b, missing in [(self.photo, flat, "photo_only"), (flat, self.photo, "render_only")]:
            result = diagnose((a, b, self.valid, ""), self.box)
            self.assertEqual(result["unmatched_edge_fraction"][missing], 1.)
            self.assertEqual(result["candidates"], [])

    def test_bias_and_unobservable_controls(self):
        dim = (self.photo*.77).astype(np.uint8)
        self.assertIn("exposure_or_display", self.classify(dim))
        ids = np.ones(self.valid.shape, np.uint16)
        ids[:, :125] = 2
        ids[self.area] = 2
        changed = np.where((ids == 2)[..., None], dim, self.photo)
        self.assertCountEqual(self.classify(changed, ids), ["material", "lighting_or_shadow"])
        ids[:, 210:] = 3
        local = self.photo.copy()
        local[self.area] = dim[self.area]
        self.assertIn("lighting_or_shadow", self.classify(local, ids))
        self.photo.fill(105)
        self.assertEqual(self.classify(dim), [])

    def test_light_groups_are_linear_and_masked(self):
        rgb = np.ones((20, 20, 3))
        valid = np.ones(rgb.shape[:2], bool)
        valid[:2] = False
        group = rgb[..., None]*.25
        group[:2] = 80
        group[10:] = .75
        def shares():
            return light_regions(rgb, group, ["bulb"], valid, [0, 0, 20, 10])
        self.assertAlmostEqual(shares()["local"]["by_light"]["bulb"], .25)
        self.assertAlmostEqual(shares()["control"]["remainder"], .25)
        rgb.fill(1e-5)
        group.fill(2e-5)
        self.assertIsNone(shares()["local"])
        group.fill(1)
        with self.assertRaises(ValueError):
            shares()

    def test_optional_failure_and_local_hole_in_large_surface(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            full = np.ones(self.valid.shape, np.uint8)
            ids = full.copy()
            ids[140:185, 160:205] = 0
            render = self.photo.copy()
            render[ids == 0] = 0
            for key, pixels in dict(rgb=self.photo, cg=render, ids=ids, mask=full*255).items():
                Image.fromarray(pixels).save(root / (key+".png"))
            view = dict(id="a", role="fit", photo="rgb.png", render="cg.png",
                        masks={"wall":"mask.png"}, render_ids="ids.png", camera="A")
            path = root / "working.json"
            def save():
                path.write_text(json.dumps(dict(parts={"wall":{"index":1}}, views=[view])))
            save()
            old, = review(path, root/"old")["items"]
            new, = review(path, root/"new", diagnose=True)["items"]
            self.assertEqual(old["current"], new["current"])
            score = new["diagnosis"]["check_silhouettes"]["wall"]
            self.assertGreater(score["iou"], .95)
            self.assertLess(score["local_iou"], .85)
            view["appearance_passes"] = "passes.json"
            for role in ["test", "fit"]:
                (root/"passes.json").write_text(json.dumps(dict(views=[
                    dict(id="a", role=role, camera="A", registration="verified", file="rgb.npz")])))
                save()
                item, = review(path, root/role, diagnose=True)["items"]
                self.assertIn("unavailable", item["diagnosis"])
                self.assertEqual(old["current"], item["current"])
