# Reconstruct lighting from the photographs

Use this workflow when room lighting, an array of fixtures, a luminous object or a relightable scene is in scope. For a single subject under an unknown studio rig, a short account of the supported sources and the uncertainties can suffice. Keep a daylight-only study free of artificial fixture requirements.

## Survey before building

1. Sweep working photographs by room, ceiling bay and wall. Mark windows and skylights, sun and sky cues, installed and portable lights, displays, illuminated signs and evidence of off-camera sources. Record the capture state. Separate sequences when switches, blinds or daylight change. A white diffuser can be unlit. Check cast shadows, illuminated surfaces, highlights and clipping.
2. Count physical sources independently of the Blender scene. Match the same fixture across views using corners, seams, supports and neighboring objects. Exclude mirror images, glare, repeated views through glass and reflections in metal. Check both ends of each row and exceptions such as missing bays. Mark hidden extensions as hypotheses. Keep observed counts and inferred additions separate. Do not fill an entire grid from one spacing.
3. Assign one stable ID per physical instance and one subject ID per product variant. Share product evidence across identical units. Distinguish the housing, independently switched lamps or channels, and the Blender lights used to approximate them. Record which channels were visible or energized. Reconcile counts with a second sweep from another direction before sealing the [subject inventory](subject-register.md).
4. Locate a specific feature per source in native image coordinates. Trace the aperture ends, width and depth below the mounting plane where visible. Use registered rays and a verified plane, measured scan or triangulation. Reproject to a different view, inspect foreshortening and report uncertainty. Preserve image-only observations when depth is weak. For an unseen source, mark the receiving shadow or reflection as **indirect evidence**. Never assign that surface's XYZ to the source.

## Research each fixture family

Before blockout, check the photographed variant against manufacturer drawings, labels, date, mounting, lamp count, diffuser, louvre spacing, dimensions and alternatives. Seek the specification sheet and matching IES or LDT distribution. Record the exact model suffix, optics, source package, output setting, luminous flux (lm), correlated color temperature (K), beam pattern, dimensions, revision, URL and page or file reference. Distinguish nominal values from inferred operating conditions. Record search terms and failed matches. If research is unavailable, state the constraint and leave unsupported values open.

Check scale, units, orientation, normalization, output and the actual variant before using a profile. Inspect the resulting beam on a neutral receiver at known distances. Record any conversion and its assumptions. Keep a similar model provisional. Do not equate electrical input watts, lumens, a Blender power setting and camera brightness. Use the [exposure guidance](capture-exposure.md#requested-scene-linear-workflow) for requested absolute calibration. Ordinary photographs support relative estimates. Retain links and only permitted copies. Keep redistribution rights separate from permission to inspect a file.

## Maintain the lighting records

Link `research/lighting/` from `research/README.md`. With the [offline checker](subject-register.md#run-the-optional-offline-check), use this sequence from the project folder. Skip the first command if the unsealed register already exists. Preserve sealed versions when revising records.

```sh
python "$SKILL_DIR/scripts/research/check_research.py" --init research/register
python "$SKILL_DIR/scripts/research/check_research.py" --init-lighting research/lighting
# Fill the subject inventory including light_ids, then seal it once.
python "$SKILL_DIR/scripts/research/check_research.py" --seal
# Fill decisions, sources, marks, landmarks and lighting records in stages.
python "$SKILL_DIR/scripts/research/check_research.py" --next
python "$SKILL_DIR/scripts/research/check_research.py" --item ceiling-panel --stage detail
python "$SKILL_DIR/scripts/research/check_research.py" --stage rig --json
```

The subject `inventory.csv` field `light_ids` lists space-separated IDs such as `north-01 north-02`. Leave it blank for other subjects. Existing registers without that column still work. Add it in a reviewed copy before sealing to enable lighting checks. By default the lighting directory is beside the register. Override with `--lighting PATH` for a versioned copy. Initialization creates three UTF-8 CSVs and empty `references/` and `photometry/` folders. Keep product decisions and source IDs in the main register. Use a stable source URL or the register's permitted local reference path.

| Lighting table | Evidence |
| --- | --- |
| `specifications.csv` | One `object_id` per family. `kind` is `fixture`, `daylight`, `emissive` or `inferred`. Supply an independently observed `count` and `count_basis` with views or a plan. For fixtures use the product route, record `search` and `profile` (`matched`, `unverified` or `unavailable`), `distribution` and `basis` including uncertainty. A matched profile needs an identified variant and a supporting `source_id` listed in the decision. Leave unknown `flux_lm` or `cct_k` empty. Mark any estimate in the basis. Keep inferred sources separate. |
| `inventory.csv` | One row per `light_id`. Link a distinct `landmark_id` from the same subject to the existing `data/landmarks.csv` and `data/photo-points.csv` for XYZ, view, pixels and crop. Record `state` (`on`, `off`, `variable` or `uncertain`), `state_basis`, `orientation`, luminous `extent` and `confidence`. Describe any unsupported orientation, size or switch state explicitly. |
| `rig.csv` | One row per `light_id` at rig review. Record `mode` (`individual`, `group`, `fixed` or `off`), power `control` ID for individual or grouped adjustments, Blender `objects` including helpers and emissive meshes, `settings` with units, `basis` for the approximation and `validation` with checked view IDs, results and limitations. Flag failed trials in the decision as `revisit`. |

For example, two identical luminaires share one product row with count 2. Give them two instance IDs and two different landmark IDs. If one is off, preserve its geometry and turn off both emission and helpers. If each uses three area lights, the physical count remains two.

Blockout needs one working group per instance, detail and rig need two. The rig check extends detail across the register. Explicitly document single-view exceptions and leave unsupported records open. Do not use test views to close gaps. The checker compares declared IDs, records and counts. It cannot discover a fixture omitted from every record, identify a product, verify a profile or inspect the live Blender file.

## Build and verify the rig

- Rebuild housings and apertures at the supported locations. Orient each emitter and preserve independent controls where the evidence allows. Start with dominant sources, then account for each remaining instance. Inspect single-source renders for blocked emission, duplicated energy from glowing geometry and auxiliary lights, missing spill and unintended light leaks. Check the on/off state in reflections as well as on diffuse surfaces.
- Hold geometry, material, exposure and white balance fixed. Inspect direct and bounced contributions. When justified, [fit selected powers](appearance-fitting.md#change-one-physical-cause-at-a-time) against stable receiving patches in multiple working views. Keep a reference fixed. If sources cannot be separated, retain a fixed estimate or test a shared multiplier. The supplied solver fits individual eligible lights. A group label in the register does not tie parameters in Blender. Record any manual or custom grouping, bounds and fit results in `light-fit.json` or linked notes.
- Check other views with the same camera response. Compare wall gradients, shadow direction and softness, highlights, near-field falloff and surfaces away from the target. Report local regressions even when overall errors improve. Reopen the saved scene, compare live objects and settings to the inventory in both directions and test one circuit on a disposable copy. Capture results in `validation.md`. Revisit conflicts and distinguish verified sources, unresolved gaps and approximations at handoff.
