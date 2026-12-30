# -*- coding: utf-8 -*-
"""양식 등록의 변형 모드 — 이미 등록한 문서 종류의 스키마를 그대로 두고, 이 문서에서 역할마다 맞는 열을 찾는다.

열 이름이 아니라 역할로 맞춘다: LLM은 등록한 양식들의 열 이름과 값 예를 단서로 받고, 사람이 역할마다 열을 고친다.
스키마는 바꾸지 않는다. 스키마에 없는 새 열은 읽지 않고 알리기만 한다. 사람이 정한 것은 `dec`에 「role:<필드>」 → 열 목록으로 남는다(빈 목록은 「이 문서에는 없음」).
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import llm
from register_work import AS, COORD, I, S, TAKEN, Bad, Work, _obj, unreadable

VAR_SCHEMA = _obj(answer=S, edits={"type": "array", "items": _obj(role=S, cols={"type": "array", "items": S})})
ASK = ("carry", "rows", "over", "clash", "shape")                  # 변형에서도 사람에게 묻는 것. 나머지는 역할을 기준으로 다시 만든다


class Variant(Work):
    def __init__(self, job):
        from core.state import registry
        from parser.namefold import key
        e, sc = registry.lookup(job["base"]), registry.schema_of(job["base"])
        if not e or not sc or job["base"].casefold() in TAKEN:
            raise Bad("고른 양식이 지금은 등록되어 있지 않습니다. 다른 양식을 골라 주세요.")
        super().__init__({**job, "layer": e.get("layer") or job["layer"], "kind": job["base"]})
        T = self.T
        self.dt, self.schema, self.key = job["base"], sc, key
        self.maps = T._maps_of(self.dt)
        self.own = self.own_slot(self.maps)
        self.rest = [m for n, _p, m in self.maps if n != self.own]
        name = next((m["name"] for n, _p, m in self.maps if n == self.own), None) or T.new_name(self.dt, self.file, [])
        self.clue = T.clues(self.dt, sc)
        self.d = T.Desk(self.dt, self.layer, self.s, Path(self.file), [], sc, False, False, None, name, self.rest, self.clue, [self.own] if self.own else [])
        self.d.words = ["화면에서 확인"]
        self.was = {f: x["기존 헤더"] for f, x in self.clue.items() if x["기존 헤더"]}      # 역할 → 등록한 양식에서 읽던 열의 이름
        self.known = {key(x) for m in self.rest for x in m["header_labels"]}               # 등록한 양식에 있던 열 이름

    def fresh(self, ans, _sc):
        """스키마는 늘 등록된 것이다. 그사이 스키마에서 빠진 역할은 비운다."""
        ok = {*self.schema["fields"], *COORD}
        gone = {x["col"] for x in ans["columns"] if x["field"] not in ok}
        ans["columns"] = [x for x in ans["columns"] if x["field"] in ok]
        live = {x["field"] for x in ans["columns"]}                       # 열을 못 찾은 역할에 LLM이 빈칸의 뜻만 적어 두기도 한다
        ans["blank"], ans["multi"] = [x for x in ans["blank"] if x["field"] in live], [f for f in ans["multi"] if f in live]
        ans["unread"] += [{"col": c, "state": self.T.UNSURE, "why": "맞는 역할이 없습니다."} for c in gone if not any(x["col"] == c for x in ans["columns"])]
        return ans, copy.deepcopy({**self.schema, "edges": list(self.schema.get("edges") or [])})

    # ---- 역할
    def label(self, f):
        return (self.was.get(f) or [COORD.get(f) or f])[0].replace("\n", " ")

    def roles(self, ans, dec):
        fs, at = self.schema["fields"], {}
        for x in ans["columns"]:
            at.setdefault(x["field"], []).append(x["col"])
        used = [f for f in COORD if f in self.was or f in at]
        first = "process_ref" if "process_ref" in self.was else "process_group"
        out = []
        for f in [*used, *fs]:
            sp = fs.get(f) or {}
            as_ = "coord" if f in COORD else AS.get(sp.get("role"), "meta")
            to = sp.get("attach_to_field")
            out.append({"field": f, "as": as_, "name": f if as_ == "coord" else sp.get("category") or sp.get("target_category") or "", "label": self.label(f),
                        "to": self.label(to) if to else "", "req": f == first and f in self.was if as_ == "coord" else not sp.get("optional") and as_ != "meta",
                        "was": self.was.get(f) or [], "ex": (self.clue.get(f) or {}).get("기존 값 예") or [],
                        "cols": [c for c in self.s.cols if c in at.get(f, [])], "lock": f"role:{f}" in dec})
        return out

    def set_role(self, ans, f, cols):
        T = self.T
        if f not in self.schema["fields"] and f not in COORD:
            raise Bad("이 문서 종류에 없는 역할입니다.")
        cols = list(dict.fromkeys(str(c).upper().replace("열", "").strip() for c in cols))
        for c in cols:
            if c not in self.s.cols:
                raise Bad(f"{c}열은 이 표에 없습니다.")
        was = [x["col"] for x in ans["columns"] if x["field"] == f]
        ans["columns"] = [x for x in ans["columns"] if (x["field"] == f and x["col"] in cols) or (x["field"] != f and (x["col"] not in cols or x["col"] in was))]
        ans["columns"] += [{"col": c, "field": f, "quote": ""} for c in cols if c not in was]
        on, left = {x["col"] for x in ans["columns"]}, {x["col"] for x in ans["unread"]}
        ans["unread"] = [x for x in ans["unread"] if x["col"] not in on] + [{"col": c, "state": T.SKIP, "why": "사람이 정함"} for c in self.s.cols if c not in on and c not in left]
        live = {x["field"] for x in ans["columns"]}
        ans["blank"], ans["multi"] = [x for x in ans["blank"] if x["field"] in live], [x for x in ans["multi"] if x in live]
        if f == "context" and cols and not ans["context_key"]:
            ans["context_key"] = self.name(cols[0])

    def apply_op(self, ans, sc, op):
        if op["do"] == "role":
            return self.set_role(ans, op["field"], op["cols"])
        if op["do"] in ("col", "edge_add", "edge_del", "opt"):
            raise Bad("변형에서는 역할과 관계를 바꿀 수 없습니다. 바꾸려면 「등록 방법」에서 새 양식을 골라 주세요.")
        return super().apply_op(ans, sc, op)

    def edit(self, ans, sc, dec, ops):
        for o in ops:                                                     # header가 바뀌어 다시 판정하더라도 남도록 먼저 적는다
            if o["do"] == "role":
                cs = [str(c).upper().replace("열", "").strip() for c in o["cols"]]
                for k in [k for k in dec if k.startswith("role:")]:       # 한 열을 다른 역할로 옮겼으면 앞에 정한 것에서 뺀다
                    if k != f"role:{o['field']}" and set(dec[k]) & set(cs):
                        dec[k] = [c for c in dec[k] if c not in cs]
                dec[f"role:{o['field']}"] = cs
        return super().edit(ans, sc, dec, ops)

    def replay(self, ans, sc, dec):
        for k, v in dec.items():
            try:
                if k.startswith("role:"):
                    self.set_role(ans, k[5:], [c for c in v if c in self.s.cols])
            except Bad:
                continue
        for k, v in dec.items():
            try:
                if k.startswith("blank:"):
                    super().apply_op(ans, sc, {"do": "blank", "col": k[6:], "meaning": v})
                elif k.startswith("multi:"):
                    super().apply_op(ans, sc, {"do": "multi", "col": k[6:], "on": v})
            except Bad:
                continue

    # ---- 보이는 것
    def state(self, ans, sc, dec, offer=True):
        st, blocks = super().state(ans, sc, dec, offer=False)
        rs, held = self.roles(ans, dec), {c for k, v in dec.items() if k.startswith("role:") for c in v}
        new = []
        for c in st["cols"]:
            c["lock"] = c["col"] in held
            if not c["ms"] and c["ex"] and (c["state"] == "unsure" or self.key(c["head"]) not in self.known):
                new.append({"col": c["col"], "head": c["head"], "ex": c["ex"]})
        todo = [t for t in st["todo"] if t["kind"] in ASK]
        miss = [r for r in rs if not r["cols"]]
        todo += [{"kind": "role", "field": r["field"]} for r in miss if not r["req"] and not r["lock"] and r["as"] != "meta"]
        need = [{"key": f"role|{r['field']}", "field": r["field"], "col": None, "title": f"꼭 있어야 하는 「{r['label']}」 역할의 열이 없습니다.", "why": "이 역할이 없으면 이 문서 종류로 읽을 수 없습니다. 맞는 열이 없다면 다른 양식을 고르거나 새 양식으로 등록해 주세요.",
                 "hit": [], "opts": []} for r in miss if r["req"]]
        if need:                                                          # 같은 까닭으로 엔진이 막은 것은 겹쳐 보이지 않게 한다
            blocks, st["blocks"] = [], []
        return {**st, "roles": rs, "new": new, "todo": todo, "blocks": need + st["blocks"]}, blocks

    # ---- 등록
    def confirm(self, ans, sc, dec, was=None):
        from core.state import registry
        st, _b = self.state(ans, sc, dec)
        unreadable(st)
        rows = [r for t in st["todo"] if t["kind"] == "rows" for r in st["rows"]["unread"]]
        ops = [{"do": "role", "field": t["field"], "cols": []} for t in st["todo"] if t["kind"] == "role"] + ([{"do": "leave", "rows": rows}] if rows else [])
        if ops and not st["blocks"]:
            ans, sc, dec = self.edit(ans, sc, dec, ops)
            st, _b = self.state(ans, sc, dec)
        if st["blocks"]:
            raise Bad("이대로는 등록할 수 없습니다. " + " / ".join(b["title"] for b in st["blocks"][:3]))
        same = next((m for n, _p, m in self.maps if n != self.own and self.T._same(m, self.s)), None)
        if same:
            raise Bad(f"header가 똑같은 양식이 이미 등록되어 있습니다(표본 {Path(same.get('sample') or same['name']).name}). 그 양식으로 바로 넣을 수 있습니다.")
        m, _b = self.check(ans, sc, dec)
        self.T.confirm(self.dt, self.layer, m, None, "화면에서 확정", self.file)                # 스키마는 넘기지 않는다 — 등록된 것 그대로다
        self.maps = self.T._maps_of(self.dt)
        slot = self.own_slot(self.maps)
        if not slot or slot == registry.BASE_VARIANT:
            raise Bad("등록한 내용이 저장되지 않았습니다. 담당 개발자에게 전해 주세요.")
        return {"dt": f"{self.dt}@{slot}", "draft": {"ans": ans, "sc": sc}, "dec": dec, "state": st}

    def unconfirm(self, was):
        from core.state import registry, store
        dt, _, slot = was.partition("@")
        p = next((p for n, p, _m in self.maps if n == slot), None)
        if not p:
            return {"dt": None}
        if any((v or {}).get("doc_type") == dt and ((v or {}).get("routing") or {}).get("variant") == slot for v in store.read(store.DOC_REGISTRY, {}).values()):
            raise Bad("이 양식으로 넣은 문서가 있어 등록을 취소할 수 없습니다.")
        registry.drop_variant(dt, slot)
        p.unlink()
        return {"dt": None}

    # ---- 말
    def talk(self, ans, sc, dec, text, pick, past):
        from core.llm import gateway
        st, _b = self.state(ans, sc, dec)
        live = [r for r in range(1, self.s.R + 1) if self.s.filled(r)]
        h = ans["header"]["to"]
        names = {}
        for r in st["roles"]:                                             # 이름이 같은 역할은 번호로 가른다
            n, i = r["label"], 2
            while n in names:
                n, i = f"{r['label']} ({i})", i + 1
            names[n] = r
        data = {"원문": [self.s.line(r) for r in [x for x in live if x <= h] + [x for x in live if x > h][:self.set["talk_rows"]]],
                "역할": [{"역할": n, "붙는 곳": r["to"], "등록한 양식의 열": r["was"], "등록한 양식의 값 예": r["ex"], "이 문서의 열": r["cols"], "꼭 필요": r["req"], "사람이 정함": r["lock"]} for n, r in names.items()],
                "이 문서의 열": [{"열": c["col"], "이름": c["head"], "값 예": c["ex"]} for c in st["cols"]], "짚은 곳": pick or "없음", "사용자의 말": text}
        msgs, why = [{"role": "system", "content": llm.text("screen_variant")}, *past, {"role": "user", "content": json.dumps(data, ensure_ascii=False)}], ""
        for _turn in range(2):
            out = gateway.chat(msgs, json_schema=VAR_SCHEMA, point="table_map")
            if not out["edits"]:
                return {"answer": out["answer"], "ops": []}
            try:
                bad = [e["role"] for e in out["edits"] if e["role"] not in names]
                if bad:
                    raise Bad(f"「{bad[0]}」은(는) 이 문서 종류에 없는 역할이다")
                ops = [{"do": "role", "field": names[e["role"]]["field"], "cols": e["cols"]} for e in out["edits"]]
                a, s, d = self.edit(copy.deepcopy(ans), copy.deepcopy(sc), copy.deepcopy(dec), ops)
                return {"answer": out["answer"], "ops": ops, "after": self.state(a, s, d)[0]}
            except Bad as e:
                why = str(e)
                msgs += [{"role": "assistant", "content": json.dumps(out, ensure_ascii=False)}, {"role": "user", "content": f"이 고침은 쓸 수 없다: {why}\n고쳐서 다시 답하라. 할 수 없으면 edits를 비우고 까닭을 답하라."}]
        return {"answer": f"말씀하신 대로 고칠 안을 만들지 못했습니다. {why}", "ops": [], "bad": True}
