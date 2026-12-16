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


# ---------------------------------------------------------------- 엑셀 산문 — 구조 · 청크 · 추출 · 노드
_LOC = re.compile(r"^(.*)!R(\d+)(?:-R(\d+))?$")
_TITLE = "@제목"                                      # parser.ladder.TITLE — 시트 머리 줄의 표지


def _chunk_ids(home, doc_id, chunks):
    """파싱 청크 → chunk_id — 시스템이 쓴 `data/chunks.json`이 있으면 그 값(locator로), 없으면 시스템 산식(`core.state.ids.chunk_id`)."""
    book = (_read(Path(home) / "data" / "chunks.json") or {}).get("chunks") or {}
    by_loc = {c.get("source_locator"): cid for cid, c in book.items() if c.get("doc_id") == doc_id}
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    from core.state import ids
    seen, out = {}, []
    for c in chunks:
        k = (c.get("section") or "", ids.norm(c.get("text") or ""))
        occ = seen.get(k, 0)
        seen[k] = occ + 1
        out.append(by_loc.get(c.get("source_locator")) or ids.chunk_id(doc_id, c.get("text") or "", c.get("section") or "", occ))
    return out


def _spots(sheet, r1, r2, surface):
    """청크 행 범위 안에서 그 표면형이 적힌 칸들 — 원문 칸 주소(`A7`)."""
    if not sheet or not surface:
        return []
    want, out = str(surface).strip(), []
    for addr, v in (sheet.get("cells") or {}).items():
        m = re.fullmatch(r"([A-Z]+)(\d+)", addr)
        if m and r1 <= int(m[2]) <= r2 and want and want in str(v):
            out.append(addr)
    return sorted(out, key=lambda a: (int(re.sub(r"\D", "", a)), a))


def _ingest_side(home, doc_id):
    """추출 체크포인트(청크별 후보) · 인입 대장(위치별 판정) · 그래프 노드(출처 `doc#위치`)와 그 엣지 — 산문 · PPT가 같이 쓴다."""
    ext = _read(home / "work" / "extract" / f"{doc_id}.json") or {}
    cand = {c.get("chunk_id"): c for c in ext.get("candidates") or []}
    led = _read(home / "work" / "ingest_log" / f"{doc_id}.partial.json") or _read(home / "work" / "ingest_log" / f"{doc_id}.json") or {}
    verdicts = {}
    for r in led.get("rows") or []:
        if r.get("role") == "entity" and r.get("surface"):
            verdicts.setdefault(r.get("locator"), []).append({k: r.get(k) for k in ("surface", "canonical", "verdict", "node_id", "category",
                                                                                      "path", "confidence", "candidates_n", "queue_kind", "hold")})
    pre = f"{doc_id}#"
    graph = {"nodes": {}, "edges": []}
    for lay in sorted({r.get("layer") for r in led.get("rows") or [] if r.get("layer")} | ({ext.get("layer")} if ext.get("layer") else set())):
        try:
            g = _graph(home, lay)
        except Exception:                                # 층 그래프가 아직 없다 — 쓰기 전
            continue
        graph["nodes"].update(g.nodes)
        graph["edges"] += g.edges
    nodes = {}
    for nid, n in graph["nodes"].items():
        locs = sorted({p[len(pre):] for p in n.get("provenance") or [] if str(p).startswith(pre)})
        if locs:
            nodes[nid] = {"id": nid, "canonical": n.get("canonical"), "category": n.get("category"), "status": n.get("status"),
                          "layer": n.get("layer"), "chunks": locs,
                          "aliases": [a.get("surface") for a in n.get("aliases") or [] if a.get("surface")]}
    edges = [{"src": e["src"], "rel": e.get("rel"), "dst": e["dst"], "status": e.get("status")}
             for e in graph["edges"] if e.get("src") in nodes or e.get("dst") in nodes]
    for e in edges:
        for nid in (e["src"], e["dst"]):
            if nid not in nodes and nid in graph["nodes"]:
                n = graph["nodes"][nid]
                nodes[nid] = {"id": nid, "canonical": n.get("canonical"), "category": n.get("category"), "status": n.get("status"),
                              "layer": n.get("layer"), "chunks": [], "aliases": [], "outside": True}
    return ext, cand, verdicts, nodes, edges, led


