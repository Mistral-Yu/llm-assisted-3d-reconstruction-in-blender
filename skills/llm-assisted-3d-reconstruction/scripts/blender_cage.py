"""Render visible edges of named Blender mesh control cages in a fresh background process."""

import argparse
import sys
from pathlib import Path

import bpy


def renderable_meshes(branch):
    if branch.exclude or branch.collection.hide_render:
        return
    for obj in branch.collection.objects:
        if obj.type == "MESH" and not obj.hide_render:
            yield obj
    for child in branch.children:
        yield from renderable_meshes(child)


def render_cage(args):
    if not bpy.app.background or not bpy.app.build_options.freestyle:
        raise ValueError("use a background Blender build with Freestyle enabled")
    scene = bpy.context.scene
    layer = bpy.context.view_layer
    camera = scene.objects.get(args.camera) if args.camera else scene.camera
    if camera is None or camera.type != "CAMERA":
        raise ValueError("choose a camera in the active scene")
    visible = set(renderable_meshes(layer.layer_collection))
    if args.collection:
        collection = bpy.data.collections.get(args.collection)
        if collection is None:
            raise ValueError(f"unknown collection: {args.collection}")
        meshes = [o for o in collection.all_objects if o in visible]
    else:
        meshes = []
        for name in args.object:
            obj = layer.objects.get(name)
            if obj not in visible:
                raise ValueError(
                    f"expected a renderable mesh in the active view layer: {name}"
                )
            if obj not in meshes:
                meshes.append(obj)
    path = args.output.resolve()
    if not meshes or not any(len(o.data.edges) for o in meshes):
        raise ValueError("the selection has no mesh control edges")
    if path.exists() or path.suffix.lower() != ".png":
        raise ValueError("choose a new PNG output path")
    scope = bpy.data.collections.new("Cage review selection")
    scene.collection.children.link(scope)
    for obj in meshes:
        scope.objects.link(obj)
        for modifier in obj.modifiers:
            modifier.show_render = False
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        mesh = obj.data
        if hasattr(bpy.types.MeshEdge, "use_freestyle_mark"):
            mesh.edges.foreach_set("use_freestyle_mark", [True] * len(mesh.edges))
        else:
            marks = mesh.attributes.get("freestyle_edge") or mesh.attributes.new(
                "freestyle_edge", "BOOLEAN", "EDGE"
            )
            marks.data.foreach_set("value", [True] * len(mesh.edges))
        mesh.update()

    neutral = bpy.data.materials.new("Cage review surface")
    neutral.use_nodes = True
    tree = neutral.node_tree
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (0.79, 0.82, 0.84, 1)
    tree.links.new(
        emission.outputs[0], tree.nodes.get("Material Output").inputs["Surface"]
    )
    layer.material_override = neutral
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = False
    scene.render.use_freestyle = True
    layer.use_freestyle = True
    fs = layer.freestyle_settings
    fs.mode = "EDITOR"
    fs.as_render_pass = False
    for existing in fs.linesets:
        existing.show_render = False
    lines = fs.linesets.new("Visible authored edges")
    lines.select_by_collection = True
    lines.collection = scope
    lines.select_by_visibility = True
    lines.visibility = "VISIBLE"
    lines.select_by_edge_types = True
    for prop in lines.bl_rna.properties:
        if prop.identifier.startswith("select_") and not prop.identifier.startswith(
            "select_by_"
        ):
            setattr(lines, prop.identifier, prop.identifier == "select_edge_mark")
    lines.linestyle = bpy.data.linestyles.new("Cage ink")
    lines.linestyle.color = (0.018, 0.028, 0.04)
    lines.linestyle.thickness = args.line_px
    scene.render.line_thickness_mode = "ABSOLUTE"
    scene.render.line_thickness = 1
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.use_single_layer = True
    scene.render.film_transparent = True
    fmt = scene.render.image_settings
    if hasattr(fmt, "media_type"):
        fmt.media_type = "IMAGE"
    fmt.file_format = "PNG"
    fmt.color_mode = "RGBA"
    fmt.color_depth = "8"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, layer=layer.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--object", action="append", help="exact mesh name; repeat as needed"
    )
    group.add_argument("--collection", help="mesh collection including descendants")
    p.add_argument("--camera", help="default: scene camera")
    p.add_argument("--line-px", type=float, default=1.25)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if not 0 < args.line_px <= 10:
        p.error("--line-px must be in (0, 10]")
    render_cage(args)
