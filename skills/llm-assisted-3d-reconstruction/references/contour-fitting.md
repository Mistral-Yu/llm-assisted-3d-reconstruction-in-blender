# Optional contour fitting

Check the camera before changing shape. Use only reviewed, stationary evidence. Keep a separate model for comparison. These helpers use the [standard runtimes](platform-tools.md) and live in [scripts/contours](../scripts/contours/). Examples run from that directory with project paths supplied by the caller.

## One visible plane

With no reliable pose, compare proportions and contacts visually. If a single planar face has known coordinates, run `python plane_points.py marks.json plane.json`. Give `fit` (at least four spread-out corners) and `check` (separate points) as rows of `[x,y,u,v]`, plus `pixels` as image pairs `[u,v]`. Use one rectified pixel grid, measured or relative plane units and the same physical plane throughout. Results outside the fitted area are null. Without checks or with excessive error, retain the visual comparison. Depth and hidden surfaces remain unknown.

## Check the camera

Use [prepared pinhole views](camera-registration.md#use-the-bundled-camera-pipeline). For a suspect fitting pose run `python check_camera.py view/camera.json controls.json checked`. Provide `fit` and `check` arrays of `[X,Y,Z,u,v]` in the camera bundle's source frame and prepared pixels. Use at least eight fitting and five separate check landmarks across the relevant area, independent of the shape being adjusted. Use `--focal` only with depth variation and uncertain focal length. Both checks use `--tolerance` in pixels (default 2, set from annotation precision before fitting).

Inspect the residuals and image alignment. A shared bias in the reference frame can pass this test. A supported result writes a separate camera bundle. Import it consistently for fitting and rendering. On `hold`, leave that view out of 3D fitting and review it visually.

## Trial from a working audit

Use conventional mask processing and numerical optimization. No learned model is needed for this step. After verifying camera alignment, masks, occluders and placement, run the [working audit](part-audit.md#run-the-audit) with `--contour-trials trials`. The audit checks all eligible parts regardless of the visual shortlist. For each verified fitting view declare `"role": "fit"`, `"registration": "verified"`, a capture `group` and e.g. `"part_visibility": {"panel": "clear"}`. Mark only reliable visible contours clear. Supply matching image and mask exclusions. Keep review views out of the solve and test views outside this manifest.

Two groups must show a P95 boundary discrepancy beyond the annotation uncertainty. The automatic path requires three usable groups and checks angular diversity again on the exported mesh. Keep the well-matched fitting angles as constraints. A part marked `review_for_trial` needs a mesh. Export it from the same saved version using [the command below](#fit-an-existing-mesh) and add the following to that part in the manifest:

```json
{"contour_trial": {"mesh": "part.npz", "uncertainty_px": 2, "size": 224}}
```

Use a positive uncertainty appropriate to the coarser pixel grid. For local changes set `region` and `feather` together. The same `plane`, `axis` or `tangent_normal` constraints as below are available. Re-export after geometry or camera edits. Use a dedicated trial directory per project.

```sh
python -B "$SKILL_DIR/scripts/inspection/audit_parts.py" working.json --shortlist 8 --contour-trials trials > next.json
```

Inspect `contour_trials` for eligibility, status and the report filename in the trial directory. Matching inputs reuse the numerical result, including an unsuccessful trial. If the same trial is already running, wait for its report before retrying. Only take a `supported` field to a separate Blender copy for [visual and structural review](comparison-loop.md#recheck-silhouettes). Check the saved copy in other views. Leave the source unchanged when the evidence is weak or a joint, opening or complementary view gets worse.

## Fit an existing mesh

Use the [part manifest](part-audit.md#run-the-audit). Provide the exact mesh object names in the part's `objects`. For each fitting view set `role` to `fit`, `registration` to `verified`, and `masks` to a mapping from part ID to a binary photo mask. Supply one Blender `camera` name or one `camera_bundle` path. Use `alignment` for a saved source-to-world transform. Paths are relative to the manifest. Mask occluders, motion and unknown areas using white exclusion pixels. Give near-duplicates the same `group`.

```sh
blender -b scene.blend --python-exit-code 1 --python blender_mesh.py -- part.npz "Panel"
python fit_registered.py part.npz audit.json panel trial.json
blender -b scene.blend --python-exit-code 1 --python blender_mesh.py -- trial.blend "Panel" --parameters trial.json
```

Use the default fit for shape changes. Only try `--rigid` when dimensions are independently supported and the residual suggests a pose error. Omit plane, direction, region, node and smoothing options. Inspect `validation.folds[].iou_gain_by_view` for regressions hidden by group means. Each fold refits without its check views. The decision still uses fold averages. Recheck the actual candidate separately. A gain alone cannot identify the cause of a mismatch. Keep any required contacts and verify them separately.

Choose the mask resolution separately from the beauty render. Start with the default 224 px crop. Thin masks can trigger automatic resampling up to 512 px, but a narrow detail on a broad part may not. Inspect the smallest feature that matters in the original mask and check the report’s `crops` and `sampled_sizes`. A source width of *w* pixels spans about *w × sampled size / crop width* working pixels.

If the feature disappears or a real offset falls below the working grid’s uncertainty, isolate the part or rerun from the same mesh and original masks with a larger `--size` (32–2048). Stop when the decision stabilizes or the source limits it. Upsampling cannot recover missing edges. Keep the uncertainty tied to the coarser grid. Compare both candidates on the same source masks and separate views where available.

Use overlapping views with parallax. The solver restricts weak motion directions. If the construction warrants it, use `--axis X Y Z` or `--tangent-normal X Y Z`. A support surface `--plane NX NY NZ D` keeps vertices on the side **n · position ≥ D**. On long meshes, use `--region X0 Y0 Z0 X1 Y1 Z1 --feather WIDTH` in Blender world units. Provide vertices across the overlap and enough room for a fixed ring. Split long faces first if needed. Check external occlusion and joins across regions.

Apply only a report containing a field. The new copy enables the shape key only for `supported` trials. Two views can suggest a preview but cannot establish cross-view stability. Check the evaluated shape, modifiers, contacts and unseen sides separately. A silhouette score cannot establish interior geometry.

## Check a structural edge

Use this when a visible ridge or rim is misplaced even though the larger silhouette matches. Confirm a physical edge from contacts, a change of plane or an independent measurement. Paint, highlights and shadows can align across views. Skip ambiguous lines, smooth curves and tessellation diagonals.

Export a small part with [blender_mesh.py](../scripts/contours/blender_mesh.py) as above. Pick two adjacent vertex indices in the exported evaluated triangles. Check the world coordinates and incident faces. Avoid topology-changing modifiers that prevent replay on the control mesh. Record the visible segment in at least two verified working photos with different baselines. Before fitting, mark a matching line in another working view. Use one view per distinct group and set `group` for near-duplicates. Keep final test views out.

Example `edge.json` for an edge along X. Supply a tight world-space box around the edge, a positive falloff distance that leaves fixed vertices beyond it and pixel values at full camera resolution. Use rectified photos matching the exported camera dimensions. Mark the review endpoints in pixels from the top left. Add a binary `exclude` mask for external occluders in a fit view, or omit the view.

```json
{
  "edge": [2, 3], "structure_confirmed": true,
  "region": [-1.1, -0.2, -0.2, 1.1, 0.2, 0.2], "feather": 0.1,
  "window_px": 12, "uncertainty_px": 2,
  "views": [
    {"camera":"A", "role":"fit", "registration":"verified", "visible":true, "photo":"a.jpg"},
    {"camera":"B", "role":"fit", "registration":"verified", "visible":true, "photo":"b.jpg"},
    {"camera":"C", "role":"review", "registration":"verified", "visible":true, "line":[[98,112],[310,124]]}
  ]
}
```

```sh
python fit_edge.py part.npz edge.json trial.json
```

The solver samples intensity transitions across the projected edge, checks visibility against the exported triangles and fits both endpoints transverse to the segment. If construction independently constrains motion, an optional world-space `"axis": [0,0,1]` restricts it to that direction. Do not guess an axis to bypass weak parallax.

A `hold` has no applicable field. For a `preview`, inspect per-view errors and use the same Blender replay command as above on a new copy. The shape key starts disabled. Toggle it to check the actual mesh, neighboring details and contacts in additional working views. Reject a wrong correspondence or damaged geometry. Review views influence selection and cannot serve as final tests.

### Fit related edges together

If unrelated edges drift together, check camera alignment first. If several sides of one part are far off, use [corresponding landmarks](part-placement.md#when-a-part-lacks-shared-tracks) to recheck its pose and overall dimensions first. Keep verified cameras fixed and check other sides in separate views before refining residuals.

For a shape defined by straight edges, try the same command jointly where construction supports a shared change, such as the sides of an opening or a row of matching panels. Fit isolated edges individually.

Keep the top-level confirmation, window and uncertainty. Replace the single edge, views, region and feather with the following fields. Each entry in `edges` needs its own `edge` and full `views` list as above. Use at least two edges overall. Keep fit and review cameras and near-duplicate groups separate throughout.

```python
spec.update(
    relations_confirmed=True,
    axes=[dict(direction=[1, 0, 0], fit=["shift", "size", "spacing"])],
    groups=[dict(region=box_a, feather=falloff, edges=[left_a, right_a]),
            dict(region=box_b, feather=falloff, edges=[left_b, right_b])],
)
```

Choose only evidenced motions along perpendicular world axes. In axis and mode order, `values` gives shared translation in world units (`shift`), fractional size change around each box center (`size`), or fractional change in center spacing around the mean (`spacing`). These preserve existing regularity. They cannot establish equal widths or spacing from unrelated parts. Use tight, centered boxes with disjoint influences.

On a shift-only axis, optional `"shift_limits": [-0.01, 0.02]` bounds travel using measured clearances along that direction, including any safety margin. The interval must contain zero. The solver clips that component and rechecks the candidate. A `limited` result still needs a contact check. A group can move the whole exported part. For local edits, include fixed vertices outside all patches in the export so you can measure unintended motion. Check attached geometry and [fixed anchors](build-model.md#check-static-support) after replay. The solver cannot see obstacles outside the exported mesh.

If the joint fit returns `hold` or fails inspection, check why. Resolve uncertain camera alignment, visibility or correspondence before retrying. Try [single edges](#check-a-structural-edge) with independent support, each from the unchanged mesh with a tight region, the same fit/review split and unchanged thresholds. The single-edge solver does not enforce `shift_limits`. Verify travel, clearances, anchors and shared dimensions explicitly. Reject new conflicts or neighboring errors beyond the chosen tolerance. Recheck combined edits on a copy.

## Without an initial mesh

For complete, unoccluded silhouettes with camera bundles, run `python visual_hull.py audit.json panel reference`. A narrow arc, clipped masks or an implausibly extended volume may leave only a report. A surviving PLY bounds a possible shape. Keep it in the reference collection and check recesses and openings independently.
