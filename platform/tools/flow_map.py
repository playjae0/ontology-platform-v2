# -*- coding: utf-8 -*-
"""원본 흐름 지도 도구 — 지도(`platform/docs/flow_map/*.json`)를 검사하고, 흐름 추적기의 색인을 만들고, 추적 결과로 지도 덮음을 센다.

    python platform/tools/flow_map.py check            # 줄마다 코드 근거가 지금 코드에서 찾아지는가 · id 중복 · 시험 이름
    python platform/tools/flow_map.py index OUT.json   # 추적기 색인(파일 → 문장 첫 줄 → 지도 줄 id)
    python platform/tools/flow_map.py render OUT.md    # 사람이 읽는 지도(줄마다 표 하나)
    python platform/tools/flow_map.py cover TRACE_DIR  # 추적 기록 → 지도 줄마다 닿았나(닿지 않은 줄 = 아직 시험이 없는 조건)
    python platform/tools/flow_map.py mark --path DIR… --branch JSON… [--why WHY.json]   # 닿음 칸을 추적 결과로 다시 쓴다

지도 기준은 코드다(파일:줄 · 줄 원문 일부 anchor). 줄 번호가 밀려도 anchor로 다시 찾는다(±40줄 → 파일 전체).
anchor가 여러 줄에 걸친 문장의 가운데 줄이면 그 문장 첫 줄로 옮긴다(추적기는 문장 첫 줄에서 서기 때문 — ast로 찾는다).
`def`/`async def` 줄은 그 함수가 **불렸을 때** 닿은 것으로 센다(정의 자체는 모듈을 읽을 때 서므로).
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAP = ROOT / "platform" / "docs" / "flow_map"
#: 코드 근거를 찾을 사본 — 기본은 이 레포. 원본 커밋 사본으로 바꾸면(`use_source`) 같은 지도로 원본 쪽 색인을 짓는다(줄 번호는 anchor로 다시 찾는다).
SRC = ROOT
ORDER = ("hdr", "boot", "reg", "ing_t", "ing_p")


def rows():
    out = []
    for name in ORDER:
        f = MAP / f"{name}.json"
        for r in json.loads(f.read_text(encoding="utf-8")):
            r["_file"] = name
            out.append(r)
    return out


_src, _stmts = {}, {}
STATIC = "정적"          # 모듈 맨 위 문장(표 · 상수) — 근거로는 맞지만 읽을 때 서므로 추적으로는 못 센다


def use_source(path):
    """코드 근거를 찾을 사본을 바꾼다(캐시를 비운다)."""
    global SRC
    SRC = Path(path)
    _src.clear()
    _stmts.clear()


def _lines(file):
    if file not in _src:
        p = SRC / file
        _src[file] = p.read_text(encoding="utf-8").splitlines() if p.is_file() else None
    return _src[file]


def _stmt_starts(file):
    """줄 → (추적기가 설 줄, def인가, 그 문장 첫 줄) — 모듈 맨 위 문장은 None(읽을 때 서므로 조건으로 세지 않는다).

    - 함수 안 문장은 그 문장 첫 줄. 단 `if`/`elif`/`while` 머리면 **본문 첫 문장**(조건이 참이어서 그 갈래로 들어간 것만 센다).
    - `def` 머리는 그 함수가 불린 것(장식자가 있으면 장식자 줄 — 추적기는 co_firstlineno로 맞춘다)."""
    if file not in _stmts:
        tree = ast.parse((SRC / file).read_text(encoding="utf-8"))
        best = {}

        def visit(node, in_func):
            for ch in ast.iter_child_nodes(node):
                if isinstance(ch, ast.stmt):
                    is_def = isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef))
                    body = getattr(ch, "body", None)
                    head_end = (body[0].lineno - 1) if isinstance(body, list) and body and isinstance(body[0], ast.stmt) else ch.end_lineno
                    first = min([ch.lineno] + [d.lineno for d in getattr(ch, "decorator_list", [])])
                    if is_def:
                        at = first
                    elif not in_func:
                        at = None
                    elif isinstance(ch, (ast.If, ast.While)) and body:
                        at = body[0].lineno
                    else:
                        at = ch.lineno
                    for ln in range(first, max(first, head_end) + 1):
                        best[ln] = (at, is_def, ch.lineno)
                    visit(ch, in_func or is_def)
                else:
                    visit(ch, in_func)

        visit(tree, False)
        _stmts[file] = best
    return _stmts[file]


def resolve(c):
    """코드 근거 하나 → (파일, 문장 첫 줄, def인가) 또는 (파일, None, 까닭)."""
    src = _lines(c["file"])
    if src is None:
        return c["file"], None, "파일 없음"
    a = (c.get("anchor") or "").strip()
    ln = int(c.get("line") or 0)
    hit = None
    if a:
        near = [i for i in range(max(1, ln - 40), min(len(src), ln + 40) + 1) if a in src[i - 1]]
        if near:
            hit = min(near, key=lambda i: abs(i - ln))
        else:
            every = [i for i in range(1, len(src) + 1) if a in src[i - 1]]
            hit = every[0] if len(every) == 1 else None
            if hit is None:
                return c["file"], None, "anchor 못 찾음" if not every else f"anchor 여러 곳({len(every)})"
    else:
        hit = ln if 1 <= ln <= len(src) else None
        if hit is None:
            return c["file"], None, "줄 없음"
    st, is_def, _ = _stmt_starts(c["file"]).get(hit, (hit, False, hit))
    if st is None:
        return c["file"], None, STATIC
    return c["file"], st, is_def


def check():
    rs, bad, ids, static = rows(), [], {}, []
    for r in rs:
        ids.setdefault(r["id"], []).append(r["_file"])
        if not r.get("test"):
            bad.append(f"{r['id']}: 시험 이름 없음")
        if not r.get("code"):
            bad.append(f"{r['id']}: 코드 근거 없음")
        for c in r.get("code") or []:
            f, ln, why = resolve(c)
            if ln is None and why == STATIC:
                static.append(f"{r['id']}: {c['file']}:{c.get('line')}")
            elif ln is None:
                bad.append(f"{r['id']}: {c['file']}:{c.get('line')} — {why}")
    bad += [f"{k}: id 중복 {v}" for k, v in ids.items() if len(v) > 1]
    n = sum(len(r.get("code") or []) for r in rs)
    blind = [r["id"] for r in rs if all(resolve(c)[1] is None for c in r.get("code") or [])]
    print(f"[flow_map] 지도 {len(rs)}줄 · 코드 근거 {n}곳 · 문제 {len(bad)} · 표/상수 근거 {len(static)}곳"
          f" · 추적으로 못 세는 줄 {len(blind)}{(' ' + ' '.join(blind)) if blind else ''}")
    for b in bad:
        print("  " + b)
    return 0 if not bad else 1


def index():
    """{파일: {"line": {줄: [id…]}, "call": {줄: [id…]}}} — 추적기가 읽는다.

    줄 id와 함께 **지점 id**(`<줄 id>#<k>` — 그 줄의 k번째 코드 근거, 1부터)도 싣는다. 한 줄이 갈래 여럿(조건마다 다른 근거)을
    가지므로, 「줄에 닿음」(근거 하나라도)과 「갈래마다 닿음」(지점)을 따로 센다. 두 사본의 k는 같은 지도 줄 · 같은 차례라 맞댈 수 있다."""
    ix = {}
    for r in rows():
        for k, c in enumerate(r.get("code") or [], 1):
            f, ln, is_def = resolve(c)
            if ln is None:
                continue
            slot = ix.setdefault(f, {"line": {}, "call": {}})["call" if is_def is True else "line"]
            ids = slot.setdefault(str(ln), [])
            for t in (r["id"], f"{r['id']}#{k}"):
                if t not in ids:
                    ids.append(t)
    return ix


def rid(tok):
    """추적 기록의 낱말(줄 id 또는 지점 id) → 줄 id."""
    return tok.split("#", 1)[0]


def points():
    """{지점 id: (파일, 줄)} — 추적으로 셀 수 있는 코드 근거 전부(모듈 맨 위 표 · 상수는 뺀다)."""
    out = {}
    for r in rows():
        for k, c in enumerate(r.get("code") or [], 1):
            f, ln, _ = resolve(c)
            if ln is not None:
                out[f"{r['id']}#{k}"] = (f, ln)
    return out


def read_trace(d):
    """추적 기록 폴더 → [{argv, seq:[id…], hits:{id: n}}] (프로세스마다)."""
    out = []
    for f in sorted(Path(d).rglob("*_*.json")):
        try:
            t = json.loads(f.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if isinstance(t, dict) and isinstance(t.get("hits"), dict) and "seq" in t:   # 추적 기록만(색인 · 스냅샷은 건너뛴다)
            out.append(t)
        else:
            pass
    return out


def cover(d):
    rs = rows()
    hit = {}
    for t in read_trace(d):
        for k, n in (t.get("hits") or {}).items():
            hit[k] = hit.get(k, 0) + n
    pts = points()
    ph = {p for p in pts if p in hit}
    part = [r["id"] for r in rs if r["id"] in hit and any(p not in ph for p in pts if rid(p) == r["id"])]
    print(f"[flow_map cover] 갈래 지점(코드 근거) {len(ph)}/{len(pts)} · 근거 일부만 닿은 줄 {len(part)}")
    by = {}
    for r in rs:
        by.setdefault(r["_file"], [0, 0, []])
        by[r["_file"]][1] += 1
        if r["id"] in hit:
            by[r["_file"]][0] += 1
        else:
            by[r["_file"]][2].append(r["id"])
    tot = sum(v[0] for v in by.values())
    print(f"[flow_map cover] 닿은 지도 줄 {tot}/{len(rs)}")
    for k in ORDER:
        if k in by:
            a, b, miss = by[k]
            print(f"  {k:6} {a}/{b}  닿지 않음: {' '.join(miss[:40])}{' …' if len(miss) > 40 else ''}")
    return hit


def _cell(x):
    return str(x if x is not None else "").replace("|", "/").replace("\n", " ")


def render(out):
    L = ["# 원본 흐름 지도", "", "기준: 코드(v2 루트 = 원본 05b65d8 사본 + cli/ S2) · 구조도/명세는 원본 05b65d8. 양식은 README.md.", ""]
    cur = None
    for r in rows():
        if r["_file"] != cur:
            cur = r["_file"]
            L += [f"## {cur}", ""]
        code = "<br>".join(f"`{c['file']}:{c['line']}` {c.get('func') or ''}" for c in r.get("code", []))
        sd, sp, sc = r.get("structure_doc") or {}, r.get("spec") or {}, r.get("screen") or {}
        L += [f"### {r['id']} {_cell(r.get('stage'))}", "", "| 칸 | 내용 |", "|---|---|",
              f"| 조건 | {_cell(r.get('condition'))} |",
              f"| 판단 자리 · 선택지 | {_cell(r.get('site') or '—')} · {_cell(' / '.join(r.get('options') or []) or '—')} |",
              f"| 사람이 지정할 수 있는 것 | {_cell(r.get('human_can_set') or '—')} |",
              f"| 입력 | {_cell(r.get('input'))} |", f"| 산출물 | {_cell(r.get('output'))} |",
              f"| 다음 | {_cell(', '.join(r.get('next') or []) or '—')} |", f"| 코드 근거 | {code} |",
              f"| 구조도 | {_cell(sd.get('match'))} — {_cell(sd.get('ref'))}{(' · ' + _cell(sd['note'])) if sd.get('note') else ''} |",
              f"| 명세 | {_cell(sp.get('match'))} — {_cell(sp.get('ref'))}{(' · ' + _cell(sp['note'])) if sp.get('note') else ''} |",
              f"| v2 화면 | {_cell(sc.get('match'))} — {_cell(sc.get('where'))}{(' · ' + _cell(sc['note'])) if sc.get('note') else ''} |",
              f"| 시험 | `{_cell(r.get('test'))}` — {_cell(r.get('test_how'))} |",
              f"| 닿음 | {_cell(r.get('reached') or '—')} |",
              f"| 범위 | {_cell(r.get('scope'))}{(' · 결함: ' + _cell(r['defect'])) if r.get('defect') else ''} |", ""]
    Path(out).write_text("\n".join(L), encoding="utf-8")


def mark(argv):
    """`mark --path DIR… --branch JSON… [--why WHY.json]` — 추적 결과로 지도 줄의 「닿음」 칸을 다시 쓴다.
    화면=CLI 추적(path_compare --trace DIR)에 닿으면 「화면=CLI 대조」, 원본=v2 대조(branch_compare --out JSON의 v2 쪽)에 닿으면
    「원본=v2 CLI 대조」, 둘 다 아니면 「못 닿음 — 사유」(사유는 WHY.json {id: 사유} → 없으면 지난 사유를 둔다).
    지난번 닿았다가 이번에 빠진 줄은 따로 적는다(시험이 줄었거나 코드가 바뀐 것 — 사람이 본다)."""
    paths, branches, why, cur = [], [], {}, None
    for a in argv:
        if a in ("--path", "--branch", "--why"):
            cur = a
        elif cur == "--path":
            paths.append(a)
        elif cur == "--branch":
            branches.append(a)
        elif cur == "--why":
            why = json.loads(Path(a).read_text(encoding="utf-8"))
    if not paths or not branches:
        print("[flow_map mark] --path 와 --branch 를 둘 다 주어야 한다(빈 입력이면 모든 줄을 못 닿음으로 덮어쓴다)")
        return 2
    ph, bh = set(), set()
    for d in paths:
        for t in read_trace(d):
            ph |= {rid(k) for k in (t.get("hits") or {})}
    for f in branches:
        for sides in json.loads(Path(f).read_text(encoding="utf-8")).values():
            for st in sides.get("v2") or []:
                bh |= {rid(k) for k in (st.get("trace") or {}).get("set", [])}
    lost, n = [], {"화면": 0, "원본": 0, "못": 0}
    for name in ORDER:
        f = MAP / f"{name}.json"
        rs = json.loads(f.read_text(encoding="utf-8"))
        for r in rs:
            old = r.get("reached") or ""
            if r["id"] in ph:
                r["reached"], k = "화면=CLI 대조", "화면"
            elif r["id"] in bh:
                r["reached"], k = "원본=v2 CLI 대조", "원본"
            else:
                k = "못"
                if not old.startswith("못 닿음"):
                    lost.append(r["id"])
                r["reached"] = "못 닿음 — " + why[r["id"]] if r["id"] in why else (old if old.startswith("못 닿음") else "못 닿음")
            n[k] += 1
        f.write_text(json.dumps(rs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[flow_map mark] 화면=CLI 대조 {n['화면']} · 원본=v2 CLI 대조 {n['원본']} · 못 닿음 {n['못']}"
          + (f" · 지난번 닿았는데 이번에 빠짐: {' '.join(lost)}" if lost else ""))
    return 1 if lost else 0


def main(argv):
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    cmd = argv[0] if argv else "check"
    if cmd == "check":
        return check()
    if cmd == "index":
        Path(argv[1]).write_text(json.dumps(index(), ensure_ascii=False), encoding="utf-8")
        return 0
    if cmd == "render":
        render(argv[1])
        return 0
    if cmd == "cover":
        cover(argv[1])
        return 0
    if cmd == "mark":
        return mark(argv[1:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
