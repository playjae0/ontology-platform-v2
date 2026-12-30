# -*- coding: utf-8 -*-
"""칸 0.3 곁 — **원본 격자**(작업대 S2 첫 자리 — 요청문 §6 S2 ①) — `run.py show grid <파일> [--sheet <이름>] --json`.

리더(`parser/reader.read`)가 이미 읽은 값의 **투영**이다 — 새 판독 0 · 쓰기 0. 시트마다 이름 · 행 수 · 열 수 · 셀 값(주소 → 글) ·
병합(`A1:K1`) · 굵게 · 채움 색. 격자가 없는 형식은 문단(docx) · 슬라이드(pptx) · 쪽(pdf)을 같은 투영으로 낸다. 행 · 열 번호는 locator(`시트!R행`)와 같은 번호다 — 작업대가 판단 재료의 위치를 이 격자 위에 그린다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

#: 격자로 내는 리더 칸(`images`는 그림의 자리만 · 나머지 — 글자 크기 · 글자 색 — 은 이 명령이 내지 않는다)
KEYS = ("name", "max_row", "max_col", "cells", "merged", "bold", "fill", "indent", "images")
USAGE = "사용법: python run.py show grid <파일> [--sheet <이름>] [--images <폴더>] --json"
#: 그림 바이트의 확장자 — 리더가 준 mime 그대로(모르면 bin)
EXT = {"image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg", "image/gif": "gif", "image/bmp": "bmp", "image/x-emf": "emf",
       "image/x-wmf": "wmf", "image/tiff": "tif", "image/svg+xml": "svg", "image/webp": "webp"}


def grid(path, sheet=None, images=None):
    """`{"path", "format", "sheets": [{name, max_row, max_col, cells, merged, bold, fill, indent, images}]}` — 격자가 없는 형식이면 `sheets` 빈 목록.

    `images`(폴더)를 주면 리더가 `_images`에만 싣는 그림 바이트를 그 폴더에 `<그림 id>.<확장자>`로 내려 두고
    `"images": {그림 id: 파일 이름}`을 붙인다(작업대가 슬라이드의 그림 상자 안에 원본 그림을 그린다 — 판독 0 · 상태 자리 쓰기 0)."""
    from parser import reader
    raw = reader.read(str(path))
    if images:
        d = Path(images)
        d.mkdir(parents=True, exist_ok=True)
        got = {}
        for ref, val in (raw.get("_images") or {}).items():
            blob, mime = (val[0], val[1]) if isinstance(val, (tuple, list)) else (val, "")
            if not isinstance(blob, (bytes, bytearray)):
                continue
            name = f"{''.join(ch if ch.isalnum() or ch in '-_' else '_' for ch in str(ref))}.{EXT.get(str(mime).lower(), 'bin')}"
            (d / name).write_bytes(bytes(blob))
            got[str(ref)] = name
    sheets = [{k: sh.get(k) for k in KEYS} for sh in raw.get("sheets") or [] if sheet in (None, sh.get("name"))]
    out = {"path": str(path), "format": Path(path).suffix.lstrip(".").lower(), "sheets": sheets}   # 이름표는 파일 확장자(봉투 format을 읽지 않는다 — B66 ⓓ)
    if raw.get("paragraphs") is not None:            # 산문(docx) — 문단 · 표 줄 그대로(작업대 원본 보기 · S2)
        out["paragraphs"] = [{k: v for k, v in p.items() if not k.startswith("_")} for p in raw["paragraphs"]]
    if raw.get("slides") is not None:                # 덱(pptx) — 슬라이드 · 도형 글 · 자리(EMU) 그대로
        out.update(deck_title=raw.get("deck_title"), slide_size=raw.get("slide_size"),
                   slides=[{k: v for k, v in sl.items() if not k.startswith("_")} for sl in raw["slides"]])
    if raw.get("pages") is not None:                 # 쪽(pdf) — 쪽마다 글 그대로
        out["pages"] = [{k: v for k, v in pg.items() if not k.startswith("_")} if isinstance(pg, dict) else pg for pg in raw["pages"]]
    if images:
        out["images"] = got
    return out


def main(args):
    args = list(args)
    want_json = "--json" in args
    args = [a for a in args if a != "--json"]
    sheet = None
    if "--sheet" in args:
        i = args.index("--sheet")
        sheet = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    images = None
    if "--images" in args:
        i = args.index("--images")
        images = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    if len(args) != 1 or not Path(args[0]).is_file():
        print(USAGE + (f"\n  파일이 없다: {args[0]}" if args else ""))
        return 2
    g = grid(args[0], sheet, images)
    if want_json:
        sys.stdout.write(json.dumps(g, ensure_ascii=False, default=str) + "\n")
        return 0
    for sh in g["sheets"]:
        print(f"  {sh['name']} — {sh['max_row']}행 × {sh['max_col']}열 · 셀 {len(sh['cells'] or {})} · 병합 {len(sh['merged'] or [])}")
    return 0
