"""Render scene-linear Cycles evidence or apply a checked trial to a new Blender file."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
previous_bytecode_setting = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    from appearance.observations import exposure_stops, registered
finally:
    sys.dont_write_bytecode = previous_bytecode_setting


def fingerprint():
    if not bpy.data.filepath or not bpy.app.background:
        raise ValueError("Open a saved scene in a fresh background process")
    digest = hashlib.sha256()
    with open(bpy.data.filepath, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def light(scene, name):
    obj = scene.objects.get(name)
    if obj is None or obj.type != "LIGHT" or obj.hide_render:
        raise ValueError(f"{name}: expected a visible light")
    data = obj.data
    if data.library or data.users != 1 or data.animation_data or data.energy <= 0:
        raise ValueError(f"{name}: use a local, positive, unshared static light")
    return data


def socket(name, kind):
    material = bpy.data.materials.get(name)
    if not material or material.library or not material.node_tree or material.node_tree.animation_data:
        raise ValueError(f"{name}: expected an editable static material with nodes")
    tree = material.node_tree
    output = tree.get_output_node("CYCLES")
    links = output.inputs["Surface"].links if output else []
    node = links[0].from_node if links else None
    if not node or node.type != "BSDF_PRINCIPLED":
        raise ValueError(f"{name}: expected a direct Principled surface")
    if kind == "base_colors":
        for key in ("Metallic", "Transmission Weight", "Subsurface Weight"):
            if node.inputs[key].is_linked or node.inputs[key].default_value > 0.01:
                raise ValueError(f"{name}: select opaque non-metallic diffuse colors only")
        return node.inputs["Base Color"]
    value = node.inputs["Roughness"]
    if value.is_linked:
        raise ValueError(f"{name}: expected scalar roughness")
    return value


def apply(scene, report, output):
    if output.exists() or output.suffix.lower() != ".blend":
        raise ValueError("Choose a new .blend path")
    if report.get("scene_sha256") != fingerprint() or report.get("status") != "candidate":
        raise ValueError("Use the source scene and a supported trial")
    kind = report["stage"]
    if kind not in ("lights", "base_colors", "roughness") or not report.get("changes"):
        raise ValueError("Expected a light, color or roughness proposal")
    for name, value in report["changes"].items():
        if kind == "lights" and 0.25 <= value <= 4:
            light(scene, name).energy *= value
        elif kind == "roughness" and 0 <= value <= 1:
            socket(name, kind).default_value = value
        elif kind == "base_colors" and len(value) == 3 and all(0.5 <= v <= 2 for v in value):
            target = socket(name, kind)
            tree = target.id_data
            mix = tree.nodes.new("ShaderNodeMixRGB")
            mix.label, mix.blend_type, mix.use_clamp = "Relative albedo trial", "MULTIPLY", True
            mix.location = target.node.location.x - 210, target.node.location.y + 180
            mix.inputs[0].default_value = 1
            if target.is_linked:
                tree.links.new(target.links[0].from_socket, mix.inputs[1])
            else:
                mix.inputs[1].default_value = target.default_value
            mix.inputs[2].default_value = (*value, 1)
            tree.links.new(mix.outputs[0], target)
        else:
            raise ValueError(f"Unsupported adjustment for {name}")
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    bpy.ops.wm.save_as_mainfile(filepath=str(output.resolve()), copy=True)


def read_exr(path, layer):
    import OpenImageIO as oiio

    source = oiio.ImageInput.open(str(path))
    if not source:
        raise ValueError(f"Cannot open {path}")
    channels = {}
    try:
        index = 0
        prefix = layer + "."
        while source.seek_subimage(index, 0):
            names = source.spec().channelnames
            data = source.read_image(index, 0, 0, len(names), oiio.FLOAT)
            if data is None:
                raise ValueError(source.geterror())
            for i, key in enumerate(names):
                if key.startswith(prefix):
                    channels[key[len(prefix):]] = data[..., i]
            index += 1
    finally:
        source.close()

    def rgb(*names):
        for name in names:
            if name + ".R" in channels:
                return np.stack([channels[f"{name}.{c}"] for c in "RGB"], axis=-1)
        raise ValueError(f"Missing render pass {names[0]}")

    return rgb, channels


def extract(path, layer, groups, beauty):
    rgb, channels = read_exr(path, layer)
    result = {"linear": rgb("Combined")}
    if not np.allclose(channels["Combined.A"], 1, atol=1e-5):
        raise ValueError("Use an opaque, composited background")
    if not beauty:
        ids = channels.get("Material Index.X", channels.get("IndexMA.X"))
        if ids is None or not np.array_equal(ids, ids.astype(np.uint16)):
            raise ValueError("Expected integer material indices")
        result["index"] = ids.astype(np.uint16)
        result["diffuse"] = rgb("Diffuse Color", "DiffCol") * (
            rgb("Diffuse Direct", "DiffDir") + rgb("Diffuse Indirect", "DiffInd"))
        if groups:
            basis = np.stack([rgb("Combined_" + name) for name in groups], axis=-1)
            if not np.allclose(basis.sum(-1), result["linear"], rtol=2e-4, atol=2e-5):
                raise ValueError("Light groups do not reproduce Combined; keep the original lights")
            # Last group is the fixed illumination, including world and unselected emitters.
            result["basis"] = basis[..., :-1]
    if not all(np.isfinite(value).all() for value in result.values()):
        raise ValueError("Non-finite render data")
    return result


def configure(scene, layer, lights):
    for attr in ("combined", "material_index", "diffuse_color", "diffuse_direct", "diffuse_indirect"):
        setattr(layer, "use_pass_" + attr, True)
    for i, material in enumerate(bpy.data.materials, 1):
        if material.library or i > 32767:
            raise ValueError("Use local materials within the pass index range")
        material.pass_index = i
    if not lights:
        return []
    groups = [layer.lightgroups.add(name=f"Fit{i}").name for i in range(len(lights) + 1)]
    by_name = dict(zip(lights, groups))
    for obj in scene.objects:
        if obj.type in {"LIGHT", "MESH", "CURVE", "SURFACE", "FONT", "VOLUME", "META"}:
            obj.lightgroup = by_name.get(obj.name, groups[-1])
    if scene.world:
        scene.world.lightgroup = groups[-1]
    return groups


def render(scene, args):
    plan = json.loads(args.manifest.read_bytes())
    root = args.output.resolve()
    if scene.render.use_border or scene.render.use_multiview or scene.render.film_transparent:
        raise ValueError("Use an opaque full frame, one camera per view")
    if scene.render.engine != "CYCLES" or bpy.context.view_layer.material_override:
        raise ValueError("Use Cycles with the authored materials")
    if scene.display_settings.display_device != "sRGB":
        raise ValueError("Use sRGB output for native PNG comparisons")
    if args.beauty and (args.groups or args.roughness_step):
        raise ValueError("A beauty-only render cannot provide fitting passes")
    offsets = args.bracket_ev
    if offsets and (not args.beauty or args.test_only or args.check_only or len(set(offsets)) != len(offsets)
                    or not all(0 < abs(x) <= 2 for x in offsets)):
        raise ValueError("Use distinct nonzero offsets within two stops on working beauty views only")
    lights = plan.get("lights", []) if args.groups else []
    if len(lights) != len(set(lights)) or args.groups and not lights:
        raise ValueError("Provide distinct light names for --groups")
    for name in lights:
        light(scene, name)
    roughness = {}
    if not args.beauty:
        for name in plan.get("anchors", []):
            if not bpy.data.materials.get(name):
                raise ValueError(f"Unknown reference material {name}")
        for name in plan.get("base_colors", []):
            socket(name, "base_colors")
        for name in plan.get("roughness", []):
            value = socket(name, "roughness")
            value.default_value = min(1, max(0, value.default_value + args.roughness_step))
            roughness[name] = value.default_value
    views = []
    for view in registered(plan, args.manifest.parent):
        if (view["role"] == "test") != args.test_only:
            continue
        camera = scene.objects.get(view["camera"])
        if not camera or camera.type != "CAMERA":
            raise ValueError(f"Unknown camera {view['camera']}")
        views.append(view)
    if not views or (args.check_only and not any(v["role"] == "check" for v in views)):
        raise ValueError("No verified cameras in this split")
    layer = bpy.context.view_layer
    groups = [] if args.beauty else configure(scene, layer, lights)
    settings = scene.render
    settings.use_single_layer = True
    settings.use_compositing = settings.use_sequencer = False
    settings.resolution_percentage = args.percent
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = scene.cycles.use_adaptive_sampling = False
    scene.cycles.sample_clamp_direct = scene.cycles.sample_clamp_indirect = 0
    cfg = settings.image_settings
    cfg.use_preview = False
    cfg.color_management = "FOLLOW_SCENE"
    info = dict(scene_sha256=fingerprint(), lights=lights, roughness=roughness, step=args.roughness_step,
                anchors=plan.get("anchors", []), base_colors=plan.get("base_colors", []),
                materials={m.name: m.pass_index for m in bpy.data.materials},
                samples=args.samples, percent=args.percent, seed=scene.cycles.seed, views=[],
                display=[scene.view_settings.view_transform, scene.view_settings.look, scene.view_settings.exposure])
    if offsets:
        info["bracket_ev"] = offsets
    root.mkdir(parents=True, exist_ok=False)
    for i, row in enumerate(views):
        if args.check_only and row["role"] != "check":
            continue
        scene.camera = scene.objects[row["camera"]]
        if hasattr(cfg, "media_type"):
            cfg.media_type = "MULTI_LAYER_IMAGE"
        cfg.file_format, cfg.color_depth, cfg.exr_codec = "OPEN_EXR_MULTILAYER", "32", "ZIP"
        target = root / f"{i:04d}.exr"
        settings.filepath = str(target)
        bpy.ops.render.render(write_still=True)
        arrays = extract(target, layer.name, groups, args.beauty)
        entry = dict(row, file=f"{i:04d}.npz")
        np.savez(root / entry["file"], **arrays)
        info["views"].append(entry)
        if hasattr(cfg, "media_type"):
            cfg.media_type = "IMAGE"
        cfg.file_format, cfg.color_mode, cfg.color_depth = "PNG", "RGB", "8"
        # Known relative exposure belongs to each output branch once. EXR stays unmodified.
        original = scene.view_settings.exposure
        try:
            scene.view_settings.exposure = original + exposure_stops(row)
            image = bpy.data.images["Render Result"]
            image.save_render(str(root / f"{i:04d}.png"), scene=scene)
            for j, offset in enumerate(offsets):
                target_ev = original + exposure_stops(row) + offset
                scene.view_settings.exposure = target_ev
                if abs(scene.view_settings.exposure - target_ev) > 1e-5:
                    raise ValueError("Exposure exceeds Blender display limits")
                image.save_render(str(root / f"{i:04d}-ev{j}.png"), scene=scene)
        finally:
            scene.view_settings.exposure = original
        print(f"Appearance {i}: {row['id']}", flush=True)
    (root / "passes.json").write_text(json.dumps(info, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    collect = sub.add_parser("render")
    collect.add_argument("manifest", type=Path)
    collect.add_argument("output", type=Path)
    collect.add_argument("--samples", type=int, default=32)
    collect.add_argument("--percent", type=int, default=25)
    selection = collect.add_mutually_exclusive_group()
    selection.add_argument("--test-only", action="store_true")
    selection.add_argument("--check-only", action="store_true", help="Re-render just the verification cameras")
    collect.add_argument("--groups", action="store_true", help="Include selected Light Groups")
    collect.add_argument("--beauty", action="store_true", help="Only linear and display images")
    collect.add_argument("--bracket-ev", nargs="+", type=float, default=[],
                         help="Save alternate native display exposures from the same beauty render")
    collect.add_argument("--roughness-step", type=float, default=0, help="Trial offset for listed materials")
    save = sub.add_parser("apply")
    save.add_argument("report", type=Path)
    save.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if args.action == "apply":
        apply(bpy.context.scene, json.loads(args.report.read_bytes()), args.output)
    else:
        if not 1 <= args.percent <= 100 or args.samples < 1 or not -1 <= args.roughness_step <= 1:
            parser.error("Use positive samples, a percentage in 1..100 and a finite roughness step in [-1,1]")
        render(bpy.context.scene, args)


if __name__ == "__main__":
    main()
