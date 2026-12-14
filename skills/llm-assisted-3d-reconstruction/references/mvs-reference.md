# Optional MVS reference and depth comparison

Use existing multi-view depth or a dense scan when it can resolve a placement, profile or depth question. Before blockout, display the available reference with [verified cameras](camera-cloud.md#check-a-point-cloud-with-the-cameras). Reuse the SfM camera solution and a shared source-to-working transform. [Inspect the depth, cloud or mesh by region](scan-quality.md#inspect-scan-quality-before-using-it) before using it as shape evidence. Continue from photos, sparse tracks and manual measurements when coverage is weak or the capture lacks useful parallax.

## Choose the depth source

- Prefer the original depth maps and valid masks from the same calibrated capture. Keep per-view confidence and support information when available, and inspect the reference for false surfaces, occlusions and gaps. The comparator uses the supplied valid mask.
- If you only have a separately reconstructed MVS mesh, raycast it from the registered cameras to obtain reference depth. Check that reconstruction and meshing retained support near the feature. Bridged or hole-filled faces carry weaker evidence than measured depth. An authored mesh can supply predicted depth for comparison.
- Inspect opaque, static surfaces in complementary views. For glass, shiny metals, or moving foliage, confirm the relevant edges in the photographs and omit questionable depth samples. Use the depth difference to check a proposed change. Keep authored geometry and relightable materials editable. Depth and mesh coordinates in an unscaled SfM frame use relative units.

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
