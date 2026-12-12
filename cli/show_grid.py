# -*- coding: utf-8 -*-
"""**원본 격자**(작업대 S2 첫 자리 — 요청문 §6 S2 ①) — `run.py show grid <파일> [--sheet <이름>] --json`.

리더(`parser/reader.read`)가 이미 읽은 값의 **투영**이다 — 새 판독 0 · 쓰기 0. 시트마다 이름 · 행 수 · 열 수 · 셀 값(주소 → 글) ·
병합(`A1:K1`) · 굵게 · 채움 색. 행 · 열 번호는 locator(`시트!R행`)와 같은 번호다 — 작업대가 판단 재료의 위치를 이 격자 위에 그린다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

#: 격자로 내는 리더 칸(나머지 — 그림 · 들여쓰기 · 글자 크기 · 글자 색 — 은 이 명령이 내지 않는다)
KEYS = ("name", "max_row", "max_col", "cells", "merged", "bold", "fill")
USAGE = "사용법: python run.py show grid <파일> [--sheet <이름>] --json"


def grid(path, sheet=None):
    """`{"path", "format", "sheets": [{name, max_row, max_col, cells, merged, bold, fill}]}` — 격자가 없는 형식이면 `sheets` 빈 목록."""
    from parser import reader
    raw = reader.read(str(path))
    sheets = [{k: sh.get(k) for k in KEYS} for sh in raw.get("sheets") or [] if sheet in (None, sh.get("name"))]
    return {"path": str(path), "format": raw.get("format"), "sheets": sheets}


def main(args):
    args = list(args)
    want_json = "--json" in args
    args = [a for a in args if a != "--json"]
    sheet = None
    if "--sheet" in args:
        i = args.index("--sheet")
        sheet = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    if len(args) != 1 or not Path(args[0]).is_file():
        print(USAGE + (f"\n  파일이 없다: {args[0]}" if args else ""))
        return 2
    g = grid(args[0], sheet)
    if want_json:
        sys.stdout.write(json.dumps(g, ensure_ascii=False, default=str) + "\n")
        return 0
    for sh in g["sheets"]:
        print(f"  {sh['name']} — {sh['max_row']}행 × {sh['max_col']}열 · 셀 {len(sh['cells'] or {})} · 병합 {len(sh['merged'] or [])}")
    return 0
