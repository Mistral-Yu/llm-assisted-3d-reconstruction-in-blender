# Fit lighting, materials and the final display response

Use this optional numerical step after checking geometry and camera registration. It needs a saved, editable Cycles scene. For scenes, first [account for physical sources and helper lights](lighting.md#build-and-verify-the-rig). Start with a plausible light rig and materials. Use the results as relative proposals. A photograph alone cannot separate absolute illumination, reflectance and camera response.

## Prepare the comparison

- Work with a static, opaque full frame in linear Rec.709/sRGB primaries and an sRGB display. Match camera crop, orientation and aspect. Keep a fixed native view transform for checking physical edits. Use a fresh background process with Blender's NumPy and OpenImageIO bindings. The [standalone tools](platform-tools.md) need NumPy, Pillow and SciPy.
- Select two or more distinct `fit` groups and at least one different `check` group. Keep good unused views as `test` if available. Group near-duplicates together. Without enough support, keep the authored scene and inspect it visually.
- In `task.json`, name existing Blender cameras, lights and materials. Paths are relative to that file. Only explicitly `verified` rows enter fitting. Supply a white-on-black `exclude` mask at photo resolution for motion, occlusion or uncertain correspondence. Use `ev` only for a [known relative exposure in stops](capture-exposure.md#read-the-exposure-settings) that has not already been applied.

```json
{
  "views": [
    {"id":"a", "camera":"Front", "photo":"a.jpg", "role":"fit", "registration":"verified"},
    {"id":"b", "camera":"Side", "photo":"b.jpg", "role":"fit", "registration":"verified"},
    {"id":"c", "camera":"Back", "photo":"c.jpg", "role":"check", "registration":"verified"},
    {"id":"d", "camera":"High", "photo":"d.jpg", "role":"test", "registration":"verified"}
  ],
  "lights": ["Fill"],
  "anchors": ["Plaster", "Stone"],
  "base_colors": ["Paint"],
  "roughness": ["Metal"]
}
```

Use one set of 8-bit sRGB photos with comparable development. The solver compares patches **within each frame**. It fits near-equal channel values and checks the ordering of clearly different ones. This assumes approximately monotone channel responses. Strong color mixing, local tone mapping, clipping, changing lights and registration errors can break that assumption. Mask affected areas or leave the parameter unchanged.

For calibrated input, substitute finite `H × W × 3` scene-linear `.npy` references at the render resolution. Match units, primaries, white balance and black level. Add `--linear` when fitting and previewing. This route fits robust log-RGB errors. Decoding a JPEG's sRGB transfer function cannot recover calibrated radiance.

## Change one physical cause at a time

Run the commands in a project directory. Set `A` to the installed skill's `scripts/appearance` directory. Use a new path for each output. Blender writes linear passes, a native display PNG and a manifest. Keep these working files private. Use the same settings on both sides of each check.

```sh
A="$SKILL_DIR/scripts/appearance"
blender -b scene.blend --python-exit-code 1 -P "$A/blender_appearance.py" -- render task.json base --groups
python "$A/fit_appearance.py" lights base light.json
```

1. **Lighting.** Vary only selected, positive, unshared static light powers. Keep a visible key light or environment fixed. Use stable diffuse anchor surfaces. The solver reuses the individual light contributions in a single render per view and checks their sum. Keep exposure and materials fixed. Check `adjustable_lights` and `reference_materials` before retrying. For a retry add `--previous light.json` and write a new report. A matching setup fingerprint flags repeated inputs. On hold, inspect `fit_luminance_fractions` when available. These are baseline rendered contributions on retained diffuse patches per fit group. The remainder includes unassigned light and sampling error. Shares alone cannot show whether powers can be estimated independently. For weak or inseparable lights, fix one and test the others again. For ordinary photos, stop after 12 steps. If convergence fails and the reason matters, repeat with `--diagnose-lights` and a fresh output path. This diagnostic runs up to 24 steps and never proposes edits. Inspect the last EV step or the fit and check flags. Check registration, clipped or reflective areas and anchor reflectance before changing the setup. Never apply held ratios, even in part.
2. **Base color.** After accepting or rejecting lighting, run `python "$A/fit_appearance.py" base_colors base paint.json` on current passes. Select opaque, diffuse Principled surfaces. With ordinary photographs, provide separate fixed `anchors` covering a range of brightnesses. The diffuse pass gives a first-order estimate. Re-render to check indirect bounce and reflections.
3. **Roughness.** Keep the lighting, metal classification and base color fixed. For unlinked Principled roughness, render a lower and higher value and compare highlight patterns. Isolate targets if they reflect into one another.

```sh
blender -b scene.blend --python-exit-code 1 -P "$A/blender_appearance.py" -- render task.json lower --roughness-step -0.1
blender -b scene.blend --python-exit-code 1 -P "$A/blender_appearance.py" -- render task.json higher --roughness-step 0.1
python "$A/fit_appearance.py" roughness base rough.json --trials lower higher
```

At **each** stage, stop that change on `hold`. Apply a `candidate` to a new copy and check its actual render before continuing. The example checks a lighting change.

```sh
blender -b scene.blend --python-exit-code 1 -P "$A/blender_appearance.py" -- apply light.json trial.blend
blender -b trial.blend --python-exit-code 1 -P "$A/blender_appearance.py" -- render task.json review --check-only --beauty
python "$A/fit_appearance.py" verify base review.json --against review --proposal light.json
```

When checking display images, review [ΔE<sub>OK</sub>](comparison-loop.md#read-perceptual-color-difference) alongside RGB error, log luminance and SSIM. The recheck requires mean color improvement for a light rig, display response or edited material, with per-view regression limits. A local edit allows the existing small full-frame tolerance. The physical fit and calibrated linear checks do not use this display metric.

Adopt a `supported` trial only after inspecting the checked regions, other views and a relight. Rebuild the baseline from the accepted scene before the next fit. Otherwise reuse the original passes. Omit `--groups` when no light fit is planned. Repeated fits can share `--cache private-cache` for resized photo copies. Increase `--samples` or `--percent` consistently if render noise or small parts affect the decision.

## Estimate tone mapping last

With geometry, lighting and materials fixed, you can first try a single display exposure offset in Blender while preserving its current view transform. Use this as an alternative to fitting a custom response. For developed sRGB photos, compare offsets from one beauty render per working view.

```sh
blender -b scene.blend --python-exit-code 1 -P "$A/blender_appearance.py" -- render task.json bracket --beauty --bracket-ev -0.2 0.2
python "$A/fit_appearance.py" exposure bracket exposure.json
```

Use at least two distinct groups each for `fit` and `check`. The fit split selects a common offset, and check groups can veto it. Both require mean SSIM gain above 0.001, improvement in a majority of groups, no mean ΔE_OK increase and at most 0.005 mean loss in contrast-edge F1 (2 px). These are screening thresholds. Examine per-view tradeoffs and highlights before changing exposure on a copy. Never apply a separate offset per test photo. Keep the native result alongside any alternative.

For a custom response, finish UV transfers first. Use [initial observations](capture-exposure.md#observe-the-working-photos) to choose what to test. Leave the curve unconstrained by visual guesses. Keep the original EXR and the native PNG. With comparable developed photographs, test one shared response on stable diffuse patches. Start with a gain. Add `--tone` to also try contrast and a monotone five-knot curve in log luminance, and `--white-balance` for relative red and blue gains when warranted. Compare native and adjusted images and scores on the separate `check` groups, including bright surfaces and fine detail. A closer histogram alone is insufficient. Keep the original display on `hold` or visible regressions. With calibrated linear input omit `--tone`.

```sh
python "$A/fit_appearance.py" response base display.json --tone --white-balance
blender -b scene.blend --python-exit-code 1 -P "$A/blender_appearance.py" -- render task.json reserved --test-only --beauty
python "$A/fit_appearance.py" preview reserved display-preview --response display.json
```

Use the last two commands only with reserved views. For a working preview use `base` instead of `reserved`. The preview starts from linear RGB, applies the known EV offset once, then the fitted response and sRGB encoding. **Do not stack this response on AgX or bake it into textures.** Changing the scene invalidates its response. Report native and adjusted scores separately. Record the outcome separately from the initial observations in `research/`, linking the accepted settings, view roles and any regressions to the [comparison notes](comparison-loop.md).
