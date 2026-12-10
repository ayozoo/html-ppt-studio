#!/usr/bin/env python3
"""
Deterministic, zero-dependency Atomic Slide & Block JSON Patcher (MIT License).

Applies scoped edits to a single slide or block inside slides.json without rewriting
unrelated slides — ideal for both standalone Skill workflows and DSH Harness Agent actions.

Usage examples:
  # Update title and title styleOverrides on slide s02
  python3 scripts/patch_slide.py slides.json --slide s02 --set-title "新结论标题" --region title --set-style '{"fontSize":38,"color":"#0f172a","offsetX":12}'

  # Update styleOverrides on a specific block inside compose / rightBlocks
  python3 scripts/patch_slide.py slides.json --slide comp-1 --block blk-summary --set-style '{"fontFamily":"mono","padding":16}'

  # Set slide motion preset
  python3 scripts/patch_slide.py slides.json --slide s02 --set-motion '{"preset":"stagger","durationMs":480}'

  # Add or remove a block
  python3 scripts/patch_slide.py slides.json --slide comp-1 --add-block '{"id":"blk-chart","type":"chart","span":2,"chartType":"bar","title":"Q3趋势","labels":["7月","8月","9月"],"series":[{"name":"修复数","values":[32,58,84]}]}'
  python3 scripts/patch_slide.py slides.json --slide comp-1 --remove-block blk-chart
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys


def find_slide(deck: dict, slide_id: str) -> dict:
    for sl in deck.get("slides", []):
        if sl.get("id") == slide_id:
            return sl
    raise ValueError(f"Slide id '{slide_id}' not found.")


def find_block(slide: dict, block_id: str) -> tuple[list[dict], int, dict]:
    for key in ("blocks", "rightBlocks"):
        arr = slide.get(key)
        if isinstance(arr, list):
            for idx, blk in enumerate(arr):
                if isinstance(blk, dict) and blk.get("id") == block_id:
                    return arr, idx, blk
    raise ValueError(f"Block id '{block_id}' not found in slide '{slide.get('id')}'.")


def apply_patch(
    deck: dict,
    slide_id: str,
    block_id: str | None = None,
    region: str | None = None,
    set_title: str | None = None,
    set_subtitle: str | None = None,
    set_kicker: str | None = None,
    set_style: dict | None = None,
    clear_style: bool = False,
    set_motion: dict | None = None,
    add_block: dict | None = None,
    remove_block: str | None = None,
    block_list_key: str = "blocks",
) -> dict:
    sl = find_slide(deck, slide_id)

    if set_title is not None:
        sl["title"] = set_title
    if set_subtitle is not None:
        sl["subtitle"] = set_subtitle
    if set_kicker is not None:
        sl["kicker"] = set_kicker

    if set_motion is not None:
        if block_id:
            _, _, blk = find_block(sl, block_id)
            blk["motion"] = set_motion
        else:
            sl["motion"] = set_motion

    if block_id and (set_style is not None or clear_style):
        _, _, blk = find_block(sl, block_id)
        if clear_style:
            blk.pop("styleOverrides", None)
        elif set_style is not None:
            merged = dict(blk.get("styleOverrides") or {})
            merged.update(set_style)
            blk["styleOverrides"] = merged
    elif region and (set_style is not None or clear_style):
        s_ovr = dict(sl.get("styleOverrides") or {})
        if clear_style:
            s_ovr.pop(region, None)
        elif set_style is not None:
            r_merged = dict(s_ovr.get(region) or {})
            r_merged.update(set_style)
            s_ovr[region] = r_merged
        if s_ovr:
            sl["styleOverrides"] = s_ovr
        else:
            sl.pop("styleOverrides", None)

    if add_block is not None:
        arr = sl.setdefault(block_list_key, [])
        if any(isinstance(b, dict) and b.get("id") == add_block.get("id") for b in arr):
            raise ValueError(f"Block id '{add_block.get('id')}' already exists in slide '{slide_id}'.")
        arr.append(add_block)

    if remove_block is not None:
        arr, idx, _ = find_block(sl, remove_block)
        arr.pop(idx)

    return deck


def main() -> int:
    parser = argparse.ArgumentParser(description="Atomically patch a slide or block in slides.json.")
    parser.add_argument("json_file", nargs="?", type=pathlib.Path, default=None, help="Target slides.json path")
    parser.add_argument("--json", dest="json_flag", type=pathlib.Path, default=None, help="Target slides.json path (flag alias)")
    parser.add_argument("--output", "-o", type=pathlib.Path, default=None, help="Output path (defaults to in-place update)")
    parser.add_argument("--slide", required=True, help="Target slide id or 1-based slide index")
    parser.add_argument("--block", default=None, help="Target block id inside blocks/rightBlocks")
    parser.add_argument("--region", choices=["title", "subtitle", "kicker", "body"], default=None, help="Target region for slide.styleOverrides")
    parser.add_argument("--set-title", default=None)
    parser.add_argument("--set-subtitle", default=None)
    parser.add_argument("--set-kicker", default=None)
    parser.add_argument("--set-style", default=None, help="JSON dict merged into styleOverrides")
    parser.add_argument("--clear-style", action="store_true", help="Remove styleOverrides on target region/block")
    parser.add_argument("--set-motion", default=None, help="Preset name or JSON dict for motion config")
    parser.add_argument("--add-block", default=None, help="JSON dict of block to append")
    parser.add_argument("--block-list", choices=["blocks", "rightBlocks"], default="blocks")
    parser.add_argument("--remove-block", default=None, help="Block id to remove")
    args = parser.parse_args()

    src = args.json_flag or args.json_file
    if not src:
        parser.error("Provide slides.json either positionally or via --json")

    deck = json.loads(src.read_text(encoding="utf-8"))
    target_slide_id = args.slide
    if target_slide_id.isdigit():
        idx = int(target_slide_id) - 1
        slides = deck.get("slides") or []
        if 0 <= idx < len(slides):
            target_slide_id = slides[idx].get("id") or target_slide_id

    motion_val = None
    if args.set_motion:
        raw_m = args.set_motion.strip()
        motion_val = json.loads(raw_m) if raw_m.startswith("{") else {"preset": raw_m}

    apply_patch(
        deck,
        slide_id=target_slide_id,
        block_id=args.block,
        region=args.region,
        set_title=args.set_title,
        set_subtitle=args.set_subtitle,
        set_kicker=args.set_kicker,
        set_style=json.loads(args.set_style) if args.set_style else None,
        clear_style=args.clear_style,
        set_motion=motion_val,
        add_block=json.loads(args.add_block) if args.add_block else None,
        remove_block=args.remove_block,
        block_list_key=args.block_list,
    )
    out = args.output or src
    out.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Patched slide '{target_slide_id}' -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
