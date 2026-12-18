"""Registered face corners. No OpenCV required for geometry and rejection tests."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw
from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from alignment.propose_corners import propose, consensus
from alignment.triangulate_landmark import estimate


class CornerTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name)
        self.src = self.base / "input.json"
        self.views = []
        self.lines = []
        self.face = [[-1, 1, -4], [1, 1, -4], [1, -1, -4], [-1, -1, -4]]
        for i, offset in enumerate([-0.25, 0.25]):
            name = str(i)
            pose = np.eye(4)
            pose[0, 3] = offset
            path = self.base / (name + ".json")
            cam = dict(
                schema=1,
                name=name,
                photo=name + ".png",
                size=[320, 240],
                intrinsics=[240, 240, 160, 120],
                camera_to_world_blender=pose.tolist(),
            )
            path.write_text(json.dumps(cam))
            face = np.array([[105, 65], [225, 65], [225, 185], [105, 185]]) - [int(offset * 60), 0]
            self.lines.append(np.stack([face, np.roll(face, -1, axis=0)], axis=1))
            im = Image.new("L", (320, 240))
            ImageDraw.Draw(im).polygon(list(map(tuple, face)), fill=255)
            im.save(self.base / cam["photo"])
            self.views.append(dict(camera=path.name, registration="verified"))

    def run_case(self, **extra):
        self.src.write_text(json.dumps(dict(face=self.face, views=self.views, **extra)))
        return propose(self.src)

    def test_shifted_face_round_trip(self):
        with patch("alignment.propose_corners.segments", side_effect=self.lines):
            doc = self.run_case()
        self.assertEqual(doc["held"], {})
        for item in doc["candidates"]:
            self.assertEqual(item["depth_check"], "provisional")
        m = self.base / "approved.json"
        m.write_text(json.dumps(dict(landmarks=doc["candidates"])))
        for i, row in enumerate(estimate(m, 2, 2)["landmarks"]):
            np.testing.assert_allclose(
                row["xyz"], np.array(self.face[i]) + [5 / 60, -5 / 60, 0], atol=1e-8
            )

    def test_non_rectangular_outline(self):
        self.face.insert(1, [0, 1.6, -4])
        lines = []
        for offset in [-0.25, 0.25]:
            q = np.array(self.face)[:, :2] * [60, -60] + [163 - 60 * offset, 122]
            lines.append(np.stack([q, np.roll(q, -1, axis=0)], axis=1))
        with patch("alignment.propose_corners.segments", side_effect=lines):
            self.assertEqual(len(self.run_case()["candidates"]), 5)

    def test_unusable_baseline_and_cloned_camera(self):
        self.views[1]["camera"] = self.views[0]["camera"]
        with patch("alignment.propose_corners.segments", side_effect=self.lines):
            with self.assertRaisesRegex(ValueError, "distinct cameras"):
                self.run_case()
        self.views.pop()
        with self.assertRaisesRegex(ValueError, "two or more"):
            self.run_case()

    def test_scaled_translated_frame(self):
        mat = np.eye(4)
        mat[:3, :3] *= 20
        mat[:3, 3] = [100, -10, 27]
        (self.base / "frame.json").write_text(json.dumps(dict(world_from_source=mat.tolist())))
        self.face = (np.array(self.face) * 20 + mat[:3, 3]).tolist()
        with patch("alignment.propose_corners.segments", side_effect=self.lines):
            self.assertEqual(len(self.run_case(alignment="frame.json")["candidates"]), 4)

    def test_competing_or_missing_junctions(self):
        opts = [(1.5, np.array([40.0, 40.0])), (1.48, np.array([50.0, 40.0]))]
        view = (np.eye(3), opts)
        self.assertEqual(consensus([view, view], 4)[1], "ambiguous")
        self.assertEqual(consensus([view, (np.eye(3), [])], 4)[0], [])

    def test_small_parallax_is_not_depth(self):
        for i in range(2):
            p = self.base / f"{i}.json"
            c = json.loads(p.read_bytes())
            c["camera_to_world_blender"][0][3] /= 10
            p.write_text(json.dumps(c))
            self.lines[i] = self.lines[i].astype(float) + [(-1 if i == 0 else 1) * 13.5, 0]
        with patch("alignment.propose_corners.segments", side_effect=self.lines):
            doc = self.run_case()
        self.assertEqual([a["depth_check"] for a in doc["candidates"]], ["insufficient_parallax"] * 4)

    def test_reject_wrong_camera_or_split(self):
        for field, value in [("role", "review"), ("registration", "visual_only"), ("visible", False)]:
            with self.subTest(field=field):
                old = self.views[0]
                self.views[0] = dict(old, **{field: value})
                with self.assertRaises(ValueError):
                    self.run_case()
                self.views[0] = old
        p = self.base / "0.json"
        c = json.loads(p.read_bytes())
        for d in [dict(role="reserved"), dict(lens_terms={"k1": 0.15}), dict(registration="visual_only")]:
            p.write_text(json.dumps({**c, **d}))
            with self.assertRaises(ValueError):
                self.run_case()

    def test_reject_same_group_and_nonplanar(self):
        for row in self.views:
            row["group"] = "same"
        with patch("alignment.propose_corners.segments", side_effect=self.lines):
            with self.assertRaisesRegex(ValueError, "distinct cameras"):
                self.run_case()
        self.face[0][2] += 1
        with self.assertRaisesRegex(ValueError, "planar"):
            self.run_case()

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "optional OpenCV")
    def test_photograph_and_exclusion(self):
        results = self.run_case()["candidates"]
        self.assertEqual(len(results), 4)
        for row in results:
            self.assertEqual(len(row["observations"]), 2)
            for obs in row["observations"]:
                view = int(Path(obs["camera"]).stem)
                expected = self.lines[view][int(row["landmark"]), 0]
                self.assertLess(np.linalg.norm(obs["pixel"] - expected), 2.0)
        mask = Image.new("L", (320, 240))
        ImageDraw.Draw(mask).rectangle([82, 57, 98, 73], fill=255)
        mask.save(self.base / "exclude.png")
        self.views[1]["exclude"] = "exclude.png"
        partial = {row["landmark"] for row in self.run_case()["candidates"]}
        self.assertNotIn("0", partial)
        self.assertIn("2", partial)
        Image.new("L", (320, 240), 255).save(self.base / "exclude.png")
        self.assertEqual(self.run_case()["status"], "hold")

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "optional OpenCV")
    def test_textureless_image(self):
        Image.new("L", (320, 240), 100).save(self.base / "0.png")
        self.assertEqual(self.run_case()["status"], "hold")
