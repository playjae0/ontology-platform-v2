# -*- coding: utf-8 -*-
"""문서 인입의 일꾼 — 문서 하나를 등록된 양식으로 읽고(`read`), 사람이 정한 이름대로 넣는다(`put`). 서버(`ingesting.py`)가 자식 프로세스로 부른다.

    python platform/backend/ingest_work.py  < 일감(JSON)  > 마지막 줄에 결과(JSON)

읽기, 골격과 맞추기, 넣기는 엔진의 함수를 바로 부른다. 엔진의 인입 명령(`run.py ingest-file`)은 쓰지 않는다: 그 명령은 LLM에 묻지 않은
공정 이름을 「판단 못 받음」으로 표시하고, 사람이 정한 것보다 그 표시를 먼저 본다.

`read`는 그래프, 골격, 보류 목록에 쓰지 않고 LLM도 부르지 않는다. `decide`는 넣은 뒤 「확실하지 않은 값」 하나를 사람이 정한 대로 합치거나 따로 둔다.
"""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import llm
from register_work import Work

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
ACTOR = "화면"


class Bad(ValueError):
    """할 수 없는 일 — 글은 화면이 그대로 읽는다."""


def tree():
    """골격의 공정 전부 — `[{id, name, path, up, aliases, temp}]`, 골격에 적힌 차례."""
    from core.build import skeleton_review
    sk = skeleton_review._Sk()
    from core.state.status import PROVISIONAL
    out = []
    for i in (x for x in sk.g.nodes if x in sk.sk):
        n, path = sk.g.get(i), sk.path(i).split(" › ")
        sep = _sep()
        out.append({"id": n["canonical"], "name": n["canonical"].rsplit(sep, 1)[-1], "path": " > ".join(p.rsplit(sep, 1)[-1] for p in path),
                    "up": path[-2] if len(path) > 1 else None, "depth": len(path) - 1, "temp": bool(n.get(PROVISIONAL)),
                    "aliases": [a["surface"] if isinstance(a, dict) else a for a in n.get("aliases") or []]})
    kids = {}
    for x in out:
        kids.setdefault(x["up"], []).append(x)

    def walk(up):
        return [y for x in kids.get(up, []) for y in (x, *walk(x["id"]))]
    return walk(None)


def _sep():
    from core.state import catalog
    return catalog.sep()


def _plain(text):
    """엔진의 까닭에서 터미널 명령을 권하는 뒷부분을 뺀다."""
    return re.split(r"▶|다음:", str(text or ""))[0].strip()


def choose(file):
    """등록된 양식 가운데 이 문서에 맞는 것."""
    from cli.ingest_select import select
    sel = select(file)
    if sel["status"] != "chosen":
        why = {"ambiguous": "맞는 양식이나 시트가 둘 이상입니다. 같은 양식을 두 번 등록했는지 확인하세요.",
               "unsupported": "읽을 수 없는 형식입니다."}.get(sel["status"], "등록한 양식 가운데 맞는 것이 없습니다.")
        return None, {"why": why, "raw": _plain(sel.get("reason"))}
    if not sel.get("sheet"):
        return None, {"why": "표로 읽는 양식이 아닙니다.", "raw": str(sel.get("reason") or "")}
    return sel, None


def form_like(file):
    """표인가 글인가 — 엔진의 형태 판정(table, prose, 모르면 None. 모양만 본다. LLM 없음). 정하는 것은 사람이다."""
    from cli.ingest_select import form_of
    return (form_of(file) or {}).get("verdict")


def near(file):
    """등록한 표 양식마다 이 문서와 얼마나 겹치나 — 가까운 것부터. 고르는 것은 사람이다."""
    from cli.parse import load_adapter
    from cli.register.table import _maps_of
    from core.state import registry, store
    from parser import preflight, reader
    shs = [s for s in reader.read(str(file)).get("sheets") or [] if s.get("state", "visible") == "visible" and s.get("cells")]
    out = []
    for dt in store.read(store.DOC_TYPES, {}):
        for slot, p, m in _maps_of(dt):
            ad = load_adapter(str(p))
            for s in shs:
                f = preflight.match(ad, s)
                out.append({"dt": dt if slot == registry.BASE_VARIANT else f"{dt}@{slot}", "of": dt, "sheet": s.get("name"), "hit": f["overlap"], "all": sum(1 for x in m["header_labels"] if x),
                            "gone": f["gone"], "new": f["new"]})
    out.sort(key=lambda x: (-x["hit"] / max(1, x["all"] + len(x["new"])), x["dt"]))
    return [x for i, x in enumerate(out) if x["dt"] not in {y["dt"] for y in out[:i]}]


