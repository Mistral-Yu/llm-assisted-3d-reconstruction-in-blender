"""Check evaluated Blender geometry and UVs before and after removing known references."""

import argparse
import hashlib
import json
import sys
from array import array
from pathlib import Path

import bpy


TRANSFORM_ONLY_TYPES = {"EMPTY", "CAMERA", "LIGHT", "LIGHT_PROBE", "SPEAKER"}


def matrix_rows(matrix):
    return [list(row) for row in matrix]


def mesh_signature(obj, depsgraph):
    if obj.type in TRANSFORM_ONLY_TYPES:
        return None
    mesh = obj.to_mesh(preserve_all_data_layers=True, depsgraph=depsgraph)
    if mesh is None:
        return None
    try:
        digest = hashlib.sha256()
        for items, prop, kind, width in (
            (mesh.vertices, "co", "f", 3),
            (mesh.loops, "vertex_index", "i", 1),
            (mesh.polygons, "loop_total", "i", 1),
            (mesh.polygons, "material_index", "i", 1),
        ):
            values = array(kind, [0]) * (len(items) * width)
            items.foreach_get(prop, values)
            digest.update(values)
        uv_digest = hashlib.sha256()
        uv_digest.update(json.dumps([
            (layer.name, layer.active, layer.active_render, len(layer.uv))
            for layer in mesh.uv_layers
        ]).encode())
        for layer in mesh.uv_layers:
            coordinates = array("f", [0]) * (2 * len(layer.uv))
            layer.uv.foreach_get("vector", coordinates)
            uv_digest.update(coordinates)
        return {
            "sha256": digest.hexdigest(), "uv_sha256": uv_digest.hexdigest(),
            "vertices": len(mesh.vertices),
            "faces": len(mesh.polygons),
            "materials": [material.name_full if material else None for material in mesh.materials],
        }
    finally:
        obj.to_mesh_clear()


def snapshot(assets):
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = {obj.original: obj for obj in depsgraph.objects}
    objects = {}
    untested = []
    for obj in sorted(assets, key=lambda obj: obj.name_full):
        current = evaluated.get(obj)
        if current is None:
            untested.append(obj.name_full)
            continue
        mesh = mesh_signature(current, depsgraph)
        if mesh is None and obj.type not in TRANSFORM_ONLY_TYPES:
            untested.append(obj.name_full)
        objects[obj.name_full] = {"mesh": mesh, "matrix": matrix_rows(current.matrix_world)}
    cache = {}
    instances = []
    geometry_instances = 0
    unsupported_instances = set()
    for instance in depsgraph.object_instances:
        if not instance.is_instance or not instance.parent or instance.parent.original not in assets:
            continue
        obj = instance.object
        key = obj.as_pointer()
        if key not in cache:
            cache[key] = mesh_signature(obj, depsgraph)
        mesh = cache[key]
        if mesh is None and obj.type not in TRANSFORM_ONLY_TYPES:
            unsupported_instances.add(obj.name_full)
        if mesh and mesh["vertices"]:
            geometry_instances += 1
        value = {"source": obj.name_full, "mesh": mesh, "matrix": matrix_rows(instance.matrix_world)}
        instances.append(hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest())
    return {
        "objects": objects, "instance_count": len(instances),
        "geometry_instance_count": geometry_instances,
        "instances_sha256": hashlib.sha256("".join(sorted(instances)).encode()).hexdigest(),
        "untested_objects": untested, "untested_instance_types": sorted(unsupported_instances),
    }


def audit(asset_names, reference_names):
    def collect(names):
        collections = [bpy.data.collections[name] for name in names]
        return collections, {obj for coll in collections for obj in coll.all_objects}

    _, assets = collect(asset_names)
    collections, references = collect(reference_names)
    if not assets or not references or assets & references:
        raise ValueError("choose nonempty asset and reference collections with no shared objects")
    names = sorted(obj.name_full for obj in references)
    before = snapshot(assets)
    for obj in references:
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in collections:
        bpy.data.collections.remove(collection, do_unlink=True)
    # Force reevaluation when a node, modifier or driver lost an object or collection.
    for tree in bpy.data.node_groups:
        tree.update_tag()
    for obj in bpy.context.scene.objects:
        obj.update_tag(refresh={"DATA"})
    after = snapshot(assets)
    changed = [name for name in sorted(before["objects"].keys() | after["objects"].keys())
               if before["objects"].get(name) != after["objects"].get(name)]
    instance_change = before["instances_sha256"] != after["instances_sha256"]
    incomplete = any(side.get(key) for side in (before, after)
                     for key in ("untested_objects", "untested_instance_types"))
    has_geometry = after["geometry_instance_count"] or any(
        entry["mesh"] and entry["mesh"]["vertices"] for entry in after["objects"].values()
    )
    return {
        "scene": bpy.context.scene.name, "view_layer": bpy.context.view_layer.name,
        "frame": bpy.context.scene.frame_current, "removed_references": names,
        "before": before, "after": after, "changed_objects": changed,
        "instances_changed": instance_change,
        "status": "changed" if changed or instance_change else (
            "incomplete" if incomplete or not has_geometry else "independent_geometry"
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", action="append", required=True, help="production collection, repeatable")
    parser.add_argument("--reference", action="append", required=True, help="reference collection, repeatable")
    parser.add_argument("--out", type=Path, required=True, help="new JSON report")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if not bpy.app.background or not bpy.data.filepath:
        parser.error("open a saved scene in a disposable Blender background process")
    with args.out.open("x", encoding="utf-8") as output:
        result = audit(dict.fromkeys(args.asset), dict.fromkeys(args.reference))
        json.dump(result, output, indent=2)
        output.write("\n")
    print(result["status"], f"({len(result['removed_references'])} references removed)")
    if result["status"] != "independent_geometry":
        sys.exit(1)


if __name__ == "__main__":
    main()
