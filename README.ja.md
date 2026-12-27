<h1 align="center">LLM-Assisted 3D Reconstruction in Blender for Digital Preservation</h1>

<p align="center">写真やスキャンをもとに、CodexとBlenderで実物や空間を再構築し、編集できる3D記録として残します。</p>

<p align="center"><a href="#制作事例">制作事例</a> · <a href="#はじめ方">はじめ方</a> · <a href="#工程別ガイド">ワークフロー</a> · <a href="#3d再構築ベンチマーク">ベンチマーク</a> · <a href="#引用参考資料">参考資料</a></p>

<p align="center"><a href="README.md">English</a> · <strong>日本語</strong> · <a href="README.zh-CN.md">简体中文</a></p>

<p align="center"><a href="CHANGELOG.md#2612271"><img src="docs/images/release-notes.svg" alt="26.1227.1のリリースノート" width="165" height="20"></a> <a href="LICENSE"><img src="docs/images/mit-license.png" alt="MITライセンス" width="80" height="20"></a></p>

## プロジェクトの目的

3Dスキャンや再構成を使ったデジタルアーカイブは、あとから人が被写体を観察し直すための資料にもなります。視点を変えたり断面を見たりすると、写真を一枚ずつ見ていると見落としやすい接合部、部品同士の奥行き、摩耗、物陰の形状に気づけます。

このプロジェクトでは、CodexとBlenderで写真や利用可能な3D資料から編集できる形状と材質を作り、対応する視点の写真と照合します。3D復元を進めながら、LLMの支援を通じて、人が写真やスキャンを観察するときとは異なる気づきが得られる可能性を探ります。

## 制作事例

