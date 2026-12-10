# MIT 开源图表与动效库选型及扩展规范

`html-ppt-studio` 核心运行环境坚持 **MIT 开源可商用 + 离线单文件 `file://` 可用 + 打印矢量清晰**。
为此，内置了零依赖的 **纯 SVG 图表引擎（`engine: "svg"`）** 与 **CSS Keyframes 动效引擎（`engine: "css"`）** 作为默认引擎；当需要更复杂的交互图表或时间轴动效时，仅允许接入以下经核验的 **纯 MIT 协议** 开源库。

## 一、推荐接入的 MIT 开源库（已核验协议）

| 能力域 | 开源库 | 开源协议 | 适用场景 | 接入方式 |
| :--- | :--- | :---: | :--- | :--- |
| **默认图表（内置）** | 内置零依赖 SVG Chart (`build_deck.py`) | **MIT** | 柱状图、横向条形图、折线图、环形占比图；离线秒开、PDF 打印矢量无损 | `blocks[].type: "chart"`，`engine: "svg"`（默认） |
| **高级交互图表（可选）** | [Chart.js](https://github.com/chartjs/Chart.js) (v4.x) | **MIT** | 需要复杂 Canvas 悬浮交互、雷达图、散点图或混合坐标系 | `engine: "chartjs"`，本地 vendor `chart.umd.min.js` 或在线加载 |
| **默认动效（内置）** | 内置零依赖 CSS Motion (`build_deck.py`) | **MIT** | 翻页入场（`fade-up`、`stagger`、`zoom-in`、`slide-left`、`pop-kpi`），自动兼容 `prefers-reduced-motion` 与 PDF 打印归零 | `slide.motion` / `block.motion`，`engine: "css"`（默认） |
| **高级编排动效（可选）** | [Anime.js](https://github.com/juliangarnier/anime) (v3/v4/v5) | **MIT** | 需要复杂 SVG 路径绘制、数字滚动计数或自定义时间轴编排 | `engine: "animejs"`，本地 vendor `anime.umd.min.js` |

## 二、禁止引入的非 MIT 常见“误以为 MIT”库（商用合规避坑）

| 开源库 | 实际协议 | 为何不引入 |
| :--- | :--- | :--- |
| **ApexCharts** | Dual License（社区版限年营收/预算 < $2M，超额或 OEM 需付费商用许可） | 非纯 MIT，企业商用存在授权风险 |
| **Animate.css (v4+)** | Hippocratic License 2.1（非 OSI 标准自由协议） | 含附加限制条款，不兼容纯 MIT 分发 |
| **GSAP** | GreenSock Standard License | 专有协议，非 MIT |
| **Apache ECharts** | Apache-2.0 | 虽允许商用，但非 MIT 且单文件体积偏大（>1MB） |

## 三、JSON 声明契约

### 1. 图表块（`type: "chart"`，可用于 `compose.blocks[]` 与 `contrast-split.rightBlocks[]`）

```json
{
  "id": "blk-q3-trend",
  "type": "chart",
  "span": 2,
  "title": "Q3 全球月度净增 ARR 趋势",
  "chartType": "bar",
  "engine": "svg",
  "unit": "个",
  "showValues": true,
  "labels": ["7月", "8月", "9月"],
  "series": [
    { "name": "高危修复", "values": [32, 58, 84] },
    { "name": "中危修复", "values": [45, 62, 71] }
  ]
}
```

- `chartType`：`"bar"` | `"horizontal-bar"` | `"line"` | `"donut"`
- `engine`：`"svg"`（默认，零外部依赖、矢量 PDF 无损） | `"chartjs"`（自动挂载 Chart.js Canvas 配置并在无运行时自动回退 SVG）

### 2. 声明式动效（`slide.motion` 或 `blocks[].motion`）

```json
"motion": {
  "preset": "stagger",
  "durationMs": 450,
  "staggerMs": 70,
  "engine": "css"
}
```

- `preset`：`"none"` | `"fade-up"` | `"stagger"` | `"zoom-in"` | `"slide-left"` | `"pop-kpi"`
- `durationMs`：`150–1200`（默认 `420`）
- `staggerMs`：`0–300`（默认 `70`）
- 安全护栏：编辑态（`E`）、总览态（`ESC`）、PDF 打印（`@media print`）与系统减弱动态（`prefers-reduced-motion: reduce`）自动禁用动效，确保零遮挡、零空白打印。
