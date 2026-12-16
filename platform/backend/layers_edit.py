# -*- coding: utf-8 -*-
"""작업대 「정보층」 패널 — 사람이 원본에서 **손으로 고치던 두 파일**을 화면 조작으로 고친다(작업 자리 사본만).

원본 bootstrap은 사람이 고친 파일을 읽어 맞춘다(흐름 지도 BOOT-CAT-07~12 · BOOT-DRY-01):

- 층 config(`layers/<층>/config.json`)의 `categories` — 카테고리 이름 → 정의문. 더하기 · 빼기는 사람이 한다.
- 공통 config(`layers/common.json`)의 `categories.<이름>.home` — 여러 층이 선언한 카테고리의 집(home)은 사람이 채운다.
  `used_by`는 사람이 관리하지 않는다(bootstrap이 층 config에서 다시 적는다 — BOOT-CAT-11).

여기는 **파일을 고치기만** 한다. 판정(무엇이 바뀌는지 · 멈출 것)은 원본 `run.py bootstrap --dry-run` · `bootstrap`이 한다
(화면은 그 명령을 그대로 부르고 원문 줄을 보인다). 레포 · 원본 사본의 layers는 건드리지 않는다 — `home`은 작업 세계의 상태 폴더다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,40}$")       # 카테고리 이름 — 원본 층 config의 이름 꼴(영문 시작)


def _read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _write(p, d):
    Path(p).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def layers(home):
    root = Path(home) / "layers"
    return sorted(p.name for p in root.iterdir() if (p / "config.json").is_file()) if root.is_dir() else []


def view(home):
    """화면 재료 — 층마다 선언한 카테고리(정의문) · 공통 config의 home · used_by."""
    root = Path(home) / "layers"
    out = {"layers": {}, "common": {}, "none": not root.is_dir()}
    for ly in layers(home):
        c = _read(root / ly / "config.json")
        sk = (c.get("skeleton") or {}).get("category")
        out["layers"][ly] = {"categories": c.get("categories") or {}, "skeleton": sk, "uses": c.get("uses") or []}
    cm = root / "common.json"
    if cm.is_file():
        d = _read(cm)
        out["common"] = d.get("categories") or {}
        out["common_version"] = d.get("common_version")
    return out


def edit(home, body):
    """사람 조작 하나 → 파일 한 곳 고침. `(ok, why)`.

    op: add(층 · 이름 · 정의문 — 층 config에 더함) · remove(층 · 이름 — 층 config에서 뺌) ·
        home(이름 · 층 — 공통 config의 home을 그 층으로, 빈칸이면 비움)."""
    op, ly, name = body.get("op"), body.get("layer") or "", (body.get("name") or "").strip()
    root = Path(home) / "layers"
    if not NAME.match(name):
        return False, "카테고리 이름은 영문으로 시작하는 영문 · 숫자 · _ 이다(원본 층 config 꼴)"
    if op in ("add", "remove"):
        if ly not in layers(home):
            return False, f"층 '{ly}'이 없다"
        p = root / ly / "config.json"
        c = _read(p)
        cats = c.setdefault("categories", {})
        if op == "add":
            text = " ".join(str(body.get("text") or "").split())
            if not text:
                return False, "정의문이 비었다 — 원본 bootstrap은 정의문을 같은 뜻 확인에 보인다"
            if name in cats:
                return False, f"층 {ly}에 '{name}'이 이미 있다"
            cats[name] = text
        else:
            if name not in cats:
                return False, f"층 {ly}에 '{name}'이 없다"
            cats.pop(name)
        _write(p, c)
        return True, None
    if op == "home":
        p = root / "common.json"
        if not p.is_file():
            return False, "공통 config가 아직 없다 — 먼저 bootstrap을 돌린다"
        d = _read(p)
        cat = (d.get("categories") or {}).get(name)
        if cat is None:
            return False, f"공통 config에 '{name}'이 없다 — 층 config에 더한 뒤 bootstrap이 적는다"
        if ly and ly not in layers(home):
            return False, f"층 '{ly}'이 없다"
        cat["home"] = ly
        _write(p, d)
        return True, None
    return False, "모르는 조작"