def parse(file, sel, coord):
    from cli.doc_coord import Named
    from cli.parse import load_adapter
    from core.state.bootstrap import coord_layer
    from parser import pipeline, reader
    names = [s.get("name") for s in reader.read(str(file)).get("sheets") or []]
    res = pipeline.parse(load_adapter(str(sel["adapter"])), sel["doc_id"], str(file), layer=coord_layer(), coord_cap=0, no_images=True,
                         sheet_roles={n: "read" if n == sel["sheet"] else "skip" for n in names}, doc_coord=Named(coord, "사람") if coord else None)
    if not res.ok:
        raise Bad("문서를 읽지 못했습니다. " + "; ".join(str(getattr(f, "reason", None) or (f.get("reason") if isinstance(f, dict) else f)) for f in res.failures)[:300])
    return res.envelope


class Seen(Work):
    """등록한 양식으로 이 문서를 읽은 모습 — 뜻과 관계를 적는 일만 등록 화면의 것을 쓴다."""

    def __init__(self, cols, process):
        self.s, self.process = SimpleNamespace(cols=cols), process


def layout(file, sel):
    """이 문서의 header 행, 열마다의 역할, 관계. 자리는 등록한 때가 아니라 이 문서에서 읽은 자리다.
    `skip`, `meta`는 처음에 숨길 열이다. 등록할 때 없던 열은 사람이 정한 적이 없으므로 넣지 않는다. `lack`은 이 양식이 읽지 않는 스키마의 역할이다."""
    from cli.parse import load_adapter
    from cli.register.samples import vocab
    from core.state import registry
    from core.state.bootstrap import COORD_CATEGORY
    from parser import preflight, reader, table_read
    ad, raw = load_adapter(str(sel["adapter"])), reader.read(str(file))
    fit = preflight.check(ad, raw)[1].get("fit")
    m = getattr(table_read.at(ad, fit) if fit else ad, "map", None) or {}
    sc = registry.schema_of(sel["doc_type"]) or {}
    fields, sh = sc.get("fields") or {}, next(x for x in raw["sheets"] if x.get("name") == sel["sheet"])
    head = list(preflight.span(m.get("header_row")) or (1, 1))
    names, mc = preflight.merged_names(sh, head), m.get("columns") or {}
    cols = sorted({*names, *mc}, key=table_read._cidx)
    w, ans, sc = Seen(cols, COORD_CATEGORY), {"columns": [{"col": c, "field": f} for c in cols for f in mc.get(c) or []]}, {"fields": fields, "edges": sc.get("edges") or []}
    new, out = set((fit or {}).get("rest") or []), {"top": head[0], "header": head, "skip": [], "meta": []}
    for c, fs in mc.items():
        if not fs and c not in new:
            out["skip"].append(c)
        elif fs and all((fields.get(f) or {}).get("role") == "meta" for f in fs):
            out["meta"].append(c)
    full = {re.sub(r"\d+$", "", a) for a, v in (sh.get("cells") or {}).items() if int(re.search(r"\d+$", a).group()) > head[1] and str((v.get("value") if isinstance(v, dict) else v) or "").strip()}
    was, bl = {v: k for k, v in ((fit or {}).get("columns") or {}).items()}, table_read.meanings(m)      # was: 이 문서의 열 → 등록할 때의 열
    out["cols"] = [{"col": c, "head": names.get(c) or "", "ms": w.meaning(ans, sc, c), "ex": [1] * (c in full), "was": was.get(c), "must": any(bl.get(f) == table_read.MUST for f in mc.get(c) or [])} for c in cols]
    out["sample"] = Path(str(m.get("sample") or "").replace("\\", "/")).name or None
    out["edges"] = [{"a": a, "rel": r, "b": b} for a, r, b in w.edges(ans, sc) if a and b]
    on = {x["field"] for x in ans["columns"]}
    out["lack"] = [f for f, x in fields.items() if f not in on and x.get("role") != "meta"]
    out["choose"] = {"cats": vocab(sc_layer(sel))["카테고리"], "rels": [], "process": COORD_CATEGORY}
    return out


