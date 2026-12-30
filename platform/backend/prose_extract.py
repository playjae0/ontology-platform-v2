# -*- coding: utf-8 -*-
"""산문에서 뽑기의 일꾼 — 사람이 정한 조각을 엔진의 인입과 같은 길로 읽어 후보를 낸다. 서버(`prose.py`)가 자식 프로세스로 부른다.

    python platform/backend/prose_extract.py  < 일감(JSON)  > 마지막 줄에 결과(JSON)

파싱(`parser.pipeline`), 제목의 종류(`core.build.outline`), 추출(`core.build.extract`)을 차례로 부른다. 목차는 LLM에 다시 묻지 않고 사람이 정한 것을 준다.
그래프, 골격, 등록부에는 쓰지 않는다. 엔진이 남기는 것은 답의 재사용 기록(`work/`)이라, 멈췄다 다시 눌러도 끝난 조각은 다시 묻지 않는다.

여기서 더하는 것은 화면의 재료뿐이다: 뽑힌 것이 원문의 어느 줄에서 왔나, 엔진이 받지 않을 것, 아무것도 뽑히지 않은 줄.
"""
from __future__ import annotations

import collections
import contextlib
import hashlib
import io
import json
import re
import sys

import llm
import prose_work as W

N = lambda s: re.sub(r"\s+", "", str(s or "")).lower()                     # noqa: E731


def envelope(job):
    """문서 → 조각 `(봉투, 청크 id)` — 파싱은 인입의 것 그대로이고 목차만 사람이 정한 것을 준다."""
    from core.build.ingest import prose_chunk_ids
    from core.llm import points
    from core.state.bootstrap import coord_layer
    from parser import pipeline
    from parser.adapters import basic_prose_xlsx as A

    def structure(_doc, frame, labs, _seen=(), probe=False):
        return True if probe else {**W.engine(job["trees"][frame], labs), "mode": "tree", "calls": 0, "confirmed": True}
    roles = {s["name"]: "prose" if s["role"] == "read" else s["role"] for s in job["sheets"]}
    res = pipeline.parse(A, job["doc_id"], job["file"], layer=coord_layer(), structure=structure, sheet_roles=roles, summarize=points.image_summarizer(), coord_cap=0)
    if not res.ok:
        raise W.Bad("이 문서를 조각으로 읽지 못했습니다. " + "; ".join(str(f.get("reason")) for f in res.failures)[:200])
    return res.envelope, prose_chunk_ids(res.envelope)


def span(locator):
    """조각의 자리(`시트!R7-R41`) → 첫 행과 끝 행."""
    m = re.search(r"!R(\d+)(?:-R(\d+))?$", locator)
    return int(m.group(1)), int(m.group(2) or m.group(1))


def places(t, p):
    """줄마다 위의 제목 `{행: [가까운 제목의 행, …]}` — 제목 줄이면 자기는 뺀다."""
    up, now, out = {h["row"]: h["up"] for h in t["heads"]}, None, {}
    for n, _t in p["lines"]:
        r = up[n] if n in up else now
        now = n if n in up else now
        out[n] = []
        while r is not None and r not in out[n]:
            out[n].append(r)
            r = up.get(r)
    return out


def put(e, rows, text, above):
    """뽑힌 것 하나가 온 줄 — 이름이나 값이 적힌 줄 가운데 주인이 가장 가까이 위에 있는 줄. 화면에 놓을 자리일 뿐이고 뽑힌 것을 바꾸지 않는다."""
    words, own = [N(x) for x in (e["surface"], e.get("value")) if x], N((e.get("belongs_to") or {}).get("name"))
    far = lambda r: next((i for i, u in enumerate(above[r]) if own and own in N(text[u])), 99)                                   # noqa: E731
    on = [(-sum(w in N(text[r]) for w in words), far(r), r) for r in rows if any(w in N(text[r]) for w in words)]
    return min(on)[2] if on else None


