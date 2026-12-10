# html-ppt-studio v2 去模板化架构方案与 Block JSON 协议（草案）

> **状态**：架构草案（待确认后再改造 `scripts/` 与 `SKILL.md`）
> **目标**：彻底摆脱“只能从固定整页模板中挑选”的限制，升级为 **「内置分析 → Block JSON 中间层（IR）→ 字体与图形动态拼接」** 的去模板化引擎，同时保留 16:9 确定性外壳、双屏演讲者视图、画布微调导出与 WCAG/APCA 自动校验。

---

## 1. 核心架构转变

| 维度 | v1 现状（模板驱动） | v2 目标（分析 + Block IR 驱动） |
| :--- | :--- | :--- |
| **页面组织方式** | 每页绑定 1 个固定 `layout` 模板（如 `cards-grid`、`funnel`） | 页面无固定模板，由容器（`grid` 或 `canvas`）自由拼接多个 `blocks[]` |
| **用户意图承接** | 需将想法强行塞进预设槽位 | 通过内置分析指令，将自然语言、泳道图需求或参考图片直接转成 Block JSON |
| **图形与文字渲染** | 纯 HTML 预设卡片 | 结构化图表走 **矢量 SVG + 主题字体**；视觉底图走 **无字底图 + JSON 坐标叠字** |
| **底座稳定性** | 脚本固化外壳与校验 | **保持不变**：画布比例、字体/色板令牌、双屏演讲者视图、画布编辑与校验全部留在确定性底座 |

### 分层架构（底座固化，内容区完全开放）

```text
[ 用户输入 ]
  ├── 零散想法 / 文档大纲 ──▶ 内置分析：叙事拆页 & Block 选型
  ├── 图形诉求（如泳道图）──▶ 内置分析：语义实体抽取（lanes / nodes / edges）
  └── 参考图片 / PPTX ─────▶ 内置分析：视觉分区坐标 & 字体色板逆向提取
                                      │
                                      ▼
                     [ 统一中间协议：Block JSON (ppt-deck.2) ]
                       ├── 屏幕层：composition (grid / canvas) + blocks[]
                       └── 讲者层：speakerNotes (purpose / talk / transition)
                                      │
                                      ▼
                   [ 确定性装配器 build_deck.py (v2 引擎) ]
                     ├── 原子内容渲染器（text / kpi / list / table / code）
                     ├── 语义图形渲染器（swimlane / flow / layers / matrix → 矢量 SVG）
                     ├── 视觉叠字拼接器（image-overlay → 无字底图 + 真实字体图层）
                     └── 固定底座（16:9 画布 / 主题令牌 / 双屏演讲者视图 P / 画布编辑 E / 导出）
                                      │
                                      ▼
                    [ 确定性校验器 validate_deck.py ]
             （Schema / WCAG+APCA 对比度 / 字数密度 / 坐标越界与重叠 / 白名单安全检查）
```

---

## 2. 内置分析命令设计（Built-in Analysis Commands）

不再要求用户手写 JSON 或挑选模板，而是在 Skill 工作流与脚本层提供 3 个内置分析入口，统一输出标准 Block JSON 供后续拼接：

1. **`analyze-ref`（参考图 / PPTX 结构分析）**
   - **输入**：用户提供的任意 PPT 截图、海报/网页参考图，或 `.pptx` 文件。
   - **分析输出**（`reference-blueprint.json`）：
     - 视觉令牌：`accent`、`paper`、`ink`、建议字体栈与圆角风格；
     - 页面分区坐标：`zones[]`（归一化 `0–100` 百分比 `x, y, w, h` 与角色 `title / visual / callout / footer`）；
     - 叠字锚点：若参考图是“视觉图 + 内置文字”，输出 `image-overlay` 所需的文字框坐标、对齐方式与字号层级。
2. **`analyze-diagram`（语义图形分析，如泳道图/架构图）**
   - **输入**：自然语言描述（如“画一个产品-研发-交付的订单履约泳道图”）或流程文本。
   - **分析输出**（独立可引用的 `diagram-block.json`）：
     - 自动识别图形类型（`diagram:swimlane` / `diagram:flow` / `diagram:layers` / `diagram:matrix`）；
     - 产出纯语义结构（角色泳道、节点、流转条件、异常分支），不写死像素坐标，交由渲染器按主题字体自动排布。
3. **`analyze-outline`（想法拆页与块组合）**
   - **输入**：用户模糊想法、会议纪要或技术文档。
   - **分析输出**：分镜草案（每页 1 句核心结论 + 建议拼接的 Block 组合 + 屏幕字数预算 + 讲者备注要点），经用户确认后装配为完整 `slides.json`。

---

## 3. Block JSON 协议规范（`schemaVersion: "ppt-deck.2"`）

### 3.1 顶层结构

