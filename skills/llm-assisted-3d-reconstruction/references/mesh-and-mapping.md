# Shape and surface mapping in Blender

## Build and inspect the shape

Start with the profiles that distinguish the component in front, side and three-quarter views. Give a solid its observed depth. Place supports at their attachment points and inspect the assembly from an angle that exposes gaps. Use a section or the editable cage if a bevel, smooth shading or another part hides a joint. A free-camera view can reveal a floating support; a measured depth or a second photograph can establish the intended position.

Inspect the evaluated mesh where a seam, hole or shading break appears. For a part designed as a closed solid, select non-manifold edges in Mesh Edit Mode and inspect their incident faces. A boundary can indicate a missing face; an edge shared by more than two faces can indicate an interior face or joined shells. Check face orientation too. Open sheets, cloth edges and separate manufactured pieces can be intentional. Repair the specific defect and recheck the affected profile with modifiers enabled.

Keep the initial control mesh sparse. Add segments where a simpler trial visibly loses the silhouette, meaningful relief, a contact or opening at the intended viewing distance. Use local resolution at those features. Keep broad flat areas and constant sections simple.

On evaluated geometry, check suspect seams and contacts for coincident faces, unintended near-parallel double surfaces and intersecting rigid parts. Use a section or sampled rays when both faces are hard to see. Choose a tolerance that fits the scene scale and intended gaps or shell thickness. Remove redundant geometry after confirming it contributes no needed surface or join.

## Unwrap and verify the material

Follow the visible surface's material output back to its image or procedural texture. Identify the coordinate source, mapping transform and projection used on that face. For object or generated coordinates, inspect pattern direction and physical scale on the evaluated object. Create UVs when the chosen mapping requires them.

For image UVs, choose seams along physical joins or less visible faces. Project flat panels in their plane; a tube can unwrap along a longitudinal seam with separate end caps. Orient directional features against the reference and scale islands to the intended pattern size. Tiling surfaces may share space. Give unique baked marks their own texels and enough padding at the target resolution.

Preview a directional, numbered checker through the same coordinates as the final image. Compare spacing in both directions, flipped labels, and changes in density across adjacent faces. Inspect stretch on the UV layer the shader uses. Switch back to the production material and compare a recognizable feature across a face and around its edge in an oblique crop. A square checker can pass while wood grain runs across a rail or a label lands on its underside. Check that related color, roughness and relief features meet at the same location where the reference supports that correspondence.

## Model terrain and check contact

Trace stable ground features such as curb tops and bases, path edges or exposed rock across registered photos. Use a few editable mesh profiles to fit supported slopes, steps and changes of grade. Check a high view for the footprint and a grazing view for relief where available. With one photo, keep hidden elevations provisional.

Distinguish a change of surface from a change of height. A flush transition from gravel to soil can share a mesh with a material mask. Give a curb or bank its own profile where it changes the silhouette, occludes the ground behind it or shows parallax. At a lawn edge, locate exposed soil separately from the grass overhanging it. Compare the same boundary in the available views before refining grain or scattering blades.

After changing the grade, check nearby contact points on the evaluated ground mesh with foliage hidden. A section or vertical ray at a wheel, foot or trunk base can reveal a gap or unintended burial. Recheck the affected edge and contacts in the original views, preserving object positions already supported by other evidence.
