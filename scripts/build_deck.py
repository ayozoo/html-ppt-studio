#!/usr/bin/env python3
"""
Zero-dependency 16:9 HTML PPT builder & Presenter View injector (MIT License).

Modes:
  1. Build full offline 16:9 HTML PPT from double-layer JSON:
     python3 scripts/build_deck.py --json slides.json --output deck.html [--style swiss|magazine|minimal|pitch-dark|academic|bento-warm] [--accent #1d4ed8]

  2. Inject standalone dual-screen Presenter View into any custom <section class="slide"> HTML:
     python3 scripts/build_deck.py --inject custom.html --json slides.json [--output out.html]
"""
from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sys

ICONS = {
    "search": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    "layers": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
    "check": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="m9 12 2 2 4-4"/></svg>',
    "refresh": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>',
    "bolt": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
    "shield": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>',
    "bulb": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"/><path d="M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/></svg>',
    "list": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></svg>',
    "code": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
    "box": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>',
    "cloud": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9z"/></svg>',
    "chevron": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>',
}


def esc(v: object) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def icon(name: str | None) -> str:
    return ICONS.get(name or "check", ICONS["check"])


VALID_STYLES = ("swiss", "magazine", "minimal", "pitch-dark", "academic", "bento-warm")
DEFAULT_ACCENTS = {
    "swiss": "#1d4ed8",
    "magazine": "#9f1239",
    "minimal": "#1d4ed8",
    "pitch-dark": "#38bdf8",
    "academic": "#166534",
    "bento-warm": "#c2410c",
}
VALID_MOTIONS = ("none", "fade-up", "stagger", "zoom-in", "slide-left", "pop-kpi")

FONT_OVERRIDE_MAP = {
    "sans": "var(--font-sans)",
    "serif": '"Songti SC", "Noto Serif SC", "STSong", Georgia, serif',
    "mono": 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, monospace',
}


def parse_motion(cfg: object) -> tuple[str, str]:
    """Parse slide/block motion config into (preset, inline_css_vars)."""
    if not cfg:
        return "none", ""
    if isinstance(cfg, str):
        preset = cfg.strip().lower()
        return (preset if preset in VALID_MOTIONS else "none"), ""
    if isinstance(cfg, dict):
        preset = str(cfg.get("preset") or "none").strip().lower()
        if preset not in VALID_MOTIONS:
            preset = "none"
        css_parts: list[str] = []
        dur = cfg.get("durationMs")
        if isinstance(dur, (int, float)) and not isinstance(dur, bool) and 120 <= dur <= 2000:
            css_parts.append(f"--motion-dur:{int(dur)}ms")
        stg = cfg.get("staggerMs")
        if isinstance(stg, (int, float)) and not isinstance(stg, bool) and 20 <= stg <= 400:
            css_parts.append(f"--motion-stagger:{int(stg)}ms")
        return preset, ";".join(css_parts)
    return "none", ""


def style_override_css(overrides: dict | None, base_css: str = "") -> str:
    """Convert validated block/region styleOverrides dict into inline CSS declarations."""
    parts = [base_css.rstrip(";")] if base_css else []
    if isinstance(overrides, dict):
        ff = overrides.get("fontFamily")
        if ff in FONT_OVERRIDE_MAP:
            parts.append(f"font-family:{FONT_OVERRIDE_MAP[ff]}")
        fs = overrides.get("fontSize")
        if isinstance(fs, (int, float)) and not isinstance(fs, bool) and 10 <= fs <= 96:
            parts.append(f"font-size:{fs:g}px")
        if isinstance(overrides.get("bold"), bool):
            parts.append(f"font-weight:{700 if overrides['bold'] else 400}")
        if isinstance(overrides.get("italic"), bool):
            parts.append(f"font-style:{'italic' if overrides['italic'] else 'normal'}")
        color = overrides.get("color")
        if isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", color.strip()):
            parts.append(f"color:{color.strip()}")
        lh = overrides.get("lineHeight")
        if isinstance(lh, (int, float)) and not isinstance(lh, bool) and 1.0 <= lh <= 2.5:
            parts.append(f"line-height:{lh:g}")
        ls = overrides.get("letterSpacing")
        if isinstance(ls, (int, float)) and not isinstance(ls, bool) and -4 <= ls <= 20:
            parts.append(f"letter-spacing:{ls:g}px")
        pad = overrides.get("padding")
        if isinstance(pad, (int, float)) and not isinstance(pad, bool) and 0 <= pad <= 64:
            parts.append(f"padding:{pad:g}px")
        align = overrides.get("align")
        if align in ("left", "center", "right"):
            parts.append(f"text-align:{align}")
        ox = overrides.get("offsetX")
        oy = overrides.get("offsetY")
        has_ox = isinstance(ox, (int, float)) and not isinstance(ox, bool) and -480 <= ox <= 480
        has_oy = isinstance(oy, (int, float)) and not isinstance(oy, bool) and -480 <= oy <= 480
        if (has_ox and ox != 0) or (has_oy and oy != 0):
            parts.append(f"transform:translate({ox if has_ox else 0:g}px,{oy if has_oy else 0:g}px)")
        zi = overrides.get("zIndex")
        if type(zi) is int and 0 <= zi <= 50:
            parts.append("position:relative")
            parts.append(f"z-index:{zi}")
    return ";".join(p for p in parts if p)


def style_attr(overrides: dict | None, base_css: str = "") -> str:
    css = style_override_css(overrides, base_css)
    return f' style="{esc(css)}"' if css else ""


def render_raster_image(image, field, css_class=""):
    src = image.get("src") if isinstance(image, dict) else None
    if not isinstance(src, str) or not re.fullmatch(
        r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+=*", src
    ):
        raise ValueError(f"{field}.src requires an embedded raster image")
    img_class = f' class="{css_class}"' if css_class else ""
    return f'<img{img_class} src="{src}" alt="{esc(image.get("alt"))}">'


def render_four_step_ring(stage_map):
    arrow = "M28 155 A132 132 0 0 1 144 29 V17 L175 49 L144 81 V69 A92 92 0 0 0 68 155 Z"
    tones = ("accent", "accent-bright", "accent", "accent-deep")
    paths = [
        f'<path d="{arrow}" transform="rotate({i * 90} 160 160)" fill="var(--{tone})"/>'
        for i, tone in enumerate(tones)
    ]
    symbols = []
    for number, (x, y) in zip(("01", "02", "03", "04"), ((103, 103), (173, 103), (173, 173), (103, 173))):
        _, stage = stage_map[number]
        symbols.append(f'<g transform="translate({x} {y})"><svg width="44" height="44">{icon(stage.get("icon"))}</svg></g>')
    return f'''<svg class="eco-vector" viewBox="0 0 320 320" aria-hidden="true">
      {"".join(paths)}
      <circle cx="160" cy="160" r="81" fill="var(--grey-1)" stroke="var(--line)"/>
      <path d="M160 80v160 M80 160h160" stroke="var(--line)"/>
      <g color="var(--accent-deep)">{"".join(symbols)}</g>
    </svg>'''


QUAD_PATHS = {
    "tl": "M 4 160 A 156 156 0 0 1 160 4 L 160 126 A 34 34 0 0 0 126 160 Z",
    "tr": "M 160 4 A 156 156 0 0 1 316 160 L 194 160 A 34 34 0 0 0 160 126 Z",
    "bl": "M 160 316 A 156 156 0 0 1 4 160 L 126 160 A 34 34 0 0 0 160 194 Z",
    "br": "M 316 160 A 156 156 0 0 1 160 316 L 160 194 A 34 34 0 0 0 194 160 Z",
}


def render_ring_hover_overlay(stage_map, quad_map: dict[str, str]) -> str:
    """Render transparent SVG hit targets for the 4 ring blocks plus a floating tooltip host."""
    hits = []
    for quad, num in quad_map.items():
        if num not in stage_map:
            continue
        _, st = stage_map[num]
        title = f"{st.get('n', '')} · {st.get('title', '')}".strip(" ·")
        tip = st.get("tip") or st.get("scope") or ""
        hits.append(
            f'<path class="eco-hit" d="{QUAD_PATHS[quad]}" tabindex="0" role="button" '
            f'data-stage="{esc(num)}" data-quad="{quad}" '
            f'data-tip-title="{esc(title)}" data-tip-body="{esc(tip)}" '
            f'aria-label="{esc(title)}：{esc(tip)}"/>'
        )
    return (
        '<svg class="eco-hit-layer" viewBox="0 0 320 320" aria-label="环形图分块悬浮提示热区">'
        + "".join(hits)
        + '</svg><div class="eco-tooltip" role="tooltip" aria-hidden="true"></div>'
    )


def render_chart_block(block: dict, field: str) -> str:
    """Render a zero-dependency responsive SVG chart (bar, horizontal-bar, line, donut) with optional MIT Chart.js config hook."""
    ctype = str(block.get("chartType") or "bar").strip().lower()
    if ctype not in ("bar", "horizontal-bar", "line", "donut"):
        raise ValueError(f"{field}.chartType unsupported: {ctype}")
    labels = [str(x) for x in (block.get("labels") or [])]
    raw_series = block.get("series")
    if not raw_series and isinstance(block.get("values"), list):
        raw_series = [{"name": block.get("seriesName") or "数值", "data": block.get("values")}]
    if not labels or not isinstance(raw_series, list) or not raw_series:
        raise ValueError(f"{field} chart requires non-empty labels and series")
    unit = str(block.get("unit") or "")
    engine = str(block.get("engine") or "svg").strip().lower()
    palette = ["var(--accent)", "var(--accent-bright)", "var(--accent-deep)", "#64748b"]
    series = []
    for idx_s, s_item in enumerate(raw_series):
        if not isinstance(s_item, dict) or not isinstance(s_item.get("data"), list):
            raise ValueError(f"{field}.series[{idx_s}] requires data list")
        nums = [float(v) for v in s_item["data"][: len(labels)]]
        series.append({"name": str(s_item.get("name") or f"S{idx_s+1}"), "data": nums, "color": palette[idx_s % len(palette)]})

    all_vals = [v for s_item in series for v in s_item["data"]] or [1.0]
    max_val = max(max(all_vals), 1e-6)
    W, H = 560, 260
    svg_parts: list[str] = []

    if ctype == "bar":
        pad_l, pad_r, pad_t, pad_b = 42, 18, 26, 38
        plot_w, plot_h = W - pad_l - pad_r, H - pad_t - pad_b
        for g in range(5):
            gy = pad_t + plot_h * (1 - g / 4)
            gv = max_val * g / 4
            svg_parts.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{W-pad_r}" y2="{gy:.1f}" stroke="var(--line-subtle)" stroke-width="1"/>')
            svg_parts.append(f'<text x="{pad_l-6}" y="{gy+4:.1f}" text-anchor="end" fill="var(--text-helper)" font-size="11">{gv:g}</text>')
        n = len(labels)
        m = len(series)
        group_w = plot_w / max(1, n)
        bar_w = max(8.0, min(42.0, (group_w * 0.68) / max(1, m)))
        for i_l, lbl in enumerate(labels):
            gx = pad_l + i_l * group_w + (group_w - bar_w * m) / 2
            for j_s, s_item in enumerate(series):
                val = s_item["data"][i_l] if i_l < len(s_item["data"]) else 0.0
                bh = (max(0.0, val) / max_val) * plot_h
                bx = gx + j_s * bar_w
                by = pad_t + plot_h - bh
                svg_parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w-3:.1f}" height="{bh:.1f}" rx="4" fill="{s_item["color"]}"/>')
                svg_parts.append(f'<text x="{bx+(bar_w-3)/2:.1f}" y="{by-5:.1f}" text-anchor="middle" fill="var(--text-primary)" font-size="11" font-weight="600">{val:g}{esc(unit)}</text>')
            svg_parts.append(f'<text x="{pad_l + (i_l + 0.5) * group_w:.1f}" y="{H-12}" text-anchor="middle" fill="var(--text-secondary)" font-size="12">{esc(lbl)}</text>')
    elif ctype == "horizontal-bar":
        pad_l, pad_r, pad_t, pad_b = 110, 62, 16, 16
        plot_w, plot_h = W - pad_l - pad_r, H - pad_t - pad_b
        n = len(labels)
        row_h = plot_h / max(1, n)
        bar_h = max(12.0, min(28.0, row_h * 0.56))
        vals = series[0]["data"]
        for i_l, lbl in enumerate(labels):
            val = vals[i_l] if i_l < len(vals) else 0.0
            bw = (max(0.0, val) / max_val) * plot_w
            by = pad_t + i_l * row_h + (row_h - bar_h) / 2
            svg_parts.append(f'<text x="{pad_l-10}" y="{by+bar_h/2+4:.1f}" text-anchor="end" fill="var(--text-secondary)" font-size="12" font-weight="600">{esc(lbl)}</text>')
            svg_parts.append(f'<rect x="{pad_l}" y="{by:.1f}" width="{plot_w:.1f}" height="{bar_h:.1f}" rx="4" fill="var(--line-subtle)" opacity="0.45"/>')
            svg_parts.append(f'<rect x="{pad_l}" y="{by:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="4" fill="{series[0]["color"]}"/>')
            svg_parts.append(f'<text x="{pad_l+bw+8:.1f}" y="{by+bar_h/2+4:.1f}" fill="var(--text-primary)" font-size="12" font-weight="700">{val:g}{esc(unit)}</text>')
    elif ctype == "line":
        pad_l, pad_r, pad_t, pad_b = 42, 24, 26, 38
        plot_w, plot_h = W - pad_l - pad_r, H - pad_t - pad_b
        for g in range(5):
            gy = pad_t + plot_h * (1 - g / 4)
            gv = max_val * g / 4
            svg_parts.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{W-pad_r}" y2="{gy:.1f}" stroke="var(--line-subtle)" stroke-width="1"/>')
            svg_parts.append(f'<text x="{pad_l-6}" y="{gy+4:.1f}" text-anchor="end" fill="var(--text-helper)" font-size="11">{gv:g}</text>')
        n = len(labels)
        step_x = plot_w / max(1, n - 1)
        for s_item in series:
            pts = []
            for i_l in range(n):
                val = s_item["data"][i_l] if i_l < len(s_item["data"]) else 0.0
                px = pad_l + (i_l * step_x if n > 1 else plot_w / 2)
                py = pad_t + plot_h - (max(0.0, val) / max_val) * plot_h
                pts.append((px, py, val))
            poly = " ".join(f"{px:.1f},{py:.1f}" for px, py, _ in pts)
            svg_parts.append(f'<polyline fill="none" stroke="{s_item["color"]}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" points="{poly}"/>')
            for px, py, val in pts:
                svg_parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="var(--paper)" stroke="{s_item["color"]}" stroke-width="2.5"/>')
                svg_parts.append(f'<text x="{px:.1f}" y="{py-9:.1f}" text-anchor="middle" fill="var(--text-primary)" font-size="11" font-weight="600">{val:g}{esc(unit)}</text>')
        for i_l, lbl in enumerate(labels):
            px = pad_l + (i_l * step_x if n > 1 else plot_w / 2)
            svg_parts.append(f'<text x="{px:.1f}" y="{H-12}" text-anchor="middle" fill="var(--text-secondary)" font-size="12">{esc(lbl)}</text>')
    elif ctype == "donut":
        import math
        vals = [max(0.0, v) for v in series[0]["data"]]
        total_v = sum(vals) or 1.0
        cx, cy, r = 145, 130, 82
        circ = 2 * math.pi * r
        acc = 0.0
        donut_colors = ["var(--accent)", "var(--accent-bright)", "var(--accent-deep)", "#64748b", "#94a3b8"]
        for i_l, (lbl, val) in enumerate(zip(labels, vals)):
            frac = val / total_v
            dash = frac * circ
            col = donut_colors[i_l % len(donut_colors)]
            svg_parts.append(
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{col}" stroke-width="28" '
                f'stroke-dasharray="{dash:.2f} {circ:.2f}" stroke-dashoffset="{-acc:.2f}" transform="rotate(-90 {cx} {cy})"/>'
            )
            acc += dash
            ly = 56 + i_l * 34
            pct = round(frac * 100)
            svg_parts.append(f'<rect x="276" y="{ly-10}" width="12" height="12" rx="3" fill="{col}"/>')
            svg_parts.append(f'<text x="296" y="{ly}" fill="var(--text-primary)" font-size="13" font-weight="600">{esc(lbl)}</text>')
            svg_parts.append(f'<text x="532" y="{ly}" text-anchor="end" fill="var(--text-secondary)" font-size="13" font-family="ui-monospace,monospace">{val:g}{esc(unit)} ({pct}%)</text>')
        svg_parts.append(f'<text x="{cx}" y="{cy-2}" text-anchor="middle" fill="var(--text-primary)" font-size="22" font-weight="700">{total_v:g}{esc(unit)}</text>')
        svg_parts.append(f'<text x="{cx}" y="{cy+18}" text-anchor="middle" fill="var(--text-helper)" font-size="11">总计</text>')

    cfg_payload = json.dumps({"chartType": ctype, "labels": labels, "series": [{"name": s["name"], "data": s["data"]} for s in series], "unit": unit}, ensure_ascii=False)
    legend_html = ""
    if len(series) > 1 and ctype in ("bar", "line"):
        legend_html = '<div class="chart-legend">' + "".join(
            f'<span><i style="background:{s["color"]}"></i>{esc(s["name"])}</span>' for s in series
        ) + "</div>"
    return (
        f'<div class="chart-host" data-chart-type="{esc(ctype)}" data-chart-engine="{esc(engine)}" data-chart-config="{esc(cfg_payload)}">'
        f'{legend_html}<svg class="chart-svg" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(block.get("title") or "数据图表")}">{ "".join(svg_parts) }</svg></div>'
    )


def render_blocks(blocks, path):
    """Render a two-column flow of editable, theme-owned blocks."""
    if not isinstance(blocks, list) or not blocks:
        raise ValueError(f"{path} requires a non-empty block list")
    parts = []
    seen = set()
    for i, block in enumerate(blocks):
        field = f"{path}.{i}"
        bid = block.get("id")
        if not isinstance(bid, str) or not bid or bid in seen:
            raise ValueError(f"{field}.id must be unique and non-empty")
        seen.add(bid)
        span = block.get("span", 1)
        if type(span) is not int or span not in (1, 2):
            raise ValueError(f"{field}.span must be 1 or 2")
        def editable(key, value):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field}.{key} requires text")
            return f'<span data-editable data-field="{field}.{key}">{esc(value)}</span>'
        title = editable("title", block.get("title"))
        kind = block.get("type")
        if kind == "text":
            body = f'<p class="asset-desc">{editable("text", block.get("text"))}</p>'
        elif kind == "image":
            body = render_raster_image(block, field)
        elif kind == "chart":
            body = render_chart_block(block, field)
        elif kind == "swimlane":
            lanes = block.get("lanes")
            if not isinstance(lanes, list) or not lanes:
                raise ValueError(f"{field}.lanes requires at least one lane")
            rows = []
            for j, lane in enumerate(lanes):
                role = editable(f"lanes.{j}.role", lane.get("role"))
                task = editable(f"lanes.{j}.task", lane.get("task"))
                rows.append(f'<div class="lane-row" style="grid-row:{j+1}"><strong>{role}</strong>{task}</div>')
            if "return" in block:
                edge = block["return"]
                start, end = edge.get("from"), edge.get("to")
                if not all(type(x) is int for x in (start, end)) or not 0 <= end < start < len(lanes):
                    raise ValueError(f"{field}.return requires valid backward lane indices")
                label = editable("return.label", edge.get("label"))
                rows.append(f'<div class="lane-return" style="grid-row:{end+1}/{start+2}">{label}</div>')
            body = '<div class="lane-grid">' + "".join(rows) + '</div>'
        else:
            raise ValueError(f"{field}.type unsupported: {kind}")
        m_preset, m_css = parse_motion(block.get("motion"))
        base_css = f"grid-column:span {span}" + (f";{m_css}" if m_css else "")
        blk_style = style_attr(block.get("styleOverrides"), base_css)
        m_attr = f' data-motion="{esc(m_preset)}"' if m_preset != "none" else ""
        parts.append(f'<article class="compose-block" data-block-id="{esc(bid)}"{m_attr}{blk_style}><h3 class="col-heading">{title}</h3>{body}</article>')
    return '<div class="compose-grid">' + "".join(parts) + '</div>'


