# Verify the archive

## Audit the parts and unseen views

For a complex assembly, track each part's distinguishing features, support, thickness, visible wear, evidence view, and unresolved assumptions. Inspect the connection in context. Return a structural discrepancy to modeling and a misplaced pattern to material mapping. A view with no corresponding photograph can reveal implausible construction; label its real-world accuracy as unknown.

## Verify the saved result

Repeat the [free-view inspection](build-model.md#inspect-the-assembly-from-free-views) on the reopened assembly. For interactive delivery, also traverse the same route in the target viewer with the final exported asset and production lighting. Check seams and contacts after simplification and compression. Report viewer checks separately from Blender checks. A close match between exports can preserve a defect present in both.

Follow the [research index](research-notes.md#organize-the-research) to the relevant part notes and sources. For fitted views, replay a representative projection from the saved [camera record](camera-registration.md#record-the-camera-fit) when possible. Report missing evidence or discrepancies. Include the index with the research handoff. For an [item register](subject-register.md), reconcile the reopened scene with the latest inventory. Report the count checked, unresolved decisions, missing observations and any exceptions, separately from identification confidence.

For a reconstructed lighting rig, [compare the reopened lights with the physical inventory](lighting.md#build-and-verify-the-rig). Report fixture counts separately from renderer lights, fitted groups and unverified sources.

For working mechanisms, repeat the [motion checks](build-model.md#check-moving-parts) on the reopened asset and any simplified or exported version. Exercise the actual clip or controls when available. Record the tested pairs, range, sampling, intended contacts and remaining limitations.

If the archive supports further study, optionally record observations from independent human and LLM reviews, separating supported findings from leads for verification. Use relative links for permitted files included in the package and shared URLs for originals the recipient can access. For a source that stays in the working project, keep its citation and record how access can be obtained. Check the package and source links from the recipient’s environment or an isolated copy without access to the working tree.

Reopen the delivered editable file from the isolated copy and reproduce the agreed views. If the package omits scan, point-cloud or splat references, compare the lit and textured renders from that package (or a disposable copy with the references removed) to the same views of the saved working scene. Check for changes in mapped detail, materials, shadows and lighting. Check packed images, linked libraries and external dependencies for permitted content and availability. Pair each lit render with an appropriate wire view: exported triangles for runtime, or the authored control edges for subdivision. Include source photos where sharing is allowed, and keep restricted photo comparisons in the working project. Use a close-up for small parts and label evaluated topology separately. For other views, identify what evidence supports them. Include relevant before/after measurements and unresolved differences. Report reopen and output checks separately from agreement with the source. If major parts lack supporting observations or remain contradicted, describe the result as a provisional blockout. Record the provenance of scan-derived and modeled regions where it affects interpretation. Stop when the agreed criteria are met, the work limit is reached, or the available evidence cannot distinguish the remaining hypotheses.

For a scene assembled with external scan, cloud or splat collections, also check whether removing those objects changes evaluated asset geometry. Open the saved blend in a disposable background process and name the production and reference collections explicitly. Repeat either flag to cover multiple collections. Use a new report filename for each run.

```sh
mkdir -p checks
blender -b --factory-startup --disable-autoexec asset.blend --python-exit-code 1 -P "$SKILL_DIR/scripts/scene/blender_reference_audit.py" -- \
  --asset 'Production' --reference 'Scan references' --out checks/reference-audit.json
```

The audit reports removed objects, changes in transforms, meshes and evaluated UV layers, and instance changes at the loaded frame and view layer. A changed or incomplete result exits nonzero. Inspect excluded or unevaluated asset objects, and repeat at needed poses or layers. Use the reopened render check to catch changes in shader evaluation, lighting and other dependencies outside this audit.

## Working and delivery formats

| Use | Default |
|---|---|
| Editable geometry and materials | Save the mesh, UVs and Geometry Nodes in a `.blend`. Use relative paths for working textures so revisions can share them. Package required dependencies with the archive. |
| Generated or baked PBR maps | Use 8-bit PNG for shared assets and keep the project's preferred lossless format while editing. Save base color and emissive as sRGB. Use linear data for normal, roughness, metallic, AO and masks. Keep alpha where needed. Verify the cutout, edge padding and mip behavior after import. |
| High-precision intermediate data | Use 16-bit PNG for a normalized height field when the workflow needs one. Use EXR for HDR or linear values outside the normalized range. |
| Review images | Use JPEG for quick visual previews. Use PNG for quantitative comparisons, masks and transparent outputs. |
| Cross-engine delivery | Start with GLB and PNG textures, and retain placement data when needed. Use KTX2 for the web build when the target loader is configured and the visual result passes inspection. |

PNG and TGA both support alpha and import into Unreal. Use PNG for the shared glTF output. TGA is suitable for working textures that are repeatedly decoded or for a specified tool or handoff. If loading is a bottleneck, compare PNG, raw TGA and RLE TGA with the same pixels. Measure file read through decoded pixels in the actual tool as well as file size. Raw TGA trades simpler decoding for more I/O. For Unreal playback, compare the imported texture's dimensions, mip levels, alpha and compression settings. Source file size describes storage. Runtime memory depends on the engine's texture format, resident mip levels and dimensions. [Unreal texture import](https://dev.epicgames.com/documentation/en-us/unreal-engine/textures-in-unreal-engine#importing-textures) · [glTF images](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#images) · [KTX2 guide](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md)

Start small and raise resolution where the nearest intended view shows a shortfall. Share textures across repeated instances. Omit unused channels and keep constant material values as parameters. Follow the [geometry and relief guidance](game-topology.md#choose-how-to-represent-relief) before generating a height map.

## Export procedural vegetation

Keep the Geometry Nodes graph and masks in the editable blend. Prepare each reusable mesh with its intended pivot, UVs and a portable PBR material. Bake procedural color, roughness or bump detail when it contributes to the result. For leaf cards, check alpha mask cutoff, backfaces and mip levels at the intended viewing distances. Share textures where practical. Use near-field geometry for details that affect silhouette or parallax. Simplify distant clumps while retaining crown and patch outlines.

Export one mesh per variant and reuse its evaluated placements. For large scatters, group placements by mesh, material and spatial cell where that improves culling. Reserve mesh realization for individual shapes that need a baked mesh and small fallback groups. Test a representative patch before exporting the full site. Blender's Geometry Nodes instance export is experimental. Check that the target importer retains instance count, position, rotation, scale and material. [Blender glTF export](https://docs.blender.org/manual/en/5.1/addons/import_export/scene_gltf2.html) · [Khronos instancing](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Vendor/EXT_mesh_gpu_instancing)

For object-backed scatter such as **Object Info (As Instance) → Instance on Points**, use the [optional export helper](../scripts/scene/blender_vegetation_export.py) after preparing mesh variants and materials. Repeat `--scatter` for multiple named objects in the active view layer. Pass a fresh output directory with an existing parent.

```sh
blender -b --factory-startup --disable-autoexec scene.blend --python-exit-code 1 \
  -P "$SKILL_DIR/scripts/scene/blender_vegetation_export.py" -- --scatter 'Grass scatter' --out exports/grass
```

The helper exports `prototypes.glb` and `placements.json` at the loaded frame. `mesh_node` names the corresponding GLB node. Each placement stores its scatter name and a column-major 4×4 matrix in right-handed glTF Y-up meters, using the blend's unit scale. Each prototype stores its UV layer names for inspection. Prepare named static mesh objects for curve-based variants or variants with modifiers or shape keys. The output contains evaluated object-backed instances. Export the ground and other authored meshes separately. Keep scan references out of the deliverable. Bake materials beforehand and reproduce any required per-instance shader attributes in the target. For a graph that mixes object instances and realized meshes, export the realized geometry separately and compare both outputs against the Blender view. The placement count describes the object-backed instances. The helper rejects singular, mirrored and sheared placement transforms.

For Three.js, turn each mesh and its matrices into an `InstancedMesh` or build a GLB with `EXT_mesh_gpu_instancing`. For UE5, import the prototype meshes and reuse the placements in ISM or PCG. Convert scale and axes exactly once when applying the placement data in Unreal's coordinate system. In both targets, check a known ground contact, a sideways-facing variant, leaf edges and shadows, then check stem and crown silhouettes from a second angle. [Three.js InstancedMesh](https://threejs.org/docs/pages/InstancedMesh.html) · [Unreal ISM](https://dev.epicgames.com/documentation/unreal-engine/instanced-static-mesh-component-in-unreal-engine) · [Epic PCG example](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-in-electric-dreams)
