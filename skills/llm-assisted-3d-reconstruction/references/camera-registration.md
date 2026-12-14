# Register and verify a calibrated view

[Point cloud and camera checks](camera-cloud.md) · [Camera preparation and registered renders](camera-preparation.md) · [Scene placement and coordinate transforms](scene-alignment.md)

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

When a capture includes supplemental references, use each for the question it can answer. [Sparse points](camera-cloud.md#check-a-point-cloud-with-the-cameras) check the coordinate frame and projection. [A scan mesh](scan-quality.md#existing-photogrammetry-mesh) can constrain supported surfaces after registration. [MVS depth](mvs-reference.md) helps diagnose depth and placement. A [3DGS preview](splat-reference.md) shows layout and occlusion in complementary views.

## Judge registration before blockout

The agent reviews the original photos alongside the available tracks, overlays and reprojection statistics. Check which required regions are connected, whether stable features span the frame and multiple depths, and whether independent landmarks drift systematically. Judge errors against the detail being modeled at the working resolution. A low average can hide a weak side or disconnected group.

- **Reliable for this decision.** Use the checked cameras and only the supported point or surface evidence. Qualify dense geometry separately.
- **Mixed.** Keep the sound views. Limit weak regions to supported constraints, such as coarse placement. Keep separate components apart until their relative alignment is verified.
- **Correctable.** If a specific change to image orientation, crop, lens, subset or controls can resolve a mismatch, try it and recheck. Skip unchanged retries.
- **Insufficient or unresolved.** Continue visually for the affected views. Keep these photos in the inventory and record the limitation and what remains usable. In a [mixed audit](part-review.md#review-a-part-across-views), explicitly mark unverified rows `"registration": "visual_only"` since omitted flags default to verified.

## Work from photographs without reliable poses

1. Group the available photographs by variant and date. Choose a clear anchor and note what each additional view reveals. Use drawings and known dimensions when available. Keep proportions relative if scale is unknown.
2. Locate shared corners, contacts, repeated spans and principal directions. A [checked planar mapping](contour-fitting.md#one-visible-plane) can estimate in-plane proportions from a single photo. Keep depth provisional. Build one editable blockout across views. Use oblique views for depth and overlaps when available. Keep unseen thickness and hidden faces provisional.
3. If several parts drift together, [check the camera](contour-fitting.md#check-the-camera) on separate static landmarks before changing geometry. A narrow baseline or a shared error in the anchors can still hide depth errors. Otherwise use approximate viewpoints for side-by-side inspection. Check silhouettes, openings, occlusion order and contacts. Avoid pixel scores, metric depth claims and camera-based texture transfer from unverified views.
4. [Reopen the neutral blockout](build-model.md#verify-the-blockout-across-views). Check any proposed change against a second source when available. A free view checks construction only. Record which features are observed, inferred or still unknown and proceed with authored materials.

## Record the camera fit

For views used to fit or measure geometry, link a short, readable record of each setup from the [research index](research-notes.md#organize-the-research). Reuse saved camera bundles, tracks and reports. Keep the following together so another person can repeat a projection:

- Source ID, variant, image dimensions, pixel origin, orientation, crop, resize and distortion treatment. Identify the saved scene, camera and pose. Give the intrinsics and pose or link their exact saved values, including coordinate frame, units and any assumed scale.
- Feature IDs, observed image coordinates and corresponding 3D points or reproducible model anchors. Distinguish points used to fit shape or camera from checks reserved for each claim. If a check later guides an edit, disclose that reuse.
- Observed versus projected locations, residuals in pixels at the stated resolution, coverage and uncertainty. For many points, link the data and summarize by region. For visual references alone, note the visible constraints and unknowns. Leave unavailable parameters or scores unset.

## Use the bundled camera pipeline

For a supported calibrated source, execute the bundled Python scripts as the first camera run for a representative view. Use the resulting view bundle and camera to establish the baseline, then repeat the same pipeline for the remaining views.

1. Run [`prepare_camera.py`](../scripts/cameras/prepare_camera.py) with the [matching source format](camera-preparation.md#prepare-a-view). Use its `camera.json`, prepared photo and any exclusion mask as one view bundle.
2. Run [`blender_camera.py`](../scripts/cameras/blender_camera.py) with that bundle's `camera.json` to create the Blender camera. In a batch renderer, import `apply_camera` from that same helper for each bundle. Keep format parsing and projection in the bundled code.
3. If a point cloud is available, [inspect it with the imported cameras](camera-cloud.md#check-a-point-cloud-with-the-cameras) before blockout. Record the source image ID, the commands or function used, the bundle, and the resulting registered render or reprojection report. Use the camera created by this path for the [comparison](camera-preparation.md#render-and-measure).

When a helper fails, inspect its error, the input format and the runtime, then retry the bundled path with the corrected input or environment. For an unsupported export, use a supported re-export when available. If conversion remains blocked, record the exact input or runtime issue and continue only with work that can proceed independently of registration.