```json
{
  "schemaVersion": "ppt-deck.2",
  "deckTitle": "演示文稿标题",
  "theme": {
    "style": "swiss",
    "accent": "#1d4ed8",
    "paper": "#fafaf8",
    "ink": "#0f172a",
    "muted": "#475569",
    "fontStack": {
      "display": "\"PingFang SC\", \"Noto Sans SC\", \"Inter\", sans-serif",
      "body": "\"PingFang SC\", \"Noto Sans SC\", \"Inter\", sans-serif",
      "mono": "\"JetBrains Mono\", \"SF Mono\", monospace"
    },
    "aspectRatio": "16:9"
  },
  "headerTag": "顶部页眉短标签",
  "blockLibrary": {
    "shared-vuln-swimlane": {
      "type": "diagram:swimlane",
      "direction": "horizontal",
      "lanes": []
    }
  },
  "slides": []
}
```

> **`blockLibrary` 复用机制**：分析命令生成的独立图形块或叠字块可注册在 `blockLibrary`（或外部 `.block.json` 文件），在任意页面通过 `{"ref": "shared-vuln-swimlane", "span": ...}` 直接引用拼接。

---

### 3.2 单页容器协议（两种自由排版模式）

每一页不再指定固定 `layout`，而是声明 `composition`：

#### 模式 A：`grid`（12 列弹性网格，适合 80% 常规混排）

```json
{
  "id": "slide-02",
  "kicker": "02 · 跨团队协同",
  "title": "大客户定制交付跨部门泳道协同流程",
  "composition": {
    "mode": "grid",
    "columns": 12,
    "rows": 6,
    "gap": "16px"
  },
  "blocks": [
    {
      "id": "b1",
      "span": { "col": [1, 9], "row": [1, 7] },
      "type": "diagram:swimlane",
      "data": { "...": "..." }
    },
    {
      "id": "b2",
      "span": { "col": [9, 13], "row": [1, 4] },
      "type": "kpi",
      "data": { "value": "24h", "label": "关键工单响应 SLA" }
    },
    {
      "id": "b3",
      "span": { "col": [9, 13], "row": [4, 7] },
      "type": "list",
      "data": { "title": "关键节点", "items": ["需求确认", "自动化联调", "客户验收"] }
    }
  ],
  "speakerNotes": {
    "purpose": "讲清售前、研发、交付三方在大客户上线闭环中的职责边界。",
    "talk": ["补充 SLA 与例外审批机制。"],
    "transition": "接下来看这套协同在系统层面的技术落点。"
  }
}
```

#### 模式 B：`canvas`（归一化 0–100 百分比自由画布，适合参考图复刻与精准叠字）

```json
{
  "id": "slide-03",
  "composition": {
    "mode": "canvas",
    "coordUnit": "percent"
  },
  "blocks": [
    {
      "id": "bg-visual",
      "box": { "x": 0, "y": 0, "w": 100, "h": 100, "z": 1 },
      "type": "image-overlay",
      "data": { "...": "..." }
    },
    {
      "id": "callout-card",
      "box": { "x": 64, "y": 22, "w": 30, "h": 48, "z": 2 },
      "type": "list",
      "data": { "title": "核心结论", "items": ["..."] }
    }
  ],
  "speakerNotes": { "purpose": "...", "talk": ["..."], "transition": "..." }
}
```

---

### 3.3 四大类标准 Block 定义

#### 1. 原子内容块（Primitive Blocks）

| `type` | 用途 | 核心字段 |
| :--- | :--- | :--- |
| `text` | 标题、副标题、结论段、引用、徽章 | `role` (`display`/`heading`/`body`/`quote`/`badge`), `content`, `align` |
| `kpi` | 核心指标大数字 | `value`, `unit`, `label`, `trend`, `accent` |
| `list` | 要点、步骤、勾选清单 | `title`, `variant` (`bullet`/`numbered`/`check`), `items[]` |
| `table` | 对比计分卡、参数表 | `headers[]`, `rows[][]`, `highlightCol` |
| `code` | 命令、配置、代码片段 | `lang`, `code`, `caption` |

#### 2. 语义图形块（Semantic Diagram Blocks → 矢量 SVG + 主题字体）

渲染器根据语义数据自动计算节点宽高、折线路由和字号，字体与配色直接继承 `theme`，保证文字 100% 清晰且支持画布内双编辑。

**示例：泳道图（`diagram:swimlane`）**

```json
{
  "type": "diagram:swimlane",
  "data": {
    "direction": "horizontal",
    "lanes": [
      { "id": "sec", "label": "安全团队", "tone": "accent" },
      { "id": "dev", "label": "研发团队", "tone": "neutral" },
      { "id": "ops", "label": "运维发布", "tone": "neutral" }
    ],
    "nodes": [
      { "id": "n1", "lane": "sec", "col": 1, "label": "SCA 检出高危", "kind": "start" },
      { "id": "n2", "lane": "dev", "col": 2, "label": "升级依赖版本", "kind": "task" },
      { "id": "n3", "lane": "sec", "col": 3, "label": "复扫验真", "kind": "decision" },
      { "id": "n4", "lane": "ops", "col": 4, "label": "灰度上线", "kind": "end" }
    ],
    "edges": [
      { "from": "n1", "to": "n2", "label": "自动派单" },
      { "from": "n2", "to": "n3", "label": "提交 PR" },
      { "from": "n3", "to": "n4", "label": "通过" },
      { "from": "n3", "to": "n2", "label": "驳回", "style": "dashed" }
    ]
  }
}
```

