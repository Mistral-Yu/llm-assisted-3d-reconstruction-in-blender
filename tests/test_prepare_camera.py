import argparse
from contextlib import redirect_stderr
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from cameras.prepare_camera import (
    colmap,
    metashape,
    prepare,
    realityscan,
    rectify,
    source_pixels,
)


class CameraTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.photo = self.dir / "shot.png"
        grid = np.arange(80 * 60, dtype=np.uint8).reshape(60, 80)
        Image.fromarray(grid).save(self.photo)
        (self.dir / "cameras.txt").write_text("7 PINHOLE 80 60 52 51 36 29\n")
        (self.dir / "images.txt").write_text(
            "# pose records\n1 1 0 0 0 0 0 0 7 first.png\n\n"
            "9 1 0 0 0 1 2 3 7 shot.png\n11 12 42\n"
        )

    def args(self, **updates):
        params = {
            "format": "colmap",
            "source": self.dir,
            "image": self.photo,
            "out": self.dir / "view",
            "name": None,
            "source_size": None,
            "crop": None,
            "resized_input": False,
            "orientation": None,
            "metashape_frame": "local",
        }
        return argparse.Namespace(**(params | updates))

    def test_pose_only_colmap_text_reports_missing_points_row(self):
        images = self.dir / "images.txt"
        first = "1 1 0 0 0 0 0 0 7 first.png\n"
        second = "9 1 0 0 0 1 2 3 7 shot.png\n"
        for invalid, label in ((first + second, "shot.png"), (first, "first.png")):
            with self.subTest(text=invalid, label=label):
                images.write_text(invalid)
                with self.assertRaisesRegex(ValueError, "needs a POINTS2D row"):
                    colmap(self.dir, label)
        images.write_text(first + "\n" + second + "\n")
        _, intrinsics, _, _ = colmap(self.dir, "shot.png")
        self.assertEqual(intrinsics, (52, 51, 36, 29))

    def test_scalar_first_quaternion_world_to_camera_convention(self):
        half = np.sqrt(0.5)
        (self.dir / "images.txt").write_text(
            f"9 {half} 0 0 {half} 1 2 3 7 shot.png\n\n"
        )
        _, _, _, pose = colmap(self.dir, "shot.png")
        np.testing.assert_allclose(pose, [
            [0, -1, 0, -2], [-1, 0, 0, 1], [0, 0, -1, -3], [0, 0, 0, 1],
        ], atol=1e-10)

    def test_identity_frame(self):
        prepare(self.args())
        view = self.dir / "view"
        result = json.loads((view / "camera.json").read_text())
        self.assertFalse(result["rectified"])
        self.assertFalse((view / "exclude.png").exists())
        with Image.open(self.photo) as a, Image.open(view / "photo.png") as b:
            np.testing.assert_array_equal(np.asarray(a.convert("RGB")), np.asarray(b))
        np.testing.assert_allclose(
            np.array(result["camera_to_world_blender"])[:3, 3], [-1, -2, -3]
        )

    def test_renamed_photo_warns_without_blocking(self):
        with redirect_stderr(io.StringIO()) as warning:
            prepare(self.args(name="first.png"))
        data = json.loads((self.dir / "view/camera.json").read_bytes())
        self.assertIn("check pairing", warning.getvalue())
        self.assertFalse(data["basename_matches"])
        self.assertEqual(data["source_filename"], self.photo.name)

    def test_relative_registered_name_preserves_directory(self):
        (self.dir / "images.txt").write_text("1 1 0 0 0 0 0 0 7 sub/shot.png\n\n")
        with redirect_stderr(io.StringIO()) as warning:
            prepare(self.args(name="sub/shot.png"))
        data = json.loads((self.dir / "view/camera.json").read_bytes())
        self.assertTrue(data["basename_matches"])
        self.assertEqual(data["name"], "sub/shot.png")
        self.assertEqual(warning.getvalue(), "")

    def test_known_crop_and_resize(self):
        Image.new("RGB", (20, 15)).save(self.photo)
        prepare(self.args(crop=[6, 5, 40, 30], resized_input=True))
        result = json.loads((self.dir / "view/camera.json").read_text())
        np.testing.assert_allclose(result["intrinsics"], [26, 25.5, 15, 12])

    def test_bad_size_and_no_overwrite(self):
        Image.new("RGB", (8, 6)).save(self.photo)
        with self.assertRaisesRegex(ValueError, "calibrated region"):
            prepare(self.args())
        prepare(self.args(resized_input=True))
        with self.assertRaises(FileExistsError):
            prepare(self.args(resized_input=True))

    def test_stored_and_upright_exif_keep_calibrated_pixels(self):
        raw = np.arange(7 * 11, dtype=np.uint8).reshape(7, 11)
        # Order is the EXIF orientation order. Images are asymmetric to detect flips.
        expected = [
            raw,
            np.fliplr(raw),
            np.flip(raw),
            np.flipud(raw),
            raw.T,
            np.rot90(raw, -1),
            np.flip(raw.T),
            np.rot90(raw),
        ]
        for tag, upright in enumerate(expected, 1):
            exif = Image.Exif()
            exif[274] = tag
            Image.fromarray(raw).save(self.photo, exif=exif)
            for mode, ref in [("stored", raw), ("upright", upright)]:
                h, w = ref.shape
                (self.dir / "cameras.txt").write_text(f"7 PINHOLE {w} {h} 21 20 3 2\n")
                dst = self.dir / f"view-{tag}-{mode}"
                prepare(self.args(orientation=mode, out=dst))
                with Image.open(dst / "photo.png") as img:
                    np.testing.assert_array_equal(np.asarray(img)[:, :, 0], ref)
                    self.assertEqual(img.getexif().get(274, 1), 1)
            if tag > 1:
                with self.assertRaisesRegex(ValueError, "nontrivial EXIF"):
                    prepare(self.args())

    def test_optional_warp_and_invalid_border(self):
        (self.dir / "cameras.txt").write_text("7 SIMPLE_RADIAL 80 60 50 40 30 0.25\n")
        prepare(self.args())
        result = json.loads((self.dir / "view/camera.json").read_text())
        self.assertTrue(result["rectified"])
        with Image.open(self.dir / "view/exclude.png") as mask:
            self.assertEqual(mask.getpixel((0, 0)), 255)
            self.assertEqual(mask.getpixel((40, 30)), 0)
        # Positive radial distortion samples farther from the principal point.
        u, v = source_pixels(
            np.array([0.4]), np.array([0.0]), [50, 50, 40, 30], {"k1": 0.25}
        )
        self.assertAlmostEqual(u[0], 60.8)
        self.assertAlmostEqual(v[0], 30)
        gradient = np.tile(np.arange(80, dtype=np.uint8), (60, 1))
        image = np.stack([gradient] * 3, axis=-1)
        corrected, _ = rectify(image, [50, 50, 40.5, 30.5], {"k1": 0.25})
        self.assertEqual(int(corrected[30, 60, 0]), 61)

    def test_folded_lens_and_rational_pole_do_not_produce_a_scored_view(self):
        for model, message in [
            ("SIMPLE_RADIAL 80 60 40 40 30 -0.8", "folds"),
            ("FULL_OPENCV 80 60 40 40 40 30 0 0 0 0 0 -2 0 0", "pole|folds"),
        ]:
            (self.dir / "cameras.txt").write_text(f"7 {model}\n")
            with self.assertRaisesRegex(ValueError, message):
                prepare(self.args())
            self.assertFalse((self.dir / "view").exists())

    def test_rational_camera_against_opencv_projection(self):
        # Fixed reference from cv2.projectPoints. OpenCV is not a test dependency.
        (self.dir / "cameras.txt").write_text(
            "7 FULL_OPENCV 960 720 850 780 481 365 .22 -.13 .013 -.011 .06 .12 -.09 .045\n"
        )
        _, k, d, _ = colmap(self.dir, "shot.png")
        u, v = source_pixels(np.array([0.32, -0.64]), np.array([-0.43, 0.27]), k, d)
        np.testing.assert_allclose(
            np.column_stack((u, v)),
            [[752.17938733, 30.21272039], [-100.19773392, 593.14649704]],
            atol=1e-7,
            rtol=0,
        )

    def test_realityscan_rotation_storage_and_model_guard(self):
        ns = "http://www.capturingreality.com/ns/xcr/1.1#"
        path = self.dir / "shot.xmp"
        xml = f'''<x xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:c="{ns}">
        <rdf:Description c:DistortionModel="brown3" c:Position="2 3 4" c:AspectRatio="1"
        c:FocalLength35mm="36" c:PrincipalPointU="0.01" c:PrincipalPointV="0">
        <c:Rotation>0 -1 0 1 0 0 0 0 1</c:Rotation><c:DistortionCoeficients>0.1 0 0 0 0 0</c:DistortionCoeficients>
        </rdf:Description></x>'''
        path.write_text(xml)
        _, k, d, pose = realityscan(path, (100, 80))
        np.testing.assert_allclose(k, [100, 100, 51, 40])
        np.testing.assert_allclose(np.array(pose)[:3, 2], [0, 0, -1])
        np.testing.assert_allclose(np.array(pose)[:3, 3], [2, 3, 4])
        self.assertEqual(d["k1"], 0.1)
        path.write_text(xml.replace("brown3", "division"))
        with self.assertRaisesRegex(ValueError, "unsupported"):
            realityscan(path, (100, 80))

    def test_metashape_rig_and_chunk_only_once(self):
        path = self.dir / "cams.xml"
        sim = "<transform><scale>2</scale><rotation>1 0 0 0 1 0 0 0 1</rotation><translation>10 0 0</translation></transform>"
        path.write_text(f"""<document><chunk><sensors><sensor id="2" type="frame" master_id="0">
        <location>1 0 0</location><rotation>1 0 0 0 1 0 0 0 1</rotation>
        <calibration class="adjusted"><resolution width="80" height="60"/><f>50</f><p1>0.01</p1><p2>-0.02</p2></calibration>
        </sensor></sensors><components><component id="1">{sim}</component></components><cameras>
        <camera id="0" sensor_id="0" label="master"><transform>0 -1 0 1 1 0 0 2 0 0 1 3 0 0 0 1</transform></camera>
        <camera id="1" master_id="0" component_id="1" label="slave" sensor_id="2"/>
        </cameras>{sim}</chunk></document>""")
        _, _, d, m = metashape(path, "slave", "export")
        np.testing.assert_allclose(np.array(m)[:3, 3], [12, 6, 6])
        self.assertEqual((d["p1"], d["p2"]), (-0.02, 0.01))

    def test_unsupported_camera_and_missing_label(self):
        (self.dir / "cameras.txt").write_text("7 FOV 80 60 52 51 36 29 0.5\n")
        with self.assertRaisesRegex(ValueError, "unsupported COLMAP"):
            colmap(self.dir, "shot.png")
        with self.assertRaisesRegex(ValueError, "not registered"):
            colmap(self.dir, "absent.png")


if __name__ == "__main__":
    unittest.main()
