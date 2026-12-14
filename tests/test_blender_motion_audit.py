"""Check motion sampling with a saved Blender assembly and the public CLI."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from skill_paths import SKILL_SCRIPTS


SETUP = """
import bpy, sys
scene = bpy.context.scene
leaf = scene.objects['Cube']
leaf.name = 'Sliding panel'
leaf.scale = (.6, .5, .5)
bpy.ops.object.empty_add()
root = bpy.context.object
root.name = 'Slide'
leaf.parent = root
for frame, x in [(1, -4), (2, 4)]:
    root.location.x = x
    root.keyframe_insert(data_path='location', frame=frame)
bpy.ops.curve.primitive_bezier_curve_add(location=(0, 0, 2))
handle = bpy.context.object
handle.name = 'Handle'
handle.data.bevel_depth = .02
handle.parent = root
for name, position in [('Stop', (0, .5, 0)), ('Clear', (0, 3, 0))]:
    bpy.ops.mesh.primitive_cube_add(size=.8, location=position)
    bpy.context.object.name = name
scene.frame_set(2)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""


@unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to exercise motion sampling")
class BlenderMotionAuditTest(unittest.TestCase):
    def test_intermediate_pose_and_incomplete_selections(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Assembly fixture.blend"
            blender = [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec"]
            result = subprocess.run(
                [*blender, "--python-exit-code", "2", "--python-expr", SETUP, "--", str(path)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            digest = hashlib.sha256(path.read_bytes()).digest()
            script = SKILL_SCRIPTS / "scene" / "blender_motion_audit.py"
            for name, expected in (("Stop", 1), ("Clear", 0), ("Missing", 2), ("Sliding panel", 2)):
                with self.subTest(against=name):
                    out = path.parent / f"{name}.json"
                    result = subprocess.run(
                        [*blender, str(path), "--python-exit-code", "2", "-P", str(script), "--",
                         "--moving", "Slide", "--against", name, "--frames", "1", "2",
                         "--out", str(out)], capture_output=True, text=True, timeout=60,
                    )
                    self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                    if expected == 2:
                        self.assertFalse(out.exists())
                        continue
                    data = json.loads(out.read_bytes())
                    self.assertEqual(data["samples"], 3)
                    self.assertCountEqual(data["moving"], ["Sliding panel", "Handle"])
                    self.assertEqual(data["contacts"], [] if name == "Clear" else [
                        {"moving": "Sliding panel", "against": "Stop", "frames": [1.5]}
                    ])
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), digest)
