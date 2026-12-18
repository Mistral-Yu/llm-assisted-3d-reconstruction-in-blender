"""Private background worker for inspection_run. No scene saves or foreground edits."""
import json
from pathlib import Path
import struct
import sys
import time

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cameras.blender_camera import apply_camera, apply_clip
from view_registration import require_measurement_camera


def border(render, size, rect):
    """Upper-left origin, exclusive upper bounds. Nudge past float truncation."""
    w, h = size
    render.resolution_percentage = 100
    render.resolution_x, render.resolution_y = w, h
    render.use_border = render.use_crop_to_border = bool(rect)
    if not rect:
        return size
    x, y, r, b = rect
    if not (0 <= x < r <= w and 0 <= y < b <= h):
        raise ValueError("invalid inspection bounds")
    render.border_min_x, render.border_min_y = 0, 0
    render.border_max_x = min(1., (r + .0625) / w)
    render.border_max_y = min(1., (h - y + .0625) / h)
    render.border_min_x = (x + .0625) / w
    render.border_min_y = (h - b + .0625) / h
    return [r-x, b-y]


def projected(scene, camera, names, size):
    """Conservative screen bounds for explicitly edited objects, including modifiers."""
    import math
    from mathutils import Vector
    graph = bpy.context.evaluated_depsgraph_get()
    cam = camera.evaluated_get(graph)
    w, h = size
    render = scene.render
    projection = cam.calc_matrix_camera(graph, x=w, y=h, scale_x=render.pixel_aspect_x,
                                        scale_y=render.pixel_aspect_y)
    inverse = cam.matrix_world.normalized().inverted()
    if cam.data.type not in {"PERSP", "ORTHO"}:
        raise ValueError("registered inspections require perspective or orthographic cameras")
    boxes = {}
    for name in names:
        if name not in scene.objects:
            continue
        obj = scene.objects[name].evaluated_get(graph)
        if obj.type not in {"MESH", "CURVE", "SURFACE", "FONT"}:
            raise ValueError("use a broad survey for lights, instances or unsupported cameras")
        pts = [inverse @ obj.matrix_world @ Vector(c) for c in obj.bound_box]
        near, far = cam.data.clip_start, cam.data.clip_end
        if all(-p.z < near for p in pts) or all(-p.z > far for p in pts):
            boxes[name] = None
        elif any(-p.z < near for p in pts):
            boxes[name] = [0, 0, w, h]
        else:
            clip = [projection @ p.to_4d() for p in pts]
            xs = [w * (.5 + .5 * p.x / p.w) for p in clip]
            ys = [h * (.5 - .5 * p.y / p.w) for p in clip]
            x, y = max(0, math.floor(min(xs))), max(0, math.floor(min(ys)))
            r, b = min(w, math.ceil(max(xs))), min(h, math.ceil(max(ys)))
            boxes[name] = [x, y, r, b] if x < r and y < b else None
    matrix = projection @ inverse
    return dict(boxes=boxes, matrix=[v for row in matrix for v in row])


def comparison_settings(scene):
    """Track global presentation and sampling, leaving the edited content free to change."""
    view, cycles = scene.view_settings, scene.cycles
    def overrides(layer, parents=()):
        # Creating ordinary visible collections is a content edit. Keep actual
        # visibility overrides, including their paths, independent of UI order.
        path = (*parents, layer.name)
        flags = (layer.exclude, layer.holdout, layer.indirect_only, layer.collection.hide_render)
        if any(flags):
            yield path, flags
        for child in layer.children:
            yield from overrides(child, path)

    dof = scene.camera.data.dof
    focus = dof.focus_object
    return dict(frame=[scene.frame_current, scene.frame_subframe],
                dof=[dof.focus_distance, dof.aperture_fstop, dof.aperture_blades, dof.aperture_ratio,
                     dof.aperture_rotation, list(focus.matrix_world.translation) if focus else None]
                    if dof.use_dof else None,
                display=scene.display_settings.display_device,
                color=[view.view_transform, view.look, view.exposure, view.gamma,
                       view.use_curve_mapping, scene.render.dither_intensity],
                cycles=[cycles.seed, cycles.use_animated_seed, cycles.use_denoising,
                        cycles.use_adaptive_sampling, cycles.adaptive_threshold, cycles.max_bounces,
                        cycles.diffuse_bounces, cycles.glossy_bounces, cycles.transmission_bounces,
                        cycles.sample_clamp_direct, cycles.sample_clamp_indirect],
                layers=[[v.name, v.use, v.samples, sorted(overrides(v.layer_collection))]
                        for v in scene.view_layers])


