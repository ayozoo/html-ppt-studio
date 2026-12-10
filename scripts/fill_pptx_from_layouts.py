#!/usr/bin/env python3
"""
Corporate .pptx slot-filling exporter (MIT License, zero-dependency OOXML fallback).
Implements ECMA-376 OOXML placeholder-slot mapping and native slide/notes generation:
  1) --emit-mapping: Zero-dependency mode that inspects a corporate .pptx/.potx
     and writes a starter slot-mapping.json listing layout indices and placeholder idx.
  2) Fill mode: Loads the corporate .pptx master, populates placeholders by idx
     from slides.json, writes speakerNotes into native PowerPoint notes slides,
     and saves an editable .pptx. Uses python-pptx when available, or falls back
     to a built-in zero-dependency OOXML packager.

Usage:
  # Step 1: Generate a starter slot mapping (zero external dependencies)
  python3 scripts/fill_pptx_from_layouts.py --template company.pptx --emit-mapping slot-mapping.json

  # Step 2: Export native editable .pptx from slides.json + company template
  python3 scripts/fill_pptx_from_layouts.py --template company.pptx --json slides.json --output deck.pptx [--mapping slot-mapping.json]
"""
from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from inspect_pptx_layouts import inspect_pptx

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

SLIDE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
LAYOUT_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout"
NOTES_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"
SLIDE_CT = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
NOTES_CT = "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"


def build_starter_mapping(template_path: pathlib.Path) -> dict:
    info = inspect_pptx(template_path)
    layouts = info.get("layouts", [])

    def pick_layout(prefer_types: set[str], fallback_idx: int, min_body: int = 1) -> dict:
        for lay in layouts:
            types = [p["type"] for p in lay["placeholders"]]
            body_cnt = sum(1 for t in types if t in ("body", "obj"))
            if prefer_types.issubset(set(types)) and body_cnt >= min_body:
                return lay
        return layouts[min(fallback_idx, len(layouts) - 1)] if layouts else {"layout_index": 0, "name": "Default", "placeholders": []}

    cover_lay = pick_layout({"ctrTitle", "subTitle"}, 0, min_body=0)
    content_lay = pick_layout({"title", "body"}, min(1, max(0, len(layouts) - 1)), min_body=1)
    two_col_lay = pick_layout({"title", "body"}, content_lay["layout_index"], min_body=2)

    def idx_list(lay: dict, candidates: tuple[str, ...]) -> list[int]:
        return [p["idx"] for p in lay.get("placeholders", []) if p.get("type") in candidates]

    def first_idx(lay: dict, candidates: tuple[str, ...], default: int) -> int:
        found = idx_list(lay, candidates)
        return found[0] if found else default

    two_bodies = idx_list(two_col_lay, ("body", "obj"))
    two_col_cfg = {
        "layout_index": two_col_lay["layout_index"],
        "title_idx": first_idx(two_col_lay, ("title", "ctrTitle"), 0),
        "left_body_idx": two_bodies[0] if len(two_bodies) >= 1 else 1,
        "right_body_idx": two_bodies[1] if len(two_bodies) >= 2 else (two_bodies[0] if two_bodies else 1),
    }

    return {
        "template": str(template_path),
        "slide_size": info.get("slide_size"),
        "default_layout": {
            "layout_index": content_lay["layout_index"],
            "title_idx": first_idx(content_lay, ("title", "ctrTitle"), 0),
            "body_idx": first_idx(content_lay, ("body", "obj", "subTitle"), 1),
        },
        "by_layout": {
            "cover": {
                "layout_index": cover_lay["layout_index"],
                "title_idx": first_idx(cover_lay, ("ctrTitle", "title"), 0),
                "subtitle_idx": first_idx(cover_lay, ("subTitle", "body"), 1),
            },
            "kpi-stepper": two_col_cfg,
            "funnel": two_col_cfg,
            "matrix-2x2": two_col_cfg,
            "contrast-split": two_col_cfg,
        },
        "available_layouts": [
            {
                "layout_index": lay["layout_index"],
                "name": lay["name"],
                "file": lay["file"],
                "placeholders": [
                    {"idx": p["idx"], "type": p["type"], "name": p["name"]}
                    for p in lay["placeholders"]
                ],
            }
            for lay in layouts
        ],
    }


