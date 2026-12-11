"""Select views with texrecon and bake a masked patch into one existing Blender UV map."""

import argparse
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np
import OpenImageIO as oiio
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_camera import camera_in_world
from view_registration import require_registered


def read_image(path, size, channels):
    source = oiio.ImageInput.open(str(path))
    if source is None:
        raise ValueError(f"cannot read {path}")
    try:
        spec = source.spec()
        if (spec.width, spec.height) != size or spec.nchannels != channels:
            raise ValueError(f"{path}: expected {size} and {channels} channels")
        pixels = source.read_image(format=oiio.FLOAT)
        if pixels is None:
            raise ValueError(source.geterror())
        return np.array(pixels).reshape(size[1], size[0], channels)
    finally:
        source.close()


def save_png(path, pixels):
    h, w, channels = pixels.shape
    writer = oiio.ImageOutput.create(str(path))
    if writer is None:
        raise ValueError(f"cannot create {path}")
    try:
        if not writer.open(str(path), oiio.ImageSpec(w, h, channels, oiio.UINT8)):
            raise ValueError(writer.geterror())
        if not writer.write_image(np.ascontiguousarray(np.rint(pixels.clip(0, 1) * 255).astype(np.uint8))):
            raise ValueError(writer.geterror())
    finally:
        writer.close()


def inset_mask(mask, pixels):
    if pixels == 0:
        return mask
    h, w = mask.shape
    if 2 * pixels >= min(h, w):
        return np.zeros_like(mask)
    interior = mask[:, pixels:w - pixels].copy()
    for offset in range(2 * pixels + 1):
        interior &= mask[:, offset:offset + interior.shape[1]]
    result = np.zeros_like(mask)
    core = result[pixels:h - pixels, pixels:w - pixels]
    core[:] = True
    for offset in range(2 * pixels + 1):
        core &= interior[offset:offset + core.shape[0]]
    return result


def prepare_views(manifest, base, folder, boundary_margin):
    alignment = manifest.get("alignment")
    frame = json.loads((base / alignment).read_bytes()) if alignment else None
    views = []
    mask_coverage = {}
    names = set()
    for row in manifest["views"]:
        if row["role"] != "fit":
            continue
        require_registered(row)
        camera_path = base / row["camera"]
        data = json.loads(camera_path.read_bytes())
        if data["schema"] != 1 or (any(data.get("lens_terms", {}).values()) and not data["rectified"]):
            raise ValueError(f"{camera_path}: requires a prepared pinhole image")
        if data["name"] in names:
            raise ValueError(f"duplicate source image: {data['name']}")
        names.add(data["name"])
        width, height = size = tuple(data["size"])
        fx, fy, cx, cy = data["intrinsics"]
        pose = np.asarray(data["camera_to_world_blender"])
        if (min(size) < 2 or not np.isfinite([fx, fy, cx, cy]).all() or min(fx, fy) <= 0
                or pose.shape != (4, 4) or not np.isfinite(pose).all()
                or not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-6)
                or np.linalg.det(pose[:3, :3]) <= 0 or not np.allclose(pose[3], [0, 0, 0, 1])):
            raise ValueError(f"{camera_path}: invalid calibrated camera")
        if frame is not None:
            pose = camera_in_world(pose, frame)
        rotation = np.diag([1, -1, -1]) @ pose[:3, :3].T
        translation = -rotation @ pose[:3, 3]
        # MVE defines the focal branch using the effective image aspect.
        pixel_aspect = fy / fx
        focal = fx / width if width * pixel_aspect >= height else fy / height
        prefix = f"{len(views):06d}"
        row_values = [translation, rotation.ravel(), (focal, 0, 0, pixel_aspect, cx / width, cy / height)]
        (folder / f"{prefix}.cam").write_text(
            " ".join(format(v, ".17g") for values in row_values[:2] for v in values) + "\n"
            + " ".join(format(v, ".17g") for v in row_values[2]) + "\n",
            encoding="ascii", newline="\n",
        )
        photo = camera_path.parent / data["photo"]
        if photo.suffix.lower() != ".png":
            raise ValueError("use the photo.png from prepare_camera.py")
        photo = photo.resolve(strict=True)
        staged_photo = folder / f"{prefix}.png"
        try:
            staged_photo.symlink_to(photo)
        except FileExistsError:
            raise
        except OSError:
            # Windows can deny symlink creation to ordinary users.
            shutil.copyfile(photo, staged_photo)
        mask = read_image(base / row["mask"], size, 1)[:, :, 0] > .5
        if data.get("exclude"):
            mask &= read_image(camera_path.parent / data["exclude"], size, 1)[:, :, 0] < .5
        eligible_pixels = int(mask.sum())
        mask = inset_mask(mask, boundary_margin)
        mask_coverage[data["name"]] = {
            "eligible_pixels": eligible_pixels, "inset_pixels": int(mask.sum()),
        }
        # Optional per-view exposure/white-balance gains are supplied in linear RGB.
        gain = np.asarray(row.get("linear_gain", [1, 1, 1]), dtype=float)
        if gain.shape != (3,) or not np.isfinite(gain).all() or np.any(gain <= 0):
            raise ValueError("linear_gain must contain three positive values")
        views.append((data, rotation, translation, pose[:3, 3], read_image(photo, size, 3), mask, gain))
    if len(views) < 2:
        raise ValueError("need at least two distinct fitting views with reviewed masks")
    return views, mask_coverage


