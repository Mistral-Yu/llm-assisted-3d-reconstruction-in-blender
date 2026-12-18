"""Photo-first guides, with synthetic segments for environments without OpenCV."""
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
from alignment import fit_rectangle as guide


class RectangleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "marks.json"
        self.views, self.lines = [], []
        for i, offset in enumerate([-.5, .5, 1.]):
            pose = np.eye(4)
            pose[0, 3] = offset
            cam = dict(schema=1, name=str(i), photo=f"{i}.png", size=[320, 240],
                       intrinsics=[240, 240, 160, 120], camera_to_world_blender=pose.tolist())
            self.write(f"{i}.json", cam)
            xy = np.array([[100, 60], [220, 60], [220, 180], [100, 180]]) - [offset * 60, 0]
            lines = np.stack([xy, np.roll(xy, -1, axis=0)], axis=1)
            image = Image.new("L", (320, 240))
            ImageDraw.Draw(image).polygon(list(map(tuple, xy)), fill=255)
            image.save(self.root / cam["photo"])
            row = dict(camera=f"{i}.json", registration="verified")
            if i < 2:
                self.lines.append(lines)
                self.views.append(dict(row, corners=(xy + [3, 2]).tolist()))
            else:
                self.check = dict(row, role="review", lines={"0": lines[0].tolist()})

    def write(self, name, obj):
        (self.root / name).write_text(json.dumps(obj))

    def alter(self, index, **updates):
        name = f"{index}.json"
        self.write(name, dict(json.loads((self.root / name).read_bytes()), **updates))

    def propose(self, **opts):
        self.write(self.src.name, dict(views=self.views, **opts))
        with patch.object(guide, "segments", side_effect=self.lines):
            return guide.propose(self.src)

    def test_fit_and_transform(self):
        guide1 = self.propose()
        self.assertEqual(guide1["status"], "review")
        xyz = np.array(guide1["face"])
        np.testing.assert_allclose(xyz, [[-1, 1, -4], [1, 1, -4], [1, -1, -4], [-1, -1, -4]], atol=.02)
        self.write("transform.json", dict(world_from_source=[[0,-2,0,1],[2,0,0,2],[0,0,2,3],[0,0,0,1]]))
        result = self.propose(alignment="transform.json", checks=[self.check])
        np.testing.assert_allclose(result["face"], xyz[:, [1, 0, 2]] * [-2, 2, 2] + [1, 2, 3])

    def test_check_can_only_veto(self):
        self.assertEqual(self.propose()["face"], self.propose(checks=[self.check])["face"])
        self.check["lines"]["0"] = [[40, 62], [160, 62]]
        r = self.propose(checks=[self.check])
        self.assertEqual(r["reason"], "check_not_improved")
        self.assertNotIn("face", r)

    def test_missing_side(self):
        self.lines = [lines[:3] for lines in self.lines]
        r = self.propose()
        self.assertEqual(r["reason"], "missing_sides")
        self.assertNotIn("face", r)

    def test_weak_baseline(self):
        pose = np.eye(4)
        pose[0, 3] = -.45
        self.alter(1, camera_to_world_blender=pose.tolist())
        self.lines[1] = self.lines[0] - [3, 0]
        self.views[1]["corners"] = (np.array(self.views[0]["corners"]) - [3, 0]).tolist()
        self.assertEqual(self.propose()["reason"], "insufficient_parallax")

    def test_reject_reserved_and_incompatible_cameras(self):
        for fields in [dict(role="holdout"), dict(role="review"), dict(world_frame="other"),
                       dict(registration="visual_only"), dict(photo="0.png")]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                original = (self.root / "1.json").read_bytes()
                try:
                    self.alter(1, **fields)
                    self.propose()
                finally:
                    (self.root / "1.json").write_bytes(original)

    def test_reject_duplicate_or_masked_check(self):
        with self.assertRaises(ValueError):
            self.propose(checks=[dict(self.check, camera="0.json")])
        mask = Image.new("L", (320, 240))
        mask.putpixel((90, 60), 255)
        mask.save(self.root / "mask.png")
        self.alter(2, exclude="mask.png")
        with self.assertRaises(ValueError):
            self.propose(checks=[self.check])

    def test_reject_reversed_order(self):
        self.views[1]["corners"].reverse()
        with self.assertRaises(ValueError):
            self.propose()

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "optional OpenCV")
    def test_detect_and_mask(self):
        self.write(self.src.name, dict(views=self.views))
        self.assertEqual(guide.propose(self.src)["status"], "review")
        Image.new("L", (320, 240), 255).save(self.root / "mask.png")
        self.views[0]["exclude"] = "mask.png"
        self.write(self.src.name, dict(views=self.views))
        self.assertEqual(guide.propose(self.src)["reason"], "missing_sides")

    def test_single_segment_cannot_support_multiple_sides(self):
        marks = np.array([[0, 0], [100, 0], [200, 1], [100, 2]])
        line = np.array([[[0, 0], [200, 1]]])
        self.assertFalse(guide.match_lines(marks, line, 4))

    def test_mismatched_check_raster(self):
        self.alter(2, size=[640, 480])
        with self.assertRaisesRegex(ValueError, "photo"):
            self.propose(checks=[self.check])

    def test_unobserved_hint_only_assists_line_selection(self):
        views = guide.read_views(self.root, self.views, {}, set())
        for i, v in enumerate(views):
            v.update(origin=v["center"], window=7, inside=np.ones(4, dtype=bool), hits=dict(enumerate(self.lines[i])))
        views[0]["inside"][0] = False
        xyz = guide.solve(views)
        self.assertIsNotNone(xyz)
        views[0]["marks"][0] = [-10, -20]
        np.testing.assert_allclose(guide.solve(views), xyz)
        views[0]["inside"][1] = False
        self.assertIsNone(guide.solve(views))

    def test_near_collinear_arms_do_not_define_a_corner(self):
        marks = np.array([[0, 0], [100, 0], [200, 1], [100, 100]])
        lines = np.array([[[0, 0], [200, 0]], [[0, 1], [200, 1]],
                          [[200, 1], [100, 100]], [[100, 100], [0, 0]]])
        self.assertFalse(guide.match_lines(marks, lines, 4))

    def test_invalid_manifest_cannot_promote_views(self):
        for fields in [dict(registration="visual_only"), dict(role="reserved")]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.propose(**fields)
