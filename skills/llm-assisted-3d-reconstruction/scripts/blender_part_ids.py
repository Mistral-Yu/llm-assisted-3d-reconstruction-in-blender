"""Export visible Cycles object indices for the annotated cameras in an audit manifest.
Run in a fresh Blender background process. The source .blend is never saved.
"""

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np
import OpenImageIO as oiio


sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_camera import apply_camera, apply_clip
from view_registration import registration


def export_channel(exr, dest, layer, allowed, expected_size):
    source = oiio.ImageInput.open(str(exr))
    if not source:
        raise ValueError(f"cannot open {exr}")
    try:
        subimage = 0
        while source.seek_subimage(subimage, 0):
            spec = source.spec()
            channels = list(spec.channelnames)
            matching = [
                i
                for i, ch in enumerate(channels)
                if ch in {f"{layer}.IndexOB.X", f"{layer}.Object Index.X"}
            ]
            if len(matching) == 1:
                break
            subimage += 1
        else:
            raise ValueError(f"no object index channel for view layer {layer}")
        if expected_size is not None and (spec.width, spec.height) != expected_size:
            raise ValueError(
                f"{dest}: expected {expected_size}, got {(spec.width, spec.height)}; "
                "use the matching camera_bundle and beauty settings"
            )
        i = matching[0]
        block = source.read_image(subimage, 0, i, i + 1, oiio.FLOAT)
        if block is None:
            raise ValueError(source.geterror())
        values = np.array(block, copy=True).reshape(spec.height, spec.width)
    finally:
        source.close()
    ids = values.astype(np.uint16)
    if not np.array_equal(ids, values) or not set(np.unique(ids)).issubset(allowed):
        raise ValueError("unexpected, fractional or invalid object indices")
    dest.parent.mkdir(parents=True, exist_ok=True)

    # Store exact integer labels as network-order grayscale16, with PNG row filter zero.
    def chunk(tag, contents):
        return (
            struct.pack(">I", len(contents))
            + tag
            + contents
            + struct.pack(">I", zlib.crc32(tag + contents))
        )

    height, width = ids.shape
    header = struct.pack(">IIBBBBB", width, height, 16, 0, 0, 0, 0)
    rows = ids.astype(">u2").view(np.uint8).reshape(height, width * 2)
    filtered = np.pad(rows, ((0, 0), (1, 0))).tobytes()
    payload = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(filtered))
        + chunk(b"IEND", b"")
    )
    with dest.open("xb") as output:
        output.write(payload)


def expected_view_size(base, view, bundle):
    size = tuple(bundle["size"]) if bundle is not None else None
    for key in ("photo", "render"):
        if not view.get(key):
            continue
        image = base / view[key]
        if not image.is_file():
            continue
        source = oiio.ImageInput.open(str(image))
        if not source:
            raise ValueError(f"{image}: cannot read image dimensions")
        try:
            spec = source.spec()
            image_size = (spec.width, spec.height)
        finally:
            source.close()
        if size is not None and size != image_size:
            raise ValueError(f"{view['id']}: {key} has size {image_size}, expected {size}")
        size = image_size
    return size


def run(path, view_layer):
    if not bpy.app.background:
        raise ValueError("run in background mode")
    data = json.loads(path.read_bytes())
    scene = bpy.context.scene
    layer = scene.view_layers[view_layer] if view_layer else bpy.context.view_layer
    allowed = {0}
    assigned = set()
    for obj in scene.objects:
        obj.pass_index = 0
    for name, part in data["parts"].items():
        index = part["index"]
        if type(index) is not int or not 1 <= index <= 32767 or index in allowed:
            raise ValueError(f"{name}: invalid or duplicate index")
        allowed.add(index)
        for object_name in part["objects"]:
            obj = scene.objects.get(object_name)
            if obj is None or object_name in assigned:
                raise ValueError(f"missing or multiply assigned object: {object_name}")
            obj.pass_index = index
            assigned.add(object_name)
    jobs = []
    seen = set()
    base = path.parent
    for view in data["views"]:
        if registration(view) == "visual_only" or "render_ids" not in view:
            continue
        if bool(view.get("camera")) == bool(view.get("camera_bundle")):
            raise ValueError(f"{view['id']}: supply exactly one of camera or camera_bundle")
        bundle = None
        camera = None
        if view.get("camera_bundle"):
            bundle = json.loads((base / view["camera_bundle"]).read_bytes())
            if any(bundle.get("lens_terms", {}).values()) and not bundle.get("rectified"):
                raise ValueError(f"{view['id']}: use a prepared pinhole camera bundle")
        else:
            camera = scene.objects.get(view["camera"])
            if camera is None or camera.type != "CAMERA":
                raise ValueError(f"{view['id']}: camera absent from scene")
        dest = (base / view["render_ids"]).resolve()
        if dest.suffix.lower() != ".png" or dest.exists() or dest in seen:
            raise ValueError(f"{dest}: expected a new distinct PNG path")
        frame = view.get("frame", scene.frame_current)
        subframe = view.get("subframe", scene.frame_subframe if "frame" not in view else 0.0)
        if type(frame) is not int or not 0 <= subframe < 1:
            raise ValueError(f"{view['id']}: frame must be an integer and subframe in [0, 1)")
        jobs.append((view, bundle, camera, dest, expected_view_size(base, view, bundle), frame, subframe))
        seen.add(dest)
    if not jobs:
        raise ValueError("manifest contains no render_ids destinations")
    if scene.render.use_multiview and any(bundle is None for _, bundle, *_ in jobs):
        raise ValueError("supply single-view cameras")
    alignment = json.loads((base / data["alignment"]).read_bytes()) if data.get("alignment") else None
    saved_raster = {
        key: getattr(scene.render, key)
        for key in ("resolution_x", "resolution_y", "resolution_percentage",
                    "pixel_aspect_x", "pixel_aspect_y", "use_border")
    }
    scene.render.engine = "CYCLES"
    layer.use_pass_object_index = True
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    if hasattr(scene.render.image_settings, "media_type"):
        scene.render.image_settings.media_type = "MULTI_LAYER_IMAGE"

    scene.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    scene.render.image_settings.color_depth = "32"
    with TemporaryDirectory() as tmp:
        exr = Path(tmp) / "indices.exr"
        for view, bundle, camera, dest, size, frame, subframe in jobs:
            if (scene.frame_current, scene.frame_subframe) != (frame, subframe):
                scene.frame_set(frame, subframe=subframe)
            if bundle is not None:
                camera = apply_camera(scene, bundle, alignment)
            else:
                # A previous bundle may have changed scene-level raster settings.
                for key, value in saved_raster.items():
                    setattr(scene.render, key, value)
                scene.camera = camera
            if "clip" in view:
                old_clip = camera.data.clip_start, camera.data.clip_end
                apply_clip(camera, *view["clip"])
            scene.render.filepath = str(exr)
            bpy.ops.render.render(write_still=True, layer=layer.name)
            export_channel(exr, dest, layer.name, allowed, size)
            if bundle is not None:
                camera_data = camera.data
                bpy.data.objects.remove(camera, do_unlink=True)
                bpy.data.cameras.remove(camera_data)
            elif "clip" in view:
                apply_clip(camera, *old_clip)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--view-layer")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    run(args.manifest, args.view_layer)
