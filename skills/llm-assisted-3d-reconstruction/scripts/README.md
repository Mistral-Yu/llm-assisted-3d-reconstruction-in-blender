# Find a reconstruction tool

Start with the task below. Each section links to examples and input requirements. Run commands from the project folder using the [platform guide](../references/platform-tools.md). Files named `blender_*.py` run inside Blender. Other commands use the project's Python environment.

## Folders

| Task | Folder |
| --- | --- |
| Evidence, object discovery and inventories | [research/](research/) |
| Camera calibration and view selection | [cameras/](cameras/) |
| Coordinate systems, planes and object placement | [alignment/](alignment/) |
| MVS and 3D Gaussian splat references | [scans/](scans/) |
| Multi-view comparison and error localization | [inspection/](inspection/) |
| Silhouette checks and shape fitting | [contours/](contours/) |
| Lighting, textures and materials | [appearance/](appearance/) |
| Mesh checks, motion and export | [scene/](scene/) |
| Lossless intermediate storage | [cache/](cache/) |

When upgrading from v0.3.7, replace each old command path with the linked path below. File names and command arguments are unchanged. For Python imports, add this directory to the import path and use the folder name, for example `from inspection.compare_views import ssim_map`.

## Research and inventory

[Subject register](../references/subject-register.md) · [Project context](../references/research-context.md) · [Object discovery](../references/item-discovery.md)

| Task | Command |
| --- | --- |
| Initialize an item register and check evidence before editing | [check_research.py](research/check_research.py) |
| Retrieve one item's evidence or record an edit | [research_context.py](research/research_context.py) |
| Select fresh photo crops to look for missed objects | [discover_items.py](research/discover_items.py) |
| Export object names and inventory IDs from the saved scene | [blender_inventory.py](research/blender_inventory.py) |
| Tile photos, draft additions or reconcile photos, records and the scene | [inventory_review.py](research/inventory_review.py) |

## Cameras and view selection

[Camera registration](../references/camera-registration.md) · [View coverage](../references/view-coverage.md)

| Task | Command |
| --- | --- |
| Inspect RealityScan export settings | [inspect_realityscan_info.py](cameras/inspect_realityscan_info.py) |
| Prepare a calibrated view and rectify the photo if needed | [prepare_camera.py](cameras/prepare_camera.py) |
| Import a prepared camera and check projection | [blender_camera.py](cameras/blender_camera.py) |
| Index observed regions and shared tracks | [view_coverage.py](cameras/view_coverage.py) |
| Select complementary working photos | [select_views.py](cameras/select_views.py) |
| Find gaps in photo coverage, records and render checks | [audit_coverage.py](cameras/audit_coverage.py) |

## Coordinates and placement

