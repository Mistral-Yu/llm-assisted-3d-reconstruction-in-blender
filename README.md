<h1 align="center">LLM-Assisted 3D Reconstruction in Blender for Digital Preservation</h1>

<p align="center">Reconstruct objects and places from photographs and scans with Codex and Blender, and preserve them as editable 3D records.</p>

<p align="center"><a href="#reconstructions">Examples</a> · <a href="#quick-start">Quick start</a> · <a href="#workflow-guides">Workflow</a> · <a href="#3d-reconstruction-benchmark">Benchmark</a> · <a href="#references">References</a></p>

<p align="center"><strong>English</strong> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></p>

<p align="center"><a href="CHANGELOG.md#022"><img src="docs/images/release-notes.png" alt="Release notes for v0.2.2" width="122" height="20"></a> <a href="LICENSE"><img src="docs/images/mit-license.png" alt="MIT license" width="80" height="20"></a></p>

## Project purpose

A 3D archive gives people more ways to examine a subject. Registered photographs, scans, and an editable reconstruction let a reviewer change viewpoint, inspect a section, or compare parts in space. This can bring out joints, depth relationships, wear, or occluded features that are easy to miss when viewing photographs individually.

This project uses Codex and Blender to reconstruct editable geometry and materials from photographs and available 3D evidence, then checks the result against corresponding views. As we reconstruct, we explore whether LLM assistance can lead to different observations from those people make when examining photographs and scans.

## Reconstructions

