# Image, region and 3D discrepancy checks

## Run the audit

For part scores, first [review masks and visible IDs](part-placement.md#carry-the-photo-inventory-into-blender). Paths are relative to the manifest. A minimal manifest for an annotated camera:

```json
{
  "parts": {"seat": {"index": 1, "objects": ["Seat", "Seat trim"]}},
  "views": [{
    "id": "front", "camera_bundle": "views/front/camera.json", "role": "review", "group": "front-low",
    "photo": "views/front/photo.png", "render": "beauty/front.png",
    "image_exclude": "views/front/exclude.png",
    "render_ids": "ids/front.png", "masks": {"seat": "masks/front-seat.png"}
  }]
}
```

For an appearance survey, each view needs `id`, `role`, `photo` and `render`. Include the eligible fitting and review views during iteration. Add the reserved views after freezing the model. A top-level `expected_views` list from the eligible camera inventory helps detect missing or duplicate entries. The PNG ID pass and reviewed photo masks are optional for the frame and grid SSIM scores.

Supply a new `render_ids` PNG path for each ID export. Use `camera_bundle` with the same prepared calibration as the beauty pass. Use the prepared photo and, if created, its `exclude.png` as `image_exclude`. The exporter applies per-view pose, resolution, pixel aspect and principal point through the [camera pipeline](camera-preparation.md#render-and-measure). Set a top-level `alignment` path when the working frame differs from the camera source. Supply per-view `frame`, `subframe` or `clip: [near, far]` when needed to match the beauty pass.

The existing `camera` field selects a named camera and uses the scene's raster settings. Use one camera field per view. The exporter checks output dimensions against the bundle and any existing `photo` or `render` image. With precomputed IDs or an appearance-only survey, use the Python command alone.

```sh
blender -b --factory-startup --disable-autoexec scene.blend --python-exit-code 1 -P "$SKILL_DIR/scripts/inspection/blender_part_ids.py" -- audit.json
python -B "$SKILL_DIR/scripts/inspection/audit_parts.py" audit.json --grid 4x3 --overlays review-overlays > scores.json
```

For a fixed comparison, save the first scores and rerun the same views with new renders and optional updated ID images. Generate both reports with this version. Use `--baseline first.json` for candidate-minus-baseline changes. Read `comparison` for increases and decreases by role, the worst grid change per view, and available part deltas. Read `comparison.by_role.<role>.part_changes` for improved, regressed, unchanged and unpaired views per metric. Check mixed outcomes even when the average improves. Lower boundary distance and color difference are improvements. Null means unavailable. The helper checks declared camera, grid and reference inputs. Verify the actual Blender pose, framing, exposure and render settings separately, especially for a camera identified only by name.

For a [working survey](multiview-parts.md#survey-during-production), use a fit/review-only manifest. Give near-duplicate views the same `group` using camera location, direction and visible surfaces. Without groups, each view counts separately. For example:

```sh
python -B "$SKILL_DIR/scripts/inspection/audit_parts.py" working.json --baseline first.json --shortlist 8 > next.json
```

`shortlist.selected` gives up to the requested number of visual checks. It alternates poor frame and cell scores, perceptual color errors and regressions, part-interior declines and silhouette discrepancies, favoring distinct groups. A high-scoring view without a measured frame SSIM or mean color regression can serve as a control. Optionally pass `--inspected seen.json` with IDs already examined visually at this checkpoint (e.g. `["front"]`). These IDs are excluded and new groups come first. Reset the list after a revision so regressions remain visible. This tracks camera groups only. Verify actual surface visibility separately. Use the reported view ID, pixel boxes, support counts and part names to locate evidence in `views`. Check small or partially masked regions at full scale. A measurable silhouette may be suggested even if no SSIM window fits. The audit still exits 1 if no frame supports SSIM. Omit `--baseline` on the first pass. The shortlist guides inspection and never changes audit scores.

For an agreed benchmark, add repeatable requirements as needed. For example, `--require-role test --require-view front --require-part seat` requires every listed test view to have SSIM, a scored front view and at least one measurable seat IoU in the test set. Without a required role, part coverage is checked across the manifest. Unmet requirements write JSON and exit 1. Ordinary production needs no fixed test count.

The audit flags identical decoded test photos among scored inputs in this manifest. Requiring the test role makes these overlaps fail. Check separate lists, crops and near-duplicates by capture group.

- **Camera-set coverage.** Read `full_frame` and `by_role` for the mean across equally weighted scored views, P10, worst view and coverage. When no view has a supported SSIM window, the CLI still writes JSON and exits with status 1. Check the scored and expected counts for the required role, such as `test`, before evaluating thresholds.
- **Individual frames.** Read `views[].ssim` to find the weak camera. Its `grid` gives pixel rectangles, SSIM and supported window counts from the same score map. Inspect a low-scoring rectangle in the paired photo and render. A grid is in image coordinates, so the same cell in different cameras can show different objects.
- **Parts and surfaces.** When available, use photo-side masks for part-interior SSIM and visible silhouettes, and IDs for rendered surface error attribution. A low SSIM can come from illumination, material or framing. Verify shape using the silhouettes or geometric checks in a complementary view.

The batch helper reuses the [single-view SSIM and contour definitions](comparison-loop.md#run-the-comparison). Use `image_exclude` for invalid image samples such as the prepared `exclude.png` from lens rectification. Use `motion_exclude` for reviewed capture motion. White pixels in either mask are excluded from frame, grid, part and residual scores. SSIM requires the whole window to be valid. Omit either field when it is unnecessary. A cell with no supported centers has a null score. The legacy `exclude` field continues to apply to part comparisons and surface attribution only. Use opaque color inputs and binary photo masks. The ID PNG stores integer part indices, with zero for background or unassigned surfaces.

For a multi-camera correction, start with the fitting role in `surface_error_budget_by_role`. This sums each surface’s contribution to mean valid-frame error with equal weight per mapped camera. Read the mapped-view count and unassigned share before using its ranking. The worst contributing camera locates an example. Confirm it in another angle group. When geometry changes which surface is visible, compare both versions on the same reviewed photo region or the union of their footprints. Read the absolute error contribution as well as its share: changing coverage can move error from sky to foliage even as the image improves. Read `shape_order_by_role` alongside it for group-balanced IoU and the mean of per-view bidirectional P95 distances. State the mask definition (visible material, outer envelope, or partial ROI) and the number of contributing views. Keep test rankings for final evaluation.

### Inspect color across views

Read [perceptual color difference](comparison-loop.md#read-perceptual-color-difference) per view, grid cell and reviewed part. Use `by_role` for the mean across views and `color_budget_by_role` for the contribution of visible CG surfaces. Pixel colors exclude invalid areas directly. Part color uses the visible intersection of the two masks, so check pixel counts and IoU before attributing an improvement. Empty support is unscored. Check `delta_e_ok_change` against a matching baseline. Positive means worse. Old reports without color have no paired color result.

## Locate discrepancies in 3D

To locate errors on a static scene, add a unique `"render_positions": "ids/front-xyz.npz"` alongside each `render_ids` path. Generate both in the same Cycles pass with [blender_part_ids.py](../scripts/inspection/blender_part_ids.py). Use one part ID per object when individual identification matters. A shared ID returns the whole object list. Use an unchanged raster, scene state and coordinate frame. Separate moving poses. Use a smaller survey raster or rotate batches to limit storage.

Add `--world-cell SIZE` to [the audit](#run-the-audit). Choose a cube edge in Blender world units large enough to absorb registration uncertainty and small enough to separate the features. For example, use `0.05` for 5 cm in a scene measured in meters. Read `world_errors.by_role` for measured view counts, cell bounds, object names, example views and group counts. Each list includes the ten largest contributions plus up to ten that recur across groups. Check coverage against the intended inventory. With no declared groups, counts refer to individual views.

- **Appearance.** Start with `delta_e_ok`, then inspect `abs_delta_l` and `ab_distance` separately. `rgb_mae` retains the normalized channel error for comparison. `ssim_loss` uses the center of each supported window, so errors can spill across a boundary.
- **Reviewed contours.** `excess` maps visible CG pixels outside the reference. `missing_near_edge` points to the nearest visible CG outline in the image for missing pixels. This is a search hint only. The missing surface's depth is unknown. Check occluders, disconnected components and adjacent angles. Missing parts without an overlapping outline are listed in `unlocated`.
- **Interpretation.** Contributions are summed and divided by the number of measured views in that role. Appearance uses the valid image area and silhouette error uses the part union. Compare ranks within one metric and coverage set. Larger visible surfaces can dominate. Check the mask, viewing direction and material before assigning a cause. Never use the spatial ranking alone to deform an object.
