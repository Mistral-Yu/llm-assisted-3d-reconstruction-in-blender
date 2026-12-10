# Counterの調査ノート

制作中のLLMの観察報告と造形・材質の記録をもとに、判断が変わった箇所をまとめた。写真番号は [Mip-NeRF 360のCounterデータセット](https://jonbarron.info/mipnerf360/) に対応する。 [写真の利用条件](../../../../NOTICE.md#counter-example) · [Counter制作事例](../README.md)

- [シンクまわり](sink.md) — 水切りかごの下の副シンクと天板の開口
- [アイランド上の小物](island-objects.md) — パスタ袋、トレイ、浄水ポット、鍋つかみの構造と模様
- [照明と反射](lighting.md) — 窓、日照、光沢面を複数視点で見分けた記録
- [調整履歴](revisions.md) — 初回制作から追加改修までの判断と変更

## 参照資料

| Evidence or topic | Source and use |
| --- | --- |
| Photographs and camera reconstruction | [Mip-NeRF 360, Barron et al., CVPR 2022](https://jonbarron.info/mipnerf360/). Obtain the Counter capture from the authors’ dataset page. `DSCF5927` identifies the primary view; [the metrics file](../metrics.json) records the fitting and validation camera IDs. |
| Camera pose, world scale, and sparse tracks | [COLMAP output format](https://colmap.github.io/format.html). Used to interpret registration and separate reprojection checks from physical scale. |
| Mesh construction and material review | [Blender Studio modeling](https://studio.blender.org/tools/pipeline-overview/asset-creation/modeling), [Blender Studio shading](https://studio.blender.org/tools/pipeline-overview/asset-creation/shading), [Blender render passes](https://docs.blender.org/manual/en/latest/render/layers/passes.html). These describe the authored geometry and material-check workflow. |
| Fabricated parts | [Protolabs sheet-metal design guide](https://www.protolabs.com/resources/design-tips/7-ways-to-improve-sheet-metal-parts) and [injection-molding guide](https://www.protolabs.com/resources/design-tips/leveraging-low-volume-injection-molding). These provide construction context for bends, wall thickness and other plausible part details. |
| Transfer and delivery | [Blender glTF exporter](https://docs.blender.org/manual/en/5.1/addons/import_export/scene_gltf2.html), [glTF specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html), and [Khronos texture compression guide](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md). These establish the portable mesh and material conventions. |