def geometry(names):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    vertices, triangles, target_uvs = [], [], []
    for index, name in enumerate(names):
        obj = bpy.context.scene.objects.get(name)
        if obj is None or obj.type != "MESH":
            raise ValueError(f"missing mesh: {name}")
        obj = obj.evaluated_get(depsgraph)
        mesh = obj.to_mesh()
        offset = len(vertices)
        try:
            mesh.calc_loop_triangles()
            uv = mesh.uv_layers.active
            if index == 0 and (uv is None or not len(mesh.loop_triangles)):
                raise ValueError("target needs an active UV map and at least one triangle")
            vertices.extend(tuple(obj.matrix_world @ v.co) for v in mesh.vertices)
            for tri in mesh.loop_triangles:
                triangles.append(tuple(offset + i for i in tri.vertices))
                if index == 0:
                    target_uvs.append([tuple(uv.data[i].uv) for i in tri.loops])
        finally:
            obj.to_mesh_clear()
    if len({tuple(sorted(t)) for t in triangles}) != len(triangles):
        raise ValueError("duplicate triangles would invalidate texrecon face IDs")
    points = np.asarray(vertices, dtype=float)
    uvs = np.asarray(target_uvs, dtype=float)
    if not np.isfinite(points).all() or not np.isfinite(uvs).all() or np.any((uvs < 0) | (uvs > 1)):
        raise ValueError("need finite geometry and an active UV map in the 0–1 tile")
    return points, triangles, uvs


