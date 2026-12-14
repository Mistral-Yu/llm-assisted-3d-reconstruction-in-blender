# Optional 3DGS reference before modeling

Use a supplied or available splat when it can clarify placement, occlusions or a useful camera angle. Keep registered photos, the reviewed contours and supported MVS depth as independent evidence. Splat centers and rendered splat depth are unsuitable as direct surface measurements, particularly on shiny, transparent or moving parts.

## Identify the source

Record the capture and producer, the asset and usage terms, and whether the training views are known. Inspect the header and fingerprint with:

```sh
python3 -B "$SKILL_DIR/scripts/scans/blender_splat_reference.py" inspect capture.ply
```

A PLY can store a mesh, an ordinary point cloud, or Gaussian attributes. The helper identifies original-style 3DGS header fields and records SHA-256. Blender reads the payload. For other encodings use the producer's decoder or viewer and record its coordinate conventions. Keep observations from a splat that may have used evaluation photos within the fitting workflow and identify the training overlap in any reported evaluation.

## Match the registered views

Use two or more separated fitting cameras from [the existing camera preparation pipeline](camera-registration.md#use-the-bundled-camera-pipeline), with their matching prepared photos. When practical, include a side or grazing angle that exposes a support or an occluder. Blender 5.3+ can render an original-style splat PLY in an empty reference scene:

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  -P "$SKILL_DIR/scripts/scans/blender_splat_reference.py" -- render capture.ply checks/splat-reference \
  fit/front/camera.json fit/side/camera.json --source 'Producer and capture' --same-frame
```

Use `--same-frame` when the prepared camera source shares axes, scale and origin with the PLY. Otherwise use `--camera-to-splat frame.json`. Fit one proper similarity with shared landmarks or camera centers and check independent controls. The JSON uses the `world_from_source` key from `scripts/alignment/fit_world_frame.py`, with the PLY frame as the destination. Read the prepared camera's photo, resolution, pose and intrinsics as one unit. Preserve the crop and rectification. A fallback viewer must accept the same calibrated projection for matched comparisons.

Compare the numbered renders with the prepared photos identified in `reference.json`. Check landmarks at different depths and near image edges in multiple views. Record which regions match, which are occluded, and where floaters or drift make the splat unreliable. Limit use to supported regions. Keep any free-angle renders as exploration and verify corrections on reserved original photos. Use the [part inventory](part-placement.md#carry-the-photo-inventory-into-blender) to record the evidence and the angle needed next. Reference renders and PLY data stay outside deliverable geometry and textures.
