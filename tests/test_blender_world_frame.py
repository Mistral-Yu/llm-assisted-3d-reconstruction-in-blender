"""Exercise the bidirectional transform CLI with Blender and a selected hierarchy."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

from skill_paths import SKILL_SCRIPTS


FIXTURE = """\
import bpy
import sys
from mathutils import Euler
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
scene = bpy.context.scene
group = bpy.data.collections.new('Selected asset')
scene.collection.children.link(group)
def empty(name, collection, parent=None):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.parent = parent
    return obj
outside = empty('Outside', scene.collection)
outside.scale = (2, .75, 1.5)
outside.rotation_euler = Euler((.3, .1, .2))
root = empty('Asset', group, outside)
root.location = (1, 2, 3)
child = empty('Detail', scene.collection, root)
child.location = (2, -1, .25)
data = bpy.data.cameras.new('Shared')
data.type = 'ORTHO'
data.ortho_scale = 3.5
data.clip_start = .2
data.clip_end = 35
data.dof.focus_distance = 5
for name, collection in [('Inside camera', group), ('Outside camera', scene.collection)]:
    cam = bpy.data.objects.new(name, data)
    collection.objects.link(cam)
    cam.location = (0, 0, 3)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""

REPORT = """\
import bpy
import json
import sys
from pathlib import Path
objects = {}
for obj in bpy.context.scene.objects:
    row = {'matrix': [list(r) for r in obj.matrix_world]}
    if obj.type == 'CAMERA':
        data = obj.data
        row['camera'] = [data.lens, data.clip_start, data.clip_end, data.ortho_scale, data.dof.focus_distance]
    objects[obj.name] = row
Path(sys.argv[-1]).write_text(json.dumps(objects))
"""


@unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to test world-frame conversion")
class WorldFrameTest(unittest.TestCase):
    def test_forward_and_inverse_keep_scene_hierarchy_and_camera_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fixture, report = root/"fixture.py", root/"report.py"
            fixture.write_text(FIXTURE)
            report.write_text(REPORT)
            source, working, inverse = (root/f"{name}.blend" for name in ("source", "working", "inverse"))
            transform = np.array([[0, -2, 0, 4], [2, 0, 0, -3], [0, 0, 2, 1], [0, 0, 0, 1]])
            frame = root/"world-frame.json"
            frame.write_text(json.dumps({"world_from_source": transform.tolist()}))

            def run(*args, expected=0):
                result = subprocess.run(
                    [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec",
                     "--python-exit-code", "1", *map(str, args)],
                    capture_output=True, text=True, timeout=45,
                )
                self.assertEqual(result.returncode, expected, result.stdout[-2400:] + result.stderr[-1600:])
                return result

            run("-P", fixture, "--", source)
            cli = SKILL_SCRIPTS / "alignment" / "blender_apply_world_frame.py"
            missing_direction = run(source, "-P", cli, "--", frame, working, expected=2)
            self.assertIn("--direction", missing_direction.stderr)
            self.assertFalse(working.exists())
            for original, final, direction in ((source, working, "to-working"), (working, inverse, "to-source")):
                run(original, "-P", cli, "--", frame, final, "--direction", direction,
                    "--collection", "Selected asset")
            records = []
            for path in (source, working, inverse):
                output = path.with_suffix(".json")
                run(path, "-P", report, "--", output)
                records.append(json.loads(output.read_text()))
            start, mapped, end = records
            for name in ("Asset", "Detail", "Inside camera"):
                np.testing.assert_allclose(mapped[name]["matrix"],
                                           transform @ start[name]["matrix"], atol=1e-6)
            for name in ("Outside", "Outside camera"):
                self.assertEqual(start[name], mapped[name])
            np.testing.assert_allclose(mapped["Inside camera"]["camera"],
                                       [50, .4, 70, 7, 10], atol=1e-6)
            for name in start:
                np.testing.assert_allclose(start[name]["matrix"], end[name]["matrix"], atol=1e-6)
            np.testing.assert_allclose(start["Inside camera"]["camera"],
                                       end["Inside camera"]["camera"], atol=1e-6)

            expected_digest = hashlib.sha256(working.read_bytes()).digest()
            refused = run(source, "-P", cli, "--", frame, working, "--direction", "to-working", expected=2)
            self.assertIn("new .blend path", refused.stderr)
            self.assertEqual(hashlib.sha256(working.read_bytes()).digest(), expected_digest)

            frame.write_text(json.dumps({"world_from_source": transform.tolist(),
                                         "source_from_world": np.eye(4).tolist()}))
            rejected_path = root/"wrong.blend"
            rejected = run(source, "-P", cli, "--", frame, rejected_path, "--direction", "to-source", expected=2)
            self.assertIn("disagrees with the inverse", rejected.stderr)
            self.assertFalse(rejected_path.exists())
