# -*- coding: utf-8 -*-
"""LLM 지점 · 판단 자리 목록 — 시스템 사본의 코드를 직접 읽어 센다(실행 0 · import 0 · AST).

세는 것:
- **LLM 호출 자리**: `gateway.chat(…)` · `gateway.ask(…)`(실호출 갈래) · `gateway.mock(…)`(mock 갈래 표시) · `embeddings.embed(…)`.
  호출 태그(`point=` 또는 `ask`의 첫 인자 · `mock`의 첫 인자)를 모듈 상수까지 풀어 적고, 태그 → 지점은 `gateway.CALL_TAGS`로 되돌린다.
- **지시문 파일**: `prompts/*.md`와, 코드가 부르는 지시문 이름(`gateway.prompt("x")` · `prompt_for("x", …)` · `ask`의 둘째 인자 · 모듈 상수 `PROMPT`).
- **판단 자리**: `cli/_io.SITES`와, 자리마다 묻는 호출(`_screen.need("<자리>", …)` · `site="<자리>"` · `_SITE` 표).

쓰기:
    python platform/tools/llm_points.py            # 표로 찍는다
    python platform/tools/llm_points.py --json     # JSON
    python platform/tools/llm_points.py --check    # platform/docs/llm_points.json(대조표가 근거로 삼은 목록)과 같은지 — 다르면 rc 1
    python platform/tools/llm_points.py --write    # platform/docs/llm_points.json을 다시 쓴다(대조표 문서는 손으로 맞춘다)
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCAN = ("core", "cli", "parser", "kit", "run.py", "router.py")
SNAP = ROOT / "platform" / "docs" / "llm_points.json"
GW_NAMES = {"gateway", "_gw", "_llm"}


def _files():
    for s in SCAN:
        p = ROOT / s
        yield from ([p] if p.is_file() else sorted(x for x in p.rglob("*.py") if "__pycache__" not in x.parts))


def _consts(tree):
    """모듈 최상위의 `NAME = "글"` · `A = B = "글"`."""
    out = {}
    for n in tree.body:
        if not isinstance(n, ast.Assign):
            continue
        if isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = n.value.value
        elif isinstance(n.value, ast.Tuple):                       # PROMPT, TAG = "a", "b"
            for t in n.targets:
                if isinstance(t, ast.Tuple) and len(t.elts) == len(n.value.elts):
                    for a, b in zip(t.elts, n.value.elts):
                        if isinstance(a, ast.Name) and isinstance(b, ast.Constant) and isinstance(b.value, str):
                            out[a.id] = b.value
    return out


def _val(node, consts):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return consts.get(node.id, f"<{node.id}>")
    return None if node is None else "<식>"


def _gw_call(node):
    f = node.func
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
        if f.value.id in GW_NAMES and f.attr in ("chat", "ask", "mock", "prompt", "prompt_for", "use_mock"):
            return f.attr
        if f.value.id in ("embeddings", "_EM") and f.attr == "embed":
            return "embed"
    return None


def _gateway_maps():
    t = ast.parse((ROOT / "core" / "llm" / "gateway.py").read_text(encoding="utf-8"))
    pts, tags = {}, {}
    for n in t.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in ("POINTS", "CALL_TAGS"):
            d = ast.literal_eval(n.value)
            (pts if n.targets[0].id == "POINTS" else tags).update(d)
    return pts, tags


def scan():
    points, tags = _gateway_maps()
    calls, prompt_refs, mock_checks = [], [], []
    for p in _files():
        rel = str(p.relative_to(ROOT))
        if rel == "core/llm/gateway.py":
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        consts = _consts(tree)
        if "PROMPT" in consts and rel.startswith("core/"):
            prompt_refs.append({"name": consts["PROMPT"], "at": f"{rel} (PROMPT)"})
        stack = []

        def walk(node):
            fn = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            if fn:
                stack.append(node.name)
            if isinstance(node, ast.Call):
                k = _gw_call(node)
                kw = {x.arg: x.value for x in node.keywords if x.arg}
                where = f"{rel}:{node.lineno}"
                func = stack[-1] if stack else "<모듈>"
                if k in ("prompt", "prompt_for") and node.args:
                    prompt_refs.append({"name": _val(node.args[0], consts), "at": where})
                elif k == "chat":
                    tag = _val(kw.get("point"), consts) or "chat"
                    calls.append({"kind": "chat", "tag": tag, "at": where, "func": func, "schema": "json_schema" in kw})
                elif k == "ask" and node.args:
                    tag = _val(node.args[0], consts)
                    pr = _val(node.args[1], consts) if len(node.args) > 1 else None
                    if pr:
                        prompt_refs.append({"name": pr, "at": where})
                    calls.append({"kind": "ask", "tag": tag, "at": where, "func": func, "prompt": pr, "mock": "mock" in kw})
                elif k == "mock" and node.args:
                    calls.append({"kind": "mock", "tag": _val(node.args[0], consts), "at": where, "func": func})
                elif k == "embed":
                    calls.append({"kind": "embed", "tag": "embed", "at": where, "func": func})
                elif k == "use_mock":
                    mock_checks.append({"at": where, "func": func, "file": rel})
                elif k is None and isinstance(kw.get("point"), ast.Constant):       # 태그를 넘겨받아 부르는 자리(matcher.decide(point="coord_tag"))
                    calls.append({"kind": "forward", "tag": kw["point"].value, "at": where, "func": func})
            for c in ast.iter_child_nodes(node):
                walk(c)
            if fn:
                stack.pop()

        walk(tree)
    for c in calls:
        c["point"] = c["tag"] if c["tag"] in points else tags.get(c["tag"], c["tag"])
    # 점검 도구(`llm-check`)의 왕복 호출은 지점 목록을 도는 시험이라 LLM 지점이 아니다 — 따로 센다
    probe = [c for c in calls if c["at"].startswith("core/llm/check.py")]
    calls = [c for c in calls if c not in probe]
    files = sorted(x.stem for x in (ROOT / "prompts").glob("*.md"))
    names = {f.split("_", 1)[1]: f for f in files}
    used = sorted({r["name"] for r in prompt_refs if r["name"] and not r["name"].startswith("<")})
    sites, site_at = _sites()
    # 태그를 넘겨받아 부르는 일반 함수(matcher.judge의 point=<인자>)는 이름이 안 정해진 자리라 따로 둔다
    passthru = [c for c in calls if not c["tag"] or str(c["tag"]).startswith("<")]
    calls = [c for c in calls if c not in passthru]
    tag_set = sorted({c["tag"] for c in calls})
    return {
        "points_official": points, "call_tags": tags,
        "tags_in_code": tag_set,
        "points_in_code": sorted({c["point"] for c in calls}),
        "calls": calls, "probe_calls": probe, "passthru_calls": passthru, "mock_checks": mock_checks,
        "prompt_files": files,
        "prompt_used": used,
        "prompt_unused": sorted(set(names) - set(used)),
        "prompt_missing": sorted(set(used) - set(names)),
        "sites": sites, "site_at": site_at,
        "count": {"official_points": len(points), "call_tags": len(tags), "tags_in_code": len(tag_set),
                  "chat_calls": sum(c["kind"] == "chat" for c in calls), "ask_calls": sum(c["kind"] == "ask" for c in calls),
                  "mock_marks": sum(c["kind"] == "mock" for c in calls), "embed_calls": sum(c["kind"] == "embed" for c in calls),
                  "forward_calls": sum(c["kind"] == "forward" for c in calls), "use_mock_checks": len(mock_checks),
                  "prompt_files": len(files), "sites": len(sites)},
    }


def _sites():
    t = ast.parse((ROOT / "cli" / "_io.py").read_text(encoding="utf-8"))
    sites = []
    for n in t.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "SITES":
            sites = sorted(ast.literal_eval(n.value.args[0]))
    at = {s: [] for s in sites}
    for p in _files():
        rel = str(p.relative_to(ROOT))
        if rel == "cli/_io.py":
            continue
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value in at:
                    at[node.value].append(f"{rel}:{node.lineno}")
                elif node.value.startswith(".") and any(s.endswith(node.value) for s in sites):     # ("register" | "ingest") + ".sheet_roles"
                    for s in sites:
                        if s.endswith(node.value):
                            at[s].append(f"{rel}:{node.lineno} (구간 + {node.value})")
    return sites, at


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    got = scan()
    keep = {k: got[k] for k in ("count", "tags_in_code", "points_in_code", "prompt_files", "prompt_used", "prompt_unused", "sites")}
    keep["calls"] = [{k: c[k] for k in ("kind", "tag", "point", "func")} | {"file": c["at"].split(":")[0]} for c in got["calls"]]
    if a.write:
        SNAP.write_text(json.dumps(keep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"썼다 — {SNAP.relative_to(ROOT)}")
        return 0
    if a.check:
        old = json.loads(SNAP.read_text(encoding="utf-8"))
        bad = [k for k in keep if keep[k] != old.get(k)]
        if bad:
            print("[다름] 대조표가 근거로 삼은 목록과 코드가 다르다 — " + " · ".join(bad))
            for k in bad:
                if isinstance(keep[k], list):
                    print(f"  {k}: 더해짐 {[x for x in keep[k] if x not in old.get(k, [])][:8]} · 빠짐 {[x for x in old.get(k, []) if x not in keep[k]][:8]}")
                else:
                    print(f"  {k}: 지금 {keep[k]} · 목록 {old.get(k)}")
            print("  ▶ 코드가 바뀌었으면 대조표(platform/docs/10_LLM지점_대조표.md)를 맞추고 --write")
            return 1
        print(f"[같음] LLM 지점 목록 — {keep['count']}")
        return 0
    if a.json:
        print(json.dumps(got, ensure_ascii=False, indent=1))
        return 0
    c = got["count"]
    print(f"공식 지점(gateway.POINTS) {c['official_points']} · 호출 태그(CALL_TAGS) {c['call_tags']} · 코드에 쓰인 태그 {c['tags_in_code']} · "
          f"chat {c['chat_calls']} · ask {c['ask_calls']} · mock 표시 {c['mock_marks']} · embed {c['embed_calls']} · 지시문 파일 {c['prompt_files']} · 판단 자리 {c['sites']}")
    for tag in got["tags_in_code"]:
        cs = [x for x in got["calls"] if x["tag"] == tag]
        print(f"- {tag} (지점 {cs[0]['point']}): " + " · ".join(f"{x['kind']} {x['at']} {x['func']}" for x in cs))
    print("지시문 안 쓰임:", got["prompt_unused"], "· 없는 지시문:", got["prompt_missing"])
    for s in got["sites"]:
        print(f"  {s}: {' · '.join(got['site_at'][s][:3]) or '(묻는 자리 없음)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
