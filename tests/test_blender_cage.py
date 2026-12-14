"""Exercise the wire image itself, including occlusion and the absence of tessellation diagonals."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image


from skill_paths import SKILL_SCRIPTS


@unittest.skipUnless(
    os.environ.get("BLENDER_BIN"), "set BLENDER_BIN for the Cycles cage test"
)
class CageRenderTest(unittest.TestCase):
    def test_visible_cage_edge_and_occluder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            setup = root / "fixture.py"
            setup.write_text(
                "import bpy\n"
                "bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()\n"
                "m=bpy.data.meshes.new('two quads')\n"
                "m.from_pydata([(-2,-1,0),(0,-1,0),(2,-1,0),(-2,1,0),(0,1,0),(2,1,0)],[],"
                "[(0,1,4,3),(1,2,5,4)])\n"
                "ob=bpy.data.objects.new('Cage',m); bpy.context.scene.collection.objects.link(ob)\n"
                "parts=bpy.data.collections.new('Parts'); bpy.context.scene.collection.children.link(parts)\n"
                "parts.objects.link(ob)\n"
                "ref=bpy.data.collections.new('Reference'); parts.children.link(ref); ref.hide_render=True\n"
                "copy=ob.copy(); ref.objects.link(copy); copy.location=(-.6,0,.4)\n"
                "sub=ob.modifiers.new('Smoothing','SUBSURF'); sub.render_levels=2\n"
                "bpy.ops.mesh.primitive_plane_add(size=0.6,location=(0,.5,.3))\n"
                "bpy.ops.object.camera_add(location=(0,0,5),rotation=(0,0,0))\n"
                "s=bpy.context.scene; s.camera=bpy.context.object; s.camera.data.type='ORTHO'\n"
                "s.camera.data.ortho_scale=5; s.render.resolution_x=s.render.resolution_y=160\n"
                "s.render.resolution_percentage=100\n"
            )
            out = root / "cage.png"
            cli = SKILL_SCRIPTS / "scene" / "blender_cage.py"
            result = subprocess.run(
                [
                    os.environ["BLENDER_BIN"],
                    "-b",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "-P",
                    str(setup),
                    "-P",
                    str(cli),
                    "--",
                    str(out),
                    "--collection",
                    "Parts",
                    "--line-px",
                    "2",
                ],
                text=True,
                capture_output=True,
                check=False,
                timeout=120,
            )
            self.assertEqual(
                result.returncode, 0, result.stdout[-3000:] + result.stderr[-800:]
            )
            rgba = np.asarray(Image.open(out).convert("RGBA"))
            ink = (rgba[:, :, :3].max(2) < 150) & (rgba[:, :, 3] > 200)
            self.assertTrue(ink[93:99, 78:82].any(), "visible shared edge missing")
            self.assertFalse(
                ink[62:67, 78:82].any(), "hidden edge drawn through occluder"
            )
            self.assertFalse(
                ink[62:101, 23:71].any(), "spurious diagonals inside a quad"
            )
