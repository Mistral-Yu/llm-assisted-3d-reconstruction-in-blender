# Optional MVS reference and depth comparison

Use existing multi-view depth or a dense scan when it can resolve a placement, profile or depth question. Before blockout, display the available reference with [verified cameras](camera-cloud.md#check-a-point-cloud-with-the-cameras). Reuse the SfM camera solution and a shared source-to-working transform. [Inspect the depth, cloud or mesh by region](scan-quality.md#inspect-scan-quality-before-using-it) before using it as shape evidence. Continue from photos, sparse tracks and manual measurements when coverage is weak or the capture lacks useful parallax.

## Choose the depth source

- Prefer the original depth maps and valid masks from the same calibrated capture. Keep per-view confidence and support information when available, and inspect the reference for false surfaces, occlusions and gaps. The comparator uses the supplied valid mask.
- If you only have a separately reconstructed MVS mesh, raycast it from the registered cameras to obtain reference depth. Check that reconstruction and meshing retained support near the feature. Bridged or hole-filled faces carry weaker evidence than measured depth. An authored mesh can supply predicted depth for comparison.
- Inspect opaque, static surfaces in complementary views. For glass, shiny metals, or moving foliage, confirm the relevant edges in the photographs and omit questionable depth samples. Use the depth difference to check a proposed change. Keep authored geometry and relightable materials editable. Depth and mesh coordinates in an unscaled SfM frame use relative units.

Compare depth in matching units and conventions (axial depth or ray distance). Estimate normals from local planes on back-projected points with reliable support, away from depth jumps. Match frame, handedness and normal orientation before comparing angles. Check a second view for agreement. Treat monocular estimates and normals derived from the same depth as clues, never independent evidence for automatic deformation.

## Use an existing mesh or laser scan

Use a verified existing surface as a depth reference where it covers the part. Check scale, axes, transform, occlusions and registration against the cameras first. For OBJ, import a static reference into Blender in the working frame. Keep its export sidecar and transform. Use the `reference` option below directly. For production, [rebuild architectural parts](build-model.md#build-the-first-model). Only [qualified props](build-model.md#reduce-a-qualified-scan-mesh) may retain scan geometry.

Laser points can drive placement directly via `cloud`. Only triangulate when a surface is useful for ray tests or inspection. For a verified crop with a single depth layer, supply an approximate normal, the longest supported connection and maximum local depth step in working units. Choose these from observed spacing, noise and the smallest gap to preserve. Example for a crop facing +Z

```sh
python scripts/scans/mesh_scan_patch.py crop.npz scan-check --normal 0 0 1 --max-edge 0.006 --max-jump 0.002
```

The helper triangulates projected XYZ samples and discards long, steep or sliver triangles. It writes `report.json` and, on success, `patch.obj` in unchanged XYZ coordinates (Blender OBJ import forward Y, up Z, scale 1). Inspect openings in the original points. Smaller gaps can still be bridged. Split folds or use the points directly on a hold. Keep reference geometry out of production renders. Do not treat the mesh and its source points as independent checks.

## Place points, edges and faces

Use this option for locally flat, observed surfaces during blockout or refinement. First check registration, scale, coverage and visibility in complementary working photographs. Exclude bridged triangles, moving objects, reflections and occluded regions. Set `region_verified` only after this check. Keep curved detail on smaller patches or use the [local relief workflow](local-relief.md).

Use a cropped NPZ with finite `xyz` rows in Blender world coordinates. If needed, get raw observations from the [local stereo manifest](local-relief.md) with `python scripts/scans/local_relief.py patch.json stereo --samples-only`. This exports `stereo/samples.npz` from matches corroborated by a majority of working review cameras, without filling holes. Alternatively replace the `cloud` field with `"reference": "Scan"` for a separate static triangle mesh or vertex cloud in the input scene.

Example `guides.json` for two approximate faces sharing an edge, in working units

```json
{
  "cloud": "corner.npz", "region_verified": true,
  "positions": [[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1]],
  "features": [{"vertices":[0,1,2,3]}, {"vertices":[0,4,5,1]}],
  "radius": 0.08, "max_move": 0.04, "tolerance": 0.003
}
```

Use a cloud covering **both** surfaces for a joint fit. For a single planar stereo crop select just its supported feature. Instead of `positions`, use `"object": "Blockout"` and actual vertex indices to preview adjustments on a static Blender mesh without modifiers or shape keys. Paths in the manifest are relative to the manifest.

- Supply ordered convex triangles or quads. For an isolated point or edge use e.g. `{"vertices":[0],"normal":[0,0,1]}` or `{"vertices":[0,1],"normal":[0,0,1]}`. This is the approximate surface normal. One plane leaves tangential placement to the guide. Shared indices on two independent planes constrain an edge, three constrain a corner.
- Set `tolerance` to plausible plane noise, `radius` large enough for nearby samples but smaller than gaps to preserve, and `max_move` below the distance to unrelated surfaces. Use positive values with tolerance below both other distances.
- Optionally provide `check_points` as a separate working NPZ. Each feature must improve its mean nearest-point distance. Sampling density affects this check. Never use sealed evaluation views for it.

```sh
blender -b --factory-startup blockout.blend --python-exit-code 1 -P scripts/scans/blender_place_surface.py -- guides.json preview
```

Use a new output directory. Inspect `report.json`. Weak support, ambiguous layers or conflicting constraints can produce `hold` without a scene. On success compare the **Surface placement** shape key at 0 and 1 in `placement.blend` against photographs from several angles. Keep only verified improvements. A fitted plane alone cannot establish the actual boundary of an object.

## Verify a placement

Use a separate working photo check before adopting MVS adjustments. Prefer a clear discrepancy over repeated tiny corrections. Keep the original if the evidence is inconclusive. With only scan data, compare to independent measurements or leave the preview unverified.

```sh
python scripts/scans/verify_placement.py check.json preview/report.json photo-check.json
```

Use the same registered camera bundle and photo conventions as [local stereo](local-relief.md). Example check for one surface

```json
{
  "cameras": "cameras.json", "source_views": ["fit1", "fit2", "fit3", "review1"],
  "views": [
    {"camera":"A","group":"left","role":"review","registration":"verified","visible":true,"photo":"A.jpg"},
    {"camera":"B","group":"right","role":"review","registration":"verified","visible":true,"photo":"B.jpg"}
  ]
}
```

List all contributing camera and group IDs in `source_views`, including working reviews used to filter MVS. Direct new stereo NPZ files carry these into the placement report. Preserve them explicitly when combining or converting data. For independent laser data use `"source_views": [], "independent_scan": true`. Older reports need `radius` from the guides. Use distinct working groups with visible textured support. Mark exclusions with `exclude` masks. Limit each view to visible surface indices with e.g. `"features": [0]` (zero based, otherwise all). Never use evaluation views.

The checker reprojects matching surface patches before and after. It compares log luminance by normalized correlation on common valid pixels. `supported` requires at least half a pixel of median projected motion, median correlation of at least 0.5, median gain above 0.01, a majority of improved pairs and no loss above 0.05 on any usable pair, for every linked surface. These are screening heuristics. Pairs may share cameras. Check silhouettes and adjoining faces visually before accepting. A `hold` retains the baseline. Seek a better working angle or isolate a supported component without breaking its shared edges. Neither command overwrites the production scene.

## Compare against an editable model

Use [blender_mvs_audit.py](../scripts/scans/blender_mvs_audit.py) in Blender background mode with NumPy. The inputs below form a JSON file. Paths are relative to that file or absolute.

```json
{
  "alignment": "working-frame.json",
  "reference_geometry": "dense/fused.npz",
  "reference_frame": "working",
  "views": [
    {"camera": "views/front/camera.json", "depth": "dense/front.npz", "depth_frame": "working"},
    {"camera": "views/side/camera.json", "depth": "dense/side.npz", "depth_frame": "working"}
  ]
}
```

Use the prepared pinhole or rectified camera JSON that matches each depth raster's full image and crop. Depth is positive camera-axis Z, measured in source or working units as declared. Supply a NumPy archive with 2D `depth` and same-size boolean `valid`; invalid or nonpositive values stay missing. A downsampled full image uses the corresponding scaled intrinsics. If depth is cropped, supply a camera for that crop. Optionally add a per-view integer `roi` as `[left, top, right, bottom]` in depth-map pixels to inspect a targeted region.

For large source coordinates, preserve double precision and choose a nearby working origin. The NPZ importer applies the source transform before creating Blender vertices. Precenter PLY geometry in double precision before export and declare the resulting frame. Check known short distances after import. A later translation cannot recover lost precision.

The optional reference geometry is an XYZ `(N,3)` array named `xyz` in an NPZ point cloud, or a PLY mesh or cloud. Set `reference_frame` to `source` for an untransformed copy of the SfM frame, or `working` when already aligned. Use the [working frame](scene-alignment.md#apply-a-measured-world-frame) JSON for the source camera poses. When using a PLY mesh as the depth source, omit `depth` and `depth_frame` in the relevant views. Optionally set `size` per mesh view to a resized raster such as `[779,519]`. With direct depth supplied, a loaded mesh can be an additional visual reference.

```sh
blender -b --factory-startup --disable-autoexec model.blend --python-exit-code 1 \
  -P "$SKILL_DIR/scripts/scans/blender_mvs_audit.py" -- audit.json checks/mvs-audit --stride 4
```

Read `report.json` for reference support, paired samples, missing model hits, median signed difference and P95 absolute difference. Use per-view regions of interest and the source validity mask to check weak regions separately. Good agreement with the reference can also carry through its errors; check suspect regions against the photographs. The per-view NPZ files contain sampled pixel coordinates and both depth arrays. Positive differences mean the model is farther from the camera. The helper compares the first intersections of evaluated meshes from objects in the active layer. Treat transparency, object or collection instances, particles and render-only displacement separately. Inspect missing samples and use the same view, ROI and stride on candidate versions. The scores are diagnostics. Check each view's status. `no_reference_support` identifies a view with no valid depth samples, and `no_model_overlap` identifies reference samples with no paired model hit. The report is still written. A mixed run is `partial`; a run with zero pairs across all views is `unmeasurable` and exits nonzero.

With `reference_geometry` and `reference_frame` declared, `--save-reference` creates a separate `inspection.blend` with the reference collection hidden from renders. Exclude that collection when exporting production assets. Before modeling, use `blender -b --factory-startup` with the same script and `--reference-only` to save only the camera and reference setup without a mesh comparison.

## Generate a reference when existing depth lacks coverage

Use a known-good OpenMVS build for the host OS and CPU architecture. Pass the folder containing the programs to `--openmvs-bin`. The helper uses the `.exe` names on Windows. Prepare a rectified COLMAP workspace using the [OpenMVS import instructions](https://github.com/cdcseacave/openMVS/wiki/Usage). Keep the camera/image pairing and coordinates of the original capture. For camera models that are already pinhole, the matching full images and COLMAP model can be staged as `images/` and `sparse/`; no pose refit is required. For classic COLMAP dense stereo on a compatible host, its [dense reconstruction documentation](https://colmap.github.io/tutorial.html#dense-reconstruction) describes another producer.

```sh
python -B "$SKILL_DIR/scripts/scans/build_mvs_reference.py" rectified checks/mvs-reference \
  --openmvs-bin /path/to/openmvs/bin --mesh --dry-run
```

[build_mvs_reference.py](../scripts/scans/build_mvs_reference.py) plans import, densification and optional untextured meshing. The dry run prints a plan without launching OpenMVS. Before running it, create the output parent (for example, `mkdir -p checks`), then drop `--dry-run`. It gives OpenMVS all registered cameras in the supplied model. Depth creation still depends on usable neighbors and may skip unsupported views. Begin with a representative, overlapping subset if the capture is large or available RAM matters, then use the full workspace when additional coverage justifies the cost. Tune `--max-resolution`, `--threads` and `--timeout` for the host. Review the stage logs, `dense.ply` and optional `reference.ply`; both use the source frame. Reuse observed depth where present and use mesh-derived depth for supplemental geometric context. Reserve any [photo texture projection](authored-surfaces.md#recover-detail-with-multi-view-projection) for optional finishing.

For the bundled comparison path, generate `reference.ply` with `--mesh`, then set `reference_geometry` to that mesh and `reference_frame` to `source` in the audit manifest. Supply the matching camera in each view and omit its `depth` and `depth_frame`. The comparison raycasts the mesh. For direct depth, convert the producer's `.dmap` files externally to the NPZ contract above. Verify camera IDs, intrinsics, dimensions, validity and camera-axis Z in source units before measuring. A dense point-only PLY can serve as a viewport reference.

A qualified depth map or mesh can also support [optional texture finishing](authored-surfaces.md#use-an-mvs-texture-reference). Use it to test visibility or as a textured reference for selected UV patches after checking the authored model and materials.
