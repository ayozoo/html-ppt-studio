#!/usr/bin/env python3
"""
Zero-dependency OOXML inspector for corporate .pptx / .potx templates (MIT License).
Parses standard ECMA-376 OOXML slide dimensions, every slideLayout name, placeholder idx, type, and
bounding coordinates (left, top, width, height in inches) directly from OOXML
without requiring external packages.

Usage:
  python3 scripts/inspect_pptx_layouts.py <template.pptx> [--json]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import xml.etree.ElementTree as ET
import zipfile

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
EMU_PER_INCH = 914400.0


def emu_to_in(val: str | None) -> float | None:
    if val is None:
        return None
    try:
        return round(int(val) / EMU_PER_INCH, 3)
    except ValueError:
        return None


def inspect_pptx(path: pathlib.Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Template not found: {path}")

    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        slide_size = {"width_in": None, "height_in": None}
        if "ppt/presentation.xml" in names:
            pres = ET.fromstring(zf.read("ppt/presentation.xml"))
            sld_sz = pres.find("p:sldSz", NS)
            if sld_sz is not None:
                slide_size["width_in"] = emu_to_in(sld_sz.attrib.get("cx"))
                slide_size["height_in"] = emu_to_in(sld_sz.attrib.get("cy"))

        layout_files = sorted(
            [n for n in names if n.startswith("ppt/slideLayouts/slideLayout") and n.endswith(".xml")],
            key=lambda s: int("".join(c for c in pathlib.Path(s).stem if c.isdigit()) or 0),
        )

        layouts = []
        for idx, lf in enumerate(layout_files):
            root = ET.fromstring(zf.read(lf))
            c_sld = root.find("p:cSld", NS)
            layout_name = c_sld.attrib.get("name", f"Layout-{idx}") if c_sld is not None else f"Layout-{idx}"

            placeholders = []
            for sp in root.findall(".//p:sp", NS):
                ph = sp.find(".//p:nvSpPr/p:nvPr/p:ph", NS)
                if ph is None:
                    continue
                c_nv = sp.find(".//p:nvSpPr/p:cNvPr", NS)
                xfrm = sp.find(".//p:spPr/a:xfrm", NS)
                off = xfrm.find("a:off", NS) if xfrm is not None else None
                ext = xfrm.find("a:ext", NS) if xfrm is not None else None
                placeholders.append({
                    "idx": int(ph.attrib["idx"]) if "idx" in ph.attrib and ph.attrib["idx"].isdigit() else 0,
                    "type": ph.attrib.get("type", "body"),
                    "name": c_nv.attrib.get("name", "") if c_nv is not None else "",
                    "left_in": emu_to_in(off.attrib.get("x")) if off is not None else None,
                    "top_in": emu_to_in(off.attrib.get("y")) if off is not None else None,
                    "width_in": emu_to_in(ext.attrib.get("cx")) if ext is not None else None,
                    "height_in": emu_to_in(ext.attrib.get("cy")) if ext is not None else None,
                })

            layouts.append({
                "layout_index": idx,
                "file": lf,
                "name": layout_name,
                "placeholders": placeholders,
            })

    return {
        "template": str(path),
        "slide_size": slide_size,
        "layout_count": len(layouts),
        "layouts": layouts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect .pptx/.potx slide layouts and placeholder slots")
    parser.add_argument("template", type=pathlib.Path, help="Path to .pptx or .potx file")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    result = inspect_pptx(args.template)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    sz = result["slide_size"]
    print(f"Template: {result['template']} ({sz['width_in']}\" x {sz['height_in']}\", {result['layout_count']} layouts)")
    for lay in result["layouts"]:
        print(f"\n[{lay['layout_index']}] {lay['name']} ({len(lay['placeholders'])} placeholders)")
        for ph in lay["placeholders"]:
            box = f"x={ph['left_in']}\" y={ph['top_in']}\" w={ph['width_in']}\" h={ph['height_in']}\""
            print(f"  - idx={ph['idx']} type={ph['type']} name={ph['name']!r} ({box})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
