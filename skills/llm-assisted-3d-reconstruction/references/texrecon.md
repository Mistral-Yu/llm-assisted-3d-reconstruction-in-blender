# Optional texrecon view selection for a texture patch

Use this after the camera, geometry, UVs and authored PBR material are verified. Provide a reviewed local `texrecon` executable ([BSD-3-Clause upstream](https://github.com/nmoehrle/mvs-texturing)). Use Blender's background Python with NumPy and OpenImageIO. The helper gives texrecon a triangulated copy for projected-area view selection. It uses the face labels to choose a source view and checks the selected pixels against distinct masked fitting views. It retains the original `.blend` and its UVs.

Pass the absolute path to your local executable with `--texrecon` (typically `texrecon.exe` on Windows). The helper copies prepared photos when symbolic links are unavailable, so allow space for the fitting images in the output directory.

Use an existing non-overlapping 0–1 UV map for one target mesh. List genuine occluders in the saved scene, and supply a per-camera grayscale mask of the visible target surface (white is eligible). Exclude reflections, captured shadows and uncertain pixels when reviewing these masks. Use a prepared photo and camera per view. The default `--boundary-margin 2` insets the combined eligibility mask by two source pixels, including around foreground objects, holes and image edges. All four bilinear neighbors must pass. Use `--boundary-margin 0` for a comparable baseline, or adjust the inset for thin features and image resolution. Paths are relative to the manifest unless absolute.

```json
{
  "target": "Painted panel",
  "occluders": ["Foreground handle"],
  "views": [
    {"role": "fit", "camera": "front/camera.json", "mask": "front/panel-mask.png"},
    {"role": "fit", "camera": "side/camera.json", "mask": "side/panel-mask.png"}
  ]
}
```

Add `alignment` for the source-to-working similarity JSON if the saved scene uses that frame. Optional `linear_gain` per view contains three positive RGB multipliers from exposure/white-balance matching. Only `fit` views contribute. Select views that actually see the target since the helper keeps the fitting RGB images in memory. Start at the default patch size and increase it only when the captured detail warrants it. Change the default thresholds with `--min-view-angle` and `--max-color-difference` if warranted by the capture.

```sh
mkdir -p checks
blender -b --factory-startup --disable-autoexec asset.blend --python-exit-code 1 -P "$SKILL_DIR/scripts/appearance/blender_texrecon.py" -- \
  views.json checks/panel-patch --texrecon /path/to/texrecon --size 512 --threads 1 --selector-timeout 600
```

### Check the color transfer

- Put a well-exposed, representative fitting photo first. `--auto-balance` estimates relative RGB multipliers on visible, masked overlaps with this reference. It samples up to 2,048 shared surface positions and fits median log ratios in linear sRGB. It keeps a quarter of usable samples aside for a local improvement check. Sparse, flat, inconsistent or implausible matches keep their original gain. An explicit `linear_gain` wins, including on the reference. Inspect effective gains and skip reasons in `coverage.json`. Relative EV and white balance describe one color correction, not camera metadata or absolute albedo.
- After matching exposure, `--reject-outliers` may recover a conflict if at least three distinct directions form a tight majority among at least four. It uses their median only if outliers fit neutral additive light or a neutral scale change. A clipped correction blocks recovery. A masked, clipped or occluded selected view still leaves a hole. Check `recovered.png` (white where recovered, written only on recovery) for misregistration, repeated highlights and lost markings. Persistent shadows and reflections need reviewed masks or authored color.
- Omit both switches for the original strict comparison. The selected view must agree with a distinct view and any distinct contradiction leaves a gap. Compare runs in separate output folders. Inspect `conflicts.png` for unresolved disagreements when present. The example limits the external selector to 600 seconds. Omit `--selector-timeout` for no time limit.

Use the alpha of `patch.png` to preserve the authored texture wherever evidence is missing. Inspect seams, an unused view and a relighting render. Keep the intermediate files local since they can link to the original photos. The coverage report also records mask coverage, accepted and conflicting pixels and face-view choices.
