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
from inspection.audit_parts import audit
from audit_evidence import compare_reports, coverage_errors, position_key
from inspection.review_parts import review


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
        result = subprocess.run([sys.executable, str(SKILL_SCRIPTS / "inspection" / "audit_parts.py"),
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

    def test_shortlist_finds_regression_outside_low_frames_and_preserves_scores(self):
        def frame(name, group, render):
            return dict(id=name, group=group, role="review", photo="photo.png", render=render)

        weak = frame("weak", "A", "black.png")
        near = frame("near", "A", "white.png")
        control = frame("control", "C", "photo.png")
        self.scores.write_text(json.dumps(audit(self.write(weak, near, control, frame("drop", "B", "photo.png")))))
        Image.new("L", (64, 48), 80).save(self.root / "changed.png")
        self.write(frame("drop", "B", "changed.png"), weak, near, control)
        args = ("--baseline", str(self.scores))
        _, result = self.cli(*args, "--shortlist", "2")
        selected = result.pop("shortlist")["selected"]
        self.assertEqual(result, self.cli(*args)[1])
        self.assertEqual([(v["id"], v["reason"]) for v in selected],
                         [("weak", "low_frame"), ("drop", "frame_drop")])
        self.assertLess(selected[1]["ssim_delta"], 0)
        self.assertEqual(len(self.cli(*args, "--shortlist", "10")[1]["shortlist"]["selected"]), 4)

    def test_shortlist_includes_local_and_silhouette_regressions(self):
        a = dict(self.view, render="black.png")
        b = dict(self.view, id="b")
        c = dict(self.view, id="c", render="white.png")
        self.scores.write_text(json.dumps(audit(self.write(a, b, c))))
        image = Image.new("L", (64, 48), 60)
        image.paste(0, (0, 0, 16, 16))
        image.save(self.root / "local.png")
        self.write(a, dict(b, render_ids="black.png"), dict(c, render="local.png"))
        _, report = self.cli("--shortlist", "3", "--baseline", str(self.scores))
        rows = report["shortlist"]["selected"]
        self.assertEqual([r["reason"] for r in rows], ["low_frame", "iou_drop", "cell_drop"])
        self.assertEqual(rows[1]["part_signals"]["iou_drop"]["part"], "panel")
        self.assertEqual(rows[2]["worst_cell_change"]["box_xyxy"], [0, 0, 16, 16])
        self.assertGreater(rows[2]["ssim_delta"], 0)

    def test_shortlist_first_pass_and_inspected_groups(self):
        views = [dict(id=k, role="fit", photo="photo.png", render="render.png", group=k)
                 for k in "abcdef"]
        self.write(*views, dict(self.view, id="hidden", image_exclude="white.png"),
                   dict(id="visual", role="review", registration="visual_only"))
        seen = self.root / "seen.json"
        seen.write_text('["a","b","c","d","f"]')
        _, report = self.cli("--shortlist", "4", "--inspected", str(seen))
        picks = report["shortlist"]
        self.assertEqual(picks["candidate_views"], 1)
        self.assertEqual(picks["groups_selected"], 1)
        self.assertEqual([r["id"] for r in picks["selected"]], ["e"])
        self.assertTrue(all(r["ssim_delta"] is None for r in picks["selected"]))

    def test_shortlist_rejects_reserved_inputs_before_image_reads(self):
        for role in ("unused", "test"):
            self.write(self.view, dict(id="held", role=role, photo="not-present.png"))
            cmd = [sys.executable, str(SKILL_SCRIPTS / "inspection" / "audit_parts.py"), str(self.manifest)]
            proc = subprocess.run([*cmd, "--shortlist", "2"], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("fit/review-only", proc.stderr)

    def test_shortlist_preserves_iou_without_ssim_windows(self):
        exclusion = Image.new("L", (64, 48), 255)
        exclusion.paste(0, (15, 15, 19, 40))
        exclusion.save(self.root / "narrow.png")
        self.write(dict(self.view, image_exclude="narrow.png", render_ids="black.png"))
        code, report = self.cli("--shortlist", "1")
        self.assertEqual(code, 1)
        pick = report["shortlist"]["selected"][0]
        self.assertIsNone(pick["ssim"])
        self.assertEqual(pick["part_signals"]["low_iou"]["iou"], 0)

    def test_shortlist_explores_new_groups_then_returns_to_seen_angles(self):
        self.write(dict(self.view, group="A"),
                   dict(self.view, id="near", group="A", render="black.png"),
                   dict(self.view, id="far", group="B"))
        seen = self.root / "seen.json"
        seen.write_text('["a"]')
        _, report = self.cli("--shortlist", "2", "--inspected", str(seen))
        self.assertEqual([r["id"] for r in report["shortlist"]["selected"]], ["far", "near"])

    def test_shortlist_reports_part_changes_with_support(self):
        self.scores.write_text(json.dumps(audit(self.write(self.view))))
        ids = Image.new("L", (64, 48))
        ids.paste(1, (14, 10, 44, 40))
        ids.save(self.root / "shift.png")
        self.write(dict(self.view, render="white.png", render_ids="shift.png"))
        _, report = self.cli("--baseline", str(self.scores), "--shortlist", "1")
        signals = report["shortlist"]["selected"][0]["part_signals"]
        self.assertLess(signals["part_drop"]["ssim_delta"], 0)
        self.assertGreater(signals["part_drop"]["window_centers"], 0)
        self.assertEqual(signals["boundary_growth"]["boundary_p95_px_delta"], 4)

    def test_world_contour_missing_excess_and_role_separation(self):
        import hashlib
        import numpy as np
        with Image.open(self.root / "ids.png") as im:
            ids = np.asarray(im)
        y, x = np.where(ids > 0)
        xyz = np.column_stack([x, y, np.ones_like(x)])
        def bind(view):
            name = view["id"] + ".npz"
            np.savez(self.root / name, xyz=xyz, view_key=position_key(self.root, view, None, ids.shape),
                     ids_sha256=hashlib.sha256(ids.astype("<u2")).hexdigest())
            return dict(view, render_positions=name)
        mask = Image.new("L", (64, 48))
        mask.paste(255, (15, 10, 45, 40))
        mask.save(self.root / "mask.png")
        a = bind(self.view)
        self.write(a, bind(dict(a, id="side")), bind(dict(a, id="held", role="test")))
        _, report = self.cli("--world-cell", "10")
        fit = report["world_errors"]["by_role"]["fit"]
        self.assertEqual(fit["measured_views"], 2)
        for field, x0 in (("excess", 10), ("missing_near_edge", 30)):
            cells = fit["regions"][field]
            self.assertEqual({r["min_xyz"][0] for r in cells}, {x0})
            self.assertTrue(all(r["groups"] == 2 and r["objects"] == ["Door"] for r in cells))
            self.assertAlmostEqual(sum(r["mean_contribution"] for r in cells), 5/35)
        self.assertFalse(fit["regions"]["rgb_mae"])
        self.assertFalse(fit["regions"]["ssim_loss"])
        self.write(dict(a, frame=15))
        with self.assertRaisesRegex(ValueError, "view or camera differs"):
            audit(self.manifest, world_cell=10)
        self.write(dict(a, image_exclude="white.png"), bind(dict(a, id="b", exclude="white.png")),
                   bind(dict(a, id="c")))
        self.assertEqual(self.cli("--world-cell", "10")[1]["world_errors"]["by_role"]["fit"]["measured_views"], 1)
        self.write(dict(a, render_ids="black.png"))
        with self.assertRaisesRegex(ValueError, "ID pass differ"):
            audit(self.manifest, world_cell=10)
        np.savez(self.root / "empty.npz", xyz=np.empty((0, 3)),
                 view_key=position_key(self.root, a, None, ids.shape),
                 ids_sha256=hashlib.sha256(np.zeros_like(ids, dtype="<u2")).hexdigest())
        self.write(dict(a, render_ids="black.png", render_positions="empty.npz"))
        fit = audit(self.manifest, world_cell=10)["world_errors"]["by_role"]["fit"]
        self.assertEqual(fit["unlocated"], [dict(view="a", part="panel", missing_px=900)])
