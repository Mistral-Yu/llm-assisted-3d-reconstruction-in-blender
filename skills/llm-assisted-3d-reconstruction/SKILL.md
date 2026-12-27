---
name: llm-assisted-3d-reconstruction
description: Reconstruct editable Blender subjects and scenes from photographs for digital archives. Work from a few reference photos or from registered cameras and scans. Build editable geometry and relightable materials.
metadata:
  version: "26.1227.1"
---

# LLM-Assisted 3D Reconstruction in Blender for Digital Preservation

## Start or resume

Choose the next unfinished task below. Open only its stage guide. Follow links as needed. For a heading link, read from that heading to the next heading of equal or higher rank. Do not preload all stages or references. On resume or after context compaction, check the saved model against the [project handoff](references/research-context.md#start-and-resume) and reopen the relevant stage.

With a time limit, [plan backward from delivery](references/research-context.md#work-to-a-deadline). Aim for a checkable first version early and reassess priorities at milestones and on resume.

Use the [project layout](references/research-context.md#project-layout) for new production. On resume, use the project's documented paths.

1. [Research](references/stages/01-research.md) — scope, photographs, objects, lights and scale.
2. [Cameras](references/stages/02-cameras.md) — coverage, registration, scan quality and placement.
3. [Geometry](references/stages/03-geometry.md) — blockout, proportions, detail and contour checks.
4. [Appearance](references/stages/04-appearance.md) — UVs, materials, lighting and comparisons.
5. [Delivery](references/stages/05-delivery.md) — optional finishing, final verification and handoff.

## Throughout the project

- For new scenes and complex subjects, [initialize the research index and project instructions](references/research-context.md#start-and-resume) in the dedicated project. Reserve independent test views when suitable before fitting or SfM. Keep them sealed until the model is frozen. Score only verified views.
- Before building, copying or revising, [check evidence for affected IDs](references/research-context.md#before-each-edit). State what changes and how to check it. [Log each trial and update the handoff](references/research-context.md#after-each-trial), including rejected changes. Revisit the relevant stage when a check fails.
- Rebuild architecture as editable parts by default. Use scans for measurements, placement and surface detail. Limit direct mesh reuse to [qualified independent props](references/build-model.md#reduce-a-qualified-scan-mesh). Keep raw scans, point clouds and splats out of production renders and exports.
- Require [free-view inspection](references/build-model.md#inspect-the-assembly-from-free-views) of the assembled model during construction and on the reopened result.
- [Store generated intermediates losslessly](references/intermediate-cache.md) when useful. [Qualify a calculation for reuse](references/intermediate-cache.md#reuse-a-completed-calculation) by checking byte equality of all stage outputs across two independent runs under identical conditions.
- Use the [Blender CLI](references/platform-tools.md) in background mode by default. MCP is optional for a live session. Use the [script index](scripts/README.md) to find a command.