def sc_layer(sel):
    from core.state import registry
    return (registry.lookup(sel["doc_type"]) or {}).get("layer") or (registry.schema_of(sel["doc_type"]) or {}).get("layer")


def _row(loc):
    m = re.search(r"R(\d+)$", str(loc or ""))
    return int(m.group(1)) if m else None


def names_of(env):
    """골격에서 찾지 못한 이름 — `[{key, kind, surface, up, rows, groups, why}]`. 셈은 엔진이 넣을 때와 같은 함수다."""
    from core.build import provisional, skeleton_review
    from core.state.coord_acks import key as pair_key
    from parser.namefold import key
    rv = skeleton_review.review(env)
    group = {_row(r.get("source_locator")): r.get("process_group") for r in env["records"]}
    out = []
    for e in rv["plan"]:
        if e.get("act") != "hold":
            continue
        kind = {provisional.HOLD_HUMAN: "name", provisional.HOLD_DROP: "out"}.get(e["hold"], "stuck")
        out.append({"key": f"{key(e['surface'])}|{e.get('up_name') or ''}", "kind": kind, "surface": e["surface"], "up": e.get("up_name"),
                    "rows": sorted(_row(p) for p in e["provs"]), "why": e["hold"] if kind == "stuck" else None})
    for p in rv["pairs"]:
        out.append({"key": pair_key(p["kind"], (p["up"], p["ref"])), "kind": "pair", "surface": p["surface"], "up": p["up"], "ref": p["ref"], "pair": p["kind"],
                    "real": p["real_up"], "rows": sorted(_row(x) for x in p["provs"]), "why": None})
    for x in out:
        x["groups"] = [g for g in dict.fromkeys(group.get(r) for r in x["rows"]) if g and key(g) != key(x["surface"])]
    return out


def bare(canonical):
    return str(canonical).rsplit(_sep(), 1)[-1]


def values(n, skip=None):
    """노드에 있는 값 `{이름: 글}` — 적용 범위가 여럿이면 함께 적는다. `skip` 문서에서만 온 값은 뺀다."""
    out = {}
    for name, items in (n.get("attrs") or {}).items():
        got = [x for x in items if {str(p).split("#", 1)[0] for p in x.get("provenance") or []} != {skip}]
        if got:
            out[name] = " / ".join(str(x.get("value")) + (f" ({', '.join(str(v) for v in x['context'].values())})" if x.get("context") else "") for x in got)
    return out


def like(name, nodes, most=5):
    """이름이 비슷한 것부터 — 보여 줄 차례를 정할 뿐, 같은지는 여기서 정하지 않는다."""
    from difflib import SequenceMatcher
    return sorted(nodes, key=lambda n: -SequenceMatcher(None, name, bare(n["canonical"])).ratio())[:most]