def _summarize_blocks(blocks: list[dict]) -> list[str]:
    out: list[str] = []
    for blk in blocks or []:
        title = blk.get("title", "")
        kind = blk.get("type", "")
        if kind == "text":
            out.append(f"{title}：{blk.get('text', '')}".strip("："))
        elif kind == "image":
            alt = blk.get("alt") or "配图"
            out.append(f"[图示] {title}（{alt}）".strip())
        elif kind == "swimlane":
            lanes = " → ".join(f"{ln.get('role', '')}({ln.get('task', '')})" for ln in blk.get("lanes", []))
            ret = blk.get("return")
            ret_txt = f"；回退：{ret.get('label', '')}" if isinstance(ret, dict) and ret.get("label") else ""
            out.append(f"{title}：{lanes}{ret_txt}".strip("："))
        elif kind == "chart":
            labels = blk.get("labels") or []
            unit = blk.get("unit") or ""
            raw_series = blk.get("series") or ([{"name": "数值", "data": blk.get("values") or []}] if blk.get("values") else [])
            if raw_series:
                first_data = raw_series[0].get("data") or []
                pairs = " / ".join(f"{lb}:{val}{unit}" for lb, val in zip(labels, first_data))
                out.append(f"[图表·{blk.get('chartType', 'bar')}] {title}：{pairs}".strip("："))
    return [ln for ln in out if ln.strip()]


def summarize_slide_columns(slide: dict) -> tuple[list[str], list[str]]:
    """Split two-column layouts into (left_lines, right_lines) when mapped to a Two-Content master."""
    layout = slide.get("layout", "")
    if layout == "kpi-stepper":
        left = [f"{k.get('value', '')} — {k.get('label', '')}" for k in slide.get("kpis", [])]
        if slide.get("boundaryNote"):
            left.append(f"注：{slide['boundaryNote']}")
        right = [f"步骤 {st.get('step', '')}：{st.get('title', '')}（{st.get('status', '')}）" for st in slide.get("stepper", [])]
        return left, right
    if layout == "funnel":
        left = [f"{st.get('label', '')}：{st.get('value', '')}（{st.get('rate', '')}）" for st in slide.get("stages", [])]
        right = [f"{ins.get('title', '')}：{ins.get('desc', '')}" for ins in slide.get("insights", [])]
        return left, right
    if layout == "matrix-2x2":
        quads = slide.get("quadrants", [])
        left = [f"[{q.get('tag', '')}] {q.get('title', '')}：{' / '.join(q.get('items', []))}" for q in quads[:2]]
        right = [f"[{q.get('tag', '')}] {q.get('title', '')}：{' / '.join(q.get('items', []))}" for q in quads[2:]]
        if slide.get("takeaway"):
            right.append(f"结论：{slide['takeaway']}")
        return left, right
    if layout == "contrast-split":
        lp = slide.get("leftPanel") or slide.get("redaction") or {}
        left = []
        if lp.get("title"):
            left.append(str(lp["title"]))
        col_a = lp.get("colA") or lp.get("redacted") or []
        col_b = lp.get("colB") or lp.get("preserved") or []
        if col_a:
            left.append(f"{lp.get('colALabel') or '现状'}：{' / '.join(col_a)}")
        if col_b:
            left.append(f"{lp.get('colBLabel') or '目标'}：{' / '.join(col_b)}")
        if "rightBlocks" in slide:
            right = _summarize_blocks(slide.get("rightBlocks") or [])
        else:
            right = [
                f"{a.get('rank') or f'{i+1:02d}'} {a.get('title') or a.get('level', '')}：{a.get('desc', '')}"
                for i, a in enumerate(slide.get("rightItems") or slide.get("assets") or [])
            ]
        return left, right
    all_lines = summarize_slide_bullets(slide)
    return all_lines, []


