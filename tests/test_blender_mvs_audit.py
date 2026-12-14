"""Exercise the MVS depth comparison and its no-overlap exit contract in Blender."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np


from skill_paths import SKILL_SCRIPTS


@unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to exercise MVS raycasting")
class BlenderMVSAuditTest(unittest.TestCase):
    def test_saved_npz_points_use_the_declared_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "camera.json").write_text(json.dumps({
                "schema": 1, "name": "front", "size": [16, 16],
                "intrinsics": [20, 20, 8, 8],
                "camera_to_world_blender": np.eye(4).tolist(),
            }))
            offset = 100_000_000
            (root / "alignment.json").write_text(json.dumps({"world_from_source": [
                [0, -2, 0, 2 * offset], [2, 0, 0, -2 * offset],
                [0, 0, 2, -2 * offset], [0, 0, 0, 1],
            ]}))
            source = [[offset + .125, offset + .25, offset + .5],
                      [offset + .75, offset + .5, offset + 1]]
            working = [[-.5, .25, 1], [-1, 1.5, 2]]
            script = SKILL_SCRIPTS / "scans" / "blender_mvs_audit.py"
            blender = [os.environ["BLENDER_BIN"], "-b", "--factory-startup",
                       "--disable-autoexec", "--python-exit-code", "1"]
            for frame, points in (("source", source), ("working", working)):
                with self.subTest(frame=frame):
                    np.savez(root / "points.npz", xyz=np.asarray(points, dtype=np.float64))
                    manifest = root / "views.json"
                    manifest.write_text(json.dumps({
                        "views": [{"camera": "camera.json"}], "alignment": "alignment.json",
                        "reference_geometry": "points.npz", "reference_frame": frame,
                    }))
                    out = root / frame
                    result = subprocess.run(
                        blender + ["-P", str(script), "--", str(manifest), str(out), "--reference-only"],
                        text=True, capture_output=True, timeout=120,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    inspect = (
                        "import bpy, json; "
                        "obj = bpy.data.collections['Reference only - MVS'].objects[0]; "
                        "print('POINTS ' + json.dumps([list(obj.matrix_world @ v.co) "
                        "for v in obj.data.vertices]))"
                    )
                    result = subprocess.run(
                        blender + [str(out / "inspection.blend"), "--python-expr", inspect],
                        text=True, capture_output=True, timeout=120,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    points_line = next(line for line in result.stdout.splitlines() if line.startswith("POINTS "))
                    np.testing.assert_allclose(json.loads(points_line.removeprefix("POINTS ")),
                                               working, atol=1e-7, rtol=0)

    def test_reports_compared_partial_and_unmeasurable_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, x in (("front", 0), ("offset", 20)):
                (root / f"{name}.json").write_text(json.dumps({
                    "schema": 1,
                    "name": name,
                    "size": [16, 16],
                    "intrinsics": [20, 20, 8, 8],
                    "camera_to_world_blender": [
                        [1, 0, 0, x], [0, 1, 0, 0], [0, 0, 1, 4], [0, 0, 0, 1],
                    ],
                }))
            np.savez(root / "depth.npz", depth=np.full((16, 16), 3), valid=np.ones((16, 16), bool))
            np.savez(root / "empty.npz", depth=np.full((16, 16), 3), valid=np.zeros((16, 16), bool))
            script = SKILL_SCRIPTS / "scans" / "blender_mvs_audit.py"
            variants = [
                ("compared", [("front", "depth")], [("compared", True)]),
                ("partial", [("front", "depth"), ("offset", "depth")],
                 [("compared", True), ("no_model_overlap", False)]),
                ("unmeasurable", [("offset", "depth"), ("front", "empty")],
                 [("no_model_overlap", False), ("no_reference_support", False)]),
            ]
            for label, views, expected in variants:
                with self.subTest(status=label):
                    manifest = root / f"{label}.json"
                    manifest.write_text(json.dumps({"views": [
                        {"camera": f"{name}.json", "depth": f"{depth}.npz", "depth_frame": "source"}
                        for name, depth in views
                    ]}))
                    out = root / label
                    command = [
                        os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec",
                        "--python-exit-code", "1", "-P", str(script), "--", str(manifest), str(out),
                    ]
                    result = subprocess.run(command, text=True, capture_output=True, timeout=120)
                    self.assertEqual(result.returncode, int(label == "unmeasurable"), result.stdout + result.stderr)
                    report = json.loads((out / "report.json").read_text())
                    self.assertEqual(report["status"], label)
                    actual = [(row["status"], bool(row["paired"])) for row in report["views"]]
                    self.assertEqual(actual, expected)
                    self.assertEqual(report["compared_views"], int(label != "unmeasurable"))
