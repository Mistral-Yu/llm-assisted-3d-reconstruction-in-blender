"""Sample evaluated surface intersections between two object hierarchies in Blender."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree


def surfaces(scene, names):
    selected = set()
    for name in names:
        root = scene.objects.get(name)
        if root is None:
            raise ValueError(f"Missing object in active scene: {name}")
        group = {root, *root.children_recursive}.intersection(scene.objects)
        if any(o.is_instancer for o in group):
            raise ValueError(f"Realize instances on a review copy first: {name}")
        geometry = {o for o in group if o.type in {'MESH', 'CURVE', 'SURFACE', 'FONT'}}
        if not geometry:
            raise ValueError(f"No supported surfaces in hierarchy: {name}")
        selected.update(geometry)
    return sorted(selected, key=lambda o: o.name_full)


def surface_tree(obj, translation=None):
    mesh = obj.to_mesh()
    if mesh is None:
        raise ValueError(f"Cannot evaluate {obj.name_full}")
    try:
        mesh.calc_loop_triangles()
        if not mesh.loop_triangles:
            raise ValueError(f"No evaluated triangles: {obj.name_full}")
        transform = obj.matrix_world.copy()
        if translation is not None:
            transform.translation += translation
        return BVHTree.FromPolygons(
            [transform @ v.co for v in mesh.vertices],
            [tri.vertices[:] for tri in mesh.loop_triangles], all_triangles=True,
        )
    finally:
        obj.to_mesh_clear()


def sample(args):
    scene = bpy.context.scene
    moving = surfaces(scene, args.moving)
    against = surfaces(scene, args.against)
    if set(moving) & set(against):
        raise ValueError("Choose disjoint object hierarchies")
    start, end = args.frames
    if start >= end or args.substeps < 1:
        raise ValueError("Use increasing frames and a positive number of substeps")
    steps = max(args.substeps, 2 if end == start + 1 else 1)
    selected = set(moving + against)
    hits = defaultdict(list)
    initial = scene.frame_current, scene.frame_subframe
    count = (end - start) * steps + 1
    try:
        for tick in range(count):
            frame, sub = divmod(tick, steps)
            scene.frame_set(start + frame, subframe=sub / steps)
            graph = bpy.context.evaluated_depsgraph_get()
            # A beveled curve also exposes its own evaluated mesh at the same transform.
            if any(i.is_instance and i.parent and i.parent.original in selected
                   and (i.object.original != i.parent.original or i.matrix_world != i.parent.matrix_world)
                   for i in graph.object_instances):
                raise ValueError("Realize selected instances on a review copy first")
            trees = {o.original: surface_tree(o) for o in graph.objects if o.original in selected}
            if len(trees) != len(selected):
                raise ValueError("Some selected objects are missing from the evaluated view layer")
            for a in moving:
                for b in against:
                    if trees[a].overlap(trees[b]):
                        hits[a.name_full, b.name_full].append(start + tick / steps)
    finally:
        scene.frame_set(initial[0], subframe=initial[1])
    return {
        "asset": Path(bpy.data.filepath).name, "scene": scene.name,
        "view_layer": bpy.context.view_layer.name,
        "moving": [o.name_full for o in moving], "against": [o.name_full for o in against],
        "frames": args.frames, "substeps": steps, "samples": count,
        "status": "review_contacts" if hits else "no_sampled_intersections",
        "contacts": [{"moving": a, "against": b, "frames": frames}
                     for (a, b), frames in hits.items()],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--moving", action="append", required=True, help="Moving object or parent")
    parser.add_argument("--against", action="append", required=True, help="Neighbor or parent")
    parser.add_argument("--frames", nargs=2, type=int, required=True, metavar=("FIRST", "LAST"))
    parser.add_argument("--substeps", type=int, default=1, help="Samples per frame interval")
    parser.add_argument("--out", type=Path, required=True, help="New JSON report")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    report = sample(args)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    print(report["status"], report["samples"], "samples,", len(report["contacts"]), "pairs")
    if report["contacts"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