def prose_view(home, doc_id, grid):
    """엑셀 산문 → 화면 재료 — 시트마다 구조(머리 · 무시 · 제목 나무 · 사람 고침) · 청크(행 범위 · 경로 · 시트 역할) · 청크별 추출(개체 ·
    관계 · 붙임 — 원문 칸 자리까지) · 판정(인입 대장) · 노드(그래프의 출처 `doc#청크`). 파싱 계약이 없으면 `{"none": True}`."""
    home = Path(home)
    parsed = _read(home / "work" / "parsed" / f"{doc_id}.json")
    if not parsed or parsed.get("payload_kind") != "prose":
        return {"none": True, "doc_id": doc_id}
    sheets = {s["name"]: s for s in (grid or {}).get("sheets") or []}
    roles = (_read(home / "registry" / "sheet_roles" / f"{doc_id}.json") or {})
    units = {}
    for u in (parsed.get("structure") or {}).get("units") or []:
        hs = u.get("headings") or []
        head = next((h["row"] for h in hs if h.get("sig") == _TITLE), None)
        labs = {x["row"]: x for x in u.get("labels") or []}
        units[u["unit"]] = {
            "mode": u.get("mode"), "confirmed": u.get("confirmed"), "by": u.get("by"), "fixed": u.get("fixed"), "hints": u.get("hints") or [],
            "head": head,
            "ignore": [[j["from_row"], j["to_row"], j.get("by")] for j in u.get("joins") or [] if j.get("what") == "무시"],
            "headings": [{"row": h["row"], "parent": h.get("parent") or None, "role": h.get("role"), "name": h.get("name"), "cut": h.get("cut"),
                          "by": h.get("by"), "text": (labs.get(h["row"]) or {}).get("text"), "depth": (labs.get(h["row"]) or {}).get("depth")}
                         for h in hs if h.get("sig") != _TITLE],
            "unsure": (u.get("tree") or {}).get("unsure") or []}
    ext, cand, verdicts, nodes, edges, led = _ingest_side(home, doc_id)
    chunks = []
    raw = parsed.get("chunks") or []
    for i, (c, cid) in enumerate(zip(raw, _chunk_ids(home, doc_id, raw)), start=1):
        m = _LOC.match(str(c.get("source_locator") or ""))
        if not m:
            continue
        name, r1 = m[1], int(m[2])
        r2 = int(m[3] or r1)
        meta = c.get("meta") or {}
        sh = sheets.get(name)
        x = cand.get(cid) or {}
        ents = [{**e, "cells": _spots(sh, r1, r2, e.get("surface"))} for e in x.get("entities") or []]
        rels = [{**r, "cells": _spots(sh, r1, r2, r.get("src")) + _spots(sh, r1, r2, r.get("dst"))} for r in x.get("relations") or []]
        vs = [{**v, "cells": _spots(sh, r1, r2, v.get("surface"))} for v in verdicts.get(c["source_locator"]) or []]
        chunks.append({"n": i, "id": cid, "loc": c["source_locator"], "sheet": name, "r1": r1, "r2": r2, "section": c.get("section"),
                       "path": meta.get("section_path"), "split": meta.get("split_path"), "role": meta.get("sheet_role"),
                       "unresolved": meta.get("unresolved_reason"), "chars": len(c.get("text") or ""),
                       "extracted": cid in cand, "entities": ents, "relations": rels, "attach": x.get("attach") or [], "verdicts": vs,
                       "nodes": [nid for nid, n in nodes.items() if c["source_locator"] in n["chunks"]]})
    outline = {}
    for h in (_read(home / "work" / "extract" / "outline" / f"{doc_id}.json") or {}).get("headings") or []:
        st = h.get("struct") or {}
        if st.get("row") is not None:
            outline.setdefault(str(h.get("path") or "").split(" › ")[0], {})[str(st["row"])] = {"role": h.get("role"), "target": h.get("target")}
    return {"doc_id": doc_id, "doc_type": parsed.get("doc_type"), "sheet_roles": roles.get("sheets") or {}, "roles_by": roles.get("decided_by"),
            "units": units, "chunks": chunks, "outline": outline, "extracted": bool(cand), "ref_skipped": ext.get("ref_skipped"),
            "nodes": nodes, "edges": edges, "written": bool(nodes) and any(n.get("status") != "seed" or n["chunks"] for n in nodes.values()),
            "result": led.get("result") or {}}


