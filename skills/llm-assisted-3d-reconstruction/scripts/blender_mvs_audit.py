"""Compare saved Blender geometry with optional registered depth or a separate MVS mesh."""

import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_camera import apply_camera, camera_in_world
from view_registration import require_registered


def alignment_scale(alignment):
    if alignment is None:
        return 1.0
    camera_in_world(np.eye(4), alignment)
    return float(np.linalg.norm(np.asarray(alignment["world_from_source"])[:3, 0]))


def reference_collection(path, frame, alignment):
    if frame not in {"source", "working"}:
        raise ValueError("reference geometry needs an explicit source or working frame")
    scene = bpy.context.scene
    collection = bpy.data.collections.new("Reference only - MVS")
    scene.collection.children.link(collection)
    collection.hide_render = True
    if path.suffix.lower() == ".npz":
        with np.load(path, allow_pickle=False) as data:
            points = data["xyz"]
        if points.ndim != 2 or points.shape[1] != 3 or not len(points) or not np.isfinite(points).all():
            raise ValueError("reference point cloud requires finite xyz rows shaped (N,3)")
        mesh = bpy.data.meshes.new("MVS reference points")
        mesh.from_pydata(points.tolist(), [], [])
        mesh.update()
        objects = [bpy.data.objects.new(mesh.name, mesh)]
    elif path.suffix.lower() == ".ply":
        existing = set(scene.objects)
        bpy.ops.wm.ply_import(filepath=str(path), forward_axis="Y", up_axis="Z")
        objects = [obj for obj in scene.objects if obj not in existing and obj.type == "MESH"]
        if len(objects) != 1 or not len(objects[0].data.vertices):
            raise ValueError(f"{path}: expected one nonempty PLY mesh or point cloud")
    else:
        raise ValueError("reference geometry must be .ply or a point-cloud .npz")
    for obj in objects:
        collection.objects.link(obj)
        for original in tuple(obj.users_collection):
            if original != collection:
                original.objects.unlink(obj)
        if frame == "source" and alignment is not None:
            obj.matrix_world = Matrix(alignment["world_from_source"]) @ obj.matrix_world
        obj.hide_render = True
        if not obj.data.polygons:
            nodes = bpy.data.node_groups.new("MVS point preview", "GeometryNodeTree")
            for direction in ("INPUT", "OUTPUT"):
                nodes.interface.new_socket(name="Geometry", in_out=direction, socket_type="NodeSocketGeometry")
            point = nodes.nodes.new("GeometryNodeMeshToPoints")
            point.inputs["Radius"].default_value = max(obj.dimensions.length * .0005, 1e-6)
            nodes.links.new(nodes.nodes.new("NodeGroupInput").outputs[0], point.inputs["Mesh"])
            nodes.links.new(point.outputs["Points"], nodes.nodes.new("NodeGroupOutput").inputs[0])
            obj.modifiers.new("Display reference points", "NODES").node_group = nodes
    bpy.context.view_layer.update()
    return objects


