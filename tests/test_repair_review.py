"""Repair candidates are hints. Checks must stay on the original working pixels."""

import json
from pathlib import Path
import shutil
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

    def begin(self, folder="production"):
        self.view.pop("baseline_render", None)
        self.view.update(projection=[1, 2, 3], render_settings={"samples": 4, "exposure": 0})
        self.save()
        return review(self.path, self.root/folder/"first", track="start")

    def test_new_damage_and_fixed_repair_share_one_check(self):
        first = self.begin()["items"][0]
        other = self.photo.copy()
        other[18:42, 10:30] = 225
        Image.fromarray(other).save(self.root/"second.png")
        self.view.update(render="second.png")
        self.save()
        folder = self.root/"production/second"
        result = review(self.path, folder, track="next", limit=1)
        new, = result["items"]
        fixed, = result["rechecked"]
        self.assertEqual((new["signal"], fixed["signal"]), ("regression", "recheck"))
        self.assertGreater(fixed["change"]["ssim"], 0)
        self.assertEqual(fixed["box"], first["box"])
        self.assertEqual(fixed["before"], first["current"])
        self.assertLess(new["change"]["ssim"], 0)
        self.assertLess(new["box"][2], fixed["box"][0])
        self.assertTrue((folder/"recheck.png").exists())
        self.view["render"] = "photo.png"
        self.save()
        third = review(self.path, folder.parent/"third", track="next")
        self.assertEqual(third["items"], [])
        self.assertEqual([r["box"] for r in third["rechecked"]], [new["box"]])
        self.assertEqual(third["checkpoint"]["previous"], "second")
        fourth = review(self.path, folder.parent/"fourth", track="next")
        self.assertFalse(fourth["items"] or fourth["rechecked"])

    def test_same_photos_independent_productions(self):
        self.begin()
        self.view["render"] = "photo.png"
        self.save()
        with self.assertRaisesRegex(ValueError, "no previous"):
            review(self.path, self.root/"new/first", track="next")
        other = self.begin("new")
        self.assertIsNone(other["checkpoint"]["previous"])
        self.assertFalse(other["checkpoint"]["paired"] or other["rechecked"])
        with self.assertRaisesRegex(ValueError, "existing run"):
            review(self.path, self.root/"production/unrelated", track="start")
        shutil.copytree(self.root/"production", self.root/"copy")
        with self.assertRaisesRegex(ValueError, "different run"):
            review(self.path, self.root/"copy/wrong", track="next")
        self.assertEqual(len(review(self.path, self.root/"production/second", track="next")["rechecked"]), 1)

    def test_missing_or_incompatible_view_is_screened_without_comparison(self):
        mask = np.zeros_like(self.photo[:, :, 0])
        mask[8, 8] = 255
        Image.fromarray(mask).save(self.root/"exclude.png")
        photo = self.photo.copy()
        photo[0,0] = 0
        Image.fromarray(photo).save(self.root/"another.png")
        for key, changes in enumerate([dict(camera="cam2"), dict(group="new"), dict(projection=[4]),
                dict(render_settings={"samples": 4, "exposure": 1}), dict(render_settings=None),
                dict(photo="another.png"), dict(image_exclude="exclude.png"), dict(frame=2),
                dict(id="renamed"), dict(projection=None)]):
            with self.subTest(changes=changes):
                before = self.view.copy()
                self.begin(str(key))
                self.view.update(changes)
                self.save()
                result = review(self.path, self.root/str(key)/"second", track="next")
                self.assertEqual(result["checkpoint"]["paired"], [])
                self.assertEqual(len(result["checkpoint"]["deferred"]), 1)
                self.assertTrue(result["items"])
                self.assertNotIn("change", result["items"][0])
                self.assertFalse(result["rechecked"])
                self.view.clear()
                self.view.update(before)

    def test_changed_or_missing_old_file_and_no_jump_to_earlier_checkpoint(self):
        self.begin()
        folder = self.root/"production"
        Image.fromarray(self.photo).save(self.root/"render.png")
        step = review(self.path, folder/"second", track="next")
        self.assertEqual(step["checkpoint"]["skipped"]["test-angle"], "previous_render_missing_or_changed")
        self.view.update(render="photo.png")
        (self.root/"render.png").rename(self.root/"moved.png")
        self.save()
        self.assertFalse(review(self.path, folder/"third", track="next")["checkpoint"]["paired"])
        self.view.update(id="other")
        self.save()
        review(self.path, folder/"fourth", track="next")
        self.view.update(id="test-angle")
        self.save()
        latest = review(self.path, folder/"last", track="next")
        self.assertEqual(latest["checkpoint"]["skipped"], {"test-angle": "no_previous_view"})

    def test_rotated_view_and_resized_reference_do_not_count_as_checked(self):
        self.begin()
        old = dict(id=self.view["id"], role="test", photo="sealed.png")
        self.view.update(id="control")
        self.manifest["views"].append(old)
        self.save()
        folder = self.root/"production"
        result = review(self.path, folder/"other", track="next")
        self.assertEqual(result["inspected"], 1)
        self.assertEqual(result["checkpoint"]["deferred"][0]["reason"], "view_not_screened")
        self.assertNotIn("test-angle", result["checkpoint"]["frames"])
        self.view.pop("render_ids")
        self.view.update(render="small.png", photo="small.png")
        Image.fromarray(self.photo[::2, ::2]).save(self.root/"small.png")
        self.save()
        result = review(self.path, folder/"small", track="next")
        self.assertEqual(result["checkpoint"]["skipped"], {"control": "reference_changed"})
        self.assertFalse(result["rechecked"] or result["checkpoint"]["paired"])

    def test_failure_and_patch_do_not_advance_history(self):
        self.begin()
        folder = self.root/"production"
        initial = (folder/"latest-review.json").read_bytes()
        self.view["render_crop"] = [0, 0, 100, 100]
        self.save()
        with self.assertRaisesRegex(ValueError, "partial"):
            review(self.path, folder/"partial", track="next")
        self.view.pop("render_crop")
        self.view["baseline_render"] = "untrusted.png"
        self.save()
        with self.assertRaisesRegex(ValueError, "manual"):
            review(self.path, folder/"mix", track="next")
        self.view.pop("baseline_render")
        self.save()
        review(self.path, folder/"manual", recheck=folder/"first/review.json")
        self.assertEqual(initial, (folder/"latest-review.json").read_bytes())
        (folder/"first/review.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "review changed"):
            review(self.path, folder/"bad", track="next")
        self.assertEqual(initial, (folder/"latest-review.json").read_bytes())

    def test_quiet_repeat_rotates_once_but_keeps_the_fixed_measurement(self):
        self.render[16:36, 15:35] = 145
        Image.fromarray(self.render).save(self.root/"render.png")
        first, = self.begin()["items"]
        folder = self.root/"production"
        second = review(self.path, folder/"second", track="next")
        fixed, = second["rechecked"]
        self.assertTrue(fixed["paused"])
        self.assertEqual(fixed["box"], first["box"])
        self.assertEqual(fixed["current"], first["current"])
        self.assertTrue((folder/"second/recheck.png").is_file())
        other, = second["items"]
        self.assertGreater(first["box"][0], 100)
        x, y, r, b = other["box"]
        self.assertTrue(x <= 25 < r and y <= 26 < b)
        self.assertEqual(other["signal"], first["signal"])
        third = review(self.path, folder/"third", track="next")
        self.assertEqual(third["items"][0]["box"], first["box"])
        self.assertEqual([r["box"] for r in third["rechecked"]], [other["box"]])

    def test_quiet_only_window_can_return_after_empty_shortlist(self):
        roi = np.full(self.photo.shape[:2], 255, np.uint8)
        roi[44:76, 114:146] = 0
        Image.fromarray(roi).save(self.root/"excluded.png")
        self.view.update(image_exclude="excluded.png")
        first, = self.begin()["items"]
        folder = self.root/"production"
        second = review(self.path, folder/"second", track="next")
        self.assertEqual(second["items"], [])
        self.assertTrue(second["rechecked"][0]["paused"])
        returned, = review(self.path, folder/"third", track="next")["items"]
        self.assertEqual(returned["box"], first["box"])

    def test_same_crop_with_changed_color_stays_eligible(self):
        first, = self.begin()["items"]
        changed = self.render.copy()
        changed[50:70, 121:141] = [225, 184, 178]
        Image.fromarray(changed).save(self.root/"recolored.png")
        self.view.update(render="recolored.png")
        self.save()
        result = review(self.path, self.root/"production/second", track="next")
        row, = result["items"]
        self.assertEqual(row["box"], first["box"])
        self.assertEqual(row["signal"], "structure")
        self.assertLess(abs(row["change"]["ssim"]), .01)
        self.assertGreater(abs(row["change"]["delta_e_ok"]), .005)
        self.assertNotIn("paused", result["rechecked"][0])

    def test_quiet_thresholds_use_absolute_masked_changes(self):
        from inspection.repair_review import quiet_recheck
        valid = np.ones((5, 5), bool)
        valid[0] = False
        old = np.full((5, 5, 3), 255, np.uint8)
        rgb = old.copy()
        rgb[0] = 0
        def quiet(ssim=0, color=0):
            row = dict(box=[0, 0, 5, 5], change=dict(ssim=ssim, delta_e_ok=color))
            return quiet_recheck(row, (None, rgb, valid, None), old)
        self.assertTrue(quiet(-.009, .004))
        self.assertFalse(quiet(-.01))
        self.assertFalse(quiet(color=.005))
        rgb[1:] = 253
        self.assertFalse(quiet())
        rgb[1:] = 0
        self.assertFalse(quiet())

    def test_new_regression_wins_even_when_previous_box_is_quiet(self):
        self.begin()
        self.render[16:36, 15:35] = 240
        Image.fromarray(self.render).save(self.root/"damaged.png")
        self.view.update(render="damaged.png")
        self.save()
        result = review(self.path, self.root/"production/second", track="next")
        fixed, = result["rechecked"]
        self.assertEqual(fixed["before"], fixed["current"])
        self.assertNotIn("paused", fixed)
        new, = result["items"]
        self.assertEqual(new["signal"], "regression")
        self.assertLess(new["box"][2], fixed["box"][0])
