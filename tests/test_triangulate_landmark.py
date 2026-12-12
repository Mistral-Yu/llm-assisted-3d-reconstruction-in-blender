import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from triangulate_landmark import estimate


class TriangulateLandmarkTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def view(self, name, center, pixel):
        pose = np.eye(4)
        pose[:3, 3] = center
        filename = f"{name}.json"
        (self.root / filename).write_text(json.dumps({
            "schema": 1, "name": name, "intrinsics": [100, 100, 60, 60],
            "size": [120, 120], "camera_to_world_blender": pose.tolist(),
        }))
        return {"camera": filename, "pixel": pixel}

    def manifest(self, views):
        path = self.root / "landmark.json"
        path.write_text(json.dumps({"landmark": "joint", "observations": views}))
        return path

    def test_reports_xyz_in_the_requested_frame(self):
        first = self.view("left", [-1, 0, 0], [80, 55])
        second = self.view("right", [1, 0, 0], [40, 55])
        path = self.manifest([first, second])
        data = json.loads(path.read_text())
        data.update(alignment="frame.json", units="relative Blender units")
        path.write_text(json.dumps(data))
        (self.root / "frame.json").write_text(json.dumps({"world_from_source": [
            [0, -2, 0, 1], [2, 0, 0, 3], [0, 0, 2, 4], [0, 0, 0, 1],
        ]}))
        result = estimate(path, 0.5)
        self.assertEqual(result["status"], "provisional")
        np.testing.assert_allclose(result["xyz"], [0.5, 3, -6], atol=1e-8)
        self.assertTrue(all(row["error_px"] < 1e-8 for row in result["views"]))

    def test_leaves_parallel_or_disagreeing_landmarks_unresolved(self):
        first = self.view("left", [-1, 0, 0], [80, 55])
        second = self.view("right", [1, 0, 0], [80, 55])
        self.assertEqual(estimate(self.manifest([first, second]), 0.5)["reason"],
                         "insufficient_parallax")
        second["pixel"] = [40, 80]
        result = estimate(self.manifest([first, second]), 0.5)
        self.assertEqual(result["reason"], "pixel_tolerance_exceeded")
        self.assertIsNone(result["xyz"])

    def test_skips_rectification_exclusions_and_requires_two_remaining_views(self):
        left = self.view("left", [-1, 0, 0], [80, 55])
        right = self.view("right", [1, 0, 0], [40, 55])
        excluded = self.view("excluded", [2, 0, 0], [90.75, 70.75])
        bundle = self.root / "nested"
        bundle.mkdir()
        original = self.root / excluded["camera"]
        camera = json.loads(original.read_text())
        camera.update(rectified=True, exclude="exclude.png", lens_terms={"k1": .1})
        (bundle / "camera.json").write_text(json.dumps(camera))
        excluded["camera"] = "nested/camera.json"
        mask = Image.new("L", (120, 120))
        mask.putpixel((90, 70), 255)
        mask.save(bundle / "exclude.png")

        fitted = estimate(self.manifest([left, excluded, right]), .5)
        self.assertEqual(fitted["status"], "provisional")
        np.testing.assert_allclose(fitted["xyz"], [0, .25, -5], atol=1e-8)
        self.assertEqual([row["id"] for row in fitted["views"]], ["left", "right"])
        self.assertEqual(fitted["excluded_views"], [{"id": "excluded", "reason": "rectification_excluded_pixel"}])

        unresolved = estimate(self.manifest([left, excluded]), .5)
        self.assertEqual(unresolved["status"], "unresolved")
        self.assertEqual(unresolved["reason"], "insufficient_valid_observations")
        self.assertIsNone(unresolved["xyz"])
        self.assertEqual(unresolved["excluded_views"], fitted["excluded_views"])

    def test_rejects_wrong_size_bundle_exclude_mask(self):
        left = self.view("left", [-1, 0, 0], [80, 55])
        right = self.view("right", [1, 0, 0], [40, 55])
        path = self.root / right["camera"]
        camera = json.loads(path.read_text())
        camera.update(rectified=True, exclude="exclude.png")
        path.write_text(json.dumps(camera))
        Image.new("L", (60, 60)).save(self.root / "exclude.png")
        with self.assertRaisesRegex(ValueError, r"exclude\.png: expected \(120, 120\)"):
            estimate(self.manifest([left, right]), .5)

    def test_rejects_reserved_and_visual_only_observations(self):
        first = self.view("left", [-1, 0, 0], [80, 55])
        second = self.view("right", [1, 0, 0], [40, 55])
        with self.assertRaisesRegex(ValueError, "fitting or review"):
            estimate(self.manifest([first, {**second, "role": "test"}]), 0.5)
        with self.assertRaisesRegex(ValueError, "visual_only"):
            estimate(self.manifest([first, {**second, "registration": "visual_only"}]), 0.5)
