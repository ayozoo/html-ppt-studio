# PPT 双层专用 JSON 结构参考

创建 PPT 专用 JSON 时，将“屏幕精简展示”与“演讲者详细备注”严格分层，兼顾画面清爽与演讲信息完整。

## 顶层结构

```json
{
  "schemaVersion": "ppt-deck.1",
  "sourceMaster": "path/to/source-slides.json",
  "deckTitle": "演示文稿标题",
  "theme": {
    "family": "swiss",
    "preset": "light-grid",
    "accent": "<主色HEX>",
    "paper": "<背景色HEX>",
    "aspectRatio": "16:9"
  },
  "headerTag": "顶部页眉短标签",
  "charBudget": {
    "targetVisibleCharsPerSlide": "60-110",
    "policy": "屏幕仅保留核心结论、关键指标、视觉节点与行动项；详细说明统一下沉至 speakerNotes。"
  },
  "presenter": {
    "timerMode": "off",
    "countdownMinutes": 15,
    "rehearsal": false,
    "showNextSlide": true
  },
  "slides": []
}
```

> `presenter` 为可选字段（默认 `timerMode: "off"`、`rehearsal: false` 极简无计时栏，`showNextSlide: true`）；演讲者也可在视图顶部「计时 / 排练」中实时切换正计时（`stopwatch`）、倒计时（`countdown`）、排练模式或点击计时栏「× 关闭」。

## 通用版面组件模式

按页面表达目的选择合适的结构化布局，避免全篇堆砌纯文字列表：

1. **封面页（`cover`）**：主标题（24 字内）+ 1 句副标题 + 3 个底部核心亮点标签 + 页脚信息。
2. **多列卡片（`cards-grid`）**：3 到 4 列并列卡片，每张仅含标签、图标、4 到 6 字标题与 1 句短说明。
3. **横向流程（`process-flow`）**：4 到 5 个横向串联节点（图标 + 短标题 + 短副标题）+ 底部状态摘要条；可选 `hoverTips: true` 与 `steps[].tip` 启用节点悬浮提示。
4. **指标与进度双栏（`kpi-stepper`）**：左侧 2 到 3 个大号视觉 KPI 指标 + 底部边界注记；右侧纵向阶段进度条与状态徽章。
5. **分层架构（`layered-arch`）**：3 列层级卡片（图标 + 定位 + 2 个短标签）+ 底部端到端流向条。
6. **左右对照（`contrast-split`）**：左侧双栏对比面板（如剥离 vs 保留、现状 vs 目标，每侧不超过 3 条）+ 右侧编号优先级条（或通过 `rightBlocks` 局部替换为 `text`/`image`/`swimlane` 组合块）。
7. **环形闭环图（`cycle-ring`）**：中心循环环与外围说明卡片。可用内置 SVG（含 `centerDiagram: "four-step"`），也可传入裁好的环形图片（`centerImage`）并在四角编排说明；支持 `centerMotion: "float-in"` 入场动效，以及 `centerHoverTips: true` + `stages[].tip` 分块悬浮提示与卡片双向联动。字段见[局部编排](local-composition.md)。
8. **2×2 矩阵象限（`matrix-2x2`）**：4 个优先级/战略象限（`tag`、`title`、`items[]`、`highlight`）+ `xAxis`/`yAxis` + 底部 `takeaway`；可选 `hoverTips: true` 与 `quadrants[].tip` 启用象限悬浮提示。
9. **转化漏斗（`funnel`）**：65/35 分栏，左侧 3–4 层漏斗条（`label`、`value`、`rate`、`pct`）+ 右侧归因洞察卡。
10. **对比计分卡（`scorecard`）**：多方案对比表格（`options[]`、`rows[]`、`verdict`），严格受控在 **≤ 5 列 × 5 数据行** 内并由校验脚本强制检查。
11. **时间轴与行动框（`timeline-action`）**：上半部 3 阶段横向里程碑时间轴 + 下半部醒目编号行动/确认事项框。
12. **自由组合页（`compose`）**：通过 `blocks[]` 自由编排 `text`、`image`、`swimlane`（含回退箭头 `return`）等主题化可编辑块，详见[局部编排](local-composition.md)。

## 每页必备的演讲者备注（`speakerNotes`）

```json
"speakerNotes": {
  "purpose": "本页 1 句话演讲目的。",
  "talk": [
    "口播要点 1：补充屏幕省略的背景、数据与细节。",
    "口播要点 2：说明前提边界与答疑预案。"
  ],
  "transition": "衔接下一页的 1 句过渡语。"
}
```

## 区块级样式微调（`styleOverrides`，可选）

支持在**单页命名区域**（`slide.styleOverrides.title` / `subtitle` / `kicker` / `body`）或**自由组合块**（`blocks[].styleOverrides` / `rightBlocks[].styleOverrides`）上声明局部样式覆盖，兼顾 HTML 精准渲染、WCAG/APCA 确定性门禁校验与企业 PPTX 母版原生回填：

```json
"styleOverrides": {
  "fontFamily": "serif",
  "fontSize": 38,
  "bold": true,
  "italic": false,
  "color": "#0f172a",
  "lineHeight": 1.24,
  "letterSpacing": 0.5,
  "padding": 12,
  "align": "center",
  "offsetX": 16,
  "offsetY": -8,
  "zIndex": 2
}
```

| 字段 | 类型与安全范围 | HTML 渲染映射 | PPTX 母版回填映射 |
| :--- | :--- | :--- | :--- |
| `fontFamily` | `"sans"` \| `"serif"` \| `"mono"` | `--font-sans` / `Songti SC` / `ui-monospace` | `PingFang SC` / `Songti SC` / `SF Mono` |
| `fontSize` | `10`–`96`（px） | `font-size: <N>px` | `round(N * 0.75)` pt（OOXML `sz`） |
| `bold` / `italic` | `boolean` | `font-weight` / `font-style` | `<a:rPr b="1" i="1"/>` |
| `color` | `#RRGGBB`（自动跑 WCAG+APCA 门禁） | `color: #RRGGBB` | `<a:solidFill><a:srgbClr/></a:solidFill>` |
| `lineHeight` | `1.0`–`2.5` | `line-height: <N>` | `<a:lnSpc><a:spcPct/></a:lnSpc>` |
| `letterSpacing` | `-4`–`20`（px） | `letter-spacing: <N>px` | 保留于 JSON |
| `padding` | `0`–`64`（px） | `padding: <N>px` | 保留于 JSON |
| `align` | `"left"` \| `"center"` \| `"right"` | `text-align` | `<a:pPr algn="l\|ctr\|r"/>` |
| `offsetX` / `offsetY` | `-480`–`480`（1280×720 px） | `transform: translate(Xpx, Ypx)` | `<a:xfrm><a:off x+dx y+dy/></a:xfrm>`（`1px = 9525 EMU`） |
| `zIndex` | `0`–`50`（整数） | `z-index: <N>` | 保留于 JSON |
