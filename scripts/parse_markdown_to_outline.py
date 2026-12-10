#!/usr/bin/env python3
"""
Deterministic, zero-dependency Markdown -> Outline & Dual-Layer slides.json Draft Parser (MIT License).

Splits a Markdown document into 16:9 executive slides respecting the 60-110 visible-character budget:
  - Headings (# / ## / ###) become slide titles and section kickers
  - Short bullet lists become cards-grid or process-flow
  - Markdown tables (<= 5x5) map to scorecard
  - Quantitative metrics (% / x / 万 / 亿) map to kpi-stepper
  - Long prose paragraphs are automatically sunk into speakerNotes.talk (never dumped onto slides)

Usage:
  python3 scripts/parse_markdown_to_outline.py <input.md> --output <slides-draft.json> [--outline <outline.md>] [--style swiss|magazine|minimal] [--accent #1d4ed8]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys


def _clean_md(text: str) -> str:
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _truncate(text: str, limit: int) -> str:
    text = _clean_md(text)
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip("，。、；： ") + "…"


def _parse_table(lines: list[str]) -> tuple[list[str], list[list[str]]] | None:
    rows = []
    for ln in lines:
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [_clean_md(c) for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
            continue
        if any(cells):
            rows.append(cells)
    if len(rows) < 2 or len(rows[0]) < 2:
        return None
    return rows[0], rows[1:]


def _extract_kpis(bullets: list[str], prose: list[str]) -> list[dict]:
    kpis = []
    pat = re.compile(r"(\d+(?:\.\d+)?(?:\s*%|倍|x|X|万|亿|ms|s|天|小时|个))")
    for src in bullets + prose:
        m = pat.search(src)
        if m:
            val = m.group(1).replace(" ", "")
            label = _truncate(re.sub(re.escape(m.group(1)), "", src, count=1).strip("：:—- "), 14) or "核心指标"
            kpis.append({"icon": "bolt" if len(kpis) == 0 else "check", "value": val, "label": label})
        if len(kpis) >= 2:
            break
    return kpis


def parse_markdown(md_text: str, style: str = "swiss", accent: str = "#1d4ed8") -> tuple[dict, str]:
    lines = md_text.splitlines()
    deck_title = "未命名演示文稿"
    sections: list[dict] = []
    cur: dict | None = None

    for raw in lines:
        m_h1 = re.match(r"^#\s+(.+)$", raw.strip())
        m_h2 = re.match(r"^##\s+(.+)$", raw.strip())
        m_h3 = re.match(r"^###\s+(.+)$", raw.strip())
        if m_h1 and deck_title == "未命名演示文稿" and not sections:
            deck_title = _clean_md(m_h1.group(1))
            cur = {"title": deck_title, "level": 1, "bullets": [], "prose": [], "table_lines": []}
            continue
        if m_h2 or m_h3:
            if cur and (cur["bullets"] or cur["prose"] or cur["table_lines"] or cur["level"] >= 2):
                sections.append(cur)
            cur = {"title": _clean_md((m_h2 or m_h3).group(1)), "level": 2 if m_h2 else 3, "bullets": [], "prose": [], "table_lines": []}
            continue
        if cur is None:
            cur = {"title": deck_title, "level": 1, "bullets": [], "prose": [], "table_lines": []}
        s = raw.strip()
        if not s or s.startswith("```"):
            continue
        if s.startswith("|"):
            cur["table_lines"].append(s)
        elif re.match(r"^[-*+]\s+", s) or re.match(r"^\d+\.\s+", s):
            cur["bullets"].append(_clean_md(re.sub(r"^(?:[-*+]|\d+\.)\s+", "", s)))
        else:
            cur["prose"].append(_clean_md(s))

    if cur and (cur["bullets"] or cur["prose"] or cur["table_lines"] or cur["level"] >= 2):
        sections.append(cur)

    if sections and sections[0]["level"] == 1:
        lead = sections.pop(0)
        cover_sub = _truncate((lead["prose"] + lead["bullets"])[0], 34) if (lead["prose"] or lead["bullets"]) else "基于 Markdown 稿件结构化提炼"
    else:
        cover_sub = "基于 Markdown 稿件自动拆页与双层口播分离"

    pillar_titles = [_truncate(sec["title"], 10) for sec in sections[:3]]
    while len(pillar_titles) < 3:
        pillar_titles.append(f"核心议题 {len(pillar_titles) + 1}")

    slides: list[dict] = [
        {
            "id": "cover",
            "layout": "cover",
            "kicker": "EXECUTIVE DECK",
            "title": _truncate(deck_title, 26),
            "subtitle": cover_sub,
            "pillars": [{"code": f"0{i}", "label": lbl} for i, lbl in enumerate(pillar_titles, 1)],
            "footerLeft": "Markdown 结构化导入",
            "footerRight": "DRAFT",
            "motion": {"preset": "fade-up"},
            "speakerNotes": {
                "purpose": f"开场明确《{deck_title}》的核心主线与汇报结构。",
                "talk": [f"本次汇报围绕《{deck_title}》展开，共拆分为 {len(sections)} 个核心板块。"],
                "transition": "下面先看第一部分核心内容。",
            },
        }
    ]

    icons = ["search", "layers", "bolt", "shield", "check", "bulb"]
    for idx, sec in enumerate(sections, 1):
        sid = f"s{idx:02d}"
        kicker = f"{idx:02d} · 核心板块"
        title = _truncate(sec["title"], 26)
        talk_lines = [p for p in sec["prose"] if p] + [b for b in sec["bullets"] if b]
        if not talk_lines:
            talk_lines = [f"围绕「{sec['title']}」展开说明关键结论与背景数据。"]
        notes = {
            "purpose": f"清晰呈现「{sec['title']}」的关键结论，支撑后续决策。",
            "talk": talk_lines[:6],
            "transition": "接下来进入下一部分。" if idx < len(sections) else "以上是全部汇报内容，请各位拍板确认。",
        }

        tbl = _parse_table(sec["table_lines"]) if sec["table_lines"] else None
        kpis = _extract_kpis(sec["bullets"], sec["prose"])

        if tbl:
            headers, rows = tbl
            opts = [{"name": _truncate(h, 10), "recommended": (oi == len(headers) - 2)} for oi, h in enumerate(headers[1:5])]
            sc_rows = []
            for r in rows[:5]:
                vals = [_truncate(c, 12) for c in r[1 : 1 + len(opts)]]
                while len(vals) < len(opts):
                    vals.append("—")
                sc_rows.append({"metric": _truncate(r[0], 10), "values": vals})
            slides.append({
                "id": sid, "layout": "scorecard", "kicker": kicker, "title": title,
                "options": opts, "rows": sc_rows,
                "verdict": _truncate(sec["prose"][0], 30) if sec["prose"] else "综合对比后优先推荐高亮方案",
                "motion": {"preset": "fade-up"},
                "speakerNotes": notes,
            })
        elif kpis and len(sec["bullets"]) >= 2:
            steps = []
            for bi, b in enumerate(sec["bullets"][:3], 1):
                steps.append({"step": str(bi), "title": _truncate(b, 16), "status": "重点" if bi == 2 else "推进中", "highlight": bi == 2})
            slides.append({
                "id": sid, "layout": "kpi-stepper", "kicker": kicker, "title": title,
                "leftTitle": "核心指标", "kpis": kpis,
                "boundaryNote": "口径：来源输入 Markdown 原文",
                "rightTitle": "关键举措", "stepper": steps,
                "motion": {"preset": "stagger"},
                "speakerNotes": notes,
            })
        elif 2 <= len(sec["bullets"]) <= 4 and any(k in sec["title"] for k in ("流程", "步骤", "链路", "阶段", "闭环")):
            steps = []
            for bi, b in enumerate(sec["bullets"][:4]):
                parts = re.split(r"[：:]", b, maxsplit=1)
                code = _truncate(parts[0], 8)
                desc = _truncate(parts[1] if len(parts) > 1 else b, 16)
                steps.append({"icon": icons[bi % len(icons)], "code": code, "desc": desc, "highlight": bi == len(sec["bullets"][:4]) - 1, "tip": _truncate(b, 48)})
            slides.append({
                "id": sid, "layout": "process-flow", "kicker": kicker, "title": title,
                "hoverTips": True, "steps": steps,
                "badges": [{"text": "自动提炼自原文流程", "primary": True}],
                "motion": {"preset": "stagger"},
                "speakerNotes": notes,
            })
        else:
            raw_items = sec["bullets"][:3] if sec["bullets"] else sec["prose"][:3]
            if not raw_items:
                raw_items = [sec["title"]]
            cards = []
            for ci, item in enumerate(raw_items):
                parts = re.split(r"[：:]", item, maxsplit=1)
                ctitle = _truncate(parts[0], 12)
                cdesc = _truncate(parts[1] if len(parts) > 1 else item, 22)
                cards.append({
                    "badge": f"0{ci + 1}",
                    "icon": icons[ci % len(icons)],
                    "title": ctitle,
                    "desc": cdesc,
                    "focus": ci == len(raw_items) - 1,
                })
            slides.append({
                "id": sid, "layout": "cards-grid", "kicker": kicker, "title": title,
                "cards": cards,
                "motion": {"preset": "stagger"},
                "speakerNotes": notes,
            })

    deck = {
        "schemaVersion": "ppt-deck.1",
        "deckTitle": deck_title,
        "headerTag": _truncate(deck_title, 14).upper(),
        "theme": {"style": style, "accent": accent},
        "slides": slides,
    }

    outline_lines = [f"# 结构化大纲确认：{deck_title}", ""]
    for i, sl in enumerate(slides, 1):
        outline_lines.append(f"- **P{i:02d}（`{sl['layout']}`）**：{sl['title']}")
    outline_md = "\n".join(outline_lines) + "\n"
    return deck, outline_md


def main() -> int:
    default_accents = {
        "swiss": "#1d4ed8",
        "magazine": "#9f1239",
        "minimal": "#1d4ed8",
        "pitch-dark": "#38bdf8",
        "academic": "#166534",
        "bento-warm": "#c2410c",
    }
    parser = argparse.ArgumentParser(description="Parse Markdown document into 16:9 outline & dual-layer slides.json draft.")
    parser.add_argument("input_md", type=pathlib.Path)
    parser.add_argument("--output", "-o", type=pathlib.Path, required=True, help="Output slides.json draft path")
    parser.add_argument("--outline", "--outline-md", dest="outline", type=pathlib.Path, default=None, help="Optional Markdown outline confirmation file")
    parser.add_argument("--style", choices=list(default_accents.keys()), default="swiss")
    parser.add_argument("--accent", default=None)
    args = parser.parse_args()

    accent = args.accent or default_accents.get(args.style, "#1d4ed8")
    md_text = args.input_md.read_text(encoding="utf-8")
    deck, outline_md = parse_markdown(md_text, style=args.style, accent=accent)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.outline:
        args.outline.parent.mkdir(parents=True, exist_ok=True)
        args.outline.write_text(outline_md, encoding="utf-8")
    print(f"Parsed {args.input_md.name} -> {len(deck['slides'])} slides saved to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
