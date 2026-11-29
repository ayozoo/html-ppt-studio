#!/usr/bin/env python3
"""
Zero-dependency OOXML reference PPTX analyzer for html-ppt-studio (MIT License).

Extracts visual DNA (theme colors, fonts, aspect ratio) and slide-by-slide
structural fingerprints (title, visible text density, tables, images, shapes,
speaker notes, and recommended html-ppt-studio layout mapping) from any existing
.pptx file so the workflow can imitate its narrative pacing and structure
without modifying the original file.

Usage:
  python3 scripts/analyze_reference_pptx.py <reference.pptx> [--json] [--output blueprint.json]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
EMU_PER_INCH = 914400.0


def emu_to_in(val: str | None) -> float | None:
    if not val:
        return None
    try:
        return round(int(val) / EMU_PER_INCH, 3)
    except ValueError:
        return None


def parse_rels(zf: zipfile.ZipFile, rels_path: str) -> dict[str, tuple[str, str]]:
    """Return {rId: (type_suffix, resolved_target)}."""
    if rels_path not in zf.namelist():
        return {}
    base_dir = posixpath.dirname(posixpath.dirname(rels_path))
    root = ET.fromstring(zf.read(rels_path))
    out: dict[str, tuple[str, str]] = {}
    for rel in root.findall("rel:Relationship", NS):
        rid = rel.attrib.get("Id", "")
        rtype = rel.attrib.get("Type", "").rsplit("/", 1)[-1]
        target = rel.attrib.get("Target", "")
        if not target or target.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = posixpath.normpath(posixpath.join(base_dir, target)) if base_dir else posixpath.normpath(target)
        out[rid] = (rtype, resolved)
    return out


def _hex_to_rgb255(h: str) -> tuple[int, int, int]:
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _wcag_contrast(hex1: str, hex2: str) -> float:
    def rel_lum(hc: str) -> float:
        def lin(c255: int) -> float:
            c = c255 / 255.0
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = _hex_to_rgb255(hc)
        return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
    l1, l2 = rel_lum(hex1), rel_lum(hex2)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def _apca_lc(text_hex: str, bg_hex: str) -> float:
    def y_srgb(h: str) -> float:
        r, g, b = _hex_to_rgb255(h)
        y = 0.2126729 * ((r / 255.0) ** 2.4) + 0.7151522 * ((g / 255.0) ** 2.4) + 0.0721750 * ((b / 255.0) ** 2.4)
        return y if y >= 0.022 else y + (0.022 - y) ** 1.414
    yt, yb = y_srgb(text_hex), y_srgb(bg_hex)
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:
        sapc = (yb ** 0.56 - yt ** 0.57) * 1.14
        return 0.0 if sapc < 0.1 else (sapc - 0.027) * 100.0
    sapc = (yb ** 0.65 - yt ** 0.62) * 1.14
    return 0.0 if sapc > -0.1 else abs((sapc + 0.027) * 100.0)


def _darken_until_accessible(accent_hex: str, paper_hex: str) -> str:
    r, g, b = _hex_to_rgb255(accent_hex)
    for step in range(1, 20):
        f = max(0.2, 1.0 - step * 0.05)
        cand = f"#{int(r * f):02x}{int(g * f):02x}{int(b * f):02x}"
        if _wcag_contrast(cand, paper_hex) >= 4.5 and _apca_lc(cand, paper_hex) >= 60 and _wcag_contrast(cand, "#ffffff") >= 4.5 and _apca_lc("#ffffff", cand) >= 60:
            return cand
    return "#1d4ed8"


def extract_theme(zf: zipfile.ZipFile) -> dict:
    theme_files = sorted(n for n in zf.namelist() if re.match(r"ppt/theme/theme\d+\.xml$", n))
    result = {
        "colors": {},
        "fonts": {"major_latin": None, "minor_latin": None, "major_ea": None, "minor_ea": None},
        "recommended_style": "swiss",
        "recommended_accent": "#1d4ed8",
        "recommended_accent_safe": "#1d4ed8",
        "accent_contrast_ok": True,
        "accent_wcag_on_paper": None,
        "accent_apca_on_paper": None,
    }
    if not theme_files:
        return result

    root = ET.fromstring(zf.read(theme_files[0]))
    clr_scheme = root.find(".//a:clrScheme", NS)
    if clr_scheme is not None:
        for slot in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"):
            el = clr_scheme.find(f"a:{slot}", NS)
            if el is None:
                continue
            srgb = el.find("a:srgbClr", NS)
            sys_clr = el.find("a:sysClr", NS)
            if srgb is not None and srgb.attrib.get("val"):
                result["colors"][slot] = "#" + srgb.attrib["val"].lower()
            elif sys_clr is not None and sys_clr.attrib.get("lastClr"):
                result["colors"][slot] = "#" + sys_clr.attrib["lastClr"].lower()

    font_scheme = root.find(".//a:fontScheme", NS)
    if font_scheme is not None:
        maj = font_scheme.find("a:majorFont", NS)
        mnr = font_scheme.find("a:minorFont", NS)
        if maj is not None:
            lat = maj.find("a:latin", NS)
            ea = maj.find("a:ea", NS)
            result["fonts"]["major_latin"] = lat.attrib.get("typeface") if lat is not None else None
            result["fonts"]["major_ea"] = ea.attrib.get("typeface") if ea is not None else None
        if mnr is not None:
            lat = mnr.find("a:latin", NS)
            ea = mnr.find("a:ea", NS)
            result["fonts"]["minor_latin"] = lat.attrib.get("typeface") if lat is not None else None
            result["fonts"]["minor_ea"] = ea.attrib.get("typeface") if ea is not None else None

    major_font = f"{result['fonts']['major_latin'] or ''} {result['fonts']['major_ea'] or ''}".lower()
    if any(k in major_font for k in ("serif", "song", "georgia", "times", "mincho", "garamond")):
        result["recommended_style"] = "magazine"
    elif result["colors"].get("lt1") == "#ffffff" and result["colors"].get("dk1") in ("#000000", "#0a0a0a"):
        result["recommended_style"] = "minimal"
    else:
        result["recommended_style"] = "swiss"

    if result["colors"].get("accent1"):
        result["recommended_accent"] = result["colors"]["accent1"]

    paper_map = {"swiss": "#fafaf8", "magazine": "#f6f2ea", "minimal": "#ffffff"}
    paper_hex = paper_map[result["recommended_style"]]
    acc = result["recommended_accent"]
    cr_p = _wcag_contrast(acc, paper_hex)
    lc_p = _apca_lc(acc, paper_hex)
    cr_w = _wcag_contrast(acc, "#ffffff")
    lc_w = _apca_lc("#ffffff", acc)
    ok = cr_p >= 4.5 and lc_p >= 60 and cr_w >= 4.5 and lc_w >= 60
    result["accent_contrast_ok"] = ok
    result["accent_wcag_on_paper"] = round(cr_p, 2)
    result["accent_apca_on_paper"] = round(lc_p, 1)
    result["recommended_accent_safe"] = acc if ok else _darken_until_accessible(acc, paper_hex)
    return result


def extract_text_from_txbody(tx_body: ET.Element | None) -> list[str]:
    if tx_body is None:
        return []
    lines: list[str] = []
    for p in tx_body.findall("a:p", NS):
        txt = "".join(t.text or "" for t in p.findall(".//a:t", NS)).strip()
        if txt:
            lines.append(txt)
    return lines


def infer_layout(slide_index: int, total_slides: int, title: str, text_boxes: int, tables: list[dict], chars: int, body_lines: list[str]) -> str:
    combined = f"{title} {' '.join(body_lines)}".lower()
    if slide_index == 0:
        return "cover"
    if slide_index == total_slides - 1 and any(k in combined for k in ("roadmap", "milestone", "next", "ask", "decision", "路线", "里程碑", "拍板", "行动", "下一步", "计划")):
        return "timeline-action"
    if tables:
        return "scorecard"
    if any(k in combined for k in ("matrix", "quadrant", "象限", "矩阵")):
        return "matrix-2x2"
    if any(k in combined for k in ("funnel", "漏斗", "转化", "过滤")):
        return "funnel"
    if any(k in combined for k in ("cycle", "loop", "sdlc", "闭环", "循环", "全生命周期")):
        return "cycle-ring"
    if any(k in combined for k in ("kpi", "metric", "progress", "指标", "成熟度", "进度", "红线")):
        return "kpi-stepper"
    if any(k in combined for k in ("flow", "pipeline", "step", "流程", "链路", "步骤")):
        return "process-flow"
    if any(k in combined for k in ("architecture", "layer", "架构", "分层", "底座")):
        return "layered-arch"
    if any(k in combined for k in ("vs", "compare", "contrast", "redaction", "对比", "对照", "脱敏")):
        return "contrast-split"
    if text_boxes >= 3 or len(body_lines) >= 3:
        return "cards-grid"
    return "cards-grid"


def analyze_pptx(path: pathlib.Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Reference PPTX not found: {path}")

    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        slide_size = {"width_in": None, "height_in": None, "aspect_ratio": None}
        ordered_slides: list[str] = []

        if "ppt/presentation.xml" in names:
            pres = ET.fromstring(zf.read("ppt/presentation.xml"))
            sld_sz = pres.find("p:sldSz", NS)
            if sld_sz is not None:
                w = emu_to_in(sld_sz.attrib.get("cx"))
                h = emu_to_in(sld_sz.attrib.get("cy"))
                slide_size["width_in"] = w
                slide_size["height_in"] = h
                if w and h:
                    ratio = round(w / h, 2)
                    slide_size["aspect_ratio"] = "16:9" if abs(ratio - 1.78) < 0.05 else ("4:3" if abs(ratio - 1.33) < 0.05 else f"{ratio}:1")
            pres_rels = parse_rels(zf, "ppt/_rels/presentation.xml.rels")
            for sld_id in pres.findall(".//p:sldIdLst/p:sldId", NS):
                rid = sld_id.attrib.get(f"{{{NS['r']}}}id", "")
                if rid in pres_rels and pres_rels[rid][1] in names:
                    ordered_slides.append(pres_rels[rid][1])

        if not ordered_slides:
            ordered_slides = sorted(
                [n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)],
                key=lambda s: int("".join(c for c in pathlib.Path(s).stem if c.isdigit()) or 0),
            )

        theme = extract_theme(zf)
        slides_blueprint: list[dict] = []
        total_slides = len(ordered_slides)

        for idx, slide_path in enumerate(ordered_slides):
            root = ET.fromstring(zf.read(slide_path))
            rels_path = posixpath.join(posixpath.dirname(slide_path), "_rels", posixpath.basename(slide_path) + ".rels")
            s_rels = parse_rels(zf, rels_path)

            layout_name = None
            notes_text = ""
            for _rid, (rtype, target) in s_rels.items():
                if rtype == "slideLayout" and target in names:
                    lroot = ET.fromstring(zf.read(target))
                    csld = lroot.find("p:cSld", NS)
                    if csld is not None:
                        layout_name = csld.attrib.get("name")
                elif rtype == "notesSlide" and target in names:
                    nroot = ET.fromstring(zf.read(target))
                    n_lines = []
                    for sp in nroot.findall(".//p:sp", NS):
                        ph = sp.find(".//p:nvSpPr/p:nvPr/p:ph", NS)
                        if ph is not None and ph.attrib.get("type") == "sldNum":
                            continue
                        n_lines.extend(extract_text_from_txbody(sp.find("p:txBody", NS)))
                    notes_text = "\n".join(n_lines).strip()

            title = ""
            body_lines: list[str] = []
            text_box_count = 0
            for sp in root.findall(".//p:sp", NS):
                ph = sp.find(".//p:nvSpPr/p:nvPr/p:ph", NS)
                ph_type = ph.attrib.get("type", "") if ph is not None else ""
                lines = extract_text_from_txbody(sp.find("p:txBody", NS))
                if not lines:
                    continue
                if ph_type in ("title", "ctrTitle") and not title:
                    title = " ".join(lines)
                elif ph_type in ("sldNum", "dt", "ftr"):
                    continue
                else:
                    text_box_count += 1
                    body_lines.extend(lines)

            if not title and body_lines:
                title = body_lines[0]
                body_lines = body_lines[1:]

            tables: list[dict] = []
            for tbl in root.findall(".//a:tbl", NS):
                rows = tbl.findall("a:tr", NS)
                cols = len(rows[0].findall("a:tc", NS)) if rows else 0
                tables.append({"rows": len(rows), "cols": cols})

            pic_count = len(root.findall(".//p:pic", NS))
            chart_count = len([g for g in root.findall(".//a:graphicData", NS) if "chart" in (g.attrib.get("uri") or "")])
            visible_chars = len(re.sub(r"\s+", "", title + "".join(body_lines)))
            recommended_layout = infer_layout(idx, total_slides, title, text_box_count, tables, visible_chars, body_lines)

            slides_blueprint.append({
                "index": idx + 1,
                "source_layout": layout_name,
                "title": title,
                "visible_chars": visible_chars,
                "text_boxes": text_box_count,
                "bullet_count": len(body_lines),
                "tables": tables,
                "images": pic_count,
                "charts": chart_count,
                "has_speaker_notes": bool(notes_text),
                "speaker_notes_chars": len(notes_text),
                "recommended_layout": recommended_layout,
                "sample_points": body_lines[:4],
            })

    avg_chars = round(sum(s["visible_chars"] for s in slides_blueprint) / max(1, len(slides_blueprint)))
    return {
        "schemaVersion": "reference-blueprint.1",
        "source_pptx": str(path),
        "slide_size": slide_size,
        "slide_count": total_slides,
        "avg_visible_chars": avg_chars,
        "theme": theme,
        "slides": slides_blueprint,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze a reference .pptx file to extract visual DNA & structural blueprint")
    parser.add_argument("pptx_file", type=pathlib.Path, help="Path to reference .pptx file")
    parser.add_argument("--json", action="store_true", help="Print blueprint JSON to stdout")
    parser.add_argument("--output", dest="output_file", type=pathlib.Path, default=None, help="Write blueprint JSON to file")
    args = parser.parse_args()

    blueprint = analyze_pptx(args.pptx_file)
    encoded = json.dumps(blueprint, ensure_ascii=False, indent=2) + "\n"

    if args.output_file:
        args.output_file.parent.mkdir(parents=True, exist_ok=True)
        args.output_file.write_text(encoded, encoding="utf-8")
        print(f"Wrote reference blueprint to {args.output_file} ({blueprint['slide_count']} slides).")
        return 0

    if args.json:
        print(encoded, end="")
        return 0

    sz = blueprint["slide_size"]
    th = blueprint["theme"]
    print(f"Reference: {blueprint['source_pptx']} ({blueprint['slide_count']} slides, {sz['aspect_ratio']}, avg {blueprint['avg_visible_chars']} chars/slide)")
    print(f"Visual DNA: style={th['recommended_style']} accent={th['recommended_accent']} fonts={th['fonts']['major_latin']}/{th['fonts']['major_ea']}")
    for s in blueprint["slides"]:
        print(f"  [{s['index']:02d}] {s['recommended_layout']:16s} | {s['visible_chars']:3d} chars | boxes={s['text_boxes']} tbl={len(s['tables'])} img={s['images']} notes={'Y' if s['has_speaker_notes'] else 'N'} | {s['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