def render_slides(deck: dict) -> str:
    slides = deck.get("slides") or []
    total = f"{len(slides):02d}"
    header_tag = deck.get("headerTag") or deck.get("deckTitle") or "PPT DECK"
    rendered: list[str] = []

    for idx, s in enumerate(slides):
        num = f"{idx + 1:02d}"
        active_cls = " is-active" if idx == 0 else ""
        layout = s.get("layout", "cover")
        s_ovr = s.get("styleOverrides") if isinstance(s.get("styleOverrides"), dict) else {}
        t_st = style_attr(s_ovr.get("title"))
        sub_st = style_attr(s_ovr.get("subtitle"))
        k_st = style_attr(s_ovr.get("kicker"))
        b_st = style_attr(s_ovr.get("body"))
        inner = ""

        if layout == "compose":
            inner = f'''<div class="chrome"><span>{esc(s.get("kicker"))}</span><span>{num} / {total}</span></div>
            <div class="slide-body"{b_st}><h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get("title"))}</h2>
            {render_blocks(s.get("blocks"), "blocks")}</div>'''
        elif layout == "cover":
            pillars = "".join(
                f"""
            <div class="pillar-card{' is-accent' if i == 0 else ''}">
              <span class="pillar-code" data-editable data-field="pillars.{i}.code">{esc(p.get('code'))}</span>
              <span class="pillar-label" data-editable data-field="pillars.{i}.label">{esc(p.get('label'))}</span>
            </div>"""
                for i, p in enumerate(s.get("pillars") or [])
            )
            inner = f"""
        <div class="chrome"><span>{esc(header_tag)}</span><span>{num} / {total}</span></div>
        <div class="cover-body"{b_st}>
          <div class="cover-hero">
            <div class="kicker" data-editable data-field="kicker"{k_st}>{esc(s.get('kicker'))}</div>
            <h1 class="hero-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h1>
            <p class="hero-sub" data-editable data-field="subtitle"{sub_st}>{esc(s.get('subtitle'))}</p>
          </div>
          <div class="cover-pillars">{pillars}
          </div>
          <div class="cover-foot">
            <span data-editable data-field="footerLeft">{esc(s.get('footerLeft'))}</span>
            <span data-editable data-field="footerRight">{esc(s.get('footerRight'))}</span>
          </div>
        </div>"""

        elif layout == "cards-grid":
            cards_list = s.get("cards") or s.get("pains") or []
            cols = max(2, min(4, len(cards_list) or 3))
            cards_html = "".join(
                f"""
            <article class="grid-card{' is-accent' if c.get('focus') or c.get('highlight') else ''}">
              <div class="grid-card-top">
                <span class="grid-badge" data-editable data-field="cards.{i}.badge">{esc(c.get('badge') or c.get('freq') or c.get('code'))}</span>
                <span class="grid-icon">{icon(c.get('icon'))}</span>
              </div>
              <h3 class="grid-card-title" data-editable data-field="cards.{i}.title">{esc(c.get('title'))}</h3>
              <p class="grid-card-desc" data-editable data-field="cards.{i}.desc">{esc(c.get('desc') or c.get('impact'))}</p>
            </article>"""
                for i, c in enumerate(cards_list)
            )
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="cards-grid" style="grid-template-columns:repeat({cols},1fr)">{cards_html}
          </div>
        </div>"""

        elif layout == "process-flow":
            steps = s.get("steps") or []
            has_tips = bool(s.get("hoverTips")) or any(st.get("tip") for st in steps)
            steps_html = "".join(
                f"""
            <div class="pipe-node{' is-highlight' if st.get('highlight') else ''}{' has-tip' if has_tips else ''}"{f' tabindex="0" data-tip-title="{esc(st.get("code"))}" data-tip-body="{esc(st.get("tip") or st.get("desc"))}"' if has_tips else ''}>
              <div class="pipe-icon">{icon(st.get('icon'))}</div>
              <div class="pipe-code" data-editable data-field="steps.{i}.code">{esc(st.get('code'))}</div>
              <div class="pipe-desc" data-editable data-field="steps.{i}.desc">{esc(st.get('desc'))}</div>
            </div>{f'<div class="pipe-arrow">{icon("chevron")}</div>' if i < len(steps) - 1 else ''}"""
                for i, st in enumerate(steps)
            )
            badges_html = "".join(
                f"""
            <span class="status-pill{' is-primary' if b.get('primary') else ''}" data-editable data-field="badges.{i}.text">{esc(b.get('text'))}</span>"""
                for i, b in enumerate(s.get("badges") or [])
            )
            tip_host = '<div class="block-tooltip" role="tooltip" aria-hidden="true"></div>' if has_tips else ""
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="pipe-track">{steps_html}
          </div>
          <div class="badge-strip">{badges_html}
          </div>{tip_host}
        </div>"""

        elif layout == "kpi-stepper":
            kpis_html = "".join(
                f"""
                <div class="kpi-row">
                  <div class="kpi-icon">{icon(k.get('icon'))}</div>
                  <div>
                    <div class="kpi-val" data-editable data-field="kpis.{i}.value">{esc(k.get('value'))}</div>
                    <div class="kpi-lbl" data-editable data-field="kpis.{i}.label">{esc(k.get('label'))}</div>
                  </div>
                </div>"""
                for i, k in enumerate(s.get("kpis") or [])
            )
            stepper_html = "".join(
                f"""
                <div class="step-item{' is-highlight' if st.get('highlight') else ''}">
                  <span class="step-dot"></span>
                  <span class="step-title" data-editable data-field="stepper.{i}.title">{esc(st.get('step'))}. {esc(st.get('title'))}</span>
                  <span class="step-badge" data-editable data-field="stepper.{i}.status">{esc(st.get('status'))}</span>
                </div>"""
                for i, st in enumerate(s.get("stepper") or [])
            )
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="duo-split">
            <div class="duo-left">
              <div class="col-heading" data-editable data-field="leftTitle">{esc(s.get('leftTitle'))}</div>
              <div class="kpi-stack">{kpis_html}
              </div>
              <div class="boundary-note" data-editable data-field="boundaryNote">{esc(s.get('boundaryNote'))}</div>
            </div>
            <div class="vrule"></div>
            <div class="duo-right">
              <div class="col-heading" data-editable data-field="rightTitle">{esc(s.get('rightTitle'))}</div>
              <div class="stepper">{stepper_html}
              </div>
            </div>
          </div>
        </div>"""

        elif layout == "layered-arch":
            layers_html = "".join(
                f"""
            <article class="layer-card{' is-accent' if l.get('highlight') else ''}">
              <div class="grid-card-top">
                <span class="grid-badge" data-editable data-field="layers.{i}.badge">{esc(l.get('badge'))}</span>
                <span class="grid-icon">{icon(l.get('icon'))}</span>
              </div>
              <h3 class="grid-card-title" data-editable data-field="layers.{i}.title">{esc(l.get('title'))}</h3>
              <p class="grid-card-desc" data-editable data-field="layers.{i}.desc">{esc(l.get('desc'))}</p>
              <div class="tag-row">{"".join(f'<span class="mini-tag" data-editable data-field="layers.{i}.tags.{j}">{esc(t)}</span>' for j, t in enumerate(l.get('tags') or []))}</div>
            </article>"""
                for i, l in enumerate(s.get("layers") or [])
            )
            flow = s.get("flowBar") or []
            flow_html = "".join(
                f'<span class="flow-chip{" is-accent" if i == len(flow) - 1 else ""}" data-editable data-field="flowBar.{i}">{esc(f)}</span>'
                + ('<span class="flow-sep">→</span>' if i < len(flow) - 1 else "")
                for i, f in enumerate(flow)
            )
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="layer-grid">{layers_html}
          </div>
          {f'<div class="flow-bar">{flow_html}</div>' if flow else ''}
        </div>"""

        elif layout == "contrast-split":
            left_panel = s.get("leftPanel") or s.get("redaction") or {}
            col_a = left_panel.get("colA") or left_panel.get("redacted") or []
            col_b = left_panel.get("colB") or left_panel.get("preserved") or []
            right_items = s.get("rightItems") or s.get("assets") or []
            right_html = "".join(
                f"""
            <article class="asset-row{' is-accent' if a.get('highlight') else ''}">
              <div class="asset-rank">{esc(a.get('rank') or f'{i+1:02d}')}</div>
              <div>
                <h3 class="asset-title" data-editable data-field="rightItems.{i}.title">{esc(a.get('title') or a.get('level'))}</h3>
                <p class="asset-desc" data-editable data-field="rightItems.{i}.desc">{esc(a.get('desc'))}</p>
              </div>
            </article>"""
                for i, a in enumerate(right_items)
            )
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="contrast-split">
            <div class="contrast-panel">
              <div class="col-heading" data-editable data-field="leftPanel.title">{esc(left_panel.get('title'))}</div>
              <div class="contrast-cols">
                <div>
                  <div class="contrast-tag">{esc(left_panel.get('colALabel') or '剥离 / 现状')}</div>
                  <ul class="clean-list">{"".join(f'<li>{esc(x)}</li>' for x in col_a)}</ul>
                </div>
                <div>
                  <div class="contrast-tag is-accent">{esc(left_panel.get('colBLabel') or '保留 / 目标')}</div>
                  <ul class="clean-list is-accent">{"".join(f'<li>{esc(x)}</li>' for x in col_b)}</ul>
                </div>
              </div>
            </div>
            <div class="{'block-slot' if 'rightBlocks' in s else 'asset-stack'}">{render_blocks(s["rightBlocks"], "rightBlocks") if "rightBlocks" in s else right_html}
            </div>
          </div>
        </div>"""

        elif layout == "cycle-ring":
            stages = s.get("stages") or []
            stage_map = {st.get("n"): (i, st) for i, st in enumerate(stages)}
            left = [stage_map[n] for n in ("08", "07", "06", "05") if n in stage_map]
            right = [stage_map[n] for n in ("01", "02", "03", "04") if n in stage_map]
            roles = s.get("roles") or ["规划", "交付", "运营"]

            def render_eco_card(item: tuple[int, dict]) -> str:
                i, st = item
                return f"""
        <article class="eco-card{' is-active' if st.get('active') else ''}" data-stage="{esc(st.get('n'))}">
          <div class="eco-icon">{icon(st.get('icon'))}</div>
          <div class="eco-text">
            <div class="eco-head"><span class="eco-num">{esc(st.get('n'))}</span> <span data-editable data-field="stages.{i}.title">{esc(st.get('title'))}</span></div>
            <div class="eco-scope" data-editable data-field="stages.{i}.scope">{esc(st.get('scope'))}</div>
          </div>
        </article>"""

            has_image = "centerImage" in s
            has_vector = s.get("centerDiagram") == "four-step"
            has_hover_tips = bool(s.get("centerHoverTips")) or any(st.get("tip") for st in stages)
            if has_vector:
                if has_image or set(stage_map) != {"01", "02", "03", "04"} or len(stages) != 4:
                    raise ValueError(f"slide {num}: four-step requires stages 01–04 and no centerImage")
                left = [stage_map[n] for n in ("01", "04")]
                right = [stage_map[n] for n in ("02", "03")]
                center = render_four_step_ring(stage_map)
                if has_hover_tips:
                    overlay = render_ring_hover_overlay(stage_map, {"tl": "01", "tr": "02", "br": "03", "bl": "04"})
                    center = f'<div class="eco-ring-wrap">{center}{overlay}</div>'
                legend = ""
            elif has_image:
                left = [stage_map[n] for n in ("01", "03") if n in stage_map]
                right = [stage_map[n] for n in ("02", "04") if n in stage_map]
                center = render_raster_image(s["centerImage"], f"slide {num}.centerImage", "eco-image")
                if has_hover_tips:
                    overlay = render_ring_hover_overlay(stage_map, {"tl": "01", "tr": "02", "bl": "03", "br": "04"})
                    center = f'<div class="eco-ring-wrap">{center}{overlay}</div>'
                legend = ""
            else:
                legend = """            <div class="eco-legend">
              <span><i class="dot is-active"></i>核心闭环 (04–07)</span>
              <span><i class="dot"></i>前后延伸 (01–03, 08)</span>
            </div>"""
                center = f"""              <svg class="eco-svg" viewBox="0 0 320 320" role="img" aria-label="三箭头循环核心">
                <circle cx="160" cy="160" r="142" fill="none" stroke="#d8dce2" stroke-width="1.2" stroke-dasharray="4 4"/>
                <circle cx="231" cy="37" r="4.5" fill="#b8c4d4"/><circle cx="292" cy="108" r="4.5" fill="#b8c4d4"/>
                <circle cx="292" cy="212" r="4.5" fill="#b8c4d4"/><circle cx="231" cy="283" r="5" fill="var(--accent)"/>
                <circle cx="89" cy="283" r="5" fill="var(--accent)"/><circle cx="28" cy="212" r="5" fill="var(--accent)"/>
                <circle cx="28" cy="108" r="5" fill="var(--accent)"/><circle cx="89" cy="37" r="4.5" fill="#b8c4d4"/>
                <g transform="rotate(45 160 160)">
                  <path d="M 92 106 L 116 66 Q 124 54 140 54 L 194 54 L 194 40 L 228 70 L 194 100 L 194 86 L 138 86 L 122 114 Z" fill="#bcc7d6"/>
                  <path d="M 92 106 L 116 66 Q 120 60 128 57 L 138 86 L 122 114 Z" fill="#9aa9be"/>
                </g>
                <g transform="rotate(165 160 160)">
                  <path d="M 92 106 L 116 66 Q 124 54 140 54 L 194 54 L 194 40 L 228 70 L 194 100 L 194 86 L 138 86 L 122 114 Z" fill="var(--accent)"/>
                  <path d="M 92 106 L 116 66 Q 120 60 128 57 L 138 86 L 122 114 Z" fill="var(--accent-deep)"/>
                </g>
                <g transform="rotate(285 160 160)">
                  <path d="M 92 106 L 116 66 Q 124 54 140 54 L 194 54 L 194 40 L 228 70 L 194 100 L 194 86 L 138 86 L 122 114 Z" fill="var(--accent-bright)"/>
                  <path d="M 92 106 L 116 66 Q 120 60 128 57 L 138 86 L 122 114 Z" fill="var(--accent-deep)"/>
                </g>
                <text x="218" y="107" text-anchor="middle" fill="#1e293b" font-size="14" font-weight="700">{esc(roles[0])}</text>
                <text x="176" y="245" text-anchor="middle" fill="#ffffff" font-size="14" font-weight="700">{esc(roles[1])}</text>
                <text x="78" y="144" text-anchor="middle" fill="#ffffff" font-size="14" font-weight="700">{esc(roles[2])}</text>
                <circle cx="160" cy="160" r="46" fill="var(--paper)" stroke="#d8dce2" stroke-width="1.2"/>
                <text x="160" y="156" text-anchor="middle" fill="var(--accent-deep)" font-size="14" font-weight="700">{esc(s.get('coreTitle'))}</text>
                <text x="160" y="174" text-anchor="middle" fill="#626973" font-size="11">{esc(s.get('coreSubtitle'))}</text>
              </svg>"""

            banner = ""
            if s.get("banner") or not (has_image or has_vector):
                banner = f'<div class="banner-box" data-editable data-field="banner">{esc(s.get("banner"))}</div>'
            center_class = "eco-center"
            if s.get("centerMotion") == "float-in":
                center_class += " eco-float-in"
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body eco-body"{b_st}>
          <div class="eco-header">
            <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
            {legend}
          </div>
          <div class="eco-stage{' eco-stage-image' if has_image or has_vector else ''}">
            <div class="eco-col">{"".join(render_eco_card(x) for x in left)}</div>
            <div class="{center_class}">
              {center}
            </div>
            <div class="eco-col">{"".join(render_eco_card(x) for x in right)}</div>
          </div>
          {banner}
        </div>"""

        elif layout == "matrix-2x2":
            quads = s.get("quadrants") or []
            has_tips = bool(s.get("hoverTips")) or any(q.get("tip") for q in quads)
            quads_html = "".join(
                f"""
              <div class="quad-card{' is-highlight' if q.get('highlight') else ''}{' has-tip' if has_tips else ''}"{f' tabindex="0" data-tip-title="{esc(q.get("tag"))} · {esc(q.get("title"))}" data-tip-body="{esc(q.get("tip") or " / ".join(q.get("items") or []))}"' if has_tips else ''}>
                <div class="quad-tag" data-editable data-field="quadrants.{i}.tag">{esc(q.get('tag'))}</div>
                <div class="quad-title" data-editable data-field="quadrants.{i}.title">{esc(q.get('title'))}</div>
                <div class="quad-items">{"".join(f'<span class="quad-pill" data-editable data-field="quadrants.{i}.items.{j}">{esc(it)}</span>' for j, it in enumerate(q.get('items') or []))}
                </div>
              </div>"""
                for i, q in enumerate(quads)
            )
            tip_host = '<div class="block-tooltip" role="tooltip" aria-hidden="true"></div>' if has_tips else ""
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="matrix-area">
            <div class="matrix-y" data-editable data-field="yAxis">{esc(s.get('yAxis'))}</div>
            <div class="matrix-grid">{quads_html}
            </div>
          </div>
          <div class="matrix-foot">
            <span class="matrix-x" data-editable data-field="xAxis">{esc(s.get('xAxis'))}</span>
            <div class="banner-box" data-editable data-field="takeaway">{esc(s.get('takeaway'))}</div>
          </div>{tip_host}
        </div>"""

        elif layout == "funnel":
            stages_html = "".join(
                f"""
              <div class="funnel-row">
                <div class="funnel-bar{' is-highlight' if st.get('highlight') else ''}" style="width:{max(32, min(100, int(st.get('pct') or 60)))}%">
                  <span class="funnel-lbl" data-editable data-field="stages.{i}.label">{esc(st.get('label'))}</span>
                  <span class="funnel-val" data-editable data-field="stages.{i}.value">{esc(st.get('value'))}</span>
                </div>
                <span class="funnel-rate{' is-highlight' if st.get('highlight') else ''}" data-editable data-field="stages.{i}.rate">{esc(st.get('rate'))}</span>
              </div>"""
                for i, st in enumerate(s.get("stages") or [])
            )
            insights_html = "".join(
                f"""
                <div class="insight-card{' is-accent' if i == 0 else ''}">
                  <div class="insight-title" data-editable data-field="insights.{i}.title">{esc(ins.get('title'))}</div>
                  <div class="insight-desc" data-editable data-field="insights.{i}.desc">{esc(ins.get('desc'))}</div>
                </div>"""
                for i, ins in enumerate(s.get("insights") or [])
            )
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="funnel-split">
            <div class="funnel-stack">{stages_html}
            </div>
            <div class="vrule"></div>
            <div class="insight-col">
              <div class="col-heading" data-editable data-field="insightsTitle">{esc(s.get('insightsTitle'))}</div>
              <div class="insight-stack">{insights_html}
              </div>
            </div>
          </div>
        </div>"""

        elif layout == "scorecard":
            opts = s.get("options") or []
            ths = "".join(
                f'<th class="{"is-rec" if o.get("recommended") else ""}" data-editable data-field="options.{i}.name">{esc(o.get("name"))}</th>'
                for i, o in enumerate(opts)
            )
            rows_html = "".join(
                f"""
                <tr>
                  <td class="score-metric" data-editable data-field="rows.{ri}.metric">{esc(r.get('metric'))}</td>
                  {"".join(f'<td class="{"is-rec" if (ci < len(opts) and opts[ci].get("recommended")) else ""}" data-editable data-field="rows.{ri}.values.{ci}">{esc(v)}</td>' for ci, v in enumerate(r.get('values') or []))}
                </tr>"""
                for ri, r in enumerate(s.get("rows") or [])
            )
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="score-wrap">
            <table class="score-table">
              <thead>
                <tr>
                  <th>评估维度</th>
                  {ths}
                </tr>
              </thead>
              <tbody>{rows_html}
              </tbody>
            </table>
          </div>
          <div class="banner-box" data-editable data-field="verdict">{esc(s.get('verdict'))}</div>
        </div>"""

        elif layout == "timeline-action":
            phases_html = "".join(
                f"""
            <div class="phase-col{' is-current' if p.get('current') else ''}">
              <div class="phase-head"><span class="phase-num">{esc(p.get('num'))}</span><span class="phase-line"><span class="phase-dot"></span></span></div>
              <div class="phase-name" data-editable data-field="phases.{i}.name">{esc(p.get('name'))}</div>
              <div class="tag-row">{"".join(f'<span class="mini-tag" data-editable data-field="phases.{i}.tags.{j}">{esc(t)}</span>' for j, t in enumerate(p.get('tags') or []))}</div>
            </div>"""
                for i, p in enumerate(s.get("phases") or [])
            )
            asks_html = "".join(
                f"""
              <div class="ask-row">
                <span class="ask-num">{esc(a.get('num'))}</span>
                <span class="ask-text" data-editable data-field="asks.{i}.detail"><strong>{esc(a.get('label'))}：</strong>{esc(a.get('detail'))}</span>
              </div>"""
                for i, a in enumerate(s.get("asks") or [])
            )
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body roadmap-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <div class="timeline-row">{phases_html}
          </div>
          <div class="ask-box">
            <div class="ask-title" data-editable data-field="askTitle">{esc(s.get('askTitle'))}</div>
            <div class="ask-list">{asks_html}
            </div>
          </div>
        </div>"""

        else:
            bullets = "".join(f"<li>{esc(b)}</li>" for b in (s.get("bullets") or []))
            inner = f"""
        <div class="chrome"><span>{esc(s.get('kicker'))}</span><span>{num} / {total}</span></div>
        <div class="slide-body"{b_st}>
          <h2 class="slide-title" data-editable data-field="title"{t_st}>{esc(s.get('title'))}</h2>
          <ul class="clean-list is-accent">{bullets}</ul>
        </div>"""

        m_preset, m_css = parse_motion(s.get("motion") if s.get("motion") is not None else deck.get("motion"))
        m_attr = f' data-motion="{esc(m_preset)}"' if m_preset != "none" else ""
        m_style = f' style="{esc(m_css)}"' if m_css else ""
        rendered.append(
            f'<section class="slide{active_cls}" data-index="{idx}" data-id="{esc(s.get("id"))}" data-title="{esc(s.get("title"))}"{m_attr}{m_style}>\n'
            f'      <div class="card"><div class="top-bar"></div>{inner}</div>\n'
            f"    </section>"
        )

    return "\n".join(rendered)


PRESENTER_CSS = """  /* EXEC-PPT-PRESENTER-CSS:START */
  /* Presenter View & Dual-Screen Audience Mode (演讲者视图与独立观众屏) */
  body.is-audience .dock, body.is-audience .edit-bar, body.is-audience #presenterOverlay, body.is-audience #pvFloatTrigger { display: none !important; }
  body.is-audience { cursor: none; }
  body.is-presenter > .stage, body.is-presenter > .dock, body.is-presenter > .edit-bar, body.is-presenter > #deck, body.is-presenter > #pvFloatTrigger { visibility: hidden; }
  #presenterOverlay { position: fixed; inset: 0; z-index: 120; display: none; background: #101216; color: #f5f6f7; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", sans-serif; overflow: hidden; }
  body.is-presenter #presenterOverlay { display: grid; grid-template-rows: auto minmax(0, 1fr) auto; }
  .pv-top { position: relative; display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 18px; border-bottom: 1px solid #2b2f37; background: #15181d; flex-wrap: wrap; }
  .pv-brand { font-size: 15px; font-weight: 700; letter-spacing: .02em; }
  .pv-group { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .pv-sync { display: inline-flex; align-items: center; gap: 7px; padding: 5px 11px; border: 1px solid #363a43; border-radius: 999px; font-size: 12px; color: #d2d6dc; background: #1b1e24; }
  .pv-sync::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: #ff6b72; }
  .pv-sync[data-state="synced"]::before { background: #72df99; box-shadow: 0 0 0 3px rgba(114,223,153,.15); }
  .pv-sync[data-state="connecting"]::before, .pv-sync[data-state="frozen"]::before { background: #f0c766; }
  .pv-sync[data-state="blocked"]::before { background: #ff9e64; }
  .pv-btn { appearance: none; border: 1px solid #3a3e48; background: #20242a; color: #f6f7f8; border-radius: 7px; padding: 5px 10px; font-size: 12px; font-weight: 600; cursor: pointer; }
  .pv-btn:hover { background: #2a2f37; border-color: #525864; }
  .pv-btn:disabled { opacity: .35; cursor: not-allowed; }
  .pv-btn.is-active { background: var(--accent, #1d4ed8); border-color: var(--accent, #1d4ed8); color: #fff; }
  .pv-btn.is-danger { background: #ff5b63; border-color: #ff5b63; color: #111318; }
  .pv-btn-ghost { background: transparent; border-color: #363a43; color: #aeb4be; }
  .pv-btn-ghost:hover { color: #fff; background: #252932; }
  .pv-settings-wrap { position: relative; }
  .pv-popover { position: absolute; right: 0; top: calc(100% + 8px); z-index: 30; width: 290px; padding: 14px; background: #1b1f27; border: 1px solid #3b404c; border-radius: 10px; box-shadow: 0 16px 36px rgba(0,0,0,.5); display: none; flex-direction: column; gap: 11px; font-size: 12.5px; color: #e5e7eb; }
  .pv-popover.is-open { display: flex; }
  .pv-pop-title { font-size: 13px; font-weight: 700; color: #fff; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #2b2f37; padding-bottom: 8px; }
  .pv-pop-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .pv-pop-select, .pv-pop-input { background: #111419; color: #f5f6f7; border: 1px solid #3b404c; border-radius: 6px; padding: 4px 8px; font-size: 12px; }
  .pv-pop-input { width: 72px; text-align: center; }
  .pv-pop-check { display: flex; align-items: center; gap: 8px; cursor: pointer; user-select: none; }
  .pv-pop-check input { accent-color: var(--accent, #1d4ed8); width: 14px; height: 14px; cursor: pointer; }
  .pv-main { display: grid; grid-template-columns: minmax(0, 1.75fr) minmax(280px, .75fr); gap: 14px; min-height: 0; padding: 12px 18px; }
  .pv-left { display: grid; grid-template-rows: minmax(0, 1.65fr) minmax(150px, 0.85fr); gap: 12px; min-width: 0; min-height: 0; }
  #presenterOverlay.is-hide-next .pv-left { grid-template-rows: minmax(0, 1fr); }
  #presenterOverlay.is-hide-next #pvNextCard { display: none; }
  .pv-card { background: #171a20; border: 1px solid #2b2f37; border-radius: 10px; overflow: hidden; display: grid; grid-template-rows: auto minmax(0, 1fr); min-width: 0; min-height: 0; }
  .pv-card-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 7px 12px; border-bottom: 1px solid #292d34; font-size: 12px; color: #aeb4be; }
  .pv-viewport { position: relative; min-width: 0; min-height: 0; overflow: hidden; background: #08090b; }
  .pv-stage-box { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); width: 0; height: 0; overflow: hidden; background: var(--paper, #fafaf8); box-shadow: 0 4px 18px rgba(0,0,0,.45); --vw: 12.8px; --vh: 7.2px; }
  .pv-stage-box > .slide { position: absolute !important; inset: auto !important; top: 0 !important; left: 0 !important; width: 1280px !important; height: 720px !important; opacity: 1 !important; visibility: visible !important; transform-origin: top left !important; pointer-events: none !important; }
  .pv-stage-box .card { box-shadow: none; border: none; }
  .pv-stage-box .eco-tooltip, .pv-stage-box .block-tooltip, .pv-stage-box .eco-hit-layer { display: none !important; }
  .pv-end-msg { position: absolute; inset: 0; color: #7c8594; font-size: 14px; font-weight: 600; letter-spacing: .08em; display: none; place-items: center; }
  #pvNextCard.is-end .pv-stage-box { visibility: hidden; }
  #pvNextCard.is-end .pv-end-msg { display: grid; }
  .pv-ink { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); z-index: 5; width: 0; height: 0; pointer-events: none; touch-action: none; }
  .pv-ink.is-active { pointer-events: auto; cursor: crosshair; }
  .pv-notes-card { background: #171a20; border: 1px solid #2b2f37; border-radius: 10px; overflow: hidden; display: grid; grid-template-rows: auto minmax(0, 1fr); min-height: 0; }
  .pv-notes-head { padding: 12px 15px; border-bottom: 1px solid #292d34; display: flex; flex-direction: column; gap: 9px; }
  .pv-notes-label { color: #848c98; font-size: 11px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; }
  .pv-notes-title { font-size: 17px; font-weight: 700; line-height: 1.3; color: #fff; }
  .pv-purpose { padding: 8px 10px; border-left: 3px solid #60a5fa; background: #111318; color: #cbd5e1; font-size: 13px; line-height: 1.5; }
  .pv-notes-bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding-top: 8px; border-top: 1px solid #292d34; font-size: 12px; color: #8f97a3; }
  .pv-saved { color: #72df99; }
  .pv-editor { width: 100%; height: 100%; min-height: 0; resize: none; border: 0; outline: 0; background: #171a20; color: #edf0f3; padding: 14px 16px; font: 400 var(--pv-note-size, 16px)/1.7 -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", sans-serif; }
  .pv-bottom { position: relative; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 14px; padding: 9px 18px; border-top: 1px solid #2b2f37; background: #15181d; }
  #presenterOverlay:not(.has-timer) .pv-bottom { grid-template-columns: 1fr auto; }
  #presenterOverlay:not(.has-timer) #pvTimerBar { display: none; }
  .pv-timers { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .pv-timer-stat { display: flex; flex-direction: column; gap: 1px; }
  .pv-timer-stat span { font-size: 11px; color: #89919d; }
  .pv-timer-stat strong { font-family: ui-monospace, monospace; font-size: 18px; font-variant-numeric: tabular-nums; color: #f7f8fa; }
  .pv-timer-stat strong.is-overtime { color: #ff6b72; }
  .pv-rehearsal-wrap { position: relative; }
  .pv-rehearsal-pop { position: absolute; left: 0; bottom: calc(100% + 10px); z-index: 30; width: 280px; max-height: 260px; overflow-y: auto; padding: 12px; background: #1b1f27; border: 1px solid #3b404c; border-radius: 10px; box-shadow: 0 12px 30px rgba(0,0,0,.5); display: none; flex-direction: column; gap: 6px; font-size: 12px; color: #e5e7eb; }
  .pv-rehearsal-pop.is-open { display: flex; }
  .pv-reh-row { display: flex; justify-content: space-between; gap: 8px; padding: 3px 0; border-bottom: 1px solid #292d34; font-family: ui-monospace, monospace; }
  .pv-page-state { text-align: right; font-family: ui-monospace, monospace; font-size: 13px; color: #9ca3af; }
  .pv-page-state strong { display: block; color: #fff; font-size: 14px; }
  #audienceInk { position: fixed; inset: 0; z-index: 90; width: 100vw; height: 100vh; pointer-events: none; display: none; }
  body.is-audience #audienceInk { display: block; }
  #audienceCover { position: fixed; inset: 0; z-index: 95; display: none; place-items: center; font-size: clamp(24px, 3vw, 44px); font-weight: 700; letter-spacing: .08em; }
  #audienceCover.is-open { display: grid; }
  @media (max-width: 900px) { .pv-main { grid-template-columns: 1fr; } .pv-bottom, #presenterOverlay:not(.has-timer) .pv-bottom { grid-template-columns: 1fr; justify-items: center; } .pv-page-state { text-align: center; } }
  /* EXEC-PPT-PRESENTER-CSS:END */"""


