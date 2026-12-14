"""Save a static Blender scene or selected object hierarchies in another coordinate frame."""

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import sys
from time import perf_counter
from uuid import uuid4

import bpy
from mathutils import Matrix
import numpy as np


def read_frame(path, direction):
    info = json.loads(path.read_bytes())
    frame = np.asarray(info["world_from_source"], dtype=np.float64)
    if (
        frame.shape != (4, 4)
        or not np.isfinite(frame).all()
        or not np.allclose(frame[3], [0, 0, 0, 1], atol=1e-10, rtol=0)
    ):
        raise ValueError("world_from_source must be a finite homogeneous 4×4 matrix")
    linear = frame[:3, :3]
    scale = float(np.linalg.norm(linear[:, 0]))
    if scale <= 0 or not np.isfinite(scale):
        raise ValueError("world_from_source must have positive scale")
    rotation = linear / scale
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6) or np.linalg.det(rotation) <= 0:
        raise ValueError("world_from_source must use a proper rotation and uniform scale")
    inverse = np.linalg.inv(frame)
    if "source_from_world" in info:
        saved = np.asarray(info["source_from_world"], dtype=np.float64)
        if saved.shape != (4, 4) or not np.allclose(saved, inverse, rtol=1e-6, atol=1e-8):
            raise ValueError("source_from_world disagrees with the inverse of world_from_source")
    if direction == "to-source":
        return inverse, 1.0 / scale
    return frame, scale


def select_objects(scene, object_names, collection_name):
    scene_objects = set(scene.objects)
    if collection_name:
        collection = bpy.data.collections.get(collection_name)
        if collection is None:
            raise ValueError(f"unknown collection: {collection_name}")
        selected = scene_objects.intersection(collection.all_objects)
    elif object_names:
        selected = {scene.objects.get(name) for name in object_names}
        if None in selected:
            raise ValueError("one or more named objects are absent from the active scene")
    else:
        selected = scene_objects
    if not selected:
        raise ValueError("no objects to transform in the active scene")

    # Include all scene descendants so no child is moved without being checked.
    children = defaultdict(list)
    for obj in scene_objects:
        children[obj.parent].append(obj)
    pending = list(selected)
    while pending:
        for child in children[pending.pop()]:
            if child not in selected:
                selected.add(child)
                pending.append(child)
    return selected


def scale_camera_distances(objects, scale):
    cameras = defaultdict(list)
    for obj in objects:
        if obj.type == "CAMERA":
            cameras[obj.data].append(obj)
    count = sum(len(owners) for owners in cameras.values())
    if abs(scale - 1.0) < 1e-8:
        return count
    for original, owners in cameras.items():
        if original.users > len(owners) or original.library:
            data = original.copy()
            for camera in owners:
                camera.data = data
        else:
            data = original
        fields = [(data, "clip_start"), (data, "clip_end"), (data.dof, "focus_distance")]
        if data.type == "ORTHO":
            fields.append((data, "ortho_scale"))
        for target, key in fields:
            expected = getattr(target, key) * scale
            setattr(target, key, expected)
            if not np.isclose(getattr(target, key), expected, rtol=1e-6, atol=1e-9):
                raise ValueError(f"{data.name}: scaled {key} is outside Blender's supported bounds")
    return count


def transform_scene(scene, objects, transform, scale):
    for other in bpy.data.scenes:
        if other != scene and any(obj in objects or obj.parent in objects for obj in other.objects):
            raise ValueError(f"selected objects also affect scene {other.name!r}; use a single-scene copy")
    if any(obj.library is not None for obj in objects):
        raise ValueError("selected objects must be editable local objects")

    bpy.context.view_layer.update()
    expected = {obj: transform @ np.asarray(obj.matrix_world, dtype=np.float64) for obj in objects}
    roots = [obj for obj in objects if obj.parent not in objects]
    for obj in roots:
        if obj.parent is None:
            obj.matrix_world = Matrix(expected[obj])
        else:
            if obj.parent_type != "OBJECT":
                raise ValueError(f"{obj.name}: include the parent of this bone- or vertex-parented object")
            # Keep the local transform and allow a non-uniformly scaled external parent.
            parent = np.asarray(obj.parent.matrix_world, dtype=np.float64)
            parent_inverse = np.asarray(obj.matrix_parent_inverse, dtype=np.float64)
            obj.matrix_parent_inverse = Matrix(np.linalg.solve(parent, transform @ parent @ parent_inverse))

    cameras = scale_camera_distances(objects, scale)
    bpy.context.view_layer.update()
    for obj, target in expected.items():
        if not np.allclose(np.asarray(obj.matrix_world), target, rtol=2e-6, atol=1e-5):
            raise ValueError(f"{obj.name}: the world transform did not follow the requested matrix; "
                             "check constraints, drivers, or hierarchy")
    return len(roots), cameras


def save_new(path):
    # Same-directory staging retains relative asset resolution and publishes without replacing a file.
    staging = path.with_name(f".world-frame-{uuid4().hex}.blend")
    try:
        result = bpy.ops.wm.save_as_mainfile(filepath=str(staging), relative_remap=True, copy=True)
        if "FINISHED" not in result:
            raise RuntimeError("Blender could not save the transformed scene")
        os.link(staging, path)
    finally:
        staging.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=("Example: blender -b --factory-startup --disable-autoexec source.blend "
                "--python-exit-code 1 -P scripts/alignment/blender_apply_world_frame.py -- research/world-frame.json "
                "working.blend --direction to-working"),
    )
    parser.add_argument("frame", type=Path, help="JSON with the world_from_source matrix")
    parser.add_argument("output", type=Path, help="new .blend file in an existing directory")
    parser.add_argument("--direction", choices=("to-working", "to-source"), required=True,
                        help="source → Blender working coordinates or the inverse")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--object", action="append", metavar="NAME", help="object and descendants; repeat as needed")
    selection.add_argument("--collection", metavar="NAME", help="collection and descendants in the active scene")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    try:
        if not bpy.app.background or not bpy.data.filepath:
            raise ValueError("open an input .blend in a Blender background process")
        output = args.output.absolute()
        if output.suffix.lower() != ".blend" or os.path.lexists(output) or not output.parent.is_dir():
            raise ValueError("supply a new .blend path in an existing directory")
        transform, scale = read_frame(args.frame, args.direction)
        scene = bpy.context.scene
        selected = select_objects(scene, args.object, args.collection)
        start = perf_counter()
        roots, cameras = transform_scene(scene, selected, transform, scale)
        elapsed = perf_counter() - start
        save_new(output)
    except (KeyError, TypeError, ValueError, OSError, RuntimeError, np.linalg.LinAlgError) as error:
        parser.exit(2, f"blender_apply_world_frame: {error}\n")
    print(f"{args.direction}: {len(selected)} objects, {roots} roots, {cameras} cameras, "
          f"scale {scale:.9g}, transform and checks {elapsed:.6f}s. Saved {output}")


if __name__ == "__main__":
    main()
