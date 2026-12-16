# Scan quality and support planes

## Existing photogrammetry mesh

1. **Register the scan.** Preserve the reconstruction as a reference. Inventory available mesh, texture atlas, cameras, images, visibility or confidence data, units, and control distances. Cameras and mesh may arrive independently. With a shared reconstruction, import them in the same frame, including any export transform; overlay the mesh silhouette and stable landmarks on several photos. With a mesh alone, fit image views to identifiable 3D landmarks. With cameras alone, proceed with the image-guided blockout. Complete the [metric scale check](research-notes.md#verify-metric-scale) before using scan dimensions as real-world measurements.
2. **Inspect what was observed.** [Check scan quality by region](#inspect-scan-quality-before-using-it) and decide which features the scan can support. Keep the original texture as appearance evidence with possible illumination, occlusion, and specular effects.
3. **Choose a production route for each part.** Use the regional review below to retain supported detail, repair isolated defects or model a replacement. Record which surfaces come from capture and which were modeled or inferred.
4. **Check the production result.** Hide the original reference geometry from rendering, shadows and reflections, and exclude it from the export set. Compare the production asset against registered photos for silhouettes, proportions, contacts and parallax. Check its base edges and evaluated shape, including joins between scan-derived and modeled parts. If hiding the original reference changes production geometry or appearance, resolve that dependency before delivery.

For sparse points, use track reprojections to check camera registration. Verify any inferred plane against the photographs. For depth maps, distinguish optical-axis depth from range along a ray, identify invalid values, and use the corresponding camera.

## Confirm support planes before blockout

When a point cloud, depth or splat drives the layout, identify the relevant supports (for example floor, worktop, or wall) before using them as the origin, up axis, scale or contact constraint. Project each candidate into separated registered fitting or review photos and examine the original and overlay together. Choose views where the plane's role can be distinguished by contacts, visible limits, or neighboring objects. Check the camera up direction separately. Track count, flatness and reprojection error do not identify a surface. For example, a textured counter can have more tracks than the floor.

Use an image-capable review path. If the production model cannot read images, have an available, authorized image-capable reviewer examine just the selected pairs. Require a short record per candidate with the named surface, supporting or contradictory view IDs and visible landmarks, and `confirmed`, `rejected` or `unresolved`. Reject or revise a contradicted plane. Without visual access or enough evidence, leave the 3D assignments provisional, and do not use the unverified plane to set the scene frame or scale. Independent photo evidence can still support an exploratory layout.

For large XYZ point sets, fit each expected surface on a local subset selected from registered observations or a rough spatial crop. Use a bounded sample to propose a plane in the presence of outliers, then score and refine against batchwise inliers with centered 3×3 covariance. Avoid full SVD on an N×3 cloud: its left matrix can require N² entries. Check host memory pressure before large reconstruction steps, preserve the last verified checkpoint, and reduce the crop or batch size if pressure rises.

The optional [fit_support_plane.py](../scripts/alignment/fit_support_plane.py) accepts a finite N×3 `.npy` subset in source coordinates. For example, run `python -B "$SKILL_DIR/scripts/alignment/fit_support_plane.py" work/candidate-points.npy --tolerance 0.03` using a tolerance chosen for the actual point noise and source scale. Reuse its origin, normal and tolerance in the overlay manifest below. Check support count, residuals and spread across both axes of the plane. If multiple surfaces compete, isolate a smaller or better-supported subset and rerun. A dominant plane is still a candidate until its role and contact points agree with separated photos.

For COLMAP text, [review_support_planes.py](../scripts/alignment/review_support_planes.py) marks the **observed pixel positions** of tracks near one to four candidate planes. Pass the original rasters in the same orientation and pixel domain as `images.txt`. Candidate origins, normals and distance tolerances are in the source coordinates of `points3D.txt`. A cropped or undistorted photo requires matching COLMAP observations. Keep test photos reserved.

```json
{
  "planes": [{"id": "candidate-a", "origin": [0, 0, 0], "normal": [0, 0, 1], "tolerance": 0.02}],
  "views": [
    {"image": "front.jpg", "photo": "images/front.jpg", "role": "fit"},
    {"image": "oblique.jpg", "photo": "images/oblique.jpg", "role": "review"}
  ]
}
```

```sh
python -B "$SKILL_DIR/scripts/alignment/review_support_planes.py" sparse-text support-input.json checks/support
```

Use the color legend and per-view observation counts in `review.json`. White indicates an observation matching multiple candidates. Empty or sparse overlays leave the surface unresolved.

With a different reconstruction, import and check the [shared reference cloud](camera-cloud.md#check-a-point-cloud-with-the-cameras). If you have matched landmarks, the same helper can overlay their observed pixels. Omit the COLMAP directory, replace each view's `photo` with `camera` (prepared `camera.json`, paired with its sibling `photo.png`) and add `observations`, a JSON array of finite `[X,Y,Z,u,v]` rows. Keep distinct `image` labels and fitting/review roles. XYZ and plane definitions must share a frame and units; u,v are independently observed pixels in that prepared photo. Reuse the working-frame observations from landmark reprojection checks. Include observations across separated cameras for claims requiring parallax.

```sh
python -B "$SKILL_DIR/scripts/alignment/review_support_planes.py" support-input.json checks/support
```

With no tracks, landmarks, or trustworthy registered depth, inspect corresponding seams, intersections and object contacts directly in complementary photos. Keep unmeasured floor height, wall plane and scale provisional.

## Inspect scan quality before using it

Run this check before relying on a supplied scan or a dense reconstruction you generated. Start with the regions that matter for the deliverable. Expand the review when coverage varies across the scene. The agent should open the comparison images and make the decision locally. A source label, point count or script verdict alone cannot establish usable geometry. For view-dependent reconstructions, check whether features stay attached to the same surface across viewpoints and survive without baked appearance. If inspection is unavailable, leave the region unverified.

1. **Check alignment and provenance.** Identify the source and processing stage of the depth, cloud or mesh. Use the matching registered photos and [verified cameras](camera-cloud.md#check-a-point-cloud-with-the-cameras). Keep measured or photo-supported samples distinguishable from fused, smoothed or filled surfaces. A low sparse reprojection error validates track alignment. Inspect dense surface fidelity separately.
2. **Inspect the geometry without its texture.** Use neutral shading or depth, and use a wireframe or section where topology or thickness is in question. Compare the same part against cropped photos from separated views that actually show it. Prioritize silhouette, openings, thin profiles, contacts, and recessed or occluded areas. Look for missing observations, floating fragments, doubled surfaces, spikes, erased relief, and bridges across openings. Check available depth validity and agreement across views in that region. On thin or overlapping surfaces, the closest face may be the back. Where measurement origins are known, compare measured range to the first surface along each ray. Record signed differences and misses separately. Treat glass, grazing angles and uncertain origins as inconclusive. If a suspicious feature first appears after fusion, meshing or remeshing, check the preceding stage before changing anything. A watertight mesh can still contain invented surfaces.
3. **Score fidelity and coverage separately.** For each important region, record agreement with independent registered views or measurements and how much of the required surface those observations support. Use contour or depth measurements where they are valid. Set acceptable error and coverage from the intended viewing distance, required detail and measurement precision. A verified blocked opening, false bridge, wrong contact or other critical shape error fails that region independently of the overall score. Mark insufficient observations as unverified.
4. **Choose per part or region.** [Reduce a verified scan mesh](build-model.md#reduce-a-qualified-scan-mesh) when fidelity and coverage support the required detail and scan-derived geometry suits the deliverable. If the defect is isolated, preserve the supported area and [repair or rebuild the affected part](build-model.md#choose-between-repair-and-rebuilding). Use weak but consistent data for coarse placement. Rebuild conflicting or unusable regions from photos or measurements when those observations support the shape. Where evidence remains weak, seek a better view, try a targeted reconstruction, or keep the feature provisional.
5. **Record the decision.** In the relevant [research note](evidence-and-cameras.md#gather-independent-evidence), identify the usable area and its limits, cite the views or measurements actually inspected, and explain the choice and remaining uncertainty. Reassess at a change of surface quality or when a later view contradicts that decision. Save a targeted before/after comparison when it explains a decision. Review the revised shape from another suitable view before using that region as a source for texture transfer or a depth occlusion test.

## Point clouds and geometry acceptance

COLMAP tracks may help diagnose an image-coordinate or pose import: reproject a track into its observed pixel and verify the coordinate convention. This checks registration only. A triangulated point may drift, favor textured edges, or land behind the visible surface; a Gaussian center represents an appearance primitive. PLY describes a file format and does not establish sensor accuracy. Keep these points and their distances out of shape rankings, acceptance thresholds and claims of metric accuracy. Optional use for approximate orientation or blockout should be marked as such. Use registered photos, verified visible outlines, cross-view parallax and structural inspection for shape decisions. An independent, calibrated survey with documented accuracy and alignment can support a separately identified dimensional check when the task calls for it.