def run(path):
    if not bpy.app.background:
        raise RuntimeError("use a separate background Blender process")
    plan = json.loads(path.read_bytes())
    scene = bpy.context.scene
    render = scene.render
    render.engine = "CYCLES"
    render.use_persistent_data = True
    render.use_compositing = render.use_sequencer = render.use_multiview = False
    render.image_settings.file_format = "PNG"
    render.image_settings.color_depth = "8"
    render.image_settings.color_mode = "RGB"
    if render.film_transparent:
        raise ValueError("choose an opaque inspection background")
    scene.cycles.samples = plan["samples"]
    backend = plan["device"]
    project = plan.get("objects")
    if not project and backend != "CPU":
        pref = bpy.context.preferences.addons["cycles"].preferences
        pref.compute_device_type = backend
        pref.refresh_devices()
        if not any(d.type == backend for d in pref.devices):
            raise RuntimeError(f"{backend} not available")
        for d in pref.devices:
            d.use = d.type == backend
    scene.cycles.device = "CPU" if project or backend == "CPU" else "GPU"
    raster = (render.pixel_aspect_x, render.pixel_aspect_y)
    frame, sub = scene.frame_current, scene.frame_subframe
    costs = {False: [], True: []}
    with (path.parent / "completed.jsonl").open("x", encoding="utf8") as log:
        for n, job in enumerate(plan["jobs"]):
            prior = costs[bool(job["rect"])]
            predicted = max(job.get("estimate") or 0, sum(prior[-4:])/len(prior[-4:]) if prior else 0)
            if time.time() + predicted >= plan["until"]:
                break
            start = time.perf_counter()
            view = job["view"]
            if view["role"] != "fit" or view.get("registration", "verified") != "verified":
                raise ValueError("only registered fitting views can be rendered")
            scene.frame_set(view.get("frame", frame), subframe=view.get("subframe", 0 if "frame" in view else sub))
            render.pixel_aspect_x, render.pixel_aspect_y = raster
            bundle = job.get("bundle")
            if bundle:
                require_measurement_camera(view, bundle)
                cam = apply_camera(scene, bundle, plan["alignment"])
            else:
                cam = scene.objects[view["camera"]]
                if cam.type != "CAMERA":
                    raise ValueError("expected a camera")
                scene.camera = cam
            clip = cam.data.clip_start, cam.data.clip_end
            if "clip" in view:
                apply_clip(cam, *view["clip"])
            expected = border(render, job["size"], job["rect"])
            extra = projected(scene, cam, project or [], job["size"])
            if not project:
                extra["settings"] = comparison_settings(scene)
                dest = path.parent / f"{n:05d}.png"
                if dest.exists():
                    raise FileExistsError(dest)
                render.filepath = str(dest)
                bpy.ops.render.render(write_still=True)
                with dest.open("rb") as f:
                    if list(struct.unpack(">II", f.read(24)[16:24])) != expected:
                        raise ValueError("Blender output size differs from inspection bounds")
            if "clip" in view:
                apply_clip(cam, *clip)
            elapsed = time.perf_counter() - start
            costs[bool(job["rect"])].append(elapsed)
            print(json.dumps(dict(index=n, seconds=elapsed, version=bpy.app.version_string, **extra)), file=log, flush=True)
            print("Inspection", n, elapsed, flush=True)
            if bundle:
                data = cam.data
                bpy.data.objects.remove(cam, do_unlink=True)
                if not data.users:
                    bpy.data.cameras.remove(data)


if __name__ == "__main__":
    run(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
