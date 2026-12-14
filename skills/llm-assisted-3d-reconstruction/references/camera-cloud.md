# Point cloud and camera checks

## Check a point cloud with the cameras

Import the cloud into a reference-only collection. Check the source frame, handedness, units and crop or resize. Apply the same source-to-working transform once to cameras and points. Check several separated camera positions with near and far features, including landmarks near the frame edges. Inspect camera direction, cloud placement, frustum counts and reprojection residuals before placing geometry. A matching import establishes consistency with the source reconstruction. Scale and physical shape require their own evidence.

For a COLMAP pinhole workspace, the Blender helper can load the cloud and reproject its actual imported vertices using matching track IDs. Use all files from the same reconstruction. Repeat for representative fitting views and preserve the reports.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$SKILL_DIR/scripts/cameras/blender_camera.py" -- \
  views/front/camera.json --colmap-points capture/points3D.txt --colmap-tracks capture/images.txt \
  --save checks/front-reference.blend --report checks/front-tracks.json
```

Add the same `--world-frame` used for the scene when needed. For distorted original tracks, use a matching producer-undistorted COLMAP workspace or supply verified image coordinates in the prepared image with `--observations`.

For any of the three producers, the same helper can load a point-only PLY or an NPZ array named `xyz` (finite `N×3`). Export the initial sparse tie points and matching camera calibration from the same alignment, then confirm that image, camera and cloud use the same coordinate frame and units. The shared `--world-frame` applies once to the camera and imported source cloud. Observations are already in **working** XYZ and prepared image pixels.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$SKILL_DIR/scripts/cameras/blender_camera.py" -- \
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