def presenter_dom(slide_count: int) -> str:
    return f"""<!-- EXEC-PPT-PRESENTER-DOM:START -->
<canvas id="audienceInk" aria-hidden="true"></canvas>
<div id="audienceCover" aria-hidden="true"></div>
<section id="presenterOverlay" aria-label="演讲者视图">
  <header class="pv-top">
    <div class="pv-group">
      <span class="pv-brand">演讲者视图</span>
      <span id="pvSyncStatus" class="pv-sync" data-state="disconnected">观众屏 · 未连接</span>
    </div>
    <div class="pv-group">
      <div class="pv-settings-wrap">
        <button id="pvTimerSettingsBtn" class="pv-btn" type="button" title="可选配置：计时、倒计时、排练与缩略图布局">计时 / 排练</button>
        <div id="pvSettingsPopover" class="pv-popover" role="dialog" aria-label="演讲者视图可选设置">
          <div class="pv-pop-title"><span>可选工具设置</span><button id="pvSettingsCloseBtn" class="pv-btn pv-btn-ghost" type="button" aria-label="关闭设置">×</button></div>
          <label class="pv-pop-row">
            <span>计时方式</span>
            <select id="pvTimerModeSelect" class="pv-pop-select">
              <option value="off">关闭（默认极简）</option>
              <option value="stopwatch">正计时（总时长+本页）</option>
              <option value="countdown">倒计时（超时提醒）</option>
            </select>
          </label>
          <label class="pv-pop-row" id="pvCountdownRow">
            <span>倒计时（分钟）</span>
            <input id="pvCountdownInput" class="pv-pop-input" type="number" min="1" max="180" value="15" />
          </label>
          <label class="pv-pop-check">
            <input id="pvRehearsalToggle" type="checkbox" />
            <span>排练模式（记录每页耗时与节奏）</span>
          </label>
          <label class="pv-pop-check">
            <input id="pvNextToggle" type="checkbox" checked />
            <span>显示下一页缩略图预览</span>
          </label>
        </div>
      </div>
      <button id="pvOpenAudienceBtn" class="pv-btn" type="button">打开观众屏</button>
      <button id="pvBlackBtn" class="pv-btn" type="button" title="观众屏黑屏 (B)">黑屏 (B)</button>
      <button id="pvWhiteBtn" class="pv-btn" type="button" title="观众屏白屏 (W)">白屏 (W)</button>
      <button id="pvFreezeBtn" class="pv-btn" type="button" title="冻结观众屏 (F)">冻结 (F)</button>
      <button id="pvExitBtn" class="pv-btn" type="button">退出演讲者视图</button>
    </div>
  </header>
  <div class="pv-main">
    <div class="pv-left">
      <div class="pv-card">
        <div class="pv-card-head">
          <span>当前页 <strong id="pvCurLabel">1 / {slide_count}</strong></span>
          <div class="pv-group">
            <button class="pv-btn" data-pv-tool="laser" type="button" title="激光笔 (L)">激光 (L)</button>
            <button class="pv-btn" data-pv-tool="circle" type="button" title="红圈标注 (C)">圈选 (C)</button>
            <button id="pvClearInkBtn" class="pv-btn" type="button" title="清除标注 (X)">清除 (X)</button>
          </div>
        </div>
        <div class="pv-viewport" id="pvCurViewport">
          <div class="pv-stage-box" id="pvCurStage"></div>
          <canvas id="pvInkCanvas" class="pv-ink" aria-label="演讲标注层"></canvas>
        </div>
      </div>
      <div class="pv-card" id="pvNextCard">
        <div class="pv-card-head">
          <span>下一页预览</span>
          <div class="pv-group">
            <span id="pvNextLabel">{min(2, slide_count)} / {slide_count}</span>
            <button id="pvHideNextBtn" class="pv-btn pv-btn-ghost" type="button" title="隐藏下一页预览，放大当前页">隐藏</button>
          </div>
        </div>
        <div class="pv-viewport" id="pvNextViewport">
          <div class="pv-stage-box" id="pvNextStage"></div>
          <span class="pv-end-msg">演示结束</span>
        </div>
      </div>
    </div>
    <aside class="pv-notes-card">
      <div class="pv-notes-head">
        <div>
          <div class="pv-notes-label">当前页标题</div>
          <div id="pvNotesTitle" class="pv-notes-title"></div>
        </div>
        <div class="pv-purpose" id="pvNotesPurpose"></div>
        <div class="pv-notes-bar">
          <span>口播草稿（自动保存） <span id="pvSavedState" class="pv-saved">已保存</span></span>
          <div class="pv-group">
            <button id="pvNoteSmaller" class="pv-btn" type="button" title="缩小备注字号">A−</button>
            <button id="pvNoteLarger" class="pv-btn" type="button" title="放大备注字号">A+</button>
          </div>
        </div>
      </div>
      <textarea id="pvNoteEditor" class="pv-editor" spellcheck="false" aria-label="本页演讲备注"></textarea>
    </aside>
  </div>
  <footer class="pv-bottom">
    <div class="pv-timers" id="pvTimerBar">
      <div class="pv-timer-stat" id="pvPrimaryClockWrap"><span id="pvPrimaryClockLabel">总时长</span><strong id="pvTotalClock">00:00</strong></div>
      <div class="pv-timer-stat" id="pvSlideClockWrap"><span>本页耗时</span><strong id="pvSlideClock">00:00</strong></div>
      <div class="pv-rehearsal-wrap" id="pvRehearsalWrap" style="display:none;">
        <button id="pvRehearsalBtn" class="pv-btn" type="button">排练记录</button>
        <div id="pvRehearsalPopover" class="pv-rehearsal-pop" role="dialog" aria-label="每页排练耗时记录"></div>
      </div>
      <button id="pvTimerToggleBtn" class="pv-btn" type="button">开始</button>
      <button id="pvTimerResetBtn" class="pv-btn" type="button">重置</button>
      <button id="pvTimerCloseBtn" class="pv-btn pv-btn-ghost" type="button" title="关闭并隐藏计时/排练栏">× 关闭</button>
    </div>
    <div class="pv-group">
      <button id="pvFirstBtn" class="pv-btn" type="button">首页</button>
      <button id="pvPrevBtn" class="pv-btn" type="button">← 上一页</button>
      <button id="pvNextBtn" class="pv-btn" type="button">下一页 →</button>
      <button id="pvLastBtn" class="pv-btn" type="button">尾页</button>
    </div>
    <div class="pv-page-state">
      <strong id="pvPageCount">第 1 / {slide_count} 页</strong>
      <span id="pvPagePct">{round(100 / max(1, slide_count))}%</span>
    </div>
  </footer>
</section>
<!-- EXEC-PPT-PRESENTER-DOM:END -->"""


