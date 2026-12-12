# Optional contour fitting

Check the camera before changing shape. Use only reviewed, stationary evidence. Keep a separate model for comparison. These helpers use the [standard runtimes](platform-tools.md) and live in [scripts/contours](../scripts/contours/). Examples run from that directory with project paths supplied by the caller.

## One visible plane

With no reliable pose, compare proportions and contacts visually. If a single planar face has known coordinates, run `python plane_points.py marks.json plane.json`. Give `fit` (at least four spread-out corners) and `check` (separate points) as rows of `[x,y,u,v]`, plus `pixels` as image pairs `[u,v]`. Use one rectified pixel grid, measured or relative plane units and the same physical plane throughout. Results outside the fitted area are null. Without checks or with excessive error, retain the visual comparison. Depth and hidden surfaces remain unknown.

## Check the camera

Use [prepared pinhole views](camera-registration.md#use-the-bundled-camera-pipeline). For a suspect fitting pose run `python check_camera.py view/camera.json controls.json checked`. Provide `fit` and `check` arrays of `[X,Y,Z,u,v]` in the camera bundle's source frame and prepared pixels. Use at least eight fitting and five separate check landmarks across the relevant area, independent of the shape being adjusted. Use `--focal` only with depth variation and uncertain focal length. Both checks use `--tolerance` in pixels (default 2, set from annotation precision before fitting).

Inspect the residuals and image alignment. A shared bias in the reference frame can pass this test. A supported result writes a separate camera bundle. Import it consistently for fitting and rendering. On `hold`, leave that view out of 3D fitting and review it visually.

## Fit an existing mesh

Use the [part manifest](multiview-parts.md#run-the-audit). Provide the exact mesh object names in the part's `objects`. For each fitting view set `role` to `fit`, `registration` to `verified`, and `masks` to a mapping from part ID to a binary photo mask. Supply one Blender `camera` name or one `camera_bundle` path. Use `alignment` for a saved source-to-world transform. Paths are relative to the manifest. Mask occluders, motion and unknown areas using white exclusion pixels. Give near-duplicates the same `group`.

```sh
blender -b scene.blend --python-exit-code 1 --python blender_mesh.py -- part.npz "Panel"
python fit_registered.py part.npz audit.json panel trial.json
blender -b scene.blend --python-exit-code 1 --python blender_mesh.py -- trial.blend "Panel" --parameters trial.json
```

Choose the mask resolution separately from the beauty render. Start with the default 224 px crop. Thin masks can trigger automatic resampling up to 512 px, but a narrow detail on a broad part may not. Inspect the smallest feature that matters in the original mask and check the report’s `crops` and `sampled_sizes`. A source width of *w* pixels spans about *w × sampled size / crop width* working pixels.

If the feature disappears or a real offset falls below the working grid’s uncertainty, isolate the part or rerun from the same mesh and original masks with a larger `--size` (32–2048). Stop when the decision stabilizes or the source limits it. Upsampling cannot recover missing edges. Keep the uncertainty tied to the coarser grid. Compare both candidates on the same source masks and separate views where available.

Use overlapping views with parallax. The solver restricts weak motion directions. If the construction warrants it, use `--axis X Y Z` or `--tangent-normal X Y Z`. A support surface `--plane NX NY NZ D` keeps vertices on the side **n · position ≥ D**. On long meshes, use `--region X0 Y0 Z0 X1 Y1 Z1 --feather WIDTH` in Blender world units. Provide vertices across the overlap and enough room for a fixed ring. Split long faces first if needed. Check external occlusion and joins across regions.

Apply only a report containing a field. The new copy enables the shape key only for `supported` trials. Two views can suggest a preview but cannot establish cross-view stability. Check the evaluated shape, modifiers, contacts and unseen sides separately. A silhouette score cannot establish interior geometry.

## Without an initial mesh

For complete, unoccluded silhouettes with camera bundles, run `python visual_hull.py audit.json panel reference`. A narrow arc, clipped masks or an implausibly extended volume may leave only a report. A surviving PLY bounds a possible shape. Keep it in the reference collection and check recesses and openings independently.
