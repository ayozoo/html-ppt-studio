#!/usr/bin/env python3
"""
Deterministic, zero-dependency Reference HTML Style & Structure Analyzer (MIT License).

Extracts visual DNA (accent color, paper background, font family, recommended style,
WCAG 2.1 + APCA Lc contrast check with safe fallback accent) and slide structure from
an existing HTML deck or web page into a reference-blueprint.json compatible with
analyze_reference_pptx.py.

Usage:
  python3 scripts/analyze_reference_html.py <reference.html> --output reference-blueprint.json
"""
from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sys

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate_deck import apca_lc, hex_to_rgb255, wcag_contrast  # noqa: E402


def _norm_hex(h: str) -> str:
    h = h.strip().lower()
    if not h.startswith("#"):
        h = "#" + h
    if len(h) == 4:
        return "#" + "".join(c * 2 for c in h[1:])
    return h


def _darken_until_safe(accent_hex: str, paper_hex: str) -> str:
    r, g, b = hex_to_rgb255(accent_hex)
    for step in range(1, 25):
        factor = max(0.15, 1.0 - step * 0.04)
        cand = f"#{int(r * factor):02x}{int(g * factor):02x}{int(b * factor):02x}"
        if (
            wcag_contrast(cand, paper_hex) >= 4.5
            and apca_lc(cand, paper_hex) >= 60
            and wcag_contrast(cand, "#ffffff") >= 4.5
            and apca_lc("#ffffff", cand) >= 60
        ):
            return cand
    return "#1d4ed8"


def _strip_tags(fragment: str) -> str:
    txt = re.sub(r"<(script|style|svg)[\s\S]*?</\1>", " ", fragment, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def analyze_html(html_path: pathlib.Path) -> dict:
    raw = html_path.read_text(encoding="utf-8", errors="ignore")

    # 1. Extract visual tokens
    m_style = re.search(r'data-style="(swiss|magazine|minimal)"', raw)
    m_accent = re.search(r"--(?:accent|primary|brand)[^:]*:\s*(#[0-9a-fA-F]{3,6})", raw)
    m_paper = re.search(r"--(?:paper|bg|background)[^:]*:\s*(#[0-9a-fA-F]{3,6})", raw)
    m_font = re.search(r"font-family\s*:\s*([^;}{]+)", raw, flags=re.I)

    all_hexes = [_norm_hex(x) for x in re.findall(r"#[0-9a-fA-F]{6}\b", raw)]
    non_neutral = [c for c in all_hexes if c not in ("#ffffff", "#000000", "#f8fafc", "#fafaf8", "#f6f2ea", "#0f172a", "#111827", "#334155", "#64748b", "#e2e8f0")]
    raw_accent = _norm_hex(m_accent.group(1)) if m_accent else (non_neutral[0] if non_neutral else "#1d4ed8")

    font_str = m_font.group(1).strip() if m_font else "system-ui, sans-serif"
    is_serif = bool(re.search(r"serif|georgia|songti|simsun|playfair|merriweather", font_str, flags=re.I)) and not bool(re.search(r"sans-serif", font_str.split(",")[0], flags=re.I))

    if m_style:
        rec_style = m_style.group(1)
    elif is_serif:
        rec_style = "magazine"
    elif m_paper and _norm_hex(m_paper.group(1)) == "#ffffff":
        rec_style = "minimal"
    else:
        rec_style = "swiss"

    style_papers = {"swiss": "#fafaf8", "magazine": "#f6f2ea", "minimal": "#ffffff"}
    paper_hex = _norm_hex(m_paper.group(1)) if m_paper else style_papers[rec_style]

    cr_paper = wcag_contrast(raw_accent, paper_hex)
    lc_paper = apca_lc(raw_accent, paper_hex)
    cr_white = wcag_contrast(raw_accent, "#ffffff")
    lc_white = apca_lc("#ffffff", raw_accent)
    contrast_ok = cr_paper >= 4.5 and lc_paper >= 60 and cr_white >= 4.5 and lc_white >= 60
    safe_accent = raw_accent if contrast_ok else _darken_until_safe(raw_accent, style_papers[rec_style])

    # 2. Extract slide / section structure
    sections = re.findall(r"<section\b[^>]*>[\s\S]*?</section>", raw, flags=re.I)
    if not sections:
        sections = re.findall(r'<div\b[^>]*class="[^"]*\bslide\b[^"]*"[^>]*>[\s\S]*?</div>', raw, flags=re.I)

    slide_blueprints = []
    for idx, sec in enumerate(sections, 1):
        m_h = re.search(r"<h[1-3]\b[^>]*>([\s\S]*?)</h[1-3]>", sec, flags=re.I)
        title = _strip_tags(m_h.group(1)) if m_h else f"Section {idx}"
        vis = _strip_tags(sec)
        has_table = "<table" in sec.lower()
        has_svg = "<svg" in sec.lower()
        if idx == 1:
            rec_layout = "cover"
        elif has_table:
            rec_layout = "scorecard"
        elif has_svg:
            rec_layout = "compose"
        elif len(vis) <= 90:
            rec_layout = "cards-grid"
        else:
            rec_layout = "contrast-split"
        slide_blueprints.append({
            "index": idx,
            "title": title[:60],
            "visible_chars": len(vis),
            "has_table": has_table,
            "has_svg": has_svg,
            "recommended_layout": rec_layout,
        })

    return {
        "sourceType": "html",
        "sourceFile": html_path.name,
        "theme": {
            "detected_accent": raw_accent,
            "detected_paper": paper_hex,
            "detected_font": font_str[:80],
            "recommended_style": rec_style,
            "recommended_accent": raw_accent,
            "accent_contrast_ok": contrast_ok,
            "recommended_accent_safe": safe_accent,
            "contrast_metrics": {
                "wcag_on_paper": round(cr_paper, 2),
                "apca_on_paper": round(lc_paper, 1),
                "wcag_white_on_accent": round(cr_white, 2),
                "apca_white_on_accent": round(lc_white, 1),
            },
        },
        "slide_count": len(slide_blueprints),
        "slides": slide_blueprints,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze reference HTML file for visual DNA and slide blueprint.")
    parser.add_argument("html_file", type=pathlib.Path)
    parser.add_argument("--output", "-o", type=pathlib.Path, required=True)
    args = parser.parse_args()

    bp = analyze_html(args.html_file)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(bp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    t = bp["theme"]
    print(
        f"Analyzed {args.html_file.name}: {bp['slide_count']} section(s), "
        f"style={t['recommended_style']}, accent={t['recommended_accent']} "
        f"(ok={t['accent_contrast_ok']}, safe={t['recommended_accent_safe']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