def summarize_slide_bullets(slide: dict) -> list[str]:
    """Convert any structured slide JSON layout into concise bullet lines for PPTX placeholders."""
    layout = slide.get("layout", "")
    lines: list[str] = []

    if layout == "cover":
        if slide.get("subtitle"):
            lines.append(str(slide["subtitle"]))
        for p in slide.get("pillars", []):
            lines.append(f"{p.get('code', '')} — {p.get('label', '')}".strip(" —"))
    elif layout == "cards-grid":
        for c in slide.get("cards") or slide.get("pains") or []:
            badge = c.get("badge") or c.get("freq") or c.get("code") or ""
            prefix = f"[{badge}] " if badge else ""
            lines.append(f"{prefix}{c.get('title', '')}：{c.get('desc') or c.get('impact', '')}".strip("："))
    elif layout == "layered-arch":
        for l in slide.get("layers", []):
            tags = "、".join(l.get("tags") or [])
            tag_txt = f"（{tags}）" if tags else ""
            lines.append(f"[{l.get('badge', '')}] {l.get('title', '')}：{l.get('desc', '')}{tag_txt}".strip())
        if slide.get("flowBar"):
            lines.append("链路：" + " → ".join(slide["flowBar"]))
    elif layout == "contrast-split":
        left, right = summarize_slide_columns(slide)
        lines.extend(left)
        lines.extend(right)
    elif layout == "compose":
        lines.extend(_summarize_blocks(slide.get("blocks") or []))
    elif layout == "process-flow":
        for st in slide.get("steps", []):
            lines.append(f"{st.get('code', '')}：{st.get('desc', '')}")
        badges = [b.get("text", "") for b in slide.get("badges", []) if b.get("text")]
        if badges:
            lines.append("关键要点：" + " | ".join(badges))
    elif layout == "kpi-stepper":
        for k in slide.get("kpis", []):
            lines.append(f"{k.get('value', '')} — {k.get('label', '')}")
        for st in slide.get("stepper", []):
            lines.append(f"步骤 {st.get('step', '')}：{st.get('title', '')}（{st.get('status', '')}）")
    elif layout == "cycle-ring":
        for st in slide.get("stages", []):
            mark = "★ " if st.get("active") else ""
            lines.append(f"{st.get('n', '')} {st.get('title', '')}：{mark}{st.get('scope', '')}")
        if slide.get("banner"):
            lines.append(str(slide["banner"]))
    elif layout == "matrix-2x2":
        for q in slide.get("quadrants", []):
            items = " / ".join(q.get("items", []))
            lines.append(f"[{q.get('tag', '')}] {q.get('title', '')}：{items}")
        if slide.get("takeaway"):
            lines.append(f"结论：{slide['takeaway']}")
    elif layout == "funnel":
        for st in slide.get("stages", []):
            lines.append(f"{st.get('label', '')}：{st.get('value', '')}（{st.get('rate', '')}）")
        for ins in slide.get("insights", []):
            lines.append(f"洞察 · {ins.get('title', '')}：{ins.get('desc', '')}")
    elif layout == "scorecard":
        opts = [o.get("name", "") for o in slide.get("options", [])]
        for row in slide.get("rows", []):
            vals = " | ".join(f"{o}: {v}" for o, v in zip(opts, row.get("values", [])))
            lines.append(f"{row.get('metric', '')} — {vals}")
        if slide.get("verdict"):
            lines.append(f"建议：{slide['verdict']}")
    elif layout == "timeline-action":
        for p in slide.get("phases", []):
            tags = "、".join(p.get("tags", []))
            lines.append(f"{p.get('num', '')} {p.get('name', '')}（{tags}）")
        for a in slide.get("asks", []):
            lines.append(f"行动 {a.get('num', '')} · {a.get('label', '')}：{a.get('detail', '')}")
    else:
        for key in ("subtitle", "banner", "takeaway", "verdict"):
            if slide.get(key):
                lines.append(str(slide[key]))

    return [ln for ln in lines if ln.strip()]


def format_speaker_notes(slide: dict) -> str:
    sn = slide.get("speakerNotes") or {}
    parts: list[str] = []
    if sn.get("purpose"):
        parts.append(f"【本页目的】\n{sn['purpose']}")
    talk = sn.get("talk")
    if isinstance(talk, list) and talk:
        parts.append("【口播要点】\n" + "\n".join(f"- {t}" for t in talk))
    if sn.get("transition"):
        parts.append(f"【下一页过渡】\n{sn['transition']}")
    return "\n\n".join(parts)


