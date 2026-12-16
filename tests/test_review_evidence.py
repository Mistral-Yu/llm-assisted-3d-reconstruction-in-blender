import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/llm-assisted-3d-reconstruction/scripts"))

from inspection.audit_parts import audit
from alignment.estimate_part_placements import estimate
from inspection.review_parts import review
from alignment.review_support_planes import annotate


class EvidenceReviewTests(unittest.TestCase):
    def test_missing_coverage_excludes_ignored_pixels_and_separates_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.new("RGB", (32, 32), "gray").save(root / "view.png")
            mask = np.zeros((32, 32), dtype=np.uint8)
            mask[8:16, 8:16] = 255
            ids = np.zeros_like(mask, dtype=np.uint16)
            ids[8:16, 8:16] = [1, 2, 2, 3, 4, 32000, 0, 5]
            Image.fromarray(mask).save(root / "ref.png")
            Image.fromarray(ids).save(root / "ids.png")
            Image.fromarray((ids == 5).astype(np.uint8) * 255).save(root / "out.png")
            parts = {f"part-{i}": {"index": i} for i in (1, 2, 3, 4, 5, 32000)}
            view = dict(id="one", role="fit", photo="view.png", render="view.png",
                        masks={"part-1": "ref.png"}, render_ids="ids.png", motion_exclude="out.png")
            path = root / "manifest.json"
            path.write_text(json.dumps(dict(parts=parts, views=[view])))
            scores = root / "scores.json"
            scores.write_text(json.dumps(audit(path)))
            review(path, scores, root / "check", 1, 1)
            row = json.loads((root / "check/review.json").read_text())["parts"][0]["candidates"][0]
            self.assertEqual(row["missing_px"], 48)
            self.assertEqual(row["missing_coverage"], {
                "other_parts": [{"part": "part-2", "pixels": 16},
                                {"part": "part-3", "pixels": 8},
                                {"part": "part-4", "pixels": 8}],
                "zero_id_px": 8, "remaining_px": 8})

    def test_support_uses_observed_tracks_and_rejects_reserved_views(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            photo = root / "source.jpg"
            Image.new("RGB", (160, 120)).save(photo)
            (root / "cameras.txt").write_text("1 PINHOLE 160 120 100 100 80 60\n")
            (root / "images.txt").write_text("1 1 0 0 0 0 0 0 1 source.jpg\n20 80 7 40 50 10\n")
            (root / "points3D.txt").write_text("7 0 0 0 0 0 0 0\n10 1 1 2 0 0 0 0\n")
            data = {"views": [{"image": photo.name, "photo": photo.name}],
                    "planes": [{"id": "candidate", "origin": [0, 0, 0],
                                "normal": [0, 0, 2], "tolerance": .05}]}
            path = root / "input.json"
            path.write_text(json.dumps(data))
            out = root / "output"
            annotate(root, path, out)
            result = json.loads((out / "review.json").read_text())
            self.assertEqual(result["status"], "visual_review_required")
            self.assertEqual(result["views"][0]["tracks"], {"candidate": 1})
            with Image.open(out / result["views"][0]["comparison"]) as sheet:
                self.assertGreater(sheet.getpixel((180, 102))[1], 100)
                self.assertLess(sheet.getpixel((200, 72))[1], 30)
            data["views"][0]["role"] = "test"
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                annotate(root, path, root / "reject")

    def test_support_plane_landmarks_share_the_prepared_photo_without_colmap(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "view"
            bundle.mkdir()
            Image.new("RGB", (160, 120)).save(bundle / "photo.png")
            (bundle / "camera.json").write_text(json.dumps({"schema": 1, "size": [160, 120]}))
            (root / "landmarks.json").write_text(json.dumps([
                [0, 1, 0, 20, 80], [1, 2, 3, 40, 50], [1, 2, 0, 170, 50],
            ]))
            data = {"views": [{"image": "side", "camera": "view/camera.json",
                               "observations": "landmarks.json"}],
                    "planes": [{"id": "surface", "origin": [0, 0, 0],
                                "normal": [0, 0, 1], "tolerance": .05}]}
            manifest = root / "input.json"
            manifest.write_text(json.dumps(data))
            out = root / "sheets"
            annotate(None, manifest, out)
            report = json.loads((out / "review.json").read_text())
            self.assertEqual(report["views"][0]["landmarks"], {"surface": 1})
            self.assertNotIn("tracks", report["views"][0])
            with Image.open(out / report["views"][0]["comparison"]) as sheet:
                self.assertGreater(sheet.getpixel((180, 102))[1], 100)
                self.assertLess(sheet.getpixel((200, 72))[1], 30)
            data["views"][0]["registration"] = "visual_only"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "visual_only"):
                annotate(None, manifest, root / "reject")
            data["parts"] = {}
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "visual_only"):
                estimate(manifest, root / "unused-sparse")

    def test_all_visual_rows_return_inventory_without_scores(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = root / "views.json"
            manifest.write_text(json.dumps({"parts": {}, "views": [{
                "id": "overview", "role": "review", "registration": "visual_only",
                "registration_note": "camera pose unresolved", "photo": "existing-photo.png",
                "render_ids": "old-id-render.png",
            }]}))
            helper = Path(audit.__code__.co_filename)
            result = subprocess.run([sys.executable, str(helper), str(manifest)],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("all views are visual-only", result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["full_frame"]["scored_views"], 0)
            self.assertEqual(report["full_frame"]["visual_only_views"], 1)
            self.assertEqual(report["views"][0]["registration_note"], "camera pose unresolved")

    def test_part_views_keep_test_reserved_and_use_valid_depth(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ("photo", "render"):
                Image.new("RGB", (64, 64), "gray").save(root / f"{name}.png")
            views = []
            for name, role, group, top, shift in (
                ("clipped", "review", "front", 0, 18),
                ("front", "review", "front", 12, 8),
                ("duplicate", "review", "front", 12, 7),
                ("side", "fit", "side", 12, 6),
                ("reserved", "test", "unseen", 12, 24),
            ):
                mask, ids = np.zeros((64, 64), dtype=np.uint8), np.zeros((64, 64), dtype=np.uint8)
                mask[top:top+24, 12:36] = 255
                ids[top:top+24, 12+shift:36+shift] = 1
                Image.fromarray(mask).save(root / f"{name}-mask.png")
                Image.fromarray(ids).save(root / f"{name}-ids.png")
                views.append({"id": name, "role": role, "group": group, "photo": "photo.png",
                              "render": "render.png", "render_ids": f"{name}-ids.png",
                              "masks": {"tray": f"{name}-mask.png"}})
            views.append({"id": "visual", "role": "review", "registration": "visual_only",
                          "photo": "unregistered-source.png"})
            front = views[1]
            front.update(review_depth="depth.npz", depth_tolerance=.1)
            np.savez(root / "depth.npz", x=np.array([24, 26, 28]), y=np.array([22]),
                     reference_depth=np.array([[2., 2., 2.]]), model_depth=np.array([[1., 3., np.nan]]))
            manifest = root / "audit.json"
            scores = root / "scores.json"
            data = {"parts": {"tray": {"index": 1}}, "views": views}
            manifest.write_text(json.dumps(data))
            measured = audit(manifest)
            self.assertEqual(measured["full_frame"]["visual_only_views"], 1)
            self.assertEqual(measured["full_frame"]["scored_views"], len(views) - 1)
            self.assertIsNone(measured["views"][-1]["ssim"])
            self.assertEqual(measured["views"][-1]["parts"], {})
            scores.write_text(json.dumps(measured))
            out = root / "sheets"
            review(manifest, scores, out, 1, 2)
            result = json.loads((out / "review.json").read_text())["parts"][0]
            self.assertEqual(result["selected"], ["front", "side"])
            self.assertEqual(result["surface_candidates"], ["front", "side"])
            rows = {r["view"]: r for r in result["candidates"]}
            self.assertNotIn("reserved", rows)
            self.assertNotIn("visual", rows)
            measured["views"][-1].pop("registration")
            scores.write_text(json.dumps(measured))
            with self.assertRaisesRegex(ValueError, "registration differ"):
                review(manifest, scores, root / "stale", 1, 2)
            self.assertIn("clipped", rows["clipped"]["flags"])
            self.assertEqual(rows["front"]["depth_samples"], 2)
            with Image.open(out / rows["front"]["sheet"]) as sheet:
                colors = {tuple(pixel) for pixel in np.asarray(sheet).reshape(-1, 3)}
            self.assertTrue({(255, 70, 40), (0, 180, 255), (255, 173, 37), (156, 105, 250)} <= colors)
            data["views"] = [views[2]]
            manifest.write_text(json.dumps(data))
            scores.write_text(json.dumps(audit(manifest)))
            review(manifest, scores, root / "one", 1, 2)
            single = json.loads((root / "one/review.json").read_text())["parts"][0]
            self.assertEqual(single["selected"], ["duplicate"])


if __name__ == "__main__":
    unittest.main()