def build_html_document(deck: dict, raw_json: str, style_override: str | None = None, accent_override: str | None = None, exported: bool = False) -> str:
    theme = deck.get("theme") or {}
    style_mode = style_override or theme.get("style") or "swiss"
    if style_mode not in VALID_STYLES:
        style_mode = "swiss"
    accent = accent_override or theme.get("accent") or DEFAULT_ACCENTS.get(style_mode, "#1d4ed8")
    slides = deck.get("slides") or []
    slides_html = render_slides(deck)
    if exported:
        slides_html = re.sub(r'\s+data-editable(?:="[^"]*")?', "", slides_html)
    slide_count = len(slides)
    body_attr = ' data-exported="final"' if exported else ""
    edit_bar_html = "" if exported else f"""<header class="edit-bar" id="editBar">
  <span>画布编辑：点击文字就地修改</span>
  <span class="sep"></span>
  <select id="styleSelect" title="实时探索六套开源视觉体系">
    <option value="swiss"{' selected' if style_mode == 'swiss' else ''}>风格：瑞士国际主义</option>
    <option value="magazine"{' selected' if style_mode == 'magazine' else ''}>风格：电子杂志风</option>
    <option value="minimal"{' selected' if style_mode == 'minimal' else ''}>风格：极简强对比</option>
    <option value="pitch-dark"{' selected' if style_mode == 'pitch-dark' else ''}>风格：暗夜发布会</option>
    <option value="academic"{' selected' if style_mode == 'academic' else ''}>风格：学术研究报告</option>
    <option value="bento-warm"{' selected' if style_mode == 'bento-warm' else ''}>风格：暖灰便当卡片</option>
  </select>
  <label style="display:inline-flex;align-items:center;gap:4px;">主色 <input type="color" id="colorPicker" value="{esc(accent)}" /></label>
  <span class="sep"></span>
  <button id="moveLeftBtn" title="当前页向前移动">← 左移</button>
  <button id="moveRightBtn" title="当前页向后移动">右移 →</button>
  <button id="dupSlideBtn" title="复制当前页">复制页</button>
  <button id="delSlideBtn" title="删除当前页">删页</button>
  <button id="undoBtn" title="撤销上一步修改" disabled>撤销</button>
  <span class="sep"></span>
  <button id="exportJsonBtn" title="导出同步后的 JSON 数据源">导出 JSON</button>
  <button id="exportPdfBtn" title="导出 16:9 高清矢量 PDF 成品">导出 PDF</button>
  <button id="exportHtmlBtn" class="is-primary" title="导出无工具栏的纯净离线 HTML 成品">导出成品 HTML</button>
</header>"""
    dock_html = "" if exported else f"""<footer class="dock" id="dock" aria-label="演示控制栏">
  <div class="dock-group">
    <button id="prevBtn">← 上一页</button>
    <span id="counter" style="font-family:ui-monospace,monospace;min-width:48px;text-align:center;">1 / {slide_count}</span>
    <button id="nextBtn">下一页 →</button>
  </div>
  <span class="dock-hint">独立控制区 · 不遮挡 16:9 画面 · 导出成品自动隐藏</span>
  <div class="dock-group">
    <button id="fsBtn" title="F 全屏演示">全屏 (F)</button>
    <button id="gridBtn" title="ESC 网格总览">总览 (ESC)</button>
    <button id="presenterBtn" title="P 双屏演讲者视图（当前页/下一页/备注/计时/标注）">演讲者视图 (P)</button>
    <button id="editBtn" title="E 可视化编辑画布与成品导出">画布编辑 / 导出 (E)</button>
  </div>
</footer>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-style="{esc(style_mode)}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{esc(deck.get('deckTitle') or '16:9 HTML Presentation')}</title>
<style>
  :root {{
    --vw: 1vw; --vh: 1vh;
    --paper: #fafaf8; --grey-1: #f3f4f6; --line: #d8dce2; --line-subtle: #e6e9ee;
    --text-primary: #111418; --text-secondary: #4a515c; --text-helper: #757d88;
    --accent: {esc(accent)}; --accent-ink: #ffffff; --accent-deep: #102a7a; --accent-bright: #3b6ef5; --accent-soft: #eef2ff;
    --font-sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Hiragino Sans", sans-serif;
    --font-display: var(--font-sans);
    --radius-card: 8px;
  }}
  /* Visual System 2: Magazine Editorial Mode (电子杂志风) */
  html[data-style="magazine"] {{
    --paper: #f6f2ea; --grey-1: #efe9dc; --line: #d4cab8; --line-subtle: #e5dece;
    --text-primary: #1a1815; --text-secondary: #524c43; --text-helper: #7c7468;
    --font-display: "Songti SC", "Noto Serif SC", "STSong", Georgia, serif;
    --radius-card: 2px;
  }}
  html[data-style="magazine"] .hero-title,
  html[data-style="magazine"] .slide-title,
  html[data-style="magazine"] .col-heading,
  html[data-style="magazine"] .ask-title,
  html[data-style="magazine"] .phase-name {{ font-family: var(--font-display); letter-spacing: 0.01em; }}
  html[data-style="magazine"] .kicker {{ letter-spacing: 0.2em; }}
  html[data-style="magazine"] .chrome {{ border-bottom: 1.5px solid var(--text-primary); }}
  html[data-style="magazine"] .top-bar {{ height: 4px; }}

  /* Visual System 3: Bold & Minimal (极简强对比) */
  html[data-style="minimal"] {{
    --paper: #ffffff; --grey-1: #ffffff; --line: #111111; --line-subtle: #d4d4d4;
    --text-primary: #0a0a0a; --text-secondary: #333333; --text-helper: #666666;
    --radius-card: 0px;
  }}
  html[data-style="minimal"] .hero-title,
  html[data-style="minimal"] .slide-title {{ font-weight: 800; letter-spacing: -.03em; }}
  html[data-style="minimal"] .top-bar {{ height: 6px; background: #0a0a0a; }}
  html[data-style="minimal"] .chrome {{ border-bottom: 2px solid #0a0a0a; color: #0a0a0a; font-weight: 600; }}
  html[data-style="minimal"] .pillar-card,
  html[data-style="minimal"] .grid-card,
  html[data-style="minimal"] .layer-card,
  html[data-style="minimal"] .eco-card,
  html[data-style="minimal"] .quad-card,
  html[data-style="minimal"] .insight-card,
  html[data-style="minimal"] .ask-box {{ border: 1.5px solid #111111; border-radius: 0; }}
  html[data-style="minimal"] .pillar-card.is-accent,
  html[data-style="minimal"] .grid-card.is-accent,
  html[data-style="minimal"] .layer-card.is-accent,
  html[data-style="minimal"] .quad-card.is-highlight,
  html[data-style="minimal"] .eco-card.is-active,
  html[data-style="minimal"] .insight-card.is-accent {{ border-color: var(--accent); border-width: 2px; }}

  /* Visual System 4: Pitch Dark Keynote (暗夜发布会) */
  html[data-style="pitch-dark"] {{
    --paper: #0b1220; --grey-1: #131c2e; --line: #27344c; --line-subtle: #1e293b;
    --text-primary: #f8fafc; --text-secondary: #cbd5e1; --text-helper: #94a3b8;
    --accent-ink: #0b1220; --accent-soft: rgba(56, 189, 248, 0.14);
    --radius-card: 10px;
  }}
  html[data-style="pitch-dark"] .hero-title,
  html[data-style="pitch-dark"] .slide-title {{ font-weight: 700; letter-spacing: -.025em; }}
  html[data-style="pitch-dark"] .top-bar {{ height: 4px; background: linear-gradient(90deg, var(--accent), #818cf8); }}
  html[data-style="pitch-dark"] #overview {{ background: rgba(11, 18, 32, .96); color: #f8fafc; }}
  html[data-style="pitch-dark"] .ov-item {{ background: #131c2e; }}
  html[data-style="pitch-dark"] .ov-close {{ background: #38bdf8; color: #0b1220; font-weight: 600; }}

  /* Visual System 5: Academic Paper & Policy Report (学术研究报告) */
  html[data-style="academic"] {{
    --paper: #fcfbf7; --grey-1: #f3f1ea; --line: #cfc9bc; --line-subtle: #e5e0d4;
    --text-primary: #1c1917; --text-secondary: #44403c; --text-helper: #78716c;
    --font-display: "Songti SC", "Noto Serif SC", "STSong", Georgia, serif;
    --radius-card: 4px;
  }}
  html[data-style="academic"] .hero-title,
  html[data-style="academic"] .slide-title,
  html[data-style="academic"] .col-heading {{ font-family: var(--font-display); font-weight: 700; }}
  html[data-style="academic"] .chrome {{ border-bottom: 1.5px double var(--line); }}
  html[data-style="academic"] .top-bar {{ height: 3px; }}

  /* Visual System 6: Warm Bento SaaS Review (暖灰便当卡片) */
  html[data-style="bento-warm"] {{
    --paper: #f7f4ef; --grey-1: #ffffff; --line: #e4ddd3; --line-subtle: #eee8df;
    --text-primary: #1c1917; --text-secondary: #57534e; --text-helper: #78716c;
    --radius-card: 14px;
  }}
  html[data-style="bento-warm"] .pillar-card,
  html[data-style="bento-warm"] .grid-card,
  html[data-style="bento-warm"] .layer-card,
  html[data-style="bento-warm"] .quad-card,
  html[data-style="bento-warm"] .insight-card,
  html[data-style="bento-warm"] .eco-card,
  html[data-style="bento-warm"] .chart-host {{ box-shadow: 0 2px 10px rgba(28, 25, 23, 0.04); }}

  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 100%; height: 100%; background: var(--paper); font-family: var(--font-sans); color: var(--text-primary); overflow: hidden; }}

  /* Dedicated app shell: top edit bar (when open) + flex stage + non-overlapping bottom dock */
  body {{ display: flex; flex-direction: column; }}
  .edit-bar {{ flex: 0 0 auto; display: none; flex-wrap: wrap; align-items: center; justify-content: center; gap: 8px 10px; background: #111418; color: #fff; padding: 8px 14px; font-size: 12px; border-bottom: 1px solid #2b2f37; }}
  body.is-editing .edit-bar {{ display: flex; }}
  body.is-editing [data-editable] {{ outline: 1.5px dashed var(--accent); outline-offset: 2px; cursor: text; border-radius: 3px; }}
  .edit-bar .sep {{ width: 1px; height: 18px; background: rgba(255,255,255,.2); margin: 0 2px; }}
  .edit-bar input[type="color"] {{ width: 24px; height: 22px; border: none; background: none; cursor: pointer; }}
  .edit-bar select, .edit-bar button {{ background: rgba(255,255,255,.12); color: #fff; border: 1px solid rgba(255,255,255,.22); border-radius: 6px; padding: 4px 10px; cursor: pointer; font-size: 12px; }}
  .edit-bar select option {{ background: #111418; color: #fff; }}
  .edit-bar button:hover {{ background: rgba(255,255,255,.22); }}
  .edit-bar button:disabled {{ opacity: .4; cursor: not-allowed; }}
  .edit-bar button.is-primary {{ background: var(--accent); border-color: var(--accent); color: var(--accent-ink); font-weight: 600; }}

  .stage {{ position: relative; flex: 1 1 auto; min-height: 0; width: 100%; height: 100%; background: var(--paper); overflow: hidden; }}
  .deck {{ position: relative; width: 100%; height: 100%; }}
  .slide {{ position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; pointer-events: none; transition: opacity .22s ease; }}
  .slide.is-active {{ opacity: 1; pointer-events: auto; }}
  .card {{ width: 100%; height: 100%; background: var(--paper); position: relative; display: flex; flex-direction: column; padding: calc(3.6 * var(--vh)) calc(4.2 * var(--vw)) calc(3.4 * var(--vh)); overflow: hidden; }}
  .top-bar {{ position: absolute; top: 0; left: 0; right: 0; height: 5px; background: var(--accent); }}
  .chrome {{ display: flex; justify-content: space-between; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: clamp(12px, calc(1 * var(--vw)), 15px); color: var(--text-secondary); letter-spacing: .08em; border-bottom: 1px solid var(--line); padding-bottom: calc(1.2 * var(--vh)); margin-bottom: calc(2.4 * var(--vh)); flex: 0 0 auto; }}
  .slide-body {{ flex: 1 1 auto; display: flex; flex-direction: column; justify-content: space-between; gap: calc(2.4 * var(--vh)); min-height: 0; }}
  .slide-title {{ font-size: clamp(24px, calc(2.7 * var(--vw)), 44px); font-weight: 600; letter-spacing: -.02em; line-height: 1.2; flex: 0 0 auto; }}
  .kicker {{ font-family: ui-monospace, monospace; font-size: clamp(12px, calc(1 * var(--vw)), 15px); font-weight: 600; letter-spacing: .14em; color: var(--accent); }}

  /* Non-overlapping bottom dock outside the full-bleed slide stage */
  .dock {{ flex: 0 0 44px; height: 44px; background: #161920; color: #e5e7eb; display: flex; align-items: center; justify-content: space-between; padding: 0 20px; font-size: 12px; border-top: 1px solid #2b2f37; }}
  .dock-group {{ display: flex; align-items: center; gap: 8px; }}
  .dock button {{ background: rgba(255,255,255,.08); color: #f3f4f6; border: 1px solid rgba(255,255,255,.18); border-radius: 6px; padding: 4px 10px; cursor: pointer; font-size: 12px; }}
  .dock button:hover {{ background: rgba(255,255,255,.18); }}
  .dock button.is-on {{ background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }}
  .dock-hint {{ color: #9ca3af; font-family: ui-monospace, monospace; font-size: 11px; }}
  :fullscreen .dock, :fullscreen .edit-bar, body[data-exported="final"] .dock, body[data-exported="final"] .edit-bar {{ display: none !important; }}

  /* Cover */
  .cover-body {{ flex: 1; display: flex; flex-direction: column; justify-content: space-between; padding-top: calc(2.5 * var(--vh)); gap: calc(3 * var(--vh)); }}
  .cover-hero {{ display: flex; flex-direction: column; gap: calc(2.4 * var(--vh)); max-width: 88%; }}
  .hero-title {{ font-size: clamp(32px, calc(4.1 * var(--vw)), 64px); font-weight: 600; line-height: 1.15; letter-spacing: -.025em; }}
  .hero-sub {{ font-size: clamp(16px, calc(1.6 * var(--vw)), 24px); color: var(--text-secondary); border-left: 4px solid var(--accent); padding-left: calc(1.4 * var(--vw)); line-height: 1.5; }}
  .cover-pillars {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: calc(1.8 * var(--vw)); }}
  .pillar-card {{ background: var(--grey-1); border-top: 2px solid var(--line); padding: calc(2.6 * var(--vh)) calc(1.8 * var(--vw)); display: flex; flex-direction: column; gap: calc(1 * var(--vh)); }}
  .pillar-card.is-accent {{ background: var(--accent-soft); border-top: 3px solid var(--accent); }}
  .pillar-code {{ font-family: ui-monospace, monospace; font-size: clamp(12px, calc(.95 * var(--vw)), 14px); font-weight: 700; color: var(--accent); }}
  .pillar-label {{ font-size: clamp(16px, calc(1.45 * var(--vw)), 22px); font-weight: 600; }}
  .cover-foot {{ display: flex; justify-content: space-between; border-top: 1px solid var(--line); padding-top: calc(1.4 * var(--vh)); font-family: ui-monospace, monospace; font-size: clamp(11px, calc(.9 * var(--vw)), 14px); color: var(--text-helper); }}

  /* Cards Grid & Layered Arch & Contrast Split */
  .cards-grid {{ flex: 1; display: grid; gap: calc(1.8 * var(--vw)); align-items: stretch; }}
  .grid-card, .layer-card {{ background: var(--grey-1); border-top: 2px solid var(--line); padding: calc(2.8 * var(--vh)) calc(1.8 * var(--vw)); display: flex; flex-direction: column; gap: calc(1.8 * var(--vh)); border-radius: var(--radius-card); }}
  .grid-card.is-accent, .layer-card.is-accent {{ background: var(--accent-soft); border-top: 3px solid var(--accent); }}
  .grid-card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
  .grid-badge {{ font-family: ui-monospace, monospace; font-size: clamp(11px, calc(.95 * var(--vw)), 14px); font-weight: 700; color: var(--accent); }}
  .grid-icon {{ width: 28px; height: 28px; color: var(--accent); flex-shrink: 0; }}
  .grid-card-title {{ font-size: clamp(18px, calc(1.75 * var(--vw)), 26px); font-weight: 700; }}
  .grid-card-desc {{ font-size: clamp(14px, calc(1.25 * var(--vw)), 19px); color: var(--text-secondary); line-height: 1.5; margin-top: auto; }}
  .layer-grid {{ flex: 1; display: grid; grid-template-columns: repeat(3, 1fr); gap: calc(2 * var(--vw)); align-items: stretch; }}
  .flow-bar {{ display: flex; align-items: center; justify-content: space-between; gap: calc(1 * var(--vw)); padding: calc(1.6 * var(--vh)) calc(1.8 * var(--vw)); background: var(--grey-1); border-left: 3px solid var(--accent); flex: 0 0 auto; }}
  .flow-chip {{ font-size: clamp(13px, calc(1.15 * var(--vw)), 17px); font-weight: 600; }}
  .flow-chip.is-accent {{ color: var(--accent); }}
  .flow-sep {{ color: var(--text-helper); font-weight: 700; }}
  .compose-grid {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:calc(1.4 * var(--vw)); align-content:start; }}
  .compose-block {{ background:var(--grey-1); border-top:3px solid var(--accent); border-radius:var(--radius-card); padding:calc(1.4 * var(--vw)); min-width:0; overflow-wrap:anywhere; }}
  .compose-block img {{ display:block; width:100%; max-height:calc(45 * var(--vh)); object-fit:contain; }}
  .compose-block .col-heading {{ margin-bottom:calc(1.4 * var(--vh)); }}
  .lane-grid {{ display:grid; grid-template-columns:minmax(0,1fr) auto; }}
  .lane-row {{ grid-column:1; display:grid; grid-template-columns:minmax(3em,1fr) 2fr; gap:calc(.8 * var(--vw)); padding:calc(1.5 * var(--vh)) calc(.7 * var(--vw)); border-bottom:1px solid var(--line); align-items:center; }}
  .lane-return {{ grid-column:2; position:relative; align-self:stretch; margin:1.5em calc(.5 * var(--vw)); padding-left:.5em; color:var(--accent); border:2px solid currentColor; border-left:0; writing-mode:vertical-rl; text-align:center; }}
  .lane-return::before {{ content:""; position:absolute; top:-.33em; left:-.2em; border:.28em solid transparent; border-right-color:currentColor; }}
  .contrast-split {{ flex: 1; display: grid; grid-template-columns: 1.05fr 1fr; gap: calc(2.4 * var(--vw)); align-items: stretch; min-height: 0; }}
  .contrast-panel {{ background: var(--grey-1); border-top: 3px solid var(--accent); padding: calc(2.6 * var(--vh)) calc(2 * var(--vw)); display: flex; flex-direction: column; gap: calc(2 * var(--vh)); border-radius: var(--radius-card); }}
  .contrast-cols {{ flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: calc(1.6 * var(--vw)); padding-top: calc(1.6 * var(--vh)); border-top: 1px solid var(--line); }}
  .contrast-tag {{ font-family: ui-monospace, monospace; font-size: 13px; font-weight: 700; color: var(--text-secondary); margin-bottom: calc(1.2 * var(--vh)); }}
  .contrast-tag.is-accent {{ color: var(--accent); }}
  .clean-list {{ list-style: none; display: flex; flex-direction: column; gap: calc(1.4 * var(--vh)); }}
  .clean-list li {{ font-size: clamp(14px, calc(1.2 * var(--vw)), 18px); line-height: 1.45; color: var(--text-primary); padding-left: 1.1em; position: relative; }}
  .clean-list li::before {{ content: ""; position: absolute; left: 0; top: .58em; width: 6px; height: 6px; background: var(--text-helper); }}
  .clean-list.is-accent li::before {{ background: var(--accent); }}
  .asset-stack {{ display: grid; grid-template-rows: repeat(3, 1fr); gap: calc(1.6 * var(--vh)); }}
  .asset-row {{ background: var(--grey-1); border-left: 3px solid var(--line); padding: calc(2 * var(--vh)) calc(1.6 * var(--vw)); display: flex; align-items: center; gap: calc(1.6 * var(--vw)); border-radius: var(--radius-card); }}
  .asset-row.is-accent {{ background: var(--accent-soft); border-left-color: var(--accent); }}
  .asset-rank {{ font-size: clamp(24px, calc(2.5 * var(--vw)), 38px); font-weight: 300; color: var(--accent); line-height: 1; }}
  .asset-title {{ font-size: clamp(16px, calc(1.4 * var(--vw)), 21px); font-weight: 600; }}
  .asset-desc {{ font-size: clamp(13px, calc(1.15 * var(--vw)), 17px); color: var(--text-secondary); margin-top: calc(.5 * var(--vh)); }}

  /* Process Flow */
  .pipe-track {{ flex: 1; display: flex; align-items: stretch; gap: calc(.8 * var(--vw)); padding: calc(1 * var(--vh)) 0; }}
  .pipe-node {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: calc(2 * var(--vh)); padding: calc(3 * var(--vh)) calc(1.4 * var(--vw)); text-align: center; border-right: 1px solid var(--line-subtle); }}
  .pipe-node:last-child {{ border-right: none; }}
  .pipe-node.is-highlight {{ background: var(--accent-soft); border: 1.5px solid var(--accent); border-radius: var(--radius-card); }}
  .pipe-icon {{ width: clamp(40px, calc(3.6 * var(--vw)), 56px); height: clamp(40px, calc(3.6 * var(--vw)), 56px); color: var(--accent); }}
  .pipe-code {{ font-size: clamp(18px, calc(1.75 * var(--vw)), 26px); font-weight: 700; }}
  .pipe-desc {{ font-size: clamp(14px, calc(1.25 * var(--vw)), 19px); color: var(--text-secondary); }}
  .pipe-arrow {{ width: 26px; color: var(--text-helper); flex: 0 0 auto; display: flex; align-items: center; }}
  .badge-strip {{ display: flex; gap: calc(1.4 * var(--vw)); border-top: 1px solid var(--line); padding-top: calc(2.2 * var(--vh)); flex: 0 0 auto; }}
  .status-pill {{ flex: 1; text-align: center; padding: calc(1.4 * var(--vh)) calc(1.2 * var(--vw)); border-radius: 999px; font-size: clamp(13px, calc(1.15 * var(--vw)), 17px); background: var(--accent-soft); border: 1px solid var(--line); }}
  .status-pill.is-primary {{ background: var(--accent); color: var(--accent-ink); border-color: var(--accent); font-weight: 600; }}

  /* KPI & Stepper */
  .duo-split {{ flex: 1; display: grid; grid-template-columns: 1fr 1px 1.1fr; gap: calc(3.4 * var(--vw)); min-height: 0; }}
  .vrule {{ background: var(--line); }}
  .duo-left, .duo-right {{ display: flex; flex-direction: column; gap: calc(2 * var(--vh)); min-height: 0; }}
  .col-heading {{ font-size: clamp(17px, calc(1.55 * var(--vw)), 23px); font-weight: 600; }}
  .kpi-stack {{ flex: 1; display: flex; flex-direction: column; justify-content: space-evenly; gap: calc(2 * var(--vh)); }}
  .kpi-row {{ display: flex; align-items: center; gap: calc(1.6 * var(--vw)); }}
  .kpi-icon {{ width: clamp(32px, calc(2.8 * var(--vw)), 44px); height: clamp(32px, calc(2.8 * var(--vw)), 44px); color: var(--text-primary); flex-shrink: 0; }}
  .kpi-val {{ font-size: clamp(30px, calc(3.2 * var(--vw)), 52px); font-weight: 700; color: var(--accent); line-height: 1.05; }}
  .kpi-lbl {{ font-size: clamp(14px, calc(1.3 * var(--vw)), 20px); color: var(--text-secondary); margin-top: calc(.4 * var(--vh)); }}
  .boundary-note {{ font-size: clamp(12px, calc(1 * var(--vw)), 15px); color: var(--text-helper); }}
  .stepper {{ flex: 1; display: flex; flex-direction: column; justify-content: space-evenly; gap: calc(1.8 * var(--vh)); position: relative; padding-left: calc(1.4 * var(--vw)); }}
  .stepper::before {{ content: ""; position: absolute; left: calc(calc(1.4 * var(--vw)) + 6px); top: 10%; bottom: 10%; width: 1.5px; background: var(--line); }}
  .step-item {{ position: relative; display: flex; align-items: center; gap: calc(1.2 * var(--vw)); padding: calc(1.6 * var(--vh)) calc(1.4 * var(--vw)) calc(1.6 * var(--vh)) calc(2.4 * var(--vw)); border-radius: 999px; }}
  .step-item.is-highlight {{ background: var(--accent-soft); }}
  .step-dot {{ position: absolute; left: 0; width: 13px; height: 13px; border-radius: 50%; background: #c8d3e3; border: 2px solid var(--paper); }}
  .step-item.is-highlight .step-dot {{ background: var(--accent); }}
  .step-title {{ flex: 1; font-size: clamp(15px, calc(1.4 * var(--vw)), 22px); font-weight: 500; }}
  .step-badge {{ font-size: clamp(12px, calc(1 * var(--vw)), 15px); padding: calc(.5 * var(--vh)) calc(1 * var(--vw)); border-radius: 6px; border: 1px solid var(--line); background: var(--paper); color: var(--text-secondary); }}
  .step-item.is-highlight .step-badge {{ border-color: var(--accent); color: var(--accent); background: #fff; font-weight: 600; }}

  /* Cycle Ring */
  .eco-body {{ gap: calc(1.8 * var(--vh)); }}
  .eco-header {{ display: flex; justify-content: space-between; align-items: baseline; gap: calc(1.4 * var(--vw)); }}
  .eco-legend {{ display: flex; gap: calc(1.4 * var(--vw)); font-size: clamp(12px, calc(1 * var(--vw)), 15px); color: var(--text-secondary); white-space: nowrap; }}
  .eco-legend .dot {{ display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #bcc7d6; margin-right: 6px; }}
  .eco-legend .dot.is-active {{ background: var(--accent); }}
  .eco-stage {{ flex: 1; display: grid; grid-template-columns: 1fr minmax(240px, calc(24 * var(--vw))) 1fr; gap: calc(2 * var(--vw)); align-items: stretch; min-height: 0; }}
  .eco-col {{ display: flex; flex-direction: column; justify-content: space-between; gap: calc(1.4 * var(--vh)); }}
  .eco-center {{ display: flex; align-items: center; justify-content: center; }}
  .eco-stage-image {{ grid-template-columns: minmax(0, 1fr) calc(29 * var(--vw)) minmax(0, 1fr); align-items: center; }}
  .eco-stage-image .eco-col {{ height: min(100%, calc(52 * var(--vh))); justify-content: space-around; }}
  .eco-stage-image .eco-card {{ flex: 0 0 auto; min-height: calc(9 * var(--vh)); overflow-wrap: anywhere; transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease; }}
  .eco-stage-image .eco-card.is-hover-linked {{ border-color: var(--accent); background: var(--accent-soft); box-shadow: 0 6px 18px rgba(17,20,24,.1); transform: translateY(-2px); }}
  .eco-stage-image .eco-num {{ color: var(--accent-deep); }}
  .eco-ring-wrap {{ position: relative; width: min(100%, calc(52 * var(--vh))); aspect-ratio: 1 / 1; display: grid; place-items: center; }}
  .eco-ring-wrap .eco-image, .eco-ring-wrap .eco-vector {{ width: 100%; height: 100%; max-height: none; }}
  .eco-hit-layer {{ position: absolute; inset: 0; width: 100%; height: 100%; z-index: 4; }}
  .eco-hit {{ fill: transparent; stroke: transparent; stroke-width: 3; cursor: pointer; outline: none; transition: fill .18s ease, stroke .18s ease; }}
  .eco-hit:hover, .eco-hit:focus-visible, .eco-hit.is-linked {{ fill: rgba(255,255,255,.22); stroke: var(--accent); }}
  .eco-tooltip {{ position: absolute; z-index: 12; width: min(260px, 86%); padding: 10px 13px; border-radius: 8px; background: rgba(17,20,24,.94); color: #f8fafc; border-top: 3px solid var(--accent); box-shadow: 0 12px 28px rgba(0,0,0,.24); pointer-events: none; opacity: 0; transition: opacity .16s ease, transform .16s ease; font-size: 13px; line-height: 1.5; }}
  .eco-tooltip.is-visible {{ opacity: 1; }}
  .eco-tooltip.is-tl {{ left: 0; top: 0; transform: translate(-6%, -16%); }}
  .eco-tooltip.is-tr {{ right: 0; top: 0; transform: translate(6%, -16%); }}
  .eco-tooltip.is-bl {{ left: 0; bottom: 0; transform: translate(-6%, 16%); }}
  .eco-tooltip.is-br {{ right: 0; bottom: 0; transform: translate(6%, 16%); }}
  .eco-tooltip-title {{ font-weight: 700; color: #ffffff; margin-bottom: 4px; font-size: 13.5px; }}
  .eco-tooltip-body {{ color: #e2e8f0; font-size: 12.5px; }}
  .has-tip {{ cursor: pointer; transition: border-color .16s ease, box-shadow .16s ease, transform .16s ease; }}
  .has-tip:hover, .has-tip:focus-visible {{ border-color: var(--accent); box-shadow: 0 8px 22px rgba(17,20,24,.1); transform: translateY(-2px); outline: none; }}
  .block-tooltip {{ position: absolute; z-index: 16; max-width: min(320px, calc(42 * var(--vw))); padding: 10px 14px; border-radius: 8px; background: rgba(17,20,24,.94); color: #f8fafc; border-top: 3px solid var(--accent); box-shadow: 0 12px 28px rgba(0,0,0,.24); pointer-events: none; opacity: 0; transition: opacity .15s ease; font-size: 13px; line-height: 1.5; }}
  .block-tooltip.is-visible {{ opacity: 1; }}
  body.is-editing .eco-hit-layer, body.is-editing .eco-tooltip, body.is-editing .block-tooltip, #overview .eco-tooltip, #overview .block-tooltip {{ display: none !important; }}
  .eco-image {{ display: block; width: 100%; max-height: calc(52 * var(--vh)); object-fit: contain; clip-path: circle(closest-side); }}
  .eco-vector {{ display: block; width: min(100%, calc(54 * var(--vh))); height: auto; }}
  @media screen and (prefers-reduced-motion: no-preference) {{
    #deck > .slide.is-active .eco-float-in.is-motion-pending {{ opacity: 0; }}
    #deck > .slide.is-active .eco-float-in.is-motion-ready {{
      animation: eco-float-in 1s cubic-bezier(.22,.61,.36,1) backwards;
    }}
    @keyframes eco-float-in {{
      from {{ opacity: .1; transform: translateY(clamp(32px, calc(7 * var(--vh)), 72px)); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
  }}
  .eco-svg {{ width: min(100%, calc(46 * var(--vh))); height: auto; display: block; }}
  .eco-card {{ flex: 1; display: flex; align-items: center; gap: calc(1 * var(--vw)); padding: calc(1.2 * var(--vh)) calc(1.2 * var(--vw)); background: var(--grey-1); border: 1px solid var(--line); border-radius: var(--radius-card); }}
  .eco-card.is-active {{ background: var(--accent-soft); border: 1.5px solid var(--accent); }}
  .eco-icon {{ width: clamp(32px, calc(2.8 * var(--vw)), 42px); height: clamp(32px, calc(2.8 * var(--vw)), 42px); border-radius: 50%; background: var(--paper); border: 1px solid var(--line); display: flex; align-items: center; justify-content: center; flex-shrink: 0; color: var(--text-secondary); padding: 7px; }}
  .eco-card.is-active .eco-icon {{ background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }}
  .eco-head {{ font-size: clamp(14px, calc(1.3 * var(--vw)), 20px); font-weight: 600; }}
  .eco-num {{ font-family: ui-monospace, monospace; color: var(--text-helper); margin-right: 4px; }}
  .eco-card.is-active .eco-num {{ color: var(--accent); }}
  .eco-scope {{ font-size: clamp(12px, calc(1.05 * var(--vw)), 16px); color: var(--text-secondary); margin-top: 2px; }}
  .banner-box {{ padding: calc(1.6 * var(--vh)) calc(1.6 * var(--vw)); background: var(--accent-soft); border-left: 4px solid var(--accent); font-size: clamp(13px, calc(1.15 * var(--vw)), 18px); font-weight: 500; flex: 0 0 auto; }}

  /* 2x2 Matrix Quadrant */
  .matrix-area {{ flex: 1; display: grid; grid-template-columns: auto 1fr; gap: calc(1.4 * var(--vw)); min-height: 0; }}
  .matrix-y {{ writing-mode: vertical-rl; transform: rotate(180deg); text-align: center; font-family: ui-monospace, monospace; font-size: clamp(12px, calc(1 * var(--vw)), 15px); font-weight: 600; color: var(--text-secondary); letter-spacing: .12em; }}
  .matrix-grid {{ display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; gap: calc(1.6 * var(--vw)); min-height: 0; }}
  .quad-card {{ background: var(--grey-1); border: 1px solid var(--line); border-radius: var(--radius-card); padding: calc(2.2 * var(--vh)) calc(1.8 * var(--vw)); display: flex; flex-direction: column; justify-content: space-between; gap: calc(1.2 * var(--vh)); }}
  .quad-card.is-highlight {{ background: var(--accent-soft); border: 2px solid var(--accent); }}
  .quad-tag {{ font-family: ui-monospace, monospace; font-size: clamp(11px, calc(.95 * var(--vw)), 14px); font-weight: 700; color: var(--accent); }}
  .quad-title {{ font-size: clamp(18px, calc(1.7 * var(--vw)), 26px); font-weight: 700; }}
  .quad-items {{ display: flex; flex-wrap: wrap; gap: calc(.8 * var(--vw)); }}
  .quad-pill {{ padding: calc(.6 * var(--vh)) calc(1 * var(--vw)); background: var(--paper); border: 1px solid var(--line); border-radius: 6px; font-size: clamp(13px, calc(1.15 * var(--vw)), 17px); color: var(--text-secondary); }}
  .matrix-foot {{ display: flex; flex-direction: column; gap: calc(1 * var(--vh)); flex: 0 0 auto; }}
  .matrix-x {{ text-align: right; font-family: ui-monospace, monospace; font-size: clamp(12px, calc(1 * var(--vw)), 15px); font-weight: 600; color: var(--text-secondary); letter-spacing: .08em; }}

  /* Funnel (65/35 Data-Dense Layout) */
  .funnel-split {{ flex: 1; display: grid; grid-template-columns: 1.45fr 1px 1fr; gap: calc(2.8 * var(--vw)); min-height: 0; align-items: stretch; }}
  .funnel-stack {{ display: flex; flex-direction: column; justify-content: space-evenly; gap: calc(2 * var(--vh)); }}
  .funnel-row {{ display: flex; align-items: center; gap: calc(1.2 * var(--vw)); }}
  .funnel-bar {{ display: flex; align-items: center; justify-content: space-between; padding: calc(2 * var(--vh)) calc(1.6 * var(--vw)); background: var(--grey-1); border: 1.5px solid var(--line); border-radius: var(--radius-card); min-width: 34%; }}
  .funnel-bar.is-highlight {{ background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }}
  .funnel-lbl {{ font-size: clamp(14px, calc(1.25 * var(--vw)), 19px); font-weight: 600; }}
  .funnel-val {{ font-family: ui-monospace, monospace; font-size: clamp(15px, calc(1.35 * var(--vw)), 21px); font-weight: 700; }}
  .funnel-rate {{ font-family: ui-monospace, monospace; font-size: clamp(12px, calc(1.05 * var(--vw)), 16px); color: var(--text-secondary); white-space: nowrap; }}
  .funnel-rate.is-highlight {{ color: var(--accent); font-weight: 700; }}
  .insight-col {{ display: flex; flex-direction: column; gap: calc(1.8 * var(--vh)); min-height: 0; }}
  .insight-stack {{ flex: 1; display: flex; flex-direction: column; justify-content: space-evenly; gap: calc(1.6 * var(--vh)); }}
  .insight-card {{ padding: calc(1.8 * var(--vh)) calc(1.4 * var(--vw)); background: var(--grey-1); border-left: 3px solid var(--line); border-radius: var(--radius-card); display: flex; flex-direction: column; gap: calc(.6 * var(--vh)); }}
  .insight-card.is-accent {{ background: var(--accent-soft); border-left: 4px solid var(--accent); }}
  .insight-title {{ font-size: clamp(15px, calc(1.35 * var(--vw)), 20px); font-weight: 700; }}
  .insight-desc {{ font-size: clamp(13px, calc(1.1 * var(--vw)), 17px); color: var(--text-secondary); line-height: 1.45; }}

  /* Comparison Scorecard */
  .score-wrap {{ flex: 1; display: flex; align-items: center; min-height: 0; }}
  .score-table {{ width: 100%; height: 100%; border-collapse: separate; border-spacing: calc(.8 * var(--vw)) 0; table-layout: fixed; }}
  .score-table th, .score-table td {{ padding: calc(2 * var(--vh)) calc(1.4 * var(--vw)); text-align: center; border-bottom: 1px solid var(--line); font-size: clamp(14px, calc(1.25 * var(--vw)), 19px); }}
  .score-table th {{ font-weight: 700; background: var(--grey-1); border-top: 2px solid var(--line); }}
  .score-table th:first-child, .score-table td:first-child {{ text-align: left; font-weight: 600; color: var(--text-secondary); }}
  .score-table th.is-rec {{ background: var(--accent); color: var(--accent-ink); border-top: 3px solid var(--accent); }}
  .score-table td.is-rec {{ background: var(--accent-soft); font-weight: 700; color: var(--text-primary); border-left: 1.5px solid var(--accent); border-right: 1.5px solid var(--accent); }}
  .score-table tbody tr:last-child td.is-rec {{ border-bottom: 2px solid var(--accent); }}

  /* Timeline & Action */
  .roadmap-body {{ gap: calc(2.8 * var(--vh)); }}
  .timeline-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: calc(2.4 * var(--vw)); flex: 0 0 auto; padding-top: calc(1 * var(--vh)); }}
  .phase-col {{ display: flex; flex-direction: column; gap: calc(1.2 * var(--vh)); }}
  .phase-head {{ display: flex; align-items: center; gap: calc(1 * var(--vw)); }}
  .phase-num {{ font-size: clamp(22px, calc(2.2 * var(--vw)), 34px); font-weight: 600; color: #9aa7b8; }}
  .phase-col.is-current .phase-num, .phase-col.is-current .phase-name {{ color: var(--accent); }}
  .phase-line {{ flex: 1; height: 2px; background: var(--line); display: flex; align-items: center; justify-content: center; }}
  .phase-col.is-current .phase-line {{ background: var(--accent); }}
  .phase-dot {{ width: 11px; height: 11px; border-radius: 50%; background: #c2cddc; }}
  .phase-col.is-current .phase-dot {{ background: var(--accent); }}
  .phase-name {{ font-size: clamp(16px, calc(1.5 * var(--vw)), 23px); font-weight: 600; color: var(--text-secondary); }}
  .tag-row {{ display: flex; gap: calc(.7 * var(--vw)); flex-wrap: wrap; }}
  .mini-tag {{ font-family: ui-monospace, monospace; font-size: clamp(11px, calc(.95 * var(--vw)), 14px); padding: calc(.5 * var(--vh)) calc(.9 * var(--vw)); background: var(--grey-1); border: 1px solid var(--line); border-radius: 4px; }}
  .ask-box {{ flex: 1; background: #fff; border: 1.5px solid var(--accent); border-top: 4px solid var(--accent); border-radius: var(--radius-card); padding: calc(2.4 * var(--vh)) calc(2 * var(--vw)); display: flex; flex-direction: column; justify-content: space-between; gap: calc(1.6 * var(--vh)); }}
  .ask-title {{ font-size: clamp(16px, calc(1.55 * var(--vw)), 23px); font-weight: 700; }}
  .ask-list {{ flex: 1; display: flex; flex-direction: column; justify-content: space-evenly; gap: calc(1.2 * var(--vh)); }}
  .ask-row {{ display: flex; align-items: center; gap: calc(1.2 * var(--vw)); }}
  .ask-num {{ width: clamp(40px, calc(3.4 * var(--vw)), 52px); height: clamp(36px, calc(4.8 * var(--vh)), 48px); display: flex; align-items: center; justify-content: center; background: var(--accent-soft); border: 1px solid var(--line); border-radius: 6px; font-weight: 700; font-size: clamp(15px, calc(1.3 * var(--vw)), 20px); color: var(--accent); flex-shrink: 0; }}
  .ask-text {{ flex: 1; padding: calc(1.3 * var(--vh)) calc(1.4 * var(--vw)); background: var(--accent-soft); border-radius: 6px; font-size: clamp(14px, calc(1.3 * var(--vw)), 20px); }}

  /* Zero-Dependency Vector Chart Block (SVG + Optional MIT Chart.js Hook) */
  .chart-host {{ display: flex; flex-direction: column; gap: calc(1 * var(--vh)); padding: calc(1.6 * var(--vh)) calc(1.5 * var(--vw)); background: var(--grey-1); border: 1px solid var(--line); border-radius: var(--radius-card); min-height: 0; }}
  .chart-title {{ font-size: clamp(13px, calc(1.1 * var(--vw)), 17px); font-weight: 600; color: var(--text-primary); }}
  .chart-svg {{ width: 100%; height: auto; max-height: calc(44 * var(--vh)); display: block; overflow: visible; }}
  .chart-svg text {{ fill: var(--text-secondary); font-family: var(--font-sans); }}
  .chart-svg .chart-val {{ fill: var(--text-primary); font-weight: 600; }}
  .chart-svg .chart-grid {{ stroke: var(--line-subtle); stroke-width: 1; }}
  .chart-legend {{ display: flex; flex-wrap: wrap; gap: 8px 16px; font-size: clamp(11px, calc(0.95 * var(--vw)), 14px); color: var(--text-secondary); }}
  .chart-legend-item {{ display: inline-flex; align-items: center; gap: 6px; }}
  .chart-legend-dot {{ width: 10px; height: 10px; border-radius: 2px; flex-shrink: 0; }}

  /* Declarative Motion Presets (CSS-only default + Optional MIT Anime.js Hook) */
  @keyframes pptFadeUp {{ from {{ opacity: 0; transform: translateY(18px); }} to {{ opacity: 1; transform: translateY(0); }} }}
  @keyframes pptZoomIn {{ from {{ opacity: 0; transform: scale(0.95); }} to {{ opacity: 1; transform: scale(1); }} }}
  @keyframes pptSlideLeft {{ from {{ opacity: 0; transform: translateX(24px); }} to {{ opacity: 1; transform: translateX(0); }} }}
  @keyframes pptPopKpi {{ 0% {{ opacity: 0; transform: scale(0.88); }} 70% {{ opacity: 1; transform: scale(1.03); }} 100% {{ opacity: 1; transform: scale(1); }} }}
  @media screen and (prefers-reduced-motion: no-preference) {{
    body:not(.is-editing) .slide.is-active.is-motion-play [data-motion="fade-up"] {{ animation: pptFadeUp .42s cubic-bezier(.22,.61,.36,1) both; }}
    body:not(.is-editing) .slide.is-active.is-motion-play [data-motion="zoom-in"] {{ animation: pptZoomIn .42s cubic-bezier(.22,.61,.36,1) both; }}
    body:not(.is-editing) .slide.is-active.is-motion-play [data-motion="slide-left"] {{ animation: pptSlideLeft .42s cubic-bezier(.22,.61,.36,1) both; }}
    body:not(.is-editing) .slide.is-active.is-motion-play [data-motion="pop-kpi"] {{ animation: pptPopKpi .48s cubic-bezier(.22,.61,.36,1) both; }}
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .pillar-card,
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .grid-card,
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .layer-card,
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .quad-card,
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .insight-card,
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .funnel-row,
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .eco-card,
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .chart-host,
    body:not(.is-editing) .slide.is-active.is-motion-play [data-motion="stagger"] > * {{ animation: pptFadeUp .4s cubic-bezier(.22,.61,.36,1) both; }}
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .pillar-card:nth-child(2), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .grid-card:nth-child(2), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .quad-card:nth-child(2), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .funnel-row:nth-child(2), body:not(.is-editing) .slide.is-active.is-motion-play [data-motion="stagger"] > *:nth-child(2) {{ animation-delay: 80ms; }}
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .pillar-card:nth-child(3), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .grid-card:nth-child(3), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .quad-card:nth-child(3), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .funnel-row:nth-child(3), body:not(.is-editing) .slide.is-active.is-motion-play [data-motion="stagger"] > *:nth-child(3) {{ animation-delay: 160ms; }}
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .pillar-card:nth-child(4), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .grid-card:nth-child(4), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .quad-card:nth-child(4), body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="stagger"] .funnel-row:nth-child(4), body:not(.is-editing) .slide.is-active.is-motion-play [data-motion="stagger"] > *:nth-child(4) {{ animation-delay: 240ms; }}
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="fade-up"] .slide-body > * {{ animation: pptFadeUp .42s cubic-bezier(.22,.61,.36,1) both; }}
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="zoom-in"] .slide-body > * {{ animation: pptZoomIn .42s cubic-bezier(.22,.61,.36,1) both; }}
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="slide-left"] .slide-body > * {{ animation: pptSlideLeft .42s cubic-bezier(.22,.61,.36,1) both; }}
    body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="pop-kpi"] .kpi-val, body:not(.is-editing) .slide.is-active.is-motion-play[data-motion="pop-kpi"] .hero-num {{ animation: pptPopKpi .48s cubic-bezier(.22,.61,.36,1) both; }}
    #overview [data-motion], .pv-stage-box [data-motion], #overview .slide, .pv-stage-box .slide {{ animation: none !important; }}
  }}

  /* Scaled ESC Grid Overview */
  #overview {{ position: fixed; inset: 0; z-index: 100; background: rgba(243,244,246,.97); backdrop-filter: blur(10px); display: none; overflow-y: auto; padding: 32px 36px 60px; }}
  #overview.is-open {{ display: block; }}
  .ov-head {{ max-width: 1280px; margin: 0 auto 20px; display: flex; justify-content: space-between; align-items: center; }}
  .ov-head h3 {{ font-size: 18px; font-weight: 600; }}
  .ov-close {{ background: #111418; color: #fff; border: none; border-radius: 8px; padding: 7px 14px; cursor: pointer; font-size: 13px; }}
  .ov-grid {{ max-width: 1280px; margin: 0 auto; display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 22px; }}
  .ov-item {{ background: #fff; border: 2px solid var(--line); border-radius: 8px; overflow: hidden; cursor: pointer; transition: border-color .18s, transform .18s; }}
  .ov-item:hover {{ border-color: var(--accent); transform: translateY(-2px); }}
  .ov-item.is-current {{ border-color: var(--accent); box-shadow: 0 8px 24px rgba(29,78,216,.14); }}
  .ov-thumb {{ position: relative; width: 100%; aspect-ratio: 16 / 9; overflow: hidden; background: var(--paper); pointer-events: none; --vw: 12.8px; --vh: 7.2px; }}
  .ov-thumb > .slide {{ position: absolute !important; inset: auto !important; top: 0 !important; left: 0 !important; width: 1280px !important; height: 720px !important; opacity: 1 !important; transform-origin: top left !important; pointer-events: none !important; }}
  .ov-thumb .card {{ box-shadow: none; border: none; }}
  .ov-cap {{ padding: 9px 12px; font-size: 13px; font-weight: 500; color: var(--text-primary); border-top: 1px solid var(--line-subtle); display: flex; justify-content: space-between; gap: 8px; }}
  .ov-cap span:first-child {{ font-family: ui-monospace, monospace; color: var(--accent); font-weight: 700; }}

{PRESENTER_CSS}

  /* 16:9 Vector PDF Print Export */
  @page {{ size: 1280px 720px; margin: 0; }}
  @media print {{
    :root {{ --vw: 12.8px; --vh: 7.2px; }}
    html, body {{ display: block; width: 1280px; height: auto; background: var(--paper); overflow: visible; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    .dock, .edit-bar, #presenterOverlay, #audienceInk, #audienceCover, #overview, .eco-tooltip, .eco-hit-layer, .block-tooltip {{ display: none !important; }}
    .stage {{ display: block; width: 1280px; height: auto; padding: 0; }}
    .deck {{ width: 1280px; height: auto; transform: none !important; }}
    .slide {{ position: relative !important; width: 1280px !important; height: 720px !important; opacity: 1 !important; pointer-events: auto; page-break-after: always; break-after: page; }}
    .slide:last-child {{ page-break-after: auto; break-after: auto; }}
    .card {{ box-shadow: none; border: none; }}
  }}
</style>
</head>
<body{body_attr}>
{edit_bar_html}
<main class="stage" id="stage"><div class="deck" id="deck">{slides_html}</div></main>
<div id="overview" aria-label="网格总览"></div>
{presenter_dom(slide_count)}
{dock_html}
<script id="deck-data" type="application/json">{raw_json}</script>
<script>
(() => {{
  const deckEl = document.getElementById('deck');
  const deckData = JSON.parse(document.getElementById('deck-data').textContent || '{{}}');
  deckEl.querySelectorAll('[data-field]').forEach(el => el.dataset.initialText = el.textContent.trim());
  const counter = document.getElementById('counter');
  const overviewEl = document.getElementById('overview');
  const editBtn = document.getElementById('editBtn');
  const presenterBtn = document.getElementById('presenterBtn');
  const gridBtn = document.getElementById('gridBtn');
  const styleSelect = document.getElementById('styleSelect');
  const colorPicker = document.getElementById('colorPicker');
  const undoBtn = document.getElementById('undoBtn');
  const isFinal = document.body.dataset.exported === 'final';
  const urlParams = new URLSearchParams(location.search);
  const requestedMode = urlParams.get('mode') || 'deck';
  const sessionId = urlParams.get('session') || Math.random().toString(36).slice(2, 10);
  const originalTitle = document.title;
  const historyStack = [];
  let mode = 'deck';
  let idx = 0;
  let activeSlide = null;
  let motionRun = 0;

  function getSlides() {{ return Array.from(deckEl.querySelectorAll('.slide')); }}
  function hexToRgb(hex) {{ const n = parseInt(hex.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; }}
  function shade(hex, f) {{
    const [r, g, b] = hexToRgb(hex).map(v => Math.max(0, Math.min(255, Math.round(v * f))));
    return '#' + [r, g, b].map(v => v.toString(16).padStart(2, '0')).join('');
  }}
  function tint(hex, a) {{
    const [r, g, b] = hexToRgb(hex).map(v => Math.round(255 - (255 - v) * a));
    return '#' + [r, g, b].map(v => v.toString(16).padStart(2, '0')).join('');
  }}
  function applyAccent(hex) {{
    if (!hex || !hex.startsWith('#')) return;
    const root = document.documentElement.style;
    const isDark = document.documentElement.dataset.style === 'pitch-dark';
    const [r, g, b] = hexToRgb(hex);
    root.setProperty('--accent', hex);
    root.setProperty('--accent-deep', shade(hex, 0.62));
    root.setProperty('--accent-bright', shade(hex, 1.25));
    root.setProperty('--accent-soft', isDark ? `rgba(${{r}},${{g}},${{b}},0.16)` : tint(hex, 0.08));
    if (colorPicker) colorPicker.value = hex;
  }}
  function applyStyle(styleName) {{
    const valid = ['swiss', 'magazine', 'minimal', 'pitch-dark', 'academic', 'bento-warm'];
    const next = valid.includes(styleName) ? styleName : 'swiss';
    document.documentElement.dataset.style = next;
    if (styleSelect) styleSelect.value = next;
    applyAccent(colorPicker ? colorPicker.value : '{esc(accent)}');
  }}

  function pushHistory() {{
    historyStack.push({{
      deckHtml: deckEl.innerHTML,
      slidesData: JSON.parse(JSON.stringify(deckData.slides || [])),
      idx,
      style: document.documentElement.dataset.style || 'swiss',
      accent: colorPicker ? colorPicker.value : '{esc(accent)}',
    }});
    if (historyStack.length > 30) historyStack.shift();
    if (undoBtn) undoBtn.disabled = historyStack.length === 0;
  }}
  function restoreHistory() {{
    if (!historyStack.length) return;
    const snap = historyStack.pop();
    deckEl.innerHTML = snap.deckHtml;
    deckData.slides = snap.slidesData;
    applyStyle(snap.style);
    applyAccent(snap.accent);
    if (document.body.classList.contains('is-editing')) {{
      deckEl.querySelectorAll('[data-editable]').forEach(el => el.setAttribute('contenteditable', 'true'));
    }}
    renumberSlides();
    show(snap.idx);
    if (undoBtn) undoBtn.disabled = historyStack.length === 0;
  }}
  function renumberSlides() {{
    const list = getSlides();
    const total = String(list.length).padStart(2, '0');
    list.forEach((sec, i) => {{
      sec.dataset.index = String(i);
      const pageSpan = sec.querySelector('.chrome span:last-child');
      if (pageSpan) pageSpan.textContent = String(i + 1).padStart(2, '0') + ' / ' + total;
      const titleEl = sec.querySelector('[data-field="title"]');
      if (titleEl) sec.dataset.title = titleEl.textContent.trim();
    }});
    if (counter) counter.textContent = (idx + 1) + ' / ' + list.length;
  }}

  /* =============== Dual-Screen Presenter View & Audience Sync =============== */
  const syncChannelName = 'exec-ppt-sync:' + location.pathname + ':' + sessionId;
  const syncStorageKey = 'exec-ppt-sync-msg:' + location.pathname + ':' + sessionId;
  const noteStoragePrefix = 'exec-ppt-note:' + location.pathname + ':';
  const noteSizeKey = 'exec-ppt-note-size';
  const pvPrefsKey = 'exec-ppt-pv-prefs:' + location.pathname;
  let bc = null, transportInit = false, audienceWin = null, popupBlocked = false, pvResizeObs = null;
  let audienceOpenedAt = 0, lastAckAt = 0, screenMode = 'normal';
  function readStoredValue(key) {{
    try {{ return localStorage.getItem(key); }}
    catch (_) {{ return null; }}
  }}
  function loadPresenterPrefs() {{
    const cfg = (deckData && deckData.presenter) || {{}};
    const base = {{
      timerMode: ['off', 'stopwatch', 'countdown'].includes(cfg.timerMode) ? cfg.timerMode : 'off',
      countdownMinutes: Math.max(1, Math.min(180, Number(cfg.countdownMinutes) || 15)),
      rehearsal: Boolean(cfg.rehearsal),
      showNextSlide: cfg.showNextSlide !== false,
    }};
    try {{
      const saved = JSON.parse(readStoredValue(pvPrefsKey) || 'null');
      if (saved && typeof saved === 'object') Object.assign(base, saved);
    }} catch (_) {{}}
    return base;
  }}
  const pvPrefs = loadPresenterPrefs();
  function savePresenterPrefs() {{ try {{ localStorage.setItem(pvPrefsKey, JSON.stringify(pvPrefs)); }} catch (_) {{}} }}
  let pvNoteSize = Number(readStoredValue(noteSizeKey) || 16);
  let renderedNoteId = '', noteSaveTimer = 0;
  let timerRunning = false, totalElapsed = 0, totalStart = 0, slideElapsed = [], slideStart = 0, timedIdx = 0;
  let inkTool = 'none', inkPointerDown = false, draftCircle = null, circles = [], audienceCircles = [];
  let laserPt = null, audienceLaserPt = null, laserHideAt = 0, audienceLaserHideAt = 0, lastLaserSent = 0;
  const seenNonces = new Set();

  function formatDuration(ms) {{
    const neg = ms < 0;
    const s = Math.floor(Math.abs(ms) / 1000);
    return (neg ? '-' : '') + String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  }}
  function defaultNoteText(slideObj) {{
    const n = (slideObj && slideObj.speakerNotes) || {{}};
    const blocks = [];
    if (Array.isArray(n.talk) && n.talk.length) blocks.push('【讲述要点】\\n' + n.talk.map(t => '• ' + t).join('\\n'));
    if (n.transition) blocks.push('【转场过渡】\\n' + n.transition);
    return blocks.join('\\n\\n') || '（本页暂无预设口播备注，可直接在此输入）';
  }}
  function initTransport() {{
    if (transportInit) return;
    transportInit = true;
    if ('BroadcastChannel' in window) {{
      try {{ bc = new BroadcastChannel(syncChannelName); bc.onmessage = (e) => handleSyncMessage(e.data); }} catch (_) {{}}
    }}
    window.addEventListener('message', (e) => handleSyncMessage(e.data));
    window.addEventListener('storage', (e) => {{
      if (e.key === syncStorageKey && e.newValue) {{
        try {{ handleSyncMessage(JSON.parse(e.newValue)); }} catch (_) {{}}
      }}
    }});
  }}
  function sendSync(payload, persist = true) {{
    const msg = Object.assign({{
      __execPptSync: 1, session: sessionId, role: mode,
      nonce: Math.random().toString(36).slice(2) + Date.now().toString(36),
    }}, payload);
    try {{ bc?.postMessage(msg); }} catch (_) {{}}
    if (persist) {{ try {{ localStorage.setItem(syncStorageKey, JSON.stringify(msg)); }} catch (_) {{}} }}
    try {{ if (mode === 'presenter' && audienceWin && !audienceWin.closed) audienceWin.postMessage(msg, '*'); }} catch (_) {{}}
    try {{ if (mode === 'audience' && window.opener && !window.opener.closed) window.opener.postMessage(msg, '*'); }} catch (_) {{}}
  }}
  function applyAudienceCover(nextMode, ended = false) {{
    const cover = document.getElementById('audienceCover');
    if (!cover) return;
    if (ended) {{
      cover.style.background = '#101216'; cover.style.color = '#f5f6f7';
      cover.textContent = '演示已结束'; cover.classList.add('is-open');
      return;
    }}
    if (nextMode === 'black' || nextMode === 'white') {{
      cover.style.background = nextMode === 'black' ? '#000000' : '#ffffff';
      cover.style.color = nextMode === 'black' ? '#ffffff' : '#000000';
      cover.textContent = ''; cover.classList.add('is-open');
    }} else {{
      cover.classList.remove('is-open'); cover.textContent = '';
    }}
  }}
  function handleSyncMessage(msg) {{
    if (!msg || msg.__execPptSync !== 1 || msg.session !== sessionId || msg.role === mode) return;
    if (msg.nonce) {{
      if (seenNonces.has(msg.nonce)) return;
      seenNonces.add(msg.nonce);
      if (seenNonces.size > 200) seenNonces.clear();
    }}
    if (mode === 'presenter') {{
      if (msg.type === 'ready') {{ popupBlocked = false; pushAudienceState(); }}
      else if (msg.type === 'ack') {{ lastAckAt = Date.now(); updateSyncBadge(); }}
      return;
    }}
    if (mode !== 'audience') return;
    if (msg.type === 'bye') {{ applyAudienceCover('normal', true); setTimeout(() => {{ try {{ window.close(); }} catch (_) {{}} }}, 150); return; }}
    if (msg.type === 'screen') {{ applyAudienceCover(msg.screenMode); return; }}
    if (msg.type === 'laser' && Number(msg.index) === idx) {{ audienceLaserPt = msg.point || null; audienceLaserHideAt = Date.now() + 700; renderAllInks(); return; }}
    if (msg.type === 'circle' && Number(msg.index) === idx && msg.circle) {{ audienceCircles.push(msg.circle); renderAllInks(); return; }}
    if (msg.type === 'clear' && Number(msg.index) === idx) {{ audienceCircles = []; renderAllInks(); return; }}
    if (msg.type === 'goto' || msg.type === 'ping') {{
      if (msg.type === 'goto') {{
        if (msg.style) applyStyle(msg.style);
        if (msg.accent) applyAccent(msg.accent);
        audienceCircles = Array.isArray(msg.circles) ? msg.circles : [];
        applyAudienceCover(msg.screenMode);
        show(Number(msg.index));
      }}
      sendSync({{ type: 'ack', index: idx }}, false);
    }}
  }}
  function pushAudienceState() {{
    if (mode !== 'presenter' || screenMode === 'frozen') return;
    sendSync({{
      type: 'goto', index: idx,
      style: document.documentElement.dataset.style || 'swiss',
      accent: colorPicker ? colorPicker.value : '{esc(accent)}',
      screenMode, circles,
    }});
  }}
  function getSyncState() {{
    if (popupBlocked) return 'blocked';
    if (audienceWin && audienceWin.closed) return 'disconnected';
    if (screenMode === 'frozen') return 'frozen';
    if (!lastAckAt) return audienceOpenedAt && Date.now() - audienceOpenedAt < 2500 ? 'connecting' : 'disconnected';
    if (Date.now() - lastAckAt > 2800) return 'disconnected';
    return 'synced';
  }}
  function updateSyncBadge() {{
    const el = document.getElementById('pvSyncStatus');
    if (!el) return;
    const st = getSyncState();
    const textMap = {{ blocked: '弹窗被拦截', disconnected: '未连接', connecting: '连接中', frozen: '已冻结', synced: '已同步 · 第 ' + (idx + 1) + ' 页' }};
    el.dataset.state = st;
    el.textContent = '观众屏 · ' + (textMap[st] || '未连接');
  }}
  function openAudienceWindow() {{
    initTransport();
    popupBlocked = false; audienceOpenedAt = Date.now(); lastAckAt = 0;
    if (screenMode === 'frozen') setScreenMode('normal');
    const url = new URL(location.href);
    url.hash = '';
    url.searchParams.set('mode', 'audience');
    url.searchParams.set('session', sessionId);
    url.searchParams.set('slide', String(idx + 1));
    audienceWin = window.open(url.href, 'exec-ppt-audience-' + sessionId, 'popup=yes,width=1280,height=720');
    if (!audienceWin) popupBlocked = true;
    updateSyncBadge();
  }}
  function setScreenMode(next) {{
    const wasFrozen = screenMode === 'frozen';
    screenMode = screenMode === next ? 'normal' : next;
    document.getElementById('pvBlackBtn')?.classList.toggle('is-active', screenMode === 'black');
    document.getElementById('pvWhiteBtn')?.classList.toggle('is-active', screenMode === 'white');
    document.getElementById('pvFreezeBtn')?.classList.toggle('is-active', screenMode === 'frozen');
    sendSync({{ type: 'screen', screenMode }});
    if (wasFrozen && screenMode !== 'frozen') pushAudienceState();
    updateSyncBadge();
  }}
  function sizeCanvas(canvas, w, h) {{
    if (!canvas || !w || !h) return;
    canvas.style.width = w + 'px'; canvas.style.height = h + 'px';
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const pw = Math.round(w * dpr), ph = Math.round(h * dpr);
    if (canvas.width !== pw || canvas.height !== ph) {{ canvas.width = pw; canvas.height = ph; }}
  }}
  function drawOverlayInk(canvas, list, laser, draft) {{
    if (!canvas) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    sizeCanvas(canvas, w, h);
    const ctx = canvas.getContext('2d');
    const dpr = canvas.width / w;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const drawCircle = (c, alpha) => {{
      const x1 = c.x1 * w, y1 = c.y1 * h, x2 = c.x2 * w, y2 = c.y2 * h;
      ctx.save(); ctx.globalAlpha = alpha; ctx.strokeStyle = '#ff4f59'; ctx.lineWidth = Math.max(3, w * 0.0045);
      ctx.beginPath(); ctx.ellipse((x1 + x2) / 2, (y1 + y2) / 2, Math.abs(x2 - x1) / 2, Math.abs(y2 - y1) / 2, 0, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    }};
    (list || []).forEach(c => drawCircle(c, 1));
    if (draft) drawCircle(draft, 0.72);
    if (laser) {{
      const lx = laser.x * w, ly = laser.y * h, r = Math.max(6, w * 0.008);
      const grad = ctx.createRadialGradient(lx, ly, 0, lx, ly, r * 2.6);
      grad.addColorStop(0, 'rgba(255,255,255,.98)'); grad.addColorStop(0.25, 'rgba(255,64,72,.96)'); grad.addColorStop(1, 'rgba(255,64,72,0)');
      ctx.fillStyle = grad; ctx.beginPath(); ctx.arc(lx, ly, r * 2.6, 0, Math.PI * 2); ctx.fill();
    }}
  }}
  function renderAllInks() {{
    const now = Date.now();
    if (now > laserHideAt) laserPt = null;
    if (now > audienceLaserHideAt) audienceLaserPt = null;
    drawOverlayInk(document.getElementById('pvInkCanvas'), circles, laserPt, draftCircle);
    if (mode === 'audience') {{
      const ac = document.getElementById('audienceInk');
      sizeCanvas(ac, window.innerWidth, window.innerHeight);
      drawOverlayInk(ac, audienceCircles, audienceLaserPt, null);
    }}
  }}
  function setInkTool(tool) {{
    inkTool = inkTool === tool ? 'none' : tool;
    inkPointerDown = false; draftCircle = null;
    document.getElementById('pvInkCanvas')?.classList.toggle('is-active', inkTool !== 'none');
    document.querySelectorAll('[data-pv-tool]').forEach(btn => btn.classList.toggle('is-danger', btn.dataset.pvTool === inkTool));
    renderAllInks();
  }}
  function clearInks(broadcast = true) {{
    circles = []; draftCircle = null; laserPt = null;
    if (broadcast) sendSync({{ type: 'clear', index: idx }});
    renderAllInks();
  }}
  function mountPreviewInto(viewportId, stageId, slideIndex, syncInk) {{
    const vp = document.getElementById(viewportId), box = document.getElementById(stageId), list = getSlides();
    if (!vp || !box || !list[slideIndex]) return;
    const availW = vp.clientWidth, availH = vp.clientHeight;
    if (!availW || !availH) return;
    const pad = availW > 80 && availH > 60 ? 8 : 0;
    const boxW = Math.max(1, Math.min(availW - pad, (availH - pad) * (16 / 9))), boxH = boxW * (9 / 16);
    box.style.width = boxW + 'px'; box.style.height = boxH + 'px';
    const clone = list[slideIndex].cloneNode(true);
    clone.classList.add('is-active');
    clone.querySelectorAll('[contenteditable]').forEach(el => el.removeAttribute('contenteditable'));
    clone.querySelectorAll('.eco-float-in').forEach(el => el.classList.remove('is-motion-pending', 'is-motion-ready'));
    clone.style.transform = 'scale(' + (boxW / 1280) + ')';
    box.replaceChildren(clone);
    if (syncInk) {{ sizeCanvas(document.getElementById('pvInkCanvas'), boxW, boxH); renderAllInks(); }}
  }}
  function fitPresenterThumbnails() {{
    if (mode !== 'presenter') return;
    const total = getSlides().length;
    mountPreviewInto('pvCurViewport', 'pvCurStage', idx, true);
    if (pvPrefs.showNextSlide && idx < total - 1) mountPreviewInto('pvNextViewport', 'pvNextStage', idx + 1, false);
  }}
  function initPresenterResizeObserver() {{
    if (pvResizeObs || typeof ResizeObserver === 'undefined') return;
    pvResizeObs = new ResizeObserver(() => requestAnimationFrame(fitPresenterThumbnails));
    const cv = document.getElementById('pvCurViewport'), nv = document.getElementById('pvNextViewport');
    if (cv) pvResizeObs.observe(cv);
    if (nv) pvResizeObs.observe(nv);
  }}
  function applyPresenterPrefs() {{
    const overlay = document.getElementById('presenterOverlay');
    const hasTimer = pvPrefs.timerMode !== 'off' || pvPrefs.rehearsal;
    overlay?.classList.toggle('has-timer', hasTimer);
    overlay?.classList.toggle('is-hide-next', !pvPrefs.showNextSlide);
    const sel = document.getElementById('pvTimerModeSelect'); if (sel) sel.value = pvPrefs.timerMode;
    const cIn = document.getElementById('pvCountdownInput'); if (cIn) cIn.value = String(pvPrefs.countdownMinutes);
    const cRow = document.getElementById('pvCountdownRow'); if (cRow) cRow.style.display = pvPrefs.timerMode === 'countdown' ? 'flex' : 'none';
    const rChk = document.getElementById('pvRehearsalToggle'); if (rChk) rChk.checked = pvPrefs.rehearsal;
    const nChk = document.getElementById('pvNextToggle'); if (nChk) nChk.checked = pvPrefs.showNextSlide;
    const sBtn = document.getElementById('pvTimerSettingsBtn');
    if (sBtn) sBtn.classList.toggle('is-active', hasTimer);
    const pWrap = document.getElementById('pvPrimaryClockWrap');
    if (pWrap) pWrap.style.display = pvPrefs.timerMode === 'off' ? 'none' : 'flex';
    const pLbl = document.getElementById('pvPrimaryClockLabel');
    if (pLbl) pLbl.textContent = pvPrefs.timerMode === 'countdown' ? '倒计时剩余' : '总时长';
    const rWrap = document.getElementById('pvRehearsalWrap');
    if (rWrap) rWrap.style.display = pvPrefs.rehearsal ? 'block' : 'none';
    renderTimers();
    requestAnimationFrame(fitPresenterThumbnails);
  }}
  function renderRehearsalLog() {{
    const pop = document.getElementById('pvRehearsalPopover');
    if (!pop) return;
    const list = getSlides(), now = Date.now();
    const rows = list.map((s, i) => {{
      const ms = (slideElapsed[i] || 0) + (timerRunning && timedIdx === i ? now - slideStart : 0);
      const title = (s.dataset.title || ('第 ' + (i + 1) + ' 页')).slice(0, 14);
      return '<div class="pv-reh-row"><span>' + String(i + 1).padStart(2, '0') + ' ' + title + '</span><strong>' + formatDuration(ms) + '</strong></div>';
    }});
    pop.innerHTML = '<div class="pv-pop-title"><span>排练单页耗时</span><span>共 ' + list.length + ' 页</span></div>' + rows.join('');
  }}
  function renderPresenterView() {{
    if (mode !== 'presenter') return;
    const list = getSlides(), total = list.length;
    const curSlide = (deckData.slides || [])[idx] || {{}};
    const curId = curSlide.id || ('slide-' + (idx + 1));
    document.getElementById('pvCurLabel').textContent = (idx + 1) + ' / ' + total;
    document.getElementById('pvNextLabel').textContent = idx >= total - 1 ? '已到尾页' : (idx + 2) + ' / ' + total;
    document.getElementById('pvNextCard')?.classList.toggle('is-end', idx >= total - 1);
    document.getElementById('pvNotesTitle').textContent = curSlide.title || ('第 ' + (idx + 1) + ' 页');
    document.getElementById('pvNotesPurpose').textContent = (curSlide.speakerNotes && curSlide.speakerNotes.purpose) || '本页聚焦核心结论与决策要点。';
    document.getElementById('pvPageCount').textContent = '第 ' + (idx + 1) + ' / ' + total + ' 页';
    document.getElementById('pvPagePct').textContent = Math.round(((idx + 1) / Math.max(1, total)) * 100) + '%';
    document.getElementById('pvFirstBtn').disabled = idx === 0;
    document.getElementById('pvPrevBtn').disabled = idx === 0;
    document.getElementById('pvNextBtn').disabled = idx >= total - 1;
    document.getElementById('pvLastBtn').disabled = idx >= total - 1;
    const editor = document.getElementById('pvNoteEditor');
    if (editor && renderedNoteId !== curId) {{
      renderedNoteId = curId;
      const saved = readStoredValue(noteStoragePrefix + curId);
      editor.value = saved !== null ? saved : defaultNoteText(curSlide);
      editor.scrollTop = 0;
      document.getElementById('pvSavedState').textContent = '已保存';
    }}
    fitPresenterThumbnails();
    requestAnimationFrame(fitPresenterThumbnails);
    updateSyncBadge();
    renderTimers();
  }}
  function commitTimer(now = Date.now()) {{
    if (!timerRunning) return;
    totalElapsed += now - totalStart;
    slideElapsed[timedIdx] = (slideElapsed[timedIdx] || 0) + (now - slideStart);
    totalStart = now; slideStart = now;
  }}
  function renderTimers() {{
    if (pvPrefs.timerMode === 'off' && !pvPrefs.rehearsal) return;
    const now = Date.now();
    const curTotal = totalElapsed + (timerRunning ? now - totalStart : 0);
    const curPage = (slideElapsed[idx] || 0) + (timerRunning && timedIdx === idx ? now - slideStart : 0);
    const tc = document.getElementById('pvTotalClock'), sc = document.getElementById('pvSlideClock'), tb = document.getElementById('pvTimerToggleBtn');
    if (tc) {{
      if (pvPrefs.timerMode === 'countdown') {{
        const rem = pvPrefs.countdownMinutes * 60000 - curTotal;
        tc.textContent = formatDuration(rem);
        tc.classList.toggle('is-overtime', rem < 0);
      }} else {{
        tc.textContent = formatDuration(curTotal);
        tc.classList.remove('is-overtime');
      }}
    }}
    if (sc) sc.textContent = formatDuration(curPage);
    if (tb) tb.textContent = timerRunning ? '暂停' : (curTotal > 0 ? '继续' : '开始');
    if (pvPrefs.rehearsal && document.getElementById('pvRehearsalPopover')?.classList.contains('is-open')) renderRehearsalLog();
  }}
  function setNoteSize(val) {{
    pvNoteSize = Math.max(13, Math.min(26, val));
    document.documentElement.style.setProperty('--pv-note-size', pvNoteSize + 'px');
    try {{ localStorage.setItem(noteSizeKey, String(pvNoteSize)); }} catch (_) {{}}
  }}
  function enterPresenter(openAudience = true) {{
    if (mode === 'presenter') return;
    if (document.body.classList.contains('is-editing')) toggleEdit(false);
    if (overviewEl.classList.contains('is-open')) toggleOverview(false);
    mode = 'presenter';
    initTransport();
    document.body.classList.add('is-presenter');
    presenterBtn?.classList.add('is-on');
    document.title = '演讲者视图 · ' + originalTitle;
    setNoteSize(pvNoteSize);
    timedIdx = idx; slideStart = Date.now();
    initPresenterResizeObserver();
    applyPresenterPrefs();
    renderPresenterView();
    if (openAudience) openAudienceWindow();
  }}
  function exitPresenter() {{
    if (mode !== 'presenter') return;
    commitTimer(); timerRunning = false; setInkTool('none');
    sendSync({{ type: 'bye' }});
    audienceWin = null; audienceOpenedAt = 0; lastAckAt = 0; screenMode = 'normal'; mode = 'deck';
    document.body.classList.remove('is-presenter');
    presenterBtn?.classList.remove('is-on');
    document.title = originalTitle;
  }}
  function enterAudience() {{
    mode = 'audience';
    document.body.classList.add('is-audience');
    document.title = '观众屏 · ' + originalTitle;
    initTransport();
    sendSync({{ type: 'ready', index: idx }}, false);
    renderAllInks();
  }}
  function fitDeck() {{
    if (overviewEl.classList.contains('is-open')) buildOverview();
    if (mode === 'presenter') renderPresenterView();
    if (mode === 'audience') renderAllInks();
  }}
  window.addEventListener('resize', () => fitDeck());
  document.addEventListener('fullscreenchange', () => requestAnimationFrame(fitDeck));

  async function playCenterMotion(slide) {{
    const run = ++motionRun;
    const center = slide.querySelector('.eco-float-in');
    if (!center) return;
    center.classList.remove('is-motion-ready');
    if (!matchMedia('screen and (prefers-reduced-motion: no-preference)').matches) return;
    center.classList.add('is-motion-pending');
    try {{
      await center.querySelector('img')?.decode();
    }} catch (_) {{
      // A broken image should still show its alternative text.
      if (run === motionRun) center.classList.remove('is-motion-pending');
      return;
    }}
    requestAnimationFrame(() => requestAnimationFrame(() => {{
      if (run !== motionRun) return;
      center.classList.replace('is-motion-pending', 'is-motion-ready');
    }}));
  }}

  function show(i) {{
    const list = getSlides();
    if (!list.length) return;
    idx = (i + list.length) % list.length;
    list.forEach((el, k) => el.classList.toggle('is-active', k === idx));
    if (list[idx] !== activeSlide) {{
      activeSlide?.classList.remove('is-motion-play');
      activeSlide?.querySelector('.eco-float-in')?.classList.remove('is-motion-pending', 'is-motion-ready');
      activeSlide = list[idx];
      void activeSlide.offsetWidth;
      activeSlide.classList.add('is-motion-play');
      playCenterMotion(activeSlide);
    }}
    if (counter) counter.textContent = (idx + 1) + ' / ' + list.length;
    if (mode === 'presenter') {{
      commitTimer(); timedIdx = idx; slideStart = Date.now();
      circles = []; draftCircle = null; laserPt = null;
      renderPresenterView(); pushAudienceState();
    }}
  }}
  function buildOverview() {{
    const list = getSlides();
    overviewEl.innerHTML = '<div class="ov-head"><h3>全部幻灯片总览（点击跳转 · ESC 关闭）</h3><button class="ov-close" id="ovClose">关闭</button></div><div class="ov-grid" id="ovGrid"></div>';
    document.getElementById('ovClose').onclick = () => toggleOverview(false);
    const grid = document.getElementById('ovGrid');
    list.forEach((s, i) => {{
      const item = document.createElement('div');
      item.className = 'ov-item' + (i === idx ? ' is-current' : '');
      const thumb = document.createElement('div');
      thumb.className = 'ov-thumb';
      const clone = s.cloneNode(true);
      clone.classList.add('is-active');
      clone.querySelectorAll('.eco-float-in').forEach(el => el.classList.remove('is-motion-pending', 'is-motion-ready'));
      thumb.appendChild(clone);
      const cap = document.createElement('div');
      cap.className = 'ov-cap';
      cap.innerHTML = '<span>' + String(i + 1).padStart(2, '0') + ' / ' + String(list.length).padStart(2, '0') + '</span><span>' + (s.dataset.title || s.dataset.id || '') + '</span>';
      item.appendChild(thumb); item.appendChild(cap);
      item.onclick = () => {{ toggleOverview(false); show(i); }};
      grid.appendChild(item);
      requestAnimationFrame(() => {{ const w = thumb.clientWidth || 340; clone.style.transform = 'scale(' + (w / 1280) + ')'; }});
    }});
  }}
  function toggleOverview(force) {{
    const next = typeof force === 'boolean' ? force : !overviewEl.classList.contains('is-open');
    overviewEl.classList.toggle('is-open', next);
    gridBtn?.classList.toggle('is-on', next);
    if (next) buildOverview();
  }}
  function toggleFullscreen() {{
    if (!document.fullscreenElement) document.documentElement.requestFullscreen?.().catch(() => {{}});
    else document.exitFullscreen?.().catch(() => {{}});
  }}
  function toggleEdit(force) {{
    if (isFinal) return;
    const on = typeof force === 'boolean' ? (document.body.classList.toggle('is-editing', force), force) : document.body.classList.toggle('is-editing');
    editBtn?.classList.toggle('is-on', on);
    deckEl.querySelectorAll('[data-editable]').forEach(el => el.setAttribute('contenteditable', on ? 'true' : 'false'));
    requestAnimationFrame(fitDeck);
  }}
  function setPath(obj, pathStr, val) {{
    const parts = pathStr.split('.');
    let cur = obj;
    for (let i = 0; i < parts.length - 1; i++) {{
      const k = /^\\d+$/.test(parts[i]) ? Number(parts[i]) : parts[i];
      if (cur == null || cur[k] == null) return;
      cur = cur[k];
    }}
    const last = /^\\d+$/.test(parts[parts.length - 1]) ? Number(parts[parts.length - 1]) : parts[parts.length - 1];
    if (cur != null) cur[last] = val;
  }}
  function syncDomToJson() {{
    const clone = JSON.parse(JSON.stringify(deckData));
    clone.theme = clone.theme || {{}};
    clone.theme.style = document.documentElement.dataset.style || 'swiss';
    if (colorPicker) clone.theme.accent = colorPicker.value;
    getSlides().forEach((sec, i) => {{
      const sObj = (clone.slides || [])[i];
      if (!sObj) return;
      sec.querySelectorAll('[data-field]').forEach(el => {{
        const text = el.textContent.trim();
        if (text !== el.dataset.initialText) setPath(sObj, el.dataset.field, text);
      }});
    }});
    return clone;
  }}
  function downloadFile(name, content, mime) {{
    const blob = new Blob([content], {{ type: mime }});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  }}

  deckEl.addEventListener('focusin', (e) => {{ if (document.body.classList.contains('is-editing') && e.target.closest('[data-editable]')) pushHistory(); }});

  function showRingTip(hit) {{
    if (document.body.classList.contains('is-editing')) return;
    const stageEl = hit.closest('.eco-stage');
    const wrap = hit.closest('.eco-ring-wrap');
    const tip = wrap?.querySelector('.eco-tooltip');
    if (!tip) return;
    const title = hit.dataset.tipTitle || '';
    const body = hit.dataset.tipBody || '';
    tip.innerHTML = '<div class="eco-tooltip-title"></div><div class="eco-tooltip-body"></div>';
    tip.querySelector('.eco-tooltip-title').textContent = title;
    tip.querySelector('.eco-tooltip-body').textContent = body;
    tip.className = 'eco-tooltip is-visible is-' + (hit.dataset.quad || 'tl');
    tip.setAttribute('aria-hidden', 'false');
    const st = hit.dataset.stage;
    stageEl?.querySelectorAll('.eco-card[data-stage]').forEach(c => c.classList.toggle('is-hover-linked', c.dataset.stage === st));
    wrap?.querySelectorAll('.eco-hit').forEach(h => h.classList.toggle('is-linked', h === hit));
  }}
  function hideRingTip(scopeEl) {{
    const stageEl = scopeEl?.closest?.('.eco-stage');
    const tip = stageEl?.querySelector('.eco-tooltip');
    if (tip) {{ tip.classList.remove('is-visible'); tip.setAttribute('aria-hidden', 'true'); }}
    stageEl?.querySelectorAll('.eco-card.is-hover-linked').forEach(c => c.classList.remove('is-hover-linked'));
    stageEl?.querySelectorAll('.eco-hit.is-linked').forEach(h => h.classList.remove('is-linked'));
  }}
  function showBlockTip(target) {{
    if (document.body.classList.contains('is-editing')) return;
    const card = target.closest('.card');
    const tip = card?.querySelector('.block-tooltip');
    if (!tip || !card) return;
    tip.innerHTML = '<div class="eco-tooltip-title"></div><div class="eco-tooltip-body"></div>';
    tip.querySelector('.eco-tooltip-title').textContent = target.dataset.tipTitle || '';
    tip.querySelector('.eco-tooltip-body').textContent = target.dataset.tipBody || '';
    const cr = card.getBoundingClientRect(), tr = target.getBoundingClientRect();
    const left = Math.max(16, Math.min(cr.width - 336, tr.left - cr.left + tr.width / 2 - 150));
    const top = Math.max(16, tr.top - cr.top > cr.height * 0.45 ? tr.top - cr.top - 96 : tr.bottom - cr.top + 10);
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
    tip.classList.add('is-visible');
    tip.setAttribute('aria-hidden', 'false');
  }}
  function hideBlockTip(scopeEl) {{
    const tip = scopeEl?.closest?.('.card')?.querySelector('.block-tooltip');
    if (tip) {{ tip.classList.remove('is-visible'); tip.setAttribute('aria-hidden', 'true'); }}
  }}
  deckEl.addEventListener('pointerover', (e) => {{
    const hit = e.target.closest('.eco-hit');
    if (hit) {{ showRingTip(hit); return; }}
    const card = e.target.closest('.eco-stage .eco-card[data-stage]');
    if (card) {{
      const match = card.closest('.eco-stage')?.querySelector('.eco-hit[data-stage="' + card.dataset.stage + '"]');
      if (match) showRingTip(match);
      return;
    }}
    const block = e.target.closest('.has-tip[data-tip-body]');
    if (block) showBlockTip(block);
  }});
  deckEl.addEventListener('pointerout', (e) => {{
    const src = e.target.closest('.eco-hit, .eco-stage .eco-card[data-stage]');
    if (src) {{
      const to = e.relatedTarget?.closest?.('.eco-hit, .eco-stage .eco-card[data-stage]');
      if (to && to.closest('.eco-stage') === src.closest('.eco-stage')) return;
      hideRingTip(src);
      return;
    }}
    const blk = e.target.closest('.has-tip[data-tip-body]');
    if (blk && !blk.contains(e.relatedTarget)) hideBlockTip(blk);
  }});
  deckEl.addEventListener('focusin', (e) => {{
    const hit = e.target.closest('.eco-hit');
    if (hit) {{ showRingTip(hit); return; }}
    const block = e.target.closest('.has-tip[data-tip-body]');
    if (block) showBlockTip(block);
  }});
  deckEl.addEventListener('focusout', (e) => {{
    const hit = e.target.closest('.eco-hit');
    if (hit) {{ hideRingTip(hit); return; }}
    const block = e.target.closest('.has-tip[data-tip-body]');
    if (block) hideBlockTip(block);
  }});
  styleSelect?.addEventListener('change', (e) => {{ pushHistory(); applyStyle(e.target.value); }});
  colorPicker?.addEventListener('change', () => pushHistory());
  colorPicker?.addEventListener('input', (e) => applyAccent(e.target.value));
  document.getElementById('moveLeftBtn')?.addEventListener('click', () => {{
    const list = getSlides(); if (idx <= 0 || list.length < 2) return;
    pushHistory(); deckEl.insertBefore(list[idx], list[idx - 1]);
    const item = deckData.slides.splice(idx, 1)[0]; deckData.slides.splice(idx - 1, 0, item);
    renumberSlides(); show(idx - 1);
  }});
  document.getElementById('moveRightBtn')?.addEventListener('click', () => {{
    const list = getSlides(); if (idx >= list.length - 1 || list.length < 2) return;
    pushHistory(); deckEl.insertBefore(list[idx + 1], list[idx]);
    const item = deckData.slides.splice(idx, 1)[0]; deckData.slides.splice(idx + 1, 0, item);
    renumberSlides(); show(idx + 1);
  }});
  document.getElementById('dupSlideBtn')?.addEventListener('click', () => {{
    const list = getSlides(), curSec = list[idx]; if (!curSec) return;
    pushHistory(); const dupSec = curSec.cloneNode(true); dupSec.dataset.id = (curSec.dataset.id || 'slide') + '-copy'; curSec.after(dupSec);
    const curData = JSON.parse(JSON.stringify((deckData.slides || [])[idx] || {{}})); curData.id = dupSec.dataset.id; deckData.slides.splice(idx + 1, 0, curData);
    if (document.body.classList.contains('is-editing')) dupSec.querySelectorAll('[data-editable]').forEach(el => el.setAttribute('contenteditable', 'true'));
    renumberSlides(); show(idx + 1);
  }});
  document.getElementById('delSlideBtn')?.addEventListener('click', () => {{
    const list = getSlides(); if (list.length <= 1) return;
    pushHistory(); list[idx].remove(); deckData.slides.splice(idx, 1); renumberSlides(); show(Math.min(idx, list.length - 2));
  }});
  undoBtn?.addEventListener('click', restoreHistory);
  document.getElementById('exportJsonBtn')?.addEventListener('click', () => downloadFile('slides-edited.json', JSON.stringify(syncDomToJson(), null, 2) + '\\n', 'application/json;charset=utf-8'));
  document.getElementById('exportPdfBtn')?.addEventListener('click', () => {{
    const wasEditing = document.body.classList.contains('is-editing'); if (wasEditing) toggleEdit(false);
    window.print(); if (wasEditing) toggleEdit(true);
  }});
  document.getElementById('exportHtmlBtn')?.addEventListener('click', () => {{
    const wasEditing = document.body.classList.contains('is-editing'); if (wasEditing) toggleEdit(false);
    if (mode === 'presenter') exitPresenter();
    const updated = syncDomToJson();
    document.getElementById('deck-data').textContent = JSON.stringify(updated, null, 2);
    const docClone = document.documentElement.cloneNode(true);
    const bodyClone = docClone.querySelector('body');
    bodyClone.setAttribute('data-exported', 'final');
    bodyClone.classList.remove('is-editing', 'is-presenter', 'is-audience');
    docClone.querySelector('#editBar')?.remove();
    docClone.querySelector('#dock')?.remove();
    docClone.querySelectorAll('[contenteditable]').forEach(el => el.removeAttribute('contenteditable'));
    docClone.querySelectorAll('[data-editable]').forEach(el => el.removeAttribute('data-editable'));
    docClone.querySelectorAll('.eco-float-in').forEach(el => el.classList.remove('is-motion-pending', 'is-motion-ready'));
    docClone.querySelector('#overview')?.classList.remove('is-open');
    downloadFile('presentation-final.html', '<!DOCTYPE html>\\n' + docClone.outerHTML, 'text/html;charset=utf-8');
    if (wasEditing) toggleEdit(true);
  }});

  document.getElementById('pvOpenAudienceBtn')?.addEventListener('click', openAudienceWindow);
  document.getElementById('pvBlackBtn')?.addEventListener('click', () => setScreenMode('black'));
  document.getElementById('pvWhiteBtn')?.addEventListener('click', () => setScreenMode('white'));
  document.getElementById('pvFreezeBtn')?.addEventListener('click', () => setScreenMode('frozen'));
  document.getElementById('pvExitBtn')?.addEventListener('click', exitPresenter);
  document.getElementById('pvFirstBtn')?.addEventListener('click', () => show(0));
  document.getElementById('pvPrevBtn')?.addEventListener('click', () => show(idx - 1));
  document.getElementById('pvNextBtn')?.addEventListener('click', () => show(idx + 1));
  document.getElementById('pvLastBtn')?.addEventListener('click', () => show(getSlides().length - 1));
  document.getElementById('pvNoteSmaller')?.addEventListener('click', () => setNoteSize(pvNoteSize - 1));
  document.getElementById('pvNoteLarger')?.addEventListener('click', () => setNoteSize(pvNoteSize + 1));
  document.getElementById('pvClearInkBtn')?.addEventListener('click', () => clearInks(true));
  document.querySelectorAll('[data-pv-tool]').forEach(btn => btn.addEventListener('click', () => setInkTool(btn.dataset.pvTool)));
  document.getElementById('pvTimerSettingsBtn')?.addEventListener('click', (e) => {{
    e.stopPropagation();
    document.getElementById('pvSettingsPopover')?.classList.toggle('is-open');
  }});
  document.getElementById('pvSettingsCloseBtn')?.addEventListener('click', () => document.getElementById('pvSettingsPopover')?.classList.remove('is-open'));
  document.getElementById('pvTimerModeSelect')?.addEventListener('change', (e) => {{
    pvPrefs.timerMode = e.target.value;
    if (pvPrefs.timerMode === 'off' && !pvPrefs.rehearsal) {{ commitTimer(); timerRunning = false; }}
    savePresenterPrefs(); applyPresenterPrefs();
  }});
  document.getElementById('pvCountdownInput')?.addEventListener('change', (e) => {{
    pvPrefs.countdownMinutes = Math.max(1, Math.min(180, Number(e.target.value) || 15));
    savePresenterPrefs(); applyPresenterPrefs();
  }});
  document.getElementById('pvRehearsalToggle')?.addEventListener('change', (e) => {{
    pvPrefs.rehearsal = Boolean(e.target.checked);
    if (pvPrefs.timerMode === 'off' && !pvPrefs.rehearsal) {{ commitTimer(); timerRunning = false; }}
    savePresenterPrefs(); applyPresenterPrefs();
  }});
  document.getElementById('pvNextToggle')?.addEventListener('change', (e) => {{
    pvPrefs.showNextSlide = Boolean(e.target.checked);
    savePresenterPrefs(); applyPresenterPrefs();
  }});
  document.getElementById('pvHideNextBtn')?.addEventListener('click', () => {{
    pvPrefs.showNextSlide = false; savePresenterPrefs(); applyPresenterPrefs();
  }});
  document.getElementById('pvRehearsalBtn')?.addEventListener('click', (e) => {{
    e.stopPropagation();
    const pop = document.getElementById('pvRehearsalPopover');
    if (!pop) return;
    pop.classList.toggle('is-open');
    if (pop.classList.contains('is-open')) renderRehearsalLog();
  }});
  document.getElementById('pvTimerCloseBtn')?.addEventListener('click', () => {{
    commitTimer(); timerRunning = false;
    pvPrefs.timerMode = 'off'; pvPrefs.rehearsal = false;
    document.getElementById('pvRehearsalPopover')?.classList.remove('is-open');
    savePresenterPrefs(); applyPresenterPrefs();
  }});
  document.addEventListener('click', (e) => {{
    if (!e.target.closest('.pv-settings-wrap')) document.getElementById('pvSettingsPopover')?.classList.remove('is-open');
    if (!e.target.closest('.pv-rehearsal-wrap')) document.getElementById('pvRehearsalPopover')?.classList.remove('is-open');
  }});
  document.getElementById('pvTimerToggleBtn')?.addEventListener('click', () => {{
    const now = Date.now();
    if (timerRunning) {{ commitTimer(now); timerRunning = false; }}
    else {{ totalStart = now; slideStart = now; timedIdx = idx; timerRunning = true; }}
    renderTimers();
  }});
  document.getElementById('pvTimerResetBtn')?.addEventListener('click', () => {{
    totalElapsed = 0; slideElapsed = []; totalStart = Date.now(); slideStart = totalStart; timedIdx = idx; renderTimers(); renderRehearsalLog();
  }});
  document.getElementById('pvNoteEditor')?.addEventListener('input', (e) => {{
    const st = document.getElementById('pvSavedState'); if (st) st.textContent = '保存中…';
    clearTimeout(noteSaveTimer);
    noteSaveTimer = setTimeout(() => {{
      try {{ localStorage.setItem(noteStoragePrefix + renderedNoteId, e.target.value); }} catch (_) {{}}
      if (st) st.textContent = '已保存';
    }}, 260);
  }});

  const pvInk = document.getElementById('pvInkCanvas');
  function normPoint(e) {{
    const r = pvInk.getBoundingClientRect();
    return {{ x: Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)), y: Math.max(0, Math.min(1, (e.clientY - r.top) / r.height)) }};
  }}
  pvInk?.addEventListener('pointerdown', (e) => {{
    if (inkTool !== 'circle') return;
    e.preventDefault(); inkPointerDown = true;
    const p = normPoint(e); draftCircle = {{ x1: p.x, y1: p.y, x2: p.x, y2: p.y }};
    pvInk.setPointerCapture?.(e.pointerId); renderAllInks();
  }});
  pvInk?.addEventListener('pointermove', (e) => {{
    if (inkTool === 'laser') {{
      const p = normPoint(e); laserPt = p; laserHideAt = Date.now() + 700;
      if (Date.now() - lastLaserSent > 35) {{ lastLaserSent = Date.now(); sendSync({{ type: 'laser', index: idx, point: p }}, false); }}
      renderAllInks();
    }} else if (inkTool === 'circle' && inkPointerDown && draftCircle) {{
      const p = normPoint(e); draftCircle.x2 = p.x; draftCircle.y2 = p.y; renderAllInks();
    }}
  }});
  pvInk?.addEventListener('pointerup', () => {{
    if (inkTool !== 'circle' || !inkPointerDown || !draftCircle) return;
    inkPointerDown = false; const c = Object.assign({{}}, draftCircle); draftCircle = null;
    if (Math.abs(c.x2 - c.x1) > 0.015 && Math.abs(c.y2 - c.y1) > 0.015) {{ circles.push(c); sendSync({{ type: 'circle', index: idx, circle: c }}); }}
    renderAllInks();
  }});
  pvInk?.addEventListener('pointerleave', () => {{
    if (inkTool === 'laser') {{ laserPt = null; sendSync({{ type: 'laser', index: idx, point: null }}, false); renderAllInks(); }}
  }});

  document.getElementById('prevBtn')?.addEventListener('click', () => show(idx - 1));
  document.getElementById('nextBtn')?.addEventListener('click', () => show(idx + 1));
  document.getElementById('fsBtn')?.addEventListener('click', toggleFullscreen);
  gridBtn?.addEventListener('click', () => toggleOverview());
  presenterBtn?.addEventListener('click', () => mode === 'presenter' ? exitPresenter() : enterPresenter(true));
  editBtn?.addEventListener('click', () => toggleEdit());

  window.addEventListener('keydown', (e) => {{
    const tag = e.target?.tagName;
    if (tag === 'TEXTAREA' || tag === 'INPUT' || e.target?.isContentEditable) {{ if (e.key === 'Escape') e.target.blur(); return; }}
    if (mode === 'audience') {{ e.preventDefault(); return; }}
    if (document.body.classList.contains('is-editing') && e.key !== 'Escape') return;
    const k = e.key.toLowerCase();
    if (mode === 'presenter') {{
      if (e.key === 'Escape') {{ e.preventDefault(); if (inkTool !== 'none') setInkTool('none'); else toggleOverview(); return; }}
      if (overviewEl.classList.contains('is-open')) return;
      if (k === 'p') {{ e.preventDefault(); exitPresenter(); return; }}
      if (k === 'l') {{ e.preventDefault(); setInkTool('laser'); return; }}
      if (k === 'c') {{ e.preventDefault(); setInkTool('circle'); return; }}
      if (k === 'x') {{ e.preventDefault(); clearInks(true); return; }}
      if (k === 'b') {{ e.preventDefault(); setScreenMode('black'); return; }}
      if (k === 'w') {{ e.preventDefault(); setScreenMode('white'); return; }}
      if (k === 'f') {{ e.preventDefault(); setScreenMode('frozen'); return; }}
      if (e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown') {{ e.preventDefault(); show(idx + 1); }}
      else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {{ e.preventDefault(); show(idx - 1); }}
      else if (e.key === 'Home') {{ e.preventDefault(); show(0); }}
      else if (e.key === 'End') {{ e.preventDefault(); show(getSlides().length - 1); }}
      return;
    }}
    if (e.key === 'Escape') {{ e.preventDefault(); toggleOverview(); return; }}
    if (overviewEl.classList.contains('is-open')) return;
    if (e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown') {{ e.preventDefault(); show(idx + 1); }}
    else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {{ e.preventDefault(); show(idx - 1); }}
    else if (e.key === 'Home') {{ e.preventDefault(); show(0); }}
    else if (e.key === 'End') {{ e.preventDefault(); show(getSlides().length - 1); }}
    else if (k === 'f') {{ e.preventDefault(); toggleFullscreen(); }}
    else if (k === 'p') {{ e.preventDefault(); enterPresenter(true); }}
    else if (k === 'e' && !isFinal) {{ toggleEdit(); }}
  }});

  setInterval(() => {{
    if (mode === 'presenter') {{ renderTimers(); renderAllInks(); sendSync({{ type: 'ping', index: idx }}, false); updateSyncBadge(); }}
    else if (mode === 'audience') {{ renderAllInks(); }}
  }}, 300);

  applyStyle(document.documentElement.dataset.style || 'swiss');
  const startSlide = Number(urlParams.get('slide') || 1) - 1;
  show(Number.isFinite(startSlide) && startSlide >= 0 ? startSlide : 0);
  if (requestedMode === 'audience') enterAudience();
  else if (requestedMode === 'presenter') enterPresenter(false);
}})();
</script>
</body>
</html>"""


