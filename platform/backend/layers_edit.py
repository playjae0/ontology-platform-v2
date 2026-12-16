# -*- coding: utf-8 -*-
"""작업대 「정보층」 패널 — 사람이 원본에서 **손으로 고치던 두 파일**을 화면 조작으로 고친다(작업 자리 사본만).

원본 bootstrap은 사람이 고친 파일을 읽어 맞춘다(흐름 지도 BOOT-CAT-07~12 · BOOT-DRY-01):

- 층 config(`layers/<층>/config.json`)의 `categories` — 카테고리 이름 → 정의문. 더하기 · 빼기는 사람이 한다.
- 공통 config(`layers/common.json`)의 `categories.<이름>.home` — 여러 층이 선언한 카테고리의 집(home)은 사람이 채운다.
- 새 층 — 원본은 `layers/<층>/config.json`을 두면 `router.discover`가 층으로 읽는다(사람이 폴더를 둔다). 여기서는 빈 층
  config(이름 · categories · relations · uses)를 둔다 · 층 config의 `uses`(다른 층의 카테고리를 이 층에서 씀) ·
  평평한 골격(`skeleton.type flat` — 카테고리 하나 · 닫힌 이름 목록, 원본 quality 층 꼴).
  `used_by`는 사람이 관리하지 않는다(bootstrap이 층 config에서 다시 적는다 — BOOT-CAT-11).

여기는 **파일을 고치기만** 한다. 판정(무엇이 바뀌는지 · 멈출 것)은 원본 `run.py bootstrap --dry-run` · `bootstrap`이 한다
(화면은 그 명령을 그대로 부르고 원문 줄을 보인다). 레포 · 원본 사본의 layers는 건드리지 않는다 — `home`은 작업 세계의 상태 폴더다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,40}$")       # 카테고리 이름 — 원본 층 config의 이름 꼴(영문 시작)
LAYER = re.compile(r"^[a-z][a-z0-9_]{0,30}$")            # 층 이름 — 폴더 이름이 정본(원본 B99 ①) · 원본 층 폴더 꼴(영문 소문자)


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
        out["layers"][ly] = {"categories": c.get("categories") or {}, "skeleton": sk, "uses": c.get("uses") or [],
                             "skel": c.get("skeleton") or None, "relations": c.get("relations") or [],
                             "registration": c.get("registration")}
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
    if op == "new_layer":
        if not LAYER.match(name):
            return False, "층 이름은 영문 소문자로 시작하는 영문 소문자 · 숫자 · _ 이다(폴더 이름이 층 이름)"
        if (root / name).exists():
            return False, f"층 '{name}'이 이미 있다"
        (root / name).mkdir(parents=True)
        _write(root / name / "config.json", {"layer": name, "categories": {}, "relations": [], "uses": []})
        return True, None
    if op in ("uses", "skeleton"):
        if ly not in layers(home):
            return False, f"층 '{ly}'이 없다"
        p = root / ly / "config.json"
        c = _read(p)
        if op == "uses":
            want = [x for x in (body.get("uses") or []) if isinstance(x, str)]
            bad = [x for x in want if not NAME.match(x)]
            if bad:
                return False, f"카테고리 이름 꼴이 아니다 — {', '.join(bad)}"
            c["uses"] = sorted(set(want))
        else:
            old = c.get("skeleton") or {}
            if old and old.get("type") != "flat":
                return False, f"층 {ly}의 골격은 {old.get('type')} 파일이다 — 화면에서는 평평한 골격(flat)만 고친다"
            data = [" ".join(str(x).split()) for x in (body.get("data") or []) if str(x).strip()]
            if not name and not data:
                c.pop("skeleton", None)
            else:
                if name not in (c.get("categories") or {}):
                    return False, f"골격 카테고리는 층 {ly}가 정의한 카테고리여야 한다"
                if not data:
                    return False, "골격 이름 목록이 비었다"
                c["skeleton"] = {"type": "flat", "category": name, "data": data}
        _write(p, c)
        return True, None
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


# ---------------------------------------------------------------- 정보층 → 등록 · 인입 잇기(같은 작업 세계)
def snap(home):
    """층 폴더의 JSON 전부 — `{상대 경로: 값}`(세계를 세운 직후 · 비교의 바닥). 읽기만."""
    root = Path(home) / "layers"
    out = {}
    if root.is_dir():
        for p in sorted(root.rglob("*.json")):
            try:
                out[p.relative_to(root).as_posix()] = _read(p)
            except (OSError, ValueError):
                out[p.relative_to(root).as_posix()] = None
    return out


def _tree_names(node, out):
    """나무 골격(TREE)의 이름 전부 — dict 키 · 목록 글 · `@마커` 객체는 그 안을 본다."""
    if isinstance(node, dict):
        for k, v in node.items():
            if not str(k).startswith("@"):
                out.add(str(k).split("::")[0])
            _tree_names(v, out)
    elif isinstance(node, list):
        for v in node:
            _tree_names(v, out)
    elif isinstance(node, str) and not node.startswith("@"):
        out.add(node.split("::")[0])
    return out


def _skel_names(snapshot, ly):
    cfg = snapshot.get(f"{ly}/config.json") or {}
    sk = cfg.get("skeleton") or {}
    if sk.get("type") == "flat":
        return sk.get("category"), set(sk.get("data") or []), {}
    seed = snapshot.get(f"{ly}/{sk.get('source')}") if sk.get("source") else None
    if not isinstance(seed, dict):
        return sk.get("category"), set(), {}
    al = {k: list(v) if isinstance(v, list) else [v] for k, v in (seed.get("ALIASES") or {}).items()}
    return sk.get("category"), _tree_names(seed.get("TREE"), set()), al


def diff(base, now):
    """세계를 세운 때(base)와 지금(now)의 층 선언 차이 — 층마다 카테고리 · 정의문 · uses · 골격 이름 · 동의어 · 공통 home.
    판정은 하지 않는다(그것은 bootstrap이 한다) — 무엇이 바뀌었나만."""
    lays = sorted({k.split("/")[0] for k in list(base) + list(now) if "/" in k})
    out = {"layers": {}, "home": [], "any": False}
    for ly in lays:
        b, n = base.get(f"{ly}/config.json"), now.get(f"{ly}/config.json")
        if b is None and n is None:
            continue
        d = {"new": b is None, "gone": n is None}
        bc, nc = (b or {}).get("categories") or {}, (n or {}).get("categories") or {}
        d["cat_add"] = sorted(set(nc) - set(bc))
        d["cat_del"] = sorted(set(bc) - set(nc))
        d["cat_def"] = sorted(c for c in set(bc) & set(nc) if bc[c] != nc[c])
        bu, nu = set((b or {}).get("uses") or []), set((n or {}).get("uses") or [])
        d["use_add"], d["use_del"] = sorted(nu - bu), sorted(bu - nu)
        bk, bnames, bal = _skel_names(base, ly)
        nk, nnames, nal = _skel_names(now, ly)
        d["skel_cat"] = [bk, nk] if bk != nk else None
        d["skel_add"], d["skel_del"] = sorted(nnames - bnames), sorted(bnames - nnames)
        d["alias_add"] = sorted(f"{k} ← {a}" for k, v in nal.items() for a in v if a not in (bal.get(k) or []))
        d["alias_del"] = sorted(f"{k} ← {a}" for k, v in bal.items() for a in v if a not in (nal.get(k) or []))
        d["defs"] = {c: nc[c] for c in d["cat_add"] + d["cat_def"]}
        d["any"] = any(d[k] for k in ("new", "gone", "cat_add", "cat_del", "cat_def", "use_add", "use_del", "skel_cat",
                                       "skel_add", "skel_del", "alias_add", "alias_del"))
        out["layers"][ly] = d
        out["any"] = out["any"] or d["any"]
    bh = ((base.get("common.json") or {}).get("categories") or {})
    nh = ((now.get("common.json") or {}).get("categories") or {})
    for c in sorted(set(bh) | set(nh)):
        h0, h1 = (bh.get(c) or {}).get("home"), (nh.get(c) or {}).get("home")
        if h0 != h1:
            out["home"].append({"name": c, "was": h0, "now": h1})
    return out
