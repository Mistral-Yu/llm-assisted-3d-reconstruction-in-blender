"""Fit a Blender mesh to the reviewed fit masks in a reconstruction audit."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contours.contour_solver import (Observation, cross_validate, interior_fraction, pixel_camera,
                            project, solve, usable_views)
from contours.constraints import WeakEvidence, exclude_cuts, local_mesh
from contours.deformation import local_positions
from contours.portable_raster import raster_coverage


class UnusableView(ValueError):
    pass


def mask_view(base, row, part, cameras, frame, vertices, size, max_size=None):
    """Use one prepared mask grid; the image data are optional for the solve."""
    from image_pixels import load_pixels

    mask = load_pixels(base / row["masks"][part], mask=True)
    height, width = mask.shape
    valid = np.ones_like(mask)
    for key in ("exclude", "motion_exclude", "image_exclude"):
        if row.get(key):
            valid &= ~load_pixels(base / row[key], mask=True, size=(width, height))
    if bool(row.get("camera_bundle")) == bool(row.get("camera")):
        raise ValueError(f"{row['id']}: choose one calibrated camera source")
    if row.get("camera_bundle"):
        path = base / row["camera_bundle"]
        bundle = json.loads(path.read_bytes())
        if bundle.get("registration") == "visual_only":
            raise UnusableView("Camera was marked visual-only")
        if (row.get("role") == "fit" and
                bundle.get("role", "fit") != "fit"):
            raise ValueError(f"{path}: a non-fit camera is marked for fitting")
        if (bundle.get("schema") != 1 or bundle["size"] != [width, height]
                or (any(bundle.get("lens_terms", {}).values()) and not bundle.get("rectified"))):
            raise ValueError(f"{path}: expected a matching rectified pinhole bundle")
        if bundle.get("exclude"):
            valid &= ~load_pixels(path.parent / bundle["exclude"], mask=True, size=(width, height))
        fx, fy, cx, cy = bundle["intrinsics"]
        if min(fx, fy) <= 0:
            raise ValueError(f"{path}: invalid camera focal length")
        # Blender looks along -Z, with +Y up. A uniform source scale cancels in XY/W.
        intrinsic = np.array([[fx, 0, -cx], [0, -fy, -cy], [0, 0, -1]])
        pose = np.asarray(bundle["camera_to_world_blender"], dtype=float)
        if (pose.shape != (4, 4) or not np.isfinite(pose).all()
                or not np.allclose(pose[3], [0, 0, 0, 1])):
            raise ValueError(f"{path}: invalid camera-to-world matrix")
        camera = intrinsic @ np.linalg.inv(frame @ pose)[:3]
    else:
        if cameras is None:
            raise ValueError(f"{row['id']}: provide a calibrated camera bundle for a mesh-free proxy")
        recorded = cameras[row["camera"]]
        w, h = recorded["size"]
        if abs(w*height/h - width) > 1:
            raise ValueError(f"{row['id']}: mask aspect differs from the exported camera")
        camera = pixel_camera(recorded, (0, 0, w, h), (width, height))
    # Freeze a part-sized crop for all iterations. Include every labelled target
    # pixel, as well as the original projected part and a margin to expand into.
    y, x = np.nonzero(mask & valid)
    if not len(y):
        raise UnusableView(f"{row['id']}: empty visible mask")
    lo, hi = np.array([x.min(), y.min()]), np.array([x.max()+1, y.max()+1])
    if vertices is not None:
        if np.any(vertices @ camera[2, :3] + camera[2, 3] <= 0):
            raise UnusableView("Local geometry crosses the camera plane; reduce the region")
        xy = project(vertices, camera)[:, :2]
        lo = np.minimum(xy.min(axis=0), lo)
        hi = np.maximum(xy.max(axis=0), hi)
    mid = (lo+hi)/2
    side = int(np.ceil((hi-lo).max()*1.5))
    if side > 4*max(width, height):
        raise UnusableView("Check initial alignment and crop")
    origin = np.floor(mid - side/2).astype(int)
    box = tuple(np.r_[origin, origin+side])
    native = interior_fraction((mask & valid)[y.min():y.max()+1, x.min():x.max()+1])
    maximum = min(side, max_size or size)
    while True:
        sampled = [np.asarray(Image.fromarray(data).crop(box).resize(
            (size, size), Image.Resampling.NEAREST), dtype=bool) for data in (mask, valid)]
        if size >= maximum or interior_fraction(sampled[0] & sampled[1]) >= .20:
            break
        # Re-sample the original mask, never the preceding low-resolution crop.
        size = min(maximum, size*2)
    crop = np.diag([size/side, size/side, 1.])
    crop[:2, 2] = -origin*size/side
    view = Observation(row["id"], crop @ camera, *sampled,
                       row.get("outer_envelope", False), row.get("group", ""), native, side/size)
    return view, box


def masks(manifest, part, mesh_names, cameras, vertices, size, role="fit", skipped=None,
          max_size=None, cuts=None, explicit=False, view_ids=None):
    from inspection.audit_parts import read_manifest
    from alignment.estimate_part_placements import working_frame
    from view_registration import registration

    parts, views, alignment = read_manifest(manifest, include_alignment=True)
    if part not in parts or (mesh_names is not None and set(parts[part]["objects"]) != set(mesh_names)):
        raise ValueError("The selected part and exported Blender object names must match")
    if not 32 <= size <= 2048:
        raise ValueError("Choose a crop resolution between 32 and 2048")
    frame = working_frame(manifest.parent, alignment)
    for row in views:
        if view_ids is not None and row["id"] not in view_ids:
            continue
        if row.get("role") != role or part not in row.get("masks", {}):
            continue
        if explicit and row.get("registration") != "verified":
            if skipped is not None:
                skipped[row["id"]] = "Unverified camera"
            continue
        if registration(row) == "verified":
            try:
                view, box = mask_view(manifest.parent, row, part, cameras, frame, vertices, size, max_size)
                if cuts is not None:
                    view = exclude_cuts(view, project(vertices, view.camera), cuts)
            except UnusableView as error:
                if skipped is None:
                    raise
                skipped[row["id"]] = str(error)
                continue
            yield view, box, row


def measure(vertices, triangles, views):
    from inspection.compare_views import contour_metrics
    from scipy.ndimage import binary_fill_holes

    result = {}
    for v in views:
        mask = raster_coverage(project(vertices, v.camera), triangles, v.mask.shape[::-1])
        target = v.mask & v.valid
        if v.outer_only:
            mask = binary_fill_holes(mask)
            target = binary_fill_holes(target)
        result[v.name] = contour_metrics(target, mask, v.valid)
    return result


def prepare(args, view_ids=None):
    with np.load(args.mesh, allow_pickle=False) as mesh:
        vertices, triangles = mesh["vertices"], mesh["triangles"]
        cameras = json.loads(mesh["cameras"].item())
        names = mesh["object_names"].tolist()
    cuts = None
    if args.region is not None:
        if args.feather is None:
            raise ValueError("Provide --feather with --region")
        vertices, triangles, cuts = local_mesh(vertices, triangles, args.region, args.feather)
    skipped = {}
    pairs = list(masks(args.manifest, args.part, names, cameras, vertices, args.size, skipped=skipped,
                       max_size=512, cuts=cuts, explicit=True, view_ids=view_ids))
    views, small = usable_views(view for view, _, _ in pairs)
    skipped.update(small)
    return vertices, triangles, names, views, pairs, skipped


def fit(args, prepared=None):
    vertices, triangles, names, views, pairs, skipped = prepared or prepare(args)
    if len(views) < 2:
        return dict(validation={"status": "insufficient_views"}, skipped=skipped,
                    usable=[v.name for v in views], reason="Keep depth provisional; use image or plane checks")
    options = dict(nodes=args.nodes, iterations=args.iterations, limit=args.limit, plane=args.plane,
                   smoothness=args.smoothness, robust=True, axis=args.axis, tangent_normal=args.tangent_normal,
                   region=args.region, feather=args.feather)
    if getattr(args, "rigid", False):
        options.update(rigid=True, nodes=0, smoothness=0.)
    parameters, trace = solve(vertices, triangles, views, **options)
    validation = (cross_validate(vertices, triangles, views, uncertainty=args.uncertainty, **options)
                  if trace["status"] == "candidate" else {"status": "unchanged"})
    candidate = local_positions(vertices, parameters)
    parameters.update(objects=names, part=args.part, crop_size=args.size, fit=trace,
                      validation=validation, skipped=skipped, options=options,
                      sampled_sizes={v.name: int(v.mask.shape[0]) for v in views},
                      crops={v.name: list(map(int, box)) for v, box, _ in pairs},
                      initial=measure(vertices, triangles, views),
                      fitted=measure(candidate, triangles, views))
    return parameters


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh", type=Path, help="NPZ exported with blender_mesh.py")
    parser.add_argument("manifest", type=Path, help="Part audit JSON; only registered fit masks are read")
    parser.add_argument("part")
    parser.add_argument("output", type=Path, help="New candidate JSON for blender_mesh.py --parameters")
    parser.add_argument("--skill-scripts", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--size", type=int, default=224, help="Initial crop size. Thin masks may use up to 512 native pixels")
    parser.add_argument("--nodes", type=int, help="3D control count (default 32), 0 for affine only")
    parser.add_argument("--iterations", type=int, default=8, help="Iteration bound per stage")
    parser.add_argument("--limit", type=float, default=.20, help="Displacement cap relative to mesh diameter")
    parser.add_argument("--uncertainty", type=float, default=2.,
                        help="Noise in the coarser of source and crop pixels. 0 disables this gate")
    parser.add_argument("--smoothness", type=float, help="Fixed edge weight (0 to 1). Default adapts to visible mask width")
    parser.add_argument("--plane", type=float, nargs=4, metavar=("NX", "NY", "NZ", "D"),
                        help="Optional support plane n dot X >= D, in mesh coordinates")
    direction = parser.add_mutually_exclusive_group()
    direction.add_argument("--rigid", action="store_true", help="Try translation and rotation only")
    direction.add_argument("--axis", type=float, nargs=3, help="Allow motion along a known world axis")
    direction.add_argument("--tangent-normal", type=float, nargs=3, help="Preserve position along this normal")
    parser.add_argument("--region", type=float, nargs=6, help="World bounds x0 y0 z0 x1 y1 z1")
    parser.add_argument("--feather", type=float, help="Outside transition width in working units")
    args = parser.parse_args()
    if args.rigid and any(x is not None for x in (args.region, args.plane, args.smoothness, args.nodes)):
        parser.error("--rigid requires a whole part without plane, smoothing or node options")
    if args.nodes is None:
        args.nodes = 32
    if (args.region is None) != (args.feather is None):
        parser.error("Use --region and --feather together")
    sys.path.insert(0, str(args.skill_scripts.resolve()))
    try:
        try:
            parameters = fit(args)
        except WeakEvidence as error:
            parameters = dict(validation={"status": "hold"}, reason=str(error))
        payload = json.dumps(parameters, indent=2, ensure_ascii=False, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(payload+"\n")
        if "fit" not in parameters:
            print(parameters["reason"], args.output)
            return
        trace = parameters["fit"]["steps"]
        print(f"{len(parameters['initial'])} fit views, weighted IoU "
              f"{trace[0]['iou']:.4f} -> {trace[-1]['iou']:.4f}. "
              f"View stability: {parameters['validation']['status']}. Candidate: {args.output}")
    except (OSError, ValueError, KeyError, np.linalg.LinAlgError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
