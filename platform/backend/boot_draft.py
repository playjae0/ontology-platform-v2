# -*- coding: utf-8 -*-
"""정보층 초안 — 층마다 두 자리(층 config · 골격 seed)에 **외부에서 만든 초안**을 올리고, 원본 검사기로 판정하고, 플랫폼 LLM이
보정을 제안하고(전/후), 다시 판정하고, 사람이 적용한다. 그 뒤는 원본 `bootstrap`(미리 보기 · 적용)이 한다.

차례(화면): ① 초안 올리기 → ② 양식 맞춤(`fit`) → ③ 원본 판정(`check`) → ④ 보정 제안(`propose`) → ⑤ 다시 판정 → ⑥ 적용(`apply`)

- **판정은 원본만 한다.** `check`는 작업 세계를 임시 자리에 베끼고 초안을 그 자리에 둔 뒤 `run.py skeleton-status <층>`
  (골격 문법 K01·K02·K05·K09) · `run.py bootstrap --dry-run`(층 config · 공통 config · 골격 심기 계획)을 자식 프로세스로
  부른다. 여기서 규칙을 다시 쓰지 않는다(줄을 읽어 화면 묶음으로만 나눈다).
- **보정은 제안이다.** 실호출이면 플랫폼 LLM(`plat_llm`, 지점 boot_fix)이, mock이면 아래 규칙이 낸다 — 어느 쪽이든 원본 판정 줄을
  근거로 붙이고, 사람이 전/후를 보고 받아들인 뒤에도 다시 원본 판정을 거쳐야 적용할 수 있다(서버가 막는다).
- 적용은 작업 세계의 그 파일 한 곳만 바꾼다(이전 판은 `home/.platform/boot_hist/`). 레포 · 원본 사본의 layers는 건드리지 않는다.
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import json
import re
import shutil
import tempfile
import time
from pathlib import Path

import plat_llm

KINDS = {"config": "층 config", "skeleton": "골격 seed"}
MARKERS = ("@unordered", "@noflow")


# ---------------------------------------------------------------- 자리 · 나무
def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def seed_file(home, layer):
    """그 층 config가 가리키는 골격 파일(원본과 같은 규칙 — config의 `skeleton.source`가 값으로 가리킨다) · 없으면 None."""
    c = _read_json(Path(home) / "layers" / layer / "config.json") or {}
    src = (c.get("skeleton") or {}).get("source")
    return Path(home) / "layers" / layer / src if src else None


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


def slots(home):
    """층마다 두 자리 — config(파일 글) · 골격(파일 골격이면 그 글과 나무, 평평한 골격이면 목록)."""
    root, out = Path(home) / "layers", {}
    if not root.is_dir():
        return {"layers": {}, "none": True}
    for d in sorted(p for p in root.iterdir() if (p / "config.json").is_file()):
        cfg_t = (d / "config.json").read_text(encoding="utf-8")
        cfg = _read_json(d / "config.json") or {}
        sk = cfg.get("skeleton") or {}
        sf = seed_file(home, d.name)
        seed = _read_json(sf) if sf and sf.is_file() else None
        out[d.name] = {"config": cfg_t, "skel": {"type": sk.get("type"), "category": sk.get("category"),
                                                  "source": sk.get("source"), "data": sk.get("data") or []},
                       "seed": sf.read_text(encoding="utf-8") if sf and sf.is_file() else None,
                       "tree": tree(seed), "file_seed": bool(sf),
                       "count": _count(tree(seed))}
    return {"layers": out}


def _count(nodes):
    return sum(1 + _count(n["kids"]) for n in nodes if n.get("mark") != "marker")


# ---------------------------------------------------------------- ② 양식 맞춤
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


def fit(kind, text, layer, cfg=None, log=None):
    """외부 초안 → 원본 양식. `{text, notes, by, error}`. 규칙으로 못 맞추면 실호출이면 LLM에, mock이면 그대로 둔다."""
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
    if data is None and cfg:
        return _fit_llm(kind, text, layer, cfg, log, notes)
    if data is None:
        return {"text": t, "notes": notes, "by": "규칙", "error": "JSON도 들여쓴 목록도 아니다 — 원본 판정이 그 까닭을 말한다"}
    return {"text": json.dumps(data, ensure_ascii=False, indent=2) + "\n", "notes": notes, "by": "규칙", "error": None}


_SEED_HELP = ("골격 seed 양식: {\"seed_format\": 3, \"TREE\": [{\"부모\": [\"자식\", {\"자식2\": [\"손자\"]}]}], \"ALIASES\": {\"이름\": [\"별칭\"]}} · "
              "순서 비참여는 {\"@unordered\": \"이름\"}, 마커는 @unordered · @noflow 둘뿐 · main·sub 자리(1·2단) 이름은 겹치지 않는다 · "
              "같은 이름이 다른 부모 아래 있으면 별칭 열쇠는 \"부모::이름\".")


def _fit_llm(kind, text, layer, cfg, log, notes):
    msgs = [{"role": "system", "content": "너는 온톨로지 시스템의 입력 양식 변환기다. 뜻을 바꾸지 말고 꼴만 바꾼다. JSON 하나만 답한다: "
                                          "{\"after\": <원본 양식 JSON>, \"notes\": [\"바꾼 것\"]}. " + (_SEED_HELP if kind == "skeleton" else
                                          "층 config 양식은 원본 layers/<층>/config.json(layer · categories{이름: 정의문} · relations · uses · skeleton).")},
            {"role": "user", "content": f"층 {layer}의 {KINDS[kind]} 초안이다. 원본 양식으로 바꿔라.\n\n{text}"}]
    try:
        d = plat_llm.json_of(plat_llm.chat(cfg, "boot_fix", msgs, log, json_mode=True))
        return {"text": json.dumps(d["after"], ensure_ascii=False, indent=2) + "\n", "notes": notes + list(d.get("notes") or []),
                "by": "LLM", "error": None}
    except Exception as e:                       # noqa: BLE001
        return {"text": text, "notes": notes, "by": "LLM", "error": f"LLM 양식 맞춤 실패 — {e}"}


# ---------------------------------------------------------------- ③ 원본 판정
def _place(home, layer, kind, text):
    """임시 세계에 초안을 둔다 — `(임시 home, 놓은 파일, 메모)`."""
    tmp = Path(tempfile.mkdtemp(prefix="boot_draft_")) / "home"
    shutil.copytree(home, tmp, ignore=shutil.ignore_patterns("__pycache__", ".platform"))
    note = None
    if kind == "config":
        dst = tmp / "layers" / layer / "config.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
    else:
        dst = seed_file(tmp, layer)
        if dst is None:
            note = (f"층 {layer}의 config가 파일 골격(skeleton.source)을 가리키지 않는다 — 원본은 config가 값으로 가리키는 파일만 "
                    f"골격으로 읽는다(D-42). config 초안에 skeleton(type · category · source)을 먼저 선언한다")
            return tmp, None, note
    dst.write_text(text, encoding="utf-8")
    return tmp, dst, note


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


def check(home, env, run, layer, kind, text):
    """초안을 임시 세계에 두고 원본 판정 — `{ok, runs:[{cmd, rc, lines}], problems, note, sha}`.
    `run(argv, env) -> (rc, out)`은 서버의 자식 실행(원본 `run.py`)이다."""
    tmp, dst, note = _place(home, layer, kind, text)
    e = dict(env)
    for k in ("ONTO_MOCK_HOME", "ONTO_HOME"):
        if k in e:
            e[k] = str(tmp)
    runs = []
    try:
        if note is None:
            if seed_file(tmp, layer):
                runs.append(["skeleton-status", layer])
            runs.append(["bootstrap", "--dry-run"])
        res = []
        for a in runs:
            rc, out = run(a, e)
            lines = [ln for ln in (out.splitlines() if isinstance(out, str) else list(out or [])) if ln.strip()]
            res.append({"cmd": "python run.py " + " ".join(a), "rc": rc, "lines": lines[-120:]})
    finally:
        shutil.rmtree(tmp.parent, ignore_errors=True)
    probs, seen = [], set()
    for r in res:                                  # 두 명령이 같은 위반을 말하면 한 번만
        for p in _problems(r["lines"]):
            if p["line"] not in seen:
                seen.add(p["line"])
                probs.append(p)
    if any(p["tag"] != "BOOT" for p in probs):     # 「멈출 것 N건」 요약 줄은 위 줄들의 합이다
        probs = [p for p in probs if not re.search(r"멈출 것 [1-9]", p["line"])]
    ok = note is None and bool(res) and all(r["rc"] == 0 for r in res) and not probs
    return {"ok": ok, "runs": res, "problems": probs, "note": note, "sha": sha(text)}


def sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- ④ 보정 제안
def _walk_fix(tree_, fn):
    """TREE를 훑으며 `fn(item, parent_list, index, depth)`이 바꾸게 한다."""
    def go(items, depth):
        i = 0
        while i < len(items):
            r = fn(items, i, depth)
            if r == "drop":
                items.pop(i)
                continue
            it = items[i]
            if isinstance(it, dict):
                for k, v in it.items():
                    if isinstance(v, list):
                        go(v, depth + 1)
            i += 1
    go(tree_, 1)


def _rules(kind, data, problems):
    """mock 규칙 제안 — `(새 data, 바꾼 것 [{what, why, evidence}])`. 원본 판정 줄 하나에 바꾼 것 하나."""
    changes = []
    if kind != "skeleton" or not isinstance(data, dict):
        return data, changes
    d = copy.deepcopy(data)
    tr = d.get("TREE") or []
    for p in problems:
        if p["tag"] == "K05":
            bad = re.match(r"'([^']+)'", p["detail"])
            bad = bad.group(1) if bad else None
            if not bad:
                continue
            near = difflib.get_close_matches(bad, MARKERS, n=1, cutoff=0.6)

            def fx(items, i, depth, bad=bad, near=near):
                it = items[i]
                if it == bad:                       # 맨 글 마커 — 원본이 받는 맨 글 마커는 @noflow(배열 첫 요소)뿐
                    if near and near[0] == "@noflow" and i == 0:
                        items[i] = near[0]
                        return None
                    return "drop"
                if isinstance(it, dict) and bad in it:
                    v = it.pop(bad)
                    if near:
                        it[near[0]] = v
                    else:
                        for x in (v if isinstance(v, list) else [v]):
                            items.insert(i + 1, x)
                    if not it:
                        return "drop"
                return None
            _walk_fix(tr, fx)
            changes.append({"what": f"'{bad}' → '{near[0]}'" if near else f"'{bad}' 마커를 뺐다(감싼 이름은 그 자리에 둠)",
                            "why": "원본 골격 마커는 @unordered · @noflow 둘뿐이다" + (" — 가장 가까운 마커로" if near else ""),
                            "evidence": p["line"]})
        elif p["tag"] == "K02":
            name = re.match(r"'([^']+)'", p["detail"])
            name = name.group(1) if name else None
            if not name:
                continue
            first = {}

            def fx(items, i, depth, name=name, first=first):
                it = items[i]
                if depth > 2:
                    return None
                if isinstance(it, dict) and name in it:
                    if "kids" not in first:
                        first["kids"] = it[name] if isinstance(it[name], list) else [it[name]]
                        return None
                    kids = it[name] if isinstance(it[name], list) else [it[name]]
                    for k in kids:
                        if k not in first["kids"]:
                            first["kids"].append(k)
                    return "drop"
                if it == name:
                    if "kids" in first or first.get("seen"):
                        return "drop"
                    first["seen"] = True
                return None
            _walk_fix(tr, fx)
            changes.append({"what": f"main·sub 자리의 '{name}' 둘을 하나로 합쳤다(뒤 것의 하위를 앞 것 아래로)",
                            "why": "같은 이름이 main·sub 자리에 둘이면 두 개념이 한 노드가 된다 — 다른 개념이면 이름을 바꿔 둘로 둔다(사람이 정한다)",
                            "evidence": p["line"]})
    d["TREE"] = tr
    return d, changes


def propose(kind, text, layer, problems, cfg=None, log=None):
    """`{after, changes, by, error, diff}` — 원본 판정 줄을 근거로 한 보정 제안(전/후)."""
    msgs = [{"role": "system", "content": "너는 온톨로지 시스템 입력의 보정 제안자다. 판정은 원본 검사기가 이미 냈다(아래 줄). 그 줄을 고치는 최소한만 바꾼다. "
                                          "뜻을 모르는 것은 바꾸지 말고 notes에 사람에게 물을 것으로 남긴다. JSON 하나만 답한다: "
                                          "{\"after\": <고친 전문 JSON>, \"changes\": [{\"what\": \"바꾼 것\", \"why\": \"까닭\", \"evidence\": \"근거가 된 원본 판정 줄 그대로\"}], "
                                          "\"ask\": [\"사람이 정할 것\"]}. " + (_SEED_HELP if kind == "skeleton" else "")},
            {"role": "user", "content": f"층 {layer} · {KINDS[kind]}\n\n원본 판정 줄:\n" + "\n".join(p["line"] for p in problems)
                                        + f"\n\n초안 전문:\n{text}"}]
    if cfg:
        try:
            d = plat_llm.json_of(plat_llm.chat(cfg, "boot_fix", msgs, log, json_mode=True))
            after = json.dumps(d["after"], ensure_ascii=False, indent=2) + "\n"
            return {"after": after, "changes": d.get("changes") or [], "ask": d.get("ask") or [], "by": "LLM", "error": None,
                    "diff": diff(text, after)}
        except Exception as e:                   # noqa: BLE001
            return {"after": text, "changes": [], "ask": [], "by": "LLM", "error": f"LLM 제안 실패 — {e}", "diff": []}
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if data is None:
        fixed, notes = _repair(_strip(text))
        try:
            after = json.dumps(json.loads(fixed), ensure_ascii=False, indent=2) + "\n"
            out = {"after": after, "changes": [{"what": n, "why": "JSON 문법", "evidence": (problems[0]["line"] if problems else "")} for n in notes],
                   "ask": [], "by": "mock 규칙", "error": None, "diff": diff(text, after)}
        except ValueError:
            out = {"after": text, "changes": [], "ask": ["JSON 문법을 규칙으로 고치지 못했다 — 실호출 LLM이 필요하다"], "by": "mock 규칙",
                   "error": None, "diff": []}
        plat_llm.record(log, "boot_fix", msgs, out)
        return out
    new, changes = _rules(kind, data, problems)
    after = json.dumps(new, ensure_ascii=False, indent=2) + "\n"
    left = [p["line"] for p in problems if p["tag"] not in ("K05", "K02")] if kind == "skeleton" else [p["line"] for p in problems]
    out = {"after": after, "changes": changes,
           "ask": [f"규칙 제안 없음(실호출 LLM 몫) — {x}" for x in left], "by": "mock 규칙", "error": None, "diff": diff(text, after)}
    plat_llm.record(log, "boot_fix", msgs, out)
    return out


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


def skel_change(before, after):
    """두 골격 글(seed JSON) 비교 — 원본 `bootstrap --dry-run`은 골격 변화를 보이지 않아 플랫폼이 두 파일을 견준다(원본 무수정).
    `{before, after, gone:[이름], added:[이름], alias_gone:[{node, alias}], alias_added, tree:[{name, state, aliases, alias_gone, kids}]}`.
    같은 자리(부모 아래 같은 이름)면 같은 노드 · 빠진 노드의 별칭은 모두 빠진다. 못 읽으면 None."""
    try:
        a, b = json.loads(before or "null"), json.loads(after or "null")
    except ValueError:
        return None
    if not isinstance(a, dict) or not isinstance(b, dict):
        return None
    ta, tb = tree(a), tree(b)
    gone, added, ag, aa = [], [], [], []

    def label(n, parent):
        return f"{parent}::{n['name']}" if parent else n["name"]

    def all_of(n, parent, state, sink, asink):
        sink.append(label(n, parent))
        asink += [{"node": label(n, parent), "alias": x} for x in n["aliases"]]
        return {"name": n["name"], "mark": n["mark"], "state": state, "aliases": n["aliases"], "alias_gone": n["aliases"] if state == "gone" else [],
                "alias_added": n["aliases"] if state == "add" else [],
                "kids": [all_of(k, n["name"], state, sink, asink) for k in n["kids"] if k.get("mark") != "marker"]}

    def merge(xs, ys, parent):
        out, by = [], {}
        for y in ys:
            if y.get("mark") != "marker":
                by.setdefault(y["name"], []).append(y)
        for x in xs:
            if x.get("mark") == "marker":
                continue
            if by.get(x["name"]):
                y = by[x["name"]].pop(0)
                g = [v for v in x["aliases"] if v not in y["aliases"]]
                n = [v for v in y["aliases"] if v not in x["aliases"]]
                ag.extend({"node": label(x, parent), "alias": v} for v in g)
                aa.extend({"node": label(y, parent), "alias": v} for v in n)
                out.append({"name": y["name"], "mark": y["mark"], "state": "same", "aliases": y["aliases"],
                            "alias_gone": g, "alias_added": n, "kids": merge(x["kids"], y["kids"], x["name"])})
            else:
                out.append(all_of(x, parent, "gone", gone, ag))
        for rest in by.values():
            out += [all_of(y, parent, "add", added, aa) for y in rest]
        return out

    t = merge(ta, tb, None)
    return {"before": _count(ta), "after": _count(tb), "gone": gone, "added": added,
            "alias_gone": ag, "alias_added": aa, "tree": t}


# ---------------------------------------------------------------- ⑥ 적용
def current(home, layer, kind):
    p = (Path(home) / "layers" / layer / "config.json") if kind == "config" else seed_file(home, layer)
    return p.read_text(encoding="utf-8") if p and p.is_file() else ""


def apply(home, layer, kind, text):
    """작업 세계의 그 파일 한 곳 — 이전 판은 `.platform/boot_hist/`에 둔다. `(ok, why)`."""
    p = (Path(home) / "layers" / layer / "config.json") if kind == "config" else seed_file(home, layer)
    if p is None:
        return False, "이 층 config가 파일 골격을 가리키지 않는다 — config를 먼저 적용한다"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.is_file():
        h = Path(home) / ".platform" / "boot_hist"
        h.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, h / f"{time.strftime('%Y%m%dT%H%M%S')}_{layer}_{kind}_{p.name}")
    p.write_text(text, encoding="utf-8")
    return True, None
