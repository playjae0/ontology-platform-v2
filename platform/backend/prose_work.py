# -*- coding: utf-8 -*-
"""산문(엑셀 글)의 일꾼 — 시트의 역할, 목차 읽기, 목차 고치기와 자르기. 서버(`prose.py`)가 자식 프로세스로 부른다.

    python platform/backend/prose_work.py  < 일감(JSON)  > 마지막 줄에 결과(JSON)

목차를 읽는 것(시트마다 LLM 한 번), 고침의 검사, 조각으로 자르는 것은 모두 엔진의 함수다. 여기서 정하는 것은 화면의 말과 「단마다 한 번에」뿐이다.
그래프, 골격, 등록부에는 쓰지 않는다. 엔진이 남기는 것은 LLM 답의 재사용 기록(`work/struct_maps/`)뿐이다.

화면의 목차 `{head, ignore: [행], heads: [{row, up, role, name, cut}], spans: [[첫 행, 끝 행]]}` — `head`는 시트의 제목 줄, `up`은 바로 위 제목의 행, `role`은 node(노드가 됨),
group(묶음), text(설명 글), 빈 값(정하지 않음), `cut`은 그 제목부터 새 조각이라는 뜻이다. `spans`는 사람이 줄로 정한 조각이고 제목에서 자르는 것보다 앞선다.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

import llm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
ROLE = {"node": "대상", "group": "묶음", "text": "주제"}                      # 화면의 말 → 엔진의 구조 역할
BACK = {**{v: k for k, v in ROLE.items()}, "설명": "text"}


class Bad(ValueError):
    """할 수 없는 일 — 글은 화면이 그대로 읽는다."""


# ---------------------------------------------------------------- 시트
def sheets(job):
    """시트마다의 역할 — 모양을 보는 규칙과 LLM이 같으면 그것, 다르면 참고."""
    from cli import sheet_gate
    rows = sheet_gate.rows_of(job["file"])
    sheet_gate.judge(rows, True)
    if not any(r["suggest"] == "read" for r in rows):                      # 읽을 시트가 하나도 없으면 둘 가운데 하나라도 읽자고 한 것
        for r in rows:
            r["suggest"] = "read" if "read" in (r["logic"], r["llm"]) else r["suggest"]
    return {"sheets": [{"name": r["name"], "role": r["suggest"], "sure": r["logic"] == r["llm"], "why": r.get("llm_reason")} for r in rows]}


def frames(job):
    """읽는 시트의 줄 `{시트: (줄, 재료)}` — 엔진의 엑셀 산문 어댑터가 읽은 그대로."""
    from parser import reader
    from parser.adapters import basic_prose_xlsx as A
    want, out = set(job["read"]), {}
    for sh in reader.read(job["file"]).get("sheets") or []:
        p = A._prep(sh) if sh.get("name") in want else None
        if p:
            out[p["name"]] = p
    return out


# ---------------------------------------------------------------- 목차의 두 모양
def shown(st):
    """엔진의 구조 → 화면의 목차."""
    from parser import ladder
    from parser.struct_rule import FRAME_ROW
    hs = [h for h in st["headings"] if h["row"] != FRAME_ROW]
    head = next((h["row"] for h in hs if h.get("sig") == ladder.TITLE), None)
    ign = sorted({r for j in st.get("joins") or [] if j.get("what") == "무시" for r in range(j["from_row"], j["to_row"] + 1)})
    return {"head": head, "ignore": ign, "heads": [{"row": h["row"], "up": h.get("parent") if h.get("parent") not in (head, FRAME_ROW) else None,
                                                    "role": BACK.get(h.get("role")), "name": h.get("name"), "cut": bool(h.get("cut"))} for h in hs if h["row"] != head]}


def engine(t, labs):
    """화면의 목차 → 엔진의 구조(`contract`와 같은 꼴)."""
    from parser import ladder
    sig, rows = {x["row"]: x.get("sig") for x in labs}, [x["row"] for x in labs]
    hs = [{"row": h["row"], "parent": h["up"] if h["up"] is not None else t["head"], "role": ROLE.get(h["role"]), "name": h.get("name"), "cut": bool(h.get("cut")), "sig": sig.get(h["row"])} for h in t["heads"]]
    if t["head"] is not None:
        hs.append({"row": t["head"], "parent": None, "role": None, "name": None, "cut": False, "sig": ladder.TITLE})
    joins, off = [], set(t["ignore"])
    for r in rows:                                                         # 이어진 줄은 한 구간으로
        if r in off:
            if joins and joins[-1]["next"] == r:
                joins[-1]["to_row"] = r
            else:
                joins.append({"from_row": r, "to_row": r, "what": "무시"})
            i = rows.index(r) + 1
            joins[-1]["next"] = rows[i] if i < len(rows) else None
    for j in joins:
        j.pop("next")
    return {"headings": sorted(hs, key=lambda h: rows.index(h["row"])), "joins": joins, "spans": t.get("spans") or []}


def depths(t):
    up, out = {h["row"]: h["up"] for h in t["heads"]}, {}

    def deep(r):
        if r not in out:
            out[r] = 1 + (deep(up[r]) if up[r] in up else 0)
        return out[r]
    for r in up:
        deep(r)
    return out


def cut_at(t, level):
    """이 단에서 자르기 — 그 단의 제목과, 그 단까지 내려가지 않고 끝나는 제목이 새 조각을 연다."""
    d, ups = depths(t), {h["up"] for h in t["heads"]}
    return {h["row"] for h in t["heads"] if d[h["row"]] == level or d[h["row"]] < level and h["row"] not in ups}


# ---------------------------------------------------------------- 자르기
def pieces(p, st):
    """엔진이 이 목차로 자른 조각 `[{from, to, lines, chars, path: [행], auto}]` — `auto`는 너무 길어 코드가 더 나눈 조각."""
    from parser import struct_rule
    from parser.adapters.basic_prose_xlsx import _marks
    got = struct_rule.frame_chunks(p["name"], p["lines"], p["rows"], lambda a, b: f"{a}-{b}", " > ", {}, structure_fn=lambda _n, _l: st,
                                   marks_fn=lambda: _marks(p["mats"]), mats=p["mats"], labs=p["labs"])
    on, out = [n for n, _t in p["lines"]], []
    for c in got:
        a, b = map(int, c["source_locator"].split("-"))
        out.append({"from": a, "to": b, "lines": sum(a <= n <= b for n in on), "chars": len(c["text"]),
                    "path": [x["row"] for x in c["meta"].get("structure") or []], "auto": bool(c["meta"].get("char_cap_part")), "span": next((i for i, (x, y) in enumerate(st.get("spans") or []) if x <= a and b <= y), None) is not None})
    return out


def look(t, now, more=()):
    """사람이 살펴볼 곳 `[{rows, say}]` — 모두 목차의 모양에서 센 것이다. 무엇이 맞는지는 정하지 않는다."""
    out = [dict(x) for x in more]
    above = [h["row"] for h in t["heads"] if t["head"] is not None and h["row"] < t["head"]]
    if above:
        out.append({"rows": [t["head"], *above], "say": "시트의 제목으로 본 줄보다 위에 다른 제목이 있습니다."})
    bare = [c["from"] for c in now if not c["path"]]
    if bare:
        out.append({"rows": bare, "say": "제목 없이 잘린 조각입니다."})
    return out


def small(ps):
    """잘게 잘렸나 — 조각의 반 넘게가 엔진이 긴 조각을 나눌 때 지키는 최소 크기보다 작다."""
    from parser import struct_map as SM
    return sum(c["chars"] < SM.CHUNK_MAX_CHARS // SM.FLOOR_DIV for c in ps) * 2 > len(ps)


def state(t, p, more=()):
    """화면이 그리는 것 한 벌 — 목차, 조각, 살펴볼 곳, 단마다 자르면 몇 조각인가."""
    now, d, cuts = pieces(p, engine(t, p["labs"])), depths(t), []
    for lv in sorted(set(d.values())):
        at = cut_at(t, lv)
        got = pieces(p, engine({**t, "heads": [{**h, "cut": h["row"] in at} for h in t["heads"]]}, p["labs"]))
        cuts.append({"level": lv, "on": [(c["from"], c["to"]) for c in got] == [(c["from"], c["to"]) for c in now], "small": small(got), "n": len(got), "min": min(c["lines"] for c in got), "max": max(c["lines"] for c in got)})
    fit = [c["level"] for c in cuts if not c["small"]]                     # 잘게 잘렸으면, 잘지 않은 단 가운데 가장 깊은 단을 권한다. 정하는 것은 사람이다
    return {"tree": t, "best": fit[-1] if small(now) and fit else None, "small": small(now), "pieces": now, "look": look(t, now, more), "cuts": cuts}


# ---------------------------------------------------------------- 읽기
def outline(job):
    """시트 하나의 목차 — LLM 한 번. 앞 시트의 판단을 참고로 싣는다(이미 읽은 시트는 재사용 기록이 답해 LLM을 부르지 않는다)."""
    import core.paths  # noqa: F401 — 재사용 기록의 자리를 건다
    from core.build import sheet_tree as STT
    ps, did, want = frames(job), job["doc_id"], job["sheet"]
    if want not in ps:
        raise Bad("글이 없는 시트입니다.")
    STT.set_doc(did, {n: p["labs"] for n, p in ps.items()})
    st = None
    for n, p in ps.items():
        if n != want and n not in job["done"]:                             # 아직 읽지 않은 앞 시트는 여기서 읽지 않는다
            continue
        st = STT.ingest(did, n, p["labs"], STT.prev_of(did, n))
        if n == want:
            break
    if st is None:
        raise Bad("LLM이 답하지 않아 목차를 읽지 못했습니다. 잠시 뒤 다시 눌러 주세요.")
    p, tr = ps[want], st["tree"]
    more = [{"rows": [x["row"]], "say": "LLM이 확신하지 못했습니다. " + str(x.get("why") or "")} for x in tr.get("unsure") or []]
    t = shown(st)
    first = next((h["row"] for h in t["heads"]), None)
    if t["head"] is not None and first is not None and first < t["head"]:  # 위에 다른 제목이 있는 줄은 시트의 제목일 수 없다 — 보통 제목으로 돌리고 알린다
        r, t = t["head"], edit(t, [{"do": "up", "row": t["head"], "up": None}, {"do": "cut", "row": t["head"], "on": not any(h["cut"] for h in t["heads"] if h["row"] > t["head"])}], p["labs"])
        more.append({"rows": [r], "say": "LLM이 시트의 제목으로 골랐지만 위에 다른 제목이 있어 보통 제목으로 두었습니다. 역할을 정해 주세요."})
    lines = [{"row": x["row"], "text": x["text"], "depth": x.get("depth") or 0, "bold": "굵게" in x["marks"], "gap": x["gap"]} for x in p["labs"] if x["row"]]
    return {"lines": lines, "why": {str(r): h["why"] for r, h in tr["result"]["headings"].items() if h.get("why")}, "more": more, **state(t, p, more)}


# ---------------------------------------------------------------- 고치기
def edit(t, ops, labs):
    """고침 여럿을 차례로 — 제목, 부모, 역할은 엔진의 검사(`structure_edit`)를 그대로 거친다. 하나라도 안 되면 아무것도 바꾸지 않는다."""
    from core.build import structure_edit as SE
    from parser import sig as SG
    rows = {x["row"] for x in labs if x["row"]}
    for o in ops:
        do, r = o["do"], o.get("row")
        by = {h["row"]: h for h in t["heads"]}
        if do in ("level", "cutlevel"):
            d, lv = depths(t), o.get("level")
            if lv not in d.values():
                raise Bad(f"{lv}단이 없습니다.")
            if do == "cutlevel":
                at = cut_at(t, lv)
                t = {**t, "spans": [], "heads": [{**h, "cut": h["row"] in at} for h in t["heads"]]}
                continue
            hs = [h for h in t["heads"] if d[h["row"]] == lv]
            free = {h["row"] for h in hs if h["role"] != "text"} or {h["row"] for h in hs}      # 섞여 있으면 설명 글은 그대로 둔다
            t = {**t, "heads": [{**h, "role": o["role"], "name": h["name"] if o["role"] == "node" else None} if h["row"] in free else h for h in t["heads"]]}
            continue
        if r not in rows:
            raise Bad(f"{r}행이 이 시트에 없습니다.")
        if do in ("span", "unspan"):                                       # 줄로 정한 조각 — 겹치는 앞의 것은 풀린다
            a, b = sorted((r, o["to"] if o.get("to") is not None else r))
            if b not in rows:
                raise Bad(f"{b}행이 이 시트에 없습니다.")
            rest = [x for x in t.get("spans") or [] if x[1] < a or b < x[0]]
            t = {**t, "spans": sorted([*rest, [a, b]] if do == "span" else rest)}
            continue
        if do in ("skip", "unskip") and o.get("to") not in (None, r):      # 여러 줄을 한꺼번에
            mine = {x for x in rows if min(r, o["to"]) <= x <= max(r, o["to"])}
            t = {**t, "ignore": sorted(set(t["ignore"]) | mine if do == "skip" else set(t["ignore"]) - mine)}
            if do == "skip":
                up = {h["row"]: h["up"] for h in t["heads"]}

                def over(x):                                               # 빠진 제목의 아래는 그 위 제목으로
                    while x in mine:
                        x = up.get(x)
                    return x
                t = {**t, "head": None if t["head"] in mine else t["head"], "heads": [{**h, "up": over(h["up"])} for h in t["heads"] if h["row"] not in mine]}
            continue
        if do in ("skip", "unskip"):
            off, gone = set(t["ignore"]), {r}
            if do == "skip" and r in by:                                   # 제목이면 그 아래 글까지 — 제목만 빼면 글이 제목 없이 남는다
                d = depths(t)
                end = next((h["row"] for h in t["heads"] if h["row"] > r and d[h["row"]] <= d[r]), None)
                gone = {x for x in rows if x >= r and (end is None or x < end)}
            t = {**t, "ignore": sorted(off | gone if do == "skip" else off - gone)}
            if do == "skip":
                t = {**t, "head": None if t["head"] in gone else t["head"], "heads": [h for h in t["heads"] if h["row"] not in gone]}
            continue
        if r in t["ignore"]:
            raise Bad(f"{r}행은 읽지 않는 줄입니다. 먼저 「읽기」로 바꿔 주세요.")
        if do in ("join", "split"):                                        # 조각 하나를 바로 위 제목째로 합치기, 바로 아래 제목마다 나누기
            if r not in by:
                raise Bad("제목이 없는 조각은 합치거나 나눌 수 없습니다. 먼저 제목을 정해 주세요.")
            to = r if do == "split" or not by[r]["cut"] else by[r]["up"]
            if to is None:
                raise Bad("맨 위 제목의 조각이라 더 합칠 수 없습니다.")
            kids, under = {h["row"] for h in t["heads"] if h["up"] == to}, {to}
            if do == "split" and not kids:
                raise Bad("아래에 제목이 없어 더 나눌 수 없습니다. 나눌 줄을 먼저 제목으로 바꿔 주세요.")
            for h in t["heads"]:                                           # 부모가 늘 앞에 있다
                if h["up"] in under:
                    under.add(h["row"])
            on = {to} if do == "join" else kids
            end = next((h["row"] for h in t["heads"] if h["row"] > to and h["row"] not in under), max(rows) + 1)
            t = {**t, "spans": [x for x in t.get("spans") or [] if x[1] < to or end <= x[0]], "heads": [{**h, "cut": h["row"] in on} if h["row"] in under else h for h in t["heads"]]}
            continue
        if do == "cut":
            own, up = max((x for x in by if x <= r), default=None), {h["row"]: h["up"] for h in t["heads"]}
            box = next((x for x in t.get("spans") or [] if x[0] <= r <= x[1]), None)
            line = [own]
            while line[-1] in up:
                line.append(up[line[-1]])
            big = next((x for x in line if x != r and x in by and by[x]["cut"]), None)
            if o["on"] and (box or big or r not in by):                    # 이미 한 조각인 글의 가운데 — 이 줄부터 그 조각의 끝까지를 줄로 정한다
                d = depths(t)
                end = box[1] if box else max(x for x in rows if x < next((h["row"] for h in t["heads"] if h["row"] > r and (not big or d[h["row"]] <= d[big])), max(rows) + 1))
                rest = [x for x in t.get("spans") or [] if x[1] < r or end < x[0]]
                t = {**t, "spans": sorted([*rest, *([[box[0], max(x for x in rows if x < r)]] if box and box[0] < r else []), [r, end]])}
                continue
            if r not in by:
                raise Bad(f"{r}행은 제목이 아니라서 자르기를 풀 것이 없습니다.")
            t = {**t, "heads": [{**h, "cut": bool(o["on"])} if h["row"] == r else h for h in t["heads"]]}
            continue
        if do == "top":                                                    # 시트의 제목 줄로 — 앞의 것은 보통 제목이 된다
            old = t["head"]
            hs = [{**h, "up": by[r]["up"] if r in by and h["up"] == r else h["up"]} for h in t["heads"] if h["row"] != r]
            if old is not None and old != r:
                hs.append({"row": old, "up": None, "role": None, "name": None, "cut": False})
            t = {**t, "head": r, "heads": sorted(hs, key=lambda h: h["row"])}
            continue
        if r == t["head"] and do in ("role", "up"):                        # 시트의 제목 줄을 보통 제목으로 — 그 아래 있던 맨 윗단은 아래 줄만 따라온다
            t = {**t, "head": None, "heads": sorted([{"row": r, "up": None, "role": None, "name": None, "cut": False}, *({**h, "up": r} if h["up"] is None and h["row"] > r else h for h in t["heads"])], key=lambda h: h["row"])}
            by = {h["row"]: h for h in t["heads"]}
        what = {"head": "제목 더함", "body": "제목 뺌", "up": "부모 바꿈", "name": "대상", "role": "대상" if o.get("role") == "node" else "역할"}.get(do)
        if not what:
            raise Bad("할 수 없는 일입니다.")
        es = [{"row": r, "what": what, "parent": o.get("up"), "role": ROLE.get(o.get("role")), "name": o.get("name") or (by.get(r) or {}).get("name") if do in ("role", "name") else None}]
        if do == "head" and "up" not in o:                                 # 자리를 말하지 않으면 바로 앞 제목의 형제
            prev = [h for h in t["heads"] if h["row"] < r]
            es[0]["parent"] = prev[-1]["up"] if prev else None
        if es[0]["parent"] is None and t["head"] is not None and r > t["head"]:
            es[0]["parent"] = t["head"]
        st = engine(t, labs)
        hs, js, took, bad = SE.apply_edits("화면", "", labs, st["headings"], {"edits": es}, joins=st["joins"])
        if bad or not took:
            why = bad[0]["버림"] if bad else ""
            raise Bad(f"{r}행: " + ("이미 제목입니다." if "이미 제목" in why else "위 제목은 그 줄보다 앞에 있는 제목이어야 합니다." if "앞의 제목" in why else "제목이 아닙니다." if "제목이 아니다" in why
                                   else "이름은 그 줄에 적힌 글자 그대로여야 합니다." if "글자 밖" in why else "할 수 없는 일입니다."))
        t = {**shown({"headings": hs, "joins": js}), "spans": t.get("spans") or []}
    for h in t["heads"]:                                                   # 노드의 이름은 언제나 줄의 글자에서 온다
        if h["role"] == "node" and not h["name"]:
            h["name"] = SG.strip_head(next(x["text"] for x in labs if x["row"] == h["row"])) or None
    return t


def change(job):
    ps = frames({**job, "read": [job["sheet"]]})
    p = ps[job["sheet"]]
    was, t = {h["row"]: h for h in job["tree"]["heads"]}, edit(job["tree"], job["ops"], p["labs"])
    now, on = {h["row"]: h for h in t["heads"]}, {"head": [t["head"], job["tree"]["head"]] if t["head"] != job["tree"]["head"] else [], "ignore": set(t["ignore"]) ^ set(job["tree"]["ignore"])}
    sp, old = t.get("spans") or [], job["tree"].get("spans") or []
    lines = {n for x in [*sp, *old] if (x in sp) != (x in old) for n, _t in p["lines"] if x[0] <= n <= x[1]}
    diff = lines | {r for r in {*was, *now} if was.get(r) != now.get(r)} | {r for r in on["head"] if r} | on["ignore"]
    more = [x for x in job.get("more") or [] if not diff & set(x["rows"])]              # 사람이 고친 줄은 더 묻지 않는다
    return {**state(t, p, more), "more": more, "changed": sorted(diff)}


def main():
    for f in (sys.stdin, sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    job = json.loads(sys.stdin.read())
    if job.get("log"):
        llm.record(job["log"], "prose")
    try:
        with contextlib.redirect_stdout(io.StringIO()):                    # 엔진이 화면에 쓰는 글은 버린다
            out = {"ok": True, **{"sheets": sheets, "outline": outline, "change": change}[job["act"]](job)}
    except Bad as e:
        out = {"ok": False, "why": str(e)}
    print("\n" + json.dumps(out, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
