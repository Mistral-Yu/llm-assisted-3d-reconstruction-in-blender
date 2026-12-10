# Changelog

## Unreleased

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
