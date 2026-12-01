---
name: html-ppt-studio
description: 16:9 离线交互式 HTML PPT 正向生成与交付工作台（MIT 开源可商用）。支持导入参考 PPTX 提取结构与视觉 DNA 模仿、自然语言需求生成结构化大纲并确认、双层专用 JSON（屏幕精简 + 完整口播）、三套视觉体系（瑞士风/杂志风/极简强对比）、局部参考图复刻、主题化自由组合、11 种通用与分析型骨架、双屏演讲者视图、浏览器可视化编辑画布、无工具栏纯净导出、企业 PPTX/POTX 母版回填，以及 WCAG+APCA 确定性校验。
allowed-tools: client image_gen
---
# HTML PPT Studio（16:9 离线演示文稿正向生成工作台）

按**标准化正向生成工作流**，从自然语言需求、文档资料或参考 `.pptx` 文件出发，确定性生成全屏铺满、支持离线直接打开演示（`file://`）、内置双屏演讲者视图与可视化编辑画布的 16:9 HTML PPT 及双层专用 JSON；如需交付原生 PowerPoint，支持解析企业 `.pptx/.potx` 母版并一键回填导出。

> 核心原则：**按工作流正向生成新产物，不把已有模板或参考 PPTX 当底稿直接修改。** 参考 `.pptx` 仅用于提取叙事结构、版式密度与视觉 DNA（配色/字体），最终 HTML 统一由内置零依赖脚本 `scripts/build_deck.py` 确定性生成。

## 适用场景

- 通过自然语言描述主题、受众与核心内容，从零生成一套结构清晰、高可读性的 16:9 离线 HTML PPT。
- 提供一份优秀参考 `.pptx`，希望提取其叙事节奏、版式骨架与主题配色进行结构化模仿，生成全新主题的演示文稿。
- 需要严格区分“屏幕精简展示（60–110 字）”与“完整演讲口播（`speakerNotes`）”，并支持 `P` 键双屏演讲者视图（当前页/下一页预览、实时改备注、计时、观众屏同步、黑/白/冻结屏、激光笔与红圈标注）。
- 需要在瑞士风、杂志风与极简强对比三套视觉体系间探索风格，或套用矩阵象限、漏斗图、对比计分卡、环形闭环图等商务/技术分析版式。
- 希望在浏览器中用 `E` 键可视化画布微调（改字、换风格、换色、调页序、复制/删页、撤销）并一键导出无工具栏纯净成品（HTML / PDF / JSON），或回填公司 `.pptx/.potx` 母版导出原生 PowerPoint。

## 自由组合与局部修改

用户给出现有稿、目标页和局部改动时，直接从该页 JSON 开始。按页码、位置、标题或块 ID 确认目标；多个区域都符合时，给出候选供点选。新稿可混用固定版式与组合页，按内容决定每块放在哪里。

**图片局部修改以当前验收稿为基准。** 「文字改掉」「不要这个文字了」与改字一起出现时，按替换处理。用户指定新文案时照用，已授权自由改写时按本页语境拟定。只有明确要求删字或无字版才可留空。「优化分辨率」按原图增清处理，保留构图、主色、图标和对应关系。需要重绘、换图或改版式时，先确认用户授权。

用户提供截图时，先识别指定裁区内的角色、顺序和连线方向，沿用用户指定的文案。支持的结构用可编辑块还原，字体、颜色、圆角从全稿主题继承；明确要求保留原貌时，裁剪指定区域并内嵌图片。超出现有结构能力时先说明可编辑范围，由用户选择简化或插图。

**跨版式分块悬浮提示（Hover Tooltip）**：当用户要求给图块增加悬浮提示信息时，禁止手改 HTML，统一通过 JSON 声明 + 脚本生成 + 校验器验真：
- `cycle-ring`（位图 `centerImage` 或矢量 `centerDiagram: "four-step"`）：设置 `centerHoverTips: true` 并为 `stages[]` 补充 `tip`（留空回退 `scope`），自动生成透明 SVG 四象限热区、气泡与外围卡片双向联动；
- `process-flow` 与 `matrix-2x2`：设置 `hoverTips: true` 或为 `steps[].tip` / `quadrants[].tip` 补充说明，自动生成 `.has-tip` 交互热区与 `.block-tooltip` 悬浮气泡（编辑模式 `E`、总览 `ESC` 与 PDF 打印时自动隐藏），由 `scripts/validate_deck.py` 确定性校验。

字段与示例见 [局部编排](references/local-composition.md)。交付前对比输入和输出 JSON，并用演示尺寸核对局部修改前后的画面。图片编辑同时核对新文案、输出像素尺寸和字区之外的画面。需要挪动选区以外内容时先展示方案。

## 标准正向生成工作流（6 步闭环）

### 第 1 步：解析参考 PPTX 结构与视觉 DNA（若用户提供了参考 `.pptx`）

若用户提供了参考 `.pptx` 用于学习结构与风格，**先运行固定脚本提取结构蓝图，绝不直接改动参考文件**：

```bash
python3 scripts/analyze_reference_pptx.py <reference.pptx> --output reference-blueprint.json
```