_SLIDE = re.compile(r"^(?:슬라이드 (\d+)|S(\d+)-[A-Z]+\d+)$")


def _box_spots(boxes, surface):
    """상자 목록에서 글자에 표기가 든 상자 id."""
    s = str(surface or "").strip()
    return [b["id"] for b in boxes if s and s in str(b.get("text") or "")] if s else []


def ppt_view(home, doc_id):
    """PPT → 화면 재료 — 덱 구조(슬라이드마다 제목 · 이어짐 · 다루는 것 · 공정 · 사람 고침) · 쪽 해석(쪽마다 머리 · 상세 · 그림 · 대상 ·
    관계 · 수치 · 요약 — 근거 상자 id) · 상자(쪽마다 상자 자리) · 청크(슬라이드 · 상자 단위) · 청크별 추출 · 판정 · 노드.
    파싱 계약(`work/parsed`)이 아직 없으면 해석 보존분(`work/interpret` — `--split-only` 흐름의 봉투)을 읽는다."""
    home = Path(home)
    env = None
    for p in (home / "work" / "parsed" / f"{doc_id}.json", home / "work" / "interpret" / f"{doc_id}.json"):
        e = _read(p)
        if e and (e.get("deck") or e.get("interpret") or e.get("boxes")):
            env = e
            break
    if not env:
        return {"none": True, "doc_id": doc_id}
    ext, cand, verdicts, nodes, edges, led = _ingest_side(home, doc_id)
    boxes = {}
    for pg in (env.get("boxes") or {}).get("pages") or []:
        boxes[str(pg.get("slide") or pg.get("page"))] = [{k: b.get(k) for k in ("id", "kind", "rel", "text")} for b in pg.get("boxes") or []]
    it = env.get("interpret") or {}
    chunks = []
    raw = env.get("chunks") or []
    for i, (c, cid) in enumerate(zip(raw, _chunk_ids(home, doc_id, raw)), start=1):
        loc = str(c.get("source_locator") or "")
        m = _SLIDE.match(loc)
        slide = int(m[1] or m[2]) if m else None
        bx = boxes.get(str(slide)) or []
        own = [loc] if m and m[2] else []
        x = cand.get(cid) or {}
        ents = [{**e, "boxes": _box_spots(bx, e.get("surface"))} for e in x.get("entities") or []]
        rels = [{**r, "boxes": _box_spots(bx, r.get("src")) + _box_spots(bx, r.get("dst"))} for r in x.get("relations") or []]
        vs = [{**v, "boxes": _box_spots(bx, v.get("surface"))} for v in verdicts.get(loc) or []]
        chunks.append({"n": i, "id": cid, "loc": loc, "slide": slide, "own": own, "section": c.get("section"),
                       "path": (c.get("meta") or {}).get("section_path"), "chars": len(c.get("text") or ""),
                       "extracted": cid in cand, "entities": ents, "relations": rels, "attach": x.get("attach") or [], "verdicts": vs,
                       "nodes": [nid for nid, n in nodes.items() if loc in n["chunks"]]})
    return {"doc_id": doc_id, "doc_type": env.get("doc_type"), "deck": env.get("deck") or {}, "pages": it.get("pages") or [],
            "file": it.get("file") or {}, "counts": it.get("counts") or {}, "boxes": boxes, "chunks": chunks,
            "extracted": bool(cand), "nodes": nodes, "edges": edges,
            "written": bool(nodes) and any(n["chunks"] for n in nodes.values()), "result": led.get("result") or {}}


