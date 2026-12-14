# Camera preparation and registered renders

## Prepare a view

Follow the [camera pipeline](camera-registration.md#use-the-bundled-camera-pipeline). Run the helper with Python 3.10+ and the packages in `requirements.txt`. Choose the command for the source format. Each writes a new directory.

For renamed files or custom labels, use `--name` and check the photo against the registration. A basename mismatch produces a warning. Check full paths when captures reuse filenames. Track residuals measure the declared camera and points. Verify photo correspondence separately using identifiable features at several depths and near frame edges.

```sh
python -B "$SKILL_DIR/scripts/cameras/prepare_camera.py" colmap capture/sparse-text capture/frame.jpg views/front --name frame.jpg
python -B "$SKILL_DIR/scripts/cameras/prepare_camera.py" metashape capture/cameras.xml capture/frame.jpg views/rig --name frame --metashape-frame export
python -B "$SKILL_DIR/scripts/cameras/prepare_camera.py" realityscan capture/frame.xmp capture/frame.jpg views/aerial
python -B "$SKILL_DIR/scripts/cameras/prepare_camera.py" realityscan-csv capture/cameras.csv capture/frame.jpg views/aerial-csv
```

- **COLMAP.** Supply `cameras.txt` and `images.txt` from the same reconstruction. Use the exact registered image name, including its relative directory. Convert binary models with COLMAP's converter if needed. The text format requires a POINTS2D row after each image pose. It can be empty for a pose with no observations. A pose-only export needs the intervening rows before this reader can process it. Supported lenses are SIMPLE_PINHOLE, PINHOLE, SIMPLE_RADIAL, RADIAL, OPENCV and FULL_OPENCV. [File format](https://colmap.github.io/format.html)
- **Metashape.** Export one chunk with aligned cameras and adjusted frame-sensor calibrations. The helper reads radial, tangential and affine terms and composes rig sensor offsets where supplied. Use the default local frame for component-local geometry, or `--metashape-frame export` for geometry in the corresponding similarity-transformed frame. A projected/geographic CRS or a custom mesh export offset requires a separate, shared coordinate transformation. [Camera model and export conventions](https://www.agisoft.com/pdf/metashape-pro_2_2_en.pdf)
- **RealityScan / RealityCapture.** Use same-stem registration XMP or the **Internal/External camera parameters** CSV. Pair calibration with its matching images and check the [model export sidecar](#inspect-the-realityscan-model-export).

For binary COLMAP input:

```sh
mkdir -p capture/sparse-text
colmap model_converter --input_path capture/sparse/0 --output_path capture/sparse-text --output_type TXT
```

### RealityScan camera data

- **XMP.** The reader supports perspective and Brown3 with square pixels and zero skew. Use the original calibration dimensions and a same-stem photo. [Epic XMP export](https://rshelp.capturingreality.com/en-US/tools/xmpalign.htm)
- **CSV.** Use **Internal/External camera parameters** in **Grid plane** coordinates with the default camera rotation convention. The reader accepts current and legacy column names, using the corresponding `yaw` or `heading` column. The image name must match the row exactly. Use `--name` for renamed photos. Verify the export settings before interpreting CSV values as Cartesian XYZ. A CSV exported in longitude and latitude or with a custom Euler convention needs a different conversion.
- Export undistorted photos with their matching pinhole parameters. For a raw CSV, use `--realityscan-csv-lens brown` only for a confirmed Brown3 or Brown4 model, including its tangential variant, with square pixels and zero skew. Standard CSV exports omit the lens model and may omit aspect and skew. For K+Brown, export rectified images with the matching square-pixel, zero-skew pinhole calibration from RealityScan. [Epic lens model reference](https://rshelp.capturingreality.com/en-US/appbasics/settings_distortion_models.htm) Both formats omit the reference image dimensions in standard exports. Supply `--source-size WIDTH HEIGHT` for a known crop or nonuniform resize. [Epic camera geometry, sections 5.1 and A.1](https://forums.unrealengine.com/t/realitycapture-csv-exact-definition-of-roll-pitch-yaw-axis-order-intrinsic-or-extrinsic/2723068) · [Epic undistortion settings](https://rshelp.capturingreality.com/en-US/tools/undistort.htm)

### Inspect the RealityScan model export

Enable **Export an info file** and keep the matching `model.obj.rsInfo` or legacy `model.obj.rcInfo` beside the mesh. `Model` can record the CRS and `transformToModel`. `ModelExport` records the export profile, including the coordinate option, move, rotation and per-axis scale when present.

```sh
python -B "$SKILL_DIR/scripts/cameras/inspect_realityscan_info.py" capture/model.obj.rsInfo
```

Compare the model's coordinate option and scene transform to the camera export and Blender importer settings. Use **Same as XMP** for matching XMP or **Grid plane** for a matching Grid plane CSV. A format importer may add an axis conversion. Check shared landmarks and record the direction of any matrix before applying it. The inspector only prints the recorded values. Treat shifted or projected CRS, anisotropic scale, and a separate `ModelExport` profile as explicit cases to verify. Avoid applying the export settings again if the mesh already includes them. [Epic Model Export](https://rshelp.capturingreality.com/en-US/tools/export.htm)

## Choose the correct image domain

- Pair raw camera images with the original lens parameters. Supply display-sRGB RGB or grayscale images at 8 bits per channel. The tool samples the image into an ideal pinhole frame only when distortion or skew is present. Pixels with no valid source samples are marked white in `exclude.png`.
- For images already undistorted by the producer, use its matching pinhole calibration. The helper then copies decoded pixels to PNG without resampling. For another model, including a fisheye or division lens, export undistorted images **and their updated camera parameters together** in the source application. Unknown lens models stop with an error. A detected lens pole or fold on the sampled output grid also stops preparation: verify model, coefficient order and valid sensor coverage, or use a calibrated crop or the producer’s rectified export.
- For a **known** crop or resize already applied to the input, use `--crop LEFT TOP WIDTH HEIGHT` in original calibration pixels and/or `--resized-input`. The helper adjusts focal lengths, skew, and principal point. With a nontrivial EXIF orientation, choose `--orientation stored` or `upright` according to the calibrated frame. Preserve the original. A resized or cropped copy without known geometry needs fresh registration.
- `camera.json` records the rectified intrinsics, image and calibration dimensions, crop, scale, distortion terms, and Blender camera-to-world transform. Pixel coordinates use the top-left image corner as origin and the first pixel center is (0.5, 0.5). The photogrammetry world axes are preserved. Only the camera's local basis changes to Blender's convention.

## Render and measure

Use `scripts/cameras/blender_camera.py` to create the scored camera. For custom batch rendering, import and call its `apply_camera(scene, data, alignment=None)` for each bundle before both passes. A separate renderer needs an equivalent projection check using the camera and settings it actually renders with. Applying only the pose and horizontal focal length can omit vertical focal length, principal-point shift, image aspect, or crop. Save or log the applied camera settings per view. For beauty and ID passes, restore the same frame, pixel aspect, shifts, clipping and camera. Scene-level settings such as resolution and pixel aspect must also be applied per view when they vary.

Run from the project folder with the [installed helper path](platform-tools.md). The scene must already contain geometry in the camera's world frame. Choose clip distances in its length units. The comparison camera uses the calibrated resolution and disables the render border, stereo, compositing, and sequencer to preserve image coordinates.

```sh
mkdir -p checks
blender --background --disable-autoexec scene.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/cameras/blender_camera.py" -- views/rig/camera.json --clip 0.01 1000 --save checks/registered.blend --render checks/render.png
python -B "$SKILL_DIR/scripts/inspection/compare_views.py" views/rig/photo.png checks/render.png --exclude views/rig/exclude.png --grid 4x3
```

Omit `--exclude` when the bundle has no exclusion mask. With measured landmarks, add `--observations checks/landmarks.json --report checks/reprojection.json` to the Blender command. Each row in the JSON array is `[world_x, world_y, world_z, observed_u, observed_v]`. Supply observed points in the same rectified, cropped, scaled photo frame. Transform raw distorted labels with the calibrated model or mark them on the rectified image. Select distributed points independently of their residual. The report gives counts, behind-camera points, median, P95, and maximum pixel error for points in front. With known visible landmarks, add `--max-p95-px <tolerance>` to write the report and fail before saving or rendering if any supplied landmark is outside the frustum or the P95 exceeds the chosen pixel tolerance. Choose tolerance from source resolution and landmark uncertainty. Diagnose a failed control before tuning geometry. If measured features are unavailable, report the remaining camera uncertainty and compare stable image landmarks manually before using a pixel score as acceptance.

Inspect photo and render side by side and overlay the landmarks. Spatially consistent edge drift suggests an image transform or lens mismatch. For a stronger test, triangulate from two photographed views and measure on a third whose image coordinates were held out. Label camera-validation error separately from coverage, geometric fidelity, texture fidelity, and reconstruction quality. When source features reproject accurately and modeled edges still differ, test the frame transform on labeled controls and compare the modeled shape, support contacts, and occlusion before changing individual camera poses. Use an explicit `mathutils.Matrix` for Blender pose assignment. Read back rotation and translation after saving when applying a world-frame transform.
