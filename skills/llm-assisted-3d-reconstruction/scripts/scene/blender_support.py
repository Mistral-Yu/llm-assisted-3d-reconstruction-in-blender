"""Measure selected static gaps along the outward direction of a support in Blender world units."""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_motion_audit import surface_tree


def footprint(obj, axis, band):
    """Sample vertices and triangle centers on the lowest band of one evaluated part."""
    mesh = obj.to_mesh()
    if mesh is None:
        raise ValueError("Cannot evaluate part")
    try:
        mesh.calc_loop_triangles()
        points = [obj.matrix_world @ v.co for v in mesh.vertices]
        if not mesh.loop_triangles:
            raise ValueError("No evaluated faces")
        faces = [tri.vertices[:] for tri in mesh.loop_triangles]
        used = {i for face in faces for i in face}
        low = min(points[i].dot(axis) for i in used)
        samples = [points[i] for i in used if points[i].dot(axis) <= low + band]
        for a, b, c in faces:
            center = (points[a]+points[b]+points[c])/3
            if center.dot(axis) <= low+band:
                samples.append(center)
        return samples
    finally:
        obj.to_mesh_clear()


def nearby_vertex(obj, tree, tolerance):
    """Check for possible lateral contact outside the lowest band, not load-bearing stability."""
    mesh = obj.to_mesh()
    try:
        transform = obj.matrix_world
        return any(tree.find_nearest(transform @ mesh.vertices[i].co, tolerance)[0] is not None
                   for i in {loop.vertex_index for loop in mesh.loops})
    finally:
        obj.to_mesh_clear()


def inspect(part, support, axis, tolerance, gap):
    if (not all(math.isfinite(v) for v in (*axis, tolerance, gap)) or not math.isfinite(axis.length)
            or axis.length == 0 or tolerance <= 0 or gap < 0 or part == support):
        raise ValueError("Need distinct surfaces, direction, positive tolerance and nonnegative gap")
    axis = axis.normalized()
    graph = bpy.context.evaluated_depsgraph_get()
    objects = [graph.objects.get(name) for name in (part, support)]
    if any(o is None or o.type != "MESH" or o.is_instancer for o in objects):
        raise ValueError("Select two individual evaluated meshes in this view layer")
    if any(i.is_instance and i.parent and i.parent.original in {o.original for o in objects}
           for i in graph.object_instances):
        raise ValueError("Realize instances on a review copy first")
    obj, base = objects
    samples = footprint(obj, axis, tolerance)
    tree = surface_tree(base)
    crossing = bool(tree.overlap(surface_tree(obj)))
    top = max((base.matrix_world @ Vector(corner)).dot(axis) for corner in base.bound_box)
    distances = []
    misses = 0
    for pt in samples:
        origin = pt + axis * (top - pt.dot(axis) + max(1., abs(top))*.001)
        hit, normal, _, _ = tree.ray_cast(origin, -axis)
        if hit is None:
            misses += 1
        elif abs(normal.dot(axis)) > .5:
            distances.append((pt-hit).dot(axis))
    lo, hi = min(distances, default=None), max(distances, default=None)
    # Tangent faces can trigger BVH overlap. Probe a translated copy, never the scene.
    persistent = crossing and bool(tree.overlap(surface_tree(obj, axis*tolerance)))
    partial = bool(misses and distances)
    lateral = None
    if gap == 0 and distances and lo > tolerance and not persistent:
        lateral = nearby_vertex(obj, tree, tolerance)
    if distances and lo < -tolerance:
        status = "penetration" if crossing else "below_target"
    elif persistent:
        status = "review_contact"
    elif len(distances)+misses < len(samples) or not distances:
        status = "incomplete_support"
    elif lo < gap-tolerance:
        status = "below_target"
    elif lo > gap+tolerance:
        status = "possible_side_contact" if lateral else "above_target"
    elif partial:
        status = "overhang"
    elif hi > gap+tolerance:
        status = "review_contact"
    else:
        status = "normal_contact" if gap == 0 else "within_sampled_tolerance"
    return dict(part=part, support=support, axis=list(axis), tolerance=tolerance, target_gap=gap,
                samples=len(samples), hits=len(distances), min_gap=lo, max_gap=hi,
                surface_intersection=crossing, intersection_after_lift=persistent,
                missed_rays=misses, partial_footprint=partial, nearby_vertex=lateral, status=status)


def outside_edit(baseline, box, limit):
    """Compare evaluated world points with a same-topology pre-edit export."""
    from contours.blender_mesh import geometry

    bounds = np.asarray(box, dtype=float)
    if (bounds.shape != (6,) or not np.isfinite(bounds).all() or
            np.any(bounds[3:] <= bounds[:3]) or not 0 <= limit < math.inf):
        raise ValueError("Use a finite world box and nonnegative drift limit")
    with np.load(baseline, allow_pickle=False) as data:
        names = data["object_names"].tolist()
        before, faces = data["vertices"], data["triangles"]
    objects = [bpy.context.scene.objects.get(name) for name in names]
    if not names or any(o is None or o.type != "MESH" or o.is_instancer for o in objects):
        return dict(status="unverified", reason="Missing or unsupported reference mesh")
    after, current = geometry(objects, bpy.context.evaluated_depsgraph_get())
    if (not before.size or after.shape != before.shape or not np.array_equal(faces, current)
            or not np.isfinite(before).all() or not np.isfinite(after).all()):
        return dict(status="unverified", reason="Geometry or vertex correspondence changed")
    # Classify points in the reference, so translating them into the box cannot hide drift.
    fixed = ((before < bounds[:3]) | (before > bounds[3:])).any(axis=1)
    if not fixed.any():
        return dict(status="unverified", reason="No protected vertices outside the edit box")
    drift = np.linalg.norm(after[fixed] - before[fixed], axis=1)
    return dict(status="review_motion" if drift.max() > limit else "within_limit",
                protected=len(drift), moved=int((drift > limit).sum()),
                max_drift=float(drift.max()), limit=limit, box=box, objects=names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path, help="JSON array of part, support, tolerance, optional axis and gap")
    parser.add_argument("out", type=Path)
    parser.add_argument("--before", type=Path, help="Pre-edit blender_mesh.py NPZ of affected and anchored meshes")
    parser.add_argument("--edit-box", nargs=6, type=float, help="Allowed XYZ min/max in the original world frame")
    parser.add_argument("--max-drift", type=float, help="Tolerance outside the box in world units")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    pairs = json.loads(args.pairs.read_bytes())
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("Specify the relations to check")
    rows = []
    for row in pairs:
        if set(row) - {"part", "support", "axis", "tolerance", "gap"} or len(row.get("axis", [0,0,1])) != 3:
            raise ValueError("Check relation fields and 3D axis")
        rows.append(inspect(row["part"], row["support"], Vector(row.get("axis", [0,0,1])),
                            row["tolerance"], row.get("gap", 0)))
    scene = bpy.context.scene
    result = dict(asset=Path(bpy.data.filepath).name, frame=scene.frame_current, scene=scene.name,
                  units="Blender world units", pairs=rows)
    options = (args.before, args.edit_box, args.max_drift)
    if any(v is not None for v in options):
        if any(v is None for v in options):
            parser.error("Use --before, --edit-box and --max-drift together")
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        result["outside_edit"] = outside_edit(*options)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, allow_nan=False, indent=2)


if __name__ == "__main__":
    main()