def inject_presenter_into_html(raw_html: str, notes_json_str: str | None) -> str:
    """Idempotently inject standalone dual-screen Presenter View into any <section class="slide"> HTML."""
    # Strip any previous injection first
    cleaned = re.sub(r"\n?[ \t]*/\* EXEC-PPT-PRESENTER-CSS:START \*/[\s\S]*?/\* EXEC-PPT-PRESENTER-CSS:END \*/\n?", "", raw_html)
    cleaned = re.sub(r"\n?[ \t]*<!-- EXEC-PPT-PRESENTER-DOM:START -->[\s\S]*?<!-- EXEC-PPT-PRESENTER-DOM:END -->\n?", "", cleaned)
    cleaned = re.sub(r"\n?[ \t]*<!-- EXEC-PPT-PRESENTER-JS:START -->[\s\S]*?<!-- EXEC-PPT-PRESENTER-JS:END -->\n?", "", cleaned)

    slides = re.findall(r'<section\b[^>]*class="[^"]*\bslide\b[^"]*"[^>]*>', cleaned)
    if not slides:
        raise ValueError('Target HTML has no <section class="slide"> elements.')
    slide_count = len(slides)

    notes_block = ""
    if notes_json_str:
        notes_block = f'<script id="exec-presenter-notes" type="application/json">{notes_json_str}</script>\n'

    standalone_js = f"""<!-- EXEC-PPT-PRESENTER-JS:START -->
{notes_block}<script>
(() => {{
  const urlParams = new URLSearchParams(location.search);
  const requestedMode = urlParams.get('mode') || 'deck';
  const sessionId = urlParams.get('session') || Math.random().toString(36).slice(2, 10);
  const originalTitle = document.title;
  const syncChannelName = 'exec-ppt-sync:' + location.pathname + ':' + sessionId;
  const syncStorageKey = 'exec-ppt-sync-msg:' + location.pathname + ':' + sessionId;
  const noteStoragePrefix = 'exec-ppt-note:' + location.pathname + ':';
  const noteSizeKey = 'exec-ppt-note-size';
  const pvPrefsKey = 'exec-ppt-pv-prefs:' + location.pathname;
  let mode = 'deck', idx = 0, bc = null, transportInit = false, audienceWin = null, popupBlocked = false, pvResizeObs = null;
  let audienceOpenedAt = 0, lastAckAt = 0, screenMode = 'normal';
  function readStoredValue(key) {{ try {{ return localStorage.getItem(key); }} catch (_) {{ return null; }} }}
  let pvNoteSize = Number(readStoredValue(noteSizeKey) || 16);
  let renderedNoteId = '', noteSaveTimer = 0;
  let timerRunning = false, totalElapsed = 0, totalStart = 0, slideElapsed = [], slideStart = 0, timedIdx = 0;
  let inkTool = 'none', inkPointerDown = false, draftCircle = null, circles = [], audienceCircles = [];
  let laserPt = null, audienceLaserPt = null, laserHideAt = 0, audienceLaserHideAt = 0, lastLaserSent = 0;
  const seenNonces = new Set();

  function getSlides() {{ return Array.from(document.querySelectorAll('section.slide')); }}
  function getDeckData() {{
    const el = document.getElementById('exec-presenter-notes') || document.getElementById('deck-data') || document.getElementById('slides-data');
    if (!el) return {{ slides: [] }};
    try {{ return JSON.parse(el.textContent || '{{}}'); }} catch (_) {{ return {{ slides: [] }}; }}
  }}
  const deckData = getDeckData();
  function loadPresenterPrefs() {{
    const cfg = (deckData && deckData.presenter) || {{}};
    const base = {{
      timerMode: ['off', 'stopwatch', 'countdown'].includes(cfg.timerMode) ? cfg.timerMode : 'off',
      countdownMinutes: Math.max(1, Math.min(180, Number(cfg.countdownMinutes) || 15)),
      rehearsal: Boolean(cfg.rehearsal),
      showNextSlide: cfg.showNextSlide !== false,
    }};
    try {{ const saved = JSON.parse(readStoredValue(pvPrefsKey) || 'null'); if (saved && typeof saved === 'object') Object.assign(base, saved); }} catch (_) {{}}
    return base;
  }}
  const pvPrefs = loadPresenterPrefs();
  function savePresenterPrefs() {{ try {{ localStorage.setItem(pvPrefsKey, JSON.stringify(pvPrefs)); }} catch (_) {{}} }}
  function formatClock(ms) {{ const neg = ms < 0, s = Math.floor(Math.abs(ms) / 1000); return (neg ? '-' : '') + String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); }}

  function detectActiveIndex() {{
    const list = getSlides();
    const active = list.findIndex(s => s.classList.contains('is-active') || s.classList.contains('active'));
    return active >= 0 ? active : idx;
  }}
  function goSlide(next) {{
    const list = getSlides();
    if (!list.length) return;
    idx = (next + list.length) % list.length;
    list.forEach((s, k) => {{
      s.classList.toggle('is-active', k === idx);
      s.classList.toggle('active', k === idx);
    }});
    if (mode === 'presenter') {{
      commitTimer(); timedIdx = idx; slideStart = Date.now();
      circles = []; draftCircle = null; laserPt = null;
      renderPresenterView(); pushAudienceState();
    }}
  }}
  function formatDuration(ms) {{
    const s = Math.floor(Math.max(0, ms) / 1000);
    return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  }}
  function defaultNoteText(sObj) {{
    const n = (sObj && sObj.speakerNotes) || {{}};
    const parts = [];
    if (Array.isArray(n.talk) && n.talk.length) parts.push('【讲述要点】\\n' + n.talk.map(t => '• ' + t).join('\\n'));
    if (n.transition) parts.push('【转场过渡】\\n' + n.transition);
    return parts.join('\\n\\n') || '（本页暂无预设口播备注，可直接在此输入）';
  }}
  function initTransport() {{
    if (transportInit) return;
    transportInit = true;
    if ('BroadcastChannel' in window) {{
      try {{ bc = new BroadcastChannel(syncChannelName); bc.onmessage = (e) => handleSyncMessage(e.data); }} catch (_) {{}}
    }}
    window.addEventListener('message', (e) => handleSyncMessage(e.data));
    window.addEventListener('storage', (e) => {{
      if (e.key === syncStorageKey && e.newValue) {{
        try {{ handleSyncMessage(JSON.parse(e.newValue)); }} catch (_) {{}}
      }}
    }});
  }}
  function sendSync(payload, persist = true) {{
    const msg = Object.assign({{ __execPptSync: 1, session: sessionId, role: mode, nonce: Math.random().toString(36).slice(2) + Date.now().toString(36) }}, payload);
    try {{ bc?.postMessage(msg); }} catch (_) {{}}
    if (persist) {{ try {{ localStorage.setItem(syncStorageKey, JSON.stringify(msg)); }} catch (_) {{}} }}
    try {{ if (mode === 'presenter' && audienceWin && !audienceWin.closed) audienceWin.postMessage(msg, '*'); }} catch (_) {{}}
    try {{ if (mode === 'audience' && window.opener && !window.opener.closed) window.opener.postMessage(msg, '*'); }} catch (_) {{}}
  }}
  function applyAudienceCover(nextMode, ended = false) {{
    const cover = document.getElementById('audienceCover');
    if (!cover) return;
    if (ended) {{ cover.style.background = '#101216'; cover.style.color = '#f5f6f7'; cover.textContent = '演示已结束'; cover.classList.add('is-open'); return; }}
    if (nextMode === 'black' || nextMode === 'white') {{ cover.style.background = nextMode === 'black' ? '#000' : '#fff'; cover.textContent = ''; cover.classList.add('is-open'); }}
    else {{ cover.classList.remove('is-open'); cover.textContent = ''; }}
  }}
  function handleSyncMessage(msg) {{
    if (!msg || msg.__execPptSync !== 1 || msg.session !== sessionId || msg.role === mode) return;
    if (msg.nonce) {{ if (seenNonces.has(msg.nonce)) return; seenNonces.add(msg.nonce); if (seenNonces.size > 200) seenNonces.clear(); }}
    if (mode === 'presenter') {{
      if (msg.type === 'ready') {{ popupBlocked = false; pushAudienceState(); }}
      else if (msg.type === 'ack') {{ lastAckAt = Date.now(); updateSyncBadge(); }}
      return;
    }}
    if (mode !== 'audience') return;
    if (msg.type === 'bye') {{ applyAudienceCover('normal', true); setTimeout(() => {{ try {{ window.close(); }} catch (_) {{}} }}, 150); return; }}
    if (msg.type === 'screen') {{ applyAudienceCover(msg.screenMode); return; }}
    if (msg.type === 'laser' && Number(msg.index) === idx) {{ audienceLaserPt = msg.point || null; audienceLaserHideAt = Date.now() + 700; renderAllInks(); return; }}
    if (msg.type === 'circle' && Number(msg.index) === idx && msg.circle) {{ audienceCircles.push(msg.circle); renderAllInks(); return; }}
    if (msg.type === 'clear' && Number(msg.index) === idx) {{ audienceCircles = []; renderAllInks(); return; }}
    if (msg.type === 'goto' || msg.type === 'ping') {{
      if (msg.type === 'goto') {{ audienceCircles = Array.isArray(msg.circles) ? msg.circles : []; applyAudienceCover(msg.screenMode); goSlide(Number(msg.index)); }}
      sendSync({{ type: 'ack', index: idx }}, false);
    }}
  }}
  function pushAudienceState() {{ if (mode !== 'presenter' || screenMode === 'frozen') return; sendSync({{ type: 'goto', index: idx, screenMode, circles }}); }}
  function getSyncState() {{
    if (popupBlocked) return 'blocked';
    if (audienceWin && audienceWin.closed) return 'disconnected';
    if (screenMode === 'frozen') return 'frozen';
    if (!lastAckAt) return audienceOpenedAt && Date.now() - audienceOpenedAt < 2500 ? 'connecting' : 'disconnected';
    return Date.now() - lastAckAt > 2800 ? 'disconnected' : 'synced';
  }}
  function updateSyncBadge() {{
    const el = document.getElementById('pvSyncStatus'); if (!el) return;
    const st = getSyncState();
    const map = {{ blocked: '弹窗被拦截', disconnected: '未连接', connecting: '连接中', frozen: '已冻结', synced: '已同步 · 第 ' + (idx + 1) + ' 页' }};
    el.dataset.state = st; el.textContent = '观众屏 · ' + (map[st] || '未连接');
  }}
  function openAudienceWindow() {{
    initTransport(); popupBlocked = false; audienceOpenedAt = Date.now(); lastAckAt = 0;
    if (screenMode === 'frozen') setScreenMode('normal');
    const url = new URL(location.href); url.hash = ''; url.searchParams.set('mode', 'audience'); url.searchParams.set('session', sessionId); url.searchParams.set('slide', String(idx + 1));
    audienceWin = window.open(url.href, 'exec-ppt-audience-' + sessionId, 'popup=yes,width=1280,height=720');
    if (!audienceWin) popupBlocked = true; updateSyncBadge();
  }}
  function setScreenMode(next) {{
    const wasFrozen = screenMode === 'frozen'; screenMode = screenMode === next ? 'normal' : next;
    document.getElementById('pvBlackBtn')?.classList.toggle('is-active', screenMode === 'black');
    document.getElementById('pvWhiteBtn')?.classList.toggle('is-active', screenMode === 'white');
    document.getElementById('pvFreezeBtn')?.classList.toggle('is-active', screenMode === 'frozen');
    sendSync({{ type: 'screen', screenMode }});
    if (wasFrozen && screenMode !== 'frozen') pushAudienceState();
    updateSyncBadge();
  }}
  function sizeCanvas(c, w, h) {{
    if (!c || !w || !h) return; c.style.width = w + 'px'; c.style.height = h + 'px';
    const dpr = Math.min(window.devicePixelRatio || 1, 2), pw = Math.round(w * dpr), ph = Math.round(h * dpr);
    if (c.width !== pw || c.height !== ph) {{ c.width = pw; c.height = ph; }}
  }}
  function drawOverlayInk(c, list, laser, draft) {{
    if (!c) return; const w = c.clientWidth, h = c.clientHeight; if (!w || !h) return;
    sizeCanvas(c, w, h); const ctx = c.getContext('2d'), dpr = c.width / w;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    const drawC = (item, a) => {{
      const x1 = item.x1 * w, y1 = item.y1 * h, x2 = item.x2 * w, y2 = item.y2 * h;
      ctx.save(); ctx.globalAlpha = a; ctx.strokeStyle = '#ff4f59'; ctx.lineWidth = Math.max(3, w * 0.0045);
      ctx.beginPath(); ctx.ellipse((x1 + x2) / 2, (y1 + y2) / 2, Math.abs(x2 - x1) / 2, Math.abs(y2 - y1) / 2, 0, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    }};
    (list || []).forEach(item => drawC(item, 1));
    if (draft) drawC(draft, 0.72);
    if (laser) {{
      const lx = laser.x * w, ly = laser.y * h, r = Math.max(6, w * 0.008);
      const grad = ctx.createRadialGradient(lx, ly, 0, lx, ly, r * 2.6);
      grad.addColorStop(0, 'rgba(255,255,255,.98)'); grad.addColorStop(0.25, 'rgba(255,64,72,.96)'); grad.addColorStop(1, 'rgba(255,64,72,0)');
      ctx.fillStyle = grad; ctx.beginPath(); ctx.arc(lx, ly, r * 2.6, 0, Math.PI * 2); ctx.fill();
    }}
  }}
  function renderAllInks() {{
    const now = Date.now(); if (now > laserHideAt) laserPt = null; if (now > audienceLaserHideAt) audienceLaserPt = null;
    drawOverlayInk(document.getElementById('pvInkCanvas'), circles, laserPt, draftCircle);
    if (mode === 'audience') {{ const ac = document.getElementById('audienceInk'); sizeCanvas(ac, window.innerWidth, window.innerHeight); drawOverlayInk(ac, audienceCircles, audienceLaserPt, null); }}
  }}
  function setInkTool(tool) {{
    inkTool = inkTool === tool ? 'none' : tool; inkPointerDown = false; draftCircle = null;
    document.getElementById('pvInkCanvas')?.classList.toggle('is-active', inkTool !== 'none');
    document.querySelectorAll('[data-pv-tool]').forEach(btn => btn.classList.toggle('is-danger', btn.dataset.pvTool === inkTool));
    renderAllInks();
  }}
  function clearInks(broadcast = true) {{ circles = []; draftCircle = null; laserPt = null; if (broadcast) sendSync({{ type: 'clear', index: idx }}); renderAllInks(); }}
  function mountPreviewInto(vpId, boxId, slideIndex, syncInk) {{
    const vp = document.getElementById(vpId), box = document.getElementById(boxId), list = getSlides();
    if (!vp || !box || !list[slideIndex]) return;
    const availW = vp.clientWidth, availH = vp.clientHeight; if (!availW || !availH) return;
    const pad = availW > 80 && availH > 60 ? 8 : 0;
    const boxW = Math.max(1, Math.min(availW - pad, (availH - pad) * (16 / 9))), boxH = boxW * (9 / 16);
    box.style.width = boxW + 'px'; box.style.height = boxH + 'px';
    const clone = list[slideIndex].cloneNode(true); clone.classList.add('is-active');
    clone.querySelectorAll('.eco-float-in').forEach(el => el.classList.remove('is-motion-pending', 'is-motion-ready'));
    clone.style.transform = 'scale(' + (boxW / 1280) + ')';
    box.replaceChildren(clone);
    if (syncInk) {{ sizeCanvas(document.getElementById('pvInkCanvas'), boxW, boxH); renderAllInks(); }}
  }}
  function fitPresenterThumbnails() {{
    if (mode !== 'presenter') return;
    const total = getSlides().length;
    mountPreviewInto('pvCurViewport', 'pvCurStage', idx, true);
    if (pvPrefs.showNextSlide && idx < total - 1) mountPreviewInto('pvNextViewport', 'pvNextStage', idx + 1, false);
  }}
  function initPresenterResizeObserver() {{
    if (pvResizeObs || typeof ResizeObserver === 'undefined') return;
    pvResizeObs = new ResizeObserver(() => requestAnimationFrame(fitPresenterThumbnails));
    const cv = document.getElementById('pvCurViewport'), nv = document.getElementById('pvNextViewport');
    if (cv) pvResizeObs.observe(cv); if (nv) pvResizeObs.observe(nv);
  }}
  function applyPresenterPrefs() {{
    const overlay = document.getElementById('presenterOverlay'), hasTimer = pvPrefs.timerMode !== 'off' || pvPrefs.rehearsal;
    overlay?.classList.toggle('has-timer', hasTimer);
    overlay?.classList.toggle('is-hide-next', !pvPrefs.showNextSlide);
    const sel = document.getElementById('pvTimerModeSelect'); if (sel) sel.value = pvPrefs.timerMode;
    const cIn = document.getElementById('pvCountdownInput'); if (cIn) cIn.value = String(pvPrefs.countdownMinutes);
    const cRow = document.getElementById('pvCountdownRow'); if (cRow) cRow.style.display = pvPrefs.timerMode === 'countdown' ? 'flex' : 'none';
    const rChk = document.getElementById('pvRehearsalToggle'); if (rChk) rChk.checked = pvPrefs.rehearsal;
    const nChk = document.getElementById('pvNextToggle'); if (nChk) nChk.checked = pvPrefs.showNextSlide;
    document.getElementById('pvTimerSettingsBtn')?.classList.toggle('is-active', hasTimer);
    const pWrap = document.getElementById('pvPrimaryClockWrap'); if (pWrap) pWrap.style.display = pvPrefs.timerMode === 'off' ? 'none' : 'flex';
    const pLbl = document.getElementById('pvPrimaryClockLabel'); if (pLbl) pLbl.textContent = pvPrefs.timerMode === 'countdown' ? '倒计时剩余' : '总时长';
    const rWrap = document.getElementById('pvRehearsalWrap'); if (rWrap) rWrap.style.display = pvPrefs.rehearsal ? 'block' : 'none';
    renderTimers(); requestAnimationFrame(fitPresenterThumbnails);
  }}
  function renderRehearsalLog() {{
    const pop = document.getElementById('pvRehearsalPopover'); if (!pop) return;
    const list = getSlides(), now = Date.now();
    const rows = list.map((s, i) => {{
      const ms = (slideElapsed[i] || 0) + (timerRunning && timedIdx === i ? now - slideStart : 0);
      const title = (s.dataset.title || ('第 ' + (i + 1) + ' 页')).slice(0, 14);
      return '<div class="pv-reh-row"><span>' + String(i + 1).padStart(2, '0') + ' ' + title + '</span><strong>' + formatClock(ms) + '</strong></div>';
    }});
    pop.innerHTML = '<div class="pv-pop-title"><span>排练单页耗时</span><span>共 ' + list.length + ' 页</span></div>' + rows.join('');
  }}
  function renderPresenterView() {{
    if (mode !== 'presenter') return;
    const list = getSlides(), total = list.length, curSlide = (deckData.slides || [])[idx] || {{}};
    const curId = curSlide.id || list[idx]?.dataset.id || ('slide-' + (idx + 1));
    document.getElementById('pvCurLabel').textContent = (idx + 1) + ' / ' + total;
    document.getElementById('pvNextLabel').textContent = idx >= total - 1 ? '已到尾页' : (idx + 2) + ' / ' + total;
    document.getElementById('pvNextCard')?.classList.toggle('is-end', idx >= total - 1);
    document.getElementById('pvNotesTitle').textContent = curSlide.title || list[idx]?.dataset.title || ('第 ' + (idx + 1) + ' 页');
    document.getElementById('pvNotesPurpose').textContent = (curSlide.speakerNotes && curSlide.speakerNotes.purpose) || '本页聚焦核心结论与决策要点。';
    document.getElementById('pvPageCount').textContent = '第 ' + (idx + 1) + ' / ' + total + ' 页';
    document.getElementById('pvPagePct').textContent = Math.round(((idx + 1) / Math.max(1, total)) * 100) + '%';
    document.getElementById('pvFirstBtn').disabled = idx === 0;
    document.getElementById('pvPrevBtn').disabled = idx === 0;
    document.getElementById('pvNextBtn').disabled = idx >= total - 1;
    document.getElementById('pvLastBtn').disabled = idx >= total - 1;
    const editor = document.getElementById('pvNoteEditor');
    if (editor && renderedNoteId !== curId) {{
      renderedNoteId = curId;
      const saved = readStoredValue(noteStoragePrefix + curId);
      editor.value = saved !== null ? saved : defaultNoteText(curSlide);
      editor.scrollTop = 0; document.getElementById('pvSavedState').textContent = '已保存';
    }}
    fitPresenterThumbnails(); requestAnimationFrame(fitPresenterThumbnails);
    updateSyncBadge(); renderTimers();
  }}
  function commitTimer(now = Date.now()) {{
    if (!timerRunning) return; totalElapsed += now - totalStart; slideElapsed[timedIdx] = (slideElapsed[timedIdx] || 0) + (now - slideStart); totalStart = now; slideStart = now;
  }}
  function renderTimers() {{
    if (pvPrefs.timerMode === 'off' && !pvPrefs.rehearsal) return;
    const now = Date.now(), curTotal = totalElapsed + (timerRunning ? now - totalStart : 0);
    const curPage = (slideElapsed[idx] || 0) + (timerRunning && timedIdx === idx ? now - slideStart : 0);
    const tc = document.getElementById('pvTotalClock'), sc = document.getElementById('pvSlideClock'), tb = document.getElementById('pvTimerToggleBtn');
    if (tc) {{
      if (pvPrefs.timerMode === 'countdown') {{ const rem = pvPrefs.countdownMinutes * 60000 - curTotal; tc.textContent = formatClock(rem); tc.classList.toggle('is-overtime', rem < 0); }}
      else {{ tc.textContent = formatClock(curTotal); tc.classList.remove('is-overtime'); }}
    }}
    if (sc) sc.textContent = formatClock(curPage);
    if (tb) tb.textContent = timerRunning ? '暂停' : (curTotal > 0 ? '继续' : '开始');
    if (pvPrefs.rehearsal && document.getElementById('pvRehearsalPopover')?.classList.contains('is-open')) renderRehearsalLog();
  }}
  function setNoteSize(val) {{ pvNoteSize = Math.max(13, Math.min(26, val)); document.documentElement.style.setProperty('--pv-note-size', pvNoteSize + 'px'); try {{ localStorage.setItem(noteSizeKey, String(pvNoteSize)); }} catch (_) {{}} }}
  function enterPresenter(openAudience = true) {{
    if (mode === 'presenter') return;
    idx = detectActiveIndex(); mode = 'presenter'; initTransport();
    document.body.classList.add('is-presenter'); document.title = '演讲者视图 · ' + originalTitle;
    setNoteSize(pvNoteSize); timedIdx = idx; slideStart = Date.now();
    initPresenterResizeObserver(); applyPresenterPrefs(); renderPresenterView();
    if (openAudience) openAudienceWindow();
  }}
  function exitPresenter() {{
    if (mode !== 'presenter') return;
    commitTimer(); timerRunning = false; setInkTool('none'); sendSync({{ type: 'bye' }});
    audienceWin = null; audienceOpenedAt = 0; lastAckAt = 0; screenMode = 'normal'; mode = 'deck';
    document.body.classList.remove('is-presenter'); document.title = originalTitle;
  }}
  function enterAudience() {{
    mode = 'audience'; document.body.classList.add('is-audience'); document.title = '观众屏 · ' + originalTitle;
    initTransport(); sendSync({{ type: 'ready', index: idx }}, false); renderAllInks();
  }}

  document.getElementById('pvOpenAudienceBtn')?.addEventListener('click', openAudienceWindow);
  document.getElementById('pvBlackBtn')?.addEventListener('click', () => setScreenMode('black'));
  document.getElementById('pvWhiteBtn')?.addEventListener('click', () => setScreenMode('white'));
  document.getElementById('pvFreezeBtn')?.addEventListener('click', () => setScreenMode('frozen'));
  document.getElementById('pvExitBtn')?.addEventListener('click', exitPresenter);
  document.getElementById('pvFirstBtn')?.addEventListener('click', () => goSlide(0));
  document.getElementById('pvPrevBtn')?.addEventListener('click', () => goSlide(idx - 1));
  document.getElementById('pvNextBtn')?.addEventListener('click', () => goSlide(idx + 1));
  document.getElementById('pvLastBtn')?.addEventListener('click', () => goSlide(getSlides().length - 1));
  document.getElementById('pvNoteSmaller')?.addEventListener('click', () => setNoteSize(pvNoteSize - 1));
  document.getElementById('pvNoteLarger')?.addEventListener('click', () => setNoteSize(pvNoteSize + 1));
  document.getElementById('pvClearInkBtn')?.addEventListener('click', () => clearInks(true));
  document.querySelectorAll('[data-pv-tool]').forEach(btn => btn.addEventListener('click', () => setInkTool(btn.dataset.pvTool)));
  document.getElementById('pvTimerSettingsBtn')?.addEventListener('click', (e) => {{ e.stopPropagation(); document.getElementById('pvSettingsPopover')?.classList.toggle('is-open'); }});
  document.getElementById('pvSettingsCloseBtn')?.addEventListener('click', () => document.getElementById('pvSettingsPopover')?.classList.remove('is-open'));
  document.getElementById('pvTimerModeSelect')?.addEventListener('change', (e) => {{ pvPrefs.timerMode = e.target.value; if (pvPrefs.timerMode === 'off' && !pvPrefs.rehearsal) {{ commitTimer(); timerRunning = false; }} savePresenterPrefs(); applyPresenterPrefs(); }});
  document.getElementById('pvCountdownInput')?.addEventListener('change', (e) => {{ pvPrefs.countdownMinutes = Math.max(1, Math.min(180, Number(e.target.value) || 15)); savePresenterPrefs(); applyPresenterPrefs(); }});
  document.getElementById('pvRehearsalToggle')?.addEventListener('change', (e) => {{ pvPrefs.rehearsal = Boolean(e.target.checked); if (pvPrefs.timerMode === 'off' && !pvPrefs.rehearsal) {{ commitTimer(); timerRunning = false; }} savePresenterPrefs(); applyPresenterPrefs(); }});
  document.getElementById('pvNextToggle')?.addEventListener('change', (e) => {{ pvPrefs.showNextSlide = Boolean(e.target.checked); savePresenterPrefs(); applyPresenterPrefs(); }});
  document.getElementById('pvHideNextBtn')?.addEventListener('click', () => {{ pvPrefs.showNextSlide = false; savePresenterPrefs(); applyPresenterPrefs(); }});
  document.getElementById('pvRehearsalBtn')?.addEventListener('click', (e) => {{ e.stopPropagation(); const pop = document.getElementById('pvRehearsalPopover'); if (!pop) return; pop.classList.toggle('is-open'); if (pop.classList.contains('is-open')) renderRehearsalLog(); }});
  document.getElementById('pvTimerCloseBtn')?.addEventListener('click', () => {{ commitTimer(); timerRunning = false; pvPrefs.timerMode = 'off'; pvPrefs.rehearsal = false; document.getElementById('pvRehearsalPopover')?.classList.remove('is-open'); savePresenterPrefs(); applyPresenterPrefs(); }});
  document.addEventListener('click', (e) => {{ if (!e.target.closest('.pv-settings-wrap')) document.getElementById('pvSettingsPopover')?.classList.remove('is-open'); if (!e.target.closest('.pv-rehearsal-wrap')) document.getElementById('pvRehearsalPopover')?.classList.remove('is-open'); }});
  document.getElementById('pvTimerToggleBtn')?.addEventListener('click', () => {{
    const now = Date.now();
    if (timerRunning) {{ commitTimer(now); timerRunning = false; }} else {{ totalStart = now; slideStart = now; timedIdx = idx; timerRunning = true; }}
    renderTimers();
  }});
  document.getElementById('pvTimerResetBtn')?.addEventListener('click', () => {{ totalElapsed = 0; slideElapsed = []; totalStart = Date.now(); slideStart = totalStart; timedIdx = idx; renderTimers(); renderRehearsalLog(); }});
  document.getElementById('pvNoteEditor')?.addEventListener('input', (e) => {{
    const st = document.getElementById('pvSavedState'); if (st) st.textContent = '保存中…';
    clearTimeout(noteSaveTimer);
    noteSaveTimer = setTimeout(() => {{ try {{ localStorage.setItem(noteStoragePrefix + renderedNoteId, e.target.value); }} catch (_) {{}} if (st) st.textContent = '已保存'; }}, 260);
  }});
  const pvInk = document.getElementById('pvInkCanvas');
  function normPoint(e) {{ const r = pvInk.getBoundingClientRect(); return {{ x: Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)), y: Math.max(0, Math.min(1, (e.clientY - r.top) / r.height)) }}; }}
  pvInk?.addEventListener('pointerdown', (e) => {{ if (inkTool !== 'circle') return; e.preventDefault(); inkPointerDown = true; const p = normPoint(e); draftCircle = {{ x1: p.x, y1: p.y, x2: p.x, y2: p.y }}; pvInk.setPointerCapture?.(e.pointerId); renderAllInks(); }});
  pvInk?.addEventListener('pointermove', (e) => {{
    if (inkTool === 'laser') {{ const p = normPoint(e); laserPt = p; laserHideAt = Date.now() + 700; if (Date.now() - lastLaserSent > 35) {{ lastLaserSent = Date.now(); sendSync({{ type: 'laser', index: idx, point: p }}, false); }} renderAllInks(); }}
    else if (inkTool === 'circle' && inkPointerDown && draftCircle) {{ const p = normPoint(e); draftCircle.x2 = p.x; draftCircle.y2 = p.y; renderAllInks(); }}
  }});
  pvInk?.addEventListener('pointerup', () => {{
    if (inkTool !== 'circle' || !inkPointerDown || !draftCircle) return; inkPointerDown = false; const c = Object.assign({{}}, draftCircle); draftCircle = null;
    if (Math.abs(c.x2 - c.x1) > 0.015 && Math.abs(c.y2 - c.y1) > 0.015) {{ circles.push(c); sendSync({{ type: 'circle', index: idx, circle: c }}); }} renderAllInks();
  }});
  pvInk?.addEventListener('pointerleave', () => {{ if (inkTool === 'laser') {{ laserPt = null; sendSync({{ type: 'laser', index: idx, point: null }}, false); renderAllInks(); }} }});

  window.addEventListener('resize', () => {{ if (mode === 'presenter') renderPresenterView(); if (mode === 'audience') renderAllInks(); }});
  window.addEventListener('keydown', (e) => {{
    const tag = e.target?.tagName;
    if (tag === 'TEXTAREA' || tag === 'INPUT' || e.target?.isContentEditable) {{ if (e.key === 'Escape') e.target.blur(); return; }}
    if (mode === 'audience') {{ e.preventDefault(); return; }}
    const k = e.key.toLowerCase();
    if (mode === 'presenter') {{
      if (e.key === 'Escape' && inkTool !== 'none') {{ e.preventDefault(); setInkTool('none'); return; }}
      if (k === 'p') {{ e.preventDefault(); exitPresenter(); return; }}
      if (k === 'l') {{ e.preventDefault(); setInkTool('laser'); return; }}
      if (k === 'c') {{ e.preventDefault(); setInkTool('circle'); return; }}
      if (k === 'x') {{ e.preventDefault(); clearInks(true); return; }}
      if (k === 'b') {{ e.preventDefault(); setScreenMode('black'); return; }}
      if (k === 'w') {{ e.preventDefault(); setScreenMode('white'); return; }}
      if (k === 'f') {{ e.preventDefault(); setScreenMode('frozen'); return; }}
      if (e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown') {{ e.preventDefault(); goSlide(idx + 1); }}
      else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {{ e.preventDefault(); goSlide(idx - 1); }}
      else if (e.key === 'Home') {{ e.preventDefault(); goSlide(0); }}
      else if (e.key === 'End') {{ e.preventDefault(); goSlide(getSlides().length - 1); }}
      return;
    }}
    if (k === 'p' && !e.metaKey && !e.ctrlKey && !e.altKey) {{ e.preventDefault(); enterPresenter(true); }}
  }}, true);

  setInterval(() => {{
    if (mode === 'presenter') {{ renderTimers(); renderAllInks(); sendSync({{ type: 'ping', index: idx }}, false); updateSyncBadge(); }}
    else if (mode === 'audience') {{ renderAllInks(); }}
  }}, 300);

  const startSlide = Number(urlParams.get('slide') || 1) - 1;
  if (Number.isFinite(startSlide) && startSlide >= 0) goSlide(startSlide);
  if (requestedMode === 'audience') enterAudience();
  else if (requestedMode === 'presenter') enterPresenter(false);
}})();
</script>
<!-- EXEC-PPT-PRESENTER-JS:END -->"""

    if "</style>" in cleaned:
        cleaned = re.sub(r"\n*</style>", lambda _m: f"\n{PRESENTER_CSS}\n</style>", cleaned, count=1)
    elif "</head>" in cleaned:
        cleaned = re.sub(r"\n*</head>", lambda _m: f"\n<style>\n{PRESENTER_CSS}\n</style>\n</head>", cleaned, count=1)
    else:
        raise ValueError("Target HTML missing </style> and </head>.")

    if "</body>" in cleaned:
        cleaned = re.sub(r"\n*</body>", lambda _m: f"\n{presenter_dom(slide_count)}\n{standalone_js}\n</body>", cleaned, count=1)
    else:
        cleaned += f"\n{presenter_dom(slide_count)}\n{standalone_js}\n"

    return cleaned