def select_views(binary, folder, points, faces, view_count, threads):
    mesh = folder / "mesh.ply"
    with mesh.open("wb") as stream:
        stream.write((f"ply\nformat binary_little_endian 1.0\nelement vertex {len(points)}\n"
                      "property float x\nproperty float y\nproperty float z\n"
                      f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n").encode())
        stream.write(points.astype("<f4").tobytes())
        for face in faces:
            stream.write(struct.pack("<Biii", 3, *face))
    prefix = folder / "result"
    with (folder / "texrecon.log").open("wb") as log:
        subprocess.run([str(binary), str(folder / "views"), str(mesh), str(prefix),
                        f"--num_threads={threads}", "--data_term=area", "--keep_unseen_faces", "--skip_hole_filling",
                        "--skip_global_seam_leveling", "--skip_local_seam_leveling"],
                       check=True, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    labels_path = folder / "result_labeling.vec"
    raw = labels_path.read_bytes()
    if len(raw) == len(faces) * 8:
        labels = np.frombuffer(raw, dtype="<u8")
    elif len(raw) == len(faces) * 4:
        labels = np.frombuffer(raw, dtype="<u4")
    else:
        raise ValueError("texrecon returned a different face count")
    if np.any(labels > view_count):
        raise ValueError("texrecon returned a view ID outside the supplied list")
    return labels


def sample(view, xyz, normal, bvh, min_cos, tolerance):
    data, rotation, translation, center, rgb, mask, gain = view
    fx, fy, cx, cy = data["intrinsics"]
    w, h = data["size"]
    q = xyz @ rotation.T + translation
    z = q[:, 2]
    safe_z = np.where(z > 0, z, 1)
    px = fx * q[:, 0] / safe_z + cx - .5
    py = fy * q[:, 1] / safe_z + cy - .5
    ray = center - xyz
    distance = np.linalg.norm(ray, axis=1)
    direction = ray / np.maximum(distance[:, None], tolerance)
    eligible = (z > 0) & (px >= 0) & (px < w - 1) & (py >= 0) & (py < h - 1)
    eligible &= (direction @ normal) >= min_cos
    x = np.floor(px.clip(0, w - 2)).astype(int)
    y = np.floor(py.clip(0, h - 2)).astype(int)
    eligible &= mask[y, x] & mask[y + 1, x] & mask[y, x + 1] & mask[y + 1, x + 1]
    color = np.full((len(xyz), 3), np.nan)
    for i in np.flatnonzero(eligible):
        location, _, _, _ = bvh.ray_cast(Vector(center), Vector(-direction[i]), max(0, distance[i] - tolerance))
        if location is not None:
            continue
        u, v = px[i] - x[i], py[i] - y[i]
        block = rgb[y[i]:y[i] + 2, x[i]:x[i] + 2]
        pixel = np.sum(block * np.array([[(1 - u) * (1 - v), u * (1 - v)], [(1 - u) * v, u * v]])[:, :, None], axis=(0, 1))
        if pixel.min() <= .01 or pixel.max() >= .99:
            continue
        linear = np.where(pixel <= .04045, pixel / 12.92, ((pixel + .055) / 1.055) ** 2.4) * gain
        color[i] = np.where(linear <= .0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - .055)
    return color, direction


def bake(points, faces, uvs, labels, views, size, max_difference, min_angle):
    bvh = BVHTree.FromPolygons(points.tolist(), faces, all_triangles=True)
    patch = np.zeros((size, size, 4), np.float32)
    occupied = np.zeros((size, size), bool)
    interiors = np.zeros_like(occupied)
    conflicts = np.zeros_like(occupied)
    tolerance = max(float(np.linalg.norm(np.ptp(points, axis=0))) * 1e-6, 1e-8)
    min_cos = np.cos(np.deg2rad(65))
    angle_cos = np.cos(np.deg2rad(min_angle))
    for face_id, uv in enumerate(uvs):
        pixels = np.column_stack((uv[:, 0], 1 - uv[:, 1])) * size
        basis = (pixels[1:] - pixels[0]).T
        if abs(np.linalg.det(basis)) < 1e-10:
            continue
        start = np.maximum(np.floor(pixels.min(axis=0)).astype(int), 0)
        end = np.minimum(np.ceil(pixels.max(axis=0)).astype(int), size)
        x, y = np.meshgrid(np.arange(start[0], end[0]), np.arange(start[1], end[1]))
        bary = (np.column_stack((x.ravel(), y.ravel())) + .5 - pixels[0]) @ np.linalg.inv(basis).T
        bary = np.column_stack((1 - bary.sum(axis=1), bary))
        inside = bary.min(axis=1) >= -1e-7
        x, y, bary = x.ravel()[inside], y.ravel()[inside], bary[inside]
        interior = bary.min(axis=1) > 1e-7
        if np.any(interiors[y, x] & interior):
            raise ValueError("overlapping target UVs; use a non-overlapping UV map")
        interiors[y, x] |= interior
        free = ~occupied[y, x]
        x, y, bary = x[free], y[free], bary[free]
        occupied[y, x] = True
        if not len(x) or not labels[face_id]:
            continue
        triangle = points[list(faces[face_id])]
        normal = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
        norm = np.linalg.norm(normal)
        if norm == 0:
            continue
        xyz = bary @ triangle
        preferred = int(labels[face_id]) - 1
        color, direction = sample(views[preferred], xyz, normal / norm, bvh, min_cos, tolerance)
        verified = np.zeros(len(x), bool)
        contradicted = np.zeros(len(x), bool)
        for i, view in enumerate(views):
            if i == preferred:
                continue
            candidate, other_ray = sample(view, xyz, normal / norm, bvh, min_cos, tolerance)
            distinct = np.sum(direction * other_ray, axis=1) < angle_cos
            difference = np.max(np.abs(candidate - color), axis=1)
            comparable = distinct & np.isfinite(difference)
            verified |= comparable & (difference <= max_difference)
            contradicted |= comparable & (difference > max_difference)
        accepted = verified & ~contradicted
        patch[y[accepted], x[accepted], :3] = color[accepted]
        patch[y[accepted], x[accepted], 3] = 1
        conflicts[y[contradicted], x[contradicted]] = True
    return patch, int(occupied.sum()), conflicts


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog='Example: blender -b asset.blend --disable-autoexec --python-exit-code 1 '
               '-P scripts/blender_texrecon.py -- views.json checks/patch --texrecon /path/to/texrecon',
    )
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, help="new directory for diagnostics and the RGBA patch")
    parser.add_argument("--texrecon", type=Path, required=True, help="reviewed, installed executable")
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--boundary-margin", type=int, default=2,
                        help="source pixels to exclude inside ineligible edges (0 disables)")
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--max-color-difference", type=float, default=.08, help="sRGB per-channel tolerance")
    parser.add_argument("--min-view-angle", type=float, default=5, help="minimum angle between observations, degrees")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if not bpy.app.background or not args.texrecon.is_absolute() or not args.texrecon.is_file():
        parser.error("use Blender background mode and an absolute texrecon executable path")
    if args.boundary_margin < 0:
        parser.error("--boundary-margin must be nonnegative")
    if not (args.size > 0 and args.threads > 0 and 0 < args.max_color_difference <= 1 and 0 < args.min_view_angle < 90):
        parser.error("invalid resolution, thread count or agreement thresholds")
    manifest = json.loads(args.manifest.read_bytes())
    names = [manifest["target"], *manifest.get("occluders", [])]
    if len(set(names)) != len(names):
        parser.error("target and occluders must be distinct")
    points, faces, uvs = geometry(names)
    folder = args.output.resolve()
    folder.mkdir()
    (folder / "views").mkdir()
    views, mask_coverage = prepare_views(
        manifest, args.manifest.resolve().parent, folder / "views", args.boundary_margin,
    )
    labels = select_views(args.texrecon, folder, points, faces, len(views), args.threads)
    patch, covered, conflicts = bake(
        points, faces, uvs, labels, views, args.size, args.max_color_difference, args.min_view_angle,
    )
    accepted = int(patch[:, :, 3].sum())
    conflict_count = int(conflicts.sum())
    save_png(folder / "patch.png", patch)
    if conflict_count:
        save_png(folder / "conflicts.png", conflicts[:, :, None])
    sources = [v[0]["name"] for v in views]
    (folder / "coverage.json").write_text(json.dumps({
        "target": names[0], "fitting_views": sources, "target_uv_pixels": covered,
        "boundary_margin_pixels": args.boundary_margin, "source_mask_coverage": mask_coverage,
        "accepted_pixels": accepted, "conflicting_pixels": conflict_count, "target_triangles": len(uvs),
        "recommended_view_per_triangle": [sources[int(n) - 1] if n else None for n in labels[:len(uvs)]],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{accepted} of {covered} target UV pixels passed agreement; {conflict_count} had conflicts")


if __name__ == "__main__":
    main()
