# Build and check the shape

README chapters 2, 4.

- Before blockout or detail, [check the affected items](../subject-register.md#work-through-one-item-at-a-time) and verify the support and camera evidence. Recheck the [light inventory](../lighting.md#survey-before-building) before scene blockout.
- For mixed-quality input, [inspect the photographs and untextured surface for the part](../scan-quality.md#inspect-scan-quality-before-using-it) and record what each region supports.
- Before modeling a clearly rectangular face, try an [initial guide from photo edges](../part-placement.md#start-a-rectangle-from-photos) when separate calibrated views support it.
- [Model architectural assemblies](../build-model.md#build-the-first-model) from the evidence. Only [qualified props](../build-model.md#reduce-a-qualified-scan-mesh) can retain scan geometry.
- Where local scan support is verified, optionally [place points, edges and faces](../mvs-reference.md#place-points-edges-and-faces) on the observed surfaces and [verify the change on separate photos](../mvs-reference.md#verify-a-placement).
- [Choose render quality for the decision](../comparison-loop.md#choose-render-quality).
- [Save, reopen and check the neutral blockout across views](../build-model.md#verify-the-blockout-across-views) and [inspect the assembly from free views](../build-model.md#inspect-the-assembly-from-free-views) before detailing.
- [Track full frames within this production](../comparison-loop.md#run-a-short-repair-loop) to recheck prior crops and find new errors after edits.
- At milestones, [look for overlooked objects before consulting the list and update it](../item-discovery.md).
- Then [survey eligible working views and inspect selected discrepancies](../multiview-parts.md#survey-during-production).
- Check gains and regressions by [part across views](../part-review.md#review-a-part-across-views).
- For persistent outline errors, [try a numerical contour fit](../contour-fitting.md#trial-from-a-working-audit) where checked views constrain the change.
- For subjects with many straight edges, prioritize a [joint fit](../contour-fitting.md#fit-related-edges-together) of related structural lines. If it fails, try independently supported [single edges](../contour-fitting.md#check-a-structural-edge) from the unchanged mesh.
- For shallow relief on a checked blockout, optionally [fit local multi-view depth or a repeated section](../local-relief.md).
- [Check suspected contacts](../build-model.md#check-static-support). Keep verified parts fixed during local repairs. Move an assembly only when multiple views support a shared pose error.
- For working mechanisms, [check the motion path](../build-model.md#check-moving-parts).
- If the shape check fails, [decide whether to repair the part or rebuild it](../build-model.md#choose-between-repair-and-rebuilding).
- Use the [shape and UV guide](../mesh-and-mapping.md) and the [background CLI](../platform-tools.md) for scene edits and checks.
- See the [topology options](../build-model.md#choose-topology-for-delivery).

For a shared offset across objects, [check scene placement](../scene-alignment.md) before changing individual parts. Move supported regions to [appearance](04-appearance.md).
