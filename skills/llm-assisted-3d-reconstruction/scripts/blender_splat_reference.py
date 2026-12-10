"""Identify a 3DGS PLY and render a reference with prepared Blender cameras."""

import argparse
import hashlib
import json
import sys
from pathlib import Path


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def inspect_ply(path):
    if path.suffix.lower() != ".ply":
        raise ValueError("expected a PLY file")
    with path.open("rb") as stream:
        header = []
        while stream.tell() < 1024 * 1024:
            line = stream.readline(4097)
            if not line or len(line) > 4096:
                break
            header.append(line.strip().decode("ascii"))
            if header[-1] == "end_header":
                break
    if len(header) < 3 or header[0] != "ply" or header[-1] != "end_header":
        raise ValueError("invalid or incomplete PLY header")
    format_line = header[1].split()
    if (
        len(format_line) != 3 or format_line[0] != "format" or format_line[2] != "1.0"
        or format_line[1] not in {"ascii", "binary_little_endian", "binary_big_endian"}
    ):
        raise ValueError("expected a PLY 1.0 encoding")
    elements = {}
    properties = {}
    current = None
    for line in header[2:-1]:
        fields = line.split()
        if fields[:1] == ["element"]:
            if len(fields) != 3 or fields[1] in elements or int(fields[2]) < 0:
                raise ValueError("invalid PLY element declaration")
            current = fields[1]
            elements[current] = int(fields[2])
            properties[current] = []
        elif fields[:1] == ["property"]:
            if current is None or len(fields) not in (3, 5):
                raise ValueError("invalid PLY property declaration")
            properties[current].append(fields[-1])
    vertex_fields = set(properties.get("vertex", []))
    gaussian_fields = (
        {"x", "y", "z", "opacity"}
        | {f"scale_{i}" for i in range(3)}
        | {f"rot_{i}" for i in range(4)}
        | {f"f_dc_{i}" for i in range(3)}
    )
    return {
        "path": str(path.resolve()), "sha256": fingerprint(path),
        "bytes": path.stat().st_size, "encoding": format_line[1],
        "elements": elements, "vertex_properties": sorted(vertex_fields),
        "standard_3dgs_fields": bool(elements.get("vertex")) and gaussian_fields <= vertex_fields,
    }


def render_reference(args, asset):
    import bpy

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from blender_camera import apply_camera

    if not bpy.app.background or bpy.app.version < (5, 3, 0):
        raise ValueError("render requires Blender 5.3+ in background mode")
    if not asset["standard_3dgs_fields"]:
        raise ValueError("this reference renderer expects an original-style 3DGS PLY")
    alignment = json.loads(args.camera_to_splat.read_bytes()) if args.camera_to_splat else None
    views = []
    for path in args.cameras:
        data = json.loads(path.read_bytes())
        if data["schema"] != 1 or (any(data.get("lens_terms", {}).values()) and not data["rectified"]):
            raise ValueError(f"{path}: use the prepared pinhole camera and photo")
        photo = path.parent / data["photo"]
        if not photo.is_file():
            raise ValueError(f"missing prepared photo: {photo}")
        views.append((path, data, photo))
    if len({data["name"] for _, data, _ in views}) != len(views):
        raise ValueError("duplicate prepared views")

    out = args.output.resolve()
    out.mkdir()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    bpy.ops.wm.ply_import(
        filepath=asset["path"], forward_axis="Y", up_axis="Z",
        global_scale=1, use_scene_unit=False, merge_verts=False,
    )
    objects = list(scene.objects)
    if len(objects) != 1 or objects[0].type != "POINTCLOUD" or (
        len(objects[0].data.points) != asset["elements"]["vertex"]
    ):
        raise ValueError("Blender did not import the expected Gaussian point cloud")
    rows = []
    for index, (path, data, photo) in enumerate(views):
        camera = apply_camera(scene, data, alignment)
        image = out / f"{index:03d}.png"
        scene.render.filepath = str(image)
        bpy.ops.render.render(write_still=True)
        rows.append({
            "name": data["name"], "camera": str(path.resolve()),
            "camera_sha256": fingerprint(path), "photo": str(photo.resolve()),
            "resolution": data["size"], "intrinsics": data["intrinsics"],
            "splat_from_camera_blender": [list(row) for row in camera.matrix_world],
            "render": image.name, "render_sha256": fingerprint(image),
        })
        bpy.data.objects.remove(camera, do_unlink=True)
    (out / "reference.json").write_text(json.dumps({
        "asset": asset, "source": args.source, "blender": bpy.app.version_string,
        "engine": scene.render.engine, "camera_to_splat": alignment,
        "registration_verified": False, "views": rows,
    }, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("inspect", help="report PLY header fields and SHA-256").add_argument("ply", type=Path)
    render = modes.add_parser("render", help="render prepared views in an empty reference scene")
    render.add_argument("ply", type=Path)
    render.add_argument("output", type=Path, help="new output directory")
    render.add_argument("cameras", nargs="+", type=Path, help="prepared fitting camera.json files")
    render.add_argument("--source", required=True, help="producer and capture or source URL")
    frame = render.add_mutually_exclusive_group(required=True)
    frame.add_argument("--same-frame", action="store_true", help="camera source and PLY share coordinates")
    frame.add_argument("--camera-to-splat", type=Path, help="similarity JSON mapping camera source to PLY coordinates")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else None)
    asset = inspect_ply(args.ply)
    if args.mode == "inspect":
        print(json.dumps(asset, indent=2))
    else:
        render_reference(args, asset)


if __name__ == "__main__":
    main()
