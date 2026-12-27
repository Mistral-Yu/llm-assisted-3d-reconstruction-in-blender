<h1 align="center">LLM-Assisted 3D Reconstruction in Blender for Digital Preservation</h1>

<p align="center">借助 Codex 和 Blender，根据照片和扫描资料重建实物与场景，并将其保存为可编辑的 3D 档案。</p>

<p align="center"><a href="#重建案例">重建案例</a> · <a href="#快速开始">快速开始</a> · <a href="#流程指南">工作流程</a> · <a href="#3d-重建基准测试">基准测试</a> · <a href="#引用与参考资料">参考资料</a></p>

<p align="center"><a href="README.md">English</a> · <a href="README.ja.md">日本語</a> · <strong>简体中文</strong></p>

<p align="center"><a href="CHANGELOG.md#2612271"><img src="docs/images/release-notes.svg" alt="26.1227.1 发行说明" width="165" height="20"></a> <a href="LICENSE"><img src="docs/images/mit-license.png" alt="MIT 许可证" width="80" height="20"></a></p>

## 项目目的

通过 3D 扫描和重建建立的数字档案，也能让人日后重新观察对象。配准照片、扫描数据和可编辑模型让观察者可以改变视角、查看截面，或比较部件之间的空间关系，从而留意逐张看照片时容易错过的连接、深度、磨损以及被遮挡的细节。

本项目使用 Codex 和 Blender，依据照片和可用的三维资料制作可编辑的几何体与材质，再用对应视角的照片检验结果。在重建过程中，我们也探索大语言模型的辅助能否带来不同于人工观察照片和扫描数据的发现。

## 重建案例