PPTX_FONT_MAP = {"sans": "PingFang SC", "serif": "Songti SC", "mono": "SF Mono"}
PPTX_ALIGN_MAP = {"left": "l", "center": "ctr", "right": "r"}
EMU_PER_PX = 9525


def _norm_hex6(val: str | None, fallback: str) -> str:
    if isinstance(val, str):
        h = val.strip().lstrip("#")
        if len(h) == 3 and all(c in "0123456789abcdefABCDEF" for c in h):
            return "".join(c * 2 for c in h).upper()
        if len(h) == 6 and all(c in "0123456789abcdefABCDEF" for c in h):
            return h.upper()
    return fallback


def set_placeholder_text(slide_obj, ph_idx: int, lines: list[str], overrides: dict | None = None) -> bool:
    ovr = overrides if isinstance(overrides, dict) else {}
    for ph in slide_obj.placeholders:
        if ph.placeholder_format.idx == ph_idx:
            tf = ph.text_frame
            tf.clear()
            for i, line in enumerate(lines):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.text = line
                if ovr:
                    try:
                        from pptx.dml.color import RGBColor  # type: ignore
                        from pptx.enum.text import PP_ALIGN  # type: ignore
                        from pptx.util import Pt  # type: ignore
                        al = ovr.get("align")
                        if al in ("left", "center", "right"):
                            p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[al]
                        lh = ovr.get("lineHeight")
                        if isinstance(lh, (int, float)) and not isinstance(lh, bool) and 1.0 <= lh <= 2.5:
                            p.line_spacing = float(lh)
                        for run in p.runs:
                            ff = ovr.get("fontFamily")
                            if ff in PPTX_FONT_MAP:
                                run.font.name = PPTX_FONT_MAP[ff]
                            fs = ovr.get("fontSize")
                            if isinstance(fs, (int, float)) and not isinstance(fs, bool) and 10 <= fs <= 96:
                                run.font.size = Pt(max(8, round(fs * 0.75)))
                            if isinstance(ovr.get("bold"), bool):
                                run.font.bold = ovr["bold"]
                            if isinstance(ovr.get("italic"), bool):
                                run.font.italic = ovr["italic"]
                            hx = _norm_hex6(ovr.get("color"), "")
                            if hx:
                                run.font.color.rgb = RGBColor.from_string(hx)
                    except Exception:
                        pass
            ox = ovr.get("offsetX")
            oy = ovr.get("offsetY")
            if isinstance(ox, (int, float)) and not isinstance(ox, bool) and -480 <= ox <= 480:
                ph.left = int(ph.left) + int(round(ox * EMU_PER_PX))
            if isinstance(oy, (int, float)) and not isinstance(oy, bool) and -480 <= oy <= 480:
                ph.top = int(ph.top) + int(round(oy * EMU_PER_PX))
            return True
    return False


def _xml_esc(text: str) -> str:
    return html.escape(text, quote=True)


def _build_ooxml_paragraphs(lines: list[str], font_size_pt: int, bold: bool = False, color_hex: str = "111418", bullet: bool = False, overrides: dict | None = None) -> str:
    ovr = overrides if isinstance(overrides, dict) else {}
    fs = ovr.get("fontSize")
    if isinstance(fs, (int, float)) and not isinstance(fs, bool) and 10 <= fs <= 96:
        font_size_pt = max(8, round(fs * 0.75))
    if isinstance(ovr.get("bold"), bool):
        bold = ovr["bold"]
    italic = bool(ovr.get("italic")) if isinstance(ovr.get("italic"), bool) else False
    color_hex = _norm_hex6(ovr.get("color"), color_hex)
    typeface = PPTX_FONT_MAP.get(ovr.get("fontFamily"), "PingFang SC")
    algn = PPTX_ALIGN_MAP.get(ovr.get("align"))
    lh = ovr.get("lineHeight")
    ln_spc = f'<a:lnSpc><a:spcPct val="{int(round(float(lh) * 100000))}"/></a:lnSpc>' if isinstance(lh, (int, float)) and not isinstance(lh, bool) and 1.0 <= lh <= 2.5 else ""

    sz = font_size_pt * 100
    b_attr = ' b="1"' if bold else ""
    i_attr = ' i="1"' if italic else ""
    algn_attr = f' algn="{algn}"' if algn else ""
    paras = []
    for ln in lines:
        if bullet:
            ppr = f'<a:pPr marL="228600" indent="-228600"{algn_attr}>{ln_spc}<a:buChar char="•"/></a:pPr>'
        else:
            ppr = f'<a:pPr{algn_attr}>{ln_spc}</a:pPr>' if (algn_attr or ln_spc) else "<a:pPr/>"
        paras.append(
            f'<a:p>{ppr}<a:r><a:rPr lang="zh-CN" sz="{sz}"{b_attr}{i_attr} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
            f'<a:latin typeface="{_xml_esc(typeface)}"/><a:ea typeface="{_xml_esc(typeface)}"/>'
            f'</a:rPr><a:t>{_xml_esc(ln)}</a:t></a:r></a:p>'
        )
    return "".join(paras) or "<a:p><a:endParaRPr lang=\"zh-CN\"/></a:p>"


