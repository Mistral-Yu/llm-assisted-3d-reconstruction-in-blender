# Research notes, scale and supplied camera data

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
