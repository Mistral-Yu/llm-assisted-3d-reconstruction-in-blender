# Multi-view part audit

## Choose cameras for the decision

For a quantified SfM target, build the audit manifest at baseline from the eligible photo inventory. Pair each photo ID with its calibrated intrinsics, pose and saved Blender camera. Verify projected pixels after resizing or cropping and keep the pairings fixed.

- **Fitting.** Start with a small, repeatable set (often 6–8 for a dense capture) with complementary azimuths, elevations, distances and visible surfaces. Use SfM camera poses, shared tracks and the photo part inventory to find redundant views and uncovered parts. Use scarce photographs of unique surfaces for fitting if reconstruction needs them. An ordered filename interval is useful for reproducing a benchmark; it can oversample a static camera. When checking a surface estimate across subsets of fitting photos, inspect how many unobstructed observations each subset has for that surface. A capture can alternate upward and downward shots. Group shots by camera position and viewing direction so near-duplicate shots from one station stay in the same split. Distribute stations across subsets so each has relevant coverage. Keep reserved test views separate. Use camera poses and rough part bounds to check expected coverage before opening test photos. Reserve a useful angle on the main subject when coverage permits. Verify actual part visibility before interpreting test scores.
- **Scene coverage.** [Map working evidence and compare it with the render audit](view-coverage.md) where useful. On a large scene, use the existing part inventory to group regions that can be checked together. For each region, identify any hidden face, uncertain depth, contact point or small feature that could affect the model. Keep an overview tying neighboring regions together. Add local views where the overview leaves a gap. One view can serve several regions, and a larger pool can be rotated without reviewing the whole pool on each edit.
- **Iteration.** Use the [candidate and stopping criteria](comparison-loop.md#decide-whether-to-iterate). Start with the clearest view for the current decision. If it leaves a consequential ambiguity, name the missing observation and pick one complementary view from the active pool. If the pool has no suitable angle, add an unused registered photo and record its role. Try a native-resolution crop first when the feature is visible and only too small in the overview. Keep reserved test photos outside the search. Keep the chosen comparison views fixed for the edit. Stop adding views once another angle would repeat the evidence or would no longer change the choice of edit. Record any consequential gap that remains unsupported. A candidate-only free camera supports structural review.

  If a small batch predicts a gain that disappears on the full fitting set, compare the same frames from both runs first. If a small edit moves the score across unrelated surfaces, reopen the saved control and candidate and rerender the same fitting cameras in the same order with matching seeds and settings. Compare the paired images with the original batch and report any repeat variation alongside the change. Then add a fitting view from an underrepresented angle group with a measured regression.
- **Final.** Freeze and reopen the model. When there are verified views to score, run the [batch audit](../scripts/audit_parts.py) or an equivalent on its renders. Report SSIM with its measured area per eligible photo/camera pair, mean, P10 (10th percentile), worst views, scored/eligible counts and per-role scores. Label motion-masked results and their retained coverage. Use a consistent screen resolution, color and lens domain, and composite missing render pixels on a declared background. If a survey at reduced resolution is necessary for cost, label it and verify small details at their intended resolution. Inventory unregistered, missing, or ineligible photos separately. Without SfM, include only the chosen reference photos for which a matching camera was established. Design references and unmatched angles cannot supply pixel-aligned scores.
- **Independent verification.** A fixed number of unused photos is unnecessary for ordinary production. Reserve only views with useful framing, sufficient visibility and image quality, verified registration for pixel scores, and a complementary observation. Use a scarce informative photo for fitting where it serves production better. When no suitable unused photo remains, check the frozen result with the best fitting or review views and report the missing independent coverage. Keep any separately agreed benchmark protocol intact.
- Assign roles before fitting. For strict independence, split capture groups before SfM, dense reconstruction, splat training or texture extraction. Register withheld cameras against the frozen solution without updating it. Identify any upstream sharing explicitly. `fit` covers sources used in geometry, texture or appearance; `review` covers views used to choose changes; `test` means reserved until the model is frozen; `unused` covers other registered views. An upstream pretrained model or shared camera solution can still have seen test imagery. Keep test photos outside iteration manifests. If one informs an edit, record the role change and treat it as review, or as fit when it supplies a fitting input. For the independent check, use another eligible untouched view when available. State the remaining independent coverage and preserve the agreed benchmark separately. Exclude distances to SfM/PLY points and Gaussian centers from acceptance and ranking. Whole-frame SSIM supports appearance review; object IDs and multi-angle geometry checks supply shape evidence.

## Survey during production

- **When.** Establish broad coverage at blockout. Repeat after substantial changes to layout, form, materials or light, or when several local edits may have drifted. Between surveys check affected parts and a complementary angle. For neutral geometry use contacts, reviewed silhouettes and visible IDs. Compare appearance scores across like stages with matched render settings.
- **Scope.** Survey all verified fitting and review pairs when practical. Keep test photographs sealed. For costly scenes, retain fixed overview cameras and rotate regional batches. Revisit affected neighbors, track outstanding coverage and compare each batch with its own matched baseline. Report the actual coverage of each saved version. Use a cheaper preview only if it resolves the feature. For unmatched photos, rotate visual comparisons without scoring.
- **Follow up.** Inspect the selected photo/render pairs and flagged crops. Prioritize persistent errors across angles, new regressions, and gaps in surface coverage. Use [world-space discrepancies](#locate-discrepancies-in-3d) when the affected surface is unclear. For repeated outline errors, [try a numerical fit](contour-fitting.md#trial-from-a-working-audit). Check a good view for side effects. Confirm the affected object in a complementary view before editing. Check registration, motion, occlusion, exposure and sampling noise. Return to [inspection and revision](comparison-loop.md#decide-whether-to-iterate) only for supported changes.

## Mask motion during capture

Check nearby registered photos against rigid landmarks, accounting for parallax and occlusion before interpreting a shift as motion. Segment the moving portion in each affected reference view, by model-assisted selection or by hand. Review it over the original photo. Cover the observed sweep of flexible tips and the background they alternately occlude, while preserving stable supports such as a trunk or post. A semantic label alone does not establish motion. With a single photo, document any inferred motion or visible blur and its uncertainty. Freeze masks before inspecting candidate residuals. If the exclusion protocol changes, rerun the baseline.

Supply the reviewed binary mask in the scored photo's resolution, crop and lens domain, white for excluded pixels. Use `motion_exclude` per view in the batch manifest, or `--exclude` in the single-pair CLI (union with other exclusions when needed). SSIM drops every window touching the mask. IoU and boundary distance omit the excluded area and do not count the cut edge as a contour. Report retained pixels, supported window centers and scored/eligible views. Treat zero support as unscored. Compare candidates only under the same masks and distinguish the stable-area score from older unmasked scores.

For moving parts retained in the archive, review the region separately at the scale of the whole object or clump. Check attachment, overall color and plausible poses. Compare its extent, occupied fraction and persistent gaps against fixed landmarks in the same crop. A visual check usually suffices. For a number, mark the envelope independently in the photo and render and compare coarse coverage or envelope overlap at a scale larger than the observed motion. Keep this diagnostic separate from the rigid score. If a large gap or missing mass persists in another registered view beyond the variation seen between photos, investigate placement, density or occlusion. If the envelope agrees but local SSIM is low, check light, exposure and motion before changing geometry. With a single photo, record the uncertainty.

## Carry the photo inventory into Blender

1. On source photos, identify classes and persistent instances (e.g., separate the two chairs). Where an assembly matters, label identifiable parts such as a chair seat and backrest. Draw masks or prompt a segmentation model with points/boxes. A 3D anchor or a projected box can propose a location in another view; verify identity, occlusion and boundaries against that photo. Never copy the candidate silhouette into the reference mask. Record the mask version, source, confidence and preprocessing with the project.
2. Use the visible extent in each photo. Omit uncertain or unannotated instances; an explicit black mask asserts reviewed absence. An all-black photo **and** prediction is uninformative. A predicted empty mask against a visible photo part is a real miss. For a local mean, report how many eligible views have valid reference pixels or supported SSIM windows. An off-screen region contributes no local score; its camera still counts in full-frame scoring. Freeze accepted masks before comparing candidates. Keep proposal masks in a diagnostic manifest separate from the acceptance manifest. Only reviewed masks belong in the acceptance manifest's `masks` field. Review each acceptance mask before supplying it to the audit helper. A new render angle needs its own paired source before it can get a photo score.
3. Map each stable ID to one or more exact Blender object names. Define separate manifests for whole objects and child parts if the labels overlap. Generate the ID pass from the actual production surfaces, including verified scan-derived geometry. Raw reference objects can inform labels and stay out of the pass. The bundled exporter assigns one label per Blender object. For multiple labels on a merged object, split the labeled faces in an audit copy while preserving the visible surfaces, or supply an equivalent per-face integer ID image. Unmapped room geometry stays visible as an occluder with ID zero. A modeled omission can have an empty object list.
4. Render visible IDs with the same camera pose, lens, frame, view layer and resolution as the color render. Use raw integer labels. The bundled exporter uses the native Cycles Object Index pass and OpenImageIO in Blender (tested with 5.3). For a different renderer or an existing Cryptomatte workflow, supply the equivalent integer PNG. Check silhouettes before interpreting glass, cutouts, motion blur, depth of field and subpixel parts. Apply any post-render warp/crop to ID maps using nearest-neighbor sampling; opaque color and reference masks must share that image domain.

For ambiguous parts, use the existing inventory to record the evidence view or crop, what it establishes, and the next angle that can distinguish the remaining alternatives. Mark geometry as observed, inferred or unresolved. Where a part hides a neighbor or rests on a support, check both in the integrated scene. For dense foliage with a registered splat, use coarse occupancy to propose clump extents and gaps. Check the actual branch anchors and gaps in photos from a complementary angle before instancing leaves.

### Record provisional 3D placements

When registered views are available, extend the existing part inventory before blockout for parts whose placement affects the result. Match the same visible instance across views. For SfM, collect shared 3D track IDs supported by reviewed masks in separated views. Use each track's observed pixel coordinates in the mask's image domain. Where the tracks are sparse, triangulate the same physical landmark in multiple views. Supported MVS or splat evidence can help estimate a visible extent.

For each useful part, record the stable ID and name, a named anchor with XYZ if supported, its working frame and units, the method and source view or mask IDs, and the remaining uncertainty. Record an observed extent only where the evidence supports one. Reuse the existing record format and mark each placement as provisional.

Keep all placements revisable. Even a small reprojection error can hide a wrong instance match, weak parallax or foreground contamination. If evidence is insufficient, leave XYZ or extent unset and record what is missing. Reproject the proposed anchor onto a complementary fitting or review photo and check identity and contact there. If evidence contradicts the estimate, update its position, sources and uncertainty before relying on it for the affected edit. Keep reserved test views for final verification.

To generate track-based placement proposals, use [estimate_part_placements.py](../scripts/estimate_part_placements.py) with one pinhole COLMAP text reconstruction and the matching prepared camera bundles. Provide reviewed masks at the same segmentation level. Use different captures with parallax and omit reserved test views. Paths are relative to the input manifest.

```json
{
  "alignment": "working-frame.json",
  "units": "relative",
  "parts": {"vase-01": {"label": "Vase", "uncertainty": "Lower rim partially hidden."}},
  "views": [
    {"camera": "front/camera.json", "masks": {"vase-01": "front/vase.png"}},
    {"camera": "side/camera.json", "masks": {"vase-01": "side/vase.png"}}
  ]
}
```

```sh
python -B "$SKILL_DIR/scripts/estimate_part_placements.py" sparse-text placement-input.json part-placements.json
```

The helper applies the prepared crop and resize in the pinhole domain. Use a matching rectified COLMAP workspace for distorted inputs. Each view reports tracks inside its mask (`mask_tracks`), and each pair reports raw shared tracks and the subset with unambiguous labels. Use these counts to tell apart thin coverage, lack of shared observations, and competing masks. A nearby pair can reveal why IDs fail to carry across angles. Pair count alone does not establish useful parallax. The median and extent summarize supporting surface points. A named contact point, true center or full object bounds need separate evidence.

#### When a part lacks shared tracks

For a stable corner, joint, or attachment, mark the same material feature in at least two separated fitting or review images with prepared pinhole cameras in the same source frame. Do not match apparent silhouette extrema unless they are the same physical feature. Use [triangulate_landmark.py](../scripts/triangulate_landmark.py) and set the per-view pixel tolerance from marking precision at the prepared resolution.

```json
{
  "landmark": "stand corner below the rim",
  "alignment": "working-frame.json",
  "units": "relative",
  "observations": [
    {"camera": "front/camera.json", "pixel": [314.5, 227.5]},
    {"camera": "side/camera.json", "pixel": [287.5, 232.0]}
  ]
}
```

```sh
python -B "$SKILL_DIR/scripts/triangulate_landmark.py" landmark.json landmark-report.json --max-error-px 3
```

The helper excludes landmarks in the bundle’s invalid rectification mask and lists them in `excluded_views`. Fewer than two usable views leave XYZ unresolved. A weak viewing angle, a point behind a camera, or a residual above tolerance leaves XYZ unresolved. Check a provisional point in another fitting or review photo when visible. With no reliable common landmark, compare contours, contacts and known support planes, or use qualified depth. Leave uncertain depth and unseen extents open.

For a batch, use the same command with a top-level `landmarks` array of the records above. Keep `alignment` and `units` at the root. Use cameras from one verified reconstruction. Conflicting frame labels are rejected, but identical labels cannot establish a shared origin. Give each point a unique `landmark` ID, optionally an `object_id` and `checks` (same format as observations, from other working views). For a review camera bundle set `"role":"review"` explicitly in its row. Checks never enter the solve. Request lengths with e.g. `"distances":[["left","right"]]`. A failed check or weak fit leaves the point and dependent lengths null. Exit 1 preserves the report for review. Invalid input exits 2.

For a known rectangular face, optionally add `"rectangles":{"panel":{"corners":["a","b","c","d"],"max_error":0.02}}` to the batch. Mark four physical corners in perimeter order. Set the tolerance in output units. The provisional center, spans and unit axes (first edge, adjacent edge from the first corner, their cross product) describe that face only. Winding controls the normal. Verify the fit in another working view. A missing corner, sensitivity or residual above tolerance, or span ≤ four tolerances holds the face (exit 1). Recheck the correspondence and scale before relaxing tolerance.

Save the report with the subject notes. Inspect residuals, ray angles and `rms_sensitivity_2px` (local RMS displacement in output units for independent two-pixel errors per coordinate). Confirm the same physical feature across separate camera groups. Re-mark doubtful points or request another angle. Transfer only reviewed evidence into the register, converting units only with verified scale.

### Optional source-photo proposals on macOS

On Windows, use the manual masks or segmentation model described above and supply the same reviewed PNG masks.

With macOS 14+ and Swift, run these commands from a writable project directory. Set the skill directory path and use an orientation-baked photo in the evaluation pixel domain:

```sh
mkdir -p checks
xcrun swiftc "$SKILL_DIR/scripts/photo_instances.swift" -o checks/photo_instances
checks/photo_instances photo/front.png proposals/front
```

Pass an unused output directory. Each PGM contains a binary proposal at photo resolution. Inspect it on the original photo, assign a stable semantic ID, and refine or reject it before referencing it in `masks`. Instance numbers are local to each photo. A foreground model may identify a whole vehicle but miss a placemat or merge smaller components. Annotate such parts separately. Other platforms can supply reviewed masks from any segmentation model or manual annotation.

## Run the audit

Paths are relative to the manifest. A minimal manifest for an annotated camera:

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

Supply a new `render_ids` PNG path for each ID export. Use `camera_bundle` with the same prepared calibration as the beauty pass. Use the prepared photo and, if created, its `exclude.png` as `image_exclude`. The exporter applies per-view pose, resolution, pixel aspect and principal point through the [camera pipeline](camera-registration.md#render-and-measure). Set a top-level `alignment` path when the working frame differs from the camera source. Supply per-view `frame`, `subframe` or `clip: [near, far]` when needed to match the beauty pass.

The existing `camera` field selects a named camera and uses the scene's raster settings. Use one camera field per view. The exporter checks output dimensions against the bundle and any existing `photo` or `render` image. With precomputed IDs or an appearance-only survey, use the Python command alone.

```sh
blender -b --factory-startup --disable-autoexec scene.blend --python-exit-code 1 -P "$SKILL_DIR/scripts/blender_part_ids.py" -- audit.json
python -B "$SKILL_DIR/scripts/audit_parts.py" audit.json --grid 4x3 --overlays review-overlays > scores.json
```

For a fixed comparison, save the first scores and rerun the same views with new renders and optional updated ID images. Generate both reports with this version. Use `--baseline first.json` for candidate-minus-baseline changes. Read `comparison` for increases and decreases by role, the worst grid change per view, and available part deltas. Read `comparison.by_role.<role>.part_changes` for improved, regressed, unchanged and unpaired views per metric. Check mixed outcomes even when the average improves. Lower boundary distance and color difference are improvements. Null means unavailable. The helper checks declared camera, grid and reference inputs. Verify the actual Blender pose, framing, exposure and render settings separately, especially for a camera identified only by name.

For a [working survey](#survey-during-production), use a fit/review-only manifest. Give near-duplicate views the same `group` using camera location, direction and visible surfaces. Without groups, each view counts separately. For example:

```sh
python -B "$SKILL_DIR/scripts/audit_parts.py" working.json --baseline first.json --shortlist 8 > next.json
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

To locate errors on a static scene, add a unique `"render_positions": "ids/front-xyz.npz"` alongside each `render_ids` path. Generate both in the same Cycles pass with [blender_part_ids.py](../scripts/blender_part_ids.py). Use one part ID per object when individual identification matters. A shared ID returns the whole object list. Use an unchanged raster, scene state and coordinate frame. Separate moving poses. Use a smaller survey raster or rotate batches to limit storage.

Add `--world-cell SIZE` to [the audit](#run-the-audit). Choose a cube edge in Blender world units large enough to absorb registration uncertainty and small enough to separate the features. For example, use `0.05` for 5 cm in a scene measured in meters. Read `world_errors.by_role` for measured view counts, cell bounds, object names, example views and group counts. Each list includes the ten largest contributions plus up to ten that recur across groups. Check coverage against the intended inventory. With no declared groups, counts refer to individual views.

- **Appearance.** Start with `delta_e_ok`, then inspect `abs_delta_l` and `ab_distance` separately. `rgb_mae` retains the normalized channel error for comparison. `ssim_loss` uses the center of each supported window, so errors can spill across a boundary.
- **Reviewed contours.** `excess` maps visible CG pixels outside the reference. `missing_near_edge` points to the nearest visible CG outline in the image for missing pixels. This is a search hint only. The missing surface's depth is unknown. Check occluders, disconnected components and adjacent angles. Missing parts without an overlapping outline are listed in `unlocated`.
- **Interpretation.** Contributions are summed and divided by the number of measured views in that role. Appearance uses the valid image area and silhouette error uses the part union. Compare ranks within one metric and coverage set. Larger visible surfaces can dominate. Check the mask, viewing direction and material before assigning a cause. Never use the spatial ranking alone to deform an object.

## Review a part across views

Classify each photo by its alignment evidence before choosing views:

- **Verified camera and matching image domain.** Use the quantitative audit and comparison sheets below. The camera may come from COLMAP, RealityScan, Metashape or a separately matched and verified camera.
- **Photos without a verified match.** Use the [camera preparation options](camera-registration.md#choose-the-camera-and-reference-workflow) if alignment is useful. Until verified, prefer a clear view showing the feature of interest and a complementary view showing a different side, depth cue or contact. For a large scene, pick an overview and region-specific views. Keep these images out of pixel scores, difference and depth overlays. In a mixed audit manifest, set `"registration": "visual_only"` on these rows and keep their original `role`. Older manifests are interpreted as verified. The audit counts visual-only rows separately, can list them without renders or ID maps, and excludes them from quantitative view suggestions. An optional `registration_note` records why a view was set aside. An all-visual manifest reports the inventory but has no quantitative result (exit 1). Use a separate registered-only manifest for texture transfer, depth sampling, or camera-based support and placement estimates.

If registration holds only in part of a frame, define that region from independent controls before fitting and keep it fixed across versions. Use `image_exclude` for its exterior and report the region and coverage with the scores. If you cannot bound the verified region, mark the whole view `visual_only`. Sparse surface coverage alone does not invalidate a verified camera.

Use the same audit manifest and output scores to make small comparison sheets. The helper automatically refreshes fitting and review rows when a mask or ID pass changes size or modification time, or when prior scores lack this information. See `refreshed_views` in the sheet report. It leaves the original scores intact. Rerun the audit for updated appearance metrics or if a copy preserved timestamps:

```sh
python -B "$SKILL_DIR/scripts/review_parts.py" audit.json scores.json checks/part-review --parts 3 --views 2
```

Open the part and view order in `review.json`. The helper ranks discrepancies using fitting and review scores, prefers views with a sufficiently visible reference, then looks for a usable different camera `group`. Assign groups by which side or elevation is visible. Without angle groups, a second view is a suggestion and its viewpoint difference is unknown. A single usable photo still produces a sheet. The candidates list flags frame clipping, small or masked reference support, and any `part_visibility` supplied as a per-view mapping from part ID to `clear`, `occluded` or `clipped`. Occlusion must come from the source review. A missing render with a visible photo mask remains a discrepancy.

Each sheet uses the same padded pixel rectangle for the photo, the render and the missing/excess mask. Red indicates absent geometry and blue indicates excess in the rendered silhouette, subject to the mask and registration. For supported depth, a view may reference `review_depth` from [the MVS audit](mvs-reference.md#compare-against-an-editable-model) and a positive `depth_tolerance` in the same axial depth units. Supply matching camera, raster and working units. Paired depth samples inside the overlapping visible part are marked amber for the render nearer than the reference and violet for farther. Missing or invalid samples do not vote. The sheets guide inspection and do not change the score or release held-out views for fitting.

## Choose the next modeling change

For persistent outline discrepancies, [test a reversible local fit](contour-fitting.md#fit-an-existing-mesh). Inspect the reopened result and adjacent joins from other directions before keeping it.

**Choose a change large enough for the goal.** When the whole-scene score stalls, compare the remaining SSIM gap with each region’s absolute error contribution on the fitting views. For example, raising 2% of a frame’s scored window centers from a mean SSIM of 0.50 to 1.00 adds 0.01 to the frame mean if the other centers stay fixed. Average the contributions across cameras with the same weights as the goal. A change in silhouette, shadow or reflection can affect centers outside that region. Inspect the wider footprint in a paired render. Keep a verified detail that matters to the brief, then spend the next iteration on a discrepancy large enough to affect the outstanding criterion.

**Check which surface is visible.** When a replacement fits one view but looks doubled, too solid or misplaced from another, follow a few identifiable photo features across separated cameras. Compare their parallax with the first visible Blender part along each sightline. Keep the same sightlines for both versions and count misses as well as hits; a depth statistic computed only on hits can improve when difficult features disappear. If provisional geometry covers the new part, compare the original, the replacement added, and the replacement with the overlapping provisional pieces hidden. Keep the visibility change reversible and inspect another angle for newly exposed gaps. A single photo permits a visibility trial; depth behind the visible surface remains inferred.

For a part with a nearly planar face, rectify several exterior photographs onto that face's plane and compare the openings, ribs and joints. Use the depth of the visible face when the part has thickness. Inspect repeated parts separately before sharing their design. Mark any edge hidden by an obstruction as uncertain. Rebuild a missing connection in the editable profile, check the resulting solid and compare it in the original camera crops. A filled outer silhouette can conceal an incorrect opening or a disconnected brace.

For a weak survey frame with no photo masks yet, export its IDs and inspect `rendered_error_sources`. This assigns each valid window center’s nonnegative (1 − SSIM) to the frontmost rendered object; shares use total valid frame error, including unassigned pixels. A prominent object may be large, photometrically incorrect or occluding the expected subject. Follow up with source masks, a neutral render or a temporary visibility test. An entirely missing object has no render pixels and requires a photo-side label.

Read the per-part review order, then open the worst and a complementary view. The order uses the mean silhouette IoU per camera group, with equal weight across groups; without `group`, each view counts once. Check the number of compared views/groups and the actual pixel area. Unscored parts, near-identical views, tiny masks and uncertain edges need more evidence. Ranking rows also summarize missing area, excess area and interior SSIM over the available groups. The missing fraction uses reference area; the excess fraction uses predicted area. Part SSIM uses only supported windows in the reference interior and can be null for thin parts. Compare RGB when outlines agree; inspect geometry and depth even with high SSIM when texture has captured the reference appearance.

Orange-red across several distinct angles suggests missing extent or misplaced geometry; blue suggests excess extent, pose, or a mistaken ID. A silhouette mismatch can also arise from annotation, instance assignment, registration or an occluder. Check those before editing. For a one-sided mismatch, inspect contact, cross-section or a neutral render from the revealing angle. A single-view error is a lead to inspect, not proof of a missing 3D part. If a tested edit leaves that region unresolved, [consider a targeted reference search](comparison-loop.md#decide-whether-to-iterate).