脚本零依赖解析 `theme1.xml`、`slides/slide*.xml` 与 `notesSlides/`，确定性输出：
- **视觉 DNA 与对比度预检**：主题主色（`accent1`）、背景纸色、标题/正文字体、推荐视觉体系（`swiss` / `magazine` / `minimal`），并自动计算主色在推荐纸底与白字上的 WCAG/APCA 对比度；若不达标，自动给出合规加深后的安全回退色 `recommended_accent_safe`。
- **叙事与版式指纹**：逐页标题、可见字数、卡片/表格/图表数量、是否含演讲备注，以及每页推荐映射的内置版式骨架。

> 区分两种 `.pptx` 输入：**参考 PPTX** 用于本步学习叙事与配色；**企业母版 `.pptx/.potx`** 仅用于第 6 步原生 PowerPoint 回填导出（两者可以是同一文件，也可分开提供）。

### 第 2 步：自然语言生成结构化大纲并确认（强制闸门）

结合用户的自然语言需求、背景资料与第 1 步生成的 `reference-blueprint.json`（如有），**先输出一份结构化大纲让用户拍板，确认前不写最终 JSON 或 HTML**：

- 每页大纲必须包含：**页码**、**叙事角色**（如封面/痛点/方案/证据/对比/路线图/拍板）、**标题即结论**（直接写核心观点而非中性名词）、**拟用骨架**（使用现有骨架或 compose 组合页；若有参考 PPTX，标明借鉴哪一页）、**核心要点/关键数字**，以及**待用户补充的真实数据或缺失信息**。
- 严格控制信息密度：规划每页屏幕可见字数在 60–110 字内，技术/数据页遵循 65/35 主副分栏与表格 `<= 5列×5行`（详见 `references/visual-theme-tokens.md`）。

### 第 3 步：确认视觉方向（按需出 16:9 效果图）

大纲确认后，与用户确认视觉体系（`swiss` / `magazine` / `minimal`）与主色调（`accent`）：

- 若直接沿用参考 `.pptx` 提取的配色与推荐风格，确认参数后可直接进入第 4 步，不必重复生图。
- 若用户希望探索全新风格、对比不同视觉方向或确认关键定制页版面，使用 `image_gen` 为代表性的 2–3 页生成 16:9 效果图，确认后再落代码。

### 第 4 步：生成双层专用 JSON（`slides.json`）

参照 `references/ppt-json-schema.md`，按确认后的大纲与视觉参数生成双层 `slides.json`：

- **屏幕展示层**：选用结构化骨架（`cover`、`cards-grid`、`process-flow`、`kpi-stepper`、`layered-arch`、`contrast-split`、`cycle-ring`、`matrix-2x2`、`funnel`、`scorecard`、`timeline-action`），用简洁图标名与短句呈现，杜绝大段正文。
- **演讲备注层**：每页必须完整填写 `speakerNotes`（`purpose`、`talk`、`transition`），将背景说明、明细数据与答疑预案统一下沉到备注层。

### 第 5 步：调用固定脚本确定性生成离线 HTML

**禁止手写前端样板或依赖外部 HTML 模板**，统一调用内置零依赖脚本 `scripts/build_deck.py` 生成全新 16:9 离线 HTML：

```bash
# 编辑版（含画布编辑 E 与控制栏）
python3 scripts/build_deck.py --json <slides.json> --output <deck.html> [--style swiss|magazine|minimal] [--accent #1d4ed8]

# 无工具栏纯净成品版（CI/脚本一键交付，移除 #editBar 与 #dock，保留 P 键双屏演讲者视图与悬浮提示）
python3 scripts/build_deck.py --json <slides.json> --output <presentation-final.html> --exported
```

生成的单文件 HTML 零外部依赖、双击 `file://` 即用，自动内置：

- **统一 `.slide` 契约与全屏铺满**：舞台区 `.card` `100%` 铺满视口，`ESC` 网格总览与 `@media print` 导出锁定 `1280x720`（16:9）等比缩放。
- **三套视觉体系实时切换**：`swiss`（瑞士国际主义）、`magazine`（电子杂志风）、`minimal`（极简强对比）与动态主题色派生。
- **独立停靠控制栏 `#dock`**：位于舞台下方绝不遮挡内容，全屏或导出成品后自动隐藏/移除。
- **双屏演讲者视图（按 `P` 键开启，导出纯净成品同样保留）**：
  - 当前页 + 下一页 16:9 实时预览：通过 `--vw: 12.8px; --vh: 7.2px;` 视口单位隔离 + `ResizeObserver` 自适应铺满，确保任意窗口比例下缩略图均清晰、零错位，并支持一键隐藏下一页预览以最大化当前页画面；
  - 右侧展示本页目的与可就地编辑、自动保存的口播草稿（支持 `A−`/`A+` 调字号）；
  - 一键打开独立观众屏窗口（`?mode=audience`），经 `BroadcastChannel` + `localStorage` + `postMessage` 三通道冗余同步翻页、风格与主题色；
  - **可选计时 / 倒计时 / 排练设置（默认关闭极简）**：默认隐藏计时栏以释放缩略图空间；需要时可点击顶部「计时 / 排练」按需开启正计时、倒计时（可设分钟数与超时标红）或排练模式（记录每页耗时），计时栏自带「× 关闭」按钮一键收起，亦可在 `slides.json` 顶层 `presenter` 字段预设默认行为；同时提供观众屏黑屏（`B`）/白屏（`W`）/冻结（`F`）与同步激光笔（`L`）/红圈标注（`C`、清除 `X`）。
