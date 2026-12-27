# Comparison and iteration

For [photos without verified poses](camera-registration.md#work-from-photographs-without-reliable-poses), inspect the photo and preview side by side. Choose a visible feature, predict how a revision should change it and check for contradictions in other sources. Keep the approximate inspection views fixed between versions. Use the visual evidence to [decide whether to iterate](#decide-whether-to-iterate). Skip pixel comparisons for these photos.

Before revising a part, [review its evidence and prior trials](research-context.md#before-each-edit). After comparing, [record the decision and remaining discrepancies](research-context.md#after-each-trial).

## Align the comparison

Work in one image domain with a recorded resolution, crop, lens treatment, exposure, and display transform. Keep the original photo. Exclude clipped highlights from calibration. Check light and material changes with a fixed display transform. Once the physical scene is stable, optionally [estimate one shared display response](appearance-fitting.md#estimate-tone-mapping-last) and verify it across other views. JPEG compression, sharpening, clipped highlights, reflections in glass, or a change of exhibit may explain a difference. Model the physical cause when supported. Keep camera degradation experiments in a separate diagnostic image so they cannot degrade the asset to improve its score.

## Read perceptual color difference

Compare matched 8-bit sRGB display images. Convert other encodings first. Report **perceptual color difference ΔE<sub>OK</sub>** (JSON `color.delta_e_ok`) as the mean pixel distance in Oklab, lower is closer. Use the [native scale](https://www.w3.org/TR/css-color-4/) with white L = 1, without multiplying by 100. Do not apply CIELAB or CIEDE2000 thresholds. Retain RGB MAE as a secondary diagnostic.

Check `mean_abs_delta_l` for lightness and `mean_ab_distance` for distance in the color plane. Signed mean offsets are render minus photo. Positive `bias_l`, `bias_a`, `bias_b` suggest a lighter, redder or yellower render respectively. Opposing shifts can cancel. Inspect the affected patch in another view and distinguish registration, shadows, reflections and exposure from surface color. These values do not measure radiance.

## Choose render quality

- **Layout.** Start with a fast neutral preview that still resolves the contacts and openings you need to judge. Use visible IDs for silhouettes.
- **Details.** If a boundary disappears when reduced, inspect a higher-resolution crop with the same projection. For [contour fitting](contour-fitting.md#fit-an-existing-mesh), check the sampled mask resolution independently of the render.
- **Materials and light.** If noise or denoising changes a reflection, shadow or texture, raise samples on that region until a repeat with another seed supports the same decision.
- **Comparison.** Preview settings may vary between stages. To measure progress, rerender the saved versions on the same representative views with matched resolution, crop, engine, sampling, seed, denoising and display settings. Vary only the factor being tested. Record settings and time, and verify the accepted result at delivery quality.

## Check metric sensitivity

Before agreeing numerical targets, try the proposed metric on a representative set of reference images. Compare each photo with itself and with diagnostic copies perturbed within plausible registration or imaging uncertainty, such as a small shift, blur or exposure change. Use the planned resolution, masks and edge settings. Record which perturbations move the score enough to affect the target. Use full-frame appearance scores for image fidelity and reviewed part masks and boundary distances for geometric fidelity. Whole-frame image edges include shadows, reflections and texture. Preserve any agreed benchmark and report this diagnostic separately.

## Find a useful discrepancy

Blink the images or overlay edges. Organize residuals by object or region; a grid can locate trouble before object masks exist. Hand-draw or use assisted segmentation for visible photo masks, inspect their boundaries and occlusions, and keep accepted masks fixed. Compare them to visible object IDs rendered at the same resolution. A false-color overlay of missing versus excess silhouette often explains what a single overlap score hides.

For several registered photos, keep a common part vocabulary and use the [multi-view audit](part-audit.md#run-the-audit) to find which part needs inspection and retrieve the affected views.

Use the [authored cage, photo texture and relighting checks](authored-surfaces.md) when a good beauty render could hide dense scan topology, captured illumination or an inactive material branch.

Cross-check the [subject list](evidence-and-cameras.md#track-each-subject-before-construction) both ways. In each region, look for a photographed part with no rendered counterpart, then check each critical modeled feature against the working photos. Include small, internal and repeated details even when contour error is low. Compare counts, handedness, openings, profile and contact separately. Check depth relative to the same shelf, wall or tabletop from an oblique view. Use surface distances as prompts and inspect the local evidence before moving a part. Repeat at blockout, after detailing and on the reopened result. Report observed differences, supported matches, inconclusive areas and the cases missed by each search method.

## Run a short repair loop

Track full frames before and after meaningful edits. Start in a fresh parent directory for each production, even when reusing a dataset. Keep the renders and reports at separate, stable paths. Continue only from the immediately preceding screen of this work. After reverting or branching, start a fresh sequence from the restored scene.

```sh
python -B "$SKILL_DIR/scripts/inspection/repair_review.py" "$FIRST_RUN/working.json" work/runs/inspection-review/v01 --track start
python -B "$SKILL_DIR/scripts/inspection/repair_review.py" "$NEXT_RUN/working.json" work/runs/inspection-review/v02 --track next
```

Set `FIRST_RUN` and `NEXT_RUN` to the corresponding run folders printed by the [Cycles inspection runner](inspection-budget.md). Use runs with a `working.json` containing completed whole frames. For other [audit manifests](part-audit.md#run-the-audit), use `"parts": {}` if no IDs exist. Supply each view's evaluated `projection` and a `render_settings` record covering sampling, visibility, exposure and display transform. Derive both from the actual renders. Unknown or changed conditions allow a current-only screen. Check custom color and renderer overrides separately.

Compare each render to the photo. Each `next` remeasures the last shortlist on matched pixels in `rechecked` (`recheck.png`). A nearly unchanged repeat (`paused`) yields its slot in `items` for one screen. Detected `regression` candidates stay eligible. Check `checkpoint.skipped` and `deferred` for unmatched views or boxes. Keep unresolved issues in the project notes.

1. Inspect new candidates in `review.json` and, when present, `review.png`. The screen samples overlapping windows at two sizes, rotating through local SSIM drops, low SSIM and high ΔE_OK across camera groups. Only verified `fit` views enter. Green outlines show the measured area. Screening uses a 768 px long edge by default. Raise `--edge` for small details. Scores use native pixels. A drop seen only at preview scale is flagged as `scale_disagreement`.
2. Name the visible mismatch and affected object. ID shares locate rendered surfaces under the error, including background (null). A missing object may expose a different surface. Check another angle or silhouette before editing geometry. If several objects drift together, check registration first. With matching shapes, isolate lighting, material or display response. Keep unsupported details provisional.
3. Save a reversible change to one supported cause. Rerender the affected views and a control with matched settings. Recheck the frozen boxes, confirm the intended detail improved visually and inspect collateral changes in the control and wider survey. Revert or narrow a failed edit. If the same issues recur, check another angle or cause. Never accept on a score alone.
4. Between full screens, use `--recheck work/runs/inspection-review/v01/review.json` for fixed crops alone or `--skip` with that report to search elsewhere. These separate checks leave tracking unchanged. Reserve per-view `baseline_render` for untracked, manually verified pairs. Empty results do not establish completeness.

### Narrow the cause

Add `--diagnose` to the screen for optional clues in `review.json`. Compare local and surrounding patch offsets (photo to render, pixels), then check lightness and color on stable areas. Reviewed `masks` and `render_ids` can flag a silhouette mismatch even with weak texture. Inspect the named part and its occluders. When local matches fail, small windows get a wider search with larger patches. Use `attempted_search_px` for the largest radius tried. If correspondence remains weak, use `observation` to locate near-white areas or a consistent lightness difference. Check the same visible surface in another view before assigning a cause. Repeated patterns, thin features and missing controls can leave no candidates. Without reliable offsets, unmatched contrast edges (over two pixels apart) can suggest where to check missing detail or focus. They need not be geometric boundaries. Use full frames for independent controls.

For lighting questions, optionally set the fitting view’s `appearance_passes` to the relative path of the matching `passes.json` from a [Cycles fit](appearance-fitting.md) with `--groups`. Keep the full PNG and NPZ together at comparison resolution with matching camera and ID. Compare the summed scene-linear luminance fractions in the box and the rest of the valid frame. The remainder includes the world and unselected emitters. Check the group against the light register and another receiver before editing. High contribution alone does not prove a light is wrong.

Use the suggested check to test one hypothesis. If observations conflict, keep alternatives open and [consult past trials](research-context.md#before-each-edit). These hints never change the scores or model.

## Choose the test

If the comparison setup is uncertain, [align the images](#align-the-comparison) first. To locate an error, [inspect residuals](#find-a-useful-discrepancy).

- Broad edge drift across several depths suggests camera or image registration. A single silhouette error after registration suggests shape, placement, or a foreground occluder. Use landmark residuals in pixels, mask IoU, or a bidirectional contour distance (such as its 95th percentile). Thin parts often benefit from distance as well as IoU.
- For an isolated asset built in local coordinates, align it to the calibrated cameras with one shared placement and scale before scoring. Keep this transform fixed across views. With only an unmatched view of a planar face, four well-spaced point pairs on the same plane, with no three points collinear, can rectify a local comparison. Check unused features on that plane. The fitted points cannot validate its outer shape, relief or depth.
- Where contours agree, compare display-matched images for local structure and color. For SSIM, record luminance or color convention, value range, window, resolution, and region aggregation. For excluded areas, average a score map only over windows supported inside the valid mask. For color differences, use a stated color space and comparable illumination. Compare primary and local results separately; thresholds depend on the input and brief.
- When reliable depth is available, [compare it with the saved model](mvs-reference.md#compare-against-an-editable-model) to localize a placement or depth discrepancy.
- For a suspected surface issue, separate geometry, material mapping, and light. If the specialist guidance available to you leaves the cause unclear, inspect the [attachment or cross-section](mesh-and-mapping.md#build-and-inspect-the-shape) or [active texture coordinates and final pattern](mesh-and-mapping.md#unwrap-and-verify-the-material). Inspect albedo, roughness, metalness, or normals only as needed; record the normal space (world, object, or tangent). An ordinary photograph shows their combined appearance. Judge a material pass against its own physical meaning and the lit render against the photo. Test a glass reflection by changing the reflected environment or view; inspect other angles before turning the reflected feature into geometry. For a narrow reflective part that disappears at some angles, compare its projected width and highlight against the same background at inspection resolution. Smooth normals shared with a flat end cap can tilt reflections along an otherwise straight sidewall.
- Inspect details and wear at the likely viewing distance and in close-up. When a feature repeats, inspect a crop for a center, inner edge, side profile or interruption that distinguishes its construction. Confirm that the next region belongs to the same family before reusing the sample. Look for contact points, edge rolls, joins and the direction of scuffs. Use material detail supported by the photographs or independent documentation. Keep unsupported microdetail and hidden fasteners explicitly inferred.

## Choose inspection views

Choose a clear view of the feature, preferring a verified camera when available. Use a near head-on view for a face profile, an oblique view for depth, or a view that reveals the joint or contact for placement. If one view leaves the cause ambiguous, pick a complementary angle that could expose a wrong shape, overlap or depth. Use a close crop when the feature is small. Keep the chosen cameras, crops and render settings fixed across the before and after comparison. Also [inspect the assembly from free views](build-model.md#inspect-the-assembly-from-free-views) before accepting structural changes. Report photo agreement only where matching evidence exists.

## Diagnose a stable part silhouette

If a registered part outline differs, add `--shape-diagnostic` to the single-view comparison with `--part`. Inspect the registered overlay first. In a separate comparison the helper centers the bounding boxes and scales both silhouettes uniformly to the smaller native height, preserving aspect ratio and orientation. It reports the original center displacement (render minus photo, x right and y down), the render/photo height ratio, and the aligned IoU. With `--overlay-dir`, the additional shape overlay shows shared area in gray, missing area in red and excess in blue.

If only the aligned masks agree, check placement, size and camera calibration in a complementary view. A persistent local mismatch suggests inspecting the part's shape, orientation or mask. Verify that the same extent is visible in both images: a different occluder, a few pixels of height or a thin detail can dominate this diagnostic. Border contact, empty part masks, or contact with the exclusion mask makes the comparison unavailable. Nearest-neighbor resampling rounds widths and centers to the pixel grid. Use registered IoU, boundary distance and SSIM for acceptance and comparisons between model versions. The aligned score only informs the next inspection.

For a multi-view candidate, rank stable regions by their contribution to the full-frame error and parts by silhouette error across distinct camera angles. Inspect the worst view and a complementary view. Where an outline could come from an overlapping object, identify the first visible surface before editing its detail. Report the names of the parts, reviewed camera count, registered IoU and bidirectional P95 boundary distance in pixels. Report landmarks separately and mark any requested contour target without paired masks as unverified.

## Recheck silhouettes

Use the blockout as a baseline. After detailing, recheck affected outlines and contacts at the intended scale. If materials or lighting change an apparent edge, compare the neutral shape or visible part ID with the photo again. Inspect a native-resolution crop when a thin rim or shadow could fool the mask.

Check the camera, occlusion, mask and placement before deforming a part. Try a [local contour fit](contour-fitting.md) on a copy only if the remaining discrepancy exceeds observation uncertainty and persists across complementary views. Compare it with the last accepted shape using the same views and masks. Keep the earlier version if the gain is inconclusive or another view, contact or opening gets worse. With limited evidence, record the uncertainty and follow the visual comparison above.

## Decide whether to iterate

Use the agreed brief to judge the result. Use scores to locate and measure discrepancies. From the best available evidence, name the affected part, a remaining defect that matters at the intended scale, and one plausible cause. Record the photographic evidence, the proposed change and its expected effect, and a nearby feature to preserve. Use [inspection views](#choose-inspection-views) that could disprove the change. With one photograph, inspect the visible evidence and use a free camera only to check plausible construction.

- **Continue** when that test can distinguish competing explanations. Check changes to form with neutral shading, contours or contact measures as appropriate. For changes to appearance, hold geometry fixed when practical and vary material or light in separate trials. Compare the part and the feature to preserve, then use the full view to check effects outside the target. Hold cameras, crops, masks, seed and render settings fixed. Re-establish the baseline if comparison conditions change. When a small gain could be render variation, repeat the unchanged baseline before crediting it. Re-render promising changes at final quality. Record the hypothesis, evidence, decision and remaining uncertainty before continuing from the accepted version. Revert a candidate that raises SSIM by removing a real spoke or flattening a verified opening.
- **Revisit references** when a specific source could change the next modeling decision. If a controlled edit leaves a substantial local SSIM or contour discrepancy, inspect that part’s overlay and check registration, visibility and mask quality. If its construction or finish is still ambiguous, you may [search for evidence about that feature](evidence-and-cameras.md#gather-independent-evidence), such as a same-variant side view of a hidden joint. Record the finding in the research index. Test any supported edit on the same patch under the original conditions and in a complementary view when available. If the search is inconclusive, retain the best verified version and mark the feature uncertain.
- If fine detail still disagrees after checking registration, shape, materials and lighting, optionally [test the limits of the photograph](#test-the-limits-of-the-photograph) before another edit.
- **Accept** when the agreed visual, structural and numerical requirements are met. Record an advisory score as a diagnostic. Reaching a numerical target still calls for checking required parts and views for visible regressions.
- **Stop with the outcome stated** when no supported correction remains, repeated controlled trials are indistinguishable, or the work limit is reached. Retain the best verified version. If a required target is unmet or unmeasurable, report it as such, along with the remaining discrepancy and what new evidence would enable another trial. A changed mask, crop or camera starts a new baseline.

## Test the limits of the photograph

Choose the check that fits the residual:

- **Fine texture.** Compare the same registered patch at source resolution and at a preset coarser scale (for example, half width and height). Downsample both images with the same antialiasing filter. Keep crop, display transform and valid region consistent. A smaller residual identifies scale sensitivity. Fine placement or material errors can give the same result.
- **Unclear outline.** Independently retrace the uncertain edge on the source photo. Compare the spread between traces with the render's contour P95 in source-image pixels, alongside the original IoU and overlay. Keep the scoring mask fixed. A consistent offset in a sharper view warrants another geometry or camera check.
- **Suspected optical blur.** If the photo contains a suitable static, sharp-edged feature, estimate blur there and apply it to a diagnostic render copy. Check a second edge at comparable depth without retuning.

Retain the asset, textures and original scoring baseline. Label diagnostic scores with their scale or blur setting. When the available views cannot resolve a feature, report that uncertainty and any unmet target.

## Run the comparison

Use the [project environment](platform-tools.md) with the optional [Python dependencies](../requirements.txt):

```sh
python -B "$SKILL_DIR/scripts/inspection/compare_views.py" photo.png render.png --grid 4x3 \
  --exclude occluded.png --region surface surface-mask.png \
  --part body photo-body.png render-body.png --overlay-dir review-01 > scores.json
```

- Supply already registered, equal-size, opaque 8-bit display-sRGB RGB or grayscale images in their stored orientation. Apply any ICC conversion, alpha compositing, lens correction, crop, or EXIF rotation consistently beforehand. Masks are equal-size binary or 8-bit grayscale images; values 128–255 select pixels. Use a separate visible mask per part in each view. The helper consumes masks from your own annotation, segmentation, or Blender object IDs.
- Omit any optional flag. Repeat `--region` for reference regions or `--part` for matched silhouettes. JSON goes to stdout. Grid boxes are [left, top, right, bottom) from the top left, in row-major order. A new overlay directory holds indexed images: orange-red means missing from the render, blue means excess, and excluded pixels are black.
- The helper computes one native-resolution SSIM map on display luma (RGB weights 0.2126, 0.7152, 0.0722). It uses an 11×11 Gaussian window, sigma 1.5, population moments, mirrored image borders, unit data range, and constants K1=0.01, K2=0.03. Grid cells average map centers; a window may cross a grid line. Excluded pixels invalidate every window that touches them. Explicit regions and reference part interiors additionally require full window support within the mask. The count accompanies every mean; no support yields JSON null.
- IoU uses valid visible-mask pixels; macro IoU averages equally over parts with a nonempty union. Distance uses four-connected inner boundary pixels, counts visible image-frame edges, and drops boundary pixels adjacent to exclusions. It reports the larger of the two directed 95th-percentile Euclidean nearest-boundary distances in pixels. If either contour is empty the distance is null. A one-sided mask still scores zero IoU. Inspect the overlays when two disconnected components could be matched to the wrong neighbor.