**[打开交互式三维重建演示](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=zh-CN)**。从 13 个视角对比 ETH3D Kicker 原始照片与 Blender、Three.js 的渲染结果。在[拍摄位置图](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=zh-CN#view/6502/map)上查看全部 31 个机位和朝向，并从任意机位进入房间自由浏览。

[![打开对比视图，左侧为 ETH3D 照片 DSC_6502，右侧为 Blender Cycles 渲染图](docs/images/kicker-demo-zh-CN.jpg)](https://mistral-yu.github.io/llm-assisted-3d-reconstruction-demo/?lang=zh-CN#view/6502/compare/photo,cg)

<sub>[截图来源](NOTICE.md#eth3d-kicker) · [ETH3D Kicker](https://www.eth3d.net/datasets) · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)</sub>

**Counter** 使用 [Mip-NeRF 360 的配准照片](https://jonbarron.info/mipnerf360/) 重建厨房全景，覆盖岛台、水槽、灶具、凸窗和用餐区。 [重建结果与可编辑的 Blender 样例](docs/examples/counter/README.md)

[![从四个方向对比 Counter 厨房，左侧是原始照片，右侧是最终 Blender 渲染](docs/examples/counter/counter-photo-final.jpg)](docs/examples/counter/counter-photo-final.jpg)

[材质与线框](docs/examples/counter/README.md#materials-and-wireframes) · [全景与剖视图](docs/examples/counter/README.md#room-overview) · [照片来源](NOTICE.md#counter-example)

## 可以做什么

| 任务 | 技能提供的流程 |
| --- | --- |
| 根据互补的参考照片重建 | 收集不同角度的照片，并从多个视角拟合场景及部件。可使用已配准相机、点云、MVS 深度和 3DGS 作为参考。 |
| 制作可编辑的数字档案 | 先搭建主要形体，再细化 UV 和材质。检查保存后的 Blender 场景能否继续编辑，以及移除参考几何体后能否渲染。 |
| 与原照片核对 | 从多个配准视角核对照片和渲染图。有蒙版时，也可检查部件轮廓。 |

> [!NOTE]
> 本技能侧重于依据参考资料进行 3D 重建并验证重建结果。提供的 Blender 建模方法具有通用性。
>
> 建议根据作品的用途和发布平台，搭配自定义技能或制作规范，明确所需的建模方法、拓扑结构和纹理规格等要求。

## 对象调研与记录

在搭建粗模前，[列出物品和不同款式](skills/llm-assisted-3d-reconstruction/references/subject-register.md)，包括小物件。逐项核查候选型号、尺寸依据及照片中的位置。可在粗模和细化前用离线工具检查记录缺漏。产品身份仍需根据照片和资料核实。先列出较大的物品，再在各物品下列出部件。显示编号与固定 ID 分开，即使顺序改变也能追溯照片和测量记录。

在建模或修改前，[按物品 ID 查阅调查资料](skills/llm-assisted-3d-reconstruction/references/research-context.md)，核对建模用照片、尺寸、其他候选型号和之前的尝试。初始化专用项目时，如果项目中没有指令文件，工具会创建 `AGENTS.md`。还可以用它生成调查索引 `research/index.json`，并记录采纳、否决或暂缓修改的理由。

重建[场景照明](skills/llm-assisted-3d-reconstruction/references/lighting.md)时，先从多张照片核对光源数量，在搭建粗模前查找灯具型号和配光资料（IES、LDT）。同款灯具共用规格，逐一记录位置和开关状态。重新打开文件后，对照清单核查光源设置。

使用该技能时，智能体会查找其他角度的照片，辨认型号及其版本，并查阅相关图纸和说明书。在重建过程中，它会分别记录观察结果、对尺寸或材质的推断，以及这些发现如何影响模型。

`research/README.md` 是索引，链接到按对象、组件或区域整理的笔记。笔记直接链接到相关照片或资料页面，方便读者核查。 [调研指南](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md#gather-independent-evidence)

## 快速开始

填写方括号中的内容，并将提示词粘贴到能够访问本地文件的 Codex 或其他智能体。

默认使用 Blender 命令行在后台建模和验证。如需直接操作已打开的场景，可选用 Blender MCP。Counter 样例和辅助工具在 Blender 5.3 上验证。独立运行 Python 辅助工具需要 Python 3.10 或更高版本及[所列依赖](skills/llm-assisted-3d-reconstruction/requirements.txt)。需要估计相机位姿或转换 COLMAP 格式时再安装 COLMAP，使用可选的深度生成或纹理流程时再安装 OpenMVS 或 texrecon。 macOS 和 Windows 的命令行用法请参阅[平台说明](skills/llm-assisted-3d-reconstruction/references/platform-tools.md)。

### 安装技能

```text
从下面的 GitHub 仓库安装 llm-assisted-3d-reconstruction。
https://github.com/Mistral-Yu/llm-assisted-3d-reconstruction-in-blender
将仓库中的 skills/llm-assisted-3d-reconstruction 目录安装到智能体的技能目录，
作用范围为 [当前项目 / 当前用户]。确认智能体可以识别该技能，
并确认 Blender 可以在后台启动。仅为当前任务在隔离的项目环境中
准备必要的依赖。告诉我安装位置和验证结果。
```

### 重建场景或物体

```text
使用 $llm-assisted-3d-reconstruction，将 [对象和制作范围] 重建为
可编辑的 Blender 场景。参考资料位于 [照片目录或附件]，
已配准相机、图纸和实测数据位于 [资料路径]。
请联网查找其他角度的照片、型号、厂商手册和图纸。
把调研结果、来源的直接网址和推断的尺寸或材质记录在 research/ 中。
用途为 [数字档案 / UE5 / Three.js]，输出到 [目标目录]。
使用多个视角核对形状。有适用的未使用照片时，用于最终检查。
交付 .blend、代表性渲染与线框、UV 检查和仍需推断的部位。
请在 [时间上限] 内完成。在每轮对照照片、检查和修订后，保留已验证的最佳版本。
```

更充足的时间可以让智能体多做几轮建模、渲染和照片对照，从而逐步贴近参考照片。改善幅度取决于参考照片的视角覆盖和当前版本仍存在的偏差。继续制作时，请指定已验证的最佳版本，以及下一轮要完善的部件或视角。

## 仓库结构

- [技能入口](skills/llm-assisted-3d-reconstruction/SKILL.md)包含 Codex 等智能体使用的说明、参考资料和工具。
- [脚本索引](skills/llm-assisted-3d-reconstruction/scripts/README.md)按任务列出 Python 和 Blender 命令。
- [Counter 案例](docs/examples/counter/README.md)包含可编辑样例、预览图和测量结果。
- [测试](tests/)用于验证随技能发布的工具。

## 流程指南

```mermaid
flowchart TD
    chapter1["1. 整理资料并校验相机"]
    chapter2["2. 建立布局与<br/>可编辑几何体"]
    chapter3["3. 细化 UV、材质和灯光"]
    chapter4["4. 轮查全幅并复核修改处"]
    chapter5["5. 重新打开并交付"]
    cause{"需要复查哪个环节？"}

    chapter1 --> calibrated["使用已验证的相机视角"]
    chapter1 --> photos["SfM 不适用时<br/>从照片判断比例和接触关系"]
    calibrated --> coverage["补足遗漏区域与交界处<br/>确认目标在照片中可见"]
    photos --> coverage
    coverage --> chapter2
    chapter2 --> blockCheck["按第4章的方法检查粗模"] --> chapter3
    chapter3 --> chapter4
    chapter4 -->|保留已验证的最佳版本| chapter5
    chapter4 -->|有依据继续修正| cause
    cause -->|资料或相机| chapter1
    cause -->|形状或布局| chapter2
    cause -->|表面或照明| chapter3

    classDef chapter stroke-width:2px
    class chapter1,chapter2,chapter3,chapter4,chapter5 chapter
```

从尚未完成的步骤开始。第 1 节可使用点云、深度或 3DGS 补充照片资料。第 4 节发现差异时，请回到第 1–3 节中相关的步骤修正，然后重新渲染并比对。

**AI 与图像处理的分工**

- **具备视觉能力的大语言模型**从照片中识别物品，结合其他视角核实后更新清单。智能体或审阅者分析偏差原因，决定采纳哪些修改。
- 在关键阶段，**图像处理与数值计算**利用边缘、色差和结构相似度（SSIM）[筛选可能遗漏物品的区域](skills/llm-assisted-3d-reconstruction/references/item-discovery.md)。相机参数和掩码等条件齐备时，还可以测量重投影误差、在三维空间定位偏差，并尝试可撤销的轮廓拟合。这些计算无需预训练模型。
- **比对部件轮廓**时，可以手绘[掩码](skills/llm-assisted-3d-reconstruction/references/part-placement.md#carry-the-photo-inventory-into-blender)，也可以选用分割工具生成掩码。将掩码叠加到原图上，检查边界和遮挡关系。技能本身不附带分割模型。

### 1. 整理资料并校验相机

```mermaid
flowchart TD
    chapter1["1. 整理资料并校验相机"]
    inventory["收集照片、图纸和尺寸"]
    scope["确定要还原的对象和状态<br/>识别临时遮挡物"]
    roles["按拍摄条件和用途分组<br/>有合适的视角时预留用于检查"]
    route{"这个区域有哪些可用资料？"}
    sparse["使用 COLMAP 等工具运行 SfM<br/>估计相机位姿并生成稀疏点云"]
    pair["匹配照片和相机<br/>核对裁剪、镜头和坐标系"]
    assess{"地标和重投影能否满足<br/>所需精度？"}
    fix["针对具体问题修正输入<br/>或重选照片"]
    visual["即使只有几张照片，也可比对<br/>比例、遮挡和接触关系"]
    manual["按地标匹配相机<br/>用其他特征核验"]
    verified["只采用已验证的视角<br/>和有依据的几何信息"]
    approximate["仅作目视比对<br/>标明未确认的深度"]
    nextStep["2. 搭建统一的可编辑粗模"]

    chapter1 --> timePlan["预留验证与交付时间<br/>从未完成的步骤开始"] --> inventory --> scope --> roles
    roles --> register["用工作照片登记物品和光源<br/>记录依据和未确认区域"] --> route
    route -->|已有相机参数| pair
    route -->|有重叠和视差| sparse
    route -->|匹配点或视差不足| visual
    sparse -->|已求得位姿| pair
    sparse -->|没有可用解| visual
    pair --> assess
    assess -->|通过核验的区域| verified
    assess -->|找到可修正的问题| fix
    fix -->|更新条件| route
    assess -->|未确认的区域| visual
    visual -->|地标或尺寸充分| manual
    visual -->|难以配准| approximate
    manual -->|通过核验| verified
    manual -->|仍不确定| approximate
    verified --> tracks["有匹配点时检查<br/>空间覆盖和视差"]
    approximate --> catalog["按可见物体和拍摄方向归类"]
    tracks --> choose["从工作照片中选出全景<br/>和能补足局部的视角"]
    catalog --> choose
    choose --> visible{"目标部位是否入镜<br/>且未被遮挡？"}
    visible -->|可见| nextStep
    visible -->|另选角度| choose
    visible -->|没有合适的角度| provisional["资料不足时标为暂定"] --> nextStep

    classDef chapter stroke-width:2px
    class chapter1 chapter
```

[选择工作视角并检查覆盖范围](skills/llm-assisted-3d-reconstruction/references/view-coverage.md) · 可用匹配点查找覆盖缺口，点稀疏或未配准的区域仍需查看照片。先用少量互补的全景照片确定整体布局，再沿共同地标逐步扩展。覆盖率统计已观测的网格单元。双视角覆盖率只统计两个视角以足够视差观测到同一特征点的单元。两者都不代表模型完成度。

- 照片很少且缺乏重叠或视差时，可[在没有可靠位姿的情况下继续建模](skills/llm-assisted-3d-reconstruction/references/camera-registration.md#work-from-photographs-without-reliable-poses)。根据比例和接触关系推断形状。若 SfM 仅部分成功，按区域选用可靠视角。
- 先[确定要还原的内容](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md#decide-what-to-reconstruct)。静态记录一般省略经过的行人或车辆。主体的可动部件按照片中有依据的状态还原。
- 尽量收集同一对象、同一状态下不同角度的有效照片。先获得全景，再补充判断遮挡面、接触关系或材质所需的局部照片、图纸和尺寸。有实测尺寸时，用它确定尺度。
- 将同一视角的照片、排除蒙版、内参、裁剪和 Blender 相机成组保存。有匹配点或地标时检查重投影。未经验证的照片用于目视参考。如果拍摄覆盖充分，单独预留一些视角用于最终检查。
- 稀疏点云可帮助检查对齐，MVS 深度适合有观测支撑的表面，3DGS 可辅助检查布局和遮挡。用这些资料确定布局前，从不同位置的已配准视角核对支撑面。透明物、反光金属和移动的枝叶容易出现深度缺失或异常，需要对照照片确认。

[资料与实际尺度](skills/llm-assisted-3d-reconstruction/references/evidence-and-cameras.md) · [相机配准](skills/llm-assisted-3d-reconstruction/references/camera-registration.md) · [稀疏对齐](skills/llm-assisted-3d-reconstruction/references/sparse-alignment.md) · [MVS 深度](skills/llm-assisted-3d-reconstruction/references/mvs-reference.md) · [3DGS 参考](skills/llm-assisted-3d-reconstruction/references/splat-reference.md)

### 2. 建立布局与可编辑几何体

```mermaid
flowchart TD
    chapter2["2. 建立布局与<br/>可编辑几何体"]
    parts["梳理部件与支撑关系<br/>用三维资料定布局时校验支撑面"]
    layout["搭建空间轮廓与主要比例"]
    scan{"是通过扫描检查的独立道具吗？"}
    reduce["简化并对照原扫描表面"]
    model["搭建或重建部件"]
    fit["从互补视角调整布局与形状<br/>按需补充局部覆盖"]
    inspect["保存并重新打开<br/>隐藏参考，在中性着色下检查形状"]
    ready{"形状与接触是否足以<br/>支持下一步判断？"}
    alignment{"差异来自哪里？"}
    review_camera["回到第1章复查相机与配准"]
    repair["修复或重建相关部件"]
    gaps["查找有用的视角或尺寸<br/>把证据不足的形状标为暂定"]
    topology["选择适合交付目标的拓扑"]

    chapter2 --> parts
    parts --> layout
    layout --> scan
    scan -->|是| reduce
    scan -->|建筑及其他对象| model
    reduce --> fit
    model --> fit
    fit --> placement["必要时将顶点、边或面<br/>贴合已验证的扫描表面"]
    placement --> seam["用跨区照片核对相邻区域的衔接"] --> inspect
    inspect --> contact["按需测量接触与间隙"] --> survey["用中性着色检查全幅<br/>补记遗漏的物品"] --> ready
    ready -->|形状与证据不符| alignment
    alignment -->|配准需要修正| review_camera
    alignment -->|透视关系不确定| gaps
    review_camera --> inspect
    alignment -->|差异来自几何形状| repair
    repair --> fit
    ready -->|证据不足| gaps
    gaps -->|新证据能解决疑问| fit
    gaps -->|在已验证的范围内推进| topology
    ready -->|足以支持下一步| topology

    classDef chapter stroke-width:2px
    class chapter2 chapter
```

- 建筑原则上用可编辑构件重新建模。结构出现问题时，连同底面和接合处一起重建。仅对经过多角度核实的独立道具复用扫描网格，检查范围包括背面和接触面。
- 记录各部件的辨识特征、邻接关系和参考视角。如果多个已配准视角看到同一点，可估计三维位置，并记录估计的不确定性。
- 选择能看清差异的视角，核对比例、开口、厚度、接缝和接触关系。隐藏参考几何体和照片纹理，在中性着色下检查形状。有蒙版时，可比较部件的可见轮廓。侧视图和剖面可用于检查悬空、穿插和支撑。
- 按交付目的选择拓扑，例如便于编辑的细分控制网格或符合面数预算的游戏网格。证据足以支持下一步时继续。后续发现结构差异时，再回到建模阶段。
- 利用互补视角拟合场景轮廓、主要部件的轮廓、深度和接触关系。大型场景先保留概览，再按区域补齐缺少的视角和近景。搜集资料后仍无法确认的深度、尺寸和表面需要记录。
- 如果能帮助判断形体，可以提前做小范围、可撤回的材质或灯光试验，再回到建模环节验证推测。

[建模与拓扑](skills/llm-assisted-3d-reconstruction/references/build-model.md) · [部件位置初估](skills/llm-assisted-3d-reconstruction/references/part-placement.md#record-provisional-3d-placements) · [部件检查](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit)

### 3. 细化 UV、材质和灯光

```mermaid
flowchart TD
    chapter3["3. 细化 UV、材质和灯光"]
    classify["按部件判断材质类别"]
    mapping["选择并验证映射与纹理尺度<br/>按需展开 UV"]
    materials["制作基础色与表面响应"]
    texture["根据拟合视角重建稳定的纹理细节"]
    light["估计并布置拍摄时的照明"]
    relight{"改变照明后表面响应是否合理？"}
    edit["修正相关的映射、材质、纹理或照明"]
    shape["回到第2章复查形状<br/>复核受影响的映射"]
    finish["保留通过检查的自制材质"]

    chapter3 --> classify
    classify --> mapping
    mapping --> materials
    materials --> texture
    texture --> light
    light --> rig["对照光源清单<br/>按需依次调整光强、底色和粗糙度"]
    rig --> spread["调整灯光或大范围修改后<br/>从多个视角复核全幅"] --> relight
    relight -->|响应通过验证| finish
    relight -->|外观需要修正| edit
    edit --> rig
    relight -->|试验发现形状问题| shape
    shape --> spread

    classDef chapter stroke-width:2px
    class chapter3 chapter
```

- 分别判断形体、微小起伏、颜色和照明。识别金属、非金属及透光部件，参考照片中的高光与边缘调整粗糙度和其他材质属性。
- 以可编辑材质为基础。对照多个制作视角中的同一表面位置，参考曝光归一化后的照片或同条件渲染，通过绘制或程序化方式重现色差、磨损和纹理。颜色、粗糙度和凹凸保持独立可调。
- 如果相机配准可靠，且多个视角提供了足够的依据，可[用数值方法拟合光源强度、基础色和粗糙度](skills/llm-assisted-3d-reconstruction/references/appearance-fitting.md)。如有需要，最后再估计共用的色调曲线，和材质分开保存。
- 使用自制材质进入第 4 节的照片对照。可选的照片投影条件见第 5 节的收尾环节。
- 完成细节后，重新检查受影响的轮廓。若光照或材质改变了边缘的观感，先用中性着色核实，再决定是否调整形状。

[表面与照明](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md) · [UV 展开](skills/llm-assisted-3d-reconstruction/references/mesh-and-mapping.md) · [从多视角制作纹理细节](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#author-texture-details-from-multiple-views)

### 4. 比较渲染与照片并迭代

```mermaid
flowchart TD
    chapter4["4. 比较渲染与照片并迭代"]
    baseline["统一对照条件<br/>用已采纳版本建立基线"]
    compare["对照照片与渲染图"]
    decision{"当前证据支持什么决定？"}
    investigate{"应该调整哪个环节？"}
    setup["回到第1章复查相机与资料<br/>按需更新对照条件"]
    edit["形状回到第2章<br/>外观回到第3章"]
    render["同条件复查原区域<br/>从另一视角检查是否退化"]
    result{"有证据支持的特征是否保留<br/>且改善通过验证？"}
    adopt["采纳候选并保存为新基线"]
    restore["回到上次采纳的版本"]
    gaps["记录剩余差异及无法测量的标准"]
    record["将已验证的最佳版本交给第5章"]

    chapter4 --> baseline
    baseline --> survey["检查全幅，寻找遗漏<br/>成本高时分批轮查各视角"] --> compare
    compare -->|相机已验证| measured["必要时遮罩动态区域<br/>测量稳定区域"]
    compare -->|相机未验证| visual["并排目视核对可见特征"]
    measured --> metrics["测量 SSIM 和感知色差<br/>有掩码时检查 IoU 与轮廓"]
    metrics --> coverage["检查偏差大的位置<br/>及尚未核查的物体和区域"]
    visual --> decision
    coverage --> diagnosis["检查偏移与轮廓<br/>按需对比材质和各光源的贡献"] --> decision
    decision -->|达到标准| record
    decision -->|达到工作或证据上限| gaps
    gaps --> record
    decision -->|值得进一步验证| history["查看以往试验<br/>选择一个待验证的假设"] --> investigate
    investigate -->|相机、资料或对照条件| setup
    setup --> baseline
    investigate -->|几何或外观| edit
    edit --> plan["根据改动范围和剩余时间<br/>选择局部或全幅渲染"] --> render
    render --> result
    result -->|验证改善| adopt
    result -->|退步或证据不足| restore
    adopt --> outcome["记录假设、依据和结果"] --> follow{"接下来检查什么？"}
    restore --> outcome
    follow -->|其他局部差异| compare
    follow -->|阶段检查或轮查到期| survey

    classDef chapter stroke-width:2px
    class chapter4 chapter
```

- 未配准照片用于目视核对轮廓、开口和遮挡顺序。只对已验证的图像对计算 SSIM 和 IoU。如需[排除拍摄时的运动](skills/llm-assisted-3d-reconstruction/references/multiview-parts.md#mask-motion-during-capture)，请在评分前确定范围，各版本保持一致。
- 用最能看清当前差异的视角。如果另一角度能解决疑问，再补充一个角度。大型场景按区域补齐覆盖，最终检查视角与制作视角保持独立。
- 从多个配准视角比较照片与渲染图。可用经核实的蒙版或可靠的深度数据进一步检查有差异的部件。
- 多个轮廓整体偏移时，检查相机和裁剪。局部轮廓差异优先检查几何体。轮廓一致而外观不同，则检查材质或灯光。在同样条件下比较每个候选版本，并检查周围部件有无退步。
- 比较条件变化时，先按新条件评估基准，再与候选版本比较。相机或渲染设置有变化时重新渲染基准，仅更换蒙版时重新测量。只更改形体或外观时，沿用原比较条件。下次修改从已采纳的版本开始，结束时记录剩余差异。
- 如果某项修改损害有照片证据的部件或结构，即使图像得分提高也不采纳。停止时记录未达成或无法测量的标准。

[比较与迭代](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md) · [多视角度量](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit) · [图像比较命令行工具](skills/llm-assisted-3d-reconstruction/scripts/inspection/compare_views.py)

#### 何时检查全幅图

全幅指单个视角的完整画面。粗模完成、形状或灯光大幅调整后，以及连续局部修改后，都应复查多个工作视角。

```mermaid
flowchart TD
    estimate{"估计已验证工作视角的渲染耗时<br/>核对剩余预算"}
    estimate -->|非最终检查且耗时未知| probe["试渲染少量全幅图"]
    estimate -->|预算充足| allViews["检查全部候选视角的全幅图"]
    estimate -->|超出预算或最终检查耗时未知| local{"适合局部复核吗"}
    local -->|轮查到期、大范围修改或最终检查| rotate["轮换视角检查全幅"]
    local -->|两次轮查之间的局部修改| box["合并修改前后的投影并留边<br/>或沿用上次的检查区域"]
    box -->|无可用区域| rotate
    box -->|有可用区域| check{"逐个判断所选视角"}
    check -->|含留边至少60%或对照视角| whole["全幅复核"]
    check -->|非对照视角且不足60%| crop["渲染局部"]
    probe --> log["记录实测耗时和覆盖范围<br/>保留尚未完成全幅检查的视角"]
    allViews --> log
    rotate --> log
    whole --> log
    crop --> log
```

对于已保存的 Cycles 场景，每次调用[检查命令](skills/llm-assisted-3d-reconstruction/references/inspection-budget.md)时，根据实测耗时和剩余预算选择渲染范围。该命令不会定时启动。局部图不计入全幅检查数量，预留的独立验证照片要在模型冻结后才能打开。

若预算无法覆盖所有视角，程序按预计耗时与预算之比，每检查一至六次安排一次全幅轮查。每次轮查可能只覆盖部分视角。

### 5. 重新打开并交付

```mermaid
flowchart TD
    chapter5["5. 重新打开并交付"]
    detail{"互补的已配准拟合视角<br/>能否确认同一表面的细节？"}
    mvs["检查可用的 MVS 深度或网格<br/>按需生成参考纹理"]
    project["将选定局部重投影或烘焙到 UV"]
    check{"换角度和照明后仍然一致吗？"}
    freeze["保存、冻结并重新打开交付候选版本"]
    verify["核对与原始资料的一致性<br/>有合适且未使用的视角时用其检验"]
    evidence{"是否有证据支持修正？"}
    rework["在新版本中修改第1至3章的相关内容<br/>再按第4章复查"]
    package["组装交付包<br/>记录验证范围与未解决问题"]
    reopen["在隔离环境中重新打开交付包<br/>检查依赖并复现约定视角<br/>在模型和目标查看器中复查自由视角"]
    ready{"交付包能独立复现吗？"}
    handoff["交付已验证的包<br/>附上来源与局限"]

    chapter5 --> detail
    detail -->|保留自制材质| lastCheck
    detail -->|照片支持直接投影| project
    detail -->|MVS 能提供可靠的补充证据| mvs
    mvs --> project
    project --> check
    check -->|保留一致的局部| lastCheck
    check -->|投影局部可修复| project
    check -->|局部仍不一致| fallback["恢复自制材质基线"]
    fallback --> lastCheck
    lastCheck["用工作视角做最终全幅检查<br/>记录未检查区域"] --> freeze --> tone["冻结后按需拟合显示响应<br/>保留原始输出"] --> verify
    verify --> limits["记录未检查的区域、<br/>缺失部件与资料局限"] --> evidence
    evidence -->|有依据修正| rework
    rework --> detail
    evidence -->|达到标准或已记录局限| package
    package --> reopen
    reopen --> ready
    ready -->|通过验证| handoff
    ready -->|修复依赖后重新打包| package
    ready -->|移除参考后形状或外观发生变化| rework

    classDef chapter stroke-width:2px
    class chapter5 chapter
```

- 移动自由视角检查接缝和开口，先关闭纹理和环境光遮蔽，再检查最终着色。重新打开模型后沿同一路径复查，交互式交付还需在目标查看器中复查。
- 确认交付的网格与材质可编辑。如果场景使用了扫描、点云或 3DGS 参考，检查移除参考后求值几何体、UV 和实例是否改变。可用依赖检查工具辅助。 如果交付包省略参考资料，应对照工作版与隔离交付包在同视角下的渲染，检查材质、阴影与照明。
- 提供代表视角的渲染图和线框图，在允许共享时附上源照片，并在需要时附上细节图。记录可访问的证据链接、重要指标、已达成的标准和剩余差异，标明估计尺寸与未能观察到的表面。
- 核对几何体、相机、UV 和自制材质后，可使用已配准的制作照片做局部投影。可靠的 MVS 深度可用于检查遮挡，也可以从带纹理的 MVS 参考网格中提取局部。只将一致的区域混合到可编辑的 UV，再换视角和光照检查。
- 冻结候选版本后使用适合的预留视角做最终检查。记录视角不足和上游依赖，例如这些照片曾用来估计相机或扫描。若用检验照片决定修改，更新它的用途，有其他适合且未用过的视角时用其复核。主要部件缺少证据或仍与证据矛盾时，将结果标为暂定。

[可选的多视角投影](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#recover-detail-with-multi-view-projection) · [用 MVS 参考做局部纹理转移](skills/llm-assisted-3d-reconstruction/references/authored-surfaces.md#use-an-mvs-texture-reference) · [texrecon](skills/llm-assisted-3d-reconstruction/references/texrecon.md) · [交付检查](skills/llm-assisted-3d-reconstruction/references/delivery.md) · [参考依赖检查命令行工具](skills/llm-assisted-3d-reconstruction/scripts/scene/blender_reference_audit.py)

## 3D 重建基准测试

比较模型时，固定智能体运行框架（harness）、任务集、初始文件、提示词、可用工具、每项任务的时间上限及独立试验次数。在制作前单独保留评估照片与蒙版。使用相同的相机、分辨率及渲染设置评估各次保存的结果。

使用 SSIM 衡量外观相似度，使用可见部件轮廓的 IoU 衡量重叠程度。按场景和视角记录得分，同时记录完成的任务数和耗时。汇总时包含所有试验的失败与超时。

本项目主要使用 GPT-6.2 Sol 和 GPT-6.2 Astra 开发，推理强度通常设为 High。

```text
使用 $llm-assisted-3d-reconstruction，让每个模型从新会话执行 [任务列表]。
每项任务限时 [时间]，各做 [次数] 次。制作时不查看 [评估照片和蒙版]。
用 SSIM 和轮廓 IoU 评估保存的场景，并记录每次试验的完成情况、超时和耗时。
```

[比较方法](skills/llm-assisted-3d-reconstruction/references/comparison-loop.md#check-metric-sensitivity) · [部件蒙版检验](skills/llm-assisted-3d-reconstruction/references/part-audit.md#run-the-audit)

我们希望借鉴 [AgentReconArena](https://agentreconarena.github.io/paper/) 分别评估模型与运行框架影响的实验设计，改进这里的基准测试方法。

- [ ] 固定模型、推理强度、输入、时限和评估视角，比较不同的智能体运行框架。记录各框架版本以及可用工具和工作流程的差异。

## 许可证

本项目原创的代码、文档及 Counter Blender 样例等素材采用 [MIT 许可证](LICENSE)。对比图中所用照片等第三方素材见[来源与许可说明](NOTICE.md)。

## 引用与参考资料

### 论文和数据集

- [AHa-3D: 3D-Based Feedback and Refinement Loop for Agentic Real2Sim](https://arxiv.org/abs/2612.15487) · Xu, Bian and Gao, 2026. 为部件检查中的候选视角推荐和差异叠加提供了思路。
- [Fitting Parameterized Three-Dimensional Models to Images](https://www.cs.ubc.ca/~lowe/papers/pami91/pamilatex.html) · Lowe, 1991. 参考了轮廓法线方向的误差和投影导数。
- [Embedded Deformation for Shape Manipulation](https://doi.org/10.1145/1276377.1276478) · Sumner, Schmid and Pauly, 2007. 借鉴了空间变形控制的思路。本实现结合仿射变换与按距离加权的位移。
- [Modeling and Rendering Architecture from Photographs: A Hybrid Geometry- and Image-Based Approach](https://www.pauldebevec.com/Research/debevec-csd-96-893.pdf) · Debevec, Taylor & Malik, 1996 (UCB/CSD-96-893, §§4.2–4.4). 在微调单条边之前先检查部件的位置、朝向和尺寸。这一步借鉴了 Façade 用共享参数描述形状并衡量边线投影误差的思路。本工作流在拟合时固定已验证的相机，并用其他视角复核结果。
- [LSD: a Line Segment Detector](https://www.ipol.im/pub/art/2012/gjmr-lsd/) · Grompone von Gioi et al., 2012. [3D Line Mapping Revisited](https://openaccess.thecvf.com/content/CVPR2023/papers/Liu_3D_Line_Mapping_Revisited_CVPR_2023_paper.pdf) · Liu et al., 2023. 可选的角点工具用 OpenCV 的 LSD 检测线段。借鉴 LIMAP 的多视角一致性检查，工具通过给定平面匹配交点，不生成三维线段地图。
- [Large Steps in Inverse Rendering of Geometry](https://rgl.epfl.ch/publications/Nicolet2021Large) · Nicolet et al., 2021. [Shape from Silhouette Probability Maps](https://openaccess.thecvf.com/content_cvpr_2013/papers/Tabb_Shape_from_Silhouette_2013_CVPR_paper.pdf) · Tabb, 2013. 用于了解变形平滑性以及掩膜和相机误差对细薄形状的影响。
- [Visual Hull](https://cgvg.polito.it/vhull.html) · Laurentini. [Regularised Marching Tetrahedra](https://doi.org/10.1016/S0097-8493(99)00076-X) · Treece et al., 1999. 用于了解如何从多视角轮廓的视锥交集提取等值面，生成可选的初始网格。
- [Mip-NeRF 360](https://jonbarron.info/mipnerf360/) · Barron et al., CVPR 2022. Counter 案例的原始照片来源。
- [Structure-from-Motion Revisited](https://openaccess.thecvf.com/content_cvpr_2016/papers/Schonberger_Structure-From-Motion_Revisited_CVPR_2016_paper.pdf) · Schönberger and Frahm, CVPR 2016. 通过运动恢复结构与相机配准。
- [3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/) · Kerbl et al., SIGGRAPH 2023. 用于检查场景布局和遮挡的 3DGS 方法。
- [Image Quality Assessment: From Error Visibility to Structural Similarity](https://ece.uwaterloo.ca/~z70wang/publications/ssim.pdf) · Wang et al., IEEE TIP 2004. 渲染图像对比所用的结构相似度指标。
- [Let There Be Color! Large-Scale Texturing of 3D Reconstructions](https://download.mmag.hrz.tu-darmstadt.de/media/FB20/GCC/paper/Waechter-2014-LTB.pdf) · Waechter, Moehrle and Goesele, ECCV 2014. 可选工具 MVS-Texturing / texrecon 的原论文。

### 工作流程与工具

- 相机、特征点和深度资料参见 [COLMAP 模型格式](https://colmap.github.io/format.html) 和 [稠密重建流程](https://colmap.github.io/tutorial.html#dense-reconstruction)。可选的 MVS 重建和贴图视角选择参见 [OpenMVS](https://github.com/cdcseacave/openMVS/wiki/Usage) 与 [MVS-Texturing / texrecon](https://github.com/nmoehrle/mvs-texturing)。
- [Segment Anything (SAM)](https://github.com/facebookresearch/segment-anything) · Meta AI 的图像分割模型。可在照片上标记点或矩形框来生成掩码，与原图核对后用于轮廓比对和拟合。该模型可按需选用，技能本身不包含 SAM。
- 可编辑几何体、材质与植被参见 Blender Studio 的 [建模指南](https://studio.blender.org/tools/pipeline-overview/asset-creation/modeling)、[着色指南](https://studio.blender.org/tools/pipeline-overview/asset-creation/shading) 和 [Tree Generator](https://studio.blender.org/training/geometry-nodes-from-scratch/example-tree-generator/)。区分灌木与草坪的做法参见 [基于 3DGS 的 Garden 重建](https://github.com/gokayfem/gaussian-splat-to-blender-nodes/blob/main/prompts/garden/README.md)，材质约定参见 [OpenPBR](https://academysoftwarefoundation.github.io/OpenPBR/)。
- 资产交换和纹理交付参见 [glTF 2.0 规范](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)、[Blender glTF 导出](https://docs.blender.org/manual/en/5.1/addons/import_export/scene_gltf2.html) 和 [Khronos KTX2 指南](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md)。实例布局和渲染参见 [Three.js InstancedMesh](https://threejs.org/docs/pages/InstancedMesh.html) 和 [UE5 Electric Dreams PCG 实例](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-in-electric-dreams)。
