# Object placement and landmark measurements

## Carry the photo inventory into Blender

1. On source photos, identify classes and persistent instances (e.g., separate the two chairs). Where an assembly matters, label identifiable parts such as a chair seat and backrest. Draw masks by hand or use a separate segmentation tool. Overlay each proposal on the source photo. Split merged objects and refine or reject uncertain boundaries. Match IDs across views by evidence, since segment numbers are local to each photo. A 3D anchor or a projected box can propose a location in another view; verify identity, occlusion and boundaries against that photo. Never copy the candidate silhouette into the reference mask. Record the mask version, source, confidence and preprocessing with the project.
2. Use the visible extent in each photo. Omit uncertain or unannotated instances; an explicit black mask asserts reviewed absence. An all-black photo **and** prediction is uninformative. A predicted empty mask against a visible photo part is a real miss. For a local mean, report how many eligible views have valid reference pixels or supported SSIM windows. An off-screen region contributes no local score; its camera still counts in full-frame scoring. Freeze accepted masks before comparing candidates. Keep proposal masks in a diagnostic manifest separate from the acceptance manifest. Only reviewed masks belong in the acceptance manifest's `masks` field. Review each acceptance mask before supplying it to the audit helper. A new render angle needs its own paired source before it can get a photo score.
3. Map each stable ID to one or more exact Blender object names. Define separate manifests for whole objects and child parts if the labels overlap. Generate the ID pass from the actual production surfaces, including any [qualified scan-derived props](build-model.md#reduce-a-qualified-scan-mesh). Raw reference objects can inform labels and stay out of the pass. The bundled exporter assigns one label per Blender object. For multiple labels on a merged object, split the labeled faces in an audit copy while preserving the visible surfaces, or supply an equivalent per-face integer ID image. Unmapped room geometry stays visible as an occluder with ID zero. A modeled omission can have an empty object list.
4. Render visible IDs with the same camera pose, lens, frame, view layer and resolution as the color render. Use raw integer labels. The bundled exporter uses the native Cycles Object Index pass and OpenImageIO in Blender (tested with 5.3). For a different renderer or an existing Cryptomatte workflow, supply the equivalent integer PNG. Check silhouettes before interpreting glass, cutouts, motion blur, depth of field and subpixel parts. Apply any post-render warp/crop to ID maps using nearest-neighbor sampling; opaque color and reference masks must share that image domain.

For ambiguous parts, use the existing inventory to record the evidence view or crop, what it establishes, and the next angle that can distinguish the remaining alternatives. Mark geometry as observed, inferred or unresolved. Where a part hides a neighbor or rests on a support, check both in the integrated scene. For dense foliage with a registered splat, use coarse occupancy to propose clump extents and gaps. Check the actual branch anchors and gaps in photos from a complementary angle before instancing leaves.

### Record provisional 3D placements

When registered views are available, extend the existing part inventory before blockout for parts whose placement affects the result. Match the same visible instance across views. For SfM, collect shared 3D track IDs supported by reviewed masks in separated views. Use each track's observed pixel coordinates in the mask's image domain. Where the tracks are sparse, triangulate the same physical landmark in multiple views. Supported MVS or splat evidence can help estimate a visible extent.

For each useful part, record the stable ID and name, a named anchor with XYZ if supported, its working frame and units, the method and source view or mask IDs, and the remaining uncertainty. Record an observed extent only where the evidence supports one. Reuse the existing record format and mark each placement as provisional.

Keep all placements revisable. Even a small reprojection error can hide a wrong instance match, weak parallax or foreground contamination. If evidence is insufficient, leave XYZ or extent unset and record what is missing. Reproject the proposed anchor onto a complementary fitting or review photo and check identity and contact there. If evidence contradicts the estimate, update its position, sources and uncertainty before relying on it for the affected edit. Keep reserved test views for final verification.

To generate track-based placement proposals, use [estimate_part_placements.py](../scripts/alignment/estimate_part_placements.py) with one pinhole COLMAP text reconstruction and the matching prepared camera bundles. Provide reviewed masks at the same segmentation level. Use different captures with parallax and omit reserved test views. Paths are relative to the input manifest.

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
python -B "$SKILL_DIR/scripts/alignment/estimate_part_placements.py" sparse-text placement-input.json part-placements.json
```

The helper applies the prepared crop and resize in the pinhole domain. Use a matching rectified COLMAP workspace for distorted inputs. Each view reports tracks inside its mask (`mask_tracks`), and each pair reports raw shared tracks and the subset with unambiguous labels. Use these counts to tell apart thin coverage, lack of shared observations, and competing masks. A nearby pair can reveal why IDs fail to carry across angles. Pair count alone does not establish useful parallax. The median and extent summarize supporting surface points. A named contact point, true center or full object bounds need separate evidence.

A camera marked for review must also be marked `review` in the input row. Reserved or visual-only cameras are ineligible. If `label_conflicts` appears, inspect its example track IDs and view names. Equal view names indicate overlapping masks in that photo; different names suggest checking cross-view identity. Counts are per part, so one track can appear under multiple parts. These tracks never influence placement.

#### Start a rectangle from photos

Before a mesh exists, identify one physical rectangular face with straight edges. Mark its approximate corners in two or more verified fitting photos, starting at the same physical corner and following the same perimeter order. Use the prepared raster's pixels from the top left. Keep a different working photo for checking. Prefer [direct triangulation](#when-a-part-lacks-shared-tracks) for accurately identified corners. With weak parallax, a curved boundary or uncertain identity, use measured surfaces or a provisional blockout.

```json
{
  "views": [
    {"camera":"a/camera.json", "registration":"verified", "group":"left",
     "corners":[[120,50],[280,50],[280,160],[120,160]]},
    {"camera":"b/camera.json", "registration":"verified", "group":"right",
     "corners":[[80,50],[240,50],[240,160],[80,160]]}
  ]
}
```

```sh
python -B "$SKILL_DIR/scripts/alignment/fit_rectangle.py" marks.json guide.json
```

Use optional OpenCV as for [corner proposals](#propose-photo-corners). Paths are relative to the manifest. Use one photo per camera group. Omit occluded views or supply an `exclude` mask per view (white excludes). The solver matches nearby line segments and fits one 3D rectangle across fixed cameras. It needs two sides per photo, all four across the views and at least three corners each visible in two photos. Masked or off-image hints only steer the line search.

Where repeated edges or occlusion could mislead the fit, supply independent lines in a top-level `checks` array before adopting a guide. Example entry: `{"camera":"c/camera.json","registration":"verified","role":"review","lines":{"0":[[90,51],[215,51]]}}`. Line `0` follows corners 0–1, continuing cyclically through line `3`. Mark only visible spans. The check compares mean perpendicular distances to the marked lines against a rectangle fitted to the rough marks alone. It vetoes a non-improving mean across views or a regression over one pixel in any view. These views are for selection, never final scoring.

For `review`, check the reported segments against the actual edges. Use the four cyclic `face` vertices in camera source coordinates, or in the working frame if you supplied the same top-level `alignment` as for landmarks. Try the face on a copy, inspect its projection on a separate working view and check depth and contacts before building on it. Record the decision. Empty `checks` means no comparison was made. Even an improvement can leave a large absolute error. A low fitting error alone cannot establish scale, thickness or the correct edge. For `hold`, revisit the marks or choose a clearer angle. Never use reserved images here.

#### When a part lacks shared tracks

For a roughly placed planar face with visible straight edges, try [automatic corner proposals](#propose-photo-corners) before marking pixels by hand. For a stable corner, joint, or attachment, mark the same material feature in at least two separated fitting or review images with prepared pinhole cameras in the same source frame. Do not match apparent silhouette extrema unless they are the same physical feature. Use [triangulate_landmark.py](../scripts/alignment/triangulate_landmark.py) and set the per-view pixel tolerance from marking precision at the prepared resolution.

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
python -B "$SKILL_DIR/scripts/alignment/triangulate_landmark.py" landmark.json landmark-report.json --max-error-px 3
```

The helper excludes landmarks in the bundle’s invalid rectification mask and lists them in `excluded_views`. Fewer than two usable views leave XYZ unresolved. A weak viewing angle, a point behind a camera, or a residual above tolerance leaves XYZ unresolved. Check a provisional point in another fitting or review photo when visible. With no reliable common landmark, compare contours, contacts and known support planes, or use qualified depth. Leave uncertain depth and unseen extents open.

For a batch, use the same command with a top-level `landmarks` array of the records above. Keep `alignment` and `units` at the root. Use cameras from one verified reconstruction. Conflicting frame labels are rejected, but identical labels cannot establish a shared origin. Give each point a unique `landmark` ID, optionally an `object_id` and `checks` (same format as observations, from other working views). For a review camera bundle set `"role":"review"` explicitly in its row. Checks never enter the solve. Request lengths with e.g. `"distances":[["left","right"]]`. A failed check or weak fit leaves the point and dependent lengths null. Exit 1 preserves the report for review. Invalid input exits 2.

For a known rectangular face, optionally add `"rectangles":{"panel":{"corners":["a","b","c","d"],"max_error":0.02}}` to the batch. Mark four physical corners in perimeter order. Set the tolerance in output units. The provisional center, spans and unit axes (first edge, adjacent edge from the first corner, their cross product) describe that face only. Winding controls the normal. Verify the fit in another working view. A missing corner, sensitivity or residual above tolerance, or span ≤ four tolerances holds the face (exit 1). Recheck the correspondence and scale before relaxing tolerance.

Save the report with the subject notes. Inspect residuals, ray angles and `rms_sensitivity_2px` (local RMS displacement in output units for independent two-pixel errors per coordinate). Confirm the same physical feature across separate camera groups. Re-mark doubtful points or request another angle. Transfer only reviewed evidence into the register, converting units only with verified scale.

#### Propose photo corners

Use the approximate control face in perimeter order, in the camera source frame or the working frame with the same `alignment` as above. Select two or more verified fitting views from distinct camera groups. Leave review and reserved views out. Use the camera bundles’ prepared photos. An optional per-view `exclude` path masks occluders (white excludes). Paths are relative to the input manifest.

```json
{
  "face": [[0,0,1], [1,0,1], [1,0,0], [0,0,0]],
  "views": [
    {"camera":"front/camera.json", "registration":"verified", "group":"front"},
    {"camera":"side/camera.json", "registration":"verified", "group":"side"}
  ]
}
```

With OpenCV available (optional `opencv-python-headless` in the project environment), run:

```sh
python -B "$SKILL_DIR/scripts/alignment/propose_corners.py" face.json proposals.json
```

The tool matches line junctions across views through the approximate plane. The landmark ID is the zero-based corner index. Check each candidate against the same physical feature, including other sides in a separate working view. Repetitions, occlusions and rounded corners can give false intersections. For `hold` or missing points, revisit the pose, choose a clearer view or mark the corner manually.

Only use `insufficient_parallax` observations for in-plane checks on a separately supported plane. For depth, copy verified `provisional` candidates into the landmark batch above, retaining the original path base and alignment. Add independent checks. The proposal alone never establishes depth or moves geometry.
