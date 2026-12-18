"""Static support CLI using evaluated, transformed objects. No live scene is edited."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from skill_paths import SKILL_SCRIPTS


SETUP = """
import bpy
cube = bpy.context.scene.objects['Cube']
cube.location.z = 1.002
for name, z in [('Floor', -.5), ('High', -.48), ('Low', -.52)]:
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, z))
    o = bpy.context.object
    o.scale.xy = (6, 6)
    o.name = name
bpy.ops.mesh.primitive_cube_add(size=.1, location=(0, 0, .02))
bpy.context.scene.objects['Floor'].select_set(True)
bpy.context.view_layer.objects.active = bpy.context.scene.objects['Floor']
bpy.ops.object.join()
bpy.ops.mesh.primitive_cube_add(size=1, location=(4,0,0))
bpy.context.object.name='Outside'
bpy.ops.mesh.primitive_cube_add(size=2, location=(2.2,0,1))
bpy.context.object.name='Wall'
bpy.context.object.scale.yz=(2,2)
for name,x,z in [('Detached',0,4), ('Touch',0,-.5), ('Overhang',2.7,-.5), ('EdgeHigh',2.7,-.45), ('SmallGap',0,-.502)]:
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x,0,z))
    bpy.context.object.scale.xy=(6,6)
    bpy.context.object.name=name
# Bottom rays see a gap, but the elevated rim reaches the side of the part.
bpy.ops.mesh.primitive_cube_add(size=1, location=(0,0,-.6))
base=bpy.context.object
base.name='Rim'
base.scale.xy=(6,6)
bpy.ops.mesh.primitive_cube_add(size=1, location=(1.501,0,1.9))
bpy.context.object.scale.y=4
base.select_set(True)
bpy.context.view_layer.objects.active=base
bpy.ops.object.join()
bpy.context.view_layer.update()
"""


@unittest.skipUnless(os.environ.get("BLENDER_BIN"), "requires Blender")
class SupportTest(unittest.TestCase):
    def test_selected_relations(self):
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder)/"pairs.json"
            output = Path(folder)/"result.json"
            checks = [dict(part="Cube", support=name, tolerance=.005)
                      for name in ["Floor","High","Low","Outside","Touch","Overhang","EdgeHigh","SmallGap","Detached","Rim"]]
            checks.append(dict(part="Cube", support="Wall", axis=[-1,0,0], gap=.2, tolerance=.001))
            plan.write_text(json.dumps(checks))
            cmd = [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "2", "--python-expr", SETUP,
                   "-P", str(SKILL_SCRIPTS/"scene/blender_support.py"), "--", str(plan), str(output)]
            run = subprocess.run(cmd, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            rows = json.loads(output.read_bytes())["pairs"]
            self.assertTrue(rows[0]["surface_intersection"])
            self.assertEqual([r["status"] for r in rows], [
                "review_contact", "penetration", "above_target", "incomplete_support",
                "normal_contact", "overhang", "penetration", "normal_contact",
                "below_target", "possible_side_contact", "within_sampled_tolerance"])
            self.assertTrue(rows[0]["intersection_after_lift"])
            self.assertTrue(rows[5]["partial_footprint"])
            self.assertTrue(rows[6]["partial_footprint"])
            self.assertFalse(rows[4]["intersection_after_lift"])

    def test_guard_detects_parent_drift_even_with_good_contact(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            plan = root/"pairs.json"
            plan.write_text(json.dumps([dict(part="Cube", support="Touch", tolerance=.005)]))
            baseline = root/"before.npz"
            init = SETUP + """
parent = bpy.data.objects.new("Fixture", None)
bpy.context.scene.collection.objects.link(parent)
cube.parent = parent
bpy.context.view_layer.update()
"""

            def run(script, expr, *args):
                cmd = [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec",
                       "--python-exit-code", "2", "--python-expr", init+expr+"\nbpy.context.view_layer.update()",
                       "-P", str(SKILL_SCRIPTS/script), "--", *map(str, args)]
                p = subprocess.run(cmd, capture_output=True, timeout=60)
                self.assertEqual(p.returncode, 0, p.stdout+p.stderr)

            run("contours/blender_mesh.py", "", baseline, "Cube")
            for label, edit in [
                ("within_limit", "for v in cube.data.vertices:\n    if v.co.z < 0: v.co.z -= .002"),
                ("review_motion", "parent.location.z -= .002"),
                ("unverified", "cube.modifiers.new('Subdiv', 'SUBSURF')"),
            ]:
                out = root/(label+".json")
                run("scene/blender_support.py", edit, plan, out, "--before", baseline,
                    "--edit-box", -2, -2, -.01, 2, 2, .01, "--max-drift", .00001)
                report = json.loads(out.read_bytes())
                self.assertEqual(report["outside_edit"]["status"], label, report)
                if label != "unverified":
                    self.assertEqual(report["pairs"][0]["status"], "normal_contact")
                    self.assertEqual(report["outside_edit"]["moved"], 4 if label == "review_motion" else 0)

    def test_shape_key_copy_keeps_anchors_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            field = root / "field.json"
            output = root / "test.blend"
            field.write_text(json.dumps(dict(
                model="edge-groups-v1", objects=["Cube"], validation=dict(status="preview"),
                patches=[dict(center=[0, 0, -1], region=[-2, -2, -1.1, 2, 2, -.9], feather=.1,
                              affine=[[0, 0, .02], [0, 0, 0], [0, 0, 0], [0, 0, 0]])])))
            cmd = [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "2"]
            for args in [
                ["-P", str(SKILL_SCRIPTS/"contours/blender_mesh.py"), "--", str(output), "Cube",
                 "--parameters", str(field)],
                [str(output), "--python-expr", """
import bpy
basis, trial = bpy.context.scene.objects['Cube'].data.shape_keys.key_blocks
assert trial.value == 0
for a, b in zip(basis.data, trial.data):
    if a.co.z > 0:
        assert tuple(a.co) == tuple(b.co)
    else:
        assert abs(b.co.z-a.co.z-.02) < 1e-6
"""]]:
                run = subprocess.run(cmd + args, capture_output=True, timeout=60)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
