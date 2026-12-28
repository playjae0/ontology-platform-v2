# -*- coding: utf-8 -*-
"""양식 등록 1, 2단계의 일꾼 — 표의 모양(시트, header, 데이터 행)과 열의 뜻. 서비스 서버가 자식 프로세스로 부른다.

    python platform/backend/register_work.py  < 일감(JSON)  > 마지막 줄에 결과(JSON)

행 찾기, 열 맞추기, 검사는 엔진(`cli/register`)의 것을 그대로 쓴다. 여기서 하는 일은 셋이다.
1. 엔진의 답(`ans`)과 필드 초안(`sc`)을 열마다의 뜻으로 옮겨 화면에 준다(`state`).
2. 클릭과 말을 **같은 고침(op)** 으로 받아 코드가 적용한다(`apply_op`). 고침은 필드 이름이 아니라 열 글자로 적는다.
3. 사람이 정한 것(`dec`)을 따로 들고, 다시 판정한 답 위에 덮어쓴다(`replay`). LLM은 사람이 정한 것을 바꾸지 못한다.

상태 폴더에는 사람이 「확정」을 눌렀을 때만 쓴다(`confirm`). LLM에 보낸 것과 받은 것은 `log` 파일에 남긴다.
"""
from __future__ import annotations

import copy
import json
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SAID = "화면에서 확인"                      # 「윗행과 같음」을 사람이 승인했다는 표시. LLM의 답에서는 지운다
STATE_V = 4                                # 화면에 주는 상태의 꼴이 바뀌면 올린다. 저장된 초안은 열 때 새 꼴로 만든다
ANCHOR = "@process_ref"
LATER = {"G4H", "G4K"}                      # 표본의 이름이 골격에 있나 — 문서마다 다르므로 등록이 아니라 문서를 넣을 때 맞춘다
TAKEN = {"cp", "pfmea", "ppt_process", "ppt_quality"}      # 엔진이 이미 쓰는 문서 종류 이름
COORD = {"process_group": "상위 공정", "process_ref": "공정", "process_no": "공정 번호", "electrode_type": "극성", "context": "적용 범위(모델, 라인 등)"}
AS = {"entity": "kind", "anchor": "point", "attribute": "value", "content": "text", "meta": "meta"}
ROLE = {v: k for k, v in AS.items()}


class Bad(ValueError):
    """할 수 없는 고침 — 글은 화면과 LLM이 그대로 읽는다."""