def ahead(env, sel):
    """지금 넣으면 행마다 어느 공정에 붙고, 이름마다 새로 만드는지 이미 있는 것에 합치는지 — `{행: {at, pre: [{f, key, do, ...}]}}`.
    엔진이 넣을 때 쓰는 함수로 LLM 없이 미리 본다. `ask`는 같은 공정에 다른 이름이 있어 넣을 때 LLM이 견주는 것이다."""
    from core.build.build import Builder
    from core.build.entry import _entity_surfaces, plan_resolve
    from core.state import registry
    from core.state.bootstrap import COORD_CATEGORY, load_config, open_graph
    from parser.normalizer import coord_refs
    lay, did, sc = sc_layer(sel), env["doc_id"], registry.schema_of(sel["doc_type"]) or {}
    b = Builder(open_graph(lay), load_config(lay), None, did, lay)
    b.doc_coord = env.get("doc_coord")
    fields, out = sc.get("fields") or {}, {}
    docs = lambda n: {str(p).split("#", 1)[0] for p in n.get("provenance") or []}                              # noqa: E731
    for r in env["records"]:
        ref, up = r.get("process_ref"), r.get("process_group")
        one = coord_refs(ref or up)
        nid, g = b.resolve_anchor(one[0], COORD_CATEGORY, "(미리 봄)", defer=[], group=up if ref else None) if len(one) == 1 else (None, None)
        out[_row(r["source_locator"])] = {"at": g.get(nid)["canonical"] if nid else None, "pre": []}
    for m in _entity_surfaces(env, {**sc, "layer": lay}):
        d = plan_resolve(b, m, detail=True)
        if not d:
            continue
        g, (hit, pool, _gated), rec = d["eb"].g, d["pre"], m["row"]
        x = {"f": m["field"], "key": d["key"], "do": "new"}
        if hit:
            n = g.get(hit[0]["id"])
            has, others = values(n, did), sorted(docs(n) - {did})
            x.update(do="in" if others else "mine", name=bare(n["canonical"]), docs=others, has=has, diff=[])
            for f, s in fields.items():                                    # 적용 범위가 붙는 값은 견주지 않는다: 범위가 다르면 달라도 된다
                a = s.get("attr_name")
                if s.get("attach_to_field") == m["field"] and s.get("role") == "attribute" and not s.get("contextual") and rec.get(f) not in (None, "", []) and has.get(a) not in (None, str(rec[f])):
                    x["diff"].append({"name": a, "old": has[a], "new": str(rec[f])})
        else:
            near = [n for n in (g.get(c["id"]) for c in pool) if docs(n) != {did}]
            if near:
                x.update(do="ask", near=[{"name": bare(n["canonical"]), "has": values(n)} for n in like(m["surface"], near)], all=len(near))
        out[_row(rec["source_locator"])]["pre"].append(x)
    return out


def queue(did):
    """이 문서를 넣은 뒤 사람이 볼 것 — 엔진의 보류 목록에서 아직 정하지 않은 것. 골격의 이름은 이름 맞추기에 있으므로 뺀다."""
    from cli.ops_review import items
    from core.state import store
    from core.state.bootstrap import open_graph
    from core.state.status import is_live
    unsure, gs, out = {x["node_id"]: x for x in items()}, {}, []
    for x in store.read(store.QUEUE, []):
        p, kind = x.get("payload") or {}, x["kind"]
        whose = x.get("doc_id") or str(p.get("provenance") or "").split("#", 1)[0]             # 사람이 합치다 생긴 것에는 문서 이름이 없다
        if whose != did or x.get("resolution") or kind in ("orphan_anchor", "auto_node"):
            continue
        o = {"kind": kind, "say": LATER.get(kind, "그 밖에 확인할 것"), "row": _row(p.get("provenance")), "why": None if kind in LATER else _plain(x.get("reason"))}
        lay = p.get("layer") or sc_home(p.get("node_id"))
        g = gs.setdefault(lay, open_graph(lay)) if lay else None
        n = g.get(p["node_id"]) if g and p.get("node_id") else None
        if n:
            o.update(id=n["id"], name=bare(n["canonical"]), at=n.get("scope"), has=values(n))
        if kind == "uncertain_match":
            if not n or not is_live(n) or n["id"] not in unsure:
                continue
            first = unsure[n["id"]]["near_id"]
            same = [y for y in g.nodes.values() if y["id"] != n["id"] and is_live(y) and y.get("category") == n["category"] and y.get("scope") == n.get("scope")]
            best = like(o["name"], same, 12)
            best.sort(key=lambda y: y["id"] != first)
            o["near"] = [{"id": y["id"], "name": bare(y["canonical"]), "has": values(y), "llm": y["id"] == first} for y in best]
        elif kind == "spec_conflict":
            o.update(attr=p.get("attr"), old=str(p.get("existing")), new=str(p.get("incoming")))
        out.append(o)
    return out


def sc_home(nid):
    from core.state.bootstrap import open_graph
    from router import discover
    return next((lay for lay in discover() if nid and open_graph(lay).get(nid)), None)


