import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from alignment.triangulate_landmark import estimate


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

    def test_rectangles_in_shared_batch(self):
        path = self.root / "points.json"
        items = []
        for name, x, y in [('a', -1, -.6), ('b', 1, -.6), ('c', 1, .6), ('d', -1, .6)]:
            rows = [self.view(side, [t, 0, 0], [60 + 20*(x-t), 60 - 20*y])
                    for side, t in [('l', -1.85), ('r', 1.85)]]
            items.append(dict(landmark=name, observations=rows))
        face = dict(corners=list('abcd'), max_error=.25)
        data = dict(landmarks=items, rectangles=dict(tile=face))
        def run():
            path.write_text(json.dumps(data))
            return estimate(path, 1)
        out = run()
        tile = out["rectangles"]["tile"]
        self.assertEqual(out["status"], "provisional")
        np.testing.assert_allclose(tile["center"], [0, 0, -5], atol=1e-10)
        np.testing.assert_allclose(tile["axes"], np.eye(3), atol=1e-10)
        np.testing.assert_allclose(tile["spans"], [2, 1.2])
        face["corners"] = list("abac")
        with self.assertRaises(ValueError):
            run()
        face["corners"] = list("abcd")
        items[-1]["observations"][0]["pixel"][1] += 8
        out = run()
        self.assertEqual(out["status"], "partial")
        self.assertEqual(out["rectangles"]["tile"]["reason"], "unresolved_corner")
        self.assertNotIn("center", out["rectangles"]["tile"])

    def test_rotated_face_and_holds(self):
        from alignment.triangulate_landmark import rectangle
        face = dict(corners=list("abcd"), max_error=.05)
        r = np.array([[0., 1, 0], [0, 0, 1], [1, 0, 0]])
        pts = np.array([[0., 0, 0], [3, 0, 0], [3, 2, 0], [0, 2, 0]]) @ r + 10
        rows = {k: dict(xyz=v, rms_sensitivity_2px=.01) for k, v in zip("abcd", pts)}
        np.testing.assert_allclose(rectangle(face, rows)["axes"], r)
        rows['a']['rms_sensitivity_2px'] = .1
        self.assertEqual(rectangle(face, rows)["reason"], "sensitive_corner")
        rows['a']['rms_sensitivity_2px'] = .01
        pts[2, 0] += 1
        self.assertEqual(rectangle(face, rows)["reason"], "inconsistent_rectangle")
        pts[:, [0, 2]] = 0
        self.assertEqual(rectangle(face, rows)["reason"], "insufficient_span")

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

    def test_batch_distance_checks_and_pixel_sensitivity(self):
        left = self.view("left", [-1, 0, 0], [80, 60])
        right = self.view("right", [1, 0, 0], [40, 60])
        check = self.view("check", [0, 0, 0], [60, 60])
        row = dict(landmark="a", observations=[left, right], checks=[check])
        b = dict(landmark="b", observations=[dict(left, pixel=[100, 60]), dict(right, pixel=[60, 60])])
        file = self.root / "batch.json"

        def run():
            file.write_text(json.dumps(dict(landmarks=[row, b], distances=[["a", "b"]])))
            return estimate(file, .5)

        result = run()
        self.assertAlmostEqual(result["distances"][0]["distance"], 1)
        self.assertTrue(result["landmarks"][0]["checks"][0]["passed"])
        # Central differences independently verify sensitivity at a known point.
        total = 0.
        for obs in (left, right):
            for axis in (0, 1):
                original = obs["pixel"][axis]
                values = []
                for step in (-.01, .01):
                    obs["pixel"][axis] = original + step
                    values.append(estimate(self.manifest([left, right]), 1)["xyz"])
                obs["pixel"][axis] = original
                total += np.linalg.norm(np.subtract(*values)/.02)**2
        self.assertAlmostEqual(result["landmarks"][0]["rms_sensitivity_2px"], 2*total**.5, places=6)
        check["pixel"][0] += 5
        self.assertEqual(run()["unresolved"], ["a"])
        self.assertIsNone(run()["distances"][0]["distance"])
        row["checks"] = [left]
        with self.assertRaisesRegex(ValueError, "distinct"):
            run()
        row["checks"] = [dict(check, role="test")]
        with self.assertRaisesRegex(ValueError, "fitting or review"):
            run()

    def test_camera_role_and_mixed_frames(self):
        a = self.view("a", [-1, 0, 0], [80, 60])
        b = self.view("b", [1, 0, 0], [40, 60])
        path = self.root / "b.json"
        data = json.loads(path.read_bytes())
        path.write_text(json.dumps(dict(data, role="test")))
        with self.assertRaisesRegex(ValueError, "reserved"):
            estimate(self.manifest([a, b]), 1)
        path.write_text(json.dumps(dict(data, world_frame="export")))
        with self.assertRaisesRegex(ValueError, "world_frame"):
            estimate(self.manifest([a, b]), 1)
