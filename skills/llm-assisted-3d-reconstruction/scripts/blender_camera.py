"""Apply a prepared view to a Blender scene and render or save a new file."""

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector


def camera_in_world(pose, alignment):
    # Compose before Blender converts translation to single precision.
    frame = np.asarray(alignment["world_from_source"], dtype=np.float64)
    if (
        frame.shape != (4, 4)
        or not np.isfinite(frame).all()
        or not np.allclose(frame[3], [0, 0, 0, 1])
    ):
        raise ValueError("expected a finite homogeneous world_from_source matrix")
    linear = frame[:3, :3]
    scale = np.linalg.norm(linear[:, 0])
    if scale == 0:
        raise ValueError("zero world scale")
    rot = linear / scale
    if not np.allclose(rot.T @ rot, np.eye(3), atol=1e-6) or np.linalg.det(rot) < 0:
        raise ValueError(
            "world frame must use proper rotation and positive uniform scale"
        )
    out = np.asarray(pose, dtype=np.float64).copy()
    out[:3, 3] = linear @ out[:3, 3] + frame[:3, 3]
    out[:3, :3] = rot @ out[:3, :3]
    return out


def apply_camera(scene, data, alignment=None):
    if data["schema"] != 1:
        raise ValueError("unsupported camera schema")
    w, h = data["size"]
    fx, fy, cx, cy = data["intrinsics"]
    cam = bpy.data.cameras.new(data["name"])
    obj = bpy.data.objects.new(data["name"], cam)
    scene.collection.objects.link(obj)
    pose = data["camera_to_world_blender"]
    obj.matrix_world = Matrix(
        camera_in_world(pose, alignment) if alignment is not None else pose
    )
    scene.camera = obj
    s = scene.render
    s.resolution_x = w
    s.resolution_y = h
    s.resolution_percentage = 100
    s.use_border = False
    s.use_compositing = False
    s.use_sequencer = False
    s.use_multiview = False
    ratio = fx / fy
    s.pixel_aspect_x = max(1, 1 / ratio)
    s.pixel_aspect_y = max(1, ratio)
    cam.sensor_fit = "HORIZONTAL"
    cam.sensor_width = 36
    cam.lens = fx * 36 / w
    cam.shift_x = (w / 2 - cx) / w
    cam.shift_y = (cy - h / 2) * ratio / w
    actual = [
        s.resolution_x,
        s.resolution_y,
        s.pixel_aspect_y / s.pixel_aspect_x,
        cam.lens,
        cam.shift_x,
        cam.shift_y,
    ]
    requested = [w, h, ratio, fx * 36 / w, (w / 2 - cx) / w, (cy - h / 2) * ratio / w]
    if not np.allclose(actual, requested, rtol=1e-6, atol=1e-8):
        raise ValueError(
            "camera settings exceed Blender limits; check calibrated image size, lens and pixel aspect"
        )
    bpy.context.view_layer.update()
    return obj


def apply_clip(camera, near, far):
    if not (0 < near < far) or not np.isfinite(far):
        raise ValueError("expected finite 0 < NEAR < FAR")
    camera.data.clip_end = far
    camera.data.clip_start = near
    if not np.allclose(
        [camera.data.clip_start, camera.data.clip_end], [near, far], rtol=1e-6, atol=0
    ):
        raise ValueError("clip distances exceed Blender limits; choose a shared working scale")


def check_projected_rows(scene, camera, rows):
    """Check [X,Y,Z,u,v] measurements in the prepared image."""
    rows = np.asarray(rows, dtype=float)
    if (
        rows.ndim != 2
        or rows.shape[1] != 5
        or not len(rows)
        or not np.isfinite(rows).all()
    ):
        raise ValueError("expected nonempty finite rows [world_x,world_y,world_z,u,v]")
    w, h = scene.render.resolution_x, scene.render.resolution_y
    ndc = np.asarray(
        [tuple(world_to_camera_view(scene, camera, Vector(xyz))) for xyz in rows[:, :3]]
    )
    front = ndc[:, 2] > 0
    diff = np.column_stack((ndc[:, 0] * w, (1 - ndc[:, 1]) * h)) - rows[:, 3:]
    errors = np.linalg.norm(diff[front], axis=1)
    # Blender NDC is bottom-up; the image domain here is top-down.
    on_image = (ndc[:, 0] >= 0) & (ndc[:, 0] < 1) & (ndc[:, 1] > 0) & (ndc[:, 1] <= 1)
    clipped = front & (
        (ndc[:, 2] < camera.data.clip_start) | (ndc[:, 2] > camera.data.clip_end)
    )
    return {
        "points": len(rows),
        "behind": int((~front).sum()),
        "off_image_in_front": int((front & ~on_image).sum()),
        "outside_clip_in_front": int(clipped.sum()),
        "visible_in_frustum": int((front & on_image & ~clipped).sum()),
        "median_offset_uv_px": np.median(diff[front], axis=0).tolist()
        if len(errors)
        else None,
        "size": [w, h],
        "median_px": float(np.median(errors)) if len(errors) else None,
        "p95_px": float(np.percentile(errors, 95)) if len(errors) else None,
        "max_px": float(max(errors)) if len(errors) else None,
    }