def decide(job):
    """확실하지 않은 값 하나 — `to`가 있으면 그것과 합치고, 없으면 서로 다른 것으로 둔다."""
    from cli import ops_review
    from core.state import ops, store
    from core.state.bootstrap import open_graph
    from core.state.status import is_live
    x = next((x for x in queue(job["doc_id"]) if x["kind"] == "uncertain_match" and x["id"] == job["id"]), None)
    if not x or job["to"] and job["to"] not in {y["id"] for y in x["near"]}:
        raise Bad("그사이 내용이 바뀌었습니다. 다시 골라 주세요.")
    r = next(r for r in ops_review.items() if r["node_id"] == job["id"])
    try:
        ops_review.decide({**r, "near_id": job["to"] or None}, "m" if job["to"] else "c", ACTOR)
    except ops.OpRefused as e:
        raise Bad(f"정한 대로 하지 못했습니다. {_plain(e)}") from None
    if job["to"] and not is_live(open_graph(r["layer"]).get(job["to"]) or {}):          # 합쳐져 없어진 쪽에도 물음이 있었으면 함께 닫는다
        store.resolve_item("uncertain_match", lambda p: p.get("node_id") == job["to"], actor=ACTOR, decision="merged", at=store._now())
    return {}


def read(job):
    from cli import doc_coord
    from core.state import registry
    from parser import tagger
    nodes = tree()
    sel, no = choose(job["file"])
    if no:
        return {"form": None, "no": {**no, "like": form_like(job["file"]), "near": near(job["file"]) if Path(job["file"]).suffix.lower() in (".xlsx", ".xlsm") else []}, "tree": nodes}
    sug, part = tagger.suggest_doc_coord(Path(job["file"]).name, doc_coord._nodes(), sheets=[sel["sheet"]])
    coord = job["coord"] if "coord" in job else sug
    if coord and coord not in {n["id"] for n in nodes}:
        coord = None
    try:
        env = parse(job["file"], sel, coord)
    except Bad as e:
        raw = str(e)
        why = "등록한 양식과 빈 칸이나 값의 모양이 많이 달라 멈췄습니다." if "안전망" in raw else "등록한 양식으로 이 문서를 읽지 못했습니다."
        return {"form": None, "no": {"why": why, "raw": _plain(raw)}, "tree": nodes}
    names = names_of(env)
    held = {r: x["key"] for x in names for r in x["rows"]}
    pre, lay = ahead(env, sel), layout(job["file"], sel)
    mine = {c["col"]: [m["field"] for m in c["ms"] if m.get("field") and m["as"] != "meta" and m.get("name") != "context"] for c in lay["cols"]}
    own = [m["field"] for c in lay["cols"] for m in c["ms"] if m["as"] == "kind"]
    known = {*((registry.schema_of(sel["doc_type"]) or {}).get("fields") or {}), "context"}
    rows = [{"row": _row(r["source_locator"]), "ref": r.get("process_ref"), "group": r.get("process_group"), "key": held.get(_row(r["source_locator"])), **pre[_row(r["source_locator"])],
             "bare": bool(own) and not any(r.get(f) for f in own),             # 세울 이름이 하나도 없는 행 — 공정을 알아도 들어갈 것이 없다
             "nil": [c for c, fs in mine.items() if fs and all(r.get(f) in (None, "", [], {}) for f in fs)],
             "empty": not (r.get("process_ref") or r.get("process_group")), "v": {f: v for f, v in r.items() if f in known and v not in (None, "", [], {})}} for r in env["records"]]
    return {"no": None, "tree": nodes, "coord": coord, "suggest": sug, "names": names, "rows": rows, "layout": lay, "later": queue(sel["doc_id"]), "doc_id": sel["doc_id"],
            "form": {"dt": sel["doc_type"], "layer": (registry.schema_of(sel["doc_type"]) or {}).get("layer"), "sheet": sel["sheet"], "variant": (sel.get("basis") or {}).get("variant", registry.BASE_VARIANT) != registry.BASE_VARIANT,
                     "new": (sel.get("basis") or {}).get("new") or []}}


