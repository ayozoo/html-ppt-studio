---
name: html-ppt-studio
description: 16:9 离线交互式 HTML PPT 正向生成与交付工作台（MIT 开源可商用）。支持四大输入入口（许愿式自然语言、Markdown 稿件直转、参考 PPTX 拆解、既存 HTML 风格提取）、主动引导选型、六套开源视觉体系（瑞士风/杂志风/极简强对比/暗夜发布会/学术研究/暖灰便当）、零依赖 SVG 图表与声明式动效（可选配 MIT Chart.js / Anime.js）、多行业开源模版画廊、区块级原子修订与 styleOverrides、双屏演讲者视图、画布编辑与纯净导出、企业 PPTX/POTX 母版回填，以及 WCAG+APCA 确定性校验。
allowed-tools: client image_gen
---
# HTML PPT Studio（16:9 离线演示文稿正向生成工作台）

按**标准化正向生成工作流**，从自然语言想法、Markdown 稿件、参考 `.pptx` 或既存 `.html` 出发，确定性生成全屏铺满、支持离线直接打开演示（`file://`）、内置零依赖 SVG 图表、声明式动效、双屏演讲者视图与可视化编辑画布的 16:9 HTML PPT 及双层专用 JSON；如需交付原生 PowerPoint，支持解析企业 `.pptx/.potx` 母版并一键回填导出。

> 核心原则：**按工作流正向生成新产物，不把已有模板或参考 PPTX 当底稿直接修改。** 参考 `.pptx` / `.html` 仅用于提取叙事结构、版式密度与视觉 DNA（配色/字体），最终 HTML 统一由内置零依赖脚本 `scripts/build_deck.py` 确定性生成。

## 首轮主动引导清单（给用户更清晰的选项）

当用户首次提出做 PPT、改稿或仅给出一句宽泛需求时，**先主动呈现简明选型提示，再进入大纲确认**（若用户已明确指定某项，直接沿用、不重复追问）：

1. **确认输入方式（4 选 1）**：
   - **许愿式自然语言**：一句话给出主题、受众、页数和核心观点，由技能生成大纲并起稿；
   - **Markdown 文档直转**：直接提供 `.md` 稿件，调用 `scripts/parse_markdown_to_outline.py` 自动拆页、抽表并把长段落沉入演讲备注；
   - **参考 PPTX 模仿**：提供优秀 `.pptx`，调用 `scripts/analyze_reference_pptx.py` 提取结构指纹与视觉 DNA；
   - **既存 HTML 风格提取**：提供喜欢的 `.html` 页面/旧版演示，调用 `scripts/analyze_reference_html.py` 提取配色与版式基因。
2. **推荐视觉风格与开源模版（6 套内置风格 + `templates/gallery.json` 画廊）**：
   - `swiss`（瑞士国际主义，默认 `#1d4ed8`）：经营复盘、季度汇报、架构方案；
   - `magazine`（电子杂志风，默认 `#9f1239`）：品牌叙事、年度趋势、设计提案；
   - `minimal`（极简强对比，默认 `#1d4ed8`）：董事会决策、战略拍板、投资路演；
   - `pitch-dark`（暗夜发布会，默认 `#38bdf8`）：新品发布会、硬件/AI Keynote、大屏演讲；
   - `academic`（学术研究报告，默认 `#166534`）：行业白皮书、政策研究、科研答辩；
   - `bento-warm`（暖灰便当卡片，默认 `#c2410c`）：SaaS 增长复盘、产品路线图、运营月报。
   - 若用户尚未决定版面，可主动推荐直接参考 `templates/gallery.json` 中的多行业样板（SaaS 增长复盘、智能穿戴发布会、城市光储研究报告）。
3. **图表与动效搭配建议**：
   - **数据可视化（`type: "chart"`）**：趋势用 `line`，分项对比用 `bar` / `horizontal-bar`，构成占比用 `donut`；默认零依赖内联 SVG，离线 `file://` 和 PDF 打印均 100% 矢量清晰（如需交互增强，按 `references/mit-libraries-and-extensions.md` 挂载 MIT 协议的 `Chart.js`）。
   - **声明式动效（`motion`）**：封面/单页结论用 `fade-up` 或 `zoom-in`，多卡片/象限/漏斗用 `stagger`，关键指标页用 `pop-kpi`，切换重点模块用 `slide-left`，正式/打印优先场景用 `none`（编辑模式、网格总览、演讲者缩略图与 PDF 打印自动静止）。
