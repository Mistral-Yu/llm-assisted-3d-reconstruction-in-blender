# Read the photographs and capture settings

## Observe the working photos

During the first visual review, use the working photos already open. Leave check and reserved views out. Compare the same surface in different framings when possible. Note apparent contrast, lost shadow or highlight detail, color casts and saturation where they affect reconstruction. Inspect a full-size crop before suggesting local HDR processing or sharpening. With a single photo, keep the cause provisional.

Record the view IDs and visible cues in the project’s `research/capture.md` or existing lighting note. Link it and any measurements from [`research/README.md`](evidence-and-cameras.md#organize-the-research). Separate observations and measurements from the agent’s hypotheses. Consider framing, light, reflections and surface color alongside camera processing. A wide range in a sunlit frame alone cannot justify stronger contrast, darker paint or brighter lights.

If useful, measure the displayed values of opaque 8-bit sRGB working photos. Choose one command. [Set the skill path](platform-tools.md) and run from the project root.

```sh
python "$SKILL_DIR/scripts/appearance/inspect_photos.py" --photos photos/front.jpg photos/side.jpg
python "$SKILL_DIR/scripts/appearance/inspect_photos.py" --task task.json
```

The first command also works without poses. The second uses only verified `fit` rows and their exclusion masks in the [appearance task](appearance-fitting.md#prepare-the-comparison). The helper samples up to 262,144 native pixels per photo, reports display luma (Y′), saturation and near-endpoint fractions, and writes `research/capture-measurements.md`. Use `--lang ja` or `--lang zh` for Japanese or Chinese and `--out` for a fresh path in `research/`. These descriptive statistics do not measure scene radiance. Use the notes only to suggest [optional tests after the scene is complete](appearance-fitting.md#estimate-tone-mapping-last).

## Check capture metadata

Read the original photo or its matched sidecar. Record missing fields and the provenance of overrides. A resized derivative can retain the pixels while losing its EXIF.

## Time and sunlight

Use DateTimeOriginal with its UTC offset (or verified local time zone and daylight-saving rule) and capture location to estimate solar azimuth and elevation. GPS date/time is UTC when present. Map the direction through the scene's known up and true north, then check a fixed object's shadow or a sun patch through a window. If north is unknown, elevation can still constrain the rig in a leveled scene. Treat the calculated sun as a candidate for direct light; cloud and obstructions determine whether it reaches the subject. [Solar position equations](https://gml.noaa.gov/grad/solcalc/solareqns.PDF)

Keep known exposure offsets separate from lighting and reflectance.

## Read the exposure settings

For f-number N, exposure time t in seconds and ISO S, compute EV100 = log2((N² / t) × 100 / S). Use the value to compare capture settings across views.

## Map the capture to Blender

- Preserve the verified projection. Use actual focal length in mm with the active sensor dimensions and crop; a 35 mm equivalent describes field of view. If SfM uses a virtual sensor, change sensor and lens together to preserve framing and recheck landmarks. Physical depth of field also needs scene scale, focus distance and the real entrance pupil (focal length divided by f-number).
- With native Cycles, set camera DOF f-stop when simulating defocus. For supported motion, shutter duration in frames = t × (fps / fps_base). Record ISO as capture metadata. These blur controls do not together implement photographic exposure.
- For a shared lighting rig, anchor one render exposure against a reference patch. To mimic different camera settings with comparable development, apply EV100_reference − EV100_view stops relative to that anchor. Apply this gain once in the comparison path. Blender's color-management Exposure affects the displayed result. If a physical-camera add-on already applies exposure, use its calibrated mapping once.

## Requested scene-linear workflow

Use this section only when the user explicitly requests scene-linear processing or photometric calibration. RAW, EXR, EXIF and development notes can also accompany an ordinary visual match.

For supplied scene-linear development, identify the working color space, black level, white balance, development gain and any exposure normalization already applied. Use unclipped samples above the noise floor. Compare render and photo in the same scene-linear space before the display transform. With consistent, unnormalized development and ISO response, relative signal scales approximately as t × S / N² for the same illuminated patch. Divide by that factor once when comparing scene brightness across captures. An ordinary JPEG may include a tone curve or local processing; decoding sRGB alone cannot recover that measurement. For scene-linear EXRs, check which gains were baked into each file. When deriving albedo from photo patches in this workflow, remove broad lighting variation only where the evidence supports it.

For an uncompensated reflected-light meter exposure, the implied metered luminance is approximately (K / 100) × 2^EV100 cd/m², with a stated meter constant (often K = 12.5). Manual exposure, compensation, flash or unknown metering weaken that inference. Use it as a starting range for the scene. A meter reading describes the metered subject; directional lighting still comes from the visible shadows, reflections and openings. [Exposure and luminance equations](https://google.github.io/filament/main/filament.html)

For an absolute scale, use a calibrated camera response or a patch of measured luminance under the capture lighting. A known diffuse reflectance alone supplies no absolute scale. If both luminance L and diffuse reflectance ρ are known, illuminance at that Lambertian patch is approximately πL/ρ lux. Fit the rig to that patch and verify a different fixed surface, holding exposure constant. Without an absolute reference, report relative illumination and the exposure assumptions.
