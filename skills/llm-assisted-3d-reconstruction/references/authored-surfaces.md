# Authored geometry and relightable materials

## Inspect the authored cage

Keep the camera, crop and occlusion consistent with the photo comparison. Identify the mesh behind each wire image. For a game asset inspect the exported triangles; for a subdivided film surface show the editable cage separately from any applied or evaluated result. Put the full part beside a close-up of a joint, bend or opening; use a second angle for depth. Label modifier-generated bevels, mirrors, arrays or subdivision as evaluated geometry when showing them. A face triangulation shader on a quad model draws extra diagonals. Image edges, silhouettes and a decimated display proxy cannot verify the actual cage.

The optional Blender helper renders the selected base edges with Freestyle in a disposable background process. It disables modifiers on the selected objects, uses opaque neutral surfaces for depth testing, and leaves the source file on disk intact. Use it on an asset-only scene with references excluded. For curves, generated assemblies, transparent layers or pose-changing modifiers, also show the source controls or evaluated result in the appropriate view. The base view can legitimately omit modifier-generated copies. If Freestyle reports degenerate triangles, inspect the affected views and check the base and evaluated meshes for zero-area or near-zero-area triangles before changing geometry. If the wire image is incomplete and the mesh inspection is sound, use an alternate cage or viewport wire view and label which topology it shows.

```sh
blender -b --factory-startup --disable-autoexec asset.blend --python-exit-code 1 -P "$SKILL_DIR/scripts/scene/blender_cage.py" -- cage.png --collection "Authored parts" --camera "Review"
```

Use a new PNG path. Use repeatable `--object` instead of `--collection` to focus on exact mesh names. If edges still merge at the intended display size, enlarge a genuine crop or frame that part more closely. If the control mesh itself consists of unstructured scan triangles, return to construction from profiles and meaningful loops. Choose density for the shape and editing task; meaningful modeled detail can require many edges.

## Author the base materials

