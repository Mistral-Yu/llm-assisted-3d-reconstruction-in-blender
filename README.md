<h1 align="center">LLM-Assisted 3D Reconstruction in Blender for Digital Preservation</h1>

<p align="center">Reconstruct objects and places from photographs and scans with Codex and Blender, and preserve them as editable 3D records.</p>

<p align="center"><a href="#reconstructions">Examples</a> · <a href="#quick-start">Quick start</a> · <a href="#workflow-guides">Workflow</a> · <a href="#3d-reconstruction-benchmark">Benchmark</a> · <a href="#references">References</a></p>

<p align="center"><strong>English</strong> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></p>

<p align="center"><a href="CHANGELOG.md#2612271"><img src="docs/images/release-notes.svg" alt="Release notes for 26.1227.1" width="165" height="20"></a> <a href="LICENSE"><img src="docs/images/mit-license.png" alt="MIT license" width="80" height="20"></a></p>

## Project purpose

A 3D archive gives people more ways to examine a subject. Registered photographs, scans, and an editable reconstruction let a reviewer change viewpoint, inspect a section, or compare parts in space. This can bring out joints, depth relationships, wear, or occluded features that are easy to miss when viewing photographs individually.

This project uses Codex and Blender to reconstruct editable geometry and materials from photographs and available 3D evidence, then checks the result against corresponding views. As we reconstruct, we explore whether LLM assistance can lead to different observations from those people make when examining photographs and scans.

## Reconstructions