def _extract_layout_placeholder_boxes(zf: zipfile.ZipFile, layout_file: str) -> dict[int, dict]:
    root = ET.fromstring(zf.read(layout_file))
    ns = {"p": P_NS, "a": A_NS}
    boxes: dict[int, dict] = {}
    for sp in root.findall(".//p:sp", ns):
        ph = sp.find(".//p:nvSpPr/p:nvPr/p:ph", ns)
        if ph is None:
            continue
        idx = int(ph.attrib["idx"]) if "idx" in ph.attrib and ph.attrib["idx"].isdigit() else 0
        ph_type = ph.attrib.get("type", "body")
        c_nv = sp.find(".//p:nvSpPr/p:cNvPr", ns)
        xfrm = sp.find(".//p:spPr/a:xfrm", ns)
        off = xfrm.find("a:off", ns) if xfrm is not None else None
        ext = xfrm.find("a:ext", ns) if xfrm is not None else None
        boxes[idx] = {
            "idx": idx,
            "type": ph_type,
            "name": c_nv.attrib.get("name", f"Placeholder {idx}") if c_nv is not None else f"Placeholder {idx}",
            "x": off.attrib.get("x", "685800") if off is not None else "685800",
            "y": off.attrib.get("y", "1371600") if off is not None else "1371600",
            "cx": ext.attrib.get("cx", "10820400") if ext is not None else "10820400",
            "cy": ext.attrib.get("cy", "4572000") if ext is not None else "4572000",
        }
    return boxes


def _make_ooxml_slide(shapes_xml: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<p:sld xmlns:a="{A_NS}" xmlns:r="{R_NS}" xmlns:p="{P_NS}">'
        '<p:cSld><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        f'{shapes_xml}'
        '</p:spTree></p:cSld>'
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        '</p:sld>'
    ).encode("utf-8")


def _make_ooxml_notes(notes_text: str) -> bytes:
    paras = _build_ooxml_paragraphs(notes_text.splitlines(), font_size_pt=12, color_hex="222222", bullet=False)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<p:notes xmlns:a="{A_NS}" xmlns:r="{R_NS}" xmlns:p="{P_NS}">'
        '<p:cSld><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
        '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>'
        f'<p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp>'
        '</p:spTree></p:cSld>'
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        '</p:notes>'
    ).encode("utf-8")