def castable(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points, faces = [], []
    for obj in objects:
        if obj.type not in {"MESH", "CURVE", "SURFACE", "FONT"}:
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        if mesh is None:
            continue
        try:
            mesh.calc_loop_triangles()
            if mesh.loop_triangles:
                offset = len(points)
                points.extend(evaluated.matrix_world @ v.co for v in mesh.vertices)
                faces.extend(tuple(i + offset for i in tri.vertices) for tri in mesh.loop_triangles)
        finally:
            evaluated.to_mesh_clear()
    if not faces:
        raise ValueError("depth ray casting requires triangle surfaces")
    return BVHTree.FromPolygons(points, faces, all_triangles=True)


def render_objects(layer):
    if layer.exclude or layer.collection.hide_render:
        return set()
    objects = {obj for obj in layer.collection.objects if not obj.hide_render}
    for child in layer.children:
        objects.update(render_objects(child))
    return objects


def read_depth(path, frame, scale):
    if frame not in {"source", "working"}:
        raise ValueError("depth needs an explicit source or working frame")
    with np.load(path, allow_pickle=False) as data:
        depth = data["depth"].astype(np.float32)
        valid = data["valid"]
    if depth.ndim != 2 or not depth.size or valid.shape != depth.shape or valid.dtype != np.bool_:
        raise ValueError(f"{path}: expected 2D depth and an equal-shape boolean valid array")
    depth[~valid | ~np.isfinite(depth) | (depth <= 0)] = np.nan
    return depth * scale if frame == "source" else depth


def cast_depth(tree, camera, intrinsics, xs, ys):
    fx, fy, cx, cy = intrinsics
    pose = camera.matrix_world
    center = pose.translation
    orientation = pose.to_3x3()
    axis = -orientation.col[2]
    near, far = camera.data.clip_start, camera.data.clip_end
    depth = np.full((len(ys), len(xs)), np.nan, dtype=np.float32)
    for iy, y in enumerate(ys):
        for ix, x in enumerate(xs):
            ray = orientation @ Vector(((x + .5 - cx) / fx, (cy - y - .5) / fy, -1))
            direction = ray.normalized()
            axial_per_unit = direction.dot(axis)
            # Clip planes are perpendicular to the camera axis, including off-axis pixels.
            origin = center + direction * (near / axial_per_unit)
            distance = (far - near) / axial_per_unit
            position, _, _, _ = tree.ray_cast(origin, direction, distance)
            if position is not None:
                depth[iy, ix] = (position - center).dot(axis)
    return depth


def load_camera(path):
    data = json.loads(path.read_bytes())
    if any(data.get("lens_terms", {}).values()) and not data.get("rectified"):
        raise ValueError(f"{data['name']}: use a matching rectified depth map and camera")
    pose = np.asarray(data["camera_to_world_blender"])
    if (pose.shape != (4, 4) or not np.isfinite(pose).all()
            or not np.allclose(pose[3], [0, 0, 0, 1])
            or not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-6)
            or np.linalg.det(pose[:3, :3]) <= 0):
        raise ValueError(f"{data['name']}: invalid camera pose")
    return data