**Counter** uses registered [Mip-NeRF 360 photographs](https://jonbarron.info/mipnerf360/) to reconstruct the kitchen from the island and sink to the range, window and dining area. [Results and editable Blender sample](docs/examples/counter/README.md)

[![Four viewpoints around the Counter kitchen, with the source photograph on the left and the final Blender render on the right](docs/examples/counter/counter-photo-final.jpg)](docs/examples/counter/counter-photo-final.jpg)

[Materials and wireframes](docs/examples/counter/README.md#materials-and-wireframes) · [Room overview](docs/examples/counter/README.md#room-overview) · [Photo credits](NOTICE.md#counter-example)

## What you can do

| Task | What the skill provides |
| --- | --- |
| Reconstruct from complementary photographs | Gather reference views, then fit the scene and parts across useful angles. Available cameras, point clouds, MVS depth, and 3DGS can support the reconstruction. |
| Build an editable archive | Model the main shapes first, then refine UVs and materials. Check the saved Blender scene for editability and verify that it can render without the reference geometry. |
| Verify the reconstruction | Compare registered renders and photographs across views and review visible part silhouettes where masks are available. |

## Research and documentation

The skill guides the agent in finding photographs from other angles, identifying models and variants, and consulting relevant drawings and manuals. During reconstruction, the agent records what it observed, which dimensions or materials it inferred, and how the findings informed the model.

The index in `research/README.md` links to notes by subject, assembly, or area. The notes link to specific photographs and source pages so readers can check the evidence. [Research guide](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md#gather-independent-evidence)

## Quick start

Copy a prompt into Codex or another agent that can work with local files. Fill in the bracketed values.

Blender must be available in background mode. The Counter sample and helpers were checked with Blender 5.3. Use Python 3.10 or later with the [listed packages](skills/llm-assisted-3d-reconstruction/requirements.txt) for the standalone Python helpers. Add COLMAP when reconstructing camera poses or converting COLMAP models, and OpenMVS or texrecon for their optional workflows. See [tool setup for macOS and Windows](skills/llm-assisted-3d-reconstruction/references/platform-tools.md).

### Install the skill

```text
Install the llm-assisted-3d-reconstruction skill from this GitHub repository.
https://github.com/Mistral-Yu/llm-assisted-3d-reconstruction-in-blender
Install the folder skills/llm-assisted-3d-reconstruction
into this agent's skill directory for [current project / my user account].
Verify that the skill is discoverable and Blender can open in background mode.
Set up only the dependencies needed for my workflow in an isolated project
environment. Tell me the skill name, install location and validation result.
```

### Reconstruct a scene or object

```text
Use $llm-assisted-3d-reconstruction. My references are [photo folder or
attachments], and optional camera data, drawings and measurements are [paths].
Search online for useful additional photos, model identifiers, manuals and
drawings. Save your findings, direct source URLs and any dimension or material
estimates in research/.
Reconstruct [subject and coverage] in Blender as an editable scene. Save it in
[output directory]. The target is [archive / UE5 / Three.js]. Use suitable
unused views for final checks when available, verify scale when supported, and
deliver the blend, representative render and wireframe views, UV checks and
unresolved details.
```

## Repository layout

- [Skill entry point](skills/llm-assisted-3d-reconstruction/SKILL.md) for Codex and other agents. The installable folder contains the instructions, references, and helpers.
- [Counter example](docs/examples/counter/README.md) for the editable sample, previews, and measurements.
- [Tests](tests/) for contributors checking the distributed helpers.

## Workflow guides

```mermaid
flowchart TD
    photos["Gather reference photographs"] --> chapter1["1. Evidence and cameras"]
    chapter1 --> chapter2["2. Scene layout<br/> and editable geometry"]
    chapter2 --> chapter3["3. UVs, materials, and lighting"]
    chapter3 --> chapter4["4. Render comparison<br/> and refinement"]
    chapter4 -->|Save best verified version| chapter5["5. Archive and handoff"]
    chapter4 -->|Fix in 1–3 and recheck| chapter4

    classDef chapter stroke-width:2px
    class chapter1,chapter2,chapter3,chapter4,chapter5 chapter
```

In chapter 1, point clouds, depth, and 3DGS can supplement the photographs. If chapter 4 reveals a discrepancy, revisit the relevant step in chapters 1–3, then render again and compare.

The agent or reviewer selects evidence, interprets discrepancies, and decides which changes to accept. Camera and comparison tools compute reprojection error, image similarity, silhouette overlap, and boundary or depth differences where the inputs support those measurements.

### 1. Evidence and cameras

```mermaid
flowchart TD
    chapter1["1. Evidence and cameras"] --> brief
    brief["Define scope, deliverables, and criteria"]
    inventory["Collect complementary angles and close-ups"]
    cameras{"What camera data is available?"}
    import_cameras["Prepare and import registered cameras"]
    align["Estimate poses with sparse SfM"]
    gaps["Record gaps and unverified views"]
    check{"Registration verified?"}
    roles["Assign view roles before fitting the model"]
    repair["Correct intrinsics, crop, or frame"]

    brief --> inventory
    inventory --> cameras
    cameras -->|Registered views| import_cameras
    cameras -->|Overlapping photos| align
    align --> import_cameras
    import_cameras --> check
    check -->|Aligned| roles
    check -->|Check inputs| repair
    repair -->|Recheck inputs and photo coverage| cameras
    repair -->|Registration unavailable| gaps
    gaps --> roles

    classDef chapter stroke-width:2px
    class chapter1 chapter
```

- Collect as many distinct, useful views of the same configuration as the task can support. Cover the whole subject, then fill gaps with complementary angles, close-ups, drawings, or measurements. Use measured dimensions to establish scale where possible.
- Keep the prepared image, any exclusion mask, intrinsics, crop, and Blender camera paired. Check reprojection against the reconstructed tracks when they exist. Select complementary fitting views and reserve separate views for final checks where coverage permits.
- Use sparse points to check alignment, MVS depth for supported surfaces, and 3DGS for layout and occlusion. Check for gaps or outliers on glass, reflective metal, and moving foliage before trusting depth.

[Evidence and scale](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md) · [Camera registration](skills/llm-assisted-3d-reconstruction/references/camera-registration.md) · [Sparse alignment](skills/llm-assisted-3d-reconstruction/references/sparse-alignment.md) · [MVS depth](skills/llm-assisted-3d-reconstruction/references/mvs-reference.md) · [3DGS](skills/llm-assisted-3d-reconstruction/references/splat-reference.md)

### 2. Scene layout and editable geometry

```mermaid
flowchart TD
    chapter2["2. Scene layout<br/> and editable geometry"] --> parts
    parts["Inventory major parts and their supports"]
    layout["Build the scene shell and set proportions"]
    scan_ready{"Qualified scan surface for this region?"}
    scan_surface["Reduce and check the scan surface"]
    blockout["Block out or rebuild the parts"]
    multiview["Fit the layout across several views<br/>Add local coverage for large scenes"]
    shade["Save and reopen the current form<br/>Render under neutral light"]
    inspect["Check silhouettes, depth, and contacts"]
    decision{"Form ready for refinement?"}
    refine["Revise the affected geometry"]
    topology["Choose topology for delivery"]

    parts --> layout
    layout --> scan_ready
    scan_ready -->|Use scan surface| scan_surface
    scan_ready -->|Build or rebuild| blockout
    scan_surface --> multiview
    blockout --> multiview
    multiview --> shade
    shade --> inspect
    inspect --> decision
    decision -->|Fix the discrepancy| refine
    refine --> shade
    decision -->|Enough evidence| topology

    classDef chapter stroke-width:2px
    class chapter2 chapter
```

- For each region, retain and reduce qualified scan surfaces or build editable geometry where the scan lacks support.
- For each part, record a visible feature, its relation to nearby parts, and the views supporting it. Use corresponding observations in registered views to estimate a location when useful. Keep the result provisional.
- Check proportions, openings, thickness, joints, and contact from views that reveal them. Compare part outlines with masks when available. Use side or section views to check gaps, intersections, and support.
- Choose topology for the purpose, such as editable subdivision controls or a game-ready triangle budget. Continue when the shape is supported well enough for the next decision. Reopen geometry decisions if later evidence changes them.
- Use complementary views to match the scene shell and major parts. For a large scene, keep an overview and fill coverage gaps by region. Record any consequential depth, dimensions, or surfaces still unverified after the search.
- Use a small, reversible material or lighting trial if it can clarify the shape. Check the resulting shape hypothesis before refining the appearance.

[Modeling and topology](skills/llm-assisted-3d-reconstruction/references/build-model.md) · [Provisional placements](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#record-provisional-3d-placements) · [Part audit](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#run-the-audit)

### 3. UVs, materials, and lighting

```mermaid
flowchart TD
    chapter3["3. UVs, materials, and lighting"] --> classify
    classify["Classify materials by part"]
    uv["Lay out UVs and choose texture scale"]
    materials["Author base color and surface response"]
    lights["Estimate the capture lighting"]
    relight{"Response plausible under changed light?"}
    finish["Keep the checked authored material"]

    classify --> uv
    uv --> materials
    materials --> lights
    lights --> texture["Recreate repeatable surface details<br/>observed across fitting views"]
    texture --> relight
    relight -->|Response verified| finish
    relight -->|Correct the active material or light| materials

    classDef chapter stroke-width:2px
    class chapter3 chapter
```

- Separate geometry, fine relief, pigment, and lighting. Decide which surfaces are metal, dielectric, or transmissive, then set roughness and other material properties using the highlights and edges in the photos.
- Keep an editable material as the base. Compare the same surface locations across fitting views. Use exposure-normalized observations or a matched render to guide painted or procedural wear, color, and grain. Preserve separate color, roughness, and bump controls.
- Check the authored baseline against the photographs in chapter 4. Chapter 5 covers optional photo projection on evidence-supported surfaces.

[Surface authoring](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md) · [UV mapping](skills/llm-assisted-3d-reconstruction/references/mesh-and-mapping.md) · [Author texture details](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#author-texture-details-from-multiple-views)

### 4. Render comparison and refinement

```mermaid
flowchart TD
    chapter4["4. Render comparison<br/> and refinement"] --> baseline
    baseline["Match the baseline render to the comparison settings"]
    compare["Inspect photos and renders<br/>Measure aligned views"]
    cause{"What explains the discrepancy?"}
    setup["Chapter 1<br/>Check alignment or comparison settings"]
    edit["Form → Chapter 2<br/>Appearance → Chapter 3"]
    rerender["Render the candidate under the same conditions"]
    retest["Compare with the baseline<br/>Keep the verified improvement"]
    record["Save the best verified version for chapter 5"]

    baseline --> compare
    compare -->|Criteria met or stop| record
    compare -->|Investigation warranted| cause
    cause --> setup
    setup --> baseline
    cause --> edit
    edit --> rerender
    rerender --> retest
    retest --> compare

    classDef chapter stroke-width:2px
    class chapter4 chapter
```

- Use the clearest view for the current decision and add a complementary angle when it can resolve an ambiguity. Add coverage by region for complex scenes. Keep final test views separate from tuning.
- Compare registered renders and photographs across views. Use reviewed masks or reliable depth to investigate differences by part.
- If many edges shift together, check camera and crop alignment. A localized silhouette error calls for a geometry check. A consistent silhouette with a color or reflection mismatch calls for a material or lighting trial. Keep settings fixed between candidates and check nearby parts for regressions.
- When comparison settings change, evaluate the baseline under the new conditions before checking the candidate. Render the baseline again if its camera or render settings changed. When editing only the model or its appearance, keep the comparison conditions fixed. Continue from the accepted version and record any remaining differences when stopping.
- Reject a candidate if a better image score comes at the cost of a feature supported by the evidence. Record an unmet or unmeasurable criterion when stopping.

[Comparison loop](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md) · [Multi-view metrics](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#run-the-audit) · [Image comparison CLI](skills/llm-assisted-3d-reconstruction/scripts/compare_views.py)

### 5. Archive and handoff

```mermaid
flowchart TD
    chapter5["5. Archive and handoff"] --> detail
    detail{"Recover remaining detail from photos?"}
    mvs["Check MVS depth or mesh<br/>Generate reference texture if useful"]
    project["Reproject or bake selected UV patches"]
    patch["Check another angle and lighting<br/>Keep only consistent detail"]
    saved["Save the editable .blend"]
    reopen["Reopen and check dependency paths"]
    references["Use an isolated copy with omitted references removed"]
    reproduce["Reproduce agreed views<br/>Check reserved views when available"]
    dependencies["Optional geometry dependency audit"]
    package["Package the model and textures"]
    notes["Record sources, measurements, and uncertainty"]

    detail -->|Keep authored material| saved
    detail -->|Evidence supports it| project
    mvs -.-> project
    project --> patch
    patch --> saved
    saved --> reopen
    reopen --> references
    references --> reproduce
    references -.-> dependencies
    dependencies -.-> ready
    reproduce --> ready{"Reproducible and self-contained?"}
    ready -->|Verified| package
    ready -->|Repair needed| repair["Fix the dependency or revisit chapters 2–3"]
    repair --> saved
    package --> notes

    classDef chapter stroke-width:2px
    class chapter5 chapter
```

- Check that production meshes and materials can be edited. For scan, cloud, or splat references, separately check evaluated geometry and instances when the references are removed.
- Deliver representative renders and wireframes, with close-ups where needed. Include reference photographs when sharing them is permitted. Record available evidence links, relevant metrics, criteria reached, and unresolved differences. Label estimates for dimensions or surfaces that remain unseen.
- After checking geometry, cameras, UVs, and authored materials, use registered fitting photos for local texture projection. Reliable MVS depth can check visibility, or a textured MVS reference can supply selected patches. Blend only agreed regions into the editable UV and verify another angle and changed lighting.
- Freeze the deliverable before using reserved views for final checks. Record any upstream dependence if those photos were used to estimate the supplied cameras or scan.

[Optional multi-view projection](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#recover-detail-with-multi-view-projection) · [MVS-supported texture transfer](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#use-an-mvs-texture-reference) · [texrecon](skills/llm-assisted-3d-reconstruction/references/texrecon.md) · [Delivery checks](skills/llm-assisted-3d-reconstruction/references/delivery.md) · [Reference dependency audit CLI](skills/llm-assisted-3d-reconstruction/scripts/blender_reference_audit.py)

## 3D reconstruction benchmark

When comparing models, keep the harness, tasks, starting files, prompt, permitted tools, time limit per task, and number of independent runs fixed. Set aside evaluation photos and masks before production. Score the final saved result from each run under the same camera, resolution, and render settings.

Use SSIM for appearance and visible-silhouette IoU for part overlap. Report scores by scene and view, plus the completed-task count and elapsed time. Include failures and timeouts in the run summary.

The project was developed primarily with GPT-6.2 Sol and GPT-6.2 Astra, generally at High reasoning effort.

```text
Use $llm-assisted-3d-reconstruction to run [task list] in fresh sessions,
with [time limit] and [number of runs] per task for each model.
Keep [evaluation photos and masks] separate during production.
Score the saved scenes with SSIM and silhouette IoU. Include completion,
timeouts, and elapsed time for every run.
```

[Comparison method](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md#check-metric-sensitivity) · [Part-mask audit](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#run-the-audit)

We aim to improve this benchmarking procedure by drawing on [AgentReconArena](https://agentreconarena.github.io/paper/)'s approach to measuring the effects of models and harnesses separately.

- [ ] Compare harnesses while holding the model, reasoning effort, inputs, time budget, and evaluation views fixed. Record harness versions and differences in tool access and workflow.

## License

[MIT](LICENSE) covers the original code, documentation, and project-authored assets, including the Counter Blender sample. See the [asset and dependency notices](NOTICE.md) for third-party material used in comparisons.

## References

### Research and datasets

- [AHa-3D: 3D-Based Feedback and Refinement Loop for Agentic Real2Sim](https://arxiv.org/abs/2612.15487) · Xu, Bian and Gao, 2026. Inspired the use of suggested viewpoints and discrepancy overlays to guide part-level review.
- [Mip-NeRF 360](https://jonbarron.info/mipnerf360/) · Barron et al., CVPR 2022. Source photographs for the Counter example.
- [Structure-from-Motion Revisited](https://openaccess.thecvf.com/content_cvpr_2016/papers/Schonberger_Structure-From-Motion_Revisited_CVPR_2016_paper.pdf) · Schönberger and Frahm, CVPR 2016. Structure-from-motion and registered camera poses.
- [3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/) · Kerbl et al., SIGGRAPH 2023. A method and reference representation for checking layout and occlusion.
- [Image Quality Assessment: From Error Visibility to Structural Similarity](https://ece.uwaterloo.ca/~z70wang/publications/ssim.pdf) · Wang et al., IEEE TIP 2004. The structural similarity measure used in the render comparisons.
- [Let There Be Color! Large-Scale Texturing of 3D Reconstructions](https://download.mmag.hrz.tu-darmstadt.de/media/FB20/GCC/paper/Waechter-2014-LTB.pdf) · Waechter, Moehrle and Goesele, ECCV 2014. The paper behind the optional MVS-Texturing / texrecon tool.

### Workflow and tools

- [COLMAP model format](https://colmap.github.io/format.html) and [dense reconstruction](https://colmap.github.io/tutorial.html#dense-reconstruction) for cameras, tracks and depth evidence. [OpenMVS](https://github.com/cdcseacave/openMVS/wiki/Usage) and [MVS-Texturing / texrecon](https://github.com/nmoehrle/mvs-texturing) for optional dense reconstruction and view selection.
- Blender Studio’s [modeling guide](https://studio.blender.org/tools/pipeline-overview/asset-creation/modeling), [shading guide](https://studio.blender.org/tools/pipeline-overview/asset-creation/shading) and [Tree Generator](https://studio.blender.org/training/geometry-nodes-from-scratch/example-tree-generator/) for editable modeling, materials and procedural vegetation. [Gaussian-splat Garden study](https://github.com/gokayfem/gaussian-splat-to-blender-nodes/blob/main/prompts/garden/README.md) for separating shrub and lawn construction. [OpenPBR](https://academysoftwarefoundation.github.io/OpenPBR/) for material conventions.
- [glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html), [Blender’s glTF exporter](https://docs.blender.org/manual/en/5.1/addons/import_export/scene_gltf2.html) and [Khronos’s KTX2 guide](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md) for asset interchange and texture delivery. [Three.js InstancedMesh](https://threejs.org/docs/pages/InstancedMesh.html) and [Unreal Engine’s Electric Dreams PCG example](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-in-electric-dreams) for instance placement and rendering.