[Frame alignment](../references/scene-alignment.md) · [Part placement](../references/part-placement.md#record-provisional-3d-placements)

| Task | Command |
| --- | --- |
| Estimate a coordinate transform from paired control points | [fit_world_frame.py](alignment/fit_world_frame.py) |
| Apply a coordinate transform to a scene or selected hierarchies | [blender_apply_world_frame.py](alignment/blender_apply_world_frame.py) |
| Fit a candidate support plane and verify it in photos | [fit_support_plane.py](alignment/fit_support_plane.py) · [review_support_planes.py](alignment/review_support_planes.py) |
| Estimate item locations from masks and tracks | [estimate_part_placements.py](alignment/estimate_part_placements.py) |
| Fit a rectangular guide before blockout | [fit_rectangle.py](alignment/fit_rectangle.py) |
| Propose photo pixels for corners of a placed planar face | [propose_corners.py](alignment/propose_corners.py) |
| Measure points, distances or rectangular faces across views | [triangulate_landmark.py](alignment/triangulate_landmark.py) |

## Scan references

[MVS](../references/mvs-reference.md) · [3DGS](../references/splat-reference.md)

| Task | Command |
| --- | --- |
| Check placement on separate working photos | [verify_placement.py](scans/verify_placement.py) · [guide](../references/mvs-reference.md#verify-a-placement) |
| Optionally triangulate a local laser scan crop | [mesh_scan_patch.py](scans/mesh_scan_patch.py) · [guide](../references/mvs-reference.md#use-an-existing-mesh-or-laser-scan) |
| Place points, edges and faces on verified surfaces | [blender_place_surface.py](scans/blender_place_surface.py) · [solver](scans/surface_placement.py) · [guide](../references/mvs-reference.md#place-points-edges-and-faces) |
| Fit a local relief and join a pre-UV blockout copy | [local_relief.py](scans/local_relief.py) · [blender_relief.py](scans/blender_relief.py) · [guide](../references/local-relief.md) |
| Build an optional dense reference and check geometry against it | [build_mvs_reference.py](scans/build_mvs_reference.py) · [blender_mvs_audit.py](scans/blender_mvs_audit.py) |
| Render a Gaussian splat as a reference | [blender_splat_reference.py](scans/blender_splat_reference.py) |

## Image comparison and contours

[Multi-view checks](../references/part-audit.md) · [Comparison sheets](../references/part-review.md) · [Contour fitting](../references/contour-fitting.md) · [Comparison loop](../references/comparison-loop.md)

| Task | Command |
| --- | --- |
| Compare a photo and a registered render | [compare_views.py](inspection/compare_views.py) |
| Export visible part IDs | [blender_part_ids.py](inspection/blender_part_ids.py) |
| Measure discrepancies across views and shortlist regions | [audit_parts.py](inspection/audit_parts.py) |
| Budget checks, project edits and render regions | [inspection_run.py](inspection/inspection_run.py) · [guide](../references/inspection-budget.md) · Internal workers for [rendering](inspection/blender_inspection.py) and [paired projection](inspection/blender_projection_pair.py) |
| Find new regressions across edits and recheck prior crops | [repair_review.py](inspection/repair_review.py) · [guide](../references/comparison-loop.md#run-a-short-repair-loop) |
| Prepare comparison crops and proposed review views | [review_parts.py](inspection/review_parts.py) |
| Check a camera on static landmarks | [check_camera.py](contours/check_camera.py) |
| Map image points to a known plane | [plane_points.py](contours/plane_points.py) |
| Preview local fits of a straight edge or related parts | [fit_edge.py](contours/fit_edge.py) |
| Build an optional silhouette reference | [visual_hull.py](contours/visual_hull.py) |
| Export mesh data, fit contours and apply a trial to a copy | [blender_mesh.py](contours/blender_mesh.py) · [fit_registered.py](contours/fit_registered.py) |

## Lighting, materials and textures

[Photo exposure](../references/capture-exposure.md) · [Appearance fitting](../references/appearance-fitting.md) · [Texture details](../references/authored-surfaces.md) · [texrecon](../references/texrecon.md)

| Task | Command |
| --- | --- |
| Inspect the working photographs before fitting | [inspect_photos.py](appearance/inspect_photos.py) |
| Render scene-linear passes or apply a reviewed trial | [blender_appearance.py](appearance/blender_appearance.py) |
| Test appearance, a shared display exposure or a final response curve | [fit_appearance.py](appearance/fit_appearance.py) |
| Inspect a candidate texture patch | [check_texture_patch.py](appearance/check_texture_patch.py) |
| Bake a masked patch into an existing UV map | [blender_texrecon.py](appearance/blender_texrecon.py) |

## Scene checks and export

[Geometry](../references/build-model.md) · [Delivery](../references/delivery.md)

| Task | Command |
| --- | --- |
| Render mesh cage edges | [blender_cage.py](scene/blender_cage.py) |
| Check contact, penetration, overhang, gaps and drift outside a repair | [blender_support.py](scene/blender_support.py) |
| Check for intersections during motion | [blender_motion_audit.py](scene/blender_motion_audit.py) |
| Check geometry and UVs when removing reference objects | [blender_reference_audit.py](scene/blender_reference_audit.py) |
| Export vegetation prototypes and placements | [blender_vegetation_export.py](scene/blender_vegetation_export.py) |

## Intermediate storage

Store, verify and restore generated files with [artifact_cache.py](cache/artifact_cache.py). See the [intermediate storage guide](../references/intermediate-cache.md) for shared chunks, compression and calculation reuse.

## Shared modules

Only the shared [pixel](image_pixels.py), [color](color_difference.py), [registration](view_registration.py) and [audit](audit_evidence.py) modules remain at this level. Run commands from the linked task folders.