def measure_view(row, data, base, output, index, alignment, scale, model, reference, stride):
    if "depth" in row:
        observed = read_depth(base / row["depth"], row["depth_frame"], scale)
        h, w = observed.shape
    elif reference is not None:
        observed = None
        w, h = row.get("size", data["size"])
    else:
        raise ValueError(f"{data['name']}: supply depth or a separate reference mesh")
    cal_w, cal_h = data["size"]
    if any(type(n) is not int or n < 4 for n in (w, h, cal_w, cal_h)):
        raise ValueError("camera and depth dimensions must be at least 4 pixels")
    intrinsics = (np.asarray(data["intrinsics"]) * [w / cal_w, h / cal_h, w / cal_w, h / cal_h]).tolist()
    if not np.isfinite(intrinsics).all() or min(intrinsics[:2]) <= 0:
        raise ValueError(f"{data['name']}: invalid rectified intrinsics")
    camera = apply_camera(bpy.context.scene, {**data, "size": [w, h], "intrinsics": intrinsics}, alignment)
    near, far = row.get("clip", [1e-5, 1e6])
    if not 0 < near < far or not np.isfinite(far):
        raise ValueError("clip must contain positive increasing near and far distances")
    camera.data.clip_start, camera.data.clip_end = near, far
    left, top, right, bottom = row.get("roi", [0, 0, w, h])
    if (any(type(v) is not int for v in (left, top, right, bottom))
            or not (0 <= left < right <= w and 0 <= top < bottom <= h)):
        raise ValueError("roi must be a nonempty rectangle inside the depth raster")
    xs, ys = np.arange(left, right, stride), np.arange(top, bottom, stride)
    direct = observed is not None
    if direct:
        observed = observed[np.ix_(ys, xs)]
    else:
        observed = cast_depth(reference, camera, intrinsics, xs, ys)
    observed[(observed < near) | (observed > far)] = np.nan
    predicted = cast_depth(model, camera, intrinsics, xs, ys)
    ref_valid = np.isfinite(observed)
    pred_valid = np.isfinite(predicted)
    paired = ref_valid & pred_valid
    delta = predicted - observed
    errors = delta[paired]
    status = "compared"
    if not ref_valid.any():
        status = "no_reference_support"
    elif not errors.size:
        status = "no_model_overlap"
    filename = f"view-{index:04d}.npz"
    np.savez_compressed(output / filename, x=xs, y=ys, reference_depth=observed,
                        model_depth=predicted, delta=delta)
    return {
        "view": data["name"],
        "status": status,
        "blender_camera": camera.name,
        "source": "registered_depth" if direct else "reference_mesh_raycast",
        "file": filename, "size": [w, h], "roi": [left, top, right, bottom],
        "samples": int(paired.size), "reference_valid": int(ref_valid.sum()),
        "paired": int(paired.sum()), "model_misses": int((ref_valid & ~pred_valid).sum()),
        "reference_coverage": float(ref_valid.mean()),
        "median_signed": float(np.median(errors)) if errors.size else None,
        "p95_abs": float(np.percentile(np.abs(errors), 95)) if errors.size else None,
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: blender -b model.blend --python-exit-code 1 -P scripts/blender_mvs_audit.py -- views.json checks/depth",
    )
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, help="fresh directory for measurements")
    parser.add_argument("--stride", type=int, default=4, help="pixel step within each ROI")
    parser.add_argument("--save-reference", action="store_true", help="save a separate inspection.blend in the output")
    parser.add_argument("--reference-only", action="store_true", help="save cameras and reference geometry without comparing a model")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if not bpy.app.background or args.stride < 1:
        parser.error("use Blender in background mode and a positive stride")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("supply a fresh output directory under an existing parent")
    base = args.manifest.resolve().parent
    manifest = json.loads(args.manifest.read_bytes())
    rows = manifest.get("views", [])
    for row in rows:
        require_registered(row)
    if not rows or len({row["camera"] for row in rows}) != len(rows):
        parser.error("supply a nonempty list of distinct camera bundles")
    cameras = [load_camera(base / row["camera"]) for row in rows]
    if len({data["name"] for data in cameras}) != len(rows):
        parser.error("camera names must be distinct")
    alignment = json.loads((base / manifest["alignment"]).read_bytes()) if manifest.get("alignment") else None
    scale = alignment_scale(alignment)
    reference_path = manifest.get("reference_geometry")
    save_scene = args.save_reference or args.reference_only
    if save_scene and not reference_path:
        parser.error("saving an inspection scene requires reference_geometry in the manifest")
    if args.reference_only:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.view_layer.update()
    source_scene = bpy.data.filepath
    model = None if args.reference_only else castable(render_objects(bpy.context.view_layer.layer_collection))
    reference = None
    if reference_path:
        objects = reference_collection(base / reference_path, manifest["reference_frame"], alignment)
        if not args.reference_only and any("depth" not in row for row in rows):
            reference = castable(objects)
    args.output.mkdir()
    if args.reference_only:
        for data in cameras:
            apply_camera(bpy.context.scene, data, alignment)
        results = []
    else:
        results = [
            measure_view(row, data, base, args.output, index, alignment, scale, model, reference, args.stride)
            for index, (row, data) in enumerate(zip(rows, cameras, strict=True))
        ]
    if save_scene:
        bpy.ops.wm.save_as_mainfile(filepath=str((args.output / "inspection.blend").resolve()), copy=True)
    compared = sum(row["status"] == "compared" for row in results)
    if args.reference_only:
        status = "reference_only"
    elif compared == 0:
        status = "unmeasurable"
    elif compared < len(results):
        status = "partial"
    else:
        status = "compared"
    (args.output / "report.json").write_text(json.dumps({
        "source_scene": source_scene or None,
        "status": status, "compared_views": compared,
        "paired_samples": sum(row["paired"] for row in results),
        "manifest": str(args.manifest.resolve()),
        "depth_convention": "camera-axis Z in working coordinates",
        "delta_convention": "model minus reference; positive means model farther",
        "stride": args.stride, "views": results,
        "inspection_cameras": [data["name"] for data in cameras],
    }, indent=2) + "\n", encoding="utf-8")
    if args.reference_only:
        print(f"Saved reference geometry with {len(cameras)} cameras")
    elif status == "unmeasurable":
        parser.exit(1, f"No paired depth samples. See {args.output / 'report.json'}\n")
    else:
        print(f"Compared {compared} of {len(results)} views with "
              f"{sum(row['paired'] for row in results)} paired depth samples")



if __name__ == "__main__":
    main()
