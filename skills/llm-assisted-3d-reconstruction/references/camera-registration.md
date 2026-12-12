# Register and verify a calibrated view

Choose a workflow for each source photograph. For a scan mesh, import it into a reference-only collection in the same coordinate system and units as the cameras. Exclude that collection from asset renders and exports. A single known transform can align both to a working frame. For large geographic coordinates, move both near the origin together before relying on Blender's floating-point precision.

If lens parameters are missing, first check straight edges and held-out landmarks near the image borders. Estimate a lens from calibration images or well-distributed multi-view tracks when the residuals justify it. Record uncertainty when a single view cannot separate lens distortion from scene shape.

For calibrated photo/render scoring, verify the camera actually used by the beauty and ID renders. Measure reprojection on source tracks when available and use independently identified landmarks when available for a stronger check. Use shared tracks to test the import and render projection. Use separate evidence for camera accuracy, physical scale, and mesh fidelity.

## Choose the camera and reference workflow

Gather complementary references and [identify the target configuration](evidence-and-cameras.md#decide-what-to-reconstruct) first. Decide per view and region. A small photo set may still have enough overlap for SfM. Many similar views can lack useful parallax.

| Available evidence | Next step |
| --- | --- |
| Supplied or recovered calibration | [Prepare and check the paired image and camera](#use-the-bundled-camera-pipeline). |
| Missing poses, with shared stationary features and useful parallax | [Try sparse alignment](sparse-alignment.md) on a compatible subset. |
| Scattered photos, insufficient overlap or unreliable poses | [Work from photographs](#work-from-photographs-without-reliable-poses) and check a manual camera fit if supported. |

When a capture includes supplemental references, use each for the question it can answer. [Sparse points](#check-a-point-cloud-with-the-cameras) check the coordinate frame and projection. [A scan mesh](evidence-and-cameras.md#existing-photogrammetry-mesh) can constrain supported surfaces after registration. [MVS depth](mvs-reference.md) helps diagnose depth and placement. A [3DGS preview](splat-reference.md) shows layout and occlusion in complementary views.

## Judge registration before blockout

The agent reviews the original photos alongside the available tracks, overlays and reprojection statistics. Check which required regions are connected, whether stable features span the frame and multiple depths, and whether independent landmarks drift systematically. Judge errors against the detail being modeled at the working resolution. A low average can hide a weak side or disconnected group.

- **Reliable for this decision.** Use the checked cameras and only the supported point or surface evidence. Qualify dense geometry separately.
- **Mixed.** Keep the sound views. Limit weak regions to supported constraints, such as coarse placement. Keep separate components apart until their relative alignment is verified.
- **Correctable.** If a specific change to image orientation, crop, lens, subset or controls can resolve a mismatch, try it and recheck. Skip unchanged retries.
- **Insufficient or unresolved.** Continue visually for the affected views. Keep these photos in the inventory and record the limitation and what remains usable. In a [mixed audit](multiview-parts.md#review-a-part-across-views), explicitly mark unverified rows `"registration": "visual_only"` since omitted flags default to verified.

## Work from photographs without reliable poses

1. Group the available photographs by variant and date. Choose a clear anchor and note what each additional view reveals. Use drawings and known dimensions when available. Keep proportions relative if scale is unknown.
2. Locate shared corners, contacts, repeated spans and principal directions. A [checked planar mapping](contour-fitting.md#one-visible-plane) can estimate in-plane proportions from a single photo. Keep depth provisional. Build one editable blockout across views. Use oblique views for depth and overlaps when available. Keep unseen thickness and hidden faces provisional.
3. If several parts drift together, [check the camera](contour-fitting.md#check-the-camera) on separate static landmarks before changing geometry. A narrow baseline or a shared error in the anchors can still hide depth errors. Otherwise use approximate viewpoints for side-by-side inspection. Check silhouettes, openings, occlusion order and contacts. Avoid pixel scores, metric depth claims and camera-based texture transfer from unverified views.
4. [Reopen the neutral blockout](build-model.md#verify-the-blockout-across-views). Check any proposed change against a second source when available. A free view checks construction only. Record which features are observed, inferred or still unknown and proceed with authored materials.

## Record the camera fit

For views used to fit or measure geometry, link a short, readable record of each setup from the [research index](evidence-and-cameras.md#organize-the-research). Reuse saved camera bundles, tracks and reports. Keep the following together so another person can repeat a projection:

- Source ID, variant, image dimensions, pixel origin, orientation, crop, resize and distortion treatment. Identify the saved scene, camera and pose. Give the intrinsics and pose or link their exact saved values, including coordinate frame, units and any assumed scale.
- Feature IDs, observed image coordinates and corresponding 3D points or reproducible model anchors. Distinguish points used to fit shape or camera from checks reserved for each claim. If a check later guides an edit, disclose that reuse.
- Observed versus projected locations, residuals in pixels at the stated resolution, coverage and uncertainty. For many points, link the data and summarize by region. For visual references alone, note the visible constraints and unknowns. Leave unavailable parameters or scores unset.

## Use the bundled camera pipeline

For a supported calibrated source, execute the bundled Python scripts as the first camera run for a representative view. Use the resulting view bundle and camera to establish the baseline, then repeat the same pipeline for the remaining views.

1. Run [`prepare_camera.py`](../scripts/prepare_camera.py) with the source format below. Use its `camera.json`, prepared photo and any exclusion mask as one view bundle.
2. Run [`blender_camera.py`](../scripts/blender_camera.py) with that bundle's `camera.json` to create the Blender camera. In a batch renderer, import `apply_camera` from that same helper for each bundle. Keep format parsing and projection in the bundled code.
3. If a point cloud is available, [inspect it with the imported cameras](#check-a-point-cloud-with-the-cameras) before blockout. Record the source image ID, the commands or function used, the bundle, and the resulting registered render or reprojection report. Use the camera created by this path for the comparison.

When a helper fails, inspect its error, the input format and the runtime, then retry the bundled path with the corrected input or environment. For an unsupported export, use a supported re-export when available. If conversion remains blocked, record the exact input or runtime issue and continue only with work that can proceed independently of registration.

## Check a point cloud with the cameras

Import the cloud into a reference-only collection. Check the source frame, handedness, units and crop or resize. Apply the same source-to-working transform once to cameras and points. Check several separated camera positions with near and far features, including landmarks near the frame edges. Inspect camera direction, cloud placement, frustum counts and reprojection residuals before placing geometry. A matching import establishes consistency with the source reconstruction. Scale and physical shape require their own evidence.

For a COLMAP pinhole workspace, the Blender helper can load the cloud and reproject its actual imported vertices using matching track IDs. Use all files from the same reconstruction. Repeat for representative fitting views and preserve the reports.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$SKILL_DIR/scripts/blender_camera.py" -- \
  views/front/camera.json --colmap-points capture/points3D.txt --colmap-tracks capture/images.txt \
  --save checks/front-reference.blend --report checks/front-tracks.json
```

Add the same `--world-frame` used for the scene when needed. For distorted original tracks, use a matching producer-undistorted COLMAP workspace or supply verified image coordinates in the prepared image with `--observations`.

For any of the three producers, the same helper can load a point-only PLY or an NPZ array named `xyz` (finite `N×3`). Export the initial sparse tie points and matching camera calibration from the same alignment, then confirm that image, camera and cloud use the same coordinate frame and units. The shared `--world-frame` applies once to the camera and imported source cloud. Observations are already in **working** XYZ and prepared image pixels.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$SKILL_DIR/scripts/blender_camera.py" -- \
  views/front/camera.json --reference-cloud capture/tie-points.ply \
  --observations checks/front-landmarks.json --report checks/front-landmarks-report.json \
  --save checks/front-reference.blend
```

The COLMAP text import reads XYZ and uses point IDs for reprojection. Its saved cloud omits vertex colors. The NPZ import reads only `xyz`. Point-only PLY can retain vertex-color attributes. When color matters, check its source encoding and inspect the imported attribute separately from camera alignment.

- **RealityScan / RealityCapture.** Export registration XMP and sparse tie points from the same component. Verify export coordinate system, origin shift, units and orientation for both. The point-cloud export and registration have separate settings. [Registration XMP](https://rshelp.capturingreality.com/en-US/tools/xmpalign.htm) · [Sparse point export](https://rshelp.capturingreality.com/en-US/tutorials/commandline_1.htm)
- **Metashape.** Export the adjusted camera XML and tie points from the same chunk. Match the cloud to the selected local or similarity-transformed camera frame. A projected CRS or custom export shift is a separate transformation. [Metashape export formats](https://www.agisoft.com/pdf/metashape-pro_2_3_en.pdf#page=78)
- **All producers.** Check matched 3D landmarks against several photo observations. PLY and XYZ-only NPZ do not provide the track correspondences for the COLMAP-specific check. Choose landmarks on the imported cloud and confirm they match the photo. The landmark report checks the supplied XYZ and pixels, so it does not check the PLY/NPZ vertex positions automatically. Without matches, inspect the viewport qualitatively before using the cloud to choose placement. For a distant survey origin, recenter before PLY import or supply double-precision NPZ and a shared world frame. The saved point cloud is visible in the viewport and hidden from renders. Leave its collection out of export.


For a sparse COLMAP model with lens distortion, create a matching pinhole workspace. Run from the project directory and use the selected sparse component in place of `alignment/sparse/0`:

```sh
colmap image_undistorter --image_path images --input_path alignment/sparse/0 \
  --output_path alignment/undistorted --output_type COLMAP
mkdir -p alignment/pinhole-text
colmap model_converter --input_path alignment/undistorted/sparse \
  --output_path alignment/pinhole-text --output_type TXT
```

Prepare the views using the images under `alignment/undistorted/images/` and use `alignment/pinhole-text` for the camera calibration, tracks and points. For viewport inspection, assign the prepared photo to the matching Blender camera’s [Background Images](https://docs.blender.org/manual/en/latest/render/cameras.html#background-images), fit it to the camera frame, and adjust foreground opacity when comparing it with the mesh or points.

For dense depth or a reconstruction mesh, use the [optional MVS reference workflow](mvs-reference.md) to inspect its supported geometry or compare it with the authored model.

## Prepare a view

Run the helper with Python 3.10+ and the packages in `requirements.txt`. Choose the command for the source format. Each writes a new directory.

For renamed files or custom labels, use `--name` and check the photo against the registration. A basename mismatch produces a warning. Check full paths when captures reuse filenames. Track residuals measure the declared camera and points. Verify photo correspondence separately using identifiable features at several depths and near frame edges.

```sh
python -B "$SKILL_DIR/scripts/prepare_camera.py" colmap capture/sparse-text capture/frame.jpg views/front --name frame.jpg
python -B "$SKILL_DIR/scripts/prepare_camera.py" metashape capture/cameras.xml capture/frame.jpg views/rig --name frame --metashape-frame export
python -B "$SKILL_DIR/scripts/prepare_camera.py" realityscan capture/frame.xmp capture/frame.jpg views/aerial
python -B "$SKILL_DIR/scripts/prepare_camera.py" realityscan-csv capture/cameras.csv capture/frame.jpg views/aerial-csv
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
python -B "$SKILL_DIR/scripts/inspect_realityscan_info.py" capture/model.obj.rsInfo
```

Compare the model's coordinate option and scene transform to the camera export and Blender importer settings. Use **Same as XMP** for matching XMP or **Grid plane** for a matching Grid plane CSV. A format importer may add an axis conversion. Check shared landmarks and record the direction of any matrix before applying it. The inspector only prints the recorded values. Treat shifted or projected CRS, anisotropic scale, and a separate `ModelExport` profile as explicit cases to verify. Avoid applying the export settings again if the mesh already includes them. [Epic Model Export](https://rshelp.capturingreality.com/en-US/tools/export.htm)

## Choose the correct image domain

- Pair raw camera images with the original lens parameters. Supply display-sRGB RGB or grayscale images at 8 bits per channel. The tool samples the image into an ideal pinhole frame only when distortion or skew is present. Pixels with no valid source samples are marked white in `exclude.png`.
- For images already undistorted by the producer, use its matching pinhole calibration. The helper then copies decoded pixels to PNG without resampling. For another model, including a fisheye or division lens, export undistorted images **and their updated camera parameters together** in the source application. Unknown lens models stop with an error. A detected lens pole or fold on the sampled output grid also stops preparation: verify model, coefficient order and valid sensor coverage, or use a calibrated crop or the producer’s rectified export.
- For a **known** crop or resize already applied to the input, use `--crop LEFT TOP WIDTH HEIGHT` in original calibration pixels and/or `--resized-input`. The helper adjusts focal lengths, skew, and principal point. With a nontrivial EXIF orientation, choose `--orientation stored` or `upright` according to the calibrated frame. Preserve the original. A resized or cropped copy without known geometry needs fresh registration.
- `camera.json` records the rectified intrinsics, image and calibration dimensions, crop, scale, distortion terms, and Blender camera-to-world transform. Pixel coordinates use the top-left image corner as origin and the first pixel center is (0.5, 0.5). The photogrammetry world axes are preserved. Only the camera's local basis changes to Blender's convention.

## Render and measure

Use `scripts/blender_camera.py` to create the scored camera. For custom batch rendering, import and call its `apply_camera(scene, data, alignment=None)` for each bundle before both passes. A separate renderer needs an equivalent projection check using the camera and settings it actually renders with. Applying only the pose and horizontal focal length can omit vertical focal length, principal-point shift, image aspect, or crop. Save or log the applied camera settings per view. For beauty and ID passes, restore the same frame, pixel aspect, shifts, clipping and camera. Scene-level settings such as resolution and pixel aspect must also be applied per view when they vary.

Run from the project folder with the [installed helper path](platform-tools.md). The scene must already contain geometry in the camera's world frame. Choose clip distances in its length units. The comparison camera uses the calibrated resolution and disables the render border, stereo, compositing, and sequencer to preserve image coordinates.

```sh
mkdir -p checks
blender --background --disable-autoexec scene.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/blender_camera.py" -- views/rig/camera.json --clip 0.01 1000 --save checks/registered.blend --render checks/render.png
python -B "$SKILL_DIR/scripts/compare_views.py" views/rig/photo.png checks/render.png --exclude views/rig/exclude.png --grid 4x3
```

Omit `--exclude` when the bundle has no exclusion mask. With measured landmarks, add `--observations checks/landmarks.json --report checks/reprojection.json` to the Blender command. Each row in the JSON array is `[world_x, world_y, world_z, observed_u, observed_v]`. Supply observed points in the same rectified, cropped, scaled photo frame. Transform raw distorted labels with the calibrated model or mark them on the rectified image. Select distributed points independently of their residual. The report gives counts, behind-camera points, median, P95, and maximum pixel error for points in front. With known visible landmarks, add `--max-p95-px <tolerance>` to write the report and fail before saving or rendering if any supplied landmark is outside the frustum or the P95 exceeds the chosen pixel tolerance. Choose tolerance from source resolution and landmark uncertainty. Diagnose a failed control before tuning geometry. If measured features are unavailable, report the remaining camera uncertainty and compare stable image landmarks manually before using a pixel score as acceptance.

Inspect photo and render side by side and overlay the landmarks. Spatially consistent edge drift suggests an image transform or lens mismatch. For a stronger test, triangulate from two photographed views and measure on a third whose image coordinates were held out. Label camera-validation error separately from coverage, geometric fidelity, texture fidelity, and reconstruction quality. When source features reproject accurately and modeled edges still differ, test the frame transform on labeled controls and compare the modeled shape, support contacts, and occlusion before changing individual camera poses. Use an explicit `mathutils.Matrix` for Blender pose assignment. Read back rotation and translation after saving when applying a world-frame transform.

## Diagnose scene placement

Start by comparing stationary landmarks across the frame, at more than one depth and, where available, in two or more views. Use fresh checks after any adjustment. Record the evidence, proposed cause, action or decision to preserve the frame, and the before/after errors. The observations option reports signed median (u,v) offsets, points behind the camera, points outside the image, points outside clipping depth, and points inside the frustum. Frustum counts do not test occlusion. Errors include every front-facing measurement, even if clipped or off-image.

| Observation | Discriminating check | Agent action |
| --- | --- | --- |
| Camera or subject far from Blender's origin; image looks correct | Reprojection agrees across views, points are in the frustum, and no world anchor was specified | Preserve the reconstruction frame. Frame the subject in the viewport for inspection. Off-center framing in a photo can be intentional. |
| View is empty despite small pixel errors | Compare positive depth, off-image and near/far clip counts. Check visibility flags and mesh coverage when the frustum contains the points. | Change clipping in the scene's units when supported by point depths. Inspect pose direction, axes and scene frame when points are behind or off-image. |
| All landmarks shift, stretch, rotate 90° or mirror in one image | Verify exact file, calibrated width/height, stored/upright EXIF pixels, crop, resize and principal point. Inspect asymmetric features to detect reflections. | Correct the image/calibration pair and remeasure. Alter pose only if the image domain is confirmed and independent pose evidence supports it. |
| Center agrees and edges drift, or displacement changes with depth | Check edge residuals in several quadrants against radial/tangential distortion, focal length and pixel aspect. Separate near and far tracks to test parallax. | Change one hypothesis at a time. Reuse the correct distortion coefficients or producer-rectified pair. Evaluate at held-out features before accepting. |
| Every view disagrees with an imported mesh, but the camera set agrees with its own survey points | Compare labeled 3D controls, units, handedness, export axes, the mesh import matrix, and component/export origins. A single switched or mirrored axis is not a proper rotation. | Resolve any axis convention first. If controls support it, map the camera set into the mesh world with one proper, uniform similarity. If only one view fails, check that view's inputs first. |
| Size, up direction or height looks wrong even though all projections agree | Images alone leave a common translation, rotation and uniform scale undetermined. Find a known distance, gravity/up cue, and physical support or survey controls. | Apply only the constraints supported by evidence. Use a known length to set scale, a supported floor plane and the observed up direction to level, and a chosen contact point for height. Yaw needs a heading or equivalent anchor. With no anchor, retain relative units and mark the missing constraints. |
| Object appears to float | Check the actual support surface and contact points in side views. The camera can legitimately be above ground; outliers, stairs, shelves or a sloping floor make the lowest mesh vertex unreliable. | Level the whole registered assembly only for a supported world-frame change. Adjust an individual object's contact only when its local geometry is wrong across evidence views. |
| World coordinates are very large relative to scene detail | Repeat with the same local origin subtracted from both cameras and geometry in double precision before Blender import. | Keep the local frame when residuals improve. Record the reversible transform to the survey frame. Recenter the source mesh before single-precision import if fine detail has already been lost. |

### Apply a measured world frame

If a scan is already in the desired working frame and camera poses are in another frame, provide corresponding **3D positions** in both frames. Use several distinct fixed landmarks spread through the volume, including a point above or below the fit plane when possible. Reserve separate controls for checking. Pick their tolerance in working units from the measurement precision and resolution. With only 2D labels, physical scale and gravity remain ambiguous unless other evidence constrains them.

Put rows of `[source_x, source_y, source_z, working_x, working_y, working_z]` in two JSON arrays named `fit` and `check`. Use at least three noncollinear fit points and one distinct check point. The least-squares fit uses every supplied control; inspect individual errors to catch wrong labels and unmodeled distortions. A plane alone cannot discriminate reflection through that plane. Test known distances, signed up, contact heights and noncoplanar held-out controls as appropriate.

```sh
python -B "$SKILL_DIR/scripts/fit_world_frame.py" controls.json frame.json
blender --background --disable-autoexec working-scene.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/blender_camera.py" -- views/front/camera.json --world-frame frame.json --observations working-landmarks.json --report checks/aligned.json
```

Inspect `fit_errors` and `check_errors` before applying the file. The matrix maps source coordinates to the working world: `X_work = s R X_source + t`. Camera centers follow this rule; camera orientations take only the rotation. Provide landmark XYZ in the working frame and pixel UV in the rectified photo. Set clip distances in working units. The option places the new camera; the scene geometry must already be in that frame. When transforming an entire reconstruction, apply the same mapping once to all geometry, cameras and world-space tracks, retain the inverse, and compare the same images again. Preserve the original frame when control identities, held-out errors or floor/scale evidence remain inconclusive.

### Optional conversion of an existing Blender scene

Keep the current frame for ordinary reconstruction and comparison. Run a conversion only when the task needs a different frame, such as returning a model to its calibrated scan frame for texture transfer. Use [blender_apply_world_frame.py](../scripts/blender_apply_world_frame.py) with the saved `world_from_source` JSON to move an already registered static scene to working coordinates or back to its source coordinates.

```sh
blender -b --factory-startup --disable-autoexec scan-frame.blend --python-exit-code 1 \
  -P "$SKILL_DIR/scripts/blender_apply_world_frame.py" -- research/world-frame.json working-frame.blend --direction to-working
blender -b --factory-startup --disable-autoexec working-frame.blend --python-exit-code 1 \
  -P "$SKILL_DIR/scripts/blender_apply_world_frame.py" -- research/world-frame.json source-frame.blend --direction to-source
```

Choose the direction explicitly and provide a new output file. The default scope is the active scene. Use `--collection NAME` or repeat `--object NAME` to select an asset and its descendants. The tool transforms object roots without rewriting mesh vertices, keeps camera intrinsics and scales camera distances. For texture transfer, use the actual source frame named in the alignment and check correspondence with the registered photos.
