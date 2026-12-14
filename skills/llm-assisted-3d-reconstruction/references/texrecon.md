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
  views.json checks/panel-patch --texrecon /path/to/texrecon --size 512 --threads 1
```

The new output directory contains `patch.png` in the target UV, `coverage.json` with face-view choices, accepted and conflicting texel counts, and per-source mask coverage before and after the inset, and intermediate inputs, outputs and logs. Keep intermediate files in the working project since they can link to the original photographs. Re-run into a different output directory. Use alpha to composite the patch over the authored base color. Transparent texels are unverified and retain the authored texture. The selected face view must be eligible at the texel and agree with a second distinct view. A contradiction from any eligible distinct view leaves that texel transparent. When conflicts occur, `conflicts.png` marks them in white for review. Check registration, exposure, reflections and the source masks before retrying. A masked or occluded selected view can leave a gap even when other views see that texel. Inspect UV boundaries, an unused view, and a relighting render before using any portion in delivery. This helper checks color agreement and visibility. Recovering reflectance from shadows or reflections, and aligning mismatched details, remain separate material and geometry tasks.
