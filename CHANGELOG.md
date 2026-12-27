# Changelog

## 26.1227.1

- [Organize new projects](skills/llm-assisted-3d-reconstruction/references/research-context.md#project-layout) into editable checkpoints, trial runs, shared caches, and adopted deliverables. Keep documented paths when resuming existing projects.
- [Store generated intermediates losslessly](skills/llm-assisted-3d-reconstruction/references/intermediate-cache.md). Share identical chunks and restore the original file byte for byte.
- [Qualify a calculation for reuse](skills/llm-assisted-3d-reconstruction/references/intermediate-cache.md#reuse-a-completed-calculation) with two independent uncached runs under identical conditions. Require byte equality across the complete output set, including companion files. Apply the same rule to inspection renders and projections.
- Use date-based release numbers with the two-digit local release year, month and day as an integer, and an unpadded daily sequence starting at 1. This release is the first on December 27, 2026.

## 0.3.11

- [Rebuild architecture as editable assemblies](skills/llm-assisted-3d-reconstruction/references/build-model.md#build-the-first-model) using scans for layout, measurements and surface detail. Limit scan mesh reuse to verified independent props.
- Replace a faulty structural section through its joints. [Inspect assemblies in motion](skills/llm-assisted-3d-reconstruction/references/build-model.md#inspect-the-assembly-from-free-views) from new angles, then repeat on the reopened result and in the target viewer for interactive delivery.
- [Fit a rectangular guide before blockout](skills/llm-assisted-3d-reconstruction/references/part-placement.md#start-a-rectangle-from-photos) from approximate corner marks and straight edges in calibrated photos. Check the proposed face from another view before using it.

## 0.3.10

- [Track repairs across full-frame checks](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md#run-a-short-repair-loop) with `--track start` and `--track next`. Recheck the previous regions against the same photographs and flag new SSIM drops. A nearly unchanged repeat yields its suggestion slot for one check. Its measurements remain visible.
- [Investigate local differences](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md#narrow-the-cause) with `--diagnose`. Compare alignment, silhouettes and light contributions when matching evidence is available. Use [trial history](skills/llm-assisted-3d-reconstruction/references/research-context.md) to revisit earlier decisions under the same conditions.
- [Check how parts rest on a surface](skills/llm-assisted-3d-reconstruction/references/build-model.md#check-static-support). Inspect gaps, penetration and overhang, and check whether a local repair moved geometry outside the intended area.
- [Propose photo corners](skills/llm-assisted-3d-reconstruction/references/part-placement.md#propose-photo-corners) on a roughly positioned planar face using optional OpenCV. Verify each match across views before using it for 3D measurements.
- [Fit related straight edges together](skills/llm-assisted-3d-reconstruction/references/contour-fitting.md#fit-related-edges-together) across views when the construction supports a shared change in position, size or spacing.
- [Test a shared display exposure](skills/llm-assisted-3d-reconstruction/references/appearance-fitting.md#estimate-tone-mapping-last) with geometry, materials and lights fixed. Check the proposed offset on separate views before applying it.
- The guides now use the [Blender CLI](skills/llm-assisted-3d-reconstruction/references/platform-tools.md) by default and show when to alternate local checks with full-frame surveys. MCP remains optional.

**Upgrading from 0.3.9** — Render a fresh full-frame baseline before comparing repairs. Keep older reports for reference.

## 0.3.9

- On `main` after the tag, project both revisions in one Blender process, reuse unchanged bounds with `--assets` and account for projection time when scheduling checks.

- [Plan Blender inspections](skills/llm-assisted-3d-reconstruction/references/inspection-budget.md) from measured render times and the remaining work budget. Project the old and new bounds of edited objects to render local crops, rotate through working views and track outstanding full frames.
- [Recheck photo and render differences](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md) in the same windows after an edit. Detect changes in camera projection and key display settings, and retain completed draws when a comparison fails.
- [Place points, edges and faces](skills/llm-assisted-3d-reconstruction/references/mvs-reference.md) on verified surfaces, triangulate local scan patches and check [relief details](skills/llm-assisted-3d-reconstruction/references/local-relief.md) against independent evidence.
- [Balance overlapping photographs](skills/llm-assisted-3d-reconstruction/references/texrecon.md) before texture transfer with the optional `--auto-balance` flag.
- Validate camera roles before opening inspection photos. Add Blender regression tests for full frames, cropped renders and exposure changes.

## 0.3.8

- Find all 38 Python and Blender commands in eight [task folders](skills/llm-assisted-3d-reconstruction/scripts/README.md). The guides and generated project instructions use the new paths.
- **Upgrading from 0.3.7** — 30 commands have moved. Update saved paths such as `scripts/compare_views.py` to `scripts/inspection/compare_views.py`. File names, arguments and output formats are unchanged. For Python imports, put `scripts/` on the import path and include the task folder, as in `from inspection.compare_views import ssim_map`.
- Check command paths, imports and guide links in the standalone skill tests.

## 0.3.7

- Start or resume from the [stage guide](skills/llm-assisted-3d-reconstruction/SKILL.md) for the next task. Research, cameras, geometry, appearance and delivery now link to shorter guides that can be read independently.
- Find Python and Blender commands in the [script index](skills/llm-assisted-3d-reconstruction/scripts/README.md). The command paths stay the same. Four internal view planning and error analysis modules moved to `scripts/inspection/`.
- Choose overview cameras by [scene coverage](skills/llm-assisted-3d-reconstruction/references/view-coverage.md) and add complementary angles for depth. Check gaps when further views add little coverage.
- [Look for missed objects](skills/llm-assisted-3d-reconstruction/references/item-discovery.md) at milestones, verify sightings from other angles and reconcile the inventory with the reopened scene. The optional crop selector uses image processing. Segmentation is optional and the Apple Vision helper has been removed.
- Estimate rectangular faces from [measured corners](skills/llm-assisted-3d-reconstruction/references/part-placement.md), review contour changes per view and check [lighting fits](skills/llm-assisted-3d-reconstruction/references/appearance-fitting.md) for ambiguous light contributions.
- Add tests for guide navigation and command coverage in the standalone skill.

## 0.3.6

- [Plan complementary views](skills/llm-assisted-3d-reconstruction/references/view-coverage.md) from shared tracks, parallax and regional gaps. Use photo groups and subject records when camera poses are uncertain.
- Start with complementary overviews, extend from inspected photos with `--propagate` and focus on specific 3D landmarks with `--target`. Use adaptive zones to find gaps while maintaining one scene layout.
- Inspect boundaries between regions and distinguish photographed, inspected and scored areas. Keep missing evidence separate from missing geometry.
- Connect working render audits to the view inventory with `audit_parts.py --coverage`. Review missing mask overlap and optional matched position passes alongside existing image scores. Compare gains and regressions for individual parts across views.

## 0.3.5

- [Retrieve research by item ID](skills/llm-assisted-3d-reconstruction/references/research-context.md) before modeling, copying or revising a part. Review dimensions, variants, conflicting evidence, working photo crops and recent trials together.
- Initialize project instructions and progress notes while preserving existing files. Build a searchable index from the register and read live records when reviewing an item.
- Log decisions with the observations and sources used. Reject stale entries, incomplete acceptance evidence and conflicts with reserved capture groups.

**Post-tag update on `main`** (after `v0.3.5`)

- [Measure perceptual color difference](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md#read-perceptual-color-difference) with Oklab ΔE<sub>OK</sub> across views, grid cells, visible parts and 3D regions. Separate lightness and color shifts when choosing what to inspect.
- Check display color when reviewing lighting, material and tone adjustments. Retain RGB error as a secondary check and preserve calibrated scene-linear fitting.

## 0.3.4

- Organize inventories by object and part with stable IDs, numeric outlines and explicit spatial relationships. Check parent links before sealing and keep research priority separate from display order.

## 0.3.3

- Survey physical light sources before blockout. Research fixture variants, photometric files and operating states, then reconcile the reopened rig with the inventory.
- Extend the optional research checker with per-instance photo evidence, family counts, shared specifications and rig checks. Existing non-lighting registers remain compatible.

## 0.3.2

- Inventory objects and variants before blockout. Record product research, photo locations, dimensional evidence and unresolved alternatives for each item, including small props.
- Add an optional offline register checker for blockout and detail decisions. It distinguishes working views from reserved photographs and checks the evidence supplied for landmarks.
- Revisit incomplete or contradictory entries during inspection and report exceptions at handoff.

## 0.3.1

- Survey working views at milestones. Select complementary views for inspection using frame, region and part changes across matched renders.
- Optionally map RGB, SSIM and silhouette discrepancies to visible Blender surfaces. Report missing areas without a reliable surface separately.
- Run numerical contour trials from the working audit for eligible meshes. Reuse matching results, keep held-out views separate and leave scene edits to a separate review step.

## 0.3.0

- Add a workflow for sparse photos and unreliable camera registration. Separate moving subjects, near-duplicate views and visual-only references from measured evidence.
- Add camera checks, local silhouette fitting and optional visual hulls for registered masks. Recheck silhouettes after detailing or shading changes and refit only where multiple views support the change.
- Choose preview quality and contour mask resolution by the feature under review. Compare saved stages at matched settings and report which parts the test views cover.
- Record early visual observations and optional per-photo measurements in `research/`. Keep tone fitting optional and last, after surface transfers.
- Add optional numerical fits for light powers, diffuse base colors and roughness. Verify each trial in a new Blender file and keep the final display curve separate from scene data.
- Reuse Cycles light passes, optionally cache resized photos and re-render just the check cameras when verifying a change.
- Improve validity checks on camera tracks, landmarks and depth comparisons. Add checks for working mechanisms and tests for the numerical and Blender workflows.

## 0.2.3

- Import prepared camera bundles from RealityScan calibration CSV files and inspect mesh export sidecars for recorded units and transforms.
- Align the end-to-end and chapter workflow diagrams with the skill's camera, modeling, and verification steps.
- Add a work budget and checkpoint guidance to the three localized reconstruction prompts.
- Document the macOS Vision dependency and the licenses of the separate Python packages used for silhouette comparison.

## 0.2.2

- Prepare pinhole camera bundles and inspect sparse tracks without requiring SciPy. Report the dependency when lens rectification needs it.
- Report per-view and pairwise track coverage. Add provisional landmark triangulation for parts with sparse tracks.
- Suppress bytecode writes when Blender CLI helpers load sibling modules.
- Add an optional Blender helper that saves a copy in the working frame or the original scan frame. The direction is explicit, and ordinary reconstruction keeps the existing frame.
- Clarify point-cloud color handling and texture color spaces.
- Document the project’s model settings and the planned comparison of agent harnesses.

## 0.2.1

- Keep research citations in the README references, including the AHa-3D inspiration and the original texrecon paper.
- Align the skill's version metadata with the release version.
- Add a bounded support-plane fitting helper with outlier rejection. Document checkpointing under memory pressure and how to report provisional blockouts.

## 0.2.0

- Added support-plane checks before blockout and a part-review helper that suggests registered views and shows silhouette or depth discrepancies.
- Final checks can use suitable unused photographs where available. Unregistered photos can supplement visual review and are kept out of pixel measurements.
- Added a shared Blender workflow for COLMAP, RealityScan and Metashape cameras, with optional sparse point clouds and independent landmark checks.
- Added automated Blender helper checks on macOS and Windows, and updated the installation prompts with the public repository URL.

- Added a per-region choice between reducing qualified scan geometry and modeling unsupported areas. Included scan-derived production surfaces in part checks and clarified the reference-free render check for delivery.
- Fixed MVS depth checks at the camera near plane. Added evaluated UVs to the reference dependency audit and excluded contradictory texels from photo patches. The texture helper now reports conflicts and writes a conflict mask when needed.

- Clarified setup, the research handoff, and the stage for optional photo projection. Added the tested CPU COLMAP flags and the pinhole export steps for Blender track checks.
- Multiview audit writes a diagnostic JSON report and exits nonzero when no views can be scored. OpenMVS planning works before the output parent is created, and the 3DGS PLY inspector runs on Python 3.10.
- Clarified licensing of the project-authored Counter assets and corrected the UV and progression figures.

## 0.1.0

First release of **LLM-Assisted 3D Reconstruction in Blender for Digital Preservation**.

- **Codex skill.** Install and invoke `$llm-assisted-3d-reconstruction` for a five-stage workflow that produces editable Blender scenes from photographic evidence. Includes camera preparation, multi-view checks, and guides for topology, materials, UVs, and delivery.
- **Comparison tools.** Import registered cameras and measure render-to-photo SSIM and visible part silhouettes across fitting and reserved views. Optional references cover sparse points, MVS, 3D Gaussian splats, and multi-view texture transfer.
- **Counter example.** Includes an editable geometry sample, inspection renders, and measurements. The [asset and dependency notices](NOTICE.md) document provenance and distribution terms.
- **Getting started.** Copyable Codex prompts and workflow diagrams in English, Japanese, and Simplified Chinese. See the [quick start](README.md#quick-start).

Requires Blender and a Python environment for the helpers. Set up external reconstruction tools only for the paths you use.
