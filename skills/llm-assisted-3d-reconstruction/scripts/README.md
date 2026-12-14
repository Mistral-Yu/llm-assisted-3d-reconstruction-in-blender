# Find a reconstruction tool

Start with the task below. Each section links to examples and input requirements. Run commands from the project folder using the [platform guide](../references/platform-tools.md). Files named `blender_*.py` run inside Blender. Other commands use the project's Python environment.

## Research and inventory

[Subject register](../references/subject-register.md) · [Project context](../references/research-context.md) · [Object discovery](../references/item-discovery.md)

| Task | Command |
| --- | --- |
| Initialize an item register and check evidence before editing | [check_research.py](check_research.py) |
| Retrieve one item's evidence or record an edit | [research_context.py](research_context.py) |
| Select fresh photo crops to look for missed objects | [discover_items.py](discover_items.py) |
| Export object names and inventory IDs from the saved scene | [blender_inventory.py](blender_inventory.py) |
| Tile photos, draft additions or reconcile photos, records and the scene | [inventory_review.py](inventory_review.py) |

## Cameras and view selection

[Camera registration](../references/camera-registration.md) · [View coverage](../references/view-coverage.md)

| Task | Command |
| --- | --- |
| Inspect RealityScan export settings | [inspect_realityscan_info.py](inspect_realityscan_info.py) |
| Prepare a calibrated view and rectify the photo if needed | [prepare_camera.py](prepare_camera.py) |
| Import a prepared camera and check projection | [blender_camera.py](blender_camera.py) |
| Index observed regions and shared tracks | [view_coverage.py](view_coverage.py) |
| Select complementary working photos | [select_views.py](select_views.py) |
| Find gaps in photo coverage, records and render checks | [audit_coverage.py](audit_coverage.py) |

## Coordinates, depth and placement

[Frame alignment](../references/scene-alignment.md) · [Part placement](../references/part-placement.md#record-provisional-3d-placements) · [MVS](../references/mvs-reference.md) · [3DGS](../references/splat-reference.md)

| Task | Command |
| --- | --- |
| Estimate a coordinate transform from paired control points | [fit_world_frame.py](fit_world_frame.py) |
| Apply a coordinate transform to a scene or selected hierarchies | [blender_apply_world_frame.py](blender_apply_world_frame.py) |
| Fit a candidate support plane and verify it in photos | [fit_support_plane.py](fit_support_plane.py) · [review_support_planes.py](review_support_planes.py) |
| Estimate item locations from masks and tracks | [estimate_part_placements.py](estimate_part_placements.py) |
| Measure points, distances or rectangular faces across views | [triangulate_landmark.py](triangulate_landmark.py) |
| Build an optional dense reference and check geometry against it | [build_mvs_reference.py](build_mvs_reference.py) · [blender_mvs_audit.py](blender_mvs_audit.py) |
| Render a Gaussian splat as a reference | [blender_splat_reference.py](blender_splat_reference.py) |

## Image comparison and contours

[Multi-view checks](../references/part-audit.md) · [Comparison sheets](../references/part-review.md) · [Contour fitting](../references/contour-fitting.md) · [Comparison loop](../references/comparison-loop.md)

| Task | Command |
| --- | --- |
| Compare a photo and a registered render | [compare_views.py](compare_views.py) |
| Export visible part IDs | [blender_part_ids.py](blender_part_ids.py) |
| Measure discrepancies across views and shortlist regions | [audit_parts.py](audit_parts.py) |
| Prepare comparison crops and proposed review views | [review_parts.py](review_parts.py) |
| Check a camera on static landmarks | [check_camera.py](contours/check_camera.py) |
| Map image points to a known plane | [plane_points.py](contours/plane_points.py) |
| Build an optional silhouette reference | [visual_hull.py](contours/visual_hull.py) |
| Export mesh data, fit contours and apply a trial to a copy | [blender_mesh.py](contours/blender_mesh.py) · [fit_registered.py](contours/fit_registered.py) |

## Lighting, materials and textures

[Photo exposure](../references/capture-exposure.md) · [Appearance fitting](../references/appearance-fitting.md) · [Texture details](../references/authored-surfaces.md) · [texrecon](../references/texrecon.md)

| Task | Command |
| --- | --- |
| Inspect the working photographs before fitting | [inspect_photos.py](appearance/inspect_photos.py) |
| Render scene-linear passes or apply a reviewed trial | [blender_appearance.py](appearance/blender_appearance.py) |
| Estimate an appearance change or an optional final display response | [fit_appearance.py](appearance/fit_appearance.py) |
| Inspect a candidate texture patch | [check_texture_patch.py](check_texture_patch.py) |
| Bake a masked patch into an existing UV map | [blender_texrecon.py](blender_texrecon.py) |

## Scene checks and export

[Geometry](../references/build-model.md) · [Delivery](../references/delivery.md)

| Task | Command |
| --- | --- |
| Render mesh cage edges | [blender_cage.py](blender_cage.py) |
| Check for intersections during motion | [blender_motion_audit.py](blender_motion_audit.py) |
| Check geometry and UVs when removing reference objects | [blender_reference_audit.py](blender_reference_audit.py) |
| Export vegetation prototypes and placements | [blender_vegetation_export.py](blender_vegetation_export.py) |

## For contributors

- [inspection/](inspection/) contains internal helpers for planning coverage, selecting inspection views and locating discrepancies in 3D.
- [appearance/](appearance/) and [contours/](contours/) keep their commands alongside the numerical solvers.
- Existing projects can still import [image_pixels](image_pixels.py), [color_difference](color_difference.py), [view_registration](view_registration.py) and [audit_evidence](audit_evidence.py) from this directory.
