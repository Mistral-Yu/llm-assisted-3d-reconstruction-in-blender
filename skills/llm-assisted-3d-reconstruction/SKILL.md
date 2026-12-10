---
name: llm-assisted-3d-reconstruction
description: Reconstruct editable Blender subjects and scenes from photographs for digital archives. Use registered views and scans to build editable geometry and relightable materials.
metadata:
  version: "0.1.0"
---

# LLM-Assisted 3D Reconstruction in Blender for Digital Preservation

Start at the first unfinished stage. Build editable geometry and relightable materials. Keep raw scan, point-cloud and splat references out of production renders and export.

1. **Define the archive.** Identify the subject, configuration, deliverable and acceptance criteria. Before blockout, [collect complementary photographs and other evidence](references/evidence-and-cameras.md#gather-independent-evidence) for the required parts and surfaces. Use the primary photo to anchor framing. Separate fitting from reserved test views and [verify scale](references/evidence-and-cameras.md#verify-metric-scale) when real dimensions matter.
2. **Prepare the views.** [Choose the camera and reference workflow](references/camera-registration.md#choose-the-camera-and-reference-workflow) for the photographs and camera data available. Verify registration before using pixel scores. Before relying on a supplied scan or a new dense reconstruction, [inspect scan quality by region and choose a production route](references/evidence-and-cameras.md#inspect-scan-quality-before-using-it).
3. **Build and check the shape.** Use [verified scan surfaces](references/build-model.md#reduce-a-qualified-scan-mesh) or [block out the parts to model](references/build-model.md#build-the-first-model). Check relationships and silhouettes before adding fine detail. If the shape check fails, [decide whether to repair the part or rebuild it](references/build-model.md#choose-between-repair-and-rebuilding). For general Blender work use `yu-blender-mcp-workflow` when available, or the bundled [shape and UV guide](references/mesh-and-mapping.md). See the [topology options](references/build-model.md#choose-topology-for-delivery).
4. **Refine appearance.** [Establish an appearance baseline](references/build-model.md#establish-an-appearance-baseline) where the shape supports the next decision. [Author textures using evidence from multiple views](references/authored-surfaces.md#author-texture-details-from-multiple-views). Revisit geometry when an appearance test reveals a discrepancy. [Choose inspection views and diagnose differences](references/comparison-loop.md). For quantitative SfM review, use the [frame, region and optional part audit](references/multiview-parts.md#run-the-audit) and [check metric sensitivity](references/comparison-loop.md#check-metric-sensitivity) before setting targets.
5. **Deliver.** Optionally [recover remaining surface detail](references/authored-surfaces.md#recover-detail-with-multi-view-projection) with masked UV patches after verifying form, cameras, UVs and materials. Use [MVS-supported texture transfer](references/authored-surfaces.md#use-an-mvs-texture-reference) where it adds reliable coverage. Reopen the result and use the [delivery checks](references/delivery.md) to report evidence, coverage and unresolved features.