def fill_pptx_ooxml_fallback(template_path: pathlib.Path, json_path: pathlib.Path, output_path: pathlib.Path, mapping_path: pathlib.Path | None) -> int:
    """Zero-dependency OOXML slot-filler that preserves the corporate template's master, theme & layouts."""
    deck = json.loads(json_path.read_text(encoding="utf-8"))
    info = inspect_pptx(template_path)
    mapping = json.loads(mapping_path.read_text(encoding="utf-8")) if mapping_path else build_starter_mapping(template_path)

    layouts = info.get("layouts", [])
    default_cfg = mapping.get("default_layout", {"layout_index": 1, "title_idx": 0, "body_idx": 1})
    by_layout = mapping.get("by_layout", {})
    slides_data = deck.get("slides", [])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(template_path, "r") as zin:
        # Strip any pre-existing sample slides from the master template
        kept_entries = {}
        for item in zin.infolist():
            n = item.filename
            if n.startswith("ppt/slides/") or n.startswith("ppt/notesSlides/"):
                continue
            kept_entries[n] = zin.read(n)

        layout_boxes = {lay["layout_index"]: _extract_layout_placeholder_boxes(zin, lay["file"]) for lay in layouts}

    # Prepare presentation.xml, presentation.xml.rels, and [Content_Types].xml
    pres_rels_root = ET.fromstring(kept_entries["ppt/_rels/presentation.xml.rels"])
    for rel in list(pres_rels_root):
        if rel.attrib.get("Type") == SLIDE_REL_TYPE:
            pres_rels_root.remove(rel)
    existing_rids = [int(m.group(1)) for rel in pres_rels_root for m in [re.match(r"rId(\d+)$", rel.attrib.get("Id", ""))] if m]
    next_rid = (max(existing_rids) if existing_rids else 0) + 1

    ct_root = ET.fromstring(kept_entries["[Content_Types].xml"])
    for ov in list(ct_root):
        pn = ov.attrib.get("PartName", "")
        if pn.startswith("/ppt/slides/") or pn.startswith("/ppt/notesSlides/"):
            ct_root.remove(ov)

    pres_root = ET.fromstring(kept_entries["ppt/presentation.xml"])
    sld_id_lst = pres_root.find(f"{{{P_NS}}}sldIdLst")
    if sld_id_lst is None:
        sld_id_lst = ET.SubElement(pres_root, f"{{{P_NS}}}sldIdLst")
    else:
        for ch in list(sld_id_lst):
            sld_id_lst.remove(ch)

    new_files: dict[str, bytes] = {}
    for i, s in enumerate(slides_data, 1):
        lay_key = s.get("layout", "")
        cfg = by_layout.get(lay_key, default_cfg)
        lay_idx = min(int(cfg.get("layout_index", 0)), len(layouts) - 1)
        lay_file = layouts[lay_idx]["file"]
        boxes = layout_boxes.get(lay_idx, {})

        s_ovr = s.get("styleOverrides") if isinstance(s.get("styleOverrides"), dict) else {}
        title_ovr = s_ovr.get("title") if isinstance(s_ovr.get("title"), dict) else None
        body_ovr = s_ovr.get("body") if isinstance(s_ovr.get("body"), dict) else (s_ovr.get("subtitle") if lay_key == "cover" and isinstance(s_ovr.get("subtitle"), dict) else None)

        def make_ph_shape(sp_id: int, ph_idx: int, lines: list[str], is_title: bool, overrides: dict | None = None) -> str:
            b = boxes.get(ph_idx) or next(iter(boxes.values()), {"idx": ph_idx, "type": "title" if is_title else "body", "name": "Text", "x": "685800", "y": "685800", "cx": "10820400", "cy": "914400"})
            ph_type_attr = f' type="{_xml_esc(b["type"])}"' if b.get("type") else ""
            ph_idx_attr = f' idx="{b["idx"]}"' if b["idx"] != 0 or b.get("type") == "body" else ""
            ovr = overrides if isinstance(overrides, dict) else {}
            bx = int(b["x"]) + (int(round(ovr["offsetX"] * EMU_PER_PX)) if isinstance(ovr.get("offsetX"), (int, float)) and not isinstance(ovr.get("offsetX"), bool) and -480 <= ovr["offsetX"] <= 480 else 0)
            by = int(b["y"]) + (int(round(ovr["offsetY"] * EMU_PER_PX)) if isinstance(ovr.get("offsetY"), (int, float)) and not isinstance(ovr.get("offsetY"), bool) and -480 <= ovr["offsetY"] <= 480 else 0)
            paras = _build_ooxml_paragraphs(
                lines,
                font_size_pt=32 if (is_title and lay_key == "cover") else (24 if is_title else 15),
                bold=is_title,
                color_hex="102A7A" if is_title else "1F2937",
                bullet=not is_title and lay_key != "cover",
                overrides=ovr,
            )
            return (
                f'<p:sp><p:nvSpPr><p:cNvPr id="{sp_id}" name="{_xml_esc(b["name"])}"/>'
                f'<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
                f'<p:nvPr><p:ph{ph_type_attr}{ph_idx_attr}/></p:nvPr></p:nvSpPr>'
                f'<p:spPr><a:xfrm><a:off x="{bx}" y="{by}"/><a:ext cx="{b["cx"]}" cy="{b["cy"]}"/></a:xfrm></p:spPr>'
                f'<p:txBody><a:bodyPr wrap="square" rtlCol="0"/><a:lstStyle/>{paras}</p:txBody></p:sp>'
            )

        shapes: list[str] = []
        sp_id = 2
        title_text = str(s.get("title", "")).strip()
        if title_text:
            shapes.append(make_ph_shape(sp_id, int(cfg.get("title_idx", 0)), [title_text], is_title=True, overrides=title_ovr))
            sp_id += 1

        if "left_body_idx" in cfg and "right_body_idx" in cfg and cfg["left_body_idx"] != cfg["right_body_idx"]:
            left_lines, right_lines = summarize_slide_columns(s)
            if left_lines:
                shapes.append(make_ph_shape(sp_id, int(cfg["left_body_idx"]), left_lines, is_title=False, overrides=body_ovr))
                sp_id += 1
            if right_lines:
                shapes.append(make_ph_shape(sp_id, int(cfg["right_body_idx"]), right_lines, is_title=False, overrides=body_ovr))
                sp_id += 1
        else:
            bullets = summarize_slide_bullets(s)
            target_body_idx = cfg.get("subtitle_idx") if lay_key == "cover" and "subtitle_idx" in cfg else cfg.get("body_idx", 1)
            if bullets and target_body_idx is not None:
                shapes.append(make_ph_shape(sp_id, int(target_body_idx), bullets, is_title=False, overrides=body_ovr))
                sp_id += 1

        slide_part = f"ppt/slides/slide{i}.xml"
        slide_rels_part = f"ppt/slides/_rels/slide{i}.xml.rels"
        new_files[slide_part] = _make_ooxml_slide("".join(shapes))

        rel_layout_target = "../" + lay_file[len("ppt/"):]
        rels_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<Relationships xmlns="{REL_NS}">'
            f'<Relationship Id="rId1" Type="{LAYOUT_REL_TYPE}" Target="{rel_layout_target}"/>'
        )
        notes_text = format_speaker_notes(s)
        if notes_text:
            notes_part = f"ppt/notesSlides/notesSlide{i}.xml"
            notes_rels_part = f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels"
            new_files[notes_part] = _make_ooxml_notes(notes_text)
            new_files[notes_rels_part] = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                f'<Relationships xmlns="{REL_NS}">'
                f'<Relationship Id="rId1" Type="{SLIDE_REL_TYPE}" Target="../slides/slide{i}.xml"/>'
                '</Relationships>'
            ).encode("utf-8")
            rels_xml += f'<Relationship Id="rId2" Type="{NOTES_REL_TYPE}" Target="../notesSlides/notesSlide{i}.xml"/>'
            ET.SubElement(ct_root, f"{{{CT_NS}}}Override", {"PartName": f"/{notes_part}", "ContentType": NOTES_CT})

        rels_xml += "</Relationships>"
        new_files[slide_rels_part] = rels_xml.encode("utf-8")

        rid = f"rId{next_rid}"
        next_rid += 1
        ET.SubElement(pres_rels_root, f"{{{REL_NS}}}Relationship", {"Id": rid, "Type": SLIDE_REL_TYPE, "Target": f"slides/slide{i}.xml"})
        ET.SubElement(sld_id_lst, f"{{{P_NS}}}sldId", {"id": str(255 + i), f"{{{R_NS}}}id": rid})
        ET.SubElement(ct_root, f"{{{CT_NS}}}Override", {"PartName": f"/{slide_part}", "ContentType": SLIDE_CT})

    ET.register_namespace("", CT_NS)
    kept_entries["[Content_Types].xml"] = ET.tostring(ct_root, encoding="utf-8", xml_declaration=True)
    ET.register_namespace("", REL_NS)
    kept_entries["ppt/_rels/presentation.xml.rels"] = ET.tostring(pres_rels_root, encoding="utf-8", xml_declaration=True)
    ET.register_namespace("p", P_NS)
    ET.register_namespace("a", A_NS)
    ET.register_namespace("r", R_NS)
    kept_entries["ppt/presentation.xml"] = ET.tostring(pres_root, encoding="utf-8", xml_declaration=True)

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in kept_entries.items():
            zout.writestr(name, data)
        for name, data in new_files.items():
            zout.writestr(name, data)

    print(f"Exported native PPTX (zero-dependency OOXML engine): {output_path} ({len(slides_data)} slides)")
    return 0


