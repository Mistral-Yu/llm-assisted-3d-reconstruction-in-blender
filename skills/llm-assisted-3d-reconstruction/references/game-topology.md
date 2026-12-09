# Game and real-time topology

Before modeling, use the requested triangle budget and its scope (per asset, scene or requested LOD). If unspecified, ask the user. If undecided, propose a budget from the target hardware, closest playable view and simultaneous instance count. When the user delegates the choice, state the working target. Set texture quality separately.

Start a bend with sections at its ends and changes of curvature. Add a segment where the silhouette facets, a specular edge breaks or deformation collapses at that distance. Dissolve a redundant ring on a trial copy and compare the result before repeating it along the part. Keep long straight runs sparse. Model edges and through-holes that affect the silhouette, parallax or visibility through the part at the closest playable distance.

Smooth shade rounded surfaces to interpolate normals across faces. Split normals at intentional hard edges. Use a small geometric bevel where the edge radius affects the outline. Smooth shading adds no faces and leaves the silhouette set by the existing vertices.

## Choose how to represent relief

Leave runtime displacement off by default and generate a height map only for a known use. Model relief that changes the silhouette, parallax, openings or contact at the closest intended view. Use tangent-space normals for shallow relief and roughness for finer changes in the reflected light. A height field is useful as a bake source when it represents believable relief. Inspect a grazing view under directional light to decide whether a detail needs mesh geometry.

The core glTF material has a normal slot and no displacement slot. When deeper relief must survive across engines, bake the justified geometric detail into the delivery mesh and check its triangle count. Use live displacement only for an offline render or a target-specific, tested effect where the camera can resolve the benefit. Verify the required subdivision, seams, shadows and contact in that target. [glTF materials](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#materials) · [Blender displacement](https://docs.blender.org/manual/en/latest/render/materials/components/displacement.html)

When requested or worth the bake for features such as shallow engravings or molded ridges, prepare a low-poly game mesh and a separate high-poly source. Reuse a matching film subdivision model if available. Align the surfaces, finalize the low mesh’s UVs, normals and triangulation, then bake the high surface to a tangent-space normal map for the low mesh. Export the low mesh and its maps for runtime; keep the high mesh as an authoring source.

## Review the export

Export a blockout to identify costly parts and adjust their allocation. Report total and per-part triangles from the final export, including moving parts and accessories. For repeated assets, record prototype triangle counts, instance counts and their expanded total separately. Where runtime performance matters, measure the rendered workload from representative cameras separately from the all-instance estimate. If a count exceeds the agreed budget for that scope, reduce and remeasure. Check silhouettes, openings and required interactions at the intended distance in the target runtime, or use a clean viewer for the checks it supports. Inspect the triangulated wire, silhouette, shading and baked normals from a grazing angle at the intended screen size. Check the triangulation used for baking against the export, particularly around holes and large planar faces. Label any runtime check still pending.
