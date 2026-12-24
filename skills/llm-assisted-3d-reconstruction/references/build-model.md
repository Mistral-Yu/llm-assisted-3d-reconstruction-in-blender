# Build the editable model

[Open the evidence for each affected ID](research-context.md#before-each-edit) before construction or revision, including any variants that share geometry.

## Build the first model

Rebuild architectural elements as editable parts by default, including walls, slabs, roofs, stairs, supports, frames and railings. This applies even to a well-scanned facade or a frame that can be detached. Use [verified scan regions](scan-quality.md#inspect-scan-quality-before-using-it) to locate planes, measure sections and transfer supported surface detail. Model terrain from supported elevations and check its contacts with the building.

Start with an empty production collection. Keep reference geometry separate. When available, use [provisional 3D placements](part-placement.md#record-provisional-3d-placements) from the part inventory to locate major objects and contacts. Set the ground or support plane and block out the largest volumes with boxes, cylinders, or a few cross-sections. Check occupancy, silhouettes, overlap and contact across useful fitting views. With [unmatched photos](camera-registration.md#work-from-photographs-without-reliable-poses), compare the same features visually in a consistent model. Split the volumes into parts and add major openings, thickness, supports, and attachments. Inspect from the side or rear while depth is still inexpensive to change. Mark hidden dimensions inferred from construction. When ground relief, surface boundaries or contact matter, [inspect the terrain](mesh-and-mapping.md#model-terrain-and-check-contact). For vegetation, choose the [plant form and inspection steps](plant-modeling.md#construction-and-inspection).

For a whole scene, block out the room or site shell and other large visible surfaces from the fitting views before tuning props. Record which surfaces have direct evidence and which need a depth or placement estimate. Where an object rests on another, check the intended contact surface and footprint in the saved Blender scene, in a common frame and unit. Use an evaluation view and a side or section view. For a flat support, check the signed distance of the actual contact points on the evaluated mesh to the support plane and whether they fall over the support surface. Use a tolerance consistent with the evidence. Reject a candidate with verified floating, interpenetration, or a missing major surface required by the brief before ranking appearance scores.

For unattended visual work, first verify that the executing agent or a permitted reviewer can inspect a source photo and a preview of the model and identify specific features. Include a registered overlay when using masks for measurement. If that access fails, use available reviewed observations or measurable constraints with their evidence. Mark unresolved visual or mask checks as pending. If a required part is missing from the render, consult a source-view observation or mask before attributing the absence to capture coverage. Record source visibility as unknown where evidence is missing.

## Choose topology for delivery

Choose the deliverable topology according to the intended [real-time](game-topology.md) or [offline](film-topology.md) use. If the destination is unclear, build the shared blockout and establish the target before committing to topology. Deliver both finished versions only when requested. Prototype a demanding repeated detail before distributing it.

## Verify the blockout across views

Save and reopen the blockout. Hide reference geometry and disable photographic textures. Use simple lighting and neutral shading, with part IDs or silhouette overlays as needed. Check the volumes, depth, silhouette, occlusion, openings, joints and contacts that matter for the next modeling decision. Check that solid profiles are continuous and that recesses show through their intended openings. Recheck suspect connections with [section or shape inspection](mesh-and-mapping.md#build-and-inspect-the-shape).

When relief is ambiguous, compare the same matte model under soft light and an approximate key light inferred from the photographs. Keep cameras and exposure fixed. Check shadows against contacts, silhouettes and parallax. A shading match alone cannot identify shape. Use [reliable depth and normals](mvs-reference.md#choose-the-depth-source) as additional checks when available.

Use the [scene coverage and view selection procedure](multiview-parts.md#choose-cameras-for-the-decision) to cover the major parts and room surfaces required by the brief. Choose distinct azimuths, elevations and distances when supported by the capture. Also [inspect the assembly from free views](#inspect-the-assembly-from-free-views). If the available photos leave a consequential gap, seek a complementary view or measurement. Record any unresolved depth, scale or appearance as unverified.

Record the views and parts checked, the remaining discrepancies and the next geometry change. For quantitative checks in verified views, [map persistent part IDs to the scene](part-placement.md#carry-the-photo-inventory-into-blender) and audit major silhouettes, contacts and occluders at this stage. [Mask observed capture motion](multiview-parts.md#mask-motion-during-capture) where it affects measured regions. Use independently reviewed photo masks and the [part-ID audit](part-audit.md#run-the-audit) to inspect missing area, excess area and boundary distance in complementary fitting views. Report whole-frame appearance or image-edge scores separately from part silhouette IoU. Address documented shape errors that would distort the next appearance comparison. Record unresolved gaps and treat shape conclusions as provisional when coverage is limited.

## Check static support

For a specific gap, select the individual contact part and a single exposed support surface. In `pairs.json` list the expected gap and tolerance in Blender world units. Point the axis away from the support (default +Z, gap zero). For example, with one unit per meter:

```json
[{"part":"Foot","support":"Floor","axis":[0,0,1],"gap":0,"tolerance":0.001}]
```

```sh
blender -b --factory-startup --disable-autoexec asset.blend --python-exit-code 2 -P "$SKILL_DIR/scripts/scene/blender_support.py" -- pairs.json gaps.json
```

Inspect each status and signed range. Rays sample the lowest band of the evaluated mesh against the first support surface from above. A negative gap means below that surface. For zero clearance, `normal_contact` means sampled gaps fit the tolerance and any overlap clears after a virtual lift by that tolerance. `penetration` requires both a surface intersection and a sample below the support beyond tolerance. A low sample alone is reported as `below_target`. `overhang` flags possible overhang when some rays miss while others reach the support. If bottom rays show clearance but another vertex lies near the support, `possible_side_contact` calls for a check of slopes or side walls. This alone does not prove support. Check the footprint and signed gaps together. A persistent intersection, oblique surface, stacked shelf or unsupported part needs review. Check the outermost touching part, including any wrapping, and split by foot or shelf as needed. Sampling cannot certify clearance or solid containment.

A warning identifies a pair to inspect. Check both surfaces, the intended gap and the pose in photos. If the rest already aligns, adjust only the supported detail and preserve its attachment. For a rigid item with a wrong pose, compare a rigid correction before deforming it. Recheck adjacent clearances, local crops and full views at fixed camera and display settings.

For a local repair, optionally export the affected meshes and their anchors before editing. Include any siblings that moving a parent could disturb.

```sh
blender -b before.blend --python-exit-code 2 -P "$SKILL_DIR/scripts/contours/blender_mesh.py" -- before.npz "Foot*" "Body"
blender -b trial.blend --python-exit-code 2 -P "$SKILL_DIR/scripts/scene/blender_support.py" -- pairs.json drift.json --before before.npz --edit-box -0.1 -0.1 -0.01 0.1 0.1 0.05 --max-drift 0.0001
```

Set the box to the original world XYZ minimum and maximum, including any intended transition. Choose the drift tolerance in the same units. Keep scene, frame, names and vertex correspondence fixed. Inspect `outside_edit` separately from contact. Review unexpected motion even when contact passes. If correspondence changes or no vertices are protected, verify anchors separately.

## Check moving parts

When the asset is meant to move, verify the pivot or travel axis, attachments and intended gaps in the assembled model. Check the endpoints and intermediate poses against adjacent parts, especially near reversals or narrow clearances. Include driven parts and flexible connections. Distinguish designed contact from penetration. After a correction, replay the affected range.

For suspected interference, inspect sections or sample evaluated surfaces in Blender. For example, replace the object names and frame range below:

```sh
blender -b --factory-startup --disable-autoexec asset.blend --python-exit-code 2 -P "$SKILL_DIR/scripts/scene/blender_motion_audit.py" -- --moving "Moving assembly" --against "Surround" --frames 1 40 --out motion.json
```

The [optional helper](../scripts/scene/blender_motion_audit.py) samples mesh, curve, surface and text objects in two disjoint hierarchies in the active scene. Repeat either selector for additional roots. Use a fresh output path. Inspect reported pairs and frames (exit 1). For fast motion use e.g. `--substeps 4`. Check instanced geometry on a realized copy. If evaluation fails, report the gap. A clear sample (exit 0) cannot rule out containment, inadequate clearance or contact between samples. Check those separately where relevant.

## Inspect the assembly from free views

At blockout and before accepting a structural change, hide the references and inspect the affected assemblies in context. Include each retained scan prop and its contact with the scene. Repeat on the reopened result. Use cameras away from the capture positions, even when all matched views score well.

- At the closest intended distance, look side-on and along surfaces near ground level. Look up under edges and down over them. Move laterally or orbit across joints, openings and floor-to-wall transitions. Watch for gaps, floating scraps, false bridges, double surfaces and abrupt changes in parallax.
- Inspect neutral, untextured geometry with ambient occlusion (AO) off. Once shaded, repeat the path with production materials and lighting. Toggle AO separately at suspicious dark seams. Check a section, depth or part IDs to locate overlapping surfaces before adjusting lighting or UVs.
- Record the path or views, affected parts, findings and unchecked areas. Resolve visible construction failures and repeat the route before acceptance. Mark incomplete checks as pending. Free views test construction only. Keep them separate from photo scores and reserved test images.

## Reduce a qualified scan mesh

Only consider a separate, non-architectural prop that can be isolated without cutting into its support. Require source photos from separated directions that confirm its shape, including the back and contact region. Inspect it without textures from all sides and in section at the base. Reject unexplained holes, bridges, fragments and false contacts. Record the supporting views and decision per prop. If any check fails or lacks evidence, keep the scan as reference only, model the supported form and mark unknowns provisional.

[Check the scan frame and source](mvs-reference.md#use-an-existing-mesh-or-laser-scan). Keep the original high-resolution mesh as a reference. Work on a separate production copy in the same frame. Test a representative crop at several reduction levels on copies. Check small openings, boundary changes and local worst errors even if average distance stays low. Clean isolated artifacts where needed, then reduce to the target budget while retaining supported silhouettes, opening edges, contacts and relief. Use retopology when the required edits, deformation or reuse need a different edge layout. Bake supported fine detail from the original to the finalized mesh where useful. See the [relief and baking guidance](game-topology.md#choose-how-to-represent-relief).

Compare the reduced and original meshes in the same untextured close-ups or sections. Recheck the result against registered photos or measurements. The source comparison measures detail lost during reduction. Independent observations assess fidelity to the subject. If the required detail is lost, retain more geometry in that region, fix the local topology, or rebuild the affected part. Record the retained scan-derived areas and verify the production copy [in the assembled scene](#inspect-the-assembly-from-free-views) without the original reference.

## Choose between repair and rebuilding

When a shape check fails, separate perspective uncertainty from a shape error. Recheck any registered camera and identify the affected part in neutral shading. Compare separated fitting views or a section so the error can be assigned to a specific profile, opening, contact or surface.

For defective architectural scans, [rebuild the affected assembly](#build-the-first-model) up to sound boundaries. For example, replace a slab’s top, edge and underside together, including its joins to walls and supports. Exclude the superseded faces from production. Never hide a gap with a backing box under a broken scan shell. Check thickness, openings and contacts in section and [in motion](#inspect-the-assembly-from-free-views).

- **Repair locally** when the existing editable shape, thickness and connections are supported and the mismatch is isolated. Change the smallest relevant control or region and compare again.
- **Model a replacement** when the evidence contradicts the part's basic profile, openings, thickness or connections, or local edits keep carrying forward scan artifacts. Preserve the previous candidate. Build a simple editable profile, section, rim or cage in the same scene frame using fitting photos or measurements. Rebuild only as much as the defect requires, and verify how the replacement joins the adjacent geometry. Use qualified parts of the reconstruction for placement if helpful.
- **Keep uncertain features provisional** when the views cannot distinguish the competing shapes. Record what further observation would decide the issue.

Compare the repaired or rebuilt candidate under the same cameras, framing and neutral shading. Review the affected region and adjacent parts before adopting it. A higher overall score can hide a worse opening, contact or side profile. After choosing the geometry, recheck affected UVs and regenerate or mask any transferred texture there. Record the evidence and the reason for the choice in the relevant research note.

## Establish an appearance baseline

Start with areas whose form and placement are sufficiently supported for the next material or lighting decision. Use a quick, reversible light or material trial earlier if it can reveal an ambiguous curve, opening or contact. If the trial exposes a suspected shape error, compare the same view under neutral shading and use a complementary view or section to check it. Revisit the local geometry when the evidence supports a change.

Assign [authored, relightable materials and textures](authored-surfaces.md#author-the-base-materials) and [estimate the capture lighting](authored-surfaces.md#estimate-the-capture-lighting). Establish base color, surface pattern and material response before considering photo projection. Use the [relighting check](authored-surfaces.md#verify-lighting-response) to verify the baseline. For verified cameras, render at the reference crop. Otherwise keep an approximate viewpoint fixed for side-by-side visual inspection. If many unrelated edges drift together, revisit projection and image transforms. Match viewpoint, lens and crop before judging dimensions from an overlay; absolute measurements also need a scale anchor. Use unmatched angles to inspect construction. Once registration is sound, lock it for candidate comparisons. Record the baseline, scored views, masks, measurement settings, and task-specific acceptance criteria.

## Try a representative detail before scaling up

When a choice would be costly to repeat or undo, build one editable instance, section or material patch at the intended viewing scale. Use silhouette, occlusion and parallax to judge geometry, and stable markings or moving highlights to distinguish pigment from relief and light. Compare the same feature in a magnified photo crop and in the trial. Judge its visibility again at the intended display size to choose between mesh, bump or color. For repeated details, compare spacing against identifiable neighbors on the same surface; the number that fits an arbitrary swatch depends on its crop. Pick a view or lighting change that could disprove the choice. Extend it after checking the result, and keep ambiguous features easy to revise.

## Divide modeling and review

When parallel agents are available and useful, give each an independent decision or asset. One reviewer can verify camera projection or annotate visible contours from source photos while another agent models from the fitting views. Freeze photo masks before comparing renders. If suitable independent views were reserved, keep their feedback separate until the model is frozen.

For separable assemblies, give each modeler the same scale, axes, attachment points, part IDs and fitting cameras. Have them return an isolated collection in a separate file, with its evidence view and any inferred dimensions. One integrator edits the master scene, checks joints and scale, and reopens it for the final render. A reviewer can then compare that render against the photo and report the view, part and visible discrepancy. A single agent can perform the same checks in sequence.