# ---------------------------------------------------------------- 산문 · PPT 등록
def register_view(home, doc_type):
    """산문 · PPT 등록 재료 — 원본이 검수 자리(`registry/review/<형식>/`)에 쓴 것 그대로:
    `state.json`의 형태 판정(`form` — 신호 · 판정 · 누가 정했나 · 판정 시트) · 고정 어댑터 권유(`basic_adapter_proposal`) · 정한 길(`use_basic`) ·
    관문 결과, `view.json`의 분할 결과(청크마다 원문 자리 — 엑셀 `시트!R행-R행` · PPT `슬라이드 n` / `S쪽-상자`) · 프레임마다 분할 레벨과 사유 ·
    이상(경고 · 실패 — 평면 폴백 자리). 아직 아무것도 없으면 `{"none": True}`."""
    d = Path(home) / "registry" / "review" / str(doc_type)
    st, vw = _read(d / "state.json") or {}, _read(d / "view.json") or {}
    if not st and not vw:
        return {"none": True, "doc_type": doc_type}
    pr = ((vw.get("sections") or {}).get("parse_result")) or {}
    normal, summary = pr.get("normal") or {}, pr.get("summary") or {}
    depth = {t.get("locator"): t.get("depth") for t in normal.get("tree") or []}
    flat = set()
    for a in pr.get("anomalies") or []:
        for loc in ((a.get("detail") or {}).get("locators") or []):
            flat.add(loc)
    chunks = []
    for i, c in enumerate(normal.get("all") or [], start=1):
        loc, meta = str(c.get("source_locator") or ""), c.get("meta") or {}
        x = {"n": i, "loc": loc, "section": c.get("section"), "path": meta.get("section_path"), "split": meta.get("split_path"),
             "frame": meta.get("frame"), "role": meta.get("sheet_role"), "unresolved": meta.get("unresolved_reason"),
             "level": meta.get("split_level"), "out_of_band": bool(meta.get("split_level_out_of_range")), "flat": loc in flat,
             "depth": depth.get(loc), "chars": len(c.get("text") or ""), "image": bool(c.get("image_ref")) or meta.get("kind") == "picture",
             "kind": meta.get("kind") or meta.get("shape_kind"), "text": str(c.get("text") or "")[:240],
             "process": c.get("process_ref") or c.get("process_group")}
        m = _LOC.match(loc)
        if m:
            x.update(sheet=m[1], r1=int(m[2]), r2=int(m[3] or m[2]))
        else:
            s = _SLIDE.match(loc)
            if s:
                x.update(slide=int(s[1] or s[2]), own=[loc] if s[2] else [])
            elif meta.get("slide") is not None:
                x.update(slide=int(meta["slide"]), own=[])
        chunks.append(x)
    split = []
    for sp in summary.get("split") or []:
        for lv in sp.get("레벨_선택") or []:
            split.append({"frame": lv.get("프레임"), "level": lv.get("분할_레벨"), "why": lv.get("분할_레벨_사유"), "dist": lv.get("레벨_분포"),
                          "out_of_band": lv.get("분할_레벨_구간밖"), "basis": lv.get("분할_기준")})
    gate = st.get("machine_gate") or {}
    roles = {}
    rd = Path(home) / "registry" / "sheet_roles"         # 시트 역할 기록(register.sheet_roles — `registry/sheet_roles/<문서>.json`)
    files = [rd / f"{Path(str(smp)).stem}.json" for smp in st.get("samples") or []] or sorted(rd.glob("*.json"))   # 표본이 아직 안 적혔으면(초안 전) 있는 기록 전부
    for f in files:
        roles.update((_read(f) or {}).get("sheets") or {})
    return {"doc_type": doc_type, "sheet_roles": roles, "layer": st.get("layer"), "payload_kind": vw.get("payload_kind"), "samples": st.get("samples") or [],
            "form": st.get("form") or {}, "form_samples": summary.get("form") or [], "proposal": st.get("basic_adapter_proposal") or {},
            "use_basic": st.get("use_basic"), "adapter": st.get("adapter"), "gate": gate if isinstance(gate, dict) else {"raw": gate},
            "chunks": chunks, "split": split, "target_band": next((sp.get("목표구간") for sp in summary.get("split") or []), None),
            "anomalies": [{"kind": a.get("kind"), "message": a.get("message"), "where": a.get("where")} for a in pr.get("anomalies") or []],
            "excluded": normal.get("excluded") or [], "fill_rate": summary.get("fill_rate") or {}, "drafted": bool(vw)}