def check_points(scene, camera, path):
    report = check_projected_rows(scene, camera, json.loads(path.read_bytes()))
    report["observations_source"] = "supplied landmarks in working XYZ and prepared image pixels"
    return report


def cloud_object(name, coordinates, alignment):
    points = np.asarray(coordinates, dtype=np.float64)
    if (points.ndim != 2 or points.shape[1] != 3 or not len(points)
            or not np.isfinite(points).all()):
        raise ValueError("expected a nonempty point cloud of finite XYZ rows")
    if alignment is not None:
        # Keep recentering and scaling in double precision before Blender stores vertices.
        frame = np.asarray(alignment["world_from_source"], dtype=np.float64)
        points = points @ frame[:3, :3].T + frame[:3, 3]
    cloud = bpy.data.meshes.new(name)
    cloud.from_pydata(points.tolist(), [], [])
    cloud.update()
    return bpy.data.objects.new(cloud.name, cloud)


def add_reference_cloud(scene, obj, label):
    reference = bpy.data.collections.new(f"Reference only - {label}")
    reference.hide_render = True
    scene.collection.children.link(reference)
    reference.objects.link(obj)
    for previous in tuple(obj.users_collection):
        if previous != reference:
            previous.objects.unlink(obj)
    obj.hide_render = True
    bpy.context.view_layer.update()
    # Loose vertices are otherwise invisible in object mode.
    group = bpy.data.node_groups.new(f"{label} point preview", "GeometryNodeTree")
    group.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    node = group.nodes.new("GeometryNodeMeshToPoints")
    node.inputs["Radius"].default_value = max(obj.dimensions.length * .0005, 1e-6)
    group.links.new(group.nodes.new("NodeGroupInput").outputs["Geometry"], node.inputs["Mesh"])
    group.links.new(node.outputs["Points"], group.nodes.new("NodeGroupOutput").inputs["Geometry"])
    obj.modifiers.new("Display reference points", "NODES").node_group = group
    return obj


def import_colmap_points(scene, path, alignment):
    """Load a COLMAP text cloud and retain the point IDs for track validation."""
    indices, coordinates = {}, []
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            row = line.split()
            if not row or row[0].startswith("#"):
                continue
            point_id = int(row[0])
            if point_id in indices or len(row) < 8:
                raise ValueError("invalid or duplicate COLMAP point record")
            indices[point_id] = len(coordinates)
            coordinates.append(list(map(float, row[1:4])))
    obj = cloud_object("COLMAP reference points", coordinates, alignment)
    return add_reference_cloud(scene, obj, "COLMAP"), indices


def import_reference_cloud(scene, path, alignment):
    """Load point-only geometry already expressed in the prepared camera's source frame."""
    suffix = path.suffix.lower()
    if suffix == ".npz":
        with np.load(path, allow_pickle=False) as data:
            obj = cloud_object(path.stem, data["xyz"], alignment)
    elif suffix == ".ply":
        existing = set(scene.objects)
        bpy.ops.wm.ply_import(filepath=str(path), forward_axis="Y", up_axis="Z",
                              global_scale=1, use_scene_unit=False, merge_verts=False)
        imported = [obj for obj in scene.objects if obj not in existing]
        if len(imported) != 1:
            raise ValueError(f"{path}: expected one PLY point cloud")
        obj = imported[0]
        if (obj.type != "MESH" or not len(obj.data.vertices)
                or len(obj.data.edges) or len(obj.data.polygons)):
            raise ValueError(f"{path}: expected point-only PLY with no edges or faces")
        points = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
        obj.data.vertices.foreach_get("co", points)
        if not np.isfinite(points).all():
            raise ValueError(f"{path}: expected finite XYZ points")
        if alignment is not None:
            frame = np.asarray(alignment["world_from_source"], dtype=np.float64)
            obj.matrix_world = Matrix(frame @ np.asarray(obj.matrix_world, dtype=np.float64))
    else:
        raise ValueError(f"{path}: expected a PLY or NPZ reference cloud")
    return add_reference_cloud(scene, obj, "Point cloud")


