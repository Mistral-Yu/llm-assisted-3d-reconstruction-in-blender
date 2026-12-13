# Evidence, cameras, and scans

## Define the reconstruction

Identify the subject, time or configuration to reproduce, required views, and deliverable. Assign each photograph a role: fitting, independent checking, or design reference. Build the fitting set from as many distinct, useful reference angles as the task can support. Honor a designated primary photograph for framing when one exists. Record additions, occluders, moved items, and the regions they affect before scoring. Keep source IDs, image transformations, and project-relative file references together.

## Decide what to reconstruct

Anchor decisions to the intended subject, date and configuration. Compare positions against stable landmarks across photos, allowing for perspective, occlusion and changes between visits. When the distinction matters, record what to keep, simplify or omit and why in the existing research notes.

- Keep the subject and its defining parts even when they can move. For flexible or articulated parts, choose a supported pose or representative extent. A single frame rarely establishes motion.
- For a static archive, normally omit incidental passersby, moving traffic and other brief occluders. Include them when the requested moment or subject depends on them. Decide separately whether parked objects, scaffolding or seasonal additions help describe that configuration. Keep uncertain additions separable when useful.
- Use other views to recover what was hidden. Mark unsupported surfaces as inferred or unknown. Keep moving samples out of rigid alignment and texture transfer. For scoring, [mask observed changes](multiview-parts.md#mask-motion-during-capture) before comparing versions. Omitting an object from the model does not by itself justify excluding pixels.

## Identify the referenced subject

The agent investigates identity early enough to guide construction. Inspect native-resolution crops across the clearest views. For a plant, compare diagnostic features such as leaf arrangement, margins, bark, flowers or fruit with a flora or herbarium key. For a manufactured object, transcribe visible logos, badges and model markings and compare construction details against manufacturer catalogs or manuals. A component's brand identifies that component only. Use location, date and visual-search suggestions to narrow candidates. Compare the closest alternative using a feature that distinguishes them.

Record the strongest supported identification, the photo/crop and distinguishing observations, and the source used. Mark a uniquely supported match as confirmed, a plausible match as tentative, or retain the supported genus, product family or visual description when the decisive feature is hidden. Keep instance IDs stable as identifications improve. Use a candidate's reference images to guide inferred details and keep the photographed object's visible configuration authoritative.

## Track each subject before construction

Use the [item checklist and offline checker](subject-register.md) to make coverage auditable. Start from the working photographs. Keep a small, stable list in `research/` of the objects, parts and repeated families in scope. Sweep each region including the image borders and partially hidden objects. Give paired, asymmetric, differently equipped and differently supported instances their own IDs or explicit exceptions. Split a family when one instance differs. Record exclusions and additions so a missing object cannot disappear from the count. A single-subject note can serve as the list.

Before committing the shape of each item, work through these questions and record what will change in the model.

1. **Where is it?** Link overview and native crops to the item. Keep source image ID, split, distinct camera group, image size, crop bounds and the observed pixel on a named feature. Give the coordinate convention. Preserve a photo-only entry even if the scene has no matching part. Keep test views reserved.
2. **Which product or variant could it be?** Use visible markings, construction, scale and context for an initial search before detailed feature design. For each identifiable product, compare the closest alternative and seek the matching manufacturer's drawing, manual, dimensions and complementary views. Record the query or supplied reference, locator, revision when known, support, conflicts and unresolved detail. Record a failed search explicitly. Where searching is unavailable or inappropriate, name the constraint and preserve the observed form. Use a photograph-based route for unique, natural or generic surfaces when appropriate.
3. **What distinguishes this instance?** List the few differences that would change the build, including counts, empty spaces, exceptions to symmetry, interfaces, depth relative to the support and the side carrying controls. Record the measured endpoints, units and uncertainty separately from nominal dimensions. Reopen a decision on conflicting evidence. Keep the captured configuration authoritative.
4. **What is safe to commit?** Record the decision, evidence gaps and next check. Check off a research step only with the supporting observations and references, a documented inconclusive search or a justified alternative. Separate identity confidence from modeling readiness. A provisional proxy may preserve layout while research remains open. Before copying, detailing or accepting the item, inspect the applicable evidence and an independent working angle when available. Keep unresolved parts visible in the handoff. Continue unaffected work.

Once cameras are verified, attach a world point only to the same physical feature. Record the frame, units, source and method, contributing views, reprojection errors, parallax and sensitivity to marking error as applicable. Allow 2D-only observations with a reason. Keep assumed depth, scan samples, modeled bounds and rendered surface points separate. Project a candidate into another angle and inspect the local crop for occlusion, repeated patterns or a nearer surface. A small pixel residual can still place the point behind the object. A projected point alone does not establish visibility. Preserve rejected examples and their reasons.

## Gather independent evidence

Start by inventorying the supplied photographs and collecting complementary reference angles of the same subject and configuration. Cover the whole scene, then add oblique, side, rear, high, low and close views where they resolve shape, depth, contacts or finish. Group a large scene by region and retain an overview that ties the regions together. Seek a matching drawing, manual or measured dimension where photos leave a decision unresolved. Stop adding views when more sources would repeat the evidence or fail to change the next decision. For designed props, check supplied drawings first. For manufactured objects, look first for a manufacturer’s dimensioned outline or orthographic front, side and top views of the matching model and revision. For a fictional prop, look for its approved design sheet or turnaround. Verify the variant against visible features. Use stated dimensions for scale and orthographic profiles for the blockout; an unscaled concept sheet supports proportions only. If suitable drawings are unavailable, proceed with manuals, measurements and photographs, marking unresolved depth as inferred. Look for matching photographs from other angles and close-ups that resolve profiles, assemblies, hidden areas, wear, and surface finishes. For material decisions, compare specifications with photographs under different viewing or lighting conditions. The captured texture records how a surface looked during capture and can carry lighting and reflections.

## Organize the research

Start `research/README.md` during evidence gathering, or use the project's existing research index. Give a brief overview of the target, source IDs, scope and gaps. For multiple subjects, assemblies or areas, link separate Markdown notes by what a reader will inspect. Keep a simple single-part subject in the index when that suffices. Link any [camera fit and checks](camera-registration.md#record-the-camera-fit) from the index.

Keep a part's identity, shape, material or markings, evidence and resulting changes together. Give scene-wide matters such as lighting or scale their own note when they affect several parts. Link the [initial photo observations and any measurements](capture-exposure.md#observe-the-working-photos) from the same index. Use a separate revision history when comparing multiple modeling passes helps explain decisions, and link to the relevant notes. Write headings, summaries and captions in the user's requested delivery language, defaulting to the language of their request. Preserve original source titles, model identifiers and units so a reader can find the evidence again.

Give related findings a short heading that names the feature or question. Use a few short bullets in complete sentences, with one point per bullet.

- Put the visible feature first and link to the exact photo, view, crop, figure or page that supports it. For each source, retain its title, author or publisher when known, and URL or project-relative path.
- Give the identification or interpretation and its distinguishing evidence where relevant. Separate what is visible from what is inferred, including plausible variants and unresolved details.
- State what this changed in the reconstruction, or what view or measurement would resolve the next decision. Use labels such as **Observed**, **Uncertain**, or **Modeling decision** when they help readers scan. Add a short linking paragraph when several findings depend on each other.

For a model identification, design decision or drawing that guides reconstruction, make the source and the basis of the conclusion easy to trace.

- **Access** Indicate whether the source was supplied, found in an existing local collection, consulted online, downloaded or created for the project. For each online source used, show the exact page or file URL in the note as a visible Markdown autolink (`<https://…>`) beside the source title. Include the relevant section or page number when available. When you download a file, give the direct download URL and the project-relative path if you keep a copy.
- **Basis** State whether the conclusion comes from a publisher's explicit statement, a visible inscription, LLM comparison of named views, measurement or a computed result. Record the model or variant and what is still uncertain.
- **Estimates** Record LLM estimates of dimensions, materials and finishes when they affect the reconstruction. For dimensions, give the part or span, reference scale, unit and an approximate value or range when supported. For materials, give the likely material or finish and the visible cues that support it. Mark the confidence and evidence gaps, and distinguish measurements or published values from inferred values and working assumptions. Record Blender material settings as modeling choices unless they are backed by measurements.
- For drawings and manuals, give the document or sheet identifier and revision when available, the relevant page or view, and any stated scale or dimensions that apply. Distinguish a manufacturer's outline or measured survey from an illustrative diagram or a reconstruction inferred from photos. If no matching drawing is located, record the sources checked and the evidence used in its place.

Store reusable copies or annotated crops alongside the notes when reuse terms permit, with credit and a link to the original. Otherwise keep a source link and your own summary. In a working project, link to user-supplied originals in place. For a handoff, use the [recipient’s access and packaging checks](delivery.md#verify-the-saved-result). Update the relevant note and index as later work uncovers evidence. For the initial blockout, note which angle or source supports each major form, depth or contact. Keep unsupported forms provisional.

## Verify metric scale

When real dimensions matter, inspect the units, calibration or scaling procedure, and control distances recorded by whoever processed the capture. Treat the scale as provisional until you can trace it to a reliable physical measurement. A camera and mesh can align in the photographs while sharing an arbitrary or incorrectly assigned world scale.

Compare the distance between the same identifiable physical endpoints in the model and a reliable measurement, dimensioned drawing, or specification for the matching configuration. One reliable span can establish a uniform scale. Apply the same scale to the scene geometry and camera translations when they share a world frame. When more spans are available, keep at least one independent of the scale fit and check across axes or regions to expose distortion. Record the reference, measured model length, and residual for each check. Investigate discrepancies in variant, endpoints, or reconstruction before adjusting individual parts. If there is insufficient evidence for real dimensions, document the scale as relative or estimated and record any assumptions.

## Check reference coverage

Group photos by physical configuration. Record coverage for the parts, surfaces and contacts that matter to the deliverable. Use [sparse alignment](sparse-alignment.md) for suitable overlapping photos without poses. Choose [independent test views](multiview-parts.md#choose-cameras-for-the-decision) only where the remaining photographs can answer a useful question without weakening fitting coverage. If a photo used by the supplied camera or scan reconstruction is held out from hand modeling, record that upstream dependence.

When evidence remains limited after looking for other views and measurements, keep unsupported thickness, scale, depth and hidden surfaces provisional. Use visible profiles, perspective cues and dependable landmarks to constrain the blockout. A free Blender camera can test structural plausibility in unseen areas. Report their photographic match as unverified.

Choose additional material to answer a specific question. For a new capture, photograph a side with a scale reference for thickness, an oblique joint for attachment, or separated views that distinguish a reflection from structure. Later photographs may resolve fixed construction even when contents or wear have changed.

## Supplied camera parameters

Check [metric scale](#verify-metric-scale) separately from view registration when using camera poses to infer dimensions.

- Map each image ID to its file, pixel dimensions, orientation, projection model, focal length and principal point units, distortion, pose direction, axis convention, and length unit. Pair undistorted images with their updated intrinsics, or distort the render into the original image domain using the actual lens model. Account for orientation, crop, resize, principal-point offsets, and unequal focal lengths in the same pixel convention. For an axis-aligned crop starting at (u₀, v₀) followed by scaling (sₓ, sᵧ), in continuous coordinates measured from the image corner use u′ = sₓ(u − u₀), v′ = sᵧ(v − v₀). Transform the principal point the same way and scale the focal lengths by their respective factors. For integer-centered samples, apply the resampler’s pixel-center convention consistently. If only intrinsics or only poses are supplied, estimate the missing quantities and label them.
- For COLMAP, the column-vector convention is `X_cam = R X_world + t`. The camera center is `−Rᵀt`. Its camera axes point right, down, forward. With the same world frame, the Blender camera's local-to-world rotation is `Rᵀ diag(1,−1,−1)`; its translation is the camera center. When aligning worlds, apply the same similarity transform to camera centers and scene geometry, and its rotation to camera orientations. Check the producer's convention for other formats. [COLMAP output format](https://colmap.github.io/format.html)
- Project several observed 3D landmarks through the imported camera, across the frame and at different depths. Check positive forward depth in the source convention, handedness, and per-point pixel residuals at the actual image size. Look for a common offset, a mirror, or error growing toward the edges. Check axis conversion, principal point/crop, and lens distortion before fitting geometry to the discrepancy. State the tolerance relative to image resolution and landmark precision.

## Existing photogrammetry mesh

1. **Register the scan.** Preserve the reconstruction as a reference. Inventory available mesh, texture atlas, cameras, images, visibility or confidence data, units, and control distances. Cameras and mesh may arrive independently. With a shared reconstruction, import them in the same frame, including any export transform; overlay the mesh silhouette and stable landmarks on several photos. With a mesh alone, fit image views to identifiable 3D landmarks. With cameras alone, proceed with the image-guided blockout. Complete the [metric scale check](#verify-metric-scale) before using scan dimensions as real-world measurements.
2. **Inspect what was observed.** [Check scan quality by region](#inspect-scan-quality-before-using-it) and decide which features the scan can support. Keep the original texture as appearance evidence with possible illumination, occlusion, and specular effects.
3. **Choose a production route for each part.** Use the regional review below to retain supported detail, repair isolated defects or model a replacement. Record which surfaces come from capture and which were modeled or inferred.
4. **Check the production result.** Hide the original reference geometry from rendering, shadows and reflections, and exclude it from the export set. Compare the production asset against registered photos for silhouettes, proportions, contacts and parallax. Check its base edges and evaluated shape, including joins between scan-derived and modeled parts. If hiding the original reference changes production geometry or appearance, resolve that dependency before delivery.

For sparse points, use track reprojections to check camera registration. Verify any inferred plane against the photographs. For depth maps, distinguish optical-axis depth from range along a ray, identify invalid values, and use the corresponding camera.

## Confirm support planes before blockout

When a point cloud, depth or splat drives the layout, identify the relevant supports (for example floor, worktop, or wall) before using them as the origin, up axis, scale or contact constraint. Project each candidate into separated registered fitting or review photos and examine the original and overlay together. Choose views where the plane's role can be distinguished by contacts, visible limits, or neighboring objects. Check the camera up direction separately. Track count, flatness and reprojection error do not identify a surface. For example, a textured counter can have more tracks than the floor.

Use an image-capable review path. If the production model cannot read images, have an available, authorized image-capable reviewer examine just the selected pairs. Require a short record per candidate with the named surface, supporting or contradictory view IDs and visible landmarks, and `confirmed`, `rejected` or `unresolved`. Reject or revise a contradicted plane. Without visual access or enough evidence, leave the 3D assignments provisional, and do not use the unverified plane to set the scene frame or scale. Independent photo evidence can still support an exploratory layout.

For large XYZ point sets, fit each expected surface on a local subset selected from registered observations or a rough spatial crop. Use a bounded sample to propose a plane in the presence of outliers, then score and refine against batchwise inliers with centered 3×3 covariance. Avoid full SVD on an N×3 cloud: its left matrix can require N² entries. Check host memory pressure before large reconstruction steps, preserve the last verified checkpoint, and reduce the crop or batch size if pressure rises.

The optional [fit_support_plane.py](../scripts/fit_support_plane.py) accepts a finite N×3 `.npy` subset in source coordinates. For example, run `python -B "$SKILL_DIR/scripts/fit_support_plane.py" work/candidate-points.npy --tolerance 0.03` using a tolerance chosen for the actual point noise and source scale. Reuse its origin, normal and tolerance in the overlay manifest below. Check support count, residuals and spread across both axes of the plane. If multiple surfaces compete, isolate a smaller or better-supported subset and rerun. A dominant plane is still a candidate until its role and contact points agree with separated photos.

For COLMAP text, [review_support_planes.py](../scripts/review_support_planes.py) marks the **observed pixel positions** of tracks near one to four candidate planes. Pass the original rasters in the same orientation and pixel domain as `images.txt`. Candidate origins, normals and distance tolerances are in the source coordinates of `points3D.txt`. A cropped or undistorted photo requires matching COLMAP observations. Keep test photos reserved.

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
python -B "$SKILL_DIR/scripts/review_support_planes.py" sparse-text support-input.json checks/support
```

Use the color legend and per-view observation counts in `review.json`. White indicates an observation matching multiple candidates. Empty or sparse overlays leave the surface unresolved.

With a different reconstruction, import and check the [shared reference cloud](camera-registration.md#check-a-point-cloud-with-the-cameras). If you have matched landmarks, the same helper can overlay their observed pixels. Omit the COLMAP directory, replace each view's `photo` with `camera` (prepared `camera.json`, paired with its sibling `photo.png`) and add `observations`, a JSON array of finite `[X,Y,Z,u,v]` rows. Keep distinct `image` labels and fitting/review roles. XYZ and plane definitions must share a frame and units; u,v are independently observed pixels in that prepared photo. Reuse the working-frame observations from landmark reprojection checks. Include observations across separated cameras for claims requiring parallax.

```sh
python -B "$SKILL_DIR/scripts/review_support_planes.py" support-input.json checks/support
```

With no tracks, landmarks, or trustworthy registered depth, inspect corresponding seams, intersections and object contacts directly in complementary photos. Keep unmeasured floor height, wall plane and scale provisional.

## Inspect scan quality before using it

Run this check before relying on a supplied scan or a dense reconstruction you generated. Start with the regions that matter for the deliverable. Expand the review when coverage varies across the scene.

1. **Check alignment and provenance.** Identify the source and processing stage of the depth, cloud or mesh. Use the matching registered photos and [verified cameras](camera-registration.md#check-a-point-cloud-with-the-cameras). Keep measured or photo-supported samples distinguishable from fused, smoothed or filled surfaces. A low sparse reprojection error validates track alignment. Inspect dense surface fidelity separately.
2. **Inspect the geometry without its texture.** Use neutral shading or depth, and use a wireframe or section where topology or thickness is in question. Compare the same part against cropped photos from separated views that actually show it. Prioritize silhouette, openings, thin profiles, contacts, and recessed or occluded areas. Look for missing observations, floating fragments, doubled surfaces, spikes, erased relief, and bridges across openings. Check available depth validity and agreement across views in that region. On thin or overlapping surfaces, the closest face may be the back. Where measurement origins are known, compare measured range to the first surface along each ray. Record signed differences and misses separately. Treat glass, grazing angles and uncertain origins as inconclusive. If a suspicious feature first appears after fusion, meshing or remeshing, check the preceding stage before changing anything. A watertight mesh can still contain invented surfaces.
3. **Score fidelity and coverage separately.** For each important region, record agreement with independent registered views or measurements and how much of the required surface those observations support. Use contour or depth measurements where they are valid. Set acceptable error and coverage from the intended viewing distance, required detail and measurement precision. A verified blocked opening, false bridge, wrong contact or other critical shape error fails that region independently of the overall score. Mark insufficient observations as unverified.
4. **Choose per part or region.** [Reduce a verified scan mesh](build-model.md#reduce-a-qualified-scan-mesh) when fidelity and coverage support the required detail and scan-derived geometry suits the deliverable. If the defect is isolated, preserve the supported area and [repair or rebuild the affected part](build-model.md#choose-between-repair-and-rebuilding). Use weak but consistent data for coarse placement. Rebuild conflicting or unusable regions from photos or measurements when those observations support the shape. Where evidence remains weak, seek a better view, try a targeted reconstruction, or keep the feature provisional.
5. **Record the decision.** In the relevant [research note](#gather-independent-evidence), record the part, supporting views or measurements, fidelity, coverage, and the chosen route. Save a targeted before/after comparison when it explains a decision. Review the revised shape from another suitable view before using that region as a source for texture transfer or a depth occlusion test.

## Point clouds and geometry acceptance

COLMAP tracks may help diagnose an image-coordinate or pose import: reproject a track into its observed pixel and verify the coordinate convention. This checks registration only. A triangulated point may drift, favor textured edges, or land behind the visible surface; a Gaussian center represents an appearance primitive. PLY describes a file format and does not establish sensor accuracy. Keep these points and their distances out of shape rankings, acceptance thresholds and claims of metric accuracy. Optional use for approximate orientation or blockout should be marked as such. Use registered photos, verified visible outlines, cross-view parallax and structural inspection for shape decisions. An independent, calibrated survey with documented accuracy and alignment can support a separately identified dimensional check when the task calls for it.
