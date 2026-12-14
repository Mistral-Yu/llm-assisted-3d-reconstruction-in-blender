import json
from argparse import Namespace
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from inspection.audit_parts import audit
from inspection.compare_views import compare


class MultiViewAuditTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.part = np.zeros((36, 48), np.uint8)
        self.part[6:28, 8:37] = 255
        Image.fromarray(self.part).save(self.root / "part.png")
        Image.fromarray(np.zeros_like(self.part)).save(self.root / "empty.png")
        Image.fromarray((self.part > 0).astype(np.uint16) * 300).save(
            self.root / "ids.png"
        )
        self.view = {
            "id": "a",
            "role": "review",
            "photo": "empty.png",
            "render": "empty.png",
            "render_ids": "ids.png",
            "masks": {"seat": "part.png"},
        }
        self.parts = {"seat": {"index": 300}, "unused": {"index": 2}}

    def run_audit(self, views, *, grid=(4, 3), **extra):
        path = self.root / "audit.json"
        path.write_text(json.dumps(dict(parts=self.parts, views=views, **extra)))
        return audit(path, grid=grid)

    def test_appearance_can_agree_when_a_part_is_missing(self):
        report = self.run_audit(
            [self.view, dict(self.view, id="b", render_ids="empty.png")]
        )
        self.assertEqual(report["full_frame"]["mean_ssim"], 1)
        self.assertEqual(report["shape_review_order"][0]["worst_view"], "b")
        self.assertEqual(report["views"][1]["parts"]["seat"]["missing_fraction"], 1)
        self.assertEqual(report["views"][0]["parts"]["seat"]["iou"], 1)
        self.assertEqual(report["unscored_parts"], ["unused"])
        self.assertEqual(report["shape_review_order"][0]["mean_missing_fraction"], 0.5)

    def test_absence_unknown_exclusions_and_whole_frame(self):
        views = [
            dict(self.view, masks={}),
            dict(self.view, id="b", masks={"seat": "empty.png"}),
            dict(self.view, id="c", exclude="part.png", render="part.png"),
        ]
        report = self.run_audit(views)
        self.assertEqual(report["shape_review_order"][0]["compared_views"], 1)
        self.assertEqual(report["views"][1]["parts"]["seat"]["excess_fraction"], 1)
        self.assertIsNone(report["views"][2]["parts"]["seat"]["iou"])
        self.assertLess(report["views"][2]["ssim"], 1)

    def test_motion_exclusion_reaches_frame_residuals_and_contours(self):
        # A moving leaf disappears across half the image. The stable seat stays.
        moving = np.zeros_like(self.part)
        moving[:, :18] = 255
        Image.fromarray(moving).save(self.root / "motion.png")
        ids = (self.part > 0).astype(np.uint16) * 300
        ids[:, :18] = 0
        Image.fromarray(ids).save(self.root / "shifted.png")
        view = dict(self.view, motion_exclude="motion.png", render="motion.png",
                    render_ids="shifted.png")
        photo_only = {k: v for k, v in view.items() if k not in ("masks", "render_ids")}
        mixed = self.run_audit([view, dict(photo_only, id="b")])
        self.assertEqual(mixed["full_frame"]["scope"], "stable_area")
        for row in mixed["views"]:
            self.assertEqual(row["ssim"], 1)
            self.assertEqual(row["retained_pixels"], 36 * 30)
            self.assertEqual(row["window_centers"], 36 * 25)
        row = mixed["views"][0]
        self.assertEqual(row["valid_mean_error"], 0)
        self.assertEqual(row["parts"]["seat"]["iou"], 1)
        self.assertEqual(row["parts"]["seat"]["boundary_p95_px"], 0)
        unmasked = self.run_audit([dict(view, motion_exclude=None)])["views"][0]
        self.assertLess(unmasked["ssim"], 1)
        self.assertLess(unmasked["parts"]["seat"]["iou"], 1)
        outside = self.run_audit([dict(view, render="part.png", render_ids="empty.png")])
        self.assertLess(outside["views"][0]["ssim"], 1)
        self.assertEqual(outside["views"][0]["parts"]["seat"]["iou"], 0)

    def test_local_ssim_without_part_ids_preserves_view_and_capture_scores(self):
        patch = np.zeros_like(self.part)
        patch[0:12, 36:48] = 255
        Image.fromarray(patch).save(self.root / "patch.png")
        view = {"id": "good", "role": "fit", "photo": "empty.png", "render": "empty.png"}
        result = self.run_audit([view, dict(view, id="bad", render="patch.png")])
        good, bad = result["views"]
        self.assertEqual(good["grid_shape"], [4, 3])
        self.assertEqual(min(bad["grid"], key=lambda cell: cell["ssim"])["box_xyxy"], [36, 0, 48, 12])
        self.assertEqual(result["full_frame"]["worst_view"], "bad")
        self.assertAlmostEqual(result["full_frame"]["mean_ssim"], (good["ssim"] + bad["ssim"]) / 2)
        centers = sum(cell["window_centers"] for cell in bad["grid"])
        self.assertEqual(centers, bad["window_centers"])
        self.assertAlmostEqual(
            sum(cell["ssim"] * cell["window_centers"] for cell in bad["grid"]) / centers,
            bad["ssim"],
        )

    def test_image_exclusion_matches_single_view_in_every_cell(self):
        mask = np.zeros_like(self.part)
        mask[:, :18] = 255
        Image.fromarray(mask).save(self.root / "lens-edge.png")
        result = self.run_audit([dict(
            self.view, image_exclude="lens-edge.png", render="lens-edge.png",
        )], grid=(3, 2))
        single = compare(Namespace(
            photo=self.root / "empty.png", render=self.root / "lens-edge.png",
            exclude=self.root / "lens-edge.png", grid=(3, 2), region=[], part=[],
            overlay_dir=None, shape_diagnostic=False,
        ))
        row = result["views"][0]
        self.assertEqual(result["full_frame"]["scope"], "valid_image_area")
        self.assertEqual(row["ssim"], 1)
        self.assertEqual(row["window_centers"], single["overall"]["window_centers"])
        self.assertEqual(row["grid"], single["grid"])
        self.assertTrue(any(cell["ssim"] is None for cell in row["grid"]))
        self.assertEqual(row["valid_mean_error"], 0)
        self.assertEqual(row["parts"]["seat"]["iou"], 1)

    def test_no_stable_area_is_unscored(self):
        Image.new("L", (48, 36), 255).save(self.root / "motion.png")
        view = dict(self.view, motion_exclude="motion.png")
        report = self.run_audit([view, dict(self.view, id="b", role="fit")])
        self.assertEqual(report["full_frame"]["views"], 2)
        self.assertEqual(report["full_frame"]["scored_views"], 1)
        self.assertEqual(report["full_frame"]["worst_view"], "b")
        summary = report["by_role"]["review"]
        for field in ("mean_ssim", "p10_ssim", "worst_view"):
            self.assertIsNone(summary[field])
        row = report["views"][0]
        self.assertIsNone(row["parts"]["seat"]["iou"])
        self.assertIsNone(row["valid_mean_error"])
        self.assertEqual(row["window_centers"], 0)

    def test_cli_reports_zero_scored_views_as_unsuccessful(self):
        Image.new("L", (48, 36), 255).save(self.root / "exclude.png")
        manifest = self.root / "audit.json"
        command = [sys.executable, str(SKILL_SCRIPTS / "inspection" / "audit_parts.py"), str(manifest)]
        unscored = dict(self.view, image_exclude="exclude.png")
        for views, expected_count in (([unscored], 0), ([unscored, dict(self.view, id="b")], 1)):
            with self.subTest(scored_views=expected_count):
                manifest.write_text(json.dumps(dict(parts=self.parts, views=views)))
                result = subprocess.run(command, capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, int(expected_count == 0))
                self.assertEqual(json.loads(result.stdout)["full_frame"]["scored_views"], expected_count)
                if expected_count == 0:
                    self.assertIn("no views have a supported SSIM window", result.stderr)

    def test_duplicate_angles_and_holdout_roles(self):
        views = [dict(self.view, id=n, group="near") for n in ("a", "b", "c")]
        views.append(
            dict(self.view, id="d", role="test", group="side", render_ids="empty.png")
        )
        r = self.run_audit(views)
        self.assertEqual(r["shape_review_order"][0]["mean_group_iou"], 0.5)
        self.assertEqual(r["shape_order_by_role"]["review"][0]["mean_group_iou"], 1)

    def test_render_only_localization_keeps_shape_unscored(self):
        report = self.run_audit([dict(self.view, render="part.png", masks={})])
        self.assertEqual(report["shape_review_order"], [])
        ranked = report["views"][0]["rendered_error_sources"]
        self.assertEqual(ranked[0]["part"], "seat")
        self.assertGreater(ranked[0]["share_of_frame_error"], 0.5)

    def test_region_budget_respects_roles_and_missing_labels(self):
        report = self.run_audit([
            dict(self.view, render="part.png"),
            dict(self.view, id="b", role="test", render="part.png", render_ids="empty.png"),
            {k: v for k, v in dict(self.view, id="c").items() if k not in ("render_ids", "masks")},
        ])
        budget = report["surface_error_budget"]
        self.assertEqual(budget["measured_views"], 2)
        self.assertEqual(budget["regions"][0]["visible_views"], 1)
        self.assertEqual(budget["regions"][0]["largest_contribution_view"], "a")
        self.assertAlmostEqual(
            budget["regions"][0]["mean_frame_error_contribution"],
            report["views"][0]["rendered_error_sources"][0]["error_per_frame_pixel"] / 2,
        )
        self.assertAlmostEqual(budget["regions"][0]["share_of_error"] + budget["unassigned_share"], 1)
        self.assertEqual(report["surface_error_budget_by_role"]["test"]["unassigned_share"], 1)
        shape = report["shape_review_order"][0]
        self.assertEqual(shape["views_with_boundary_distance"], 1)
        self.assertEqual(shape["mean_group_boundary_p95_px"], 0)

    def test_perfect_appearance_has_no_error_budget(self):
        budget = self.run_audit([self.view])["surface_error_budget"]
        self.assertIsNone(budget["unassigned_share"])
        self.assertIsNone(budget["regions"][0]["share_of_error"])

    def test_bad_inventory_labels_and_resolution(self):
        with self.assertRaises(ValueError):
            self.run_audit([self.view], expected_views=["a", "b"])
        with self.assertRaises(ValueError):
            self.run_audit([self.view, self.view])
        with self.assertRaises(ValueError):
            self.run_audit([dict(self.view, render_ids="part.png")])
        Image.new("L", (2, 2)).save(self.root / "small.png")
        with self.assertRaises(ValueError):
            self.run_audit([dict(self.view, render_ids="small.png")])