def check_colmap_tracks(scene, camera, camera_data, path, cloud, indices):
    if (camera_data['source_format'] != 'colmap' or camera_data['rectified']
            or any(camera_data['lens_terms'].values())):
        raise ValueError('direct COLMAP track checks require matching pinhole photos and calibration')
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            pose = line.strip().split(maxsplit=9)
            observations = next(source, '').split()
            if len(pose) != 10 or len(observations) % 3:
                raise ValueError('invalid COLMAP images.txt')
            if pose[-1] == camera_data['name']:
                break
        else:
            raise ValueError('the prepared photo is missing from COLMAP images.txt')
    left, top, width, height = camera_data['crop']
    sx, sy = camera_data['resize']
    rows = []
    for u, v, identifier in zip(observations[::3], observations[1::3], observations[2::3]):
        point_id = int(identifier)
        if point_id == -1:
            continue
        if point_id not in indices:
            raise ValueError(f'track references missing point {point_id}; use files from the same reconstruction')
        x, y = float(u) - left, float(v) - top
        if 0 <= x < width and 0 <= y < height:
            world = cloud.matrix_world @ cloud.data.vertices[indices[point_id]].co
            rows.append([*world, x * sx, y * sy])
    report = check_projected_rows(scene, camera, rows)
    report['observations_source'] = 'COLMAP tracks and imported Blender vertices'
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("camera", type=Path)
    parser.add_argument(
        "--world-frame",
        type=Path,
        help="source-to-working similarity JSON; scene geometry and observation XYZ must already be in working coordinates",
    )
    parser.add_argument("--render", type=Path, help="new PNG output")
    parser.add_argument("--save", type=Path, help="new .blend output")
    cloud_input = parser.add_mutually_exclusive_group()
    cloud_input.add_argument("--colmap-points", type=Path, help="source-frame points3D.txt for a viewport-only reference; requires --save")
    cloud_input.add_argument("--reference-cloud", type=Path, help="source-frame point-only PLY or NPZ with xyz; requires --save")
    parser.add_argument("--colmap-tracks", type=Path, help="pinhole images.txt from the same reconstruction; requires --colmap-points and --report")
    parser.add_argument(
        "--clip",
        nargs=2,
        type=float,
        metavar=("NEAR", "FAR"),
        help="camera clipping distances in scene units",
    )
    parser.add_argument(
        "--observations",
        type=Path,
        help="JSON array of [world X,Y,Z, rectified u,v] observations",
    )
    parser.add_argument(
        "--report", type=Path, help="new reprojection report JSON for --observations"
    )
    parser.add_argument(
        "--max-p95-px",
        type=float,
        help="fail before saving or rendering if visible landmarks miss this pixel tolerance",
    )
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if ((args.observations and args.colmap_tracks) or bool(args.observations or args.colmap_tracks) != bool(args.report)):
        parser.error("--report requires exactly one of --observations and --colmap-tracks")
    if args.colmap_tracks and not args.colmap_points:
        parser.error("--colmap-tracks requires --colmap-points")
    if args.max_p95_px is not None and (
        not (args.observations or args.colmap_tracks)
        or not np.isfinite(args.max_p95_px)
        or args.max_p95_px < 0
    ):
        parser.error("--max-p95-px requires observations and a finite nonnegative tolerance")
    if not (args.save or args.render or args.report):
        parser.error("supply --render, --save or --observations with --report")
    if (args.colmap_points or args.reference_cloud) and not args.save:
        parser.error("point cloud import requires --save to preserve the reference scene")
    for path, ext in [
        (args.save, ".blend"),
        (args.render, ".png"),
        (args.report, ".json"),
    ]:
        if path and (path.exists() or path.suffix.lower() != ext):
            parser.error(f"expected a fresh {ext} path: {path}")
    scene = bpy.context.scene
    alignment = json.loads(args.world_frame.read_bytes()) if args.world_frame else None
    camera_data = json.loads(args.camera.read_bytes())
    obj = apply_camera(scene, camera_data, alignment)
    if args.colmap_points:
        cloud, indices = import_colmap_points(scene, args.colmap_points, alignment)
        print(f"Imported {len(indices)} COLMAP reference points in the camera's working frame")
    elif args.reference_cloud:
        reference = import_reference_cloud(scene, args.reference_cloud, alignment)
        print(f"Imported {len(reference.data.vertices)} reference points in the camera's working frame")
    if args.clip:
        try:
            apply_clip(obj, *args.clip)
        except ValueError as exc:
            parser.error(str(exc))
    if args.report:
        report = (check_colmap_tracks(scene, obj, camera_data, args.colmap_tracks, cloud, indices)
                  if args.colmap_tracks else check_points(scene, obj, args.observations))
        report["photo_correspondence"] = "requires visual check"
        report["basename_matches"] = camera_data.get("basename_matches")
        if args.colmap_points:
            report['imported_colmap_points'] = len(indices)
        elif args.reference_cloud:
            report["imported_reference_points"] = len(reference.data.vertices)
            report["reference_cloud_check"] = "imported; reprojection uses supplied landmarks, not cloud vertices"
        if args.max_p95_px is not None:
            report["max_p95_px"] = args.max_p95_px
            report["accepted"] = (
                report["visible_in_frustum"] == report["points"]
                and report["p95_px"] is not None
                and report["p95_px"] <= args.max_p95_px
            )
        args.report.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        if report.get("accepted") is False:
            parser.exit(1, f"Camera reprojection did not meet the tolerance. See {args.report}\n")
    if args.save:
        bpy.ops.wm.save_as_mainfile(filepath=str(args.save.resolve()), copy=True)
    if args.render:
        scene.render.filepath = str(args.render.resolve())
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.render.image_settings.color_depth = "8"
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
