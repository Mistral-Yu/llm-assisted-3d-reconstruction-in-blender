# Evidence, cameras, and scans

[Research notes, scale and supplied camera data](research-notes.md) · [Scan quality and support planes](scan-quality.md)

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

[Survey the working photos](subject-register.md#survey-the-photos) before using the model as a guide. Give each distinguishable instance its own stable ID, including pairs, small props, unknowns and objects omitted from production. A short note suffices for one simple subject.

Before committing the shape of each item, work through these questions and record what will change in the model.

1. **Where is it?** Link overview and native crops to the item. Keep source image ID, split, distinct camera group, image size, crop bounds and the observed pixel on a named feature. Give the coordinate convention. Preserve a photo-only entry even if the scene has no matching part. Keep test views reserved.
2. **Which product or variant could it be?** Use visible markings, construction, scale and context for an initial search before detailed feature design. For each identifiable product, compare the closest alternative and seek the matching manufacturer's drawing, manual, dimensions and complementary views. Record the query or supplied reference, locator, revision when known, support, conflicts and unresolved detail. Record a failed search explicitly. Where searching is unavailable or inappropriate, name the constraint and preserve the observed form. Use a photograph-based route for unique, natural or generic surfaces when appropriate.
3. **What distinguishes this instance?** List the few differences that would change the build, including counts, empty spaces, exceptions to symmetry, interfaces, depth relative to the support and the side carrying controls. Record the measured endpoints, units and uncertainty separately from nominal dimensions. Reopen a decision on conflicting evidence. Keep the captured configuration authoritative.
4. **What is safe to commit?** Record the decision, evidence gaps and next check. Check off a research step only with the supporting observations and references, a documented inconclusive search or a justified alternative. Separate identity confidence from modeling readiness. A provisional proxy may preserve layout while research remains open. Before copying, detailing or accepting the item, inspect the applicable evidence and an independent working angle when available. Keep unresolved parts visible in the handoff. Continue unaffected work.

Once cameras are verified, attach a world point only to the same physical feature. Record the frame, units, source and method, contributing views, reprojection errors, parallax and sensitivity to marking error as applicable. Allow 2D-only observations with a reason. Keep assumed depth, scan samples, modeled bounds and rendered surface points separate. Project a candidate into another angle and inspect the local crop for occlusion, repeated patterns or a nearer surface. A small pixel residual can still place the point behind the object. A projected point alone does not establish visibility. Preserve rejected examples and their reasons.

## Gather independent evidence

Start by inventorying the supplied photographs and collecting complementary reference angles of the same subject and configuration. Cover the whole scene, then add oblique, side, rear, high, low and close views where they resolve shape, depth, contacts or finish. Group a large scene by region and retain an overview that ties the regions together. Seek a matching drawing, manual or measured dimension where photos leave a decision unresolved. Stop adding views when more sources would repeat the evidence or fail to change the next decision. For designed props, check supplied drawings first. For manufactured objects, look first for a manufacturer’s dimensioned outline or orthographic front, side and top views of the matching model and revision. For a fictional prop, look for its approved design sheet or turnaround. Verify the variant against visible features. Use stated dimensions for scale and orthographic profiles for the blockout; an unscaled concept sheet supports proportions only. If suitable drawings are unavailable, proceed with manuals, measurements and photographs, marking unresolved depth as inferred. Look for matching photographs from other angles and close-ups that resolve profiles, assemblies, hidden areas, wear, and surface finishes. For material decisions, compare specifications with photographs under different viewing or lighting conditions. The captured texture records how a surface looked during capture and can carry lighting and reflections.
