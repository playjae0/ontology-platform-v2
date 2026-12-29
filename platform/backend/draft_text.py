# -*- coding: utf-8 -*-
"""사람이 붙여 넣은 글을 엔진의 양식으로 맞추고, 엔진의 검사 줄을 읽고, 전과 후를 견준다. LLM을 부르지 않고 파일도 쓰지 않는다."""
from __future__ import annotations

import difflib
import hashlib
import json
import re

MARKERS = ("@unordered", "@noflow")


def tree(seed):
    """seed → 화면 나무 `[{name, mark, key, aliases, kids}]` — 이름 · 마커 · 별칭(같은 이름이 둘이면 `부모::이름` 열쇠도 본다)."""
    if not isinstance(seed, dict):
        return []
    al = seed.get("ALIASES") or {}

    def node(name, parent, kids, mark=None):
        key = f"{parent}::{name}" if parent and f"{parent}::{name}" in al else name
        return {"name": name, "mark": mark, "key": key, "aliases": al.get(key) or [], "kids": kids}

    def walk(items, parent):
        out = []
        for it in items if isinstance(items, list) else [items]:
            if isinstance(it, str):
                if it in MARKERS:
                    out.append({"name": it, "mark": "marker", "key": it, "aliases": [], "kids": []})
                else:
                    out.append(node(it, parent, []))
            elif isinstance(it, dict):
                for k, v in it.items():
                    if k in MARKERS:            # {"@unordered": "이름"} — 순서 비참여 래퍼
                        for x in walk(v, parent):
                            x["mark"] = k
                            out.append(x)
                    else:
                        out.append(node(k, parent, walk(v, k)))
        return out
    return walk(seed.get("TREE") or [], None)


def _count(nodes):
    return sum(1 + _count(n["kids"]) for n in nodes if n.get("mark") != "marker")


def _strip(text):
    t = (text or "").strip().lstrip("﻿")
    m = re.search(r"```(?:json|JSON)?\s*\n(.*?)```", t, re.S)
    return m.group(1).strip() if m else t


def _repair(t):
    """흔한 JSON 흠 — 끝 쉼표 · 홑따옴표 · 파이썬 참/거짓 · 주석 줄. 고친 것 목록과 함께."""
    notes, s = [], t
    s2 = re.sub(r"^\s*//.*$", "", s, flags=re.M)
    if s2 != s:
        notes.append("주석 줄(//)을 뺐다")
        s = s2
    s2 = re.sub(r",(\s*[\]}])", r"\1", s)
    if s2 != s:
        notes.append("끝 쉼표를 뺐다")
        s = s2
    if "'" in s and '"' not in s:
        s = s.replace("'", '"')
        notes.append("홑따옴표를 겹따옴표로 바꿨다")
    s2 = re.sub(r"\bTrue\b", "true", re.sub(r"\bFalse\b", "false", re.sub(r"\bNone\b", "null", s)))
    if s2 != s:
        notes.append("파이썬 참/거짓/None을 JSON 꼴로 바꿨다")
        s = s2
    return s, notes


_BUL = re.compile(r"^(\s*)(?:[-*•·▪◦]|\d+(?:\.\d+)*[.)]?)\s+(.*\S)\s*$")


_AL = re.compile(r"^(.*?)\s*[(（]\s*(?:별칭|alias(?:es)?|aka)?\s*[:：]?\s*([^()（）]*)[)）]\s*$", re.I)


def _outline(text):
    """들여쓴 목록(-, *, 1., 1.1) → seed 나무 · 별칭(괄호 안). 못 읽으면 None."""
    rows = []
    for raw in text.splitlines():
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        m = _BUL.match(raw.replace("\t", "    "))
        if not m:
            ind, body = len(raw) - len(raw.lstrip()), raw.strip()
        else:
            ind, body = len(m.group(1)), m.group(2)
            num = re.match(r"^\s*(\d+(?:\.\d+)+)", raw)
            if num:                                # 1.2.3 꼴 번호는 깊이를 번호로
                ind = (num.group(1).count(".")) * 4
        al = []
        ma = _AL.match(body)
        if ma and ma.group(2).strip():
            body, al = ma.group(1).strip(), [x.strip() for x in re.split(r"[,，/]", ma.group(2)) if x.strip()]
        rows.append((ind, body, al))
    if not rows:
        return None
    levels = sorted({r[0] for r in rows})
    depth = {v: i for i, v in enumerate(levels)}
    root, aliases = [], {}
    stack = [(-1, root)]
    for ind, name, al in rows:
        d = depth[ind]
        while stack and stack[-1][0] >= d:
            stack.pop()
        parent_list = stack[-1][1]
        entry = {"name": name, "kids": []}
        parent_list.append(entry)
        stack.append((d, entry["kids"]))
        if al:
            aliases.setdefault(name, []).extend(al)

    def emit(items):
        return [({e["name"]: emit(e["kids"])} if e["kids"] else e["name"]) for e in items]
    return {"seed_format": 3, "TREE": emit(root), "ALIASES": aliases}