**[3D再構築のデモを見る](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=ja)**　ETH3D「Kicker」の写真と、Blender・Three.jsの描画を13の視点で比較できます。[撮影マップ](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=ja#view/6502/map)では全31地点の位置と向きを確認し、その場所から室内を見回せます。

[![左にETH3Dの写真 DSC_6502、右にBlender Cyclesのレンダーを並べた比較画面を開く](docs/images/kicker-demo-ja.jpg)](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=ja#view/6502/compare/photo,cg)

<sub>[スクリーンショットの出典](NOTICE.md#eth3d-kicker) · [ETH3D Kicker](https://www.eth3d.net/datasets) · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)</sub>

**Counter** は、[Mip-NeRF 360の登録写真](https://jonbarron.info/mipnerf360/)から、島・シンク・コンロ・出窓・ダイニングまでキッチン全体を再構築した事例です。 [制作結果と編集用Blenderサンプル](docs/examples/counter/README.md)

[![Counterのキッチンを異なる4方向から比較。左が元写真、右が最終Blenderレンダー](docs/examples/counter/counter-photo-final.jpg)](docs/examples/counter/counter-photo-final.jpg)

[材質・ワイヤーフレーム](docs/examples/counter/README.md#materials-and-wireframes) · [全景と断面](docs/examples/counter/README.md#room-overview) · [写真の出典](NOTICE.md#counter-example)

## できること

| 作業 | スキルの内容 |
| --- | --- |
| 複数の参照写真から再構築 | 角度の異なる資料を集め、空間と部品を複数視点で合わせます。必要に応じて登録カメラ、点群、MVS深度、3DGSを参照します。 |
| 編集できるアーカイブを制作 | 大まかな形状から作り、UVと材質を詰めます。保存したBlenderシーンで編集できることと、参照用の形状を外した状態でレンダリングできることを確認します。 |
| 写真と照合 | 登録写真とレンダーを複数視点で照合します。マスクがあれば部品の輪郭も確認できます。 |

> [!NOTE]
> このスキルは、資料に基づく3D再構築とその検証に重点を置いています。Blenderでのモデリング手法自体は汎用的なものです。
>
> 制作物の用途や公開先に応じて、必要なモデリング手法、トポロジー、テクスチャ仕様などを定めた独自のスキルや制作ガイドラインを併用することを推奨します。

## 被写体の調査と記録

仮組みの前に、小物や仕様違いも含めて[物品を一覧にします](skills/llm-assisted-3d-reconstruction/references/subject-register.md)。一つずつ型番候補、寸法の根拠、写真上の位置を調べます。仮組みと詳細造形の前に、付属のツールで記録の抜けを確認できます。製品の特定には写真と資料の照合が必要です。大きな物品から順に、各物品の下に部品を並べます。表示番号と固有IDを分け、順序が変わっても写真や計測記録をたどれるようにします。

造形や修正に入る前に、[物品IDから調査結果を開きます](skills/llm-assisted-3d-reconstruction/references/research-context.md)。作業用写真、寸法、別の型番候補、過去の試行を確認します。専用プロジェクトの初期化時に既存の指示ファイルがなければ、ツールが `AGENTS.md` を作ります。調査索引 `research/index.json` の生成と、変更を採用・棄却・保留した理由の記録にも使えます。

[室内などの照明](skills/llm-assisted-3d-reconstruction/references/lighting.md)は、仮組み前に写真を横断して器具の数を確かめ、型番と配光資料（IES・LDT）を調べます。同型の器具は仕様を共有し、位置と点灯状態を1台ずつ記録します。保存後に台帳と光源設定を照合します。

スキルを使うと、エージェントは別角度の写真を探し、型番や仕様違いを調べ、関連する図面や説明書を確認します。制作中は、観察できたこと、寸法や材質の推定、その結果をモデルにどう反映したかを記録します。

`research/README.md` を索引にして、被写体・部品・エリアごとのノートをまとめます。根拠をたどれるよう、該当する写真や資料のページに直接リンクします。[調査ガイド](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md#gather-independent-evidence)

## はじめ方

角括弧内を埋め、ローカルファイルを扱えるCodexなどにプロンプトを貼り付けます。

標準ではBlenderのCLIを使い、バックグラウンドで制作・検証します。開いているシーンを直接操作したい場合は、任意でBlender MCPを使えます。Counterサンプルと補助ツールの確認環境はBlender 5.3です。単独で実行するPython補助ツールにはPython 3.10以降と[依存パッケージ](skills/llm-assisted-3d-reconstruction/requirements.txt)が必要です。カメラ姿勢の推定やCOLMAPデータ形式の変換にはCOLMAPを、任意の深度生成やテクスチャ仕上げには必要に応じてOpenMVSやtexreconを追加します。 macOS・Windowsでのコマンド実行は[環境別の手順](skills/llm-assisted-3d-reconstruction/references/platform-tools.md)。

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
作業時間は [制限時間]。写真との照合・修正を繰り返し、
検品で最も写真に近かった版を残して。
```

作業時間に余裕があると、モデル制作・レンダー・写真との照合を繰り返し、写真への一致を詰められます。改善幅は資料の視点や残っているズレによって変わります。続けて作業を頼む場合は、検品済みの最良版を指定し、次に詰めたい部位や視点を伝えてください。

## リポジトリの構成

- [スキルの入口](skills/llm-assisted-3d-reconstruction/SKILL.md)には、Codexなどが使う手順・資料・実行ツールがまとまっています。
- [スクリプト一覧](skills/llm-assisted-3d-reconstruction/scripts/README.md)で、目的に合うPython・Blenderのコマンドを探せます。
- [Counter制作事例](docs/examples/counter/README.md)には、編集用サンプル・画像・計測結果があります。
- [テスト](tests/)には、配布するツールの動作確認がまとまっています。

## 工程別ガイド

```mermaid
flowchart TD
    chapter1["1. 資料とカメラをそろえる"]
    chapter2["2. 配置と<br/>編集可能な形状を作る"]
    chapter3["3. UV・材質・照明を整える"]
    chapter4["4. 全景を巡回し、修正箇所を再確認"]
    chapter5["5. 再読込して納品"]
    cause{"どこを見直すか"}

    chapter1 --> calibrated["検証できたカメラを使う"]
    chapter1 --> photos["SfMが使えない写真は<br/>比率や接地を目視で確認"]
    calibrated --> coverage["未確認の場所を補う視点を選び<br/>対象が写っているか確かめる"]
    photos --> coverage
    coverage --> chapter2
    chapter2 --> blockCheck["4章の方法で仮組みを検品"] --> chapter3
    chapter3 --> chapter4
    chapter4 -->|確認済みの最良版へ| chapter5
    chapter4 -->|修正の根拠がある| cause
    cause -->|資料・カメラ| chapter1
    cause -->|形状・配置| chapter2
    cause -->|材質・照明| chapter3

    classDef chapter stroke-width:2px
    class chapter1,chapter2,chapter3,chapter4,chapter5 chapter
```

未完了の工程から始めます。点群・深度・3DGSは、必要に応じて1章で参照します。4章で差が見つかったら、原因に応じて1〜3章の該当工程を修正し、再レンダーして照合します。

**AIと画像処理の役割**

- **画像認識に対応したLLM** が写真から物品を見分け、別の角度で確かめて台帳を更新します。エージェントやレビュー担当者が差の原因を調べ、どの修正を採用するか判断します。
- 工程の節目には、**画像処理と数値計算** で輪郭や色の差、画像の類似度（SSIM）を手掛かりに[見落としを探す範囲](skills/llm-assisted-3d-reconstruction/references/item-discovery.md)を選びます。カメラやマスクが揃えば、再投影誤差の計測、3D上でのずれの特定、輪郭の補正もできます。これらの計算に学習済みモデルは不要です。
- **部品ごとの輪郭照合** には、手作業または任意のセグメンテーションツールで作った[マスク](skills/llm-assisted-3d-reconstruction/references/part-placement.md#carry-the-photo-inventory-into-blender)を使えます。元写真に重ねて境界と隠れ方を確認します。セグメンテーション用のAIモデルは同梱していません。

### 1. 資料とカメラをそろえる

```mermaid
flowchart TD
    chapter1["1. 資料とカメラをそろえる"]
    inventory["写真・図面・寸法を集める"]
    scope["復元する対象と状態を決める<br/>一時的な遮蔽物を見分ける"]
    roles["撮影条件と用途で整理<br/>適した検品視点があれば確保"]
    route{"この領域で使える資料は？"}
    sparse["COLMAP等でSfMを実行<br/>カメラ姿勢・疎点群を推定"]
    pair["写真とカメラを対応付け<br/>切り抜き・レンズ・座標を確認"]
    assess{"目印と再投影は<br/>必要な精度で合うか"}
    fix["原因に応じて入力を修正<br/>または写真を選び直す"]
    visual["写真が数枚でも比率・重なり・<br/>接地関係を読み取る"]
    manual["目印からカメラを合わせ<br/>別の目印で照合"]
    verified["検証できた視点と<br/>裏付けのある形状を使う"]
    approximate["目視で照合<br/>見えない奥行きは暫定とする"]
    nextStep["2. 各視点に共通する形状を仮組み"]

    chapter1 --> timePlan["納品と検証の時間を確保<br/>未完了の工程から始める"] --> inventory --> scope --> roles
    roles --> register["制作写真で物品と光源を記録<br/>根拠と未確認箇所を残す"] --> route
    route -->|カメラ情報あり| pair
    route -->|重なりと視差あり| sparse
    route -->|対応点や視差が不足| visual
    sparse -->|姿勢を推定できた| pair
    sparse -->|位置を推定できない| visual
    pair --> assess
    assess -->|合う領域| verified
    assess -->|修正できる原因あり| fix
    fix -->|条件を更新| route
    assess -->|未解決の領域| visual
    visual -->|目印や寸法が十分| manual
    visual -->|位置合わせが困難| approximate
    manual -->|整合| verified
    manual -->|不確か| approximate
    verified --> tracks["対応点があれば<br/>観測範囲と視差を確認"]
    approximate --> catalog["写っている物と方向を整理"]
    tracks --> choose["制作写真から全景と<br/>不足部分の視点を選ぶ"]
    catalog --> choose
    choose --> visible{"確認したい部位が<br/>隠れずに写っているか"}
    visible -->|見える| nextStep
    visible -->|別角度を探せる| choose
    visible -->|他の資料も不足| provisional["資料が足りない箇所は暫定"] --> nextStep

    classDef chapter stroke-width:2px
    class chapter1 chapter
```

[制作視点を選び、観測範囲を確認する](skills/llm-assisted-3d-reconstruction/references/view-coverage.md) · 対応点から観測の偏りを探し、点の少ない場所は写真で確認します。少数の全景写真で全体を押さえ、共通の目印をたどって一つの配置を広げます。観測率は写真で確認できる区画の割合です。2視点の観測率には、同じ特徴点を十分な視差で捉えた区画だけを含めます。どちらもモデルの完成度を示す値ではありません。

- 数枚の写真しかなく、重なりや視差が乏しい場合は、[カメラを推定せずに制作を進められます](skills/llm-assisted-3d-reconstruction/references/camera-registration.md#work-from-photographs-without-reliable-poses)。比率や接地を手掛かりにし、SfMが一部だけ成功した場合は領域ごとに使える視点を判断します。
- [何を復元するか](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md#decide-what-to-reconstruct)を先に決めます。静的な記録では通行人や通過車両は原則省き、被写体の可動部は写真で確認できる状態を選びます。
- 同じ対象・状態を写した有用な参考写真をできるだけ集めます。全景を押さえてから、見えない面や接地、材質の判断に必要な別角度・接写・図面・寸法を補います。実測寸法があればスケールの基準にします。
- 同じ写真の画像・マスク・内部パラメータ・切り抜き・Blenderカメラを組で管理します。対応点や目印があれば再投影で確認し、登録を検証できない写真は目視資料にします。撮影範囲に余裕があれば、制作に使う角度とは別に最終検品用の視点を確保します。
- 疎点群は位置合わせ、MVS深度は観測の確かな面、3DGSは配置と遮蔽の確認に使えます。3D資料で配置を決めるときは、支持面を離れた登録視点から照合してから使います。透明物・反射面・動く葉は深度が欠けたり外れたりするため、写真と照合して採否を判断します。

[資料と実寸](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md) · [カメラ登録](skills/llm-assisted-3d-reconstruction/references/camera-registration.md) · [疎なカメラ推定](skills/llm-assisted-3d-reconstruction/references/sparse-alignment.md) · [MVS深度](skills/llm-assisted-3d-reconstruction/references/mvs-reference.md) · [3DGS参照](skills/llm-assisted-3d-reconstruction/references/splat-reference.md)

### 2. 配置と編集可能な形状を作る

```mermaid
flowchart TD
    chapter2["2. 配置と<br/>編集可能な形状を作る"]
    parts["部品と支持関係を整理<br/>3D資料で配置を決める場合は支持面を照合"]
    layout["空間の外形・主要な比率を合わせる"]
    scan{"スキャン採用条件を満たす独立したプロップか"}
    reduce["軽量化し、元の表面と照合"]
    model["部品を作る・作り直す"]
    fit["異なる視点から配置と形状を合わせる<br/>必要に応じて領域ごとに視点を補う"]
    inspect["保存・再読込<br/>参照を隠し、中立表示で形状を照合"]
    ready{"次の判断に必要な形状と接地を<br/>確認できたか"}
    alignment{"ずれの原因は？"}
    review_camera["1章でカメラ・位置合わせを見直す"]
    repair["該当部品を修復または再構築"]
    gaps["有効な別視点や寸法資料を探す<br/>根拠のない箇所は暫定と記録"]
    topology["納品用途に合うトポロジーを選ぶ"]

    chapter2 --> parts
    parts --> layout
    layout --> scan
    scan -->|はい| reduce
    scan -->|建築など、それ以外| model
    reduce --> fit
    model --> fit
    fit --> placement["必要なら検証済みのスキャン面に<br/>頂点・辺・面を合わせる"]
    placement --> seam["隣接領域にまたがる部位を<br/>同じ写真で照合"] --> inspect
    inspect --> contact["必要な箇所で接地・隙間を計測"] --> survey["中立表示で全景を確認<br/>見落とした物品を台帳に追加"] --> ready
    ready -->|根拠と形状にずれ| alignment
    alignment -->|位置合わせに修正が必要| review_camera
    alignment -->|遠近関係が不明| gaps
    review_camera --> inspect
    alignment -->|形状にずれがある| repair
    repair --> fit
    ready -->|資料が不足| gaps
    gaps -->|別資料で判断できた| fit
    gaps -->|確認できた範囲で進む| topology
    ready -->|次の判断に十分| topology

    classDef chapter stroke-width:2px
    class chapter2 chapter
```

- 建築は原則として編集可能な部材で作り直します。構造に破綻があれば、下面や接合部を含めて一体で再構築します。スキャンメッシュの流用は、背面や接地部も含めて複数方向から検証できた独立したプロップに限ります。
- 部品ごとに見分ける特徴、隣の部品との関係、確認した視点を記録します。登録済みの複数視点で同じ箇所を観測できれば、3D位置の初期値に使えます。位置の推定には不確かさも残します。
- 比率、開口、厚み、接合部、接地を、違いが見える角度から確認します。参照形状と写真テクスチャを隠し、中立表示で造形を検品します。マスクがあれば部品の可視輪郭を比較し、側面や断面から浮き・めり込み・支持関係を確認します。
- 編集用の制御メッシュやゲーム向けの三角形数など、用途に応じてトポロジーを選びます。次に検品する内容に対して形状の根拠が十分なら先へ進み、後の照合で構造の差が判明したら造形へ戻ります。
- 見え方が異なる複数の視点から、空間の外形と主要部品の輪郭・奥行き・接地を合わせます。大きなシーンでは全景を基準に、領域ごとに不足する角度や接写を補います。集めても判断できない箇所の奥行き・寸法・形状は未確認として記録します。
- 形状の違いを見分ける助けになるなら、戻せる小規模な材質・照明の試行を先に行い、見つかった仮説を造形に戻して確かめます。

[造形とトポロジー](skills/llm-assisted-3d-reconstruction/references/build-model.md) · [暫定の3D位置](skills/llm-assisted-3d-reconstruction/references/part-placement.md#record-provisional-3d-placements) · [部品別の検品](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit)

### 3. UV・材質・照明を整える

```mermaid
flowchart TD
    chapter3["3. UV・材質・照明を整える"]
    classify["部品ごとに材質の種類を推定"]
    mapping["マッピングと縮尺を確認<br/>必要に応じてUV展開"]
    materials["ベースカラーと表面反応を作る"]
    texture["複数の制作写真から模様や摩耗を作る"]
    light["撮影時の照明を推定して組む"]
    relight{"照明を変えても表面の反応は妥当か"}
    edit["該当するマッピング・材質・テクスチャ・照明を修正"]
    shape["2章で形状を再確認<br/>変更箇所のマッピングも見直す"]
    finish["確認済みの自前材質を保持"]

    chapter3 --> classify
    classify --> mapping
    mapping --> materials
    materials --> texture
    texture --> light
    light --> rig["光源台帳と照合<br/>必要なら光量・地色・粗さを順に調整"]
    rig --> spread["照明や広範囲の変更後は<br/>複数視点を全画面で再確認"] --> relight
    relight -->|反応を確認| finish
    relight -->|見え方に修正が必要| edit
    edit --> rig
    relight -->|形状の問題が見つかった| shape
    shape --> spread

    classDef chapter stroke-width:2px
    class chapter3 chapter
```

- 形状・微細な凹凸・色・照明を分けて考えます。金属、非金属、透過する素材を部位ごとに見分け、写真のハイライトや輪郭から粗さや材質の反応を詰めます。
- 編集できる材質を土台にします。複数の制作写真で同じ表面を見比べ、露出を補正した画像や条件をそろえたレンダーを参考に、色むら・摩耗・木目などを手描きやノードで作ります。色、粗さ、凹凸は独立に調整できる形で残します。
- 撮影位置と向きが確かで、複数の写真に十分な手掛かりがあれば、[光量、地色、粗さを数値で調整](skills/llm-assisted-3d-reconstruction/references/appearance-fitting.md)できます。必要なら最後に共通のトーンカーブを推定し、材質とは別に保存します。
- 自前の材質で4章の写真照合に進みます。写真投影を使う条件は、5章の任意の仕上げにまとめています。
- 細部を作った後は、影響のある輪郭を見直します。照明や材質で縁の見え方が変わったときは、中立表示で確かめてから形状を再調整します。

[材質と照明](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md) · [UV展開](skills/llm-assisted-3d-reconstruction/references/mesh-and-mapping.md) · [複数視点からのテクスチャ制作](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#author-texture-details-from-multiple-views)

### 4. レンダー比較と修正を回す

```mermaid
flowchart TD
    chapter4["4. レンダー比較と修正を回す"]
    baseline["比較条件をそろえ<br/>採用済みの版を基準にする"]
    compare["写真とレンダーを見比べる"]
    decision{"現在の根拠からどう判断するか"}
    investigate{"どこを見直すか"}
    setup["1章でカメラ・資料を見直す<br/>必要なら比較条件を更新"]
    edit["形状なら2章<br/>UV・材質・照明なら3章"]
    render["同じ範囲を同じ条件で比較<br/>別視点で副作用も確認"]
    result{"根拠のある形状や細部を保ち<br/>改善できたか"}
    adopt["候補を採用し、新しい基準版を保存"]
    restore["前の採用版に戻す"]
    gaps["残った差と計測できなかった基準を記録"]
    record["確認済みの最良版を5章へ"]

    chapter4 --> baseline
    baseline --> survey["全景で見落としを探す<br/>高コストなら視点を分けて巡回"] --> compare
    compare -->|カメラ検証済み| measured["必要なら動体をマスクし<br/>安定した領域を計測"]
    compare -->|カメラ未検証| visual["見える特徴を並べて目視照合"]
    measured --> metrics["SSIM・知覚色差を計測<br/>マスクがあればIoU・輪郭も照合"]
    metrics --> coverage["誤差の大きい箇所と<br/>未確認の物・領域を調べる"]
    visual --> decision
    coverage --> diagnosis["位置ずれ・輪郭を確認<br/>必要に応じて材質や光源別の寄与を比較"] --> decision
    decision -->|基準を達成| record
    decision -->|作業・資料の限界で終了| gaps
    gaps --> record
    decision -->|追加の検証に根拠がある| history["過去の試行を確認<br/>検証する仮説を一つ選ぶ"] --> investigate
    investigate -->|カメラ・資料・比較条件| setup
    setup --> baseline
    investigate -->|形状・見え方| edit
    edit --> plan["変更内容と残り時間で<br/>局所または全画面を選ぶ"] --> render
    render --> result
    result -->|改善を確認| adopt
    result -->|悪化・判断できない| restore
    adopt --> outcome["仮説・根拠・採否を記録"] --> follow{"次の確認は？"}
    restore --> outcome
    follow -->|別の局所差| compare
    follow -->|節目・巡回の時期| survey

    classDef chapter stroke-width:2px
    class chapter4 chapter
```

- 位置合わせが不確かな写真は、輪郭・開口・重なり順を目視で比べます。SSIM・IoUを測るのは検証済みの画像ペアだけです。[撮影中の動き](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#mask-motion-during-capture)を除外する場合は、採点前に範囲を決めて各版で揃えます。
- 対象の差が最も見える角度を使い、判断が変わり得るなら別角度を追加します。大きなシーンでは部位や領域単位で撮影範囲を補います。最終検品用の写真は調整用から分けておきます。
- 登録写真とレンダーを複数視点で照合します。確認済みのマスクや信頼できる深度があれば、差がある部品の確認に使えます。
- 複数の輪郭が同じ向きにずれるならカメラと切り抜き、一部の輪郭が違うなら形状、輪郭が合って見え方が違うなら材質や照明を疑います。候補は同じ設定でレンダリングし、修正部位の周囲も確認します。
- 比較条件を変えたら、新しい条件で基準版も評価してから候補と比べます。カメラやレンダー設定を変えた場合は基準版も再レンダーし、マスクだけ変えた場合は再計測します。形状や見え方だけを変える場合は、元の比較条件を使います。次の修正は採用版から始め、終了時は残った差を記録します。
- 写真に裏付けのある部品や形状を損なう候補は、画像スコアが上がっても採用しません。基準に未達のまま終えた場合や、計測できなかった場合は、その結果を記録します。

[比較と修正](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md) · [複数視点の計測](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit) · [画像比較CLI](skills/llm-assisted-3d-reconstruction/scripts/inspection/compare_views.py)

#### 全景を確認するタイミング

全景は、各視点の画面全体を指します。仮組み後、形状や照明の大きな変更後、局所修正が続いたときは、制作視点を広く見直します。

```mermaid
flowchart TD
    estimate{"検証済みの制作視点で<br/>描画時間と残り時間を比較"}
    estimate -->|時間が未知の通常検品| probe["少数の全画面で試し描画"]
    estimate -->|全視点が収まる| allViews["対象の全視点を全画面で確認"]
    estimate -->|収まらない・最終で時間不明| local{"局所の再確認に適しているか"}
    local -->|巡回・広い変更・最終確認| rotate["視点を入れ替えて全画面を確認"]
    local -->|局所修正・巡回前| box["修正前後の投影を統合し余白を追加<br/>または前回の確認範囲を使う"]
    box -->|有効な範囲なし| rotate
    box -->|有効な範囲あり| check{"選んだ視点ごとに判定"}
    check -->|余白込み60%以上、または対照視点| whole["全画面で再確認"]
    check -->|対照以外で60%未満| crop["局所を再描画"]
    probe --> log["実測時間と検品範囲を記録<br/>未確認の視点を次回に残す"]
    allViews --> log
    rotate --> log
    whole --> log
    crop --> log
```

保存済みのCyclesシーンでは、[検品コマンド](skills/llm-assisted-3d-reconstruction/references/inspection-budget.md)を呼ぶたびに実測時間と残り予算から描画範囲を選べます。定時実行はしません。局所画像は全画面の検品枚数に含めず、最終検証用に確保した写真は固定後に開きます。

全視点が一度に収まらない場合、推定時間と予算の比から巡回間隔を検品1〜6回の範囲で決めます。全画面の巡回1回で全視点を描き切れるとは限りません。

### 5. 再読込して納品

```mermaid
flowchart TD
    chapter5["5. 再読込して納品"]
    detail{"異なる登録済み制作視点で<br/>同じ面の細部を確認できるか"}
    mvs["利用できるMVS深度・メッシュを確認<br/>必要なら参照テクスチャを作る"]
    project["必要な箇所をUVに部分投影・ベイク"]
    check{"別視点・再照明でも整合するか"}
    freeze["納品候補を保存・固定して再読込"]
    verify["資料との一致を確認<br/>適した未使用視点があれば使う"]
    evidence{"修正できる根拠があるか"}
    rework["別版で1〜3章の該当箇所を修正<br/>4章で再照合"]
    package["納品パッケージを作る<br/>確認範囲と未解決箇所を記録"]
    reopen["パッケージを隔離環境で再読込<br/>依存ファイルと合意した視点の再現を検証<br/>自由視点で再検品し、納品先のビューアでも確認"]
    ready{"納品パッケージだけで再現できるか"}
    handoff["検証済みのパッケージを<br/>出典と確認結果を添えて納品"]

    chapter5 --> detail
    detail -->|自前材質を保持| lastCheck
    detail -->|写真から直接投影できる| project
    detail -->|MVSで有効な根拠を補える| mvs
    mvs --> project
    project --> check
    check -->|整合する部分を採用| lastCheck
    check -->|投影を修正できる| project
    check -->|不整合が残る| fallback["自前材質に戻す"]
    fallback --> lastCheck
    lastCheck["制作視点を全画面で最終確認<br/>未確認の範囲を記録"] --> freeze --> tone["固定後、必要なら表示応答を推定<br/>元の出力も保持"] --> verify
    verify --> limits["未検品の範囲・不足部品・<br/>資料の限界を記録"] --> evidence
    evidence -->|修正の根拠あり| rework
    rework --> detail
    evidence -->|達成、または限界を記録| package
    package --> reopen
    reopen --> ready
    ready -->|再現を確認| handoff
    ready -->|依存を直して組み直す| package
    ready -->|参照を除くと形状・見え方が変わる| rework

    classDef chapter stroke-width:2px
    class chapter5 chapter
```

- 自由視点で移動しながら、接合部や開口をテクスチャ・AOなしの状態と最終表示で確認します。再読込後も同じ経路で確認し、対話型の納品では実際のビューアでも検品します。
- 本番メッシュと材質を編集できることを確認します。スキャン・点群・3DGSを使った場合は、参照を外しても評価後の形状・UV・インスタンスが変わらないかを確認します。必要に応じて依存性の監査CLIを使います。 パッケージから参照を除く場合は、作業版と隔離した納品候補で、同じ視点から材質・影・照明も比較します。
- 代表視点の完成レンダーとワイヤーフレームを揃え、共有できる場合は元写真も添えます。細部は必要に応じて拡大し、参照可能な資料へのリンク、達成基準と計測値、推定の寸法や未確認の面、残った差を記録します。
- 形状・カメラ・UV・自前材質を確認してから、登録済みの制作写真を局所的に投影します。信頼できるMVS深度で見え方を検証したり、MVS由来のテクスチャから一部を取り出したりできます。一致する箇所だけ編集用UVに重ね、別視点と再照明で確認します。
- 適した最終検品視点は、納品候補を固定してから使います。視点が足りない場合や、元のカメラ・スキャンの推定に使われた場合は記録します。検品写真を修正判断に使ったら用途を更新し、適した未使用視点があればそちらで再確認します。主要部の根拠が足りない場合や資料と矛盾が残る場合は、暫定版と明記します。

[任意の多視点投影](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#recover-detail-with-multi-view-projection) · [MVSからの部分テクスチャ転写](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#use-an-mvs-texture-reference) · [texrecon](skills/llm-assisted-3d-reconstruction/references/texrecon.md) · [納品前の確認](skills/llm-assisted-3d-reconstruction/references/delivery.md) · [参照依存性の監査CLI](skills/llm-assisted-3d-reconstruction/scripts/scene/blender_reference_audit.py)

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

[比較指標の条件](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md#check-metric-sensitivity) · [部品マスクでの検品](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit)

モデルとハーネスの影響を個別に評価する [AgentReconArena](https://agentreconarena.github.io/paper/) の実験設計を参考に、ベンチマークの方法を改善していきたいと考えています。

- [ ] モデル、推論レベル、入力、制限時間、評価視点をそろえ、ハーネスによる違いを比較する。ハーネスのバージョンと、使えるツールや進め方の違いを記録する。

## ライセンス

本プロジェクトが制作したコード、文書、CounterのBlenderサンプルなどの素材は [MIT](LICENSE) です。比較画像に使った元写真などの条件は [出典・ライセンス注記](NOTICE.md) を参照してください。

## 引用・参考資料

### 論文とデータセット

- [AHa-3D: 3D-Based Feedback and Refinement Loop for Agentic Real2Sim](https://arxiv.org/abs/2612.15487) · Xu, Bian and Gao, 2026. 部品ごとの検品で候補視点を提案し、差分を重ねて確認する着想を得た研究。
- [Fitting Parameterized Three-Dimensional Models to Images](https://www.cs.ubc.ca/~lowe/papers/pami91/pamilatex.html) · Lowe, 1991. 輪郭の法線方向の誤差と投影の微分を参考にしました。
- [Embedded Deformation for Shape Manipulation](https://doi.org/10.1145/1276377.1276478) · Sumner, Schmid and Pauly, 2007. 空間内で変形を制御する着想を得ました。本実装はアフィン変換と距離で重み付けした変位を組み合わせます。
- [Modeling and Rendering Architecture from Photographs: A Hybrid Geometry- and Image-Based Approach](https://www.pauldebevec.com/Research/debevec-csd-96-893.pdf) · Debevec, Taylor & Malik, 1996 (UCB/CSD-96-893, §§4.2–4.4). 個々の辺を直す前に部品の位置・向き・寸法を見直す手順では、Façadeで形状のパラメータを複数の辺で共有し、写真への投影誤差を測る考え方を参考にしました。本スキルでは補正中のカメラを固定し、別の視点で結果を確認します。
- [LSD: a Line Segment Detector](https://www.ipol.im/pub/art/2012/gjmr-lsd/) · Grompone von Gioi et al., 2012. [3D Line Mapping Revisited](https://openaccess.thecvf.com/content/CVPR2023/papers/Liu_3D_Line_Mapping_Revisited_CVPR_2023_paper.pdf) · Liu et al., 2023. 写真上の角の候補を探す際に、OpenCVのLSDで線分を検出します。LIMAPの複数視点で対応を検証する考え方を参考に、既知の面を介して交点の一致を確認します。3D線地図の生成は行いません。
- [Large Steps in Inverse Rendering of Geometry](https://rgl.epfl.ch/publications/Nicolet2021Large) · Nicolet et al., 2021. [Shape from Silhouette Probability Maps](https://openaccess.thecvf.com/content_cvpr_2013/papers/Tabb_Shape_from_Silhouette_2013_CVPR_paper.pdf) · Tabb, 2013. 変形の滑らかさと、細い形状に対するマスクやカメラの誤差の影響を調べた際の参考文献です。
- [Visual Hull](https://cgvg.polito.it/vhull.html) · Laurentini. [Regularised Marching Tetrahedra](https://doi.org/10.1016/S0097-8493(99)00076-X) · Treece et al., 1999. 輪郭から初期メッシュを作る任意工程で、視体積の共通部分と等値面の抽出を調べた際の参考文献です。
- [Mip-NeRF 360](https://jonbarron.info/mipnerf360/) · Barron et al., CVPR 2022. Counterで使った元写真の配布元。
- [Structure-from-Motion Revisited](https://openaccess.thecvf.com/content_cvpr_2016/papers/Schonberger_Structure-From-Motion_Revisited_CVPR_2016_paper.pdf) · Schönberger and Frahm, CVPR 2016. SfMによるカメラ登録。
- [3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/) · Kerbl et al., SIGGRAPH 2023. 配置や遮蔽の確認に使う3DGSの手法。
- [Image Quality Assessment: From Error Visibility to Structural Similarity](https://ece.uwaterloo.ca/~z70wang/publications/ssim.pdf) · Wang et al., IEEE TIP 2004. レンダー比較で用いる構造的類似度の原論文。
- [Let There Be Color! Large-Scale Texturing of 3D Reconstructions](https://download.mmag.hrz.tu-darmstadt.de/media/FB20/GCC/paper/Waechter-2014-LTB.pdf) · Waechter, Moehrle and Goesele, ECCV 2014. 任意で使うMVS-Texturing / texreconの原論文。

### 制作手法とツール

- カメラ・観測点・深度は [COLMAPのモデル形式](https://colmap.github.io/format.html) と [密な再構成の手順](https://colmap.github.io/tutorial.html#dense-reconstruction)。任意のMVS処理やテクスチャの視点選択は [OpenMVS](https://github.com/cdcseacave/openMVS/wiki/Usage) と [MVS-Texturing / texrecon](https://github.com/nmoehrle/mvs-texturing)。
- [Segment Anything (SAM)](https://github.com/facebookresearch/segment-anything) · Meta AIのセグメンテーションモデル。写真上で点や矩形を指定してマスクを作成し、元写真と照合したうえで輪郭の比較やフィッティングに使えます。利用は任意で、スキルには同梱していません。
- 編集できる形状・材質・植生はBlender Studioの [モデリング](https://studio.blender.org/tools/pipeline-overview/asset-creation/modeling)、[シェーディング](https://studio.blender.org/tools/pipeline-overview/asset-creation/shading)、[Tree Generator](https://studio.blender.org/training/geometry-nodes-from-scratch/example-tree-generator/)。低木と芝を分ける設計は [3DGSからのGarden再構築例](https://github.com/gokayfem/gaussian-splat-to-blender-nodes/blob/main/prompts/garden/README.md)、材質の規約は [OpenPBR](https://academysoftwarefoundation.github.io/OpenPBR/)。
- アセットの移植とテクスチャ配布は [glTF 2.0仕様](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)、[BlenderのglTF書き出し](https://docs.blender.org/manual/en/5.1/addons/import_export/scene_gltf2.html)、[KhronosのKTX2ガイド](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md)。インスタンス配置と描画は [Three.js InstancedMesh](https://threejs.org/docs/pages/InstancedMesh.html) と [UE5 Electric DreamsのPCG実例](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-in-electric-dreams)。
