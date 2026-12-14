"""Run three audit regressions in Blender with synthetic production scenes."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from textwrap import dedent
import unittest

import numpy as np

from skill_paths import SKILL_SCRIPTS


@unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to exercise the audit")
class BlenderAuditRegressionTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def blender(self, script, *args, scene=None, code=None):
        if code is not None:
            script = self.root / script
            script.write_text(dedent(code))
        command = [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec"]
        if scene is not None:
            command.append(str(scene))
        return subprocess.run(
            [*command, "--python-exit-code", "1", "-P", str(script), "--", *map(str, args)],
            capture_output=True, text=True, timeout=90,
        )

    def test_uv_modifier_dependency_is_detected_without_altering_source(self):
        stable = self.root / "stable.blend"
        dependent = self.root / "dependent.blend"
        result = self.blender("prepare_uv.py", stable, dependent, code="""
            import bpy
            import sys

            stable, dependent = sys.argv[-2:]
            scene = bpy.context.scene
            production = bpy.data.collections.new("Production")
            references = bpy.data.collections.new("References")
            scene.collection.children.link(production)
            scene.collection.children.link(references)
            cube = bpy.data.objects["Cube"]
            assert cube.data.uv_layers.active is not None
            production.objects.link(cube)
            anchor = bpy.data.objects.new("Anchor", None)
            source = bpy.data.objects.new("Reference", None)
            production.objects.link(anchor)
            references.objects.link(source)
            source.location = (.25, .125, 0)
            bpy.ops.wm.save_as_mainfile(filepath=stable)
            warp = cube.modifiers.new("Reference UV warp", "UV_WARP")
            warp.object_from = source
            warp.object_to = anchor
            bpy.ops.wm.save_as_mainfile(filepath=dependent)
        """)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for source, expected, names in (
            (stable, "independent_geometry", []), (dependent, "changed", ["Cube"]),
        ):
            with self.subTest(scene=source.name):
                original = hashlib.sha256(source.read_bytes()).hexdigest()
                out = source.with_suffix(".json")
                result = self.blender(
                    SKILL_SCRIPTS / "scene" / "blender_reference_audit.py",
                    "--asset", "Production", "--reference", "References", "--out", out, scene=source,
                )
                self.assertTrue(out.exists(), result.stdout + result.stderr)
                report = json.loads(out.read_text())
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original)
                self.assertEqual(report["status"], expected, result.stdout + result.stderr)
                self.assertEqual(report["changed_objects"], names)
                self.assertEqual(result.returncode, int(expected == "changed"))

    def test_depth_uses_visible_surface_behind_near_clip_plane(self):
        result = self.blender("prepare_depth.py", self.root, code="""
            import bpy
            from pathlib import Path
            import sys

            root = Path(sys.argv[-1])
            bpy.data.objects.remove(bpy.data.objects["Cube"], do_unlink=True)
            bpy.ops.mesh.primitive_plane_add(size=10, location=(0, 0, 1))
            bpy.ops.wm.save_as_mainfile(filepath=str(root / "visible.blend"))
            bpy.ops.mesh.primitive_plane_add(size=10, location=(0, 0, 3.75))
            bpy.ops.wm.save_as_mainfile(filepath=str(root / "both.blend"))
        """)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        (self.root / "camera.json").write_text(json.dumps({
            "schema": 1, "name": "Front", "size": [48, 48], "intrinsics": [40, 40, 24, 24],
            "camera_to_world_blender": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 4], [0, 0, 0, 1]],
        }))
        np.savez(self.root / "depth.npz", depth=np.full((48, 48), 3), valid=np.ones((48, 48), bool))
        for name, scene, far, expected in (
            ("control", "visible", 3.1, 144), ("preclip", "both", 3.1, 144),
            ("far", "both", 2.9, 0),
        ):
            with self.subTest(case=name):
                manifest = self.root / "manifest.json"
                manifest.write_text(json.dumps({"views": [{
                    "camera": "camera.json", "depth": "depth.npz",
                    "depth_frame": "source", "clip": [0.5, far],
                }]}))
                output = self.root / name
                result = self.blender(SKILL_SCRIPTS / "scans" / "blender_mvs_audit.py", manifest, output,
                                      scene=self.root / f"{scene}.blend")
                report_path = output / "report.json"
                self.assertTrue(report_path.exists(), result.stdout + result.stderr)
                report = json.loads(report_path.read_text())
                view = report["views"][0]
                self.assertEqual(view["paired"], expected, result.stdout + result.stderr)
                self.assertEqual(result.returncode, int(not expected))
                if expected:
                    self.assertLess(view["p95_abs"], 1e-5)
                else:
                    with np.load(output / view["file"]) as depth:
                        self.assertTrue(np.isnan(depth["model_depth"]).all())

    def test_texture_patch_rejects_visible_conflict_but_ignores_invalid_views(self):
        out = self.root / "texels.json"
        result = self.blender("texture_patch.py", SKILL_SCRIPTS, out, code="""
            import json
            import sys
            from pathlib import Path

            import numpy as np

            scripts, out = sys.argv[-2:]
            sys.path.insert(0, scripts)
            from appearance.blender_texrecon import bake

            def observation(x, shade, valid=True):
                center = np.array([x, 0, 4])
                rotation = np.diag([1, -1, -1])
                return ({"intrinsics": [20, 20, 32, 32], "size": [64, 64]},
                        rotation, -rotation @ center, center, np.full((64, 64, 3), shade),
                        np.full((64, 64), valid), np.ones(3))

            points = np.array([[-1., -1., 0.], [1., -1., 0.], [-1., 1., 0.]])
            uvs = np.array([[[0., 0.], [1., 0.], [0., 1.]]])
            preferred = observation(0, .30)
            agreeing = observation(1, .32)
            disagreeing = observation(-1, .80)
            masked = observation(-1, .80, False)
            near_duplicate = observation(.001, .32)
            rows = {}
            for name, other in {
                "agree": [agreeing],
                "conflict": [agreeing, disagreeing],
                "masked": [agreeing, masked],
                "disagree": [disagreeing],
                "duplicate": [near_duplicate],
            }.items():
                patch, covered, *diagnostics = bake(
                    points, [(0, 1, 2)], uvs, [1], [preferred, *other], 32, .08, 5,
                )
                rows[name] = [covered, int(patch[:, :, 3].sum()),
                              int(diagnostics[0].sum()) if diagnostics else None]
            Path(out).write_text(json.dumps(rows))
        """)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        rows = json.loads(out.read_text())
        self.assertEqual(
            {case: counts[:2] for case, counts in rows.items()},
            {"agree": [528, 528], "conflict": [528, 0], "masked": [528, 528],
             "disagree": [528, 0], "duplicate": [528, 0]},
        )
        self.assertEqual(
            {case: counts[2] for case, counts in rows.items()},
            {"agree": 0, "conflict": 528, "masked": 0, "disagree": 528, "duplicate": 0},
        )