**[Explore the interactive reconstruction demo](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=en)**. Compare ETH3D Kicker photos with Blender and Three.js renders from 13 viewpoints, explore the room in 3D, or open the [map of all 31 camera positions](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=en#view/6502/map).

[![Open the comparison of ETH3D photograph DSC_6502 on the left and the Blender Cycles render on the right](docs/images/kicker-demo-en.jpg)](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=en#view/6502/compare/photo,cg)

<sub>[Screenshot and credits](NOTICE.md#eth3d-kicker) · [ETH3D Kicker](https://www.eth3d.net/datasets) · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)</sub>

**Counter** uses registered [Mip-NeRF 360 photographs](https://jonbarron.info/mipnerf360/) to reconstruct the kitchen from the island and sink to the range, window and dining area. [Results and editable Blender sample](docs/examples/counter/README.md)

[![Four viewpoints around the Counter kitchen, with the source photograph on the left and the final Blender render on the right](docs/examples/counter/counter-photo-final.jpg)](docs/examples/counter/counter-photo-final.jpg)

[Materials and wireframes](docs/examples/counter/README.md#materials-and-wireframes) · [Room overview](docs/examples/counter/README.md#room-overview) · [Photo credits](NOTICE.md#counter-example)

## What you can do

| Task | What the skill provides |
| --- | --- |
| Reconstruct from complementary photographs | Gather reference views, then fit the scene and parts across useful angles. Available cameras, point clouds, MVS depth, and 3DGS can support the reconstruction. |
| Build an editable archive | Model the main shapes first, then refine UVs and materials. Check the saved Blender scene for editability and verify that it can render without the reference geometry. |
| Verify the reconstruction | Compare registered renders and photographs across views and review visible part silhouettes where masks are available. |

> [!NOTE]
> This skill focuses on reconstructing 3D scenes and objects from reference material and verifying the results. Its Blender modeling guidance is general-purpose.
>
> We recommend pairing it with a custom skill or production guidelines that specify modeling techniques, topology, and texture requirements for your intended use and target platform.

## Research and documentation

Before blocking out a scene, [list the objects and variants](skills/llm-assisted-3d-reconstruction/references/subject-register.md), including small props. Check model numbers, dimensions and photo locations for each item. The optional offline checker flags missing records before blockout and detailing. It cannot confirm a product identity. List larger objects first, followed by their parts. Stable IDs connect the numbered entries to photographs even when their order changes.

Before modeling or revising an item, [look up its evidence](skills/llm-assisted-3d-reconstruction/references/research-context.md) by stable ID. Review the working photos, dimensions, alternative identifications and earlier trials. The project helper can create a local `AGENTS.md` when no project instructions exist. It also builds `research/index.json` and records the reasons for accepting, rejecting or deferring a change.

For [scene lighting](skills/llm-assisted-3d-reconstruction/references/lighting.md), count physical sources across photos and check fixture models and IES or LDT data before blockout. Share specifications across identical units and record each unit’s position and switch state. Check the saved rig against that inventory.

The skill guides the agent in finding photographs from other angles, identifying models and variants, and consulting relevant drawings and manuals. During reconstruction, the agent records what it observed, which dimensions or materials it inferred, and how the findings informed the model.

The index in `research/README.md` links to notes by subject, assembly, or area. The notes link to specific photographs and source pages so readers can check the evidence. [Research guide](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md#gather-independent-evidence)

## Quick start

Copy a prompt into Codex or another agent that can work with local files. Fill in the bracketed values.

The default workflow uses the Blender CLI in background mode. Blender MCP is optional for working in an open session. The Counter sample and helpers were checked with Blender 5.3. Use Python 3.10 or later with the [listed packages](skills/llm-assisted-3d-reconstruction/requirements.txt) for the standalone Python helpers. Add COLMAP when reconstructing camera poses or converting COLMAP models, and OpenMVS or texrecon for their optional workflows. See [tool setup for macOS and Windows](skills/llm-assisted-3d-reconstruction/references/platform-tools.md).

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
Work within [time budget]. Save the best verified version after each
comparison and refinement pass.
```

A longer work budget gives the agent room for more passes of modeling, rendering, and comparison with the photographs. The gains depend on the reference coverage and the remaining discrepancies. When resuming, start from the best verified version and name the parts or views to improve.

## Repository layout

- [Skill entry point](skills/llm-assisted-3d-reconstruction/SKILL.md) for Codex and other agents. The installable folder contains the instructions, references, and helpers.
- [Script index](skills/llm-assisted-3d-reconstruction/scripts/README.md) to find Python and Blender commands by task.
- [Counter example](docs/examples/counter/README.md) for the editable sample, previews, and measurements.
- [Tests](tests/) for contributors checking the distributed helpers.

## Workflow guides

```mermaid
flowchart TD
    chapter1["1. Evidence and cameras"]
    chapter2["2. Scene layout<br/>and editable geometry"]
    chapter3["3. UVs, materials, and lighting"]
    chapter4["4. Survey whole frames and recheck edits"]
    chapter5["5. Archive and handoff"]
    cause{"What needs revision?"}

    chapter1 --> calibrated["Verified camera views"]
    chapter1 --> photos["Photos without reliable poses<br/>Use visual proportions and contacts"]
    calibrated --> coverage["Choose views for gaps and joins<br/>Check that the feature is visible"]
    photos --> coverage
    coverage --> chapter2
    chapter2 --> blockCheck["Check the blockout using chapter 4"] --> chapter3
    chapter3 --> chapter4
    chapter4 -->|Keep the best verified version| chapter5
    chapter4 -->|Further revision is supported| cause
    cause -->|Evidence or camera| chapter1
    cause -->|Shape or layout| chapter2
    cause -->|Surface or light| chapter3

    classDef chapter stroke-width:2px
    class chapter1,chapter2,chapter3,chapter4,chapter5 chapter
```

Start at the first unfinished step. In chapter 1, point clouds, depth, and 3DGS can supplement the photographs. If chapter 4 reveals a discrepancy, revisit the relevant step in chapters 1–3, then render again and compare.

**How AI and image processing share the work**

- **A vision-capable LLM** identifies objects in photos, checks them from other angles, and updates the inventory. The agent or reviewer investigates discrepancies and decides which edits to keep.
- At milestones, **image processing and numerical methods** use edges, color differences, and structural similarity (SSIM) to [suggest where to look for missed objects](skills/llm-assisted-3d-reconstruction/references/item-discovery.md). With suitable cameras and masks, the tools can also measure reprojection error, locate discrepancies in 3D, and try a reversible contour fit. These calculations need no trained model.
- **Part outlines** can be compared using [masks](skills/llm-assisted-3d-reconstruction/references/part-placement.md#carry-the-photo-inventory-into-blender) drawn by hand or generated with an optional segmentation tool. Check boundaries and occlusions against the original photo. The skill bundles no segmentation model.

### 1. Evidence and cameras

```mermaid
flowchart TD
    chapter1["1. Evidence and cameras"]
    inventory["Gather photos, drawings and measurements"]
    scope["Choose the subject and its state<br/>Identify transient occluders"]
    roles["Group by capture and purpose<br/>Reserve suitable checks"]
    route{"Available evidence<br/>for this region?"}
    sparse["Run SfM with COLMAP or similar<br/>Estimate camera poses and a sparse point cloud"]
    pair["Pair photos with cameras<br/>Check crop, lens and frame"]
    assess{"Do landmarks and projections<br/>support the intended detail?"}
    fix["Correct a specific input<br/>or change the photo subset"]
    visual["Even with a few photos, compare<br/>proportions, overlaps and contacts"]
    manual["Fit a camera from landmarks<br/>Check on separate features"]
    verified["Use verified views and<br/>supported geometry only"]
    approximate["Visual review only<br/>Keep hidden depth provisional"]
    nextStep["2. Block out one editable model"]

    chapter1 --> timePlan["Reserve time for verification and delivery<br/>Resume at the first unfinished step"] --> inventory --> scope --> roles
    roles --> register["List objects and light sources in working photos<br/>Record evidence and gaps"] --> route
    route -->|Known cameras| pair
    route -->|Overlap and parallax| sparse
    route -->|Too few matches or little parallax| visual
    sparse -->|Poses recovered| pair
    sparse -->|No reliable solution| visual
    pair --> assess
    assess -->|Supported regions| verified
    assess -->|Specific issue found| fix
    fix -->|New evidence or correction| route
    assess -->|Unresolved regions| visual
    visual -->|Enough constraints| manual
    visual -->|No reliable fit| approximate
    manual -->|Verified| verified
    manual -->|Uncertain| approximate
    verified --> tracks["Where tracks exist, check<br/>spatial coverage and parallax"]
    approximate --> catalog["List visible subjects<br/>and viewing directions"]
    tracks --> choose["Select overviews and local views<br/>from the working photos"]
    catalog --> choose
    choose --> visible{"Is the target feature in frame<br/>and unobstructed?"}
    visible -->|Visible| nextStep
    visible -->|Try another angle| choose
    visible -->|No useful alternative| provisional["Record uncertainty if no view suffices"] --> nextStep

    classDef chapter stroke-width:2px
    class chapter1 chapter
```

[Plan working views and check coverage](skills/llm-assisted-3d-reconstruction/references/view-coverage.md) · Use matched features to locate gaps when available. Check sparse or unregistered areas against the photos. Start with complementary overviews and extend one layout through shared landmarks. Coverage counts observed cells. Paired coverage requires two views of the same feature with useful parallax. Neither measures model completeness.

- If the available photographs have little overlap or parallax, [continue without a camera solution](skills/llm-assisted-3d-reconstruction/references/camera-registration.md#work-from-photographs-without-reliable-poses). Use relative proportions and visible contacts. With partial registration, check each region separately and keep the useful views.
- [Choose what belongs in the reconstruction](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md#decide-what-to-reconstruct). For a static record, usually omit passing people and traffic. Retain moving parts of the subject in a documented state.
- Collect as many distinct, useful views of the same configuration as the task can support. Cover the whole subject, then fill gaps with complementary angles, close-ups, drawings, or measurements. Use measured dimensions to establish scale where possible.
- Keep the prepared image, any exclusion mask, intrinsics, crop, and Blender camera paired. Use tracks or independent landmarks to check reprojection when available. Use unverified photos for visual review. Select complementary fitting views and reserve separate views for final checks where coverage permits.
- Use sparse points to check alignment, MVS depth for supported surfaces, and 3DGS for layout and occlusion. If these guide the layout, check the support planes in separated registered views before using them. Check for gaps or outliers on glass, reflective metal, and moving foliage before trusting depth.

[Evidence and scale](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md) · [Camera registration](skills/llm-assisted-3d-reconstruction/references/camera-registration.md) · [Sparse alignment](skills/llm-assisted-3d-reconstruction/references/sparse-alignment.md) · [MVS depth](skills/llm-assisted-3d-reconstruction/references/mvs-reference.md) · [3DGS](skills/llm-assisted-3d-reconstruction/references/splat-reference.md)

### 2. Scene layout and editable geometry

```mermaid
flowchart TD
    chapter2["2. Scene layout<br/>and editable geometry"]
    parts["Inventory parts and supports<br/>Verify planes when 3D evidence drives layout"]
    layout["Block out the scene shell and proportions"]
    scan{"Independent prop that passes the scan checks?"}
    reduce["Reduce and compare the scan surface"]
    model["Block out or rebuild the parts"]
    fit["Fit the layout in complementary views<br/>Extend coverage by region as needed"]
    inspect["Save and reopen, then check form<br/>in neutral shading with references hidden"]
    ready{"Are shape and support clear enough<br/>for the next decision?"}
    alignment{"What explains the mismatch?"}
    review_camera["Review the camera in chapter 1"]
    repair["Repair or rebuild the affected part"]
    gaps["Seek a useful view or measurement<br/>Record unresolved geometry as provisional"]
    topology["Choose topology for delivery"]

    chapter2 --> parts
    parts --> layout
    layout --> scan
    scan -->|Yes| reduce
    scan -->|Architecture or other item| model
    reduce --> fit
    model --> fit
    fit --> placement["Optionally fit vertices, edges or faces<br/>to verified scan surfaces"]
    placement --> seam["Check the same feature across<br/>a shared boundary where visible"] --> inspect
    inspect --> contact["Sample uncertain contacts and gaps<br/>on selected surfaces"] --> survey["Survey whole frames in neutral shading<br/>Add missed objects to the inventory"] --> ready
    ready -->|Evidence shows a mismatch| alignment
    alignment -->|Registration needs correction| review_camera
    alignment -->|Perspective uncertain| gaps
    review_camera --> inspect
    alignment -->|Mismatch is in the geometry| repair
    repair --> fit
    ready -->|Evidence is incomplete| gaps
    gaps -->|New evidence resolves the question| fit
    gaps -->|Proceed within verified scope| topology
    ready -->|Sufficient for the next decision| topology

    classDef chapter stroke-width:2px
    class chapter2 chapter
```

- Rebuild architecture as editable assemblies. Replace a faulty structural section through its joints, including the underside. Only reuse a scan mesh for an isolated prop verified from multiple directions, including its back and contact surface.
- For each part, record a visible feature, its relation to nearby parts, and the views supporting it. Use corresponding observations in registered views to estimate a location when useful. Keep the result provisional.
- Check proportions, openings, thickness, joints, and contact from views that reveal them. Use neutral shading with reference geometry and photo textures hidden. Compare part outlines with masks when available. Use side or section views to check gaps, intersections, and support.
- Choose topology for the purpose, such as editable subdivision controls or a game-ready triangle budget. Continue when the shape is supported well enough for the next decision. Reopen geometry decisions if later evidence changes them.
- Use complementary views to match the scene shell and major parts. For a large scene, keep an overview and fill coverage gaps by region. Record any consequential depth, dimensions, or surfaces still unverified after the search.
- Use a small, reversible material or lighting trial if it can clarify the shape. Check the resulting shape hypothesis before refining the appearance.

[Modeling and topology](skills/llm-assisted-3d-reconstruction/references/build-model.md) · [Provisional placements](skills/llm-assisted-3d-reconstruction/references/part-placement.md#record-provisional-3d-placements) · [Part audit](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit)

### 3. UVs, materials, and lighting

```mermaid
flowchart TD
    chapter3["3. UVs, materials, and lighting"]
    classify["Classify materials by part"]
    mapping["Choose and check mapping<br/>Unwrap UVs as needed"]
    materials["Author base color and surface response"]
    texture["Recreate stable details from fitting views"]
    light["Set up an estimate of capture lighting"]
    relight{"Is the response plausible<br/>under changed light?"}
    edit["Revise the affected mapping,<br/>material, texture, or light"]
    shape["Recheck shape in chapter 2<br/>Review affected mapping"]
    finish["Keep the checked authored material"]

    chapter3 --> classify
    classify --> mapping
    mapping --> materials
    materials --> texture
    texture --> light
    light --> rig["Check the rig against the light inventory<br/>Optionally fit power, base color, then roughness"]
    rig --> spread["After lighting or broad changes<br/>recheck whole frames across views"] --> relight
    relight -->|Response verified| finish
    relight -->|Appearance needs correction| edit
    edit --> rig
    relight -->|Test reveals a shape problem| shape
    shape --> spread

    classDef chapter stroke-width:2px
    class chapter3 chapter
```

- Separate geometry, fine relief, pigment, and lighting. Decide which surfaces are metal, dielectric, or transmissive, then set roughness and other material properties using the highlights and edges in the photos.
- Keep an editable material as the base. Compare the same surface locations across fitting views. Use exposure-normalized observations or a matched render to guide painted or procedural wear, color, and grain. Preserve separate color, roughness, and bump controls.
- Where registered views provide enough evidence, [fit light powers, base colors and roughness numerically](skills/llm-assisted-3d-reconstruction/references/appearance-fitting.md). Estimate any shared tone curve last and keep it separate from the materials.
- Check the authored baseline against the photographs in chapter 4. Chapter 5 covers optional photo projection on evidence-supported surfaces.
- After detailing, recheck the affected outlines. If lighting or materials change an apparent edge, verify it in neutral shading before fitting the shape again.

[Surface authoring](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md) · [UV mapping](skills/llm-assisted-3d-reconstruction/references/mesh-and-mapping.md) · [Author texture details](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#author-texture-details-from-multiple-views)

### 4. Render comparison and refinement

```mermaid
flowchart TD
    chapter4["4. Render comparison and refinement"]
    baseline["Set comparison conditions<br/>and render the accepted version"]
    compare["Review photo and render together"]
    decision{"What does the current evidence support?"}
    investigate{"What should change?"}
    setup["Check cameras and evidence in chapter 1<br/>Reset comparison conditions as needed"]
    edit["Shape in chapter 2<br/>Appearance in chapter 3"]
    render["Compare the same region under fixed settings<br/>Check another angle for regressions"]
    result{"Verified improvement with<br/>supported features preserved?"}
    adopt["Save the candidate as the new baseline"]
    restore["Return to the last accepted version"]
    gaps["Record the remaining discrepancies<br/>and unmeasurable criteria"]
    record["Pass the best verified version to chapter 5"]

    chapter4 --> baseline
    baseline --> survey["Screen whole frames for omissions<br/>Rotate batches if the full set is costly"] --> compare
    compare -->|Verified poses| measured["Check any motion masks<br/>Measure stable regions"]
    compare -->|Unverified poses| visual["Compare visible features side by side"]
    measured --> metrics["SSIM and perceptual color difference<br/>IoU and contours with masks"]
    metrics --> coverage["Inspect discrepancies and gaps<br/>in subjects and regions"]
    visual --> decision
    coverage --> diagnosis["Check offsets and silhouettes<br/>Compare materials and light contributions as needed"] --> decision
    decision -->|Criteria met| record
    decision -->|Work or evidence limit reached| gaps
    gaps --> record
    decision -->|Further testing is warranted| history["Review prior trials<br/>Pick one cause to test"] --> investigate
    investigate -->|Camera, evidence, or comparison| setup
    setup --> baseline
    investigate -->|Geometry or appearance| edit
    edit --> plan["Choose crops or whole frames<br/>by edit scope and time left"] --> render
    render --> result
    result -->|Improvement verified| adopt
    result -->|Regression or inconclusive| restore
    adopt --> outcome["Log the hypothesis, evidence and outcome"] --> follow{"What needs checking next?"}
    restore --> outcome
    follow -->|Another local discrepancy| compare
    follow -->|Milestone or survey due| survey

    classDef chapter stroke-width:2px
    class chapter4 chapter
```

- For unmatched photos, compare outlines, openings and occlusion order visually. Limit SSIM and IoU to verified pairs. [Mask observed movement](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#mask-motion-during-capture) before scoring and keep exclusions fixed across candidates.
- Use the clearest view for the current decision and add a complementary angle when it can resolve an ambiguity. Add coverage by region for complex scenes. Keep final test views separate from tuning.
- Compare registered renders and photographs across views. Use reviewed masks or reliable depth to investigate differences by part.
- If many edges shift together, check camera and crop alignment. A localized silhouette error calls for a geometry check. A consistent silhouette with a color or reflection mismatch calls for a material or lighting trial. Keep settings fixed between candidates and check nearby parts for regressions.
- When comparison settings change, evaluate the baseline under the new conditions before checking the candidate. Render the baseline again if its camera or render settings changed. When editing only the model or its appearance, keep the comparison conditions fixed. Continue from the accepted version and record any remaining differences when stopping.
- Reject a candidate if a better image score comes at the cost of a feature supported by the evidence. Record an unmet or unmeasurable criterion when stopping.

[Comparison loop](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md) · [Multi-view metrics](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit) · [Image comparison CLI](skills/llm-assisted-3d-reconstruction/scripts/inspection/compare_views.py)

#### When to render whole frames

A whole frame covers one camera. Survey the working views after blockout, after major geometry or lighting changes and after a series of local edits.

```mermaid
flowchart TD
    estimate{"Estimate render time for verified working views<br/>Check the remaining budget"}
    estimate -->|Untimed, non-final check| probe["Time a few whole frames"]
    estimate -->|Full set fits| allViews["Check every eligible whole frame"]
    estimate -->|Over budget or untimed final| local{"Is a crop suitable for this edit?"}
    local -->|Survey due, broad edit or final check| rotate["Rotate through whole frames"]
    local -->|Local edit between surveys| box["Pad the union of old and new bounds<br/>or reuse a review window"]
    box -->|No usable region| rotate
    box -->|Valid region| check{"For each selected view"}
    check -->|At least 60% with padding or control view| whole["Recheck the whole frame"]
    check -->|Other views below 60%| crop["Render the crop"]
    probe --> log["Log actual time and coverage<br/>Track outstanding whole views"]
    allViews --> log
    rotate --> log
    whole --> log
    crop --> log
```

For saved Cycles scenes, the optional [inspection command](skills/llm-assisted-3d-reconstruction/references/inspection-budget.md) uses measured times and the remaining budget each time you run it. There is no timer. Count crops separately from whole frames. Keep reserved photos sealed until the model is frozen.

When a sweep exceeds the budget, the planner uses the estimated cost relative to that budget to schedule a survey every one to six checks. One survey may cover only part of the camera set.

### 5. Archive and handoff

```mermaid
flowchart TD
    chapter5["5. Archive and handoff"]
    detail{"Do complementary registered fitting views<br/>support the same surface detail?"}
    mvs["Check useful MVS depth or mesh<br/>Create a texture reference if useful"]
    project["Reproject or bake selected UV patches"]
    check{"Consistent from another angle<br/>and under changed light?"}
    freeze["Save, freeze and reopen the candidate"]
    verify["Check agreement with source evidence<br/>Use suitable untouched views when available"]
    evidence{"Is a revision supported by evidence?"}
    rework["Revise the relevant step in chapters 1–3<br/>on a new copy and repeat chapter 4"]
    package["Assemble the delivery package<br/>Record coverage and open issues"]
    reopen["Reopen the package in isolation<br/>Check dependencies and reproduce agreed views<br/>Repeat free views in the model and any target viewer"]
    ready{"Does the package work on its own?"}
    handoff["Deliver the checked package<br/>with sources and limitations"]

    chapter5 --> detail
    detail -->|Keep authored material| lastCheck
    detail -->|Photos support direct projection| project
    detail -->|MVS adds reliable evidence| mvs
    mvs --> project
    project --> check
    check -->|Keep consistent patches| lastCheck
    check -->|Patch can be repaired| project
    check -->|Patch fails| fallback["Restore the authored baseline"]
    fallback --> lastCheck
    lastCheck["Make a final whole-frame survey of working views<br/>Record gaps"] --> freeze --> tone["After freeze, optionally fit the display response<br/>Keep the original output too"] --> verify
    verify --> limits["Record unchecked areas,<br/>missing parts and limits"] --> evidence
    evidence -->|Revision warranted| rework
    rework --> detail
    evidence -->|Criteria met or limits recorded| package
    package --> reopen
    reopen --> ready
    ready -->|Verified| handoff
    ready -->|Repair package dependencies| package
    ready -->|Model or appearance changes| rework

    classDef chapter stroke-width:2px
    class chapter5 chapter
```

- Inspect joints and openings from moving free views with textures and AO off, then with final shading. Repeat on the reopened model and in the target viewer for interactive delivery.
- Check that production meshes and materials can be edited. If the scene used scan, cloud, or splat references, check evaluated geometry, UVs and instances with those references removed. The dependency audit CLI can help. When references are omitted from the package, compare the same lit views from the working scene and the isolated package.
- Deliver representative renders and wireframes, with close-ups where needed. Include reference photographs when sharing them is permitted. Record available evidence links, relevant metrics, criteria reached, and unresolved differences. Label estimates for dimensions or surfaces that remain unseen.
- After checking geometry, cameras, UVs, and authored materials, use registered fitting photos for local texture projection. Reliable MVS depth can check visibility, or a textured MVS reference can supply selected patches. Blend only agreed regions into the editable UV and verify another angle and changed lighting.
- Freeze the candidate before checking suitable reserved views. Record gaps and upstream dependence, including reuse of those views to estimate cameras or scans. If a reserved view informs an edit, update its role and use another eligible untouched view when available. Record the result as provisional if major parts lack evidence or contradict it.

[Optional multi-view projection](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#recover-detail-with-multi-view-projection) · [MVS-supported texture transfer](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#use-an-mvs-texture-reference) · [texrecon](skills/llm-assisted-3d-reconstruction/references/texrecon.md) · [Delivery checks](skills/llm-assisted-3d-reconstruction/references/delivery.md) · [Reference dependency audit CLI](skills/llm-assisted-3d-reconstruction/scripts/scene/blender_reference_audit.py)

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

[Comparison method](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md#check-metric-sensitivity) · [Part-mask audit](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit)

We aim to improve this benchmarking procedure by drawing on [AgentReconArena](https://agentreconarena.github.io/paper/)'s approach to measuring the effects of models and harnesses separately.

- [ ] Compare harnesses while holding the model, reasoning effort, inputs, time budget, and evaluation views fixed. Record harness versions and differences in tool access and workflow.

## License

[MIT](LICENSE) covers the original code, documentation, and project-authored assets, including the Counter Blender sample. See the [asset and dependency notices](NOTICE.md) for third-party material used in comparisons.

## References

### Research and datasets

- [AHa-3D: 3D-Based Feedback and Refinement Loop for Agentic Real2Sim](https://arxiv.org/abs/2612.15487) · Xu, Bian and Gao, 2026. Inspired the use of suggested viewpoints and discrepancy overlays to guide part-level review.
- [Fitting Parameterized Three-Dimensional Models to Images](https://www.cs.ubc.ca/~lowe/papers/pami91/pamilatex.html) · Lowe, 1991. Contour-normal residuals and projection derivatives.
- [Embedded Deformation for Shape Manipulation](https://doi.org/10.1145/1276377.1276478) · Sumner, Schmid and Pauly, 2007. Inspired spatial control of deformation. This solver combines an affine transform with distance-weighted displacements.
- [Modeling and Rendering Architecture from Photographs: A Hybrid Geometry- and Image-Based Approach](https://www.pauldebevec.com/Research/debevec-csd-96-893.pdf) · Debevec, Taylor & Malik, 1996 (UCB/CSD-96-893, §§4.2–4.4). The guidance on checking a part’s pose and dimensions before refining individual edges draws on Façade’s use of shared shape parameters and projected edge errors. This workflow keeps verified cameras fixed during the fit and checks the result in separate views.
- [LSD: a Line Segment Detector](https://www.ipol.im/pub/art/2012/gjmr-lsd/) · Grompone von Gioi et al., 2012. [3D Line Mapping Revisited](https://openaccess.thecvf.com/content/CVPR2023/papers/Liu_3D_Line_Mapping_Revisited_CVPR_2023_paper.pdf) · Liu et al., 2023. The optional corner helper uses OpenCV’s LSD to detect line segments. LIMAP informed the multi-view consistency check. The helper matches junctions through a supplied plane and does not reconstruct a line map.
- [Large Steps in Inverse Rendering of Geometry](https://rgl.epfl.ch/publications/Nicolet2021Large) · Nicolet et al., 2021. [Shape from Silhouette Probability Maps](https://openaccess.thecvf.com/content_cvpr_2013/papers/Tabb_Shape_from_Silhouette_2013_CVPR_paper.pdf) · Tabb, 2013. Background on smooth deformation and the sensitivity of thin shapes to mask and camera errors.
- [Visual Hull](https://cgvg.polito.it/vhull.html) · Laurentini. [Regularised Marching Tetrahedra](https://doi.org/10.1016/S0097-8493(99)00076-X) · Treece et al., 1999. Background for the optional initial mesh from silhouettes and isosurface extraction.
- [Mip-NeRF 360](https://jonbarron.info/mipnerf360/) · Barron et al., CVPR 2022. Source photographs for the Counter example.
- [Structure-from-Motion Revisited](https://openaccess.thecvf.com/content_cvpr_2016/papers/Schonberger_Structure-From-Motion_Revisited_CVPR_2016_paper.pdf) · Schönberger and Frahm, CVPR 2016. Structure-from-motion and registered camera poses.
- [3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/) · Kerbl et al., SIGGRAPH 2023. A method and reference representation for checking layout and occlusion.
- [Image Quality Assessment: From Error Visibility to Structural Similarity](https://ece.uwaterloo.ca/~z70wang/publications/ssim.pdf) · Wang et al., IEEE TIP 2004. The structural similarity measure used in the render comparisons.
- [Let There Be Color! Large-Scale Texturing of 3D Reconstructions](https://download.mmag.hrz.tu-darmstadt.de/media/FB20/GCC/paper/Waechter-2014-LTB.pdf) · Waechter, Moehrle and Goesele, ECCV 2014. The paper behind the optional MVS-Texturing / texrecon tool.

### Workflow and tools

- [COLMAP model format](https://colmap.github.io/format.html) and [dense reconstruction](https://colmap.github.io/tutorial.html#dense-reconstruction) for cameras, tracks and depth evidence. [OpenMVS](https://github.com/cdcseacave/openMVS/wiki/Usage) and [MVS-Texturing / texrecon](https://github.com/nmoehrle/mvs-texturing) for optional dense reconstruction and view selection.
- [Segment Anything (SAM)](https://github.com/facebookresearch/segment-anything) · Meta AI’s optional segmentation model can generate masks from points or boxes on a photo. Check each mask against the photo before using it to compare silhouettes or fit contours. The skill does not bundle SAM.
- Blender Studio’s [modeling guide](https://studio.blender.org/tools/pipeline-overview/asset-creation/modeling), [shading guide](https://studio.blender.org/tools/pipeline-overview/asset-creation/shading) and [Tree Generator](https://studio.blender.org/training/geometry-nodes-from-scratch/example-tree-generator/) for editable modeling, materials and procedural vegetation. [Gaussian-splat Garden study](https://github.com/gokayfem/gaussian-splat-to-blender-nodes/blob/main/prompts/garden/README.md) for separating shrub and lawn construction. [OpenPBR](https://academysoftwarefoundation.github.io/OpenPBR/) for material conventions.
- [glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html), [Blender’s glTF exporter](https://docs.blender.org/manual/en/5.1/addons/import_export/scene_gltf2.html) and [Khronos’s KTX2 guide](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md) for asset interchange and texture delivery. [Three.js InstancedMesh](https://threejs.org/docs/pages/InstancedMesh.html) and [Unreal Engine’s Electric Dreams PCG example](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-in-electric-dreams) for instance placement and rendering.
