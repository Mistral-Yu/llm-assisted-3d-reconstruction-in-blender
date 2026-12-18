"""Read a Blender mesh and registered cameras or save a deformed scene copy."""
import argparse
import fnmatch
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


def choose(scene, patterns):
    objects = [obj for obj in scene.objects if obj.type == "MESH"
               and any(fnmatch.fnmatchcase(obj.name, pat) for pat in patterns)]
    if not objects:
        raise ValueError(f"No meshes match {patterns}")
    return objects


def geometry(objects, graph):
    vertices, triangles = [], []
    for obj in objects:
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        offset = len(vertices)
        vertices.extend(tuple(evaluated.matrix_world @ vertex.co) for vertex in mesh.vertices)
        for triangle in mesh.loop_triangles:
            triangles.append(tuple(offset + index for index in triangle.vertices))
        evaluated.to_mesh_clear()
    return np.asarray(vertices), np.asarray(triangles)


def export(scene, objects, path):
    graph = bpy.context.evaluated_depsgraph_get()
    width, height = scene.render.resolution_x, scene.render.resolution_y
    vertices, triangles = geometry(objects, graph)
    cameras = {}
    for camera in scene.objects:
        if camera.type != "CAMERA" or camera.data.type != "PERSP":
            continue
        projection = camera.calc_matrix_camera(graph, x=width, y=height,
                                               scale_x=scene.render.pixel_aspect_x,
                                               scale_y=scene.render.pixel_aspect_y)
        cameras[camera.name] = {
            "world_to_camera": [list(row) for row in camera.matrix_world.normalized().inverted()],
            "projection": [list(row) for row in projection],
            "size": [width, height],
        }
    with path.open("xb") as output:
        np.savez_compressed(output, vertices=vertices, triangles=triangles,
                            cameras=json.dumps(cameras), object_names=[obj.name for obj in objects])


def write_local_shape_key(objects, parameters, output, preview=False):
    from contours.deformation import local_positions
    enabled = preview or parameters.get("validation", {}).get("status") == "supported"
    for obj in objects:
        inverse = obj.matrix_world.inverted()
        # Shape keys preserve the original geometry and the existing UV layout.
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        if not obj.data.shape_keys:
            obj.shape_key_add(name="Basis", from_mix=False)
        basis = obj.data.shape_keys.reference_key
        if len(obj.data.shape_keys.key_blocks) != 1:
            raise ValueError(f"{obj.name}: existing shape keys require explicit composition")
        key = obj.shape_key_add(name="Multi-view contour trial", from_mix=False)
        points = np.array([tuple(obj.matrix_world @ vertex.co) for vertex in basis.data])
        updated = local_positions(points, parameters)
        # Avoid round trips through the object transform at unchanged anchors.
        for index in np.flatnonzero(np.any(updated != points, axis=1)):
            key.data[int(index)].co = inverse @ Vector(updated[index])
        key.value = float(enabled)
    print("Contour trial shape key:", "on" if enabled else "off (pending review)")
    bpy.ops.wm.save_as_mainfile(filepath=str(output.resolve()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("meshes", nargs="+", help="Blender object names or shell-style patterns")
    parser.add_argument("--parameters", type=Path, help="Save a scene copy with the supplied fit applied")
    parser.add_argument("--preview-candidate", action="store_true",
                        help="Show the contour trial even when cross-view support is insufficient")
    parser.add_argument("--deform-with", action="append", default=[], help="Apply the same field to attached detail meshes")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    scene = bpy.context.scene
    objects = choose(scene, args.meshes)
    if args.parameters:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        attached = choose(scene, args.deform_with) if args.deform_with else []
        selected = list(dict.fromkeys(objects + attached))
        parameters = json.loads(args.parameters.read_text(encoding="utf-8"))
        if args.output.exists() or args.output.suffix.lower() != ".blend":
            raise ValueError("Save this trial to a new .blend path")
        if set(parameters.get("objects", [])) != {o.name for o in objects}:
            raise ValueError("Select the mesh objects used for this contour fit")
        if parameters.get("model") not in ("contour-rbf-v1", "edge-groups-v1"):
            raise ValueError("No applicable contour field; inspect the report")
        write_local_shape_key(selected, parameters, args.output, args.preview_candidate)
    else:
        export(scene, objects, args.output)


if __name__ == "__main__":
    main()