- **增强可视化编辑画布（按 `E` 键开启）**：支持点击就地改字、撤销、调页序、复制/删页、换风格与主色，以及一键导出**无工具栏纯净 HTML**、**16:9 矢量 PDF** 与**同步 JSON**。

### 第 6 步：确定性脚本校验与多格式交付

交付前必须运行固定校验脚本，不依赖主观肉眼推测：

1. **HTML / JSON 确定性校验（必跑）**：
   - 编辑版校验：`python3 scripts/validate_deck.py <deck.html> --json <slides.json>`
   - 成品导出校验：`python3 scripts/validate_deck.py <presentation-final.html> --exported`
   - 自动检查：`.slide` 契约、JSON 与 `speakerNotes` 完整性、单页可见字数上限、**表格 `<= 5列×5行` 预算**、跨版式悬浮提示热区完整度、全屏铺满与 `1280x720` 总览/打印、双屏演讲者视图与观众屏同步模式、控制栏位于舞台外且导出成品零工具栏，以及按当前激活风格（`swiss`/`magazine`/`minimal`）纸底精确计算的 **WCAG 2.1 + APCA Lc** 双对比度。
2. **原生 `.pptx` 企业母版回填交付（可选，零外部依赖）**：
   - 解析母版槽位：`python3 scripts/inspect_pptx_layouts.py <template.pptx> --json`
   - 生成槽位映射：`python3 scripts/fill_pptx_from_layouts.py --template <template.pptx> --emit-mapping slot-mapping.json`
   - 回填导出原生 `.pptx`（覆盖全部 12 种版式含 `compose` 与 `rightBlocks`）：`python3 scripts/fill_pptx_from_layouts.py --template <template.pptx> --json <slides.json> --mapping slot-mapping.json --output <out.pptx>`

## 脚本与参考清单

- `scripts/analyze_reference_pptx.py`：零依赖参考 `.pptx` 逆向分析脚本（提取主题色板、字体、每页结构指纹、推荐骨架映射及主色对比度安全回退色，输出 `reference-blueprint.json`）。
- `scripts/build_deck.py`：零依赖通用 16:9 HTML PPT 构建脚本（11 种固定骨架 + `compose` 自由组合、三套视觉体系、跨版式悬浮提示、双屏演讲者视图、画布编辑、`--exported` 纯净成品模式，以及 `--inject` 幂等注入）。
- `scripts/validate_deck.py`：零依赖确定性 HTML/JSON 校验脚本（含 5×5 表格预算、悬浮提示完整度、双屏演讲者视图与按风格纸底精确计算的 WCAG 2.1 + APCA Lc 对比度校验）。
- `scripts/inspect_pptx_layouts.py`：零依赖企业 `.pptx/.potx` 母版 Layout 与 `placeholder idx` 坐标提取脚本。
- `scripts/fill_pptx_from_layouts.py`：零依赖企业母版槽位映射与原生 `.pptx` 一键回填导出脚本（覆盖全部 12 种版式与原生演讲者备注，内置 OOXML 打包器，可选配 MIT `python-pptx`）。
- `references/ppt-json-schema.md` & `references/visual-theme-tokens.md`：双层 JSON 结构与三套视觉体系规范。
- `examples/slides.json`：可独立构建的演示数据。

## 避坑指南

- **先确认大纲再生成**：自然语言需求或参考模仿必须先输出结构化大纲让用户确认，再生成 `slides.json` 与 HTML。
- **不直接改动参考文件**：参考 `.pptx` 只读分析提取蓝图，始终正向生成独立的新 JSON 与新 HTML。
- **零外部模板依赖**：严禁手写长段前端样板或引用外部 skill 模板，全部统一走 `scripts/build_deck.py`。
- **导出成品零工具栏**：导出纯净 HTML 须剥离 `#editBar`、`#dock` 和 `contenteditable`（同时保留 `P` 键双屏演讲者视图），并用 `--exported` 模式过脚本校验。

## 开源协议与商用合规（MIT License）

- 本技能所有文档、模板、前端脚本与 Python 工具均为独立原创实现，采用 **MIT License** 开源发布（见根目录 `LICENSE`），允许个人与企业自由使用、修改、分发与商业应用。
- 核心运行环境 **零第三方外部依赖**（仅使用浏览器原生 HTML/CSS/JS、Python 标准库，遵循 ECMA-376 OOXML、W3C WCAG 2.1、APCA 等开放标准）；如需增强原生 `.pptx` 渲染，可选配同样采用 MIT 协议的 `python-pptx`。
