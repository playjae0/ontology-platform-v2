# -*- coding: utf-8 -*-
"""작업대 보기 재료 — 시스템이 상태 자리에 **이미 쓴 산출물**을 읽기만 해서 화면 재료로 바꾼다(쓰기 0 · 시스템 import는 그래프 읽기의 GraphStore 하나).

- `ledger_view` — 등록 검수 자리(`registry/review/<doc_type>/`)의 열 판정 대장 · 헤더/데이터 행 · 관문 결과.
  등록 격자(행 번호 클릭 → 헤더 끝 · 데이터 시작, 열 머리 클릭 → 역할)가 이 재료로 그려진다.
- `cells_view` — 인입 판정 대장(`work/ingest_log/<doc>.json`) + 파싱 계약(`work/parsed/<doc>.json`의 `field_labels`)
  + 층 그래프(시스템 `core.graph.GraphStore`로 읽는다 — 저장 파일을 아는 코드는 core/graph.py 하나) → 원본 셀 하나마다 판정 · 노드 · 엣지. 셀 판정 색 · 셀↔노드 · 작은 그래프가 이 재료다.
  쓰기 전(`ingest.go.write_result` 물음 중)에도 대장은 이미 있다 — 그때 노드는 아직 그래프에 없을 수 있다(`written` 거짓).

읽는 파일의 꼴은 시스템 `core/build/ledger.py` · `cli/register/ledger.py`가 쓰는 그대로다. 꼴이 바뀌면 여기만 고친다.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]          # 레포 루트 = 시스템 사본


def _graph(home, layer):
    """층 그래프 읽기 — 시스템의 유일한 입구 `GraphStore.for_layer`를 쓴다(B6 경계 · 읽기만)."""
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    from core.graph import GraphStore
    return GraphStore.for_layer(layer, data_dir=Path(home) / "data").load()


def _read(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def col_name(i):
    """0 → A."""
    s, i = "", i + 1
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


# ---------------------------------------------------------------- 등록
_EXP = re.compile(r"""["'](header_row|data_start_row)["']\s*\]?\s*[:=]\s*(\[[^\]]*\]|\d+)""")
_GATE = re.compile(r"\[(PASS|FAIL|WARN)\]\s+(G\w+)\s+(.*)")


def ledger_view(home, doc_type):
    """등록 검수 재료 — 없으면 `{"none": True}`."""
    d = Path(home) / "registry" / "review" / str(doc_type)
    cols, st = _read(d / "columns.json"), _read(d / "state.json")
    if not cols or not st:
        return {"none": True, "doc_type": doc_type}
    exp = {}
    cur = d / "adapter.py"                         # 지시 뒤에는 state.adapter가 새 판(adapter_revN.py)을 가리킨다
    if isinstance(st.get("adapter"), str):
        p = Path(home) / "registry" / st["adapter"]
        if p.is_file():
            cur = p
    try:
        for k, v in _EXP.findall(cur.read_text(encoding="utf-8")):
            exp[k] = json.loads(v)                 # 뒤의 것이 이긴다 — 사람 지시 구획(B220 ③)이 어댑터 끝에 붙는다
    except OSError:
        pass
    gate = []
    for ln in str(st.get("harness_out") or "").splitlines():
        m = _GATE.search(ln)
        if m:
            gate.append({"v": m[1], "code": m[2], "text": m[3].strip()})
    ap = _read(d / "approval.json")
    return {"doc_type": doc_type, "revision": st.get("revision"), "samples": st.get("samples") or [],
            "approved": {"by": ap.get("승인자"), "at": ap.get("시점")} if isinstance(ap, dict) else None,
            "header_row": exp.get("header_row"), "data_start_row": exp.get("data_start_row"),
            "columns": cols.get("columns") or [], "gate": gate,
            "fail": [g for g in gate if g["v"] == "FAIL"],
            "instructions": [{"n": i.get("n"), "by": i.get("by"), "text": i.get("instruction")} for i in st.get("instructions") or []]}


# ---------------------------------------------------------------- 인입 · 결과
def _header_cols(sheet, labels):
    """`field_labels`의 헤더 이름이 가장 많이 선 행 → {필드: 열문자} · 헤더 행 번호."""
    cells, want = sheet.get("cells") or {}, {v: k for k, v in labels.items() if v}
    best, row = {}, None
    for r in range(1, min(int(sheet.get("max_row") or 0), 30) + 1):
        hit = {}
        for c in range(int(sheet.get("max_col") or 0)):
            v = str(cells.get(f"{col_name(c)}{r}") or "").strip()
            if v in want and want[v] not in hit:
                hit[want[v]] = col_name(c)
        if len(hit) > len(best):
            best, row = hit, r
    return best, row


def cells_view(home, doc_id, grid):
    """원본 셀 ↔ 판정 · 노드 — 판정 대장이 없으면 `{"none": True}`."""
    home = Path(home)
    led = _read(home / "work" / "ingest_log" / f"{doc_id}.partial.json") or _read(home / "work" / "ingest_log" / f"{doc_id}.json")
    parsed = _read(home / "work" / "parsed" / f"{doc_id}.json") or {}
    if not led or not led.get("rows"):
        return {"none": True, "doc_id": doc_id}
    labels = parsed.get("field_labels") or {}
    sheets = {s["name"]: s for s in (grid or {}).get("sheets") or []}
    colmap = {name: _header_cols(s, labels) for name, s in sheets.items()}
    graph, layers = {"nodes": {}, "edges": []}, sorted({r.get("layer") for r in led["rows"] if r.get("layer")})
    for lay in layers:
        g = _graph(home, lay)
        graph["nodes"].update(g.nodes)
        graph["edges"] += g.edges
    cells, used = {}, set()
    for r in led["rows"]:
        sheet, _, rr = str(r.get("locator") or "").partition("!")
        m = re.fullmatch(r"R(\d+)", rr)
        col = (colmap.get(sheet) or ({}, None))[0].get(r.get("field"))
        if not m or not col:
            continue
        key = f"{sheet}!{col}{m[1]}"
        cells[key] = {k: r.get(k) for k in ("field", "role", "surface", "canonical", "verdict", "node_id", "queue_kind",
                                             "hold", "category", "scope", "attached", "path", "candidates_n", "confidence")}
        cells[key]["label"] = labels.get(r.get("field"))
        if r.get("node_id"):
            used.add(r["node_id"])
    pre = f"{doc_id}#"
    nodes = {}
    for nid in used:
        n = graph["nodes"].get(nid)
        if not n:
            continue
        nodes[nid] = {"id": nid, "canonical": n.get("canonical"), "category": n.get("category"), "status": n.get("status"),
                      "layer": n.get("layer"), "tier": n.get("tier"),
                      "aliases": [a.get("surface") for a in n.get("aliases") or [] if a.get("surface")],
                      "rows": sorted({p[len(pre):] for p in n.get("provenance") or [] if str(p).startswith(pre)})}
    edges = [{"src": e["src"], "rel": e.get("rel"), "dst": e["dst"], "status": e.get("status")}
             for e in graph["edges"] if e.get("src") in used or e.get("dst") in used]
    for e in edges:                                       # 엣지 끝의 노드(문서 밖 — 골격 · 상위)도 이름은 보이게
        for nid in (e["src"], e["dst"]):
            if nid not in nodes and nid in graph["nodes"]:
                n = graph["nodes"][nid]
                nodes[nid] = {"id": nid, "canonical": n.get("canonical"), "category": n.get("category"), "status": n.get("status"),
                              "layer": n.get("layer"), "tier": n.get("tier"), "aliases": [], "rows": [], "outside": True}
    return {"doc_id": doc_id, "written": any(nid in graph["nodes"] for nid in used if graph["nodes"].get(nid, {}).get("status") != "seed")
            or bool(edges and any(e.get("status") != "seed" for e in edges)),
            "header": {s: {"row": v[1], "cols": v[0]} for s, v in colmap.items()}, "labels": labels,
            "cells": cells, "nodes": nodes, "edges": edges, "result": led.get("result") or {}}


def parsed_view(home, doc_id, grid):
    """파싱 계약(`work/parsed/<doc>.json`) → 구조 겹침 재료 — 행마다 공정(띠 색) · 상동(〃)이 풀린 값.

    `〃`는 원본 칸 글자 그대로이고, 풀린 값은 어댑터가 낸 조각(record)의 같은 필드 값이다(시스템 계약 ③ — 상동 해소)."""
    parsed = _read(Path(home) / "work" / "parsed" / f"{doc_id}.json")
    if not parsed or not parsed.get("records"):
        return {"none": True, "doc_id": doc_id}
    labels = parsed.get("field_labels") or {}
    sheets = {s["name"]: s for s in (grid or {}).get("sheets") or []}
    colmap = {name: _header_cols(s, labels) for name, s in sheets.items()}
    rows, ditto = {}, []
    for rec in parsed["records"]:
        sheet, _, rr = str(rec.get("source_locator") or "").partition("!")
        m = re.fullmatch(r"R(\d+)", rr)
        if not m:
            continue
        rows[f"{sheet}!{m[1]}"] = {"group": rec.get("process_group"), "process": rec.get("process_ref"), "no": rec.get("process_no")}
        cols, cells = (colmap.get(sheet) or ({}, None))[0], (sheets.get(sheet) or {}).get("cells") or {}
        for f, col in cols.items():
            raw = str(cells.get(f"{col}{m[1]}") or "").strip()
            if raw in ("〃", '"', "″", "''", "동일", "상동") and rec.get(f) not in (None, ""):
                ditto.append({"cell": f"{sheet}!{col}{m[1]}", "raw": raw, "value": rec.get(f), "field": f})
    return {"doc_id": doc_id, "payload_kind": parsed.get("payload_kind"), "doc_type": parsed.get("doc_type"),
            "header": {s: {"row": v[1], "cols": v[0]} for s, v in colmap.items()}, "labels": labels,
            "rows": rows, "ditto": ditto, "records": len(parsed["records"])}


# ---------------------------------------------------------------- 정보층 스키마 — 열 ↔ 필드 연결
_ROLE_KO = {"anchor": "공정 좌표", "entity": "개체(노드)", "attribute": "값 — 개체에 붙음", "content": "글 — 개체에 붙음", "meta": "그래프 밖"}


def _schema_file(home, work, doc_type, st):
    """이 등록이 쓰는 문서 유형 스키마 — 검수 상태의 `schema`(초안 판) → 활성 등록부 → fixture 순."""
    for p in (st.get("schema"), Path(home) / "registry" / "schemas" / f"{doc_type}.json",
              Path(work or "") / "fixtures" / "fixtures" / "schemas" / f"{doc_type}.json"):
        if p and Path(p).is_file():
            return Path(p)
    return None


def schema_view(home, work, doc_type):
    """등록 화면 오른쪽 「정보층 스키마」 재료 — 읽기만.

    - 층의 카테고리(정의문)와 부모 관계: `layers/common.json` · `layers/<층>/config.json`(시스템 사본 그대로)
    - 이 형식의 필드: 문서 유형 스키마 `fields` + `use_blocks`로 합류한 블록 필드(`schemas/blocks.json`) + 구조 필드(`_structural`)
    - 열 ↔ 필드: 열 판정 대장(`registry/review/<형식>/columns.json`) — 시스템이 **받아 적은** 연결(화면이 지은 것이 아니다)
    - 다른 등록 형식의 필드: 참고(이 형식 어댑터의 expects에 없으면 지시 글로는 못 넣는다 — 재생성 몫)
    """
    home = Path(home)
    d = home / "registry" / "review" / str(doc_type)
    st, cols = _read(d / "state.json", {}) or {}, (_read(d / "columns.json", {}) or {}).get("columns") or []
    sp = _schema_file(home, work, doc_type, st)
    sch = _read(sp, {}) if sp else {}
    if not sch:
        return {"none": True, "doc_type": doc_type}
    layer = sch.get("layer")
    blocks = _read(_ROOT / "schemas" / "blocks.json", {}) or {}
    common = _read(_ROOT / "layers" / "common.json", {}) or {}
    lconf = _read(_ROOT / "layers" / str(layer) / "config.json", {}) or {}
    defs = lconf.get("categories") or {}
    cats = [{"name": k, "home": v.get("home"), "def": defs.get(k) or ""} for k, v in (common.get("categories") or {}).items()
            if layer in (v.get("used_by") or [])]
    rels = [{"lower": p.get("lower"), "upper": p.get("upper"), "rel": p.get("rel"), "src": p.get("src"), "def": p.get("정의문")}
            for p in common.get("parent_pairs") or []]
    by_field = {}
    for c in cols:
        if c.get("field"):
            by_field.setdefault(c["field"], []).append(c)
    fields = []

    def add(name, spec, src):
        spec = spec if isinstance(spec, dict) else {}
        role = spec.get("role")
        att = spec.get("attach_to_field")
        fields.append({"name": name, "role": role, "role_ko": _ROLE_KO.get(role, ""), "src": src,
                       "category": spec.get("category") or spec.get("target_category"), "attach_to": att,
                       "attr_name": spec.get("attr_name"), "optional": bool(spec.get("optional")),
                       "note": spec if isinstance(spec, str) else None,
                       "cols": [{"col": c["col"], "label": c.get("label"), "status": c.get("status"), "by": c.get("by")}
                                for c in by_field.get(name, [])]})
    for b in sch.get("use_blocks") or []:
        for name, spec in (blocks.get(b) or {}).items():
            add(name, spec, f"블록 {b}")
    for name, spec in (sch.get("fields") or {}).items():
        add(name, spec, "형식 스키마")
    known = {f["name"] for f in fields}
    for name, why in ((blocks.get("_structural") or {}).items()):
        if not name.startswith("_"):
            add(name, {}, "구조 필드")
            fields[-1]["note"] = why
    for name in by_field:                                   # 대장에는 있는데 스키마 · 블록 · 구조 목록에 없는 필드(예: context)
        if name not in known and name not in (blocks.get("_structural") or {}):
            add(name, {}, "대장에만")
    for f in fields:                                        # 열이 아니라 시스템이 채우는 필드(원본 위치 · 청크 위치)
        f["auto"] = f["name"] in ("source_locator", "section")
    for f in fields:                                        # 값 · 글은 붙는 개체의 카테고리를 따른다
        if not f["category"] and f["attach_to"]:
            tgt = next((x for x in fields if x["name"] == f["attach_to"]), None)
            f["category"] = tgt and tgt["category"]
    edges = [{"from": e.get("from"), "rel": e.get("relation"), "to": e.get("to")} for e in sch.get("edges") or []]
    other = []
    seen = set()
    for p in sorted(list((home / "registry" / "schemas").glob("*.json")) + list((Path(work or "") / "fixtures" / "schemas").glob("*.json"))):
        if p.stem == doc_type or p.stem in seen:
            continue
        s = _read(p, {}) or {}
        if s.get("layer") != layer or not s.get("fields"):
            continue
        seen.add(p.stem)
        other.append({"doc_type": p.stem, "fields": [{"name": k, "role": (v or {}).get("role"),
                                                     "category": (v or {}).get("category")} for k, v in s["fields"].items()
                                                    if k not in known]})
    unlinked = [{"col": c["col"], "label": c.get("label"), "role": c.get("role"), "status": c.get("status")}
                for c in cols if not c.get("field")]
    return {"doc_type": doc_type, "layer": layer, "schema_file": sp.name, "use_blocks": sch.get("use_blocks") or [],
            "categories": cats, "relations": rels, "edges": edges, "fields": fields, "other": other, "unlinked": unlinked}