def view(env, ids, ol, got, job, takes):
    """엔진의 답 → 화면이 그리는 것."""
    from core.build import belongs, extract_ctx, outline as OL
    from core.build.values import verbatim
    ps, doc = W.frames({"file": job["file"], "read": list(job["trees"])}), extract_ctx.doc_info(env)
    text, above = {s: dict(p["lines"]) for s, p in ps.items()}, {s: places(job["trees"][s], p) for s, p in ps.items()}
    ans, items, rels, failed, same = {c["chunk_id"]: c for c in got["candidates"]}, [], [], [], collections.Counter()

    def add(sheet, a, b, row, kind, name, cat, value, own, bad=(), pic=None):
        key = "|".join(map(str, (sheet, a, b, kind, name, cat, own and own.get("name"))))
        same[key] += 1
        items.append({"id": hashlib.sha1(f"{key}|{same[key]}".encode()).hexdigest()[:12], "sheet": sheet, "from": a, "to": b, "row": row, "kind": kind, "name": name, "cat": cat, "value": value,
                      "own": own and own.get("name"), "bad": list(bad), **({"pic": pic} if pic else {})})
    seen = set()
    for c, _cid in ids:                                                    # 조각 위의 제목 — 노드로 선 것과, 노드가 될 이름인데 종류를 못 정한 것(골격의 어디인지 사람이 정한다)
        sheet = (c.get("meta") or {}).get("sheet")
        rows = {x["text"]: x["row"] for x in (c.get("meta") or {}).get("structure") or []}
        for h in OL.chain(ol, c["source_locator"]):
            name = lambda u: (u.get("target") or {}).get("name") or (u.get("struct") or {}).get("name")                          # noqa: E731
            if h["id"] in seen or h.get("role") != "대상" or not name(h):
                continue
            seen.add(h["id"])
            r, own = rows.get(h["text"]), next(({"name": name(u)} for u in OL.chain_of(ol, h["parent"]) if u.get("role") == "대상" and name(u)), None)
            add(sheet, r, r, r, "head", name(h), (h.get("target") or {}).get("category"), None, own)
    read = collections.defaultdict(set)
    for c, cid in ids:
        m, sheet, a = c.get("meta") or {}, (c.get("meta") or {}).get("sheet"), ans.get(cid)
        if m.get("sheet_role") == "ref" or a is None:
            continue
        lo, hi = span(m.get("extract_unit") or c["source_locator"])
        rows = [r for r in text[sheet] if lo <= r <= hi and r not in job["trees"][sheet]["ignore"]]
        if a.get("failed"):
            failed.append({"sheet": sheet, "from": lo, "to": hi})
            continue
        read[sheet] |= set(rows)
        for e in a.get("entities") or []:
            own, bad, v = e.get("belongs_to"), [], e.get("value")
            r = put(e, rows, text[sheet], above[sheet])
            if r is None and not c.get("image_ref"):
                bad.append("원문에서 이 이름을 찾지 못했습니다.")
            if own and belongs.source_of(own["name"], c, doc) is None:
                bad.append("붙을 대상이 원문에 없습니다.")
            if not own:
                bad.append("붙을 대상을 찾지 못했습니다.")
            if v and not verbatim(v, c.get("text") if not c.get("image_ref") else ""):
                bad.append("값이 원문의 글자와 다릅니다.")
            add(sheet, lo, hi, r, "item", e["surface"], e.get("category"), v, own, bad, m.get("cell") if c.get("image_ref") else None)
        rels += [{"sheet": sheet, "from": lo, "to": hi, **{k: x.get(k) for k in ("src", "rel", "dst")}} for x in a.get("relations") or []]
    on = {(x["sheet"], x["row"]) for x in items}
    left = [{"sheet": s, "row": r} for s, rows in read.items() for r in sorted(rows - {h["row"] for h in job["trees"][s]["heads"]}) if (s, r) not in on]
    return {"items": items, "rels": rels, "failed": failed, "left": left, "takes": takes}


def extract(job):
    import core.paths  # noqa: F401 — 재사용 기록의 자리를 건다
    from core.build import extract as EX, outline as OL, values
    from core.build.entry import _vocab
    from core.llm import gateway
    from core.state.bootstrap import load_config
    env, ids = envelope(job)
    cfg = load_config(job["layer"])
    ol = OL.run(env, cfg)
    got, _made = EX.extract(env, cfg, {c["source_locator"]: i for c, i in ids}, _vocab(cfg), outline=ol)
    if got.get("all_failed"):
        raise W.Bad("LLM이 답하지 않아 뽑지 못했습니다. 잠시 뒤 다시 눌러 주세요.")
    use = gateway.usage_total()
    return {**view(env, ids, ol, got, job, values.categories(cfg)), "spent": {"calls": use.get("calls", 0), "tokens": use.get("total_tokens", 0)}}


def main():
    for f in (sys.stdin, sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    job = json.loads(sys.stdin.read())
    if job.get("log"):
        llm.record(job["log"], "prose")
    try:
        with contextlib.redirect_stdout(io.StringIO()):                    # 엔진이 화면에 쓰는 글은 버린다
            out = {"ok": True, **extract(job)}
    except W.Bad as e:
        out = {"ok": False, "why": str(e)}
    print("\n" + json.dumps(out, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