# ---------------------------------------------------------------- LLM
def record(log):
    """게이트웨이의 전송을 감싸 보낸 것, 받은 것, 토큰을 남긴다(준비 화면의 기록과 같은 꼴)."""
    from core.llm import gateway
    post0, lock = gateway._post, threading.Lock()

    def post(url, payload, key, timeout):
        t0, d, err = time.time(), None, None
        try:
            d = post0(url, payload, key, timeout)
            return d
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            raise
        finally:
            if "messages" in payload:
                row = {"point": "register", "model": payload.get("model"), "messages": payload["messages"], "error": err,
                       "out": ((((d or {}).get("choices") or [{}])[0]).get("message") or {}).get("content"), "usage": (d or {}).get("usage"),
                       "at": time.strftime("%Y-%m-%d %H:%M:%S"), "secs": round(time.time() - t0, 2)}
                with lock, open(log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
    gateway._post = post


def _obj(**p):
    return {"type": "object", "additionalProperties": False, "required": list(p), "properties": p}


S, I, B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
_one = _obj(value=S, quote=S, why=S)
GUESS_SCHEMA = _obj(sheet=_one, layer=_one, kind=_one)
GUESS = """엑셀 문서 하나를 등록하려고 한다. 사람이 정할 세 가지를 네가 먼저 제안한다: 읽을 시트, 정보층, 문서 종류.
입력은 시트마다 앞쪽 행을 적힌 그대로 옮긴 것과, 정보층마다 다루는 종류와 그 정의다.

- sheet.value: 읽을 시트의 이름. 같은 꼴의 행이 이어지는 본 표가 있는 시트다.
- layer.value: 정보층의 이름(입력 「정보층」의 열쇠 가운데 하나). 그 안의 종류 이름을 적지 않는다. 표가 주로 말하는 것이 그 층의 정의와 맞아야 한다. 정의로 가를 수 없으면 빈 글로 둔다.
- kind.value: 문서가 스스로 밝힌 종류의 이름(제목이나 시트 이름에 적힌 글자). 적혀 있지 않으면 빈 글로 둔다. 지어내지 않는다.
- quote: 그렇게 본 근거가 되는 칸 하나의 글자를 그대로 옮긴다. 여러 칸을 잇지 않는다. 근거가 없으면 value와 quote를 모두 비운다.
- why: 까닭을 쉬운 한국어 한 문장으로.
틀린 제안보다 빈 답이 낫다."""

SHAPE_SCHEMA = _obj(notes={"type": "array", "items": _obj(what=S, rows=S, quote=S)})
SHAPE = """표를 다음 규칙으로 읽으려고 한다: 한 행이 한 건이고, 한 칸에는 한 가지 사실만 있고, 열의 이름은 header에만 있다.
이 규칙으로 읽으면 한 건이 갈라지거나, 여러 건이 하나로 합쳐지거나, 다른 뜻의 값이 섞이는 곳이 있는지 본다. 입력은 시트의 행을 적힌 그대로 옮긴 것이다. 병합한 칸은 첫 칸에만 적고 범위를 붙였다.
「읽지 않는 행」은 이 규칙으로는 건너뛰게 되는 행이다. 거기에 데이터 행을 알아듣는 데 필요한 글이 있으면 그것도 적는다. 병합, 빈칸, 「〃」, 한 칸에 쉼표로 나열한 값은 이미 따로 처리하므로 적지 않는다. 값이 옳은지, 빠졌는지도 여기서 보지 않는다. 읽는 규칙이 맞지 않는 구조만 본다.

- 실제로 보이는 곳만 notes에 적는다. what은 무엇이 어떻게 규칙과 다른지 쉬운 한국어 한 문장, rows는 그 행 번호, quote는 그 행의 한 칸에 적힌 글자 그대로다.
- 같은 까닭은 한 번만 적는다. 없으면 빈 목록으로 답한다. 추측으로 적지 않는다."""

EDIT = _obj(do={"type": "string", "enum": ["col", "blank", "multi", "rows", "edge_add", "edge_del"]}, col=S,
            **{"as": {"type": "string", "enum": ["", "coord", "kind", "point", "value", "text", "meta", "skip"]}}, name=S, to=S, by_model=B,
            meaning=S, on=B, header_from=I, header_to=I, start=I, end=I, skip={"type": "array", "items": I}, rel=S, other=S)
TALK_SCHEMA = _obj(answer=S, edits={"type": "array", "items": EDIT})
TALK = """너는 표 양식을 등록하는 화면을 돕는다. 사용자는 코드를 모르는 실무자다. 입력은 표의 원문, 지금 판정(열마다의 뜻), 막힌 것, 고를 수 있는 것, 사용자의 말, 사용자가 화면에서 짚은 곳이다.
묻는 말이면 원문과 지금 판정을 근거로 답하고 edits를 비운다. 고치라는 말이면 고칠 것을 edits에 적는다. 뜻이 갈리면 고치지 말고 되묻는다.

고침(edits)의 꼴. 쓰지 않는 칸은 빈 글, 0, false, 빈 목록으로 둔다.
- do=col: col 열의 뜻을 바꾼다. as는
  coord(공정 위치. name은 「고를 수 있는 것」의 공정 위치에서) · kind(값마다 따로 세우는 대상. name은 종류에서) · point(이미 골격에 있는 대상을 가리킨다. name은 종류에서) ·
  value(다른 열의 대상에 붙는 비교할 값. to는 그 대상의 열) · text(다른 열의 대상에 붙는 설명 글. to는 그 대상의 열) · meta(문서 정보) · skip(읽지 않음).
  by_model은 value가 모델이나 라인에 따라 달라질 때만 true다.
- do=blank: col 열의 빈칸의 뜻을 meaning으로 바꾼다(빈칸의 뜻에서).
- do=multi: col 열의 한 칸에 값이 여러 개 들어 있으면 on=true.
- do=rows: header_from, header_to, start, end, skip으로 행을 다시 정한다. 바꾸지 않는 번호도 지금 값으로 모두 채운다.
- do=edge_add, edge_del: col과 other 사이의 관계 rel을 더하거나 뺀다. 방향은 「관계」에 적힌 대로 col에서 other로다. 공정은 "공정"이라고 적는다.

지킬 것
- 말한 것만 고친다. 「고를 수 있는 것」에 없는 이름을 만들지 않는다. 없으면 없다고 답한다.
- 문서의 값은 고칠 수 없다. 여기서는 읽는 방법만 정한다.
- answer는 쉬운 한국어 존댓말로 짧게 쓴다. 원문을 들 때는 칸의 글자를 그대로 옮긴다. 고침은 사용자가 눌러야 들어가므로 바꿨다고 하지 말고 바꿀 안이라고 말한다. 내부 이름(coord, kind 같은 말)은 쓰지 않는다."""


# ---------------------------------------------------------------- 자리
class Work:
    def __init__(self, job):
        from cli.register import blocks, samples, table
        from core.state import catalog
        from core.state.bootstrap import COORD_CATEGORY
        self.T, self.BL, self.SM, self.catalog, self.process = table, blocks, samples, catalog, COORD_CATEGORY
        self.file, self.layer, self.dt = job["file"], job["layer"], re.sub(r"[^\w가-힣]+", "_", job["kind"]).strip("_") or "form"
        try:
            raw, bind = table.sample_raw(self.file, {n: ("read" if n == job["sheet"] else "ref") for n in job["sheets"]}, self.dt, self.layer)
        except SystemExit:
            raise Bad("이 시트는 읽을 수 없습니다. 숨긴 시트이거나 비어 있습니다.") from None
        self.s = samples.Sheet(raw, bind=bind)
        self.d = table.Desk(self.dt, self.layer, self.s, Path(self.file), [], None, True, False, None, self.dt, [], {}, [])
        self.d.words = [SAID]
        self.voc = samples.vocab(self.layer)
        from core import paths
        from core.state.config_grammar import read_json
        self.rels = [{"src": p.get("src"), "rel": p.get("rel"), "dst": p.get("dst"), "what": p.get("정의문") or ""} for p in catalog.layer_patterns(read_json(paths.layers(self.layer, "config.json")))]

    # ---- 뜻
    def heads(self, ans):
        self.s.heads = self.T.preflight.merged_names(self.s.sh, (ans["header"]["from"], ans["header"]["to"]))

    def name(self, c):
        return self.s.heads.get(c) or f"{c}열"

    def col_of(self, ans, f):
        """필드의 열. 여러 열이 한 필드로 묶였으면 앞에 있는 열이 대표다."""
        cs = {x["col"] for x in ans["columns"] if x["field"] == f}
        return next((c for c in self.s.cols if c in cs), None)

    def twins(self, ans, c):
        """`c`와 한 필드로 묶인 열들(자기 포함)."""
        fs = {x["field"] for x in ans["columns"] if x["col"] == c and x["field"]}
        return [k for k in self.s.cols if any(x["col"] == k and x["field"] in fs for x in ans["columns"])]

    def meaning(self, ans, sc, c):
        out = []
        for x in ans["columns"]:
            f = x["field"]
            if x["col"] != c or not f:
                continue
            if f in COORD:
                out.append({"as": "coord", "name": f, "field": f})
                continue
            sp = sc["fields"].get(f) or {}
            m = {"as": AS.get(sp.get("role"), "?"), "field": f, "name": sp.get("category") or sp.get("target_category") or ""}
            if m["as"] in ("value", "text"):
                m.update(name="", to=self.col_of(ans, sp.get("attach_to_field")) or "", by_model=bool(sp.get("contextual")))
            out.append({**m, "optional": bool(sp.get("optional"))})
        return out

    def edges(self, ans, sc):
        """관계 — 끝을 열 글자로. 공정은 `공정`."""
        end = lambda v: "공정" if str(v).lstrip("@") in ("process_ref", "process_group") else self.col_of(ans, str(v).lstrip("@"))   # noqa: E731
        return [(end(e["from"]), e["relation"], end(e["to"])) for e in sc["edges"]]

    def cat(self, ans, sc, c):
        if c == "공정":
            return self.process
        return next((m["name"] for m in self.meaning(ans, sc, c) if m["as"] in ("kind", "point")), None)

    def links(self, ans, sc, c):
        """`c` 열의 대상을 이을 수 있는 관계 `[(a, rel, b)]` — 층의 허용 관계 안에서."""
        ends = ["공정"] * any(x["field"] in ("process_ref", "process_group") for x in ans["columns"]) + [k for k in self.s.cols if k != c and self.cat(ans, sc, k)]
        me = self.cat(ans, sc, c)
        return [t for k in ends for p in self.voc["관계 패턴"] for t in (((c, p["rel"], k),) if (p["src"], p["dst"]) == (me, self.cat(ans, sc, k)) else ())
                + (((k, p["rel"], c),) if (p["src"], p["dst"]) == (self.cat(ans, sc, k), me) else ())]

    # ---- 고침
    def put(self, ans, sc, c, ms, why=""):
        """열 하나의 뜻을 통째로 바꾼다. 붙는 대상(`to`)은 `tie`가 잇는다."""
        T = self.T
        cur = {(m["as"], m["name"]): m["field"] for m in self.meaning(ans, sc, c) if m["as"] in ("kind", "point")}
        old = [x["field"] for x in ans["columns"] if x["col"] == c and x["field"]]
        ans["columns"] = [x for x in ans["columns"] if x["col"] != c]
        ans["unread"] = [x for x in ans["unread"] if x["col"] != c]
        ms = [{**m, "field": cur.get((m["as"], m.get("name"))) or m.get("field")} for m in ms]       # 뜻이 그대로면 필드도 그대로 — 붙어 있던 값이 떨어지지 않는다
        keep = {m["field"] for m in ms if m["as"] != "coord"}
        for f in old:
            if f not in keep and not any(x["field"] == f for x in ans["columns"]):
                self.gone(ans, sc, f)
        if not ms:
            ans["unread"].append({"col": c, "state": T.SKIP, "why": why})
        for m in ms:
            if m["as"] == "coord":
                f = m["name"]
                for x in [x for x in ans["columns"] if x["field"] == f]:
                    ans["columns"].remove(x)
                    if not any(y["col"] == x["col"] for y in ans["columns"]):
                        ans["unread"].append({"col": x["col"], "state": T.UNSURE, "why": f"{COORD[f]}을(를) {c}열에서 읽기로 해서 이 열의 뜻이 비었습니다"})
                if f == "context" and not ans["context_key"]:
                    ans["context_key"] = self.name(c)
            else:
                f = m.get("field") or re.sub(r"[^\w가-힣]+", "_", self.name(c)).strip("_") or f"col_{c}"
                while f in COORD or f not in cur.values() and any(x["field"] == f for x in ans["columns"]) or f in cur.values() and (m["as"], m.get("name")) not in cur and any(x["field"] == f for x in ans["columns"]):
                    f += "_2"
                was = sc["fields"].get(f) or {}
                sp = {"role": ROLE[m["as"]]}
                if m["as"] == "kind":
                    sp["category"] = m["name"]
                if m["as"] == "point":
                    sp["target_category"] = m["name"]
                if m["as"] in ("value", "text"):
                    sp["attach_to_field"] = ""
                    if m["as"] == "value" and was.get("attr_name"):
                        sp["attr_name"] = was["attr_name"]
                if m.get("by_model") and m["as"] == "value":
                    sp["contextual"] = True
                if m.get("optional") or m["as"] == "meta":                # 문서 정보는 비어 있어도 된다
                    sp["optional"] = True
                sc["fields"][f] = sp
            ans["columns"].append({"col": c, "field": f, "quote": ""})

    @staticmethod
    def gone(ans, sc, f):
        sc["fields"].pop(f, None)
        sc["edges"] = [e for e in sc["edges"] if f not in (str(e["from"]).lstrip("@"), str(e["to"]).lstrip("@"))]
        ans["blank"], ans["multi"] = [x for x in ans["blank"] if x["field"] != f], [x for x in ans["multi"] if x != f]

    def tie(self, ans, sc, c, ms):
        """값과 글을 그 대상의 열에 잇는다."""
        for m in ms:
            if m["as"] in ("value", "text") and m.get("to"):
                t = next((x["field"] for x in ans["columns"] if x["col"] == m["to"] and (sc["fields"].get(x["field"]) or {}).get("role") in ("entity", "anchor")), None)
                for x in ans["columns"]:
                    if x["col"] == c and AS.get((sc["fields"].get(x["field"]) or {}).get("role")) == m["as"]:
                        sc["fields"][x["field"]]["attach_to_field"] = t or ""

    def field_end(self, ans, c):
        return ANCHOR if c == "공정" else next((x["field"] for x in ans["columns"] if x["col"] == c and x["field"] not in COORD), None)

    def set_edge(self, ans, sc, a, rel, b, on):
        fa, fb = self.field_end(ans, a), self.field_end(ans, b)
        sc["edges"] = [e for e, t in zip(sc["edges"], self.edges(ans, sc)) if t != (a, rel, b)]
        if on and fa and fb:
            sc["edges"].append({"from": fa, "relation": rel, "to": fb})

    def apply_op(self, ans, sc, op):
        """고침 하나 — 맞지 않으면 `Bad`. 받은 것을 그 자리에서 고친다."""
        do, c, cols = op["do"], str(op.get("col") or "").upper().replace("열", "").strip(), self.s.cols
        if do == "rows":
            h, d = [int(x) for x in op["header"]], op["data"]
            new = {"header": {"from": h[0], "to": h[1], "quote": next((self.s.t(k, r) for r in range(h[0], h[1] + 1) for k in cols if 1 <= r <= self.s.R and self.s.t(k, r)), "")},
                   "data": {"start": int(d["start"]), "end": int(d["end"]), "skip": sorted({int(r) for r in d.get("skip") or [] if int(d["start"]) <= int(r) <= int(d["end"])}), "quote": ""}}
            if not self.BL.rows_ok({**ans, **new}, self.s):
                raise Bad(f"행의 차례가 맞지 않습니다. header가 위, 데이터가 아래에 있어야 하고 표는 1~{self.s.R}행입니다.")
            if not new["header"]["quote"]:
                raise Bad("그 행에는 적힌 글이 없어 header로 쓸 수 없습니다.")
            ans.update(new)
            return
        if do in ("edge_add", "edge_del"):
            a, b = ("공정" if x in ("공정", "@process_ref") else str(x).upper().replace("열", "").strip() for x in (op.get("col"), op.get("other")))
            t = (a, op.get("rel"), b)
            if do == "edge_del":
                if t not in self.edges(ans, sc):
                    raise Bad("그 관계는 지금 없습니다.")
            elif t not in self.links(ans, sc, a if a != "공정" else b):
                raise Bad(f"{a}에서 {b}로 {op.get('rel')} 관계는 이 층의 설정에서 허용하지 않습니다.")
            self.set_edge(ans, sc, *t, do == "edge_add")
            return
        if c not in cols:
            raise Bad(f"{c or '(빈 글)'}열은 이 표에 없습니다.")
        if do == "col":
            kind, name, to = op.get("as"), op.get("name") or "", str(op.get("to") or "").upper().replace("열", "").strip()
            old = self.meaning(ans, sc, c)
            keep = {k: old[0][k] for k in ("field", "optional") if old and old[0]["as"] != "coord" and old[0].get(k)}
            if kind == "coord":
                name = next((k for k, v in COORD.items() if name in (k, v)), "")
                if not name:
                    raise Bad("공정 위치 가운데 무엇인지 정해야 합니다.")
                ms = [{"as": kind, "name": name}]
            elif kind in ("kind", "point"):
                if name not in self.voc["카테고리"]:
                    raise Bad(f"'{name}'이라는 종류는 이 층의 설정에 없습니다. 고를 수 있는 종류: {', '.join(self.voc['카테고리'])}")
                ms = [{"as": kind, "name": name, **keep}]
            elif kind in ("value", "text"):
                if to == c or not self.cat(ans, sc, to):
                    raise Bad(f"{to or '(빈 글)'}열은 따로 세우는 대상이 아니라서 값을 붙일 수 없습니다. 먼저 그 열의 뜻을 정해 주세요.")
                ms = [{"as": kind, "to": to, "by_model": bool(op.get("by_model")), **keep}]
            elif kind == "meta":
                ms = [{"as": kind, **keep}]
            elif kind == "skip":
                ms = []
            else:
                raise Bad("이 열을 무엇으로 읽을지 정해야 합니다.")
            was = self.cat(ans, sc, c)
            self.put(ans, sc, c, ms, "사람이 정함")
            self.tie(ans, sc, c, ms)
            if ms and ms[0]["as"] in ("kind", "point"):
                self.wire(ans, sc, c, changed=was != ms[0]["name"])
            elif ms and ms[0].get("name") in ("process_ref", "process_group"):        # 공정 열이 생겼다 — 외톨이 대상 가운데 이을 길이 하나뿐인 것을 잇는다
                for k in cols:
                    if self.cat(ans, sc, k) and len(self.links(ans, sc, k)) == 1:
                        self.wire(ans, sc, k, changed=False)
            elif ms:                                                      # 대상이 아니게 됐으면 관계의 끝이 될 수 없다
                for f in [x["field"] for x in ans["columns"] if x["col"] == c]:
                    sc["edges"] = [e for e in sc["edges"] if f not in (e["from"], e["to"])]
            return
        fs = [x["field"] for x in ans["columns"] if x["col"] == c and x["field"]]
        if not fs:
            raise Bad(f"{c}열은 지금 읽지 않는 열입니다. 먼저 열의 뜻을 정해 주세요.")
        if do == "blank":
            m = op.get("meaning")
            if m not in self.T.table_read.MEANINGS:
                raise Bad(f"빈칸의 뜻은 {', '.join(self.T.table_read.MEANINGS)} 가운데 하나입니다.")
            ans["blank"] = [x for x in ans["blank"] if x["field"] not in fs] + [
                {"field": f, "meaning": m, "quote": "", "approve": SAID if m == self.T.table_read.CARRY else ""} for f in fs]
        elif do == "multi":
            ans["multi"] = [f for f in ans["multi"] if f not in fs] + (fs if op.get("on") else [])
        else:
            raise Bad("할 수 없는 고침입니다.")

    def wire(self, ans, sc, c, changed=True):
        """대상이 된 열의 관계 — 종류가 바뀌어 허용되지 않는 관계는 빼고, 하나도 없고 공정과 이을 길이 하나뿐이면 잇는다."""
        ok = set(self.links(ans, sc, c))
        if changed:
            sc["edges"] = [e for e, t in zip(sc["edges"], self.edges(ans, sc)) if c not in t or t in ok]
        near = [t for t in ok if "공정" in t]
        if not any(c in t for t in self.edges(ans, sc)) and len(near) == 1:
            self.set_edge(ans, sc, *near[0], True)

    # ---- 사람이 정한 것
    def snap(self, ans, sc):
        by = lambda f: self.col_of(ans, f)                                                   # noqa: E731
        un = {x["col"] for x in ans["unread"] if x["state"] == self.T.UNSURE}
        return {**{f"col:{c}": None if c in un else self.meaning(ans, sc, c) for c in self.s.cols},
                **{f"blank:{by(x['field'])}": x["meaning"] + ("" if x["meaning"] != self.T.table_read.CARRY or x.get("approve") else "?") for x in ans["blank"] if by(x["field"])},
                **{f"multi:{c}": any(x["col"] == c and x["field"] in ans["multi"] for x in ans["columns"]) for c in self.s.cols},
                **{f"edge:{a}|{r}|{b}": True for a, r, b in self.edges(ans, sc)},
                "rows": {"header": [ans["header"]["from"], ans["header"]["to"]], "data": {k: ans["data"][k] for k in ("start", "end", "skip")}}}

    def decide(self, dec, a, b):
        """고치기 전과 후에서 달라진 것을 사람이 정한 것으로 적는다."""
        for k in {**a, **b}:
            if a.get(k) == b.get(k):
                continue
            v = b.get(k, False) if k.startswith("edge:") else b.get(k)
            if v is None or (k.startswith("blank:") and str(v).endswith("?")):
                dec.pop(k, None)
            else:
                dec[k] = v

    def replay(self, ans, sc, dec):
        """다시 판정한 답 위에 사람이 정한 것을 덮어쓴다."""
        cs = {k[4:]: v for k, v in dec.items() if k.startswith("col:") and k[4:] in self.s.cols}
        for c, ms in cs.items():
            self.put(ans, sc, c, [{k: v for k, v in m.items() if k != "field" or not any(x["field"] == v and x["col"] != c for x in ans["columns"])} for m in ms], "사람이 정함")
        for c, ms in cs.items():
            self.tie(ans, sc, c, ms)
        for k, v in dec.items():
            try:
                if k.startswith("blank:"):
                    self.apply_op(ans, sc, {"do": "blank", "col": k[6:], "meaning": v})
                elif k.startswith("multi:"):
                    self.apply_op(ans, sc, {"do": "multi", "col": k[6:], "on": v})
                elif k.startswith("edge:"):
                    self.set_edge(ans, sc, *k[5:].split("|"), v)
            except Bad:                                                   # 그 열이 표에서 사라졌거나 읽지 않게 됐다
                continue
        for c in cs:
            if self.cat(ans, sc, c):
                self.wire(ans, sc, c, changed=False)

    # ---- 일
    def judge(self, dec):
        """① 행 찾기(사람이 정했으면 그대로) → ② 열 맞추기 → 사람이 정한 것 덮기 → 표의 모양."""
        fixed, r = None, dec.get("rows")
        if r:
            a = {"header": {}, "data": {}}
            self.apply_op(a, {}, {"do": "rows", **r})
            fixed = a
        ans, sc = self.T._round(self.d, None, fixed=fixed)[:2]
        if ans["more"] or not self.BL.rows_ok(ans, self.s) or not sc:
            raise Bad("header 행을 찾지 못했습니다. 원문에서 header 행 번호를 눌러 정해 주세요.")
        ans = {k: ans[k] for k in ("header", "data", *self.T.NONE)} | {"more": False, "said": [], "fix": []}
        ans["blank"] = [{**x, "approve": ""} for x in ans["blank"]]
        sc = {**sc, "edges": list(sc.get("edges") or [])}
        self.heads(ans)
        un = {x["col"] for x in ans["unread"] if x["state"] == self.T.UNSURE}
        self.raw = {c: {"ms": self.meaning(ans, sc, c), "state": "unsure" if c in un else "read" if any(x["col"] == c for x in ans["columns"]) else "skip"} for c in self.s.cols}
        self.raw_rows = [ans["header"]["from"], ans["header"]["to"], ans["data"]["start"], ans["data"]["end"]]
        self.replay(ans, sc, dec)
        return ans, sc, self.shape(ans)

    def shape(self, ans):
        from core.llm import gateway
        d, h = ans["data"], ans["header"]
        rows = [r for r in range(d["start"], d["end"] + 1) if r not in d["skip"] and self.s.filled(r)][:60]
        left = [r for r in range(h["to"] + 1, self.s.R + 1) if self.s.filled(r) and (r in d["skip"] or not d["start"] <= r <= d["end"])][:20]
        try:
            out = gateway.chat([{"role": "system", "content": SHAPE}, {"role": "user", "content": json.dumps({"header": [self.s.line(r) for r in range(h["from"], h["to"] + 1)], "데이터 행": [self.s.line(r) for r in rows],
                                                                                                                        "읽지 않는 행": [self.s.line(r) for r in left]}, ensure_ascii=False)}],
                               json_schema=SHAPE_SCHEMA, point="table_map")
        except Exception:                                                 # noqa: BLE001 — 참고일 뿐이라 판정을 멈추지 않는다
            return None
        return [n for n in out["notes"] if self.s.has(n["quote"], rows=rows + left)]        # 원문에 없는 근거는 버린다

    def check(self, ans, sc, dec):
        self.heads(ans)
        self.d.kept = {f: v for k, v in dec.items() if k.startswith("keep:") for f in [self.field_end(ans, k[5:])] if f}
        m, blocks = self.d.check(ans, sc)
        return m, blocks

    def say(self, ans, text):
        """엔진의 글 → 화면의 글: 필드 이름은 열의 이름으로, 괄호 속 내부 이름은 뺀다."""
        t = str(text)
        for f in sorted({x["field"] for x in ans["columns"] if x["field"]} | set(COORD), key=len, reverse=True):
            c = self.col_of(ans, f)
            if c and f in self.name(c) and self.name(c) in t:                # 이미 열의 이름으로 적혀 있다
                continue
            t = re.sub(rf"(?<![\w가-힣]){re.escape(f)}(?![\w])", f"{self.name(c)}" if c else COORD.get(f, f), t)
        t = re.sub(r"\s*\((?:optional 아님|[a-z_@ ·]+)\)", "", t)
        return t.replace("카테고리", "종류").replace("헤더", "header").replace("property에 붙", "그 대상에 붙")

    def state(self, ans, sc, dec, offer=True):
        T, tr = self.T, self.T.table_read
        m, blocks = self.check(ans, sc, dec)
        role = lambda f: (sc["fields"].get(f) or {}).get("role")          # noqa: E731
        loose = {f for f, sp in sc["fields"].items() if role(f) in ("attribute", "content") and role(sp.get("attach_to_field")) not in ("entity", "anchor")}
        mute = [b for b in blocks if b["code"] in LATER or b["code"] == "G4J" and b["field"] in loose]      # 붙을 곳을 잃은 값은 아래 `lost`로 한 번에 묻는다
        for b in mute:                                                    # 푸는 법을 재 보지 않는다(하나마다 표본을 다시 읽어 느리다)
            b["opts"] = []
        if offer:
            self.d.offer(ans, sc, blocks)
        blocks = [b for b in blocks if b not in mute]
        data = tr.rows(m, self.s.raw)
        bl = {x["field"]: x for x in ans["blank"]}
        left = {x["col"]: x for x in ans["unread"]}
        quote = {x["col"]: x["quote"] for x in ans["columns"] if x["quote"]}
        edges, cols, todo, none = self.edges(ans, sc), [], [], []
        for c in self.s.cols:
            ms, vals = self.meaning(ans, sc, c), [vs[c] for _r, vs in data]
            b = next((bl[x["field"]] for x in ms if x["field"] in bl), None)
            empty = [r for r, vs in data if not vs[c]]
            un = c in left and left[c]["state"] == T.UNSURE
            col = {"col": c, "head": self.s.heads.get(c) or "", "ms": ms, "state": "unsure" if un else "read" if ms else "skip", "why": left.get(c, {}).get("why", ""),
                   "quote": quote.get(c, ""), "ex": list(dict.fromkeys(str(v) for v in vals if v))[:3], "empty": len(empty), "lock": f"col:{c}" in dec,
                   "blank": {"m": b["meaning"], "ok": b["meaning"] != tr.CARRY or bool(b.get("approve")), "lock": f"blank:{c}" in dec} if b else None,
                   "multi": any(x["field"] in ans["multi"] for x in ms)}
            cols.append(col)
            if un and any(vals):
                todo.append({"kind": "unsure", "col": c, "text": left[c]["why"]})
            elif c in left and any(vals) and not col["lock"]:              # LLM이 뺀 열은 사람이 알고 있어야 한다
                todo.append({"kind": "drop", "col": c, "text": left[c]["why"]})
            elif un:
                none.append(c)
            if b and not col["blank"]["ok"] and empty:
                todo.append({"kind": "carry", "col": c, "rows": empty[:6], "n": len(empty)})
            tw = self.twins(ans, c)
            if self.cat(ans, sc, c) and tw[0] == c and not any(k in t for t in edges for k in tw):
                opts = self.links(ans, sc, c)
                todo.append({"kind": "loose", "col": c, "opts": [list(t) for t in opts]})
        for g in self.d.met(ans, sc):
            if self.BL.clash(g, self.d.kept) == "확인":
                todo.append({"kind": "clash", "col": self.col_of(ans, g["field"]), "n": g["split"], "text": self.say(ans, " / ".join(self.BL.cases(g, 1)))})
        out = [{"key": "|".join(map(str, b["key"])), "title": self.say(ans, b["title"]), "why": self.say(ans, b["why"]), "hit": [self.say(ans, h) for h in b["hit"]][:4],
                "col": self.col_of(ans, b["field"]) or next((x for x in [str(b["field"]).split(" ")[0]] if x in self.s.cols), None),
                "opts": [{"i": i, "label": self.say(ans, o["label"])} for i, o in enumerate(b["opts"]) if not o.get("no") and not o["patch"].get("out") and not o["patch"].get("drop")]} for b in blocks]
        read = {r for r, _v in data}
        lost = [x["col"] for x in cols if any(m["as"] in ("value", "text") and not self.cat(ans, sc, m["to"]) for m in x["ms"])]
        if lost:                                                          # 붙을 대상이 entity가 아니게 됐다 — 짐작으로 옮기지 않고 묻는다
            todo.append({"kind": "lost", "col": lost[0], "cols": lost, "opts": [k for k in self.s.cols if self.cat(ans, sc, k) and self.twins(ans, k)[0] == k]})
        if none:                                                          # 이 표본에 값이 없어 판단할 거리가 없는 열은 한 번에 묻는다
            todo.append({"kind": "empty", "col": none[0], "cols": none})
        d = ans["data"]
        unread = [r for r in range(ans["header"]["to"] + 1, self.s.R + 1) if r not in read and self.s.filled(r)]
        ask = [r for r in unread if r not in dec.get("leave", [])]
        if ask:                                                           # 글자가 있는데 읽지 않는 행은 조용히 버리지 않는다
            todo.insert(0, {"kind": "rows", "rows": ask[:200], "ex": [[r, self.s.line(r)[:120]] for r in ask[:4]]})
        over = sorted(r for r in read if r > d["end"])
        if over:                                                          # 엔진은 끝 행 아래도 데이터와 모양이 같으면 읽는다(문서마다 행 수가 달라서) — 정한 것과 다르니 묻는다
            todo.insert(0, {"kind": "over", "end": d["end"], "rows": over, "ex": [[r, self.s.line(r)[:120]] for r in over[:3]]})
        return {"v": STATE_V, "rows": {"header": [ans["header"]["from"], ans["header"]["to"]], "start": d["start"], "end": d["end"], "skip": d["skip"], "lock": "rows" in dec, "read": len(read),
                         "unread": unread[:200]},
                "proc": any(m["as"] == "coord" and m["name"] == "process_ref" for c in cols for m in c["ms"]),
                "cols": cols, "edges": [{"a": a, "rel": r, "b": b, "lock": f"edge:{a}|{r}|{b}" in dec} for a, r, b in edges], "blocks": out, "todo": todo,
                "choose": {"cats": self.voc["카테고리"], "coords": COORD, "blanks": list(tr.MEANINGS), "rels": self.rels, "process": self.process}}, blocks

    def edit(self, ans, sc, dec, ops):
        """고침 여럿을 차례로. `(답, 초안, 정한 것, header가 바뀌었나)`"""
        self.heads(ans)
        for op in ops:
            a = self.snap(ans, sc)
            if op["do"] == "ok":
                dec[f"col:{op['col']}"] = a[f"col:{op['col']}"] or []
                continue
            if op["do"] == "keep":
                g = next((g for g in self.d.met(ans, sc) or self.met(ans, sc) if self.col_of(ans, g["field"]) == op["col"]), None)
                if g:
                    dec[f"keep:{op['col']}"] = g["split"]
                continue
            if op["do"] == "leave":
                dec["leave"] = sorted({*dec.get("leave", []), *map(int, op["rows"])})
                continue
            if op["do"] == "opt":
                b = next((b for b in self.state(ans, sc, dec)[1] if "|".join(map(str, b["key"])) == op["key"]), None)
                if not b or not 0 <= int(op["i"]) < len(b["opts"]):
                    raise Bad("그사이 내용이 바뀌었습니다. 다시 골라 주세요.")
                p = b["opts"][int(op["i"])]["patch"]
                for f, n in (p.get("keep") or {}).items():
                    dec[f"keep:{self.col_of(ans, f)}"] = n
                ans, sc = self.BL.apply(ans, sc, p, True)
            else:
                self.apply_op(ans, sc, op)
            if op["do"] == "rows":                                        # 사람이 뺀 행은 다시 묻지 않는다
                live = lambda x: {r for r in range(x["start"], x["end"] + 1) if r not in x["skip"]}   # noqa: E731
                was, now = live(a["rows"]["data"]), live(ans["data"])
                dec["leave"] = sorted(({*dec.get("leave", [])} | was - now | {*ans["data"]["skip"]} - {*a["rows"]["data"]["skip"]}) - now)
            head = a["rows"]["header"] != [ans["header"]["from"], ans["header"]["to"]]
            self.decide(dec, a, self.snap(ans, sc))
            if op["do"] == "col":
                dec[f"col:{op['col'].upper()}"] = self.meaning(ans, sc, op["col"].upper())
            if head:                                                      # 열의 이름이 달라진다 — 다시 판정한다
                rest = ops[ops.index(op) + 1:]
                ans, sc, _n = self.judge(dec)
                return self.edit(ans, sc, dec, rest) if rest else (ans, sc, dec)
        return ans, sc, dec

    # ---- 결과와 확정
    def result(self, ans, sc, dec):
        """지금 고른 역할로 이 표본을 읽으면 생기는 노드, 관계, 값 — LLM 0, 쓰기 0. 행을 읽는 것과 이름의 범위는 엔진의 함수 그대로다.
        골격과 맞추지 않는다: 공정은 표에 적힌 이름으로 세운다."""
        from core.build import scope_path
        from core.build.build import entity_key
        from core.build.naming import name_parent
        from core.state.bootstrap import load_config
        from core.state.ids import norm
        from parser.normalizer import null_marker
        tr, cfg, fs = self.T.table_read, load_config(self.layer), sc["fields"]
        m, _b = self.check(ans, sc, dec)
        recs = [tr.seen(r) for r in tr.records(tr.MapAdapter(m), self.s.raw)]
        owners, nodes, edges, miss = scope_path.table_owners(sc, cfg), {}, {}, {}
        some = lambda v: [str(x).strip() for x in (v if isinstance(v, list) else [v]) if x not in (None, "") and not null_marker(x)]      # noqa: E731

        def lack(what, row, col=None):
            x = miss.setdefault(what, {"what": what, "rows": [], "cols": []})
            for k, v in (("rows", row), ("cols", col)):
                if v is not None and v not in x[k]:
                    x[k].append(v)

        def node(key, cat, name, row, **k):
            n = nodes.setdefault(key, {"id": len(nodes) + 1, "cat": cat, "name": name, "rows": [], "values": [], **k})
            if row not in n["rows"]:
                n["rows"].append(row)
            return n
        for r in recs:
            row = int(re.search(r"R(\d+)", r["source_locator"].split("!")[-1])[1])
            low = not some(r.get("process_ref"))
            place = next(iter(some(r.get("process_ref")) or some(r.get("process_group"))), None)
            got = {}
            if place:
                up = next(iter(some(r.get("process_group"))), "") if not low else ""
                got[ANCHOR] = [node((self.process, norm(place)), self.process, place, row, up=up, low=low)]
            else:
                lack("공정 이름이 없는 행입니다. 이 행의 대상은 공정에 이어지지 않습니다.", row)
            for f in scope_path.owner_first([f for f in fs if fs[f].get("role") in ("entity", "anchor")], owners):
                sp = fs[f]
                cat = sp.get("category") or sp.get("target_category")
                own = (got.get(owners.get(f)) or [{}])[0].get("full")
                for v in some(r.get(f)):
                    full, ok, _sc = entity_key(v, cat, cfg, parent_canonical=name_parent(cat, own, place, cfg))
                    got.setdefault(f, []).append(node((cat, norm(full), None if ok else row), cat, v, row, full=full, col=self.col_of(ans, f), point=sp["role"] == "anchor"))
            for f, sp in fs.items():
                if sp.get("role") not in ("attribute", "content") or not some(r.get(f)):
                    continue
                c, to = self.col_of(ans, f), sp.get("attach_to_field")
                if not c:
                    continue
                if (fs.get(to) or {}).get("role") not in ("entity", "anchor"):
                    lack("붙을 entity가 정해지지 않은 열입니다. 이 열의 값은 결과에 없습니다.", row, c)
                    continue
                if not got.get(to):
                    lack("값은 있는데 붙을 이름이 비어 있는 행입니다. 이 값은 결과에 없습니다.", row, c)
                    continue
                on = {**(r.get("context") if isinstance(r.get("context"), dict) else {})} if sp.get("contextual") else {}
                on.update({"극성": r["electrode_type"]} if sp["role"] == "attribute" and r.get("electrode_type") else {})
                on = ", ".join(f"{k} {v}" for k, v in on.items())
                for n in got[to]:
                    v = r[f] if isinstance(r[f], str) else ", ".join(some(r[f]))
                    x = next((x for x in n["values"] if (x["col"], x["v"], x["on"]) == (c, v, on)), None)
                    if not x:
                        n["values"].append(x := {"col": c, "name": self.name(c), "as": sp["role"], "v": v, "on": on, "rows": []})
                    x["rows"].append(row)
            for e in sc["edges"]:
                a, b = got.get(ANCHOR if str(e["from"]) in (ANCHOR, "@process_group") else e["from"]), got.get(ANCHOR if str(e["to"]) in (ANCHOR, "@process_group") else e["to"])
                for x in a or []:
                    for y in b or []:
                        rows = edges.setdefault((x["id"], e["relation"], y["id"]), [])
                        rows += [row] * (row not in rows)
        for n in nodes.values():
            seen = {}
            for x in n["values"]:
                if x["as"] == "attribute":
                    seen.setdefault((x["col"], x["on"]), []).append(x)
            for (c, _on), xs in seen.items():
                for x in xs if len(xs) > 1 else ():
                    x["clash"] = True
                    for r in x["rows"]:
                        lack("같은 이름에 서로 다른 값이 적혀 있습니다. 문서를 넣으면 하나만 들어가고 나머지는 사람에게 묻습니다.", r, c)
        un = [x["col"] for x in ans["unread"] if x["state"] == self.T.UNSURE and any(vs[x["col"]] for _r, vs in tr.rows(m, self.s.raw))]
        for c in un:
            lack("역할이 미정인 열입니다. 이 열의 값은 결과에 없습니다.", None, c)
        tied = {i for a, _r, b in edges for i in (a, b)}
        for n in nodes.values():
            n["alone"] = n["cat"] != self.process and n["id"] not in tied
            n.pop("full", None)
        return {"rows": len(recs), "nodes": list(nodes.values()), "edges": [{"a": a, "rel": r, "b": b, "rows": rows} for (a, r, b), rows in edges.items()], "miss": list(miss.values()), "process": self.process}

    def confirm(self, ans, sc, dec, was=None):
        """이 읽는 방법을 엔진의 등록부에 올린다 — 문서 인입이 이것을 쓴다. 같은 이름의 다른 양식은 덮지 않는다."""
        from core.state import registry
        st, _b = self.state(ans, sc, dec, offer=False)
        off = [c for t in st["todo"] if t["kind"] in ("lost", "empty", "unsure", "drop") for c in t.get("cols") or [t["col"]]]
        rows = [r for t in st["todo"] if t["kind"] == "rows" for r in st["rows"]["unread"]]
        ops = [{"do": "col", "col": c, "as": "skip"} for c in dict.fromkeys(off)] + ([{"do": "leave", "rows": rows}] if rows else [])
        if ops and not st["blocks"]:                                      # 정하지 않은 것은 화면이 미리 알린 대로 처리한다: 읽지 않는다
            ans, sc, dec = self.edit(ans, sc, dec, ops)
            st, _b = self.state(ans, sc, dec, offer=False)
        if st["blocks"]:                                                  # 이대로는 표를 읽을 수 없는 것만 막는다
            raise Bad("이대로는 표를 바르게 읽을 수 없어 확정할 수 없습니다. " + " / ".join(b["title"] for b in st["blocks"][:3]))
        maps = self.T._maps_of(self.dt)
        same = next((n for n, _p, m in maps if self.T._same(m, self.s)), None)
        if self.dt.casefold() in TAKEN or registry.lookup(self.dt) and self.dt != was and (len(maps) != 1 or not same):
            raise Bad("같은 이름으로 등록한 다른 양식이 있습니다. 「문서 종류」의 이름을 다르게 정해 주세요.")
        if was and was != self.dt:                                        # 이름을 바꿔 다시 확정했다 — 앞 이름으로는 남기지 않는다
            self.unconfirm(was)
        self.d.name = maps[0][2]["name"] if maps else self.T.new_name(self.dt, self.file, [])
        m, _b = self.check(ans, sc, dec)
        self.T.confirm(self.dt, self.layer, m, sc, "화면에서 확정", self.file, slots=[n for n, _p, _m in maps])
        e = registry.lookup(self.dt)
        if not e or not registry.schema_of(self.dt) or not self.T._maps_of(self.dt):          # 「등재」 글이 아니라 파일로 확인한다
            raise Bad("확정한 내용이 저장되지 않았습니다. 담당 개발자에게 전해 주세요.")
        return {"dt": self.dt, "draft": {"ans": ans, "sc": sc}, "dec": dec, "state": st}

    @staticmethod
    def unconfirm(dt):
        from core.state import registry
        if registry.ingested_docs(dt):
            raise Bad("이 양식으로 넣은 문서가 있어 확정을 취소할 수 없습니다.")
        for _n, p, _m in __import__("cli.register.table", fromlist=["table"])._maps_of(dt):
            p.unlink()
        registry.unregister(dt)
        return {"dt": None}

    def met(self, ans, sc):
        self.check(ans, sc, {})
        return self.d.met(ans, sc)

    # ---- 말
    def talk(self, ans, sc, dec, text, pick, past):
        from core.llm import gateway
        st, _b = self.state(ans, sc, dec, offer=False)
        d, h = ans["data"], ans["header"]
        live = [r for r in range(1, self.s.R + 1) if self.s.filled(r)]
        see = [r for r in live if r <= h["to"]] + [r for r in live if r > h["to"]][:60]
        data = {"원문": [self.s.line(r) for r in see], "끝 행들": [self.s.line(r) for r in live[-5:] if r not in see],
                "지금 판정": {"header": st["rows"]["header"], "데이터": {k: d[k] for k in ("start", "end", "skip")},
                          "열": [{"열": c["col"], "이름": c["head"], "뜻": [{k: v for k, v in m.items() if k not in ("field", "optional")} for m in c["ms"]] or ("모르겠음" if c["state"] == "unsure" else "읽지 않음"),
                                 "까닭": c["why"], "빈칸": (c["blank"] or {}).get("m"), "빈칸 수": c["empty"], "여러 값": c["multi"], "사람이 정함": c["lock"]} for c in st["cols"]],
                          "관계": [[e["a"], e["rel"], e["b"]] for e in st["edges"]]},
                "막힌 것": [b["title"] for b in st["blocks"]],
                "고를 수 있는 것": {"공정 위치": COORD, "종류": self.voc["카테고리"], "허용 관계": [[p["src"], p["rel"], p["dst"]] for p in self.voc["관계 패턴"]], "빈칸의 뜻": st["choose"]["blanks"]},
                "짚은 곳": pick or "없음", "사용자의 말": text}
        msgs = [{"role": "system", "content": TALK}, *past, {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]
        had, why, told = {b["key"] for b in st["blocks"]}, None, False
        for turn in range(3):
            out = gateway.chat(msgs, json_schema=TALK_SCHEMA, point="table_map")
            if not out["edits"]:
                return {"answer": out["answer"], "ops": []}
            try:
                ops = [self.op_of(e) for e in out["edits"]]
                head = next((o for o in ops if o["do"] == "rows" and list(o["header"]) != st["rows"]["header"]), None)
                a2, s2, d2 = copy.deepcopy(ans), copy.deepcopy(sc), dict(dec)
                if head:                                                  # header가 바뀌면 받아들인 뒤에 다시 판정한다 — 여기서는 되는지만 본다
                    self.apply_op(a2, s2, head)
                    return {"answer": out["answer"], "ops": [head] + [o for o in ops if o is not head and o["do"] == "col"], "head": True}
                a2, s2, d2 = self.edit(a2, s2, d2, ops)
                new, _b = self.state(a2, s2, d2, offer=False)
                bad = [b for b in new["blocks"] if b["key"] not in had]
                if self.snap(ans, sc) == self.snap(a2, s2):
                    raise Bad("이 고침으로는 달라지는 것이 없다")
                if bad and not told and turn < 2:                         # 한 번만 다시 생각하게 한다. 그래도 같으면 사람의 말대로 안을 낸다
                    told = True
                    msgs += [{"role": "assistant", "content": json.dumps(out, ensure_ascii=False)},
                             {"role": "user", "content": "이렇게 고치면 새로 정할 것이 생긴다: " + " / ".join(b["title"] for b in bad) +
                              "\n사용자의 말대로 하면서 피할 길이 있으면 고쳐서 답하라. 없으면 같은 edits를 그대로 두고, answer에 고친 뒤 무엇을 더 정해야 하는지 적어라. 사용자가 하라고 한 일을 거절하지 않는다."}]
                    continue
                return {"answer": out["answer"], "ops": ops, "after": new}
            except Bad as e:
                why = str(e)
                msgs += [{"role": "assistant", "content": json.dumps(out, ensure_ascii=False)},
                         {"role": "user", "content": f"이 고침은 쓸 수 없다: {why}\n같은 말에 대해 고쳐서 다시 답하라. 할 수 없는 일이면 edits를 비우고 까닭을 답하라."}]
        return {"answer": f"말씀하신 대로 고칠 안을 만들지 못했습니다. {why}", "ops": [], "bad": True}

    @staticmethod
    def op_of(e):
        if e["do"] == "rows":
            return {"do": "rows", "header": [e["header_from"], e["header_to"]], "data": {"start": e["start"], "end": e["end"], "skip": e["skip"]}}
        return {k: e[k] for k in ("do", "col", "as", "name", "to", "by_model", "meaning", "on", "rel", "other")}


# ---------------------------------------------------------------- 시트와 제안
def sheets(job):
    from cli.sheet_gate import rows_of, suggest_read
    rows = suggest_read(job["file"], rows_of(job["file"]), None)
    live = [r for r in rows if r.get("values") and r.get("state", "visible") == "visible"]
    best = next((r["name"] for r in live if r["suggest"] == "read"), None) or max(live, key=lambda r: r["values"], default={}).get("name")
    return [{"name": r["name"], "cells": r.get("values") or 0, "hidden": r.get("state", "visible") != "visible", "main": r["name"] == best} for r in rows]


def pages(job):
    from cli.register.samples import Sheet
    from parser.reader import read
    raw = read(job["file"])
    return {x["name"]: Sheet({**raw, "sheets": [x]}) for x in raw["sheets"] if "state" not in x}


PRE_SCHEMA = _obj(answer=S, sheet=S, layer=S, kind=S, header_from=I, header_to=I)
PRE = """너는 표 양식을 등록하는 화면을 돕는다. 사용자는 코드를 모르는 실무자다. 아직 판정하기 전이라 사용자는 읽을 시트, 정보층, 문서 종류를 고르고 있다. header 행도 미리 정해 둘 수 있다.
입력은 시트마다의 원문, 정보층마다 다루는 종류와 정의, 지금 고른 것, 사용자가 짚은 곳, 사용자의 말이다.

- 묻는 말이면 원문과 정의를 근거로 답하고 나머지 칸은 빈 글과 0으로 둔다.
- 무엇으로 하자는 말이거나 골라 달라는 말이면 그 칸만 채운다. sheet와 layer는 입력에 있는 이름만 쓴다. header_from과 header_to는 행 번호다. 바꾸지 않는 칸은 비운다.
- 열의 뜻을 정하는 일은 「판정 시작」을 누른 뒤에 한다. 그런 말이면 그렇게 알려 준다.
- answer는 쉬운 한국어 존댓말로 짧게 쓴다. 채운 칸은 사용자가 눌러야 들어가므로 바꿨다고 하지 말고 안이라고 말한다."""


def pretalk(job):
    from core import paths
    from core.llm import gateway
    from core.state import catalog
    from core.state.config_grammar import read_json
    all_ = pages(job)
    lay = {x: catalog.asked(read_json(paths.layers(x, "config.json"))) for x in job["layers"]}
    data = {"시트들": [{"시트": n, "행": [s.line(r) for r in range(1, s.R + 1) if s.filled(r)][:40 if n == job["now"].get("sheet") else 12]} for n, s in all_.items()],
            "정보층": lay, "지금 고른 것": job["now"], "짚은 곳": job.get("pick") or "없음", "사용자의 말": job["text"]}
    out = gateway.chat([{"role": "system", "content": PRE}, *(job.get("past") or []), {"role": "user", "content": json.dumps(data, ensure_ascii=False)}], json_schema=PRE_SCHEMA, point="sheet_role")
    put = {k: out[k] for k, ok in (("sheet", out["sheet"] in all_), ("layer", out["layer"] in lay), ("kind", bool(out["kind"].strip()))) if ok and out[k] != job["now"].get(k)}
    s = all_.get(put.get("sheet") or job["now"].get("sheet"))
    a, z = out["header_from"], out["header_to"] or out["header_from"]
    if s and 1 <= a <= z < s.R:
        put["rows"] = {"header": [a, z], "data": {"start": z + 1, "end": s.R, "skip": []}}
    return {"answer": out["answer"], "put": put}


def guess(job):
    from core import paths
    from core.llm import gateway
    from core.state import catalog
    from core.state.config_grammar import read_json
    all_ = pages(job)
    page = [{"시트": n, "행": [s.line(r) for r in range(1, s.R + 1) if s.filled(r)][:20]} for n, s in all_.items()]
    lay = {x: catalog.asked(read_json(paths.layers(x, "config.json"))) for x in job["layers"]}
    out = gateway.chat([{"role": "system", "content": GUESS}, {"role": "user", "content": json.dumps({"시트들": page, "정보층": lay}, ensure_ascii=False)}],
                       json_schema=GUESS_SCHEMA, point="sheet_role")
    home = {c: x for x in lay for c in read_json(paths.layers(x, "config.json")).get("categories") or {}}
    if out["layer"]["value"] not in lay:                                  # 층 대신 그 안의 종류를 답하기도 한다
        out["layer"]["value"] = home.get(out["layer"]["value"], "")
    ok = {"sheet": lambda v: v in all_, "layer": lambda v: v in lay, "kind": bool}
    for k, x in out.items():
        said = k == "sheet" or any(x["quote"].strip() and (x["quote"].strip() in n or s.has(x["quote"])) for n, s in all_.items())
        if not ok[k](x["value"]) or not said:                             # 목록 밖이거나 근거가 원문에 없으면 제안하지 않는다
            x["value"] = ""
    return out


def run(job):
    act = job["act"]
    if act == "sheets":
        return {"sheets": sheets(job)}
    if act == "guess":
        return {"guess": guess(job)}
    if act == "pretalk":
        return {"talk": pretalk(job)}
    w = Work(job)
    dec = dict(job.get("dec") or {})
    notes = job.get("notes")
    if act == "judge":
        ans, sc, notes = w.judge(dec)
    else:
        ans, sc = copy.deepcopy(job["draft"]["ans"]), copy.deepcopy(job["draft"]["sc"])
        if sc.get("doc_type"):                                            # 판정한 뒤에 문서 종류의 이름을 바꿨을 수 있다
            sc["doc_type"] = w.dt
        w.heads(ans)
        if act == "talk":
            return {"talk": w.talk(ans, sc, dec, job["text"], job.get("pick"), job.get("past") or [])}
        if act == "result":
            return {"result": w.result(ans, sc, dec)}
        if act == "confirm":
            return w.confirm(ans, sc, dec, job.get("was"))
        if act == "unconfirm":
            return w.unconfirm(job["was"])
        ans, sc, dec = w.edit(ans, sc, dec, job["ops"])
    return {"draft": {"ans": ans, "sc": sc}, "dec": dec, "notes": notes, "state": w.state(ans, sc, dec)[0], "raw": getattr(w, "raw", None), "raw_rows": getattr(w, "raw_rows", None)}


def main():
    for f in (sys.stdin, sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    job = json.loads(sys.stdin.read())
    if job.get("log"):
        record(job["log"])
    try:
        out = {"ok": True, **run(job)}
    except Bad as e:
        out = {"ok": False, "why": str(e)}
    print("\n" + json.dumps(out, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