4. **缺口数据主动提示**：
   - 输出大纲时，明确标出「哪些数据已有、哪些关键数字/口径待用户补充」，绝不静默编造真实业务指标。

## 自由组合与局部修改

用户给出现有稿、目标页和局部改动时，直接从该页 JSON 开始，优先使用 `scripts/patch_slide.py` 执行原子修订（改标题、增删块、设动效、设置区块级 `styleOverrides` 字体/字号/颜色/间距/偏移），避免整份重写引发漂移。

**图片局部修改以当前验收稿为基准。** 「文字改掉」「不要这个文字了」与改字一起出现时，按替换处理。用户指定新文案时照用，已授权自由改写时按本页语境拟定。只有明确要求删字或无字版才可留空。「优化分辨率」按原图增清处理，保留构图、主色、图标和对应关系。需要重绘、换图或改版式时，先确认用户授权。

**跨版式分块悬浮提示（Hover Tooltip）**：禁止手改 HTML，统一通过 JSON 声明 + 脚本生成 + 校验器验真：
- `cycle-ring`（位图 `centerImage` 或矢量 `centerDiagram: "four-step"`）：设置 `centerHoverTips: true` 并为 `stages[]` 补充 `tip`；
- `process-flow` 与 `matrix-2x2`：设置 `hoverTips: true` 或为 `steps[].tip` / `quadrants[].tip` 补充说明。

字段与示例见 [局部编排](references/local-composition.md) 与 [MIT 扩展库指南](references/mit-libraries-and-extensions.md)。

## 标准正向生成工作流（6 步闭环）

### 第 1 步：多源入口解析（按输入类型选用脚本）

- **参考 `.pptx`**：`python3 scripts/analyze_reference_pptx.py <reference.pptx> --output reference-blueprint.json`
- **既存 `.html`**：`python3 scripts/analyze_reference_html.py <reference.html> --output reference-blueprint.json`
- **Markdown 稿件**：`python3 scripts/parse_markdown_to_outline.py <draft.md> --output slides.json --outline-md outline.md`
- 三个解析脚本均零外部依赖，自动完成结构拆分、视觉 DNA 提取及主色 WCAG/APCA 对比度安全回退计算。

### 第 2 步：输出结构化大纲与缺失数据清单（强制闸门）

结合用户输入与第 1 步蓝图，**先输出结构化大纲让用户拍板，确认前不写最终 JSON 或 HTML**：

- 每页标明：**页码**、**叙事角色**、**标题即结论**、**拟用骨架/图表/动效**、**屏幕核心要点（60–110 字）**，以及**待补充的真实数据或口径**。
- 严格遵守信息密度红线：单页可见字数 `<= 160` 字、表格 `<= 5列×5行`（详见 `references/visual-theme-tokens.md`）。

### 第 3 步：确认视觉方向（6 套风格 / 模版画廊 / 按需效果图）

大纲确认后，与用户确认视觉体系（`swiss` / `magazine` / `minimal` / `pitch-dark` / `academic` / `bento-warm`）、主色调（`accent`）与动效节奏；如需探索全新定制视觉，可用 `image_gen` 为代表性的 2–3 页生成 16:9 效果图。

### 第 4 步：生成或原子修订双层专用 JSON（`slides.json`）

参照 `references/ppt-json-schema.md`，生成或修订双层 `slides.json`：

- **屏幕展示层**：混用 11 种固定骨架（`cover`、`cards-grid`、`process-flow`、`kpi-stepper`、`layered-arch`、`contrast-split`、`cycle-ring`、`matrix-2x2`、`funnel`、`scorecard`、`timeline-action`）与 `compose` 自由组合页；支持 `type: "chart"` 矢量图表块、`motion` 声明式动效以及区块级 `styleOverrides`。
- **演讲备注层**：每页必须完整填写 `speakerNotes`（`purpose`、`talk`、`transition`），将背景说明、明细数据与答疑预案下沉到备注层。
- **局部原子修订**：`python3 scripts/patch_slide.py --json slides.json --slide <id|index> [--set-title ...] [--set-motion stagger] [--block <id> --set-style '{"color":"#0f172a","offsetY":-4}']`

### 第 5 步：调用固定脚本确定性生成离线 HTML

**禁止手写前端样板或依赖外部 HTML 模板**，统一调用内置零依赖脚本 `scripts/build_deck.py`：

