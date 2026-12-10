#!/usr/bin/env python3
"""
Deterministic, zero-dependency validator for 16:9 HTML PPT decks & JSON sources.
Checks:
  1. Strict .slide DOM contract (compatible with standard HTML slide exporters)
  2. JSON schema & speakerNotes completeness
  3. Visible character budget per slide (soft<=120, hard<=160)
  4. Full-bleed stage fill + 1280x720 scaled ESC overview + @media print PDF rule
  5. Non-overlapping control dock (outside stage) & clean final export contract
  6. Exact WCAG 2.1 AND APCA Lc contrast checks for --accent on --paper and #ffffff on --accent
  7. Exported-HTML cleanliness mode (--exported): zero #editBar, zero #dock, zero contenteditable

Usage:
  python3 scripts/validate_deck.py <deck.html> [--json <slides.json>] [--exported] [--max-chars 160]
"""
from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sys


def hex_to_rgb255(h: str):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def rel_luminance_wcag(hex_color: str) -> float:
    def lin(c255: int) -> float:
        c = c255 / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb255(hex_color)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def wcag_contrast(hex1: str, hex2: str) -> float:
    l1, l2 = rel_luminance_wcag(hex1), rel_luminance_wcag(hex2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def apca_lc(text_hex: str, bg_hex: str) -> float:
    """APCA-W3 0.0.98G-4g perceptual lightness contrast (Lc magnitude)."""
    def y_srgb(h: str) -> float:
        r, g, b = hex_to_rgb255(h)
        y = 0.2126729 * ((r / 255.0) ** 2.4) + 0.7151522 * ((g / 255.0) ** 2.4) + 0.0721750 * ((b / 255.0) ** 2.4)
        return y if y >= 0.022 else y + (0.022 - y) ** 1.414

    yt, yb = y_srgb(text_hex), y_srgb(bg_hex)
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:
        sapc = (yb ** 0.56 - yt ** 0.57) * 1.14
        return 0.0 if sapc < 0.1 else (sapc - 0.027) * 100.0
    else:
        sapc = (yb ** 0.65 - yt ** 0.62) * 1.14
        return 0.0 if sapc > -0.1 else abs((sapc + 0.027) * 100.0)


def strip_visible_text(section_html: str) -> str:
    cleaned = re.sub(r'<div class="chrome">[\s\S]*?</div>', " ", section_html, flags=re.I)
    cleaned = re.sub(r"<svg[\s\S]*?</svg>", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", "", cleaned)


def _validate_style_overrides(ovr: object, scope: str, paper_hex: str | None, errors: list[str]) -> None:
    if not isinstance(ovr, dict):
        errors.append(f"{scope}: styleOverrides must be an object.")
        return
    ff = ovr.get("fontFamily")
    if ff is not None and ff not in ("sans", "serif", "mono"):
        errors.append(f"{scope}: invalid fontFamily '{ff}' (allowed: sans, serif, mono).")
    fs = ovr.get("fontSize")
    if fs is not None and (not isinstance(fs, (int, float)) or isinstance(fs, bool) or not (10 <= fs <= 96)):
        errors.append(f"{scope}: fontSize {fs} out of safe range [10, 96].")
    for bk in ("bold", "italic"):
        if bk in ovr and not isinstance(ovr[bk], bool):
            errors.append(f"{scope}: {bk} must be boolean.")
    lh = ovr.get("lineHeight")
    if lh is not None and (not isinstance(lh, (int, float)) or isinstance(lh, bool) or not (1.0 <= lh <= 2.5)):
        errors.append(f"{scope}: lineHeight {lh} out of safe range [1.0, 2.5].")
    ls = ovr.get("letterSpacing")
    if ls is not None and (not isinstance(ls, (int, float)) or isinstance(ls, bool) or not (-4 <= ls <= 20)):
        errors.append(f"{scope}: letterSpacing {ls} out of safe range [-4, 20].")
    pad = ovr.get("padding")
    if pad is not None and (not isinstance(pad, (int, float)) or isinstance(pad, bool) or not (0 <= pad <= 64)):
        errors.append(f"{scope}: padding {pad} out of safe range [0, 64].")
    al = ovr.get("align")
    if al is not None and al not in ("left", "center", "right"):
        errors.append(f"{scope}: invalid align '{al}'.")
    for ok in ("offsetX", "offsetY"):
        ov = ovr.get(ok)
        if ov is not None and (not isinstance(ov, (int, float)) or isinstance(ov, bool) or not (-480 <= ov <= 480)):
            errors.append(f"{scope}: {ok} {ov} out of safe range [-480, 480].")
    zi = ovr.get("zIndex")
    if zi is not None and (type(zi) is not int or not (0 <= zi <= 50)):
        errors.append(f"{scope}: zIndex {zi} out of safe range [0, 50].")
    color = ovr.get("color")
    if color is not None:
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", color.strip()):
            errors.append(f"{scope}: invalid hex color '{color}'.")
        elif paper_hex:
            cr = wcag_contrast(color.strip(), paper_hex)
            lc = apca_lc(color.strip(), paper_hex)
            if cr < 4.5 or lc < 60:
                errors.append(f"{scope}: styleOverrides.color ({color.strip()}) on paper ({paper_hex}) fails contrast (WCAG {cr:.2f}:1, APCA Lc {lc:.1f}).")


def validate(html_path: pathlib.Path, json_path: pathlib.Path | None, exported: bool, max_chars: int) -> int:
    errors: list[str] = []
    warnings: list[str] = []

    raw_html = html_path.read_text(encoding="utf-8")

    # 1. Strict .slide contract
    slides = re.findall(r'<section\b[^>]*class="[^"]*\bslide\b[^"]*"[^>]*>[\s\S]*?</section>', raw_html)
    if not slides:
        errors.append('No <section class="slide ..."> elements found (violates .slide contract).')

    # 2. JSON & speakerNotes parity
    deck_json = None
    if json_path:
        try:
            deck_json = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as e:
            errors.append(f"Invalid external JSON ({json_path}): {e}")
    else:
        m = re.search(r'<script id="(?:deck-data|slides-data)" type="application/json">\s*([\s\S]*?)\s*</script>', raw_html)
        if m:
            try:
                deck_json = json.loads(m.group(1))
            except Exception as e:
                errors.append(f"Invalid embedded JSON: {e}")

    if deck_json is not None:
        j_slides = deck_json.get("slides", [])
        if len(j_slides) != len(slides):
            errors.append(f"Slide count mismatch: JSON has {len(j_slides)}, HTML has {len(slides)}.")
        for i, js in enumerate(j_slides, 1):
            sn = js.get("speakerNotes") or {}
            if not sn.get("purpose") or not sn.get("talk"):
                errors.append(f"Slide {i} ({js.get('id', '?')}) is missing speakerNotes.purpose or speakerNotes.talk.")
            # Deterministic check for cycle-ring hover tooltip workflow
            if js.get("layout") == "cycle-ring" and (js.get("centerHoverTips") or any(st.get("tip") for st in (js.get("stages") or []))):
                if i <= len(slides):
                    sec_html = slides[i - 1]
                    hit_stages = set(re.findall(r'<path\b[^>]*class="[^"]*\beco-hit\b[^"]*"[^>]*data-stage="([^"]+)"', sec_html))
                    expected_stages = {st.get("n") for st in (js.get("stages") or []) if st.get("n") in {"01", "02", "03", "04"}}
                    if 'class="eco-tooltip"' not in sec_html or not expected_stages.issubset(hit_stages):
                        errors.append(
                            f"Slide {i} ({js.get('id', '?')}) enables centerHoverTips but HTML is missing .eco-tooltip or hit targets {sorted(expected_stages - hit_stages)}."
                        )
            # Deterministic check for cross-layout hover tooltips (process-flow & matrix-2x2)
            if js.get("layout") == "process-flow" and (js.get("hoverTips") or any(st.get("tip") for st in (js.get("steps") or []))) and i <= len(slides):
                sec_html = slides[i - 1]
                tip_nodes = re.findall(r'class="[^"]*\bpipe-node\b[^"]*\bhas-tip\b[^"]*"', sec_html)
                if 'class="block-tooltip"' not in sec_html or len(tip_nodes) < len(js.get("steps") or []):
                    errors.append(f"Slide {i} ({js.get('id', '?')}) enables process-flow hoverTips but HTML is missing .block-tooltip or .pipe-node.has-tip targets.")
            if js.get("layout") == "matrix-2x2" and (js.get("hoverTips") or any(q.get("tip") for q in (js.get("quadrants") or []))) and i <= len(slides):
                sec_html = slides[i - 1]
                tip_nodes = re.findall(r'class="[^"]*\bquad-card\b[^"]*\bhas-tip\b[^"]*"', sec_html)
                if 'class="block-tooltip"' not in sec_html or len(tip_nodes) < len(js.get("quadrants") or []):
                    errors.append(f"Slide {i} ({js.get('id', '?')}) enables matrix-2x2 hoverTips but HTML is missing .block-tooltip or .quad-card.has-tip targets.")
            # Deterministic table budget check (<= 5 cols x 5 data rows)
            if js.get("layout") == "scorecard":
                n_cols = 1 + len(js.get("options") or [])
                n_rows = len(js.get("rows") or [])
                if n_cols > 5 or n_rows > 5:
                    errors.append(f"Slide {i} ({js.get('id', '?')}) table exceeds 5x5 budget: {n_cols} cols x {n_rows} rows.")

    # 3. Per-slide visible character budget & HTML table budget
    for i, sec in enumerate(slides, 1):
        vis = strip_visible_text(sec)
        if len(vis) > max_chars:
            errors.append(f"Slide {i} visible text too dense: {len(vis)} chars (limit {max_chars}).")
        elif len(vis) > 120:
            warnings.append(f"Slide {i} visible text is {len(vis)} chars (recommended <= 110-120).")
        for tbl in re.findall(r"<table\b[\s\S]*?</table>", sec, flags=re.I):
            ths = re.findall(r"<th\b", tbl, flags=re.I)
            tbody = re.search(r"<tbody\b[\s\S]*?</tbody>", tbl, flags=re.I)
            data_rows = re.findall(r"<tr\b", tbody.group(0) if tbody else tbl, flags=re.I)
            if (len(ths) > 5 or len(data_rows) > 5) and not any(f"Slide {i} (" in e and "table exceeds" in e for e in errors):
                errors.append(f"Slide {i} HTML table exceeds 5x5 budget: {len(ths)} cols x {len(data_rows)} rows.")

    # 4. Full-bleed stage fill + 1280x720 scaled overview + 16:9 PDF print contract
    if ".card { width: 100%; height: 100%;" not in raw_html:
        errors.append("Slide .card must fill 100% width and height of the presentation stage.")
    if "width: 1280px !important; height: 720px !important;" not in raw_html:
        errors.append("Overview thumbnails and print pages must lock to 1280x720 (16:9).")
    if 'id="overview"' not in raw_html or "w / 1280" not in raw_html:
        errors.append("Missing scaled ESC grid overview (#overview with proportional w/1280 scaling).")
    if "@page { size: 1280px 720px; margin: 0; }" not in raw_html:
        errors.append("Missing 16:9 @page print PDF rule.")
    if 'id="presenterOverlay"' not in raw_html or "mode === 'audience'" not in raw_html:
        errors.append("Missing dual-screen Presenter View (#presenterOverlay + audience sync mode).")
    if "--vw: 12.8px; --vh: 7.2px;" not in raw_html:
        errors.append("Presenter View / overview thumbnails must isolate 1280x720 viewport units (--vw: 12.8px; --vh: 7.2px;).")
    if 'id="pvTimerSettingsBtn"' not in raw_html or 'id="pvTimerCloseBtn"' not in raw_html:
        errors.append("Presenter View must provide optional timer/rehearsal settings (#pvTimerSettingsBtn) and a close button (#pvTimerCloseBtn).")

    # 5. Non-overlapping control dock & clean export contract
    if exported:
        if 'id="editBar"' in raw_html:
            errors.append("Exported final HTML must NOT contain #editBar.")
        if 'id="dock"' in raw_html or 'class="toolbar"' in raw_html:
            errors.append("Exported final HTML must NOT contain control dock/toolbar.")
        if 'contenteditable="true"' in raw_html:
            errors.append('Exported final HTML must NOT contain contenteditable="true".')
        if 'data-exported="final"' not in raw_html:
            errors.append('Exported final HTML should mark body with data-exported="final".')
    else:
        if 'class="toolbar"' in raw_html and "position: fixed;" in raw_html:
            errors.append("Floating .toolbar overlaps slide viewport; use a separate flex .dock outside .stage.")
        if 'id="dock"' in raw_html and 'id="stage"' in raw_html:
            if raw_html.index('id="stage"') > raw_html.index('id="dock"'):
                errors.append("#stage must appear before #dock in the flex-column layout.")
        if "docClone.querySelector('#dock')?.remove()" not in raw_html:
            errors.append("Export HTML handler must remove #dock so exported HTML has no toolbar.")
        if "docClone.querySelector('#editBar')?.remove()" not in raw_html:
            errors.append("Export HTML handler must remove #editBar so exported HTML has no edit bar.")

    # 6. Exact WCAG 2.1 + APCA Lc contrast check on active style's CSS theme tokens
    m_style = re.search(r'<html\b[^>]*data-style="(swiss|magazine|minimal|pitch-dark|academic|bento-warm)"', raw_html)
    active_style = m_style.group(1) if m_style else "swiss"
    m_paper = None
    m_ink = None
    if active_style != "swiss":
        m_style_block = re.search(rf'html\[data-style="{active_style}"\]\s*\{{([^}}]*)\}}', raw_html)
        if m_style_block:
            block_css = m_style_block.group(1)
            m_paper = re.search(r"--paper:\s*(#[0-9a-fA-F]{3,6})", block_css)
            m_ink = re.search(r"--accent-ink:\s*(#[0-9a-fA-F]{3,6})", block_css)
    if not m_paper:
        m_paper = re.search(r"--paper:\s*(#[0-9a-fA-F]{3,6})", raw_html)
    m_accent = re.search(r"--accent:\s*(#[0-9a-fA-F]{3,6})", raw_html)
    accent_ink_hex = m_ink.group(1) if m_ink else ("#0b1220" if active_style == "pitch-dark" else "#ffffff")
    if m_paper and m_accent:
        paper_hex, accent_hex = m_paper.group(1), m_accent.group(1)
        cr_paper = wcag_contrast(accent_hex, paper_hex)
        cr_ink = wcag_contrast(accent_hex, accent_ink_hex)
        lc_paper = apca_lc(accent_hex, paper_hex)
        lc_ink = apca_lc(accent_ink_hex, accent_hex)
        if cr_paper < 4.5 or lc_paper < 60:
            errors.append(f"Contrast fail on paper ({active_style}): --accent ({accent_hex}) on --paper ({paper_hex}) = WCAG {cr_paper:.2f}:1, APCA Lc {lc_paper:.1f}.")
        if cr_ink < 4.5 or lc_ink < 60:
            errors.append(f"Contrast fail on accent: {accent_ink_hex} on --accent ({accent_hex}) = WCAG {cr_ink:.2f}:1, APCA Lc {lc_ink:.1f}.")
    else:
        warnings.append("Could not parse --paper or --accent hex tokens for contrast check.")

    # 7. Deterministic validation of block/region styleOverrides, chart blocks, and declarative motion
    valid_motions = {"none", "fade-up", "stagger", "zoom-in", "slide-left", "pop-kpi"}
    active_paper_hex = m_paper.group(1) if m_paper else None
    if deck_json is not None:
        def _check_motion(m_val: object, scope: str) -> None:
            if m_val is None:
                return
            preset = m_val if isinstance(m_val, str) else (m_val.get("preset") if isinstance(m_val, dict) else None)
            if preset not in valid_motions:
                errors.append(f"{scope}: unsupported motion preset '{preset}' (allowed: {sorted(valid_motions)}).")
        _check_motion(deck_json.get("motion"), "Deck.motion")
        for i, js in enumerate(deck_json.get("slides", []), 1):
            _check_motion(js.get("motion"), f"Slide {i} ({js.get('id', '?')}).motion")
            s_ovr = js.get("styleOverrides")
            if s_ovr is not None:
                if isinstance(s_ovr, dict):
                    for region, rovr in s_ovr.items():
                        _validate_style_overrides(rovr, f"Slide {i} ({js.get('id', '?')}).styleOverrides.{region}", active_paper_hex, errors)
                else:
                    errors.append(f"Slide {i} ({js.get('id', '?')}): slide.styleOverrides must be a region-keyed object.")
            for blk_key in ("blocks", "rightBlocks"):
                for bi, blk in enumerate(js.get(blk_key) or []):
                    if isinstance(blk, dict):
                        if "styleOverrides" in blk and blk["styleOverrides"] is not None:
                            _validate_style_overrides(blk["styleOverrides"], f"Slide {i}.{blk_key}[{bi}]({blk.get('id', '?')})", active_paper_hex, errors)
                        _check_motion(blk.get("motion"), f"Slide {i}.{blk_key}[{bi}].motion")
                        if blk.get("type") == "chart":
                            ct = blk.get("chartType")
                            if ct not in ("bar", "horizontal-bar", "line", "donut"):
                                errors.append(f"Slide {i}.{blk_key}[{bi}]: unsupported chartType '{ct}'.")
                            if not blk.get("labels") or not (blk.get("series") or blk.get("values")):
                                errors.append(f"Slide {i}.{blk_key}[{bi}]: chart block requires labels and series/values.")

    print(f"Validated: {html_path} ({len(slides)} slides, style={active_style}, mode={'exported' if exported else 'editor'})")
    if m_paper and m_accent:
        print(
            f"  Contrast: accent({accent_hex}) on {active_style} paper({paper_hex}) "
            f"= WCAG {cr_paper:.2f}:1 / APCA Lc {lc_paper:.1f}; "
            f"ink({accent_ink_hex}) on accent = WCAG {cr_ink:.2f}:1 / APCA Lc {lc_ink:.1f}"
        )
    for w in warnings:
        print(f"  [WARN] {w}")
    for e in errors:
        print(f"  [FAIL] {e}")

    if errors:
        print(f"RESULT: FAILED ({len(errors)} error(s))")
        return 1
    print("RESULT: PASSED (0 errors)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic HTML PPT validator (WCAG + APCA + .slide contract)")
    parser.add_argument("html_file", type=pathlib.Path)
    parser.add_argument("--json", dest="json_file", type=pathlib.Path, default=None)
    parser.add_argument("--exported", action="store_true", help="Validate as a final exported HTML (must have zero toolbars)")
    parser.add_argument("--max-chars", type=int, default=160, help="Hard limit for visible chars per slide")
    args = parser.parse_args()
    return validate(args.html_file, args.json_file, args.exported, args.max_chars)


if __name__ == "__main__":
    sys.exit(main())