def _nodes_tree(d):
    """`{name, children}` 꼴 나무 → seed TREE."""
    def one(n):
        if isinstance(n, str):
            return n
        name = n.get("name") or n.get("이름") or n.get("label")
        kids = n.get("children") or n.get("하위") or n.get("nodes") or []
        return {name: [one(k) for k in kids]} if kids else name
    items = d if isinstance(d, list) else (d.get("children") or d.get("nodes") or d.get("tree") or [d])
    return [one(x) for x in items]


def fit(kind, text, layer):
    """외부 초안 → 원본 양식. `{text, notes, by, error}`. 규칙으로 못 맞추면 그대로 두고 그렇다고 말한다."""
    notes, t = [], _strip(text)
    if t != (text or "").strip():
        notes.append("코드 울타리(```)를 벗겼다")
    data = None
    try:
        data = json.loads(t)
    except ValueError:
        t2, rn = _repair(t)
        try:
            data = json.loads(t2)
            notes += rn
        except ValueError:
            data = None
    if kind == "skeleton":
        if data is None:
            o = _outline(t)
            if o and o["TREE"]:
                data = o
                notes.append(f"들여쓴 목록을 seed 나무로 바꿨다(이름 {_count(tree(o))} · 별칭 단 이름 {len(o['ALIASES'])})")
        elif isinstance(data, list):
            data = {"seed_format": 3, "TREE": data, "ALIASES": {}}
            notes.append("나무 배열을 seed(TREE)로 감쌌다")
        elif isinstance(data, dict) and "TREE" not in data:
            low = {k.lower(): k for k in data}
            if "tree" in low:
                data = {"seed_format": 3, "TREE": data[low["tree"]], "ALIASES": data.get(low.get("aliases", ""), {})}
                notes.append("tree · aliases 열쇠를 TREE · ALIASES로 바꿨다")
            elif any(k in data for k in ("children", "nodes", "name")):
                data = {"seed_format": 3, "TREE": _nodes_tree(data), "ALIASES": {}}
                notes.append("name/children 꼴 나무를 seed TREE로 바꿨다")
        if isinstance(data, dict) and "TREE" in data:
            if "seed_format" not in data:
                data = {"seed_format": 3, **data}
                notes.append("seed_format 3을 붙였다")
            data.setdefault("ALIASES", {})
    elif kind == "config" and isinstance(data, dict):
        if data.get("layer") != layer:
            notes.append(f"layer 이름을 '{layer}'로 맞췄다(폴더 이름이 층 이름 — 원본 B99 ①)")
            data["layer"] = layer
    if data is None:
        return {"text": t, "notes": notes, "by": "규칙", "error": "JSON도 들여쓴 목록도 아니다 — 원본 판정이 그 까닭을 말한다"}
    return {"text": json.dumps(data, ensure_ascii=False, indent=2) + "\n", "notes": notes, "by": "규칙", "error": None}


def _problems(lines):
    """원본 줄 → 화면 묶음(규칙을 다시 쓰지 않는다 — 원본이 낸 [FAIL] · [상태] · ⚠ · 멈출 것 줄을 그대로 모은다)."""
    out = []
    for ln in lines:
        m = re.match(r"^\s*\[FAIL\]\s+(K\d+)\s+(.*?) — (.*?)(?: \(([\d행 ·]+)\))?$", ln)
        if m:
            out.append({"tag": m.group(1), "label": m.group(2), "detail": m.group(3),
                        "lines": [int(x) for x in re.findall(r"(\d+)행", m.group(4) or "")], "line": ln.strip()})
            continue
        if re.search(r"\[상태\]|옛 모양 config|⚠|Traceback|Error:|멈출 것 [1-9]", ln):
            out.append({"tag": "BOOT", "label": "bootstrap", "detail": ln.strip().replace("[bootstrap] ", ""), "lines": [], "line": ln.strip()})
    return out


def sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def diff(before, after):
    """전/후 줄 비교 — `[{op: ' '|'-'|'+', text}]`(같은 줄은 앞뒤 2줄만)."""
    a, b = (before or "").splitlines(), (after or "").splitlines()
    out = []
    for g in difflib.SequenceMatcher(None, a, b).get_grouped_opcodes(2):
        if out:
            out.append({"op": "…", "text": ""})
        for tag, i1, i2, j1, j2 in g:
            if tag == "equal":
                out += [{"op": " ", "text": x} for x in a[i1:i2]]
            else:
                out += [{"op": "-", "text": x} for x in a[i1:i2]] + [{"op": "+", "text": x} for x in b[j1:j2]]
    return out