def fill_pptx(template_path: pathlib.Path, json_path: pathlib.Path, output_path: pathlib.Path, mapping_path: pathlib.Path | None) -> int:
    try:
        from pptx import Presentation  # type: ignore
    except ImportError:
        return fill_pptx_ooxml_fallback(template_path, json_path, output_path, mapping_path)

    deck = json.loads(json_path.read_text(encoding="utf-8"))
    mapping = json.loads(mapping_path.read_text(encoding="utf-8")) if mapping_path else build_starter_mapping(template_path)

    prs = Presentation(str(template_path))
    default_cfg = mapping.get("default_layout", {"layout_index": 1, "title_idx": 0, "body_idx": 1})
    by_layout = mapping.get("by_layout", {})

    for s in deck.get("slides", []):
        lay_key = s.get("layout", "")
        cfg = by_layout.get(lay_key, default_cfg)
        lay_idx = min(int(cfg.get("layout_index", 0)), len(prs.slide_layouts) - 1)
        slide_obj = prs.slides.add_slide(prs.slide_layouts[lay_idx])

        s_ovr = s.get("styleOverrides") if isinstance(s.get("styleOverrides"), dict) else {}
        title_ovr = s_ovr.get("title") if isinstance(s_ovr.get("title"), dict) else None
        body_ovr = s_ovr.get("body") if isinstance(s_ovr.get("body"), dict) else (s_ovr.get("subtitle") if lay_key == "cover" and isinstance(s_ovr.get("subtitle"), dict) else None)

        title_text = str(s.get("title", "")).strip()
        if title_text:
            set_placeholder_text(slide_obj, int(cfg.get("title_idx", 0)), [title_text], overrides=title_ovr)

        if "left_body_idx" in cfg and "right_body_idx" in cfg and cfg["left_body_idx"] != cfg["right_body_idx"]:
            left_lines, right_lines = summarize_slide_columns(s)
            if left_lines:
                set_placeholder_text(slide_obj, int(cfg["left_body_idx"]), left_lines, overrides=body_ovr)
            if right_lines:
                set_placeholder_text(slide_obj, int(cfg["right_body_idx"]), right_lines, overrides=body_ovr)
        else:
            bullets = summarize_slide_bullets(s)
            target_body_idx = cfg.get("subtitle_idx") if lay_key == "cover" and "subtitle_idx" in cfg else cfg.get("body_idx", 1)
            if bullets and target_body_idx is not None:
                set_placeholder_text(slide_obj, int(target_body_idx), bullets, overrides=body_ovr)

        notes_text = format_speaker_notes(s)
        if notes_text:
            slide_obj.notes_slide.notes_text_frame.text = notes_text

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    print(f"Exported native PPTX (python-pptx): {output_path} ({len(deck.get('slides', []))} slides)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Fill corporate .pptx template placeholders from slides.json")
    parser.add_argument("--template", type=pathlib.Path, required=True, help="Corporate .pptx or .potx template")
    parser.add_argument("--emit-mapping", type=pathlib.Path, default=None, help="Write starter slot-mapping.json (zero dependencies)")
    parser.add_argument("--json", dest="json_file", type=pathlib.Path, default=None, help="Input slides.json")
    parser.add_argument("--mapping", type=pathlib.Path, default=None, help="Optional slot-mapping.json")
    parser.add_argument("--output", type=pathlib.Path, default=None, help="Output .pptx path")
    args = parser.parse_args()

    if args.emit_mapping:
        mapping = build_starter_mapping(args.template)
        args.emit_mapping.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote starter slot mapping: {args.emit_mapping} ({len(mapping.get('available_layouts', []))} layouts)")
        return 0

    if not args.json_file or not args.output:
        parser.error("Provide either --emit-mapping <path> OR both --json <slides.json> and --output <out.pptx>.")

    return fill_pptx(args.template, args.json_file, args.output, args.mapping)


if __name__ == "__main__":
    sys.exit(main())
