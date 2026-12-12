"""Regression checks using ephemeral inputs and the same public CLIs as the skill."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from audit_parts import audit
from audit_evidence import compare_reports, coverage_errors
from review_parts import review


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, gray in (("photo", 60), ("render", 60), ("black", 0), ("white", 255)):
            Image.new("L", (64, 48), gray).save(self.root / (name + ".png"))
        mask = Image.new("L", (64, 48))
        mask.paste(1, (10, 10, 40, 40))
        mask.save(self.root / "ids.png")
        mask.point(lambda v: v * 255).save(self.root / "mask.png")
        self.parts = {"panel": {"objects": ["Door"], "index": 1}}
        self.view = dict(id="a", role="fit", photo="photo.png", render="render.png",
                         render_ids="ids.png", masks={"panel": "mask.png"})
        self.manifest = self.root / "manifest.json"
        self.scores = self.root / "scores.json"

    def write(self, *rows, **extra):
        self.manifest.write_text(json.dumps(dict(views=rows, parts=self.parts, **extra)))
        return self.manifest

    def cli(self, *args):
        result = subprocess.run([sys.executable, str(SKILL_SCRIPTS / "audit_parts.py"),
                                 str(self.manifest), *args], capture_output=True, text=True)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_refresh_changed_id_before_ranking_without_touching_test(self):
        # Only the changed camera is remeasured, even when an old score ranked it last.
        ids = self.root / "ids.png"
        mask = Image.open(ids)
        mask.save(self.root / "separate.png")
        mask.close()
        other = dict(self.view, id="b", render_ids="separate.png")
        reserved = dict(self.view, id="held", role="test", render_ids="separate.png")
        self.scores.write_text(json.dumps(audit(self.write(self.view, other, reserved))))
        ids.write_bytes((self.root / "black.png").read_bytes())
        self.write(self.view, other, dict(reserved, render_ids="unavailable.png"))
        review(self.manifest, self.scores, self.root / "review", 1, 1)
        result = json.loads((self.root / "review/review.json").read_bytes())
        self.assertEqual(result["refreshed_views"], ["a"])
        self.assertEqual(result["parts"][0]["candidates"][0]["iou"], 0)
        self.assertEqual(json.loads(self.scores.read_bytes())["views"][0]["parts"]["panel"]["iou"], 1)

    def test_legacy_scores_and_fresh_cache(self):
        rows = audit(self.write(self.view))
        for tag in ("fresh", "legacy"):
            if tag == "legacy":
                del rows["views"][0]["review_stamp"]
            self.scores.write_text(json.dumps(rows))
            review(self.manifest, self.scores, self.root / tag, 1, 1)
            result = json.loads((self.root / tag / "review.json").read_bytes())
            self.assertEqual(result["refreshed_views"], ["a"] if tag == "legacy" else [])

    def test_mask_and_camera_changes_invalidate_comparison(self):
        camera = self.root / "cam.json"
        camera.write_text('{"name":"one"}')
        old = audit(self.write(dict(self.view, camera_bundle="cam.json")))
        camera.write_text('{"name":"two"}')
        with self.assertRaisesRegex(ValueError, "same references"):
            compare_reports(old, audit(self.manifest))
        camera.write_text('{"name":"one"}')
        (self.root / "mask.png").write_bytes((self.root / "black.png").read_bytes())
        with self.assertRaisesRegex(ValueError, "same references"):
            compare_reports(old, audit(self.manifest))

    def test_identical_test_pixels_warn_by_default_and_fail_only_on_request(self):
        Image.new("RGB", (64, 48), (60, 60, 60)).save(self.root / "other.png")
        reserved = dict(self.view, id="other", role="test", photo="other.png")
        self.write(self.view, reserved)
        code, scores = self.cli()
        self.assertEqual(code, 0)
        self.assertEqual(scores["test_photo_overlaps"], [["a", "other"]])
        self.assertEqual(self.cli("--require-role", "test")[0], 1)

    def test_explicit_coverage_requires_measured_roles_views_and_parts(self):
        self.write(self.view, dict(self.view, id="b", role="test", photo="white.png",
                                   image_exclude="white.png"))
        self.assertEqual(self.cli()[0], 0)
        rc, result = self.cli("--require-role", "test", "--require-part", "panel", "--require-view", "absent")
        self.assertEqual(rc, 1)
        self.assertEqual(len(result["coverage_errors"]), 3)
        self.assertTrue(coverage_errors(result, ["review"], [], []))
        self.assertFalse(coverage_errors(result, ["fit"], ["a"], ["panel"]))

    def test_paired_delta_retains_unscored_and_uses_view_ids(self):
        masked = dict(self.view, id="hidden", image_exclude="white.png")
        self.scores.write_text(json.dumps(audit(self.write(self.view, masked))))
        self.write(masked, dict(self.view, render="white.png", render_ids="black.png"))
        rc, report = self.cli("--baseline", str(self.scores))
        self.assertEqual(rc, 0)
        diff = report["comparison"]
        self.assertEqual(diff["by_role"]["fit"]["decreased"], 1)
        self.assertEqual(diff["by_role"]["fit"]["unpaired"], 1)
        self.assertIsNone(diff["views"][0]["ssim_delta"])
        self.assertLess(diff["views"][1]["worst_cell"]["ssim_delta"], 0)
        self.assertEqual(diff["views"][1]["parts"]["panel"]["iou_delta"], -1)
        self.assertIsNone(diff["views"][1]["parts"]["panel"]["boundary_p95_px_delta"])

    def test_compare_optional_ids_but_reject_changed_references(self):
        view = dict(id="front", role="fit", photo="photo.png", render="render.png")
        old = audit(self.write(view))
        new = audit(self.write(dict(view, render_ids="ids.png")))
        self.assertEqual(compare_reports(old, new)["views"][0]["ssim_delta"], 0)
        for change in (dict(camera="side"), dict(frame=10), dict(photo="white.png"),
                       dict(motion_exclude="mask.png"), dict(role="test")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "baseline"):
                compare_reports(old, audit(self.write({**view, **change})))
        with self.assertRaisesRegex(ValueError, "grid"):
            compare_reports(old, audit(self.write(view), grid=(2, 2)))
