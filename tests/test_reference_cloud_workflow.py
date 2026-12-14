"""Exercise the same registered view and sparse cloud through three camera formats."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from textwrap import dedent
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS


@unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to exercise camera and cloud import")
class ReferenceCloudWorkflowTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def command(self, args):
        result = subprocess.run(args, capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def blender(self, script, *args, scene=None):
        command = [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec"]
        if scene is not None:
            command.append(str(scene))
        self.command([*command, "--python-exit-code", "1", "-P", str(script), "--", *map(str, args)])

    def test_producers_share_pose_cloud_and_independent_landmark_projection(self):
        photo = self.root / "front.png"
        Image.new("RGB", (96, 80), "gray").save(photo)
        colmap = self.root / "sparse"
        colmap.mkdir()
        (colmap / "cameras.txt").write_text("1 PINHOLE 96 80 96 96 48 40\n")
        xmp = self.root / "front.xmp"
        xmp.write_text('''<x xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
                          xmlns:c="http://www.capturingreality.com/ns/xcr/1.1#">
          <rdf:Description c:DistortionModel="perspective" c:Position="1 2 3" c:FocalLength35mm="36">
            <c:Rotation>1 0 0 0 1 0 0 0 1</c:Rotation>
          </rdf:Description></x>''')
        xml = self.root / "cameras.xml"
        xml.write_text('''<document><chunk><sensors><sensor id="0" type="frame">
          <calibration class="adjusted"><resolution width="96" height="80"/><f>96</f></calibration>
          </sensor></sensors><cameras><camera id="0" label="front" sensor_id="0">
          <transform>1 0 0 1 0 1 0 2 0 0 1 3 0 0 0 1</transform>
          </camera></cameras></chunk></document>''')
        xyz = np.array([[1, 2, 7], [1, 3, 7], [2, 2, 7], [0, 1, 8]])
        pixels = np.array([[48, 40], [48, 64], [72, 40], [28.8, 20.8]])
        pose = "1 1 0 0 0 -1 -2 -3 1 front.png\n"
        tracks = " ".join(f"{u} {v} {i}" for i, (u, v) in enumerate(pixels, 1))
        (colmap / "images.txt").write_text(pose + tracks + "\n")
        (colmap / "points3D.txt").write_text("\n".join(
            f"{i} {x} {y} {z} 255 255 255 0" for i, (x, y, z) in enumerate(xyz, 1)
        ) + "\n")
        ply = self.root / "points.ply"
        ply.write_text("ply\nformat ascii 1.0\nelement vertex 4\nproperty float x\n"
                       "property float y\nproperty float z\nend_header\n"
                       + "\n".join(" ".join(map(str, p)) for p in xyz) + "\n")
        npz = self.root / "points.npz"
        np.savez(npz, xyz=xyz)
        frame = self.root / "frame.json"
        frame.write_text(json.dumps({"world_from_source": [[0, -2, 0, 3], [2, 0, 0, -4],
                                                            [0, 0, 2, 1], [0, 0, 0, 1]]}))
        working = np.column_stack((3 - 2 * xyz[:, 1], 2 * xyz[:, 0] - 4, 1 + 2 * xyz[:, 2]))
        observations = self.root / "observations.json"
        observations.write_text(json.dumps(np.column_stack((working, pixels)).tolist()))

        outputs = []
        for format_, source, reference in (
            ("colmap", colmap, ["--colmap-points", colmap / "points3D.txt", "--colmap-tracks", colmap / "images.txt"]),
            ("realityscan", xmp, ["--reference-cloud", ply, "--observations", observations]),
            ("metashape", xml, ["--reference-cloud", npz, "--observations", observations]),
        ):
            with self.subTest(format=format_):
                bundle = self.root / format_
                self.command([sys.executable, str(SKILL_SCRIPTS / "cameras" / "prepare_camera.py"), format_,
                              str(source), str(photo), str(bundle)])
                blend, report = self.root / f"{format_}.blend", self.root / f"{format_}.json"
                self.blender(SKILL_SCRIPTS / "cameras" / "blender_camera.py", bundle / "camera.json",
                             "--world-frame", frame, *reference, "--save", blend,
                             "--report", report, "--max-p95-px", .01)
                result = json.loads(report.read_text())
                self.assertTrue(result["accepted"])
                self.assertLess(result["p95_px"], .01)
                self.assertEqual(result["visible_in_frustum"], len(xyz))
                if format_ == "colmap":
                    self.assertIn("imported Blender vertices", result["observations_source"])
                else:
                    self.assertIn("supplied landmarks", result["reference_cloud_check"])
                outputs.append(blend)

        verify = self.root / "verify.py"
        verify.write_text(dedent("""
            import bpy, sys
            from mathutils import Vector
            expected = {(-1, -2, 15), (-3, -2, 15), (-1, 0, 15), (1, -4, 17)}
            for path in sys.argv[sys.argv.index('--') + 1:]:
                bpy.ops.wm.open_mainfile(filepath=path)
                cam = bpy.context.scene.camera
                assert (cam.matrix_world.translation - Vector((-1, -2, 7))).length < 1e-5
                cloud, = [c for c in bpy.data.collections if c.name.startswith('Reference only')]
                obj, = cloud.objects
                assert cloud.hide_render and obj.hide_render and not obj.hide_viewport
                got = {tuple(round(f, 5) for f in obj.matrix_world @ v.co) for v in obj.data.vertices}
                assert got == expected, got
        """))
        self.blender(verify, *outputs)
