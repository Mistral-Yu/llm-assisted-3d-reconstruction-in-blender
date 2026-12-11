<h1 align="center">LLM-Assisted 3D Reconstruction in Blender for Digital Preservation</h1>

<p align="center">写真やスキャンをもとに、CodexとBlenderで実物や空間を再構築し、編集できる3D記録として残します。</p>

<p align="center"><a href="#制作事例">制作事例</a> · <a href="#はじめ方">はじめ方</a> · <a href="#工程別ガイド">ワークフロー</a> · <a href="#3d再構築ベンチマーク">ベンチマーク</a> · <a href="#引用参考資料">参考資料</a></p>

<p align="center"><a href="README.md">English</a> · <strong>日本語</strong> · <a href="README.zh-CN.md">简体中文</a></p>

<p align="center"><a href="CHANGELOG.md#022"><img src="docs/images/release-notes.png" alt="v0.2.2のリリースノート" width="122" height="20"></a> <a href="LICENSE"><img src="docs/images/mit-license.png" alt="MITライセンス" width="80" height="20"></a></p>

## プロジェクトの目的

3Dスキャンや再構成を使ったデジタルアーカイブは、あとから人が被写体を観察し直すための資料にもなります。視点を変えたり断面を見たりすると、写真を一枚ずつ見ていると見落としやすい接合部、部品同士の奥行き、摩耗、物陰の形状に気づけます。

このプロジェクトでは、CodexとBlenderで写真や利用可能な3D資料から編集できる形状と材質を作り、対応する視点の写真と照合します。3D復元を進めながら、LLMの支援を通じて、人が写真やスキャンを観察するときとは異なる気づきが得られる可能性を探ります。

## 制作事例

