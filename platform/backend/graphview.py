# -*- coding: utf-8 -*-
"""결과 보기 재료 — 이 세계의 그래프 · 인입 기록을 **읽기만** 해서 화면 재료로 바꾼다(쓰기 0 · LLM 0 · 시스템 판단 0).

- 공정 묶음 그래프: 골격 공정 노드를 묶음 중심으로, 나머지 노드는 이어진 공정 묶음에 든다(엣지를 따라 가장 가까운 묶음). 노드 크기 = 연결 수.
- 단계별 되감기: 인입 기록(`work/ingest_log/<doc>.json` rows — 원본이 **처리한 차례대로** 적은 줄)을 원문 위치(locator)마다 한 단계로 묶는다.
  단계 = 행 읽기(그 위치의 값) → 노드 찾기(값마다 경로 · 판정 · 고른 노드) → 연결(그 줄이 이은 관계). 실행은 그대로 빠르고, 화면이 기록을 되감는다.
- 연결 근거: 그 줄에 원본이 적은 것만 — 원문 값 · 후보 수 · (있으면) 가까운 후보 · 고른 노드 · 경로(골격 정확 일치 · 사전 별칭 · 문서 좌표 ·
  후보 판정 · 새 노드 · 보류) · 확신. 검토 큐(`data/review_queue.json`) · 청크(`data/chunks.json`)에서 그 위치의 것을 더한다. 원본이 남기지
  않은 것(모든 후보와 점수 · LLM 이유)은 만들지 않는다 — 화면에 「원본 기록 없음」.
- 노드 · 관계 표: 그래프 노드 · 엣지마다 출처(원문 위치) · 근거(그 노드에 내려앉은 줄의 경로 · 판정).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict, deque
from pathlib import Path

import views

#: 경로(원본 `path`) → 사람 말
PATH_KO = {"skeleton": "골격 정확 일치", "dictionary": "사전 · 별칭 일치", "path_compat": "문서 좌표(같은 공정 아래 같은 이름)",
           "scope+judge": "공정 범위 후보 판정", "embedding+judge": "뜻이 가까운 후보 판정", "overlap+judge": "글자 겹침 후보 판정",
           "replay": "앞 판정 다시 씀", "memo": "기억해 둔 답", "none": "후보 찾기 없음"}
VERDICT_KO = {"anchor": "공정 좌표", "match": "기존 노드에 붙음", "new": "새 노드", "uncertain": "확신 낮음 — 검토로", "orphan": "보류(소속 공정 미확인)",
              "attached": "값 · 글로 붙음", "pending": "보류", "mention": "언급만"}
QUEUE_KO = {"auto_node": "자동 노드(검토 대상)", "missing_field": "빈 칸", "spec_conflict": "규격 값 다름", "orphan_anchor": "소속 공정 미확인",
            "hierarchy_unresolved": "계층 미정", "coord_mismatch": "공정 짝 어긋남", "duplicate_doc_hold": "같은 내용 문서 — 보류",
            "parse_failure": "파싱 실패"}
CAT_KO = {"Process": "공정", "Unit": "설비", "Property": "특성", "Failure": "고장", "FailureEffect": "고장 영향", "Material": "자재"}


def _read(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _layers(home):
    d = Path(home) / "data"
    return sorted(p.parent.name for p in d.glob("*/graph.json")) if d.is_dir() else []


def _load(home):
    nodes, edges = {}, []
    for ly in _layers(home):
        g = views._graph(home, ly)
        nodes.update(g.nodes)
        edges += [dict(e, layer=ly) for e in g.edges]
    return nodes, edges


def ekey(e):
    return f'{e["src"]}|{e.get("rel")}|{e["dst"]}'


def keys(home):
    """이 세계 그래프의 노드 id · 엣지 열쇠 — 견본을 넣기 전에 적어 「이 파일이 더한 것」을 가른다."""
    n, e = _load(home)
    return {"nodes": sorted(n), "edges": sorted(ekey(x) for x in e)}


# ---------------------------------------------------------------- 공정 묶음
def clusters(nodes, edges):
    """골격 공정을 묶음 중심으로 — 공정 나무(part_of)의 뿌리가 하나면 그 아래 첫 단 공정들이 중심, 여럿이면 뿌리들이 중심.
    공정 노드는 나무를 거슬러 그 중심에, 나머지는 엣지를 따라 가장 가까운(먼저 닿는) 묶음에. 닿지 않으면 「공정 밖」."""
    proc = {i for i, n in nodes.items() if n.get("category") == "Process"}
    parent = {}
    for e in edges:
        if e.get("rel") == "part_of" and e["src"] in proc and e["dst"] in proc:
            parent.setdefault(e["src"], e["dst"])
    roots = [i for i in proc if i not in parent and nodes[i].get("status") == "seed"]
    kids = defaultdict(list)
    for c, p in parent.items():
        kids[p].append(c)
    if len(roots) == 1 and kids.get(roots[0]):
        centers = sorted(kids[roots[0]], key=lambda i: nodes[i].get("canonical") or "")
        top = roots[0]
    else:
        centers, top = sorted(roots, key=lambda i: nodes[i].get("canonical") or ""), None
    cset, of = set(centers), {}
    for i in proc:
        x, seen = i, set()
        while x not in cset and x in parent and x not in seen:
            seen.add(x)
            x = parent[x]
        if x in cset:
            of[i] = x
    if top:
        of[top] = top
    adj = defaultdict(list)
    for e in edges:
        if e["src"] in nodes and e["dst"] in nodes:
            adj[e["src"]].append(e["dst"])
            adj[e["dst"]].append(e["src"])
    q = deque(sorted(of, key=lambda i: (i not in cset, i)))
    while q:
        x = q.popleft()
        for y in adj[x]:
            if y not in of:
                of[y] = of[x]
                q.append(y)
    out = [{"id": c, "name": nodes[c].get("canonical"), "center": c} for c in centers]
    if top:
        out.insert(0, {"id": top, "name": f"{nodes[top].get('canonical')}(맨 위)", "center": top})
    if any(i not in of for i in nodes):
        out.append({"id": "_none", "name": "공정 밖", "center": None})
    return out, {i: of.get(i, "_none") for i in nodes}


# ---------------------------------------------------------------- 원문 위치
def where(loc, colmap=None, field=None):
    """인입 기록의 위치 글 → 원문 자리 — 표 `시트!R4` · 산문 `시트!R2-R6` · Word `본문!P2-P12` · PPT `슬라이드 3` · `S7-TB1`."""
    loc = str(loc or "")
    m = re.fullmatch(r"(.+)!R(\d+)(?:-R(\d+))?", loc)
    if m:
        sheet, r1, r2 = m[1], int(m[2]), int(m[3] or m[2])
        col = ((colmap or {}).get(sheet) or ({}, None))[0].get(field) if field else None
        return {"sheet": sheet, "r1": r1, "r2": r2, "col": col}
    m = re.fullmatch(r"(.+)!P(\d+)(?:-P(\d+))?", loc)    # Word 산문 — 문단 번호(원문 보기의 index)
    if m:
        return {"sheet": m[1], "r1": int(m[2]), "r2": int(m[3] or m[2]), "col": None, "para": True}
    m = re.match(r"(?:슬라이드\s*|S)(\d+)", loc)
    if m:
        return {"slide": int(m[1]), "part": None if loc.startswith("슬라이드") else loc}
    return {"raw": loc}


def reason(r):
    """그 줄의 「고른 이유」 — 원본이 적은 경로 · 판정 · 후보 수 · 확신 · 보류 까닭만으로(지어내지 않는다)."""
    p, v, n = r.get("path") or "none", r.get("verdict"), r.get("candidates_n") or 0
    s, c = r.get("surface"), r.get("canonical")
    if v in ("pending", "orphan"):
        return f"보류 — {r.get('hold') or VERDICT_KO.get(v)}"
    if v == "attached":
        return "이 행의 개체에 값 · 글로 붙음"
    if v == "anchor":
        return "이 행의 공정 — 골격 공정 이름과 정확히 같음" if p == "skeleton" else f"이 행의 공정 — {PATH_KO.get(p, p)}"
    if p == "skeleton":
        return "골격 노드 이름과 정확히 같음"
    if p == "dictionary":
        last = (c or "").split("::")[-1]
        return f"사전 별칭 「{s}」 → 「{last}」" if s and c and s != last else "사전에 있는 이름과 같음"
    if p == "path_compat":
        return f"문서 좌표 — 같은 공정 아래 같은 이름(후보 {n})"
    if p.endswith("judge"):
        conf = r.get("confidence")
        if v == "new":
            return f"{PATH_KO.get(p, p)} — 후보 {n}개 가운데 같은 것이 없어 새 노드"
        return f"{PATH_KO.get(p, p)} — 후보 {n}개 가운데 고름" + (f" · 확신 {conf:.2f}" if conf else "")
    if p in ("replay", "memo"):
        return PATH_KO[p]
    if v == "new":
        return "후보 없음 — 새 노드"
    return VERDICT_KO.get(v, v or "")


# ---------------------------------------------------------------- 견본별 · 문서별
def _sample_docs(steps, x):
    """그 견본이 인입한 문서 id — 인입 명령의 문서 파일 이름 줄기(원본 doc_id 규칙)."""
    out = []
    for st in steps[x["from"]:x["to"]]:
        c = st.get("cmd") or []
        if c[:1] == ["ingest-file"] and len(c) > 1:
            d = Path(c[1]).stem
            if d not in out:
                out.append(d)
    return out


def _doc_detail(home, doc_id, nodes, grid):
    led = _read(home / "work" / "ingest_log" / f"{doc_id}.json") or _read(home / "work" / "ingest_log" / f"{doc_id}.partial.json") or {}
    parsed = _read(home / "work" / "parsed" / f"{doc_id}.json") or {}
    labels = parsed.get("field_labels") or {}
    sheets = {s["name"]: s for s in (grid or {}).get("sheets") or []}
    colmap = {name: views._header_cols(s, labels) for name, s in sheets.items()}
    by_name = defaultdict(list)
    for i, n in nodes.items():
        by_name[n.get("canonical")].append(i)
    rows = []
    for k, r in enumerate(led.get("rows") or []):
        links = []
        for a in r.get("attached") or []:
            other = (by_name.get(a.get("other")) or [None])[0]
            links.append({"rel": a.get("rel"), "other": a.get("other"), "other_id": other, "dir": a.get("dir"), "how": a.get("path")})
        rows.append({"k": k, "locator": r.get("locator"), "at": where(r.get("locator"), colmap, r.get("field")),
                     "field": r.get("field"), "label": labels.get(r.get("field")) or r.get("field"), "role": r.get("role"),
                     "surface": r.get("surface"), "canonical": r.get("canonical"), "node_id": r.get("node_id"),
                     "node_ok": bool(r.get("node_id") and r["node_id"] in nodes), "category": r.get("category"),
                     "path": r.get("path"), "path_ko": PATH_KO.get(r.get("path") or "none"), "verdict": r.get("verdict"),
                     "verdict_ko": VERDICT_KO.get(r.get("verdict"), r.get("verdict")), "candidates_n": r.get("candidates_n"),
                     "confidence": r.get("confidence"), "queue": r.get("queue_kind"), "queue_ko": QUEUE_KO.get(r.get("queue_kind")),
                     "hold": r.get("hold"), "scope": r.get("scope"), "nearest": r.get("nearest"), "emb_top": r.get("emb_top"),
                     "narrow": r.get("narrow"), "judge2": r.get("judge2"), "connect": r.get("connect"), "links": links,
                     "why": reason(r), "raw": r})
    # 단계 — 원문 위치가 바뀔 때마다 한 단계(원본이 처리한 차례 그대로)
    steps = []
    for r in rows:
        if not steps or steps[-1]["locator"] != r["locator"]:
            again = any(s["locator"] == r["locator"] for s in steps)
            steps.append({"i": len(steps), "locator": r["locator"], "at": r["at"], "rows": [], "again": again})
        steps[-1]["rows"].append(r["k"])
    for s in steps:
        rs = [rows[k] for k in s["rows"]]
        s["found"] = [r["k"] for r in rs if r["role"] in ("anchor", "entity")]
        s["nodes"] = sorted({r["node_id"] for r in rs if r["node_ok"]})
        s["links"] = [dict(lk, src=r["node_id"]) for r in rs for lk in r["links"]]
        s["held"] = sum(1 for r in rs if r["verdict"] in ("pending", "orphan", "uncertain"))
    queue = []
    for x in _read(home / "data" / "review_queue.json", []) or []:
        if x.get("doc_id") != doc_id:
            continue
        pv = (x.get("payload") or {}).get("provenance") or ""
        queue.append({"kind": x.get("kind"), "kind_ko": QUEUE_KO.get(x.get("kind"), x.get("kind")), "reason": x.get("reason"),
                      "locator": pv.split("#", 1)[1] if "#" in pv else None, "node_id": (x.get("payload") or {}).get("node_id"),
                      "raw": x})
    book = (_read(home / "data" / "chunks.json") or {}).get("chunks") or {}
    chunks = [{"id": cid, "locator": c.get("source_locator"), "text": c.get("text"), "field": (c.get("meta") or {}).get("label"),
               "owner": (c.get("meta") or {}).get("owner")} for cid, c in book.items() if c.get("doc_id") == doc_id]
    return {"doc_id": doc_id, "rows": rows, "steps": steps, "queue": queue, "chunks": chunks, "result": led.get("result") or {},
            "has_log": bool(led), "header": {s: {"row": v[1], "cols": v[0]} for s, v in colmap.items()}}


def lib_view(home, lib, steps, sid, grid):
    """견본 묶음 결과 보기 — 그래프 전부(묶음 · 연결 수 · 견본별 새 것) + 고른 견본의 문서마다 되감기 단계 · 근거 · 큐 · 청크."""
    home = Path(home)
    nodes, edges = _load(home)
    groups, of = clusters(nodes, edges)
    deg = defaultdict(int)
    for e in edges:
        deg[e["src"]] += 1
        deg[e["dst"]] += 1
    now = {"nodes": set(nodes), "edges": {ekey(e) for e in edges}}
    added_n, added_e, samples_out = {}, {}, []
    for j, x in enumerate(lib):
        nxt = lib[j + 1]["before"] if j + 1 < len(lib) else now
        bn, be = set(x["before"]["nodes"]), set(x["before"]["edges"])
        newn, newe = set(nxt["nodes"]) - bn, set(nxt["edges"]) - be
        for i in newn:
            added_n.setdefault(i, x["id"])
        for k in newe:
            added_e.setdefault(k, x["id"])
        sts = steps[x["from"]:x["to"]]
        run = any(s.get("rc") is None for s in sts) and not any(s.get("rc") not in (None, 0) for s in sts)
        rc = next((s["rc"] for s in sts if s.get("rc") not in (None, 0)), None if run else 0)
        samples_out.append({"id": x["id"], "n": x["n"], "rc": rc, "running": run, "docs": _sample_docs(steps, x),
                            "cmds": [" ".join(s["cmd"]) for s in sts], "new_nodes": len(newn & now["nodes"]),
                            "new_edges": len(newe & now["edges"])})
    cur = next((s for s in samples_out if s["id"] == sid), None)
    docs = [_doc_detail(home, d, nodes, grid) for d in (cur or {}).get("docs", [])]
    pre = tuple(f"{d['doc_id']}#" for d in docs)
    out_nodes = []
    for i, n in nodes.items():
        prov = [p for p in n.get("provenance") or [] if p != "seed"]
        out_nodes.append({"id": i, "name": n.get("canonical"), "short": str(n.get("canonical") or "").split("::")[-1],
                          "category": n.get("category"), "cat_ko": CAT_KO.get(n.get("category"), n.get("category")),
                          "layer": n.get("layer"), "status": n.get("status"), "tier": n.get("tier"), "degree": deg[i],
                          "group": of[i], "prov": prov[:40], "prov_n": len(prov), "added_by": added_n.get(i),
                          "in_doc": bool(pre) and any(str(p).startswith(pre) for p in prov),
                          "aliases": [a.get("surface") for a in n.get("aliases") or [] if a.get("surface")][:12]})
    out_edges = []
    for e in edges:
        k = ekey(e)
        prov = [p for p in e.get("provenance") or [] if p != "seed"]
        out_edges.append({"key": k, "src": e["src"], "dst": e["dst"], "rel": e.get("rel"), "status": e.get("status"), "layer": e.get("layer"),
                          "prov": prov[:20], "added_by": added_e.get(k), "in_doc": bool(pre) and any(str(p).startswith(pre) for p in prov)})
    gsum = defaultdict(lambda: {"n": 0, "seed": 0, "new": 0, "doc": 0, "deg": 0})
    for n in out_nodes:
        g = gsum[n["group"]]
        g["n"] += 1
        g["seed"] += n["status"] == "seed"
        g["new"] += bool(sid and n["added_by"] == sid)
        g["doc"] += n["in_doc"]
        g["deg"] += n["degree"]
    gl = [dict(g, **gsum[g["id"]]) for g in groups if gsum[g["id"]]["n"]]
    return {"samples": samples_out, "cur": sid, "groups": gl, "nodes": out_nodes, "edges": out_edges, "docs": docs,
            "counts": {"nodes": len(nodes), "edges": len(edges), "seed": sum(1 for n in nodes.values() if n.get("status") == "seed")}}