Identify the material and the surface features visible in the references. Set the material class and its relevant channels before detailed texture work. Use flat values for uniform surfaces. Create patterns and markings with procedural nodes, painted or vector textures, and authored decals. Set UVs, texel scale and pattern direction as appropriate. Set base color, roughness, metalness, transmission and relief from evidence about the material. Verify the result under neutral light and [a changed light rig](#verify-lighting-response).

Set base-color textures to sRGB unless they use another known encoding. Set roughness, metalness, and normal maps to Non-Color. When assigning a shader color numerically from an sRGB sample, convert it once to the scene's linear working space. Image Texture nodes already apply their configured input conversion.

## Author texture details from multiple views

Compare the same surface locations across complementary fitting photos. Look for persistent grain, wear and markings. Changes with viewpoint or illumination help identify reflections and shadows. If exposure makes this ambiguous, compare normalized observations or a render with matched camera and lighting.

Recreate the supported detail with painted or procedural textures and authored decals. Put markings and pigment in base color, and keep supported wear or relief editable in roughness and bump. Check the material under changed light and from another view. Apply photo pixels only in the [optional projection step](#recover-detail-with-multi-view-projection).

### Check a texture sample before reuse

For a repeating crop, run `python "$SKILL_DIR/scripts/appearance/check_texture_patch.py" patch.png --tile repeat.png`. Inspect the 3×3 preview for foreign shapes or seams. Omit `--tile` for unique markings. Optional inputs share the exact pixel grid: `--mask target.png` (white target), `--depth depth.npy` (positive camera depth), and `--peer other.png` (another working view already aligned to the same surface). Use working photos only.

Review connected edges, off-target pixels, depth breaks and weak pattern agreement against the source. Genuine patterns can trigger warnings. A quiet report cannot prove visibility or cleanliness. Re-crop, mask or author the texture when in doubt.

## Recover detail with multi-view projection

Use projection late, after the geometry, registered cameras, UVs and authored material are verified. Reserve it for stable detail still worth recovering, such as unique wear or complex markings. Retain the authored material as a separate, usable baseline. Take source images from complementary registered fitting views and require overlapping usable observations of the specific surface. Keep reserved test views out of the texture sources.

1. Reproject each candidate sample into the same UV atlas. Filter by the reviewed part mask, front-facing visibility and a depth or ray occlusion test. Reject grazing or poorly resolved samples, motion, cast shadows, contact darkness, clipped highlights and reflections. Compare position and color in overlapping patches after compensating for exposure and white balance. If details still shift with viewpoint, check the surface geometry or registration before blending.
2. Prefer clear, well-resolved, near-normal samples that agree with other views. Blend only consistent overlaps and verify the seams. Leave unobserved or conflicting regions on the authored texture. With only one usable view of a region, use the photo as evidence for painting or drawing the detail.
3. Apply the cleaned patch only to the applicable channel, usually local base color or a decal. Keep capture lighting in the reference or diagnostic render. Verify the patch from a different registered angle and under changed lighting. If a shadow or highlight remains fixed on the surface, or the result shows spill, seams or ghosting, revise the patch or return to the authored material.

The optional [texrecon helper](texrecon.md) checks visibility in the authored UVs. For overlapping photos, try relative exposure and white-balance matching before rejecting isolated bright or dark observations. Inspect recovered areas against the strict result. Keep fixed shadows and reflections masked.

### Use an MVS texture reference

When MVS adds reliable depth or coverage, [verify the relevant region of its depth or mesh](scan-quality.md#inspect-scan-quality-before-using-it) in the same camera frame as the editable asset. Exclude weak or conflicting regions from texture transfer and depth-based occlusion checks. Use depth for visibility checks, or generate a textured reference mesh with the registered fitting photos and a multi-view texturing tool such as [MVS-Texturing](https://github.com/nmoehrle/mvs-texturing) or [COLMAP mesh texturing](https://colmap.github.io/tutorial.html#dense-reconstruction).

For a textured reference mesh, transfer a selected region of its atlas into the matching authored UV by baking or reprojection. Before blending a patch, check surface correspondence, depth separation, facing direction, occlusion, and agreement in the registered source photos. Preserve holes and mismatches as unverified texture areas. Compare the patch in a different registered view and under changed lighting. Record the source views, part, mask, coverage and retained material channels.

The bundled texrecon helper supports direct patch sampling from fitting photos onto the authored mesh. Transferring an existing MVS atlas uses the separate Blender bake or reprojection route. Both routes keep the production mesh, authored material and UVs editable.

## Estimate the capture lighting

Use available EXIF for [time and sunlight](capture-exposure.md#time-and-sunlight), [exposure settings](capture-exposure.md#read-the-exposure-settings) or [camera setup](capture-exposure.md#map-the-capture-to-blender). For ordinary photo matching, compare the supplied appearance with a render under the agreed display transform. Open the [scene-linear workflow](capture-exposure.md#requested-scene-linear-workflow) only when the user explicitly requests linear processing or photometric calibration. Use a measured light probe or capture notes if available. Otherwise [survey sources and research fixtures](lighting.md) when scene lighting is in scope. Start the lighting trial with one dominant source and ambient fill. With registered geometry, trace cast shadows from identifiable static objects onto their receiving surfaces. Their direction and length constrain the light direction; the penumbra at a known caster-to-receiver separation constrains apparent source size. Compare lit and shaded patches of the same matte material to estimate relative fill. Prefer unclipped patches and account for the image's tone response when comparing intensities.

- **Outdoor daylight.** Inspect the visible sky, shadows on exposed ground and the same material in shade. Consistent sharp shadows suggest direct sun plus sky fill. Broad, weak shadows in an open area suggest diffuse sky light. A subject under trees or an overhang may be in local shade on a clear day. If the subject is diffusely lit and neither the sky nor exposed ground is visible, record the local lighting and leave the weather open. If clouds pass during a sequence, group views by the shadow changes on a fixed surface after checking exposure.
- **Interiors.** Locate windows, doors and visible fixtures. Use shadow directions, reflected window shapes and the falloff across a wall or floor to identify which sources reach the subject. Start with the dominant opening or lamp and allow light to bounce from walls and ceiling. For mixed daylight and electric light, test each source separately, then together, with exposure and white balance fixed. Use repeatable shadows, highlights or local color changes to test secondary contributions. Preserve documented fixtures even when off or weak.

Keep the camera, geometry, material and display transform fixed for a trial. Vary one lighting parameter at a time, or [fit powers together](appearance-fitting.md#change-one-physical-cause-at-a-time) when their contributions are separable and a reference light remains fixed. Check the result on another static object or view. If several lighting setups fit equally well, retain the simplest and record the uncertainty. Report which settings were measured, fitted to a visible cue or chosen by eye. Exposure, reflectance and light intensity can compensate for one another in an ordinary photograph.

## Verify lighting response

Trace the active Material Output through mixes to the branch used by beauty. Record any photo-derived input and residual lighting uncertainty. A plausible Principled node on a disconnected or zero-weight branch does not test a material. With the camera, geometry, UVs, exposure and view transform fixed, move a dominant area light or rotate the environment far enough to move a shadow or highlight. Inspect that the painted pattern stays fixed on the object while shading responds to the light. A swap between two lighting rigs shows whether the material responds. To diagnose a mismatch in gloss, hold the shader and light size fixed while changing light direction, or hold the rig fixed while varying roughness. If a photographed highlight stays painted in place, repair the texture even when the shader also produces a moving highlight.

If a reflection differs mainly on one surface, compare its position and spread across views. Check the reflected environment and occluders before using global lighting to correct a local mismatch. Use a nearby matte surface as a control for diffuse light. Where glazing reveals an interior, represent the visible layers separately and compare views that emphasize the reflection or the transmitted scene.

For a pass comparison, identify base color as estimated or measured, and name the roughness/metallic source, including constants. For a multi-material asset, verify that each visible material contributes to the exported channel or mark its pixels as missing; an unwritten channel can look like a valid zero. Retain numeric scalar data and signed world-space XYZ normals separately from their display previews; label shading versus geometric normals. Compare the lit beauty with the source photo. Independent measured maps, when available, can test matching physical channels. A high photographic SSIM alone cannot establish authorship, topology or relightability.