**Counter** は、[Mip-NeRF 360の登録写真](https://jonbarron.info/mipnerf360/)から、島・シンク・コンロ・出窓・ダイニングまでキッチン全体を再構築した事例です。 [制作結果と編集用Blenderサンプル](docs/examples/counter/README.md)

[![Counterのキッチンを異なる4方向から比較。左が元写真、右が最終Blenderレンダー](docs/examples/counter/counter-photo-final.jpg)](docs/examples/counter/counter-photo-final.jpg)

[材質・ワイヤーフレーム](docs/examples/counter/README.md#materials-and-wireframes) · [全景と断面](docs/examples/counter/README.md#room-overview) · [写真の出典](NOTICE.md#counter-example)

## できること

| 作業 | スキルの内容 |
| --- | --- |
| 複数の参照写真から再構築 | 角度の異なる資料を集め、空間と部品を複数視点で合わせます。必要に応じて登録カメラ、点群、MVS深度、3DGSを参照します。 |
| 編集できるアーカイブを制作 | 大まかな形状から作り、UVと材質を詰めます。保存したBlenderシーンで編集できることと、参照用の形状を外した状態でレンダリングできることを確認します。 |
| 写真と照合 | 登録写真とレンダーを複数視点で照合します。マスクがあれば部品の輪郭も確認できます。 |

## 被写体の調査と記録

スキルを使うと、エージェントは別角度の写真を探し、型番や仕様違いを調べ、関連する図面や説明書を確認します。制作中は、観察できたこと、寸法や材質の推定、その結果をモデルにどう反映したかを記録します。

`research/README.md` を索引にして、被写体・部品・エリアごとのノートをまとめます。根拠をたどれるよう、該当する写真や資料のページに直接リンクします。[調査ガイド](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md#gather-independent-evidence)

## はじめ方

角括弧内を埋め、ローカルファイルを扱えるCodexなどにプロンプトを貼り付けます。

Blenderはバックグラウンドで起動できるものを使います。Counterサンプルと補助ツールの確認環境はBlender 5.3です。単独で実行するPython補助ツールにはPython 3.10以降と[依存パッケージ](skills/llm-assisted-3d-reconstruction/requirements.txt)が必要です。カメラ姿勢の推定やCOLMAPデータ形式の変換にはCOLMAPを、任意の深度生成やテクスチャ仕上げには必要に応じてOpenMVSやtexreconを追加します。 macOS・Windowsでのコマンド実行は[環境別の手順](skills/llm-assisted-3d-reconstruction/references/platform-tools.md)。

### スキルを導入する

```text
次のGitHubリポジトリから llm-assisted-3d-reconstruction を導入して。
https://github.com/Mistral-Yu/llm-assisted-3d-reconstruction-in-blender
リポジトリ内の skills/llm-assisted-3d-reconstruction フォルダーを、
[このプロジェクト／ユーザー全体] で使えるスキル置き場に配置して。
スキルが認識され、Blenderをバックグラウンドで起動できるか確認して。
今回必要な依存だけ、分離されたプロジェクト環境に準備して。
導入先と確認結果を知らせて。
```

### シーンや物体を再構築する

```text
$llm-assisted-3d-reconstruction を使って、[被写体と制作範囲] を
編集できるBlenderシーンにして。資料は [写真の場所・添付]、
利用できる登録カメラ・図面・実測値は [資料の場所]。
別角度の写真、型番、メーカーの資料や図面をネットで探して。
調査結果、出典の直URL、寸法や材質の推定を research/ に記録して。
用途は [アーカイブ／UE5／Three.js]、保存先は [出力先]。
複数視点で形状を合わせ、最終検品では役立つ未使用の写真があれば使って。
.blend、代表のレンダーとワイヤーフレーム、UVの検品、
推定が残る箇所をまとめて。
```

## リポジトリの構成

- [スキルの入口](skills/llm-assisted-3d-reconstruction/SKILL.md)には、Codexなどが使う手順・資料・実行ツールがまとまっています。
- [Counter制作事例](docs/examples/counter/README.md)には、編集用サンプル・画像・計測結果があります。
- [テスト](tests/)には、配布するツールの動作確認がまとまっています。

## 工程別ガイド

```mermaid
flowchart TD
    photos["参照写真を集める"] --> chapter1["1. 資料とカメラをそろえる"]
    chapter1 --> chapter2["2. 配置と<br/>編集可能な形状を作る"]
    chapter2 --> chapter3["3. UV・材質・照明を整える"]
    chapter3 --> chapter4["4. レンダー比較と<br/>修正を回す"]
    chapter4 -->|確認済みの最良版を保存| chapter5["5. 再読込して納品"]
    chapter4 -->|1〜3章で修正・再照合| chapter4

    classDef chapter stroke-width:2px
    class chapter1,chapter2,chapter3,chapter4,chapter5 chapter
```

点群・深度・3DGSは、必要に応じて1章で参照します。4章で差が見つかったら、原因に応じて1〜3章の該当工程を修正し、再レンダーして照合します。

エージェントやレビュー担当者は、使う資料と検品の視点を選び、差の原因と修正の採否を判断します。条件が揃えば、ツールで再投影誤差、画像の類似度、輪郭の重なり、境界や深度の差を計測できます。

### 1. 資料とカメラをそろえる

```mermaid
flowchart TD
    chapter1["1. 資料とカメラをそろえる"] --> brief
    brief["対象範囲・成果物・確認基準を決める"]
    inventory["異なる角度の写真・接写を集める"]
    cameras{"利用できるカメラ情報は？"}
    import_cameras["写真と登録カメラを準備・取込"]
    align["疎なSfMでカメラ位置を推定"]
    gaps["根拠が不足する箇所を記録"]
    check{"位置合わせは合うか"}
    roles["造形前に制作・検品用の視点を分ける"]
    repair["内部パラメータ・切り抜き・座標を修正"]

    brief --> inventory
    inventory --> cameras
    cameras -->|登録済み| import_cameras
    cameras -->|重なりのある写真群| align
    align --> import_cameras
    import_cameras --> check
    check -->|一致| roles
    check -->|入力を確認| repair
    repair -->|入力条件や写真の組を見直す| cameras
    repair -->|登録できない| gaps
    gaps --> roles

    classDef chapter stroke-width:2px
    class chapter1 chapter
```

- 同じ対象・状態を写した有用な参考写真をできるだけ集めます。全景を押さえてから、見えない面や接地、材質の判断に必要な別角度・接写・図面・寸法を補います。実測寸法があればスケールの基準にします。
- 同じ写真の画像・マスク・内部パラメータ・切り抜き・Blenderカメラを組で管理します。対応点があれば再投影で確認します。撮影範囲に余裕があれば、制作に使う角度とは別に最終検品用の視点を確保します。
- 疎点群は位置合わせ、MVS深度は観測の確かな面、3DGSは配置と遮蔽の確認に使えます。透明物・反射面・動く葉は深度が欠けたり外れたりするため、写真と照合して採否を判断します。

[資料と実寸](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md) · [カメラ登録](skills/llm-assisted-3d-reconstruction/references/camera-registration.md) · [疎なカメラ推定](skills/llm-assisted-3d-reconstruction/references/sparse-alignment.md) · [MVS深度](skills/llm-assisted-3d-reconstruction/references/mvs-reference.md) · [3DGS参照](skills/llm-assisted-3d-reconstruction/references/splat-reference.md)

### 2. 配置と編集可能な形状を作る

```mermaid
flowchart TD
    chapter2["2. 配置と<br/>編集可能な形状を作る"] --> parts
    parts["部品・支持関係・根拠視点を整理"]
    layout["空間の外形・主要な比率を合わせる"]
    scan_ready{"この領域のスキャン表面は使えるか"}
    scan_surface["スキャン表面を軽量化して確認"]
    blockout["部品を作る・作り直す"]
    multiview["複数の視点で配置と形状を合わせる<br/>大きなシーンは領域ごとに確認"]
    shade["変更版を保存・再読込<br/>中立条件でレンダー"]
    inspect["輪郭・奥行き・接地を照合"]
    decision{"形状の根拠は十分か"}
    refine["問題のある形状を修正"]
    topology["納品用途に合うトポロジーを選ぶ"]

    parts --> layout
    layout --> scan_ready
    scan_ready -->|スキャン表面を使う| scan_surface
    scan_ready -->|作る・作り直す| blockout
    scan_surface --> multiview
    blockout --> multiview
    multiview --> shade
    shade --> inspect
    inspect --> decision
    decision -->|差を修正| refine
    refine --> shade
    decision -->|根拠が十分| topology

    classDef chapter stroke-width:2px
    class chapter2 chapter
```

- 領域ごとに、品質を確認できたスキャン表面を軽量化して使うか、根拠が不足する箇所を編集可能な形状として作ります。
- 部品ごとに見分ける特徴、隣の部品との関係、確認した視点を記録します。登録済みの複数視点で同じ箇所を観測できれば、3D位置の初期値に使えます。位置の推定には不確かさも残します。
- 比率、開口、厚み、接合部、接地を、違いが見える角度から確認します。マスクがあれば部品の可視輪郭を比較し、側面や断面から浮き・めり込み・支持関係を確認します。
- 編集用の制御メッシュやゲーム向けの三角形数など、用途に応じてトポロジーを選びます。次に検品する内容に対して形状の根拠が十分なら先へ進み、後の照合で構造の差が判明したら造形へ戻ります。
- 見え方が異なる複数の視点から、空間の外形と主要部品の輪郭・奥行き・接地を合わせます。大きなシーンでは全景を基準に、領域ごとに不足する角度や接写を補います。集めても判断できない箇所の奥行き・寸法・形状は未確認として記録します。
- 形状の違いを見分ける助けになるなら、戻せる小規模な材質・照明の試行を先に行い、見つかった仮説を造形に戻して確かめます。

[造形とトポロジー](skills/llm-assisted-3d-reconstruction/references/build-model.md) · [暫定の3D位置](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#record-provisional-3d-placements) · [部品別の検品](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#run-the-audit)

### 3. UV・材質・照明を整える

```mermaid
flowchart TD
    chapter3["3. UV・材質・照明を整える"] --> classify
    classify["部品ごとに材質の種類を推定"]
    uv["UVとテクスチャの縮尺を決定"]
    materials["ベースカラーと表面反応を作る"]
    lights["撮影時の照明を推定"]
    relight{"照明を変えても反応は妥当か"}
    finish["確認済みの自前材質を保持"]

    classify --> uv
    uv --> materials
    materials --> lights
    lights --> texture["複数の写真で確認できる模様や摩耗を描く"]
    texture --> relight
    relight -->|反応を確認| finish
    relight -->|反応を生む材質や照明を修正| materials

    classDef chapter stroke-width:2px
    class chapter3 chapter
```

- 形状・微細な凹凸・色・照明を分けて考えます。金属、非金属、透過する素材を部位ごとに見分け、写真のハイライトや輪郭から粗さや材質の反応を詰めます。
- 編集できる材質を土台にします。複数の制作写真で同じ表面を見比べ、露出を補正した画像や条件をそろえたレンダーを参考に、色むら・摩耗・木目などを手描きやノードで作ります。色、粗さ、凹凸は独立に調整できる形で残します。
- 自前の材質で4章の写真照合に進みます。写真投影を使う条件は、5章の任意の仕上げにまとめています。

[材質と照明](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md) · [UV展開](skills/llm-assisted-3d-reconstruction/references/mesh-and-mapping.md) · [複数視点からのテクスチャ制作](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#author-texture-details-from-multiple-views)

### 4. レンダー比較と修正を回す

```mermaid
flowchart TD
    chapter4["4. レンダー比較と<br/>修正を回す"] --> baseline
    baseline["比較条件と基準レンダーをそろえる"]
    compare["写真と目視で比較<br/>位置合わせ済みは計測も"]
    cause{"差の主な原因は？"}
    setup["1章<br/>カメラ・照合条件を見直す"]
    edit["形状なら2章<br/>UV・材質・照明なら3章"]
    rerender["同じ条件で候補版を<br/>再レンダー"]
    retest["基準版と比較<br/>確認できた改善を採用"]
    record["確認済みの最良版を5章へ"]

    baseline --> compare
    compare -->|達成・打ち切り| record
    compare -->|修正の根拠がある| cause
    cause --> setup
    setup --> baseline
    cause --> edit
    edit --> rerender
    rerender --> retest
    retest --> compare

    classDef chapter stroke-width:2px
    class chapter4 chapter
```

- 対象の差が最も見える角度を使い、判断が変わり得るなら別角度を追加します。大きなシーンでは部位や領域単位で撮影範囲を補います。最終検品用の写真は調整用から分けておきます。
- 登録写真とレンダーを複数視点で照合します。確認済みのマスクや信頼できる深度があれば、差がある部品の確認に使えます。
- 複数の輪郭が同じ向きにずれるならカメラと切り抜き、一部の輪郭が違うなら形状、輪郭が合って見え方が違うなら材質や照明を疑います。候補は同じ設定でレンダリングし、修正部位の周囲も確認します。
- 比較条件を変えたら、新しい条件で基準版も評価してから候補と比べます。カメラやレンダー設定を変えた場合は基準版も再レンダーし、マスクだけ変えた場合は再計測します。形状や見え方だけを変える場合は、元の比較条件を使います。次の修正は採用版から始め、終了時は残った差を記録します。
- 写真に裏付けのある部品や形状を損なう候補は、画像スコアが上がっても採用しません。基準に未達のまま終えた場合や、計測できなかった場合は、その結果を記録します。

[比較と修正](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md) · [複数視点の計測](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#run-the-audit) · [画像比較CLI](skills/llm-assisted-3d-reconstruction/scripts/compare_views.py)

### 5. 再読込して納品

```mermaid
flowchart TD
    chapter5["5. 再読込して納品"] --> detail
    detail{"写真で補える細部が残るか"}
    mvs["MVS深度・メッシュを確認<br/>必要なら参照テクスチャを生成"]
    project["必要な箇所をUVに部分投影・ベイク"]
    patch["別視点・再照明で照合<br/>整合する箇所だけ採用"]
    saved["編集用の.blendを保存"]
    reopen["再読込して依存ファイルを確認"]
    references["納品対象外の参照を除いたコピーを使う"]
    reproduce["合意した視点で再現<br/>確保した最終検品視点も確認"]
    dependencies["必要なら参照依存性を監査"]
    package["モデルとテクスチャをまとめる"]
    notes["出典・計測値・不確かさを記録"]

    detail -->|自前材質を保持| saved
    detail -->|根拠が十分| project
    mvs -.-> project
    project --> patch
    patch --> saved
    saved --> reopen
    reopen --> references
    references --> reproduce
    references -.-> dependencies
    dependencies -.-> ready
    reproduce --> ready{"参照を外して再現できるか"}
    ready -->|再現を確認| package
    ready -->|要修正| repair["依存を修正。必要に応じて2・3章へ"]
    repair --> saved
    package --> notes

    classDef chapter stroke-width:2px
    class chapter5 chapter
```

- 本番メッシュと材質を編集できることを確認します。スキャン・点群・3DGSを参照した場合は、参照を外しても評価後の形状やインスタンスに差が生じないかを確認できます。
- 代表視点の完成レンダーとワイヤーフレームを揃え、共有できる場合は元写真も添えます。細部は必要に応じて拡大し、参照可能な資料へのリンク、達成基準と計測値、推定の寸法や未確認の面、残った差を記録します。
- 形状・カメラ・UV・自前材質を確認してから、登録済みの制作写真を局所的に投影します。信頼できるMVS深度で見え方を検証したり、MVS由来のテクスチャから一部を取り出したりできます。一致する箇所だけ編集用UVに重ね、別視点と再照明で確認します。
- 最終検品用に取っておいた視点は採用版を固定してから使います。元のカメラやスキャンの推定にその写真が使われていた場合は、検品結果にその関係を記録します。

[任意の多視点投影](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#recover-detail-with-multi-view-projection) · [MVSからの部分テクスチャ転写](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#use-an-mvs-texture-reference) · [texrecon](skills/llm-assisted-3d-reconstruction/references/texrecon.md) · [納品前の確認](skills/llm-assisted-3d-reconstruction/references/delivery.md) · [参照依存性の監査CLI](skills/llm-assisted-3d-reconstruction/scripts/blender_reference_audit.py)

## 3D再構築ベンチマーク

モデルを比べるときは、ハーネス、課題一式、初期ファイル、指示、使用可能なツール、1課題あたりの制限時間、独立試行回数をそろえます。評価用の写真とマスクは制作前に確保し、各試行の保存結果を同じカメラ、解像度、レンダー設定で採点します。

見た目はSSIM、部品の見えている輪郭の重なりはシルエットIoUで測ります。シーン別・視点別の値と、完了した課題数、所要時間を記録します。失敗や時間切れも全試行の集計に含めます。

本プロジェクトの制作では主に GPT-6.2 Sol と GPT-6.2 Astra を使い、推論レベルは基本的に High でした。

```text
$llm-assisted-3d-reconstruction を使い、各モデルで [課題一覧] を
新規セッションから実施して。制限は1課題 [時間]、各課題 [回数] 試行。
[評価用写真・マスク] は制作中に参照せず、保存結果をSSIMと
シルエットIoUで評価して。全試行の完了状況、時間切れ、所要時間を記録して。
```

[比較指標の条件](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md#check-metric-sensitivity) · [部品マスクでの検品](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#run-the-audit)

モデルとハーネスの影響を個別に評価する [AgentReconArena](https://agentreconarena.github.io/paper/) の実験設計を参考に、ベンチマークの方法を改善していきたいと考えています。

- [ ] モデル、推論レベル、入力、制限時間、評価視点をそろえ、ハーネスによる違いを比較する。ハーネスのバージョンと、使えるツールや進め方の違いを記録する。

## ライセンス

本プロジェクトが制作したコード、文書、CounterのBlenderサンプルなどの素材は [MIT](LICENSE) です。比較画像に使った元写真などの条件は [出典・ライセンス注記](NOTICE.md) を参照してください。

## 引用・参考資料

### 論文とデータセット

- [AHa-3D: 3D-Based Feedback and Refinement Loop for Agentic Real2Sim](https://arxiv.org/abs/2612.15487) · Xu, Bian and Gao, 2026. 部品ごとの検品で候補視点を提案し、差分を重ねて確認する着想を得た研究。
- [Mip-NeRF 360](https://jonbarron.info/mipnerf360/) · Barron et al., CVPR 2022. Counterで使った元写真の配布元。
- [Structure-from-Motion Revisited](https://openaccess.thecvf.com/content_cvpr_2016/papers/Schonberger_Structure-From-Motion_Revisited_CVPR_2016_paper.pdf) · Schönberger and Frahm, CVPR 2016. SfMによるカメラ登録。
- [3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/) · Kerbl et al., SIGGRAPH 2023. 配置や遮蔽の確認に使う3DGSの手法。
- [Image Quality Assessment: From Error Visibility to Structural Similarity](https://ece.uwaterloo.ca/~z70wang/publications/ssim.pdf) · Wang et al., IEEE TIP 2004. レンダー比較で用いる構造的類似度の原論文。
- [Let There Be Color! Large-Scale Texturing of 3D Reconstructions](https://download.mmag.hrz.tu-darmstadt.de/media/FB20/GCC/paper/Waechter-2014-LTB.pdf) · Waechter, Moehrle and Goesele, ECCV 2014. 任意で使うMVS-Texturing / texreconの原論文。

### 制作手法とツール

- カメラ・観測点・深度は [COLMAPのモデル形式](https://colmap.github.io/format.html) と [密な再構成の手順](https://colmap.github.io/tutorial.html#dense-reconstruction)。任意のMVS処理やテクスチャの視点選択は [OpenMVS](https://github.com/cdcseacave/openMVS/wiki/Usage) と [MVS-Texturing / texrecon](https://github.com/nmoehrle/mvs-texturing)。
- 編集できる形状・材質・植生はBlender Studioの [モデリング](https://studio.blender.org/tools/pipeline-overview/asset-creation/modeling)、[シェーディング](https://studio.blender.org/tools/pipeline-overview/asset-creation/shading)、[Tree Generator](https://studio.blender.org/training/geometry-nodes-from-scratch/example-tree-generator/)。低木と芝を分ける設計は [3DGSからのGarden再構築例](https://github.com/gokayfem/gaussian-splat-to-blender-nodes/blob/main/prompts/garden/README.md)、材質の規約は [OpenPBR](https://academysoftwarefoundation.github.io/OpenPBR/)。
- アセットの移植とテクスチャ配布は [glTF 2.0仕様](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)、[BlenderのglTF書き出し](https://docs.blender.org/manual/en/5.1/addons/import_export/scene_gltf2.html)、[KhronosのKTX2ガイド](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md)。インスタンス配置と描画は [Three.js InstancedMesh](https://threejs.org/docs/pages/InstancedMesh.html) と [UE5 Electric DreamsのPCG実例](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-in-electric-dreams)。
