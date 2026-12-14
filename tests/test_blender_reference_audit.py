"""Exercise the reference audit against real Blender transform-only objects."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


from skill_paths import SKILL_SCRIPTS


@unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to exercise the reference audit")
class BlenderReferenceAuditTest(unittest.TestCase):
    def test_transform_only_objects_are_checked_without_mesh_conversion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            setup = root / "setup.py"
            setup.write_text(
                "import bpy\n"
                "from pathlib import Path\n"
                "root = Path(__file__).parent\n"
                "scene = bpy.context.scene\n"
                "def collection(name):\n"
                "    group = bpy.data.collections.new(name)\n"
                "    scene.collection.children.link(group)\n"
                "    return group\n"
                "asset = collection('Production')\n"
                "controls = collection('Controls')\n"
                "refs = collection('References')\n"
                "asset.objects.link(bpy.data.objects['Cube'])\n"
                "for name, data in [('Anchor', None), ('Camera control', bpy.data.cameras.new('C')), "
                "('Light control', bpy.data.lights.new('L', 'POINT'))]:\n"
                "    obj = bpy.data.objects.new(name, data)\n"
                "    asset.objects.link(obj)\n"
                "    controls.objects.link(obj)\n"
                "prototype = bpy.data.collections.new('Control prototype')\n"
                "prototype.objects.link(bpy.data.objects.new('Nested anchor', None))\n"
                "instance = bpy.data.objects.new('Instanced controls', None)\n"
                "instance.instance_type = 'COLLECTION'\n"
                "instance.instance_collection = prototype\n"
                "controls.objects.link(instance)\n"
                "ref = bpy.data.objects.new('Reference target', None)\n"
                "refs.objects.link(ref)\n"
                "ref.location.x = 3\n"
                "bpy.ops.wm.save_as_mainfile(filepath=str(root / 'stable.blend'))\n"
                "constraint = bpy.data.objects['Anchor'].constraints.new('COPY_LOCATION')\n"
                "constraint.target = ref\n"
                "bpy.ops.wm.save_as_mainfile(filepath=str(root / 'dependent.blend'))\n"
            )
            run = [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec"]
            created = subprocess.run(
                [*run, "--python-exit-code", "1", "-P", str(setup)],
                capture_output=True, text=True, timeout=90,
            )
            self.assertEqual(created.returncode, 0, created.stdout + created.stderr)
            script = SKILL_SCRIPTS / "scene" / "blender_reference_audit.py"
            for filename, collection, status, changed in (
                ("stable", "Production", "independent_geometry", []),
                ("dependent", "Production", "changed", ["Anchor"]),
                ("stable", "Controls", "incomplete", []),
            ):
                with self.subTest(scene=filename, collection=collection):
                    source = root / f"{filename}.blend"
                    before = hashlib.sha256(source.read_bytes()).hexdigest()
                    output = root / f"{filename}-{collection}.json"
                    result = subprocess.run(
                        [*run, str(source), "--python-exit-code", "1", "-P", str(script), "--",
                         "--asset", collection, "--reference", "References", "--out", str(output)],
                        capture_output=True, text=True, timeout=90,
                    )
                    self.assertEqual(result.returncode, int(status != "independent_geometry"),
                                     result.stdout + result.stderr)
                    report = json.loads(output.read_text())
                    self.assertEqual(report["status"], status)
                    self.assertEqual(report["changed_objects"], changed)
                    self.assertEqual(report["before"]["untested_objects"], [])
                    if collection == "Controls":
                        self.assertEqual(report["after"]["instance_count"], 1)
                        self.assertEqual(report["after"]["geometry_instance_count"], 0)

                    for name in ("Anchor", "Camera control", "Light control"):
                        self.assertIsNone(report["before"]["objects"][name]["mesh"])
                        self.assertIn("matrix", report["after"]["objects"][name])
                    self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)
