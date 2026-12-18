"""Blender integration checks for light groups, camera exposure and reversible edits."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS


TOOL = SKILL_SCRIPTS / "appearance" / "blender_appearance.py"

SETUP = """
import bpy
from pathlib import Path
import sys
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.render.resolution_x = 80
scene.render.resolution_y = 60
scene.view_settings.exposure = -1.
scene.view_settings.view_transform = "Standard"
scene.render.dither_intensity = 0
obj = scene.objects["Cube"]
mat = bpy.data.materials.new("Paint")
mat.use_nodes = True
obj.data.materials.clear()
obj.data.materials.append(mat)
nodes = mat.node_tree.nodes
color = nodes.new("ShaderNodeRGB")
color.outputs[0].default_value = (.23, .19, .13, 1.)
mat.node_tree.links.new(color.outputs[0], nodes.get("Principled BSDF").inputs["Base Color"])
bpy.context.preferences.filepaths.file_preview_type = "NONE"
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""


@unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN for Cycles appearance tests")
class BlenderAppearance(unittest.TestCase):
    def run_blender(self, *args, ok=True):
        result = subprocess.run([os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec",
                                 "--python-exit-code", "1", *args],
                                text=True, encoding="utf-8", errors="replace", stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode == 0, ok, result.stdout[-1800:])
        return result.stdout

    def test_native_exposure_changes_only_display_and_skips_test(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            source, plan, output = d/"base.blend", d/"task.json", d/"passes"
            self.run_blender("--python-expr", SETUP, "--", source)
            plan.write_text(json.dumps(dict(views=[
                dict(id="one", camera="Camera", photo="ref.png", role="fit", registration="verified"),
                dict(id="sealed", camera="NotLoaded", photo="x.png", role="test", registration="verified")])))
            self.run_blender(source, "-P", TOOL, "--", "render", plan, output, "--samples", "2",
                             "--percent", "100", "--beauty", "--bracket-ev", "-0.2", "0.2")
            info = json.loads((output/"passes.json").read_bytes())
            self.assertEqual(info["bracket_ev"], [-.2, .2])
            self.assertEqual([r["id"] for r in info["views"]], ["one"])
            self.assertEqual(len(list(output.glob("*.npz"))), 1)
            def level(name):
                with Image.open(output/name) as image:
                    return np.asarray(image).mean()
            self.assertLess(level("0000-ev0.png"), level("0000.png"))
            self.assertLess(level("0000.png"), level("0000-ev1.png"))
            self.run_blender(source, "-P", TOOL, "--", "render", plan, d/"forbidden", "--beauty",
                             "--test-only", "--bracket-ev", "0.2", ok=False)
            self.assertFalse((d/"forbidden").exists())

    def test_linear_groups_check_only_and_copy(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            source = d / "scene.blend"
            self.run_blender("--python-expr", SETUP, "--", source)
            original = hashlib.sha256(source.read_bytes()).hexdigest()
            plan = d / "task.json"
            # Two exposures of the same frame belong to one check group.
            rows = [dict(id=str(i), role="check", camera="Camera", photo=f"photo{i}.png",
                         group="bracket", ev=i, registration="verified") for i in range(2)]
            plan.write_text(json.dumps(dict(lights=["Light"], base_colors=["Paint"], views=rows)))
            passes = d / "passes"
            self.run_blender(source, "-P", TOOL, "--", "render", plan, passes, "--samples", "4",
                             "--percent", "100", "--check-only", "--groups")
            info = json.loads((passes / "passes.json").read_bytes())
            self.assertEqual(info["scene_sha256"], original)
            with np.load(passes / "0000.npz") as first, np.load(passes / "0001.npz") as other:
                self.assertEqual(first["basis"].shape, (60, 80, 3, 1))
                self.assertIn(info["materials"]["Paint"], first["index"])
                self.assertGreater(float(first["basis"].max()), 0.)
                np.testing.assert_allclose(first["linear"], other["linear"], atol=1e-5)
            with Image.open(passes / "0000.png") as first, Image.open(passes / "0001.png") as other:
                self.assertGreater(np.asarray(other).mean(), np.asarray(first).mean())
            report = d / "trial.json"
            report.write_text(json.dumps(dict(scene_sha256=original, stage="base_colors",
                                               status="candidate", changes={"Paint": [1.23, .81, 1.]})))
            out = d / "adjusted.blend"
            self.run_blender(source, "-P", TOOL, "--", "apply", report, out)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original)
            self.run_blender(out, "--python-expr", """
import bpy
nodes = bpy.data.materials["Paint"].node_tree.nodes
mix = nodes["Principled BSDF"].inputs["Base Color"].links[0].from_node
assert mix.blend_type == "MULTIPLY" and mix.inputs[1].links[0].from_node.type == "RGB"
assert abs(mix.inputs[2].default_value[0] - 1.23) < .0001
""")
            message = self.run_blender(out, "-P", TOOL, "--", "apply", report, d / "wrong.blend", ok=False)
            self.assertIn("source scene", message)
            self.assertFalse((d / "wrong.blend").exists())


if __name__ == "__main__":
    unittest.main()
