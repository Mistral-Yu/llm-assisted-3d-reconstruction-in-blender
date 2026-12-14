# Scene placement and coordinate transforms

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
python -B "$SKILL_DIR/scripts/alignment/fit_world_frame.py" controls.json frame.json
blender --background --disable-autoexec working-scene.blend --python-exit-code 1 --python "$SKILL_DIR/scripts/cameras/blender_camera.py" -- views/front/camera.json --world-frame frame.json --observations working-landmarks.json --report checks/aligned.json
```

Inspect `fit_errors` and `check_errors` before applying the file. The matrix maps source coordinates to the working world: `X_work = s R X_source + t`. Camera centers follow this rule; camera orientations take only the rotation. Provide landmark XYZ in the working frame and pixel UV in the rectified photo. Set clip distances in working units. The option places the new camera; the scene geometry must already be in that frame. When transforming an entire reconstruction, apply the same mapping once to all geometry, cameras and world-space tracks, retain the inverse, and compare the same images again. Preserve the original frame when control identities, held-out errors or floor/scale evidence remain inconclusive.

### Optional conversion of an existing Blender scene

Keep the current frame for ordinary reconstruction and comparison. Run a conversion only when the task needs a different frame, such as returning a model to its calibrated scan frame for texture transfer. Use [blender_apply_world_frame.py](../scripts/alignment/blender_apply_world_frame.py) with the saved `world_from_source` JSON to move an already registered static scene to working coordinates or back to its source coordinates.

```sh
blender -b --factory-startup --disable-autoexec scan-frame.blend --python-exit-code 1 \
  -P "$SKILL_DIR/scripts/alignment/blender_apply_world_frame.py" -- research/world-frame.json working-frame.blend --direction to-working
blender -b --factory-startup --disable-autoexec working-frame.blend --python-exit-code 1 \
  -P "$SKILL_DIR/scripts/alignment/blender_apply_world_frame.py" -- research/world-frame.json source-frame.blend --direction to-source
```

Choose the direction explicitly and provide a new output file. The default scope is the active scene. Use `--collection NAME` or repeat `--object NAME` to select an asset and its descendants. The tool transforms object roots without rewriting mesh vertices, keeps camera intrinsics and scales camera distances. For texture transfer, use the actual source frame named in the alignment and check correspondence with the registered photos.
