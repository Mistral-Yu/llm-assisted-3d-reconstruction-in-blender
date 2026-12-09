"""Export object-backed scatter prototypes and their evaluated placements."""

import argparse
import json
import math
from pathlib import Path
import sys
import tempfile

import bpy
from mathutils import Matrix


def read_scatter(names, view_layer, depsgraph, basis):
    missing = set(names) - set(view_layer.objects.keys())
    if missing:
        raise ValueError(f"scatter objects outside the active view layer: {', '.join(sorted(missing))}")

    inverse_basis = basis.inverted()
    by_host = {name: 0 for name in names}
    placements = {}
    for instance in depsgraph.object_instances:
        if not instance.is_instance or instance.parent is None:
            continue
        host = instance.parent.original.name
        if host not in by_host:
            continue

        source = instance.object.original
        if source.type != "MESH" or not source.data.polygons:
            raise ValueError(f"{host}: {source.name_full} is not a surface mesh prototype")
        if source.modifiers or source.data.shape_keys:
            raise ValueError(f"{source.name_full}: prepare a static prototype mesh before export")

        matrix = basis @ instance.matrix_world @ inverse_basis
        axes = matrix.to_3x3()
        lengths = [axis.length for axis in axes.col]
        if not all(math.isfinite(value) for row in matrix for value in row):
            raise ValueError(f"{host}: non-finite placement of {source.name_full}")
        if min(lengths) == 0 or axes.determinant() <= 0:
            raise ValueError(f"{host}: singular or mirrored placement of {source.name_full}")
        directions = [axis.normalized() for axis in axes.col]
        if any(abs(directions[a].dot(directions[b])) > 1e-5 for a, b in ((0, 1), (0, 2), (1, 2))):
            raise ValueError(f"{host}: sheared placement of {source.name_full}")

        values = [matrix[row][col] for col in range(4) for row in range(4)]
        placements.setdefault(source, []).append((host, values))
        by_host[host] += 1

    empty = [name for name, count in by_host.items() if not count]
    if empty:
        raise ValueError(f"no evaluated object-backed mesh instances for: {', '.join(empty)}")
    return placements, by_host


def export_prototypes(path, placements, meters_per_unit):
    scene = bpy.data.scenes.new("Vegetation export")
    bpy.context.window.scene = scene
    manifest = []
    for index, source in enumerate(sorted(placements, key=lambda obj: (
        obj.name_full, obj.library.filepath if obj.library else "",
    )), 1):
        mesh = source.data.copy()
        mesh.transform(Matrix.Scale(meters_per_unit, 4))
        for slot_index, slot in enumerate(source.material_slots):
            if slot.link == "OBJECT":
                mesh.materials[slot_index] = slot.material
        prototype = bpy.data.objects.new(f"vegetation_{index:03d}", mesh)
        scene.collection.objects.link(prototype)
        manifest.append({
            "mesh_node": prototype.name,
            "source": source.name_full,
            "uv_layers": list(mesh.uv_layers.keys()),
            "placements": [
                {"scatter": host, "matrix": matrix}
                for host, matrix in sorted(placements[source])
            ],
        })
    bpy.context.view_layer.update()
    result = bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_active_scene=True,
        export_yup=True, export_animations=False,
    )
    if result != {"FINISHED"} or not path.is_file():
        raise ValueError("prototype GLB export did not finish")
    return manifest


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example after Blender's --: --scatter 'Grass scatter' --out exports/grass",
    )
    parser.add_argument("--scatter", action="append", required=True, metavar="OBJECT",
                        help="exact object name in the active view layer; repeat for several scatters")
    parser.add_argument("--out", required=True, type=Path,
                        help="new output directory under an existing parent")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    out = args.out.expanduser().absolute()
    if out.exists() or out.is_symlink():
        parser.error(f"output already exists: {out}")
    if not out.parent.is_dir():
        parser.error(f"output parent directory does not exist: {out.parent}")

    try:
        source_scene = bpy.context.scene
        scale = source_scene.unit_settings.scale_length
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError("scene unit scale must be positive and finite")
        basis = Matrix.Rotation(-math.pi / 2, 4, "X") @ Matrix.Scale(scale, 4)
        placements, counts = read_scatter(
            args.scatter, bpy.context.view_layer, bpy.context.evaluated_depsgraph_get(), basis,
        )
        frame = source_scene.frame_current + source_scene.frame_subframe
        with tempfile.TemporaryDirectory(prefix=".vegetation-", dir=out.parent) as folder:
            temporary = Path(folder)
            prototypes = export_prototypes(temporary / "prototypes.glb", placements, scale)
            (temporary / "placements.json").write_text(json.dumps({
                "version": 1,
                "coordinates": "glTF right-handed Y-up meters",
                "matrix_order": "column-major",
                "prototype_file": "prototypes.glb",
                "frame": frame,
                "counts_by_scatter": counts,
                "prototypes": prototypes,
            }, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            out.mkdir()
            for name in ("prototypes.glb", "placements.json"):
                (temporary / name).rename(out / name)
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))

    print(f"Exported {len(prototypes)} prototypes and {sum(counts.values())} placements to {out}")


if __name__ == "__main__":
    main()