def main() -> int:
    parser = argparse.ArgumentParser(description="Zero-dependency 16:9 HTML PPT builder & Presenter View injector")
    parser.add_argument("--json", dest="json_file", type=pathlib.Path, default=None, help="Path to double-layer slides JSON")
    parser.add_argument("--output", dest="output_file", type=pathlib.Path, default=None, help="Output HTML path")
    parser.add_argument("--inject", dest="inject_file", type=pathlib.Path, default=None, help="Inject Presenter View into an existing <section class='slide'> HTML")
    parser.add_argument("--style", choices=list(VALID_STYLES), default=None, help="Override visual style (build mode)")
    parser.add_argument("--accent", default=None, help="Override primary accent hex color (build mode)")
    parser.add_argument("--exported", action="store_true", help="Build final toolbar-free HTML (no #editBar, no #dock, keeps Presenter View)")
    args = parser.parse_args()

    if args.inject_file:
        raw_html = args.inject_file.read_text(encoding="utf-8")
        notes_str = args.json_file.read_text(encoding="utf-8").strip() if args.json_file else None
        out_html = inject_presenter_into_html(raw_html, notes_str)
        target = args.output_file or args.inject_file
        target.write_text(out_html, encoding="utf-8")
        print(f"Injected dual-screen Presenter View into {target}")
        return 0

    if not args.json_file or not args.output_file:
        parser.error("Build mode requires both --json and --output (or use --inject <html_file>).")

    raw_json = args.json_file.read_text(encoding="utf-8").strip()
    deck = json.loads(raw_json)
    out_html = build_html_document(deck, raw_json, style_override=args.style, accent_override=args.accent, exported=args.exported)
    args.output_file.parent.mkdir(parents=True, exist_ok=True)
    args.output_file.write_text(out_html, encoding="utf-8")
    print(f"Built {args.output_file} from {args.json_file} ({len(deck.get('slides') or [])} slides).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
