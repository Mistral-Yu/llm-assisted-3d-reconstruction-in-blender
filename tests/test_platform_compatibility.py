"""Exercise filesystem and encoding contracts across the supported hosts."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from textwrap import dedent
import unittest
from unittest.mock import patch

from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from scans.build_mvs_reference import main as plan_mvs


class PlatformCompatibilityTest(unittest.TestCase):
    def test_openmvs_plan_uses_platform_executables(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "Working photos"
            (workspace / "images").mkdir(parents=True)
            sparse = workspace / "sparse"
            sparse.mkdir()
            for name in ("cameras", "points3D"):
                (sparse / f"{name}.txt").touch()
            (sparse / "images.txt").write_bytes((
                "# cameras\r\n1 1 0 0 0 0 0 0 1 front.png\r\n\r\n"
                "2 1 0 0 0 0 0 0 1 side.png\r\n\r\n"
            ).encode("utf-8"))
            tools = (root / "OpenMVS Tools").resolve()
            out = root / "output"
            for host, suffix in (("win32", ".exe"), ("darwin", "")):
                with self.subTest(host=host), redirect_stdout(io.StringIO()) as planned:
                    args = ["build_mvs_reference", str(workspace), str(out),
                            "--openmvs-bin", str(tools), "--dry-run", "--mesh"]
                    with patch.object(sys, "platform", host), patch.object(sys, "argv", args):
                        plan_mvs()
                    plan = json.loads(planned.getvalue())
                    self.assertEqual(plan["registered_images"], 2)
                    self.assertEqual([Path(command[0]) for command in plan["commands"]], [
                        tools / f"{name}{suffix}"
                        for name in ("InterfaceCOLMAP", "DensifyPointCloud", "ReconstructMesh")
                    ])
                    self.assertFalse(out.exists())

    def test_colmap_camera_with_utf8_bom_and_non_ascii_image_name(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            photo = root / "正面 01.png"
            Image.new("RGB", (80, 60)).save(photo)
            (root / "cameras.txt").write_bytes("7 PINHOLE 80 60 52 51 36 29\r\n".encode("utf-8-sig"))
            (root / "images.txt").write_bytes(
                f"1 1 0 0 0 0 0 0 7 {photo.name}\r\n\r\n".encode("utf-8-sig")
            )
            out = root / "camera output"
            result = subprocess.run(
                [sys.executable, str(SKILL_SCRIPTS / "cameras" / "prepare_camera.py"), "colmap", str(root), str(photo), str(out)],
                text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads((out / "camera.json").read_bytes())["name"], photo.name)

    def test_frame_controls_from_utf8_and_utf16_windows_editors(self):
        controls = {
            "fit": [[0, 0, 0, 0, 0, 0], [1, 0, 0, 1, 0, 0], [0, 1, 0, 0, 1, 0]],
            "check": [[0, 0, 1, 0, 0, 1]],
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for index, encoding in enumerate(("utf-8", "utf-8-sig", "utf-16")):
                with self.subTest(encoding=encoding):
                    source, out = root / f"入力{index}.json", root / f"出力{index}.json"
                    source.write_bytes(json.dumps(controls).encode(encoding))
                    result = subprocess.run(
                        [sys.executable, str(SKILL_SCRIPTS / "alignment" / "fit_world_frame.py"), str(source), str(out)],
                        text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=30,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    frame = json.loads(out.read_bytes())
                    self.assertAlmostEqual(frame["scale"], 1)
                    self.assertAlmostEqual(frame["check_errors"][0], 0)

    @unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to exercise texrecon photo staging")
    def test_texrecon_stages_photos_when_symlink_creation_is_denied(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (8, 8), (80, 100, 120)).save(root / "photo.png")
            Image.new("L", (8, 8), 255).save(root / "mask.png")
            rows = []
            for name, offset in (("Front", 0), ("Side", 1)):
                pose = [[1, 0, 0, offset], [0, 1, 0, 0], [0, 0, 1, 4], [0, 0, 0, 1]]
                camera_file = f"{name}.json"
                (root / camera_file).write_text(json.dumps({
                    "schema": 1, "name": name, "size": [8, 8], "intrinsics": [5, 5, 4, 4],
                    "photo": "photo.png", "camera_to_world_blender": pose,
                }), encoding="utf-8")
                rows.append({"role": "fit", "camera": camera_file, "mask": "mask.png"})
            (root / "views.json").write_text(json.dumps({"views": rows}), encoding="utf-8")
            probe = root / "probe.py"
            probe.write_text(dedent("""
                import json
                from pathlib import Path
                import sys
                from unittest.mock import patch

                scripts, root = map(Path, sys.argv[-2:])
                sys.path.insert(0, str(scripts))
                from appearance.blender_texrecon import prepare_views

                staging = root / "staged views"
                staging.mkdir()
                manifest = json.loads((root / "views.json").read_bytes())
                with patch.object(Path, "symlink_to", side_effect=PermissionError("symlinks denied")):
                    views, _ = prepare_views(manifest, root, staging, 0)
                assert len(views) == 2
                photo = (root / "photo.png").read_bytes()
                for name in ("000000.png", "000001.png"):
                    assert (staging / name).read_bytes() == photo
            """), encoding="utf-8")
            result = subprocess.run(
                [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code",
                 "1", "-P", str(probe), "--", str(SKILL_SCRIPTS), str(root)],
                text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN to exercise native Decimate")
    def test_native_blender_can_reduce_mesh_and_preserve_a_weighted_rim(self):
        code = dedent("""
            import bpy

            bpy.ops.mesh.primitive_grid_add(x_subdivisions=16, y_subdivisions=16, size=2)
            obj = bpy.context.object
            obj.data.calc_loop_triangles()
            original = len(obj.data.loop_triangles)
            rim = {tuple(v.co) for v in obj.data.vertices if abs(v.co.x + 1.0) < 1e-6}
            group = obj.vertex_groups.new(name="Simplify area")
            group.add([v.index for v in obj.data.vertices if tuple(v.co) not in rim], 1.0, "REPLACE")
            modifier = obj.modifiers.new("Reduction", "DECIMATE")
            modifier.ratio = 0.25
            modifier.vertex_group = group.name
            modifier.use_collapse_triangulate = True
            bpy.context.view_layer.update()
            result = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = result.to_mesh()
            try:
                mesh.calc_loop_triangles()
                assert 0 < len(mesh.loop_triangles) < original / 2
                assert rim <= {tuple(v.co) for v in mesh.vertices}
            finally:
                result.to_mesh_clear()
        """)
        result = subprocess.run(
            [os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec",
             "--python-exit-code", "1", "--python-expr", code],
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=90,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