def settle(picks):
    """사람이 정한 이름을 엔진의 사람 판단 기록에 적는다. 골격의 「다른 표기」에 더한 것을 돌려준다(준비 화면의 초안에도 넣어야 한다)."""
    from core.state import catalog, coord_acks, provisional_hand as hand
    learned = []
    for p in sorted(picks, key=lambda p: p["do"] != "same"):
        name, up, do, to = p["surface"], p.get("up") or None, p["do"], p.get("to") or None
        try:
            if p["kind"] == "pair":
                pair = (p["up"], p["ref"])
                if do == "same":
                    coord_acks.fix(p["pair"], pair, to, ACTOR)
                elif do == "keep":
                    coord_acks.ack(p["pair"], pair, ACTOR, seen=True)
                elif do == "new":
                    hand.seed(ACTOR, name, p["up"], under=to, pair=True)
                    coord_acks.fix(p["pair"], pair, f"{to or p['up']}{catalog.sep()}{name}", ACTOR, note="새로 만들기")
                elif do == "out":
                    coord_acks.drop(p["pair"], pair, ACTOR, p.get("why") or "화면에서 제외")
            elif do == "same":
                r = hand.merge(ACTOR, target=to, surface=name)
                if not r.get("provisional"):
                    learned.append({"layer": hand.skeleton_file()[0], "to": to, "name": name})
            elif do == "new":
                hand.seed(ACTOR, name, up, under=to if to != up else None)
            elif do == "out":
                hand.drop(ACTOR, name, up, p.get("why") or "화면에서 제외")
        except (hand.Refused, coord_acks.AckRefused) as e:
            raise Bad(f"「{name}」을 정한 대로 적지 못했습니다. {str(e).splitlines()[0]}") from None
    return learned


#: 넣은 뒤 사람이 볼 것 — 엔진의 보류 목록 종류 → 화면의 말. 여기 없는 것은 「그 밖」으로 센다
LATER = {"uncertain_match": "같은 것인지 확실하지 않은 값", "spec_conflict": "같은 항목에 서로 다른 값", "missing_field": "꼭 있어야 하는 값이 빈 행",
         "orphan_attach": "붙을 곳을 찾지 못한 값", "coord_mismatch": "문서의 상위 공정과 골격이 다른 곳"}


def result(env):
    """넣은 결과를 그래프에서 직접 센다. 「들어간 행」은 그 행에서 나온 노드나 관계가 그래프에 있는 행이다."""
    from core.state.bootstrap import open_graph
    from router import discover
    did, seen, new, rel = env["doc_id"], set(), {}, 0
    mine = lambda ps: [p for p in ps or [] if str(p).split("#", 1)[0] == did]                                  # noqa: E731
    for lay in discover():
        g = open_graph(lay)
        for n in g.nodes.values():
            got = mine(n.get("provenance"))
            seen |= {_row(p) for p in got}
            if got and n.get("status") == "auto" and len(got) == len(n["provenance"]):
                new[n["category"]] = new.get(n["category"], 0) + 1
        for e in g.edges:
            got = mine(e.get("provenance"))
            seen |= {_row(p) for p in got}
            rel += bool(got)
    rows = [_row(r["source_locator"]) for r in env["records"]]
    return {"rows": len(rows), "in": [r for r in rows if r in seen], "left": [r for r in rows if r not in seen], "nodes": new, "edges": rel}


def put(job):
    from cli import doc_coord, ingest
    from core import paths
    from core.build.entry import finalize, run_document
    sel, no = choose(job["file"])
    if no:
        raise Bad(no["why"])
    learned = settle(job["picks"])
    doc_coord.record(sel["doc_id"], job["coord"] or None, ACTOR)
    env, row = parse(job["file"], sel, job["coord"] or None), {}
    if ingest._clash(env, sel, row, job["file"]) is None:
        raise Bad("이대로 넣으면 같은 항목에 서로 다른 값이 부딪쳐 일부가 빠집니다. 양식 등록에서 열의 역할을 고친 뒤 다시 넣어 주세요. " + row.get("reason", ""))
    f = paths.ensure(paths.work("parsed", f"{sel['doc_id']}.json"))
    Path(f).write_text(json.dumps(env, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    r, _m, _x = run_document(env, routing=sel["basis"])
    if r.status != "ok":
        raise Bad(f"넣지 못했습니다. {r.reason}")
    finalize()
    return {"learned": learned, "result": result(env)}


def main():
    for f in (sys.stdin, sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    job = json.loads(sys.stdin.read())
    if job.get("log"):
        llm.record(job["log"], "ingest")
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):                            # 엔진이 화면에 쓰는 글은 버린다
            out = {"ok": True, **{"read": read, "put": put, "decide": decide}[job["act"]](job)}
    except Bad as e:
        out = {"ok": False, "why": str(e)}
    except SystemExit as e:
        print(said.getvalue()[-3000:], e, file=sys.stderr)
        raise SystemExit(1) from None
    print("\n" + json.dumps(out, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
