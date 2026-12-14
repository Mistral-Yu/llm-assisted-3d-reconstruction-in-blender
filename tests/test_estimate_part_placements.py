"""Regression checks for mask-to-track placement proposals."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from alignment.estimate_part_placements import estimate


class PartPlacementTest(unittest.TestCase):
    def test_agreement_crop_resize_conflicting_tracks_and_unknown_part(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pose = "1 0 0 0 0 0 0 1"
            (root / "images.txt").write_text(
                f"1 {pose} front.jpg\n4.5 4.5 7 5.5 4.5 9 6.5 4.5 11 7.5 4.5 8 8.5 4.5 20 4 4 -1\n"
                f"2 {pose} side.jpg\n2.5 2.5 7 3.5 2.5 9 4.5 2.5 11 5.5 2.5 8\n"
            )
            (root / "points3D.txt").write_text(
                "7 1 2 3 0 0 0 0.2\n9 3 4 5 0 0 0 0.3\n11 5 6 7 0 0 0 0.4\n"
                "8 99 99 99 0 0 0 0.1\n20 88 88 88 0 0 0 0.1\n"
            )
            front = {"schema": 1, "name": "front.jpg", "source_format": "colmap",
                     "size": [6, 5], "resize": [1, 1], "crop": [4, 3, 6, 5]}
            side = {"schema": 1, "name": "side.jpg", "source_format": "colmap",
                    "size": [6, 5], "resize": [.5, .5], "crop": [0, 0, 12, 10]}
            for label, camera in (("front", front), ("side", side)):
                (root / f"{label}.json").write_text(json.dumps(camera))
                mask = np.zeros((5, 6), dtype=np.uint8)
                mask[1, :4] = 255
                Image.fromarray(mask).save(root / f"{label}-vase.png")
                extra = np.zeros_like(mask)
                left = 3 if label == "front" else 4
                extra[1, left:5] = 255
                Image.fromarray(extra).save(root / f"{label}-other.png")
            (root / "alignment.json").write_text(json.dumps({
                "world_from_source": [[2, 0, 0, 1], [0, 2, 0, 0], [0, 0, 2, 0], [0, 0, 0, 1]],
            }))
            manifest = root / "manifest.json"
            data = {
                "alignment": "alignment.json",
                "parts": {"vase": {"label": "Vase"}, "other": {"label": "Other"}},
                "views": [
                    {"camera": f"{key}.json", "masks": {
                        "vase": f"{key}-vase.png", "other": f"{key}-other.png",
                    }} for key in ("front", "side")
                ],
            }
            manifest.write_text(json.dumps(data))
            report = estimate(manifest, root)
            vase, other = report["parts"]
            self.assertEqual(vase["status"], "provisional")
            self.assertEqual(vase["supporting_tracks"], 3)
            self.assertEqual([view["mask_tracks"] for view in vase["views"]], [4, 4])
            self.assertEqual(vase["view_pairs"], [{"views": ["front.jpg", "side.jpg"],
                                                 "shared_mask_tracks": 4,
                                                 "supporting_tracks": 3}])
            self.assertEqual(vase["anchor"]["xyz"], [7, 8, 10])
            self.assertEqual(vase["observed_extent"]["max_xyz"], [11, 12, 14])
            self.assertEqual(other["status"], "unresolved")
            self.assertIsNone(other["anchor"])
            self.assertEqual(len(other["views"]), 2)

            data["views"][1]["role"] = "test"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "fitting or review"):
                estimate(manifest, root)