```bash
# 编辑版（含画布编辑 E、6 套风格切换与底部控制栏）
python3 scripts/build_deck.py --json <slides.json> --output <deck.html> [--style swiss|magazine|minimal|pitch-dark|academic|bento-warm] [--accent #1d4ed8]

# 无工具栏纯净成品版（剥离 #editBar 与 #dock，保留 P 键双屏演讲者视图、图表、动效与悬浮提示）
python3 scripts/build_deck.py --json <slides.json> --output <presentation-final.html> --exported
```

生成的单文件 HTML 零外部依赖、双击 `file://` 即用，内置全屏铺满、`ESC` 1280×720 网格总览、`P` 键双屏演讲者视图（当前页/下一页预览、实时改备注、按需开启计时/排练、黑/白/冻结屏、同步激光笔/红圈）、`E` 键画布编辑与一键导出（纯净 HTML / 16:9 矢量 PDF / 同步 JSON）。

### 第 6 步：确定性脚本校验与多格式交付

1. **HTML / JSON 确定性校验（必跑）**：
   - 编辑版：`python3 scripts/validate_deck.py <deck.html> --json <slides.json>`
   - 纯净成品版：`python3 scripts/validate_deck.py <presentation-final.html> --exported`
   - 自动校验：`.slide` 契约、双层 `speakerNotes`、单页字数与 5×5 表格预算、图表块数据与类型、动效预设合法性、悬浮提示热区、双屏演讲者视图、纯净导出零工具栏，以及按 6 套风格纸底与反白字（含 `pitch-dark` 暗色模式）精确计算的 **WCAG 2.1 + APCA Lc** 双对比度。
2. **原生 `.pptx` 企业母版回填交付（可选，零外部依赖）**：
   - 解析母版：`python3 scripts/inspect_pptx_layouts.py <template.pptx> --json`
   - 生成映射：`python3 scripts/fill_pptx_from_layouts.py --template <template.pptx> --emit-mapping slot-mapping.json`
   - 回填导出：`python3 scripts/fill_pptx_from_layouts.py --template <template.pptx> --json <slides.json> --mapping slot-mapping.json --output <out.pptx>`

## 脚本、模版与参考清单

- `scripts/parse_markdown_to_outline.py`：零依赖 Markdown 稿件转结构化大纲与双层 `slides.json` 草案脚本。
- `scripts/analyze_reference_pptx.py`：零依赖参考 `.pptx` 结构指纹与视觉 DNA 提取脚本。
- `scripts/analyze_reference_html.py`：零依赖既存 `.html` 视觉基因、风格匹配与 WCAG/APCA 对比度分析脚本。
- `scripts/patch_slide.py`：零依赖原子 JSON 修订脚本（改标题、增删块、设动效、区块级 `styleOverrides`）。
- `scripts/build_deck.py`：零依赖 16:9 HTML PPT 构建引擎（12 种版式、6 套视觉体系、SVG 图表、声明式动效、双屏演讲者视图、画布编辑与 `--exported` / `--inject`）。
- `scripts/validate_deck.py`：零依赖确定性 HTML/JSON 质量与对比度校验脚本。
- `scripts/inspect_pptx_layouts.py` & `scripts/fill_pptx_from_layouts.py`：零依赖企业 `.pptx/.potx` 母版解析与原生回填导出工具。
- `templates/gallery.json` + `templates/*.json`：6 套开源风格索引与 3 套多行业可直接构建的演示样板（SaaS 增长复盘、智能硬件发布会、城市光储研究报告）。
- `references/ppt-json-schema.md`、`references/visual-theme-tokens.md`、`references/local-composition.md`、`references/mit-libraries-and-extensions.md`。

## 开源协议与商用合规（MIT License）

- 本技能所有文档、模版、前端引擎与 Python 工具均为独立原创实现，采用 **MIT License** 开源发布（见根目录 `LICENSE`），允许个人与企业自由使用、修改、分发与商业应用。
- 核心运行环境 **零第三方外部依赖**；如需扩展交互式图表或时间轴动效，仅推荐使用经核验的 **MIT 协议**开源库（`Chart.js`、`Anime.js`、`Frappe Charts`，可选配 Python `python-pptx`），严格排除双协议/非 MIT 库（如 ApexCharts、Animate.css v4+、GSAP、ECharts），详见 `references/mit-libraries-and-extensions.md`。
