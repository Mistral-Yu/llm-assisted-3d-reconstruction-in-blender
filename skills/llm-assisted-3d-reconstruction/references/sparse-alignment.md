# Align photos without camera poses

Before recovery, [separate the capture groups](multiview-parts.md#choose-cameras-for-the-decision) when the evaluation requires independent views. Use the [COLMAP installation guide](colmap-install.md) if the command is unavailable.

1. **Choose an initial set.** When stable common features and useful parallax are present, attempt sparse SfM using COLMAP when available, or an equivalent local tool. Start with sharp views sharing textured, stationary features across the frame and at multiple depths. Select for both overlap and change of viewpoint. Account for moving foliage, people, reflections and repeated patterns when choosing tracks. Group compatible intrinsics by camera, lens and zoom. If the available views have little parallax or few shared stationary features, look for complementary images of the same configuration where useful. If these are still insufficient, [continue directly from the photographs](camera-registration.md#work-from-photographs-without-reliable-poses). Record what remains unregistered.
2. **Recover cameras.** Work from the photo set in a fresh reconstruction directory. For a small unordered set, the following CPU commands start a sparse reconstruction. They were checked with COLMAP 4.2.1 on Apple Silicon. CPU builds can still default to GPU flags, so set both options explicitly. If a different version rejects either flag, inspect the matching subcommand’s `-h` output. Run from the project directory containing `images/`. For a long ordered capture, consider sequential matching with enough overlap and loop closure. Inspect the registered image names in each reconstructed component; preserve the component's coordinate frame. Export the selected component as COLMAP text and pass each image with its calibration to the [Blender camera helper](camera-registration.md#prepare-a-view). Sparse SfM provides relative scale. Use a known distance or independent controls when real units matter. Camera recovery requires no dense mesh.

```sh
mkdir -p alignment/sparse
colmap feature_extractor --database_path alignment/photos.db --image_path images \
  --FeatureExtraction.use_gpu 0
colmap exhaustive_matcher --database_path alignment/photos.db \
  --FeatureMatching.use_gpu 0
colmap mapper --database_path alignment/photos.db --image_path images --output_path alignment/sparse
```

3. **Qualify each view before scoring.** Reserve check landmarks outside the pose and calibration fit. For example, triangulate manually marked stationary details from two well-separated registered views, then project them into a third and compare against independently marked pixels in that photo. With two views, use independent scene controls where available and record the limits of two-view evidence. Check the actual Blender projection after distortion treatment, orientation, resize and crop. Record the image ID, check count and spread, median and P95 pixel error at scoring resolution, plus any systematic drift. Set tolerance from marking precision and the smallest detail being judged. A low training residual or a tool's “registered” flag alone cannot establish eligibility.
4. **Decide what the solve supports.** [Assess the registered set by region](camera-registration.md#judge-registration-before-blockout). Freeze accepted cameras before fitting. When registration is partial, continue the remaining work from visual references.

[COLMAP sparse reconstruction tutorial](https://colmap.github.io/tutorial.html#structure-from-motion) · [COLMAP command-line guide](https://colmap.github.io/cli.html)