第一期可扩展的同类语义图形块：`diagram:flow`（流程/状态图）、`diagram:layers`（分层架构图）、`diagram:matrix`（2x2 象限图）。

#### 3. 视觉底图与字体叠字块（`image-overlay`）

专门解决**“用户给参考图片实例 → 避免生图模型画糊中文 → 按 JSON 坐标用真实字体拼接带内置文字的图片”**的场景：

```json
{
  "type": "image-overlay",
  "data": {
    "src": "./assets/clean-bg.png",
    "fit": "cover",
    "alt": "无字视觉底图",
    "exportable": true,
    "overlays": [
      {
        "id": "ov-title",
        "box": { "x": 8, "y": 14, "w": 42, "h": 18 },
        "text": "零信任治理全景",
        "fontRole": "display",
        "fontSize": 36,
        "fontWeight": 700,
        "color": "#ffffff",
        "align": "left"
      },
      {
        "id": "ov-tag-1",
        "box": { "x": 58, "y": 40, "w": 24, "h": 10 },
        "text": "CI 门禁拦截",
        "fontRole": "body",
        "fontSize": 18,
        "color": "#0f172a",
        "bgChip": "rgba(255,255,255,0.92)",
        "radius": 8,
        "align": "center"
      }
    ]
  }
}
```

- **展示态**：HTML 内直接用真实 Web/系统字体渲染文字图层，支持 `E` 画布模式下直接改字与微调位置。
- **出图态（可选）**：借助 `<svg><foreignObject>` 或脚本/浏览器 Canvas，可将「无字底图 + 真实字体图层」一键合成导出为带清晰内置文字的 PNG/SVG。

#### 4. 受控矢量扩展块（`custom-svg`）

当遇到极少数非标图形（如特殊拓扑、定制信息图）时，允许单块直接嵌入带主题 CSS 变量（`var(--accent)`、`var(--ink)`、`var(--paper)`）的纯 SVG 代码，由校验器执行标签白名单（禁止 `<script>` / 外链事件）与 `viewBox` 检查。

---

## 4. 校验机制升级（`validate_deck.py` v2）

去模板化之后，校验脚本承担“防崩坏守门员”角色：

1. **协议校验**：检查 `schemaVersion`、`composition` 模式、`blocks[]` 必填字段与 `blockLibrary` 引用有效性。
2. **几何防重叠 / 防越界**：
   - `grid` 模式检查 `col / row` 区间是否在 `1..13` / `1..N` 内且无意外重叠；
   - `canvas` 模式与 `image-overlay.overlays` 检查 `x + w <= 100`、`y + h <= 100`，并提示非故意重叠的文字块。
3. **可读性与对比度**：保留现有 WCAG + APCA 对比度校验（同时覆盖 `image-overlay` 带 `bgChip` 时的前景色/背景色校验）以及单页字数密度阈值。
4. **安全与底座完整性**：验证 `custom-svg` 白名单，确保双屏演讲者视图（`#presenterOverlay`、`?mode=audience`）与编辑导出底座完整。

---

## 5. 分期改造路线（确认设计后执行）

- **Phase 1（核心引擎）**：升级 `build_deck.py` 支持 `ppt-deck.2`（同时向下兼容 `ppt-deck.1`），实现 `grid` / `canvas` 容器、5 种原子块、`diagram:swimlane` 矢量渲染器与 `image-overlay` 字体叠字拼接器，并跑通 1 个新 demo。
- **Phase 2（内置分析与工作流）**：扩展 `analyze_reference_pptx.py` 与图片参考分析规范，输出 `reference-blueprint.json`；同步更新 `SKILL.md`，将默认生成路径切换为「分析 → Block JSON → 动态拼接」。
- **Phase 3（校验与画布交互增强）**：升级 `validate_deck.py` 的几何与叠字校验；在 `E` 编辑画布中增加对 `image-overlay` 叠字框的拖拽定位与单图导出（PNG/SVG）。

---

## 6. 改造前待确认的 3 个设计决策

1. **向下兼容策略**：`build_deck.py` 是保留对旧版 `ppt-deck.1`（11 套内置模板）的兼容作为快捷方式，还是彻底移除旧模板只保留 `ppt-deck.2`？
2. **“带字图片”导出诉求**：`image-overlay` 和 `diagram:swimlane` 是主要在 HTML PPT 里实时矢量/DOM 渲染，还是需要额外支持一键导出为独立 PNG/SVG 文件（方便贴到文档或传统 PPT）？
3. **Phase 1 首批图形块范围**：除了**泳道图（`diagram:swimlane`）**和**参考图叠字（`image-overlay`）**，第一期是否一并纳入**分层架构图（`diagram:layers`）**和**流程图（`diagram:flow`）**？
