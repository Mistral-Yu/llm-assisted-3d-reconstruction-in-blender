"""Set BLENDER_BIN to run the actual Cycles/EXR/integer PNG round trip."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image


from skill_paths import SKILL_SCRIPTS


@unittest.skipUnless(
    os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to exercise Cycles"
)
class BlenderPartIDsTest(unittest.TestCase):
    def test_visible_indices_and_unmapped_occluder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "setup.py").write_text(
                "import bpy\n"
                "bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()\n"
                "for name, size, co in [('base', 4, (0,0,0)), ('knob', 1.5, (0,0,1)), "
                "('occluder', .4, (.5,0,2))]:\n"
                "    bpy.ops.mesh.primitive_plane_add(size=size, location=co)\n"
                "    bpy.context.object.name = name\n"
                "bpy.ops.object.camera_add(location=(0,0,5), rotation=(0,0,0))\n"
                "cam=bpy.context.object; cam.name='front'; cam.data.type='ORTHO'; cam.data.ortho_scale=6\n"
                "s=bpy.context.scene; s.camera=cam; s.render.resolution_x=s.render.resolution_y=64\n"
                "s.render.resolution_percentage=100; s.cycles.samples=1\n"
            )
            manifest = {
                "parts": {
                    "base": {"index": 301, "objects": ["base"]},
                    "knob": {"index": 7, "objects": ["knob"]},
                },
                "views": [{"id": "front", "camera": "front", "render_ids": "ids.png", "render_positions": "xyz.npz"}],
            }
            (root / "audit.json").write_text(json.dumps(manifest))
            exporter = (
                SKILL_SCRIPTS / "inspection" / "blender_part_ids.py"
            )
            r = subprocess.run(
                [
                    os.environ["BLENDER_BIN"],
                    "-b",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "-P",
                    str(root / "setup.py"),
                    "-P",
                    str(exporter),
                    "--",
                    str(root / "audit.json"),
                ],
                capture_output=True,
                check=False,

                text=True,
                timeout=120,
            )
            self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-1000:])
            with Image.open(root / "ids.png") as im:
                ids = np.asarray(im)
            with np.load(root / "xyz.npz") as data:
                xyz = data["xyz"]
            self.assertEqual(xyz.shape, (np.count_nonzero(ids), 3))
            np.testing.assert_allclose(xyz[:, 2], (ids[ids > 0] == 7).astype(float), atol=1e-5)
            Image.new("L", (64, 64), 0).save(root / "photo.png")
            Image.fromarray((ids == 7).astype("uint8") * 255).save(root / "render.png")
            manifest["views"][0].update(photo="photo.png", render="render.png", role="fit")
            (root / "audit.json").write_text(json.dumps(manifest))
            audit = subprocess.run([sys.executable, str(SKILL_SCRIPTS / "inspection" / "audit_parts.py"),
                                    str(root / "audit.json"), "--world-cell", "0.5"],
                                   capture_output=True, check=True)
            regions = json.loads(audit.stdout)["world_errors"]["by_role"]["fit"]["regions"]
            self.assertEqual(regions["delta_e_ok"][0]["objects"], ["knob"])
            self.assertEqual(regions["abs_delta_l"][0]["objects"], ["knob"])
            cells = regions["rgb_mae"]
            self.assertEqual(cells[0]["objects"], ["knob"])
            self.assertLessEqual(cells[0]["min_xyz"][2], 1)
            self.assertGreaterEqual(cells[0]["max_xyz"][2], 1)
            self.assertEqual(set(np.unique(ids)), {0, 7, 301})
            self.assertEqual([int(ids[32, x]) for x in (1, 17, 32, 37)], [0, 301, 7, 0])

    def test_calibrated_views_apply_their_own_raster_and_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "setup.py").write_text(
                "import bpy\n"
                "bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()\n"
                "bpy.ops.mesh.primitive_plane_add(size=.8)\n"
                "bpy.context.object.name = 'panel'\n"
                "bpy.ops.object.camera_add(location=(0,0,5))\n"
                "cam=bpy.context.object; cam.name='legacy'; cam.data.type='ORTHO'; cam.data.ortho_scale=2\n"
                "s=bpy.context.scene; s.camera=cam; s.cycles.samples=1\n"
                "s.render.resolution_x=48; s.render.resolution_y=36; s.render.resolution_percentage=100\n"
            )
            cases = {
                "front": ([64, 40], [50, 42, 19, 14]),
                "side": ([80, 52], [50, 60, 57, 35]),
            }
            views = []
            for name, (size, intrinsics) in cases.items():
                (root / f"{name}.json").write_text(json.dumps({
                    "schema": 1,
                    "name": name,
                    "size": size,
                    "intrinsics": intrinsics,
                    "camera_to_world_blender": [
                        [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 5], [0, 0, 0, 1],
                    ],
                }))
                views.append({
                    "id": name, "camera_bundle": f"{name}.json", "render_ids": f"{name}.png",
                })
            views.append({"id": "old", "camera": "legacy", "render_ids": "legacy.png"})
            views.append({"id": "visual", "registration": "visual_only",
                          "camera": "legacy", "render_ids": "visual.png"})
            (root / "audit.json").write_text(json.dumps({
                "parts": {"panel": {"index": 42, "objects": ["panel"]}},
                "views": views,
            }))
            exporter = SKILL_SCRIPTS / "inspection" / "blender_part_ids.py"
            result = subprocess.run(
                [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--python-exit-code", "1",
                 "-P", str(root / "setup.py"), "-P", str(exporter), "--", str(root / "audit.json")],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-1000:])
            for name, (size, (_, _, cx, cy)) in cases.items():
                with self.subTest(name=name), Image.open(root / f"{name}.png") as image:
                    self.assertEqual(image.size, tuple(size))
                    y, x = np.where(np.asarray(image) == 42)
                    self.assertAlmostEqual((x + .5).mean(), cx, delta=1)
                    self.assertAlmostEqual((y + .5).mean(), cy, delta=1)
            self.assertFalse((root / "visual.png").exists())
            with Image.open(root / "legacy.png") as image:
                self.assertEqual(image.size, (48, 36))
