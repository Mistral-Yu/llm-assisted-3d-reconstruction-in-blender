# Counter kitchen reconstruction

[![Four matching camera views, source photographs on the left and the final Blender renders on the right](counter-photo-final.jpg)](counter-photo-final.jpg)

[Photo credits](../../../NOTICE.md#counter-example)

Open [the compact Blender scene](counter-geometry.blend) to inspect the final editable geometry and UVs. The inspection scene uses a neutral material and four survey cameras. [Full-room wireframe](counter-wire.jpg) · [UV checker](counter-uv.jpg) · [Results by camera](metrics.json)

## Reconstruction and evidence

[Production observations and design identifications (Japanese)](research/README.md)

The scene covers the island and its contents, the rear aisle, the sink and range, cabinets, the refrigerator, the bay window and the dining area. The camera set was prepared from 240 registered photographs. The island height of 0.90 m was assumed. Occluded details and the exterior beyond the windows are partly inferred.

- **Structure** The three-dimensional layout was fitted from complementary views. Floor height was refined with sparse tracks and checked against 102 withheld tracks. Cabinets, work surfaces and openings were kept as editable pieces.
- **Objects** Pots, translucent containers, packaging, food and leaves were separated by attachment and surface. The reveal of each major object was checked from another direction.
- **Appearance** Observed material and lighting were fitted from the designated fitting photographs. The full work used a locally authored UV atlas with registered photo patches on selected surfaces. The inspection file uses neutral shading to let reviewers inspect the geometry and UVs independently.

## Materials and wireframes

Five registered views compare the photograph, Cycles render, wireframe, albedo, metalness, and roughness.

[![Five viewpoints showing each photo, render, wireframe, and material passes](counter-material-views.jpg)](counter-material-views.jpg)

## Room overview

Three interior perspectives and an overhead section show how the island, work surfaces, and aisles fit together.

[![Three views of the complete reconstructed kitchen and an overhead section](counter-room-overview.jpg)](counter-room-overview.jpg)

## Modeling progression

The same camera view compares the source photograph with intermediate and finished renders from a recorded production run.

[![Reference photograph and three stages of reconstruction from the same camera](counter-progression.jpg)](counter-progression.jpg)

## Saved result

The final reconstruction was reopened in Blender, and the original GLB was checked in Blender and Three.js. This compact sample retains the editable geometry and UVs. [Measurement data](metrics.json) covers the original textured scene and records the comparisons across views and saved stages.

## Source index

The references below identify the materials collected for the reconstruction or consulted when evaluating its workflow.

| Evidence or topic | Source and use |
| --- | --- |
| Photographs and camera reconstruction | [Mip-NeRF 360, Barron et al., CVPR 2022](https://jonbarron.info/mipnerf360/). Obtain the Counter capture from the authors’ dataset page. `DSCF5927` identifies the primary view; [the metrics file](metrics.json) records the fitting and validation camera IDs. |
| Camera pose, world scale, and sparse tracks | [COLMAP output format](https://colmap.github.io/format.html). Used to interpret registration and separate reprojection checks from physical scale. |
| Mesh construction and material review | [Blender Studio modeling](https://studio.blender.org/tools/pipeline-overview/asset-creation/modeling), [Blender Studio shading](https://studio.blender.org/tools/pipeline-overview/asset-creation/shading), [Blender render passes](https://docs.blender.org/manual/en/latest/render/layers/passes.html). These describe the authored geometry and material-check workflow. |
| Fabricated parts | [Protolabs sheet-metal design guide](https://www.protolabs.com/resources/design-tips/7-ways-to-improve-sheet-metal-parts) and [injection-molding guide](https://www.protolabs.com/resources/design-tips/leveraging-low-volume-injection-molding). These provide construction context for bends, wall thickness and other plausible part details. |
| Transfer and delivery | [Blender glTF exporter](https://docs.blender.org/manual/en/5.1/addons/import_export/scene_gltf2.html), [glTF specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html), and [Khronos texture compression guide](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md). These establish the portable mesh and material conventions. |

This example includes the project-authored mesh, UVs, inspection views and selected numerical results. Obtain source photographs and camera data from the authors’ dataset page. [Asset and dependency notices](../../../NOTICE.md) · [Copyable prompts](../../../README.md)
