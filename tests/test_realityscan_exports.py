"""Check camera CSV and model sidecar contracts without the producer installation."""

import argparse
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from cameras.inspect_realityscan_info import inspect
from cameras.prepare_camera import prepare, realityscan_csv


class RealityScanExportTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.cameras = self.root / "cameras.csv"

    def camera_csv(self, modern=False, *, k1=0, t1=0, t2=0, duplicate=False):
        names = ("yaw", "f_35mm", "px_norm", "py_norm") if modern else ("heading", "f", "px", "py")
        header = ("#name", "x", "y", "alt", names[0], "pitch", "roll", *names[1:],
                  "k1", "k2", "k3", "k4", "t1", "t2")
        row = ("photo, 1.png", 1, 2, -3, 90, 30, 30, 36, .1, -.04, k1, 0, 0, 0, t1, t2)
        with self.cameras.open("w", encoding="utf-8-sig", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(header)
            writer.writerow(row)
            if duplicate:
                writer.writerow(row)

    def test_old_and_new_csv_produce_the_same_calibrated_view(self):
        root3 = np.sqrt(3)
        # In an ENU basis, apply extrinsic roll about Y, pitch about X, then heading about -Z.
        expected = [
            [.25, root3 / 2, -root3 / 4, 1],
            [-root3 / 2, 0, -.5, 2],
            [-root3 / 4, .5, .75, -3],
            [0, 0, 0, 1],
        ]
        for modern in (False, True):
            with self.subTest(modern=modern):
                self.camera_csv(modern)
                image = self.root / "photo, 1.png"
                Image.new("RGB", (80, 100)).save(image)
                output = self.root / f"view-{modern}"
                prepare(argparse.Namespace(
                    format="realityscan-csv", source=self.cameras, image=image, out=output,
                    name=None, source_size=None, crop=None, resized_input=False,
                    orientation=None, metashape_frame="local", realityscan_csv_lens="pinhole",
                ))
                bundle = json.loads((output / "camera.json").read_text())
                self.assertEqual(bundle["intrinsics"], [100, 100, 50, 46])
                self.assertFalse(bundle["rectified"])
                np.testing.assert_allclose(bundle["camera_to_world_blender"], expected, atol=1e-12)

    def test_raw_csv_requires_known_brown_model_and_maps_tangential_terms(self):
        self.camera_csv(k1=.1, t1=.012, t2=-.024)
        with self.assertRaisesRegex(ValueError, "contains lens coefficients"):
            realityscan_csv(self.cameras, "photo, 1.png", (100, 80), "pinhole")
        _, _, distortion, _ = realityscan_csv(self.cameras, "photo, 1.png", (100, 80), "brown")
        self.assertEqual((distortion["k1"], distortion["p1"], distortion["p2"]), (.1, -.024, .012))

    def test_matches_one_exact_image(self):
        self.camera_csv(duplicate=True)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            realityscan_csv(self.cameras, "photo, 1.png", (100, 80), "pinhole")
        with self.assertRaisesRegex(ValueError, "not registered"):
            realityscan_csv(self.cameras, "1.png", (100, 80), "pinhole")

    def test_reads_sidecar_attribute_and_element_without_combining_export_settings(self):
        matrix = "1 0 0 4 0 1 0 -5 0 0 1 6 0 0 0 1"
        export = ('<ModelExport settingsAnchor="1 2 3" settingsRotation="10 20 30" '
                  'settingsScalex="1" settingsScaley="2" settingsScalez="3" />')
        for fragment in (f'<Model transformToModel="{matrix}"/>',
                         f'<Model><transformToModel>{matrix}</transformToModel></Model>'):
            sidecar = self.root / "model.obj.rsInfo"
            sidecar.write_text('<?xml version="1.0" encoding="UTF-8"?>' + fragment + export)
            report = inspect(sidecar)
            self.assertEqual(report["model"]["transformToModel"][1], [0, 1, 0, -5])
            self.assertEqual(report["export"]["settingsAnchor"], [1, 2, 3])
            self.assertEqual(report["export"]["settingsRotation"], [10, 20, 30])
            self.assertEqual(report["export"]["settingsScaley"], 2)
        profile = self.root / "profile.xml"
        profile.write_text(export)
        self.assertNotIn("model", inspect(profile))

    def test_modern_sidecar_preserves_xyz_scale_vector_and_format_uid(self):
        sidecar = self.root / "model.glb.rsInfo"
        sidecar.write_text('<ModelExport formatAndVersionUID="glb 000 " settingsScale="1 2 3" />')
        report = inspect(sidecar)
        self.assertEqual(report["export"]["settingsScale"], [1, 2, 3])
        self.assertEqual(report["export"]["formatAndVersionUID"], "glb 000 ")
        sidecar.write_text('<ModelExport settingsScale="1 2" />')
        with self.assertRaisesRegex(ValueError, "settingsScale must contain 3"):
            inspect(sidecar)

    def test_invalid_sidecar_matrix_is_rejected(self):
        sidecar = self.root / "bad.rcInfo"
        sidecar.write_text('<Model transformToModel="1 0 0 4 0 1 0 5 0 0 1 6 1 0 0 1"/>')
        with self.assertRaisesRegex(ValueError, "not an affine"):
            inspect(sidecar)
