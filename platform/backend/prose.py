# -*- coding: utf-8 -*-
"""산문(엑셀 글)의 인입 — 시트의 역할, 시트마다의 목차, 사람이 고친 것. 읽기와 자르기는 일꾼(`prose_work.py`)에 시킨다.

문서마다의 것은 문서 인입과 같은 파일(`<프로젝트>/ingest/<문서>.json`)의 `prose`에 둔다:
`{sheets: [{name, role, sure, why}], read: {시트: {lines, why, more, tree, pieces, look, cuts, changed, undo: [목차], ok}}, got, mine}`.
사람이 「이 목차로 정하기」를 누른 시트(`ok`)는 잠긴다. `got`은 뽑은 것(`prose_extract.py`의 답)이고, 사람이 고친 것은 `mine`에 따로 두어 다시 뽑아도 남는다. 엔진의 확정 기록에는 여기서 적지 않는다(표의 이름과 같이 「넣기」를 누를 때 적는다).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import llm
from project import Refused

WORK, PICK = Path(__file__).with_name("prose_work.py"), Path(__file__).with_name("prose_extract.py")
ROLES = ("read", "ref", "skip")
KEEP = ("tree", "pieces", "look", "cuts", "more", "changed")
SAY = {"node": "노드", "group": "묶음", "text": "설명 글"}
DOS = ["head", "body", "up", "role", "name", "top", "skip", "unskip", "cut", "uncut", "level", "cutlevel", "span", "unspan", "join", "split"]


def _o(**p):
    return {"type": "object", "additionalProperties": False, "required": list(p), "properties": p}


_S, _N = {"type": "string"}, {"type": ["integer", "null"]}
TALK = _o(answer=_S, ops={"type": "array", "items": _o(do={"type": "string", "enum": DOS}, row=_N, to=_N, up=_N, level=_N, role={"type": ["string", "null"], "enum": ["node", "group", "text", None]}, name={"type": ["string", "null"]}, why=_S)})


class Prose:
    def __init__(self, ingest):
        self.I = ingest

    def _work(self, act, name, tool=WORK, **kw):
        return self.I.work(act, name, tool=tool, log="prose.jsonl", **kw)

    def _doc(self, name):
        d = self.I.load(name)
        if not d.get("prose"):
            raise Refused("아직 산문으로 읽지 않은 문서입니다.")
        return d

    def _sheet(self, d, sheet, edit=False):
        s = d["prose"]["read"].get(sheet)
        if not s:
            raise Refused("아직 목차를 읽지 않은 시트입니다.")
        if edit and s.get("ok"):
            raise Refused("정한 목차입니다. 고치려면 먼저 「다시 고치기」를 눌러 주세요.")
        return s

    def _llm(self):
        if not llm.ready(self.I.P.live):
            raise Refused("목차를 읽으려면 LLM이 필요한데 연결되지 않았습니다.")

    # ------------------------------------------------------------ 읽기
    def start(self, name):
        """이 문서를 산문으로 읽는다 — 시트의 역할부터."""
        self._llm()
        if self.I.load(name).get("put"):
            raise Refused("이미 표로 그래프에 넣은 문서입니다.")
        got = self._work("sheets", name)["sheets"]
        with self.I.lock:
            d = self.I.load(name)
            d.update(prose={"sheets": got, "read": {}}, chat=[])
            self.I.save(name, d)

    def stop(self, name):
        """산문으로 읽던 것을 그만둔다 — 표로 등록할 수 있는 처음으로."""
        with self.I.lock:
            d = self._doc(name)
            if any(s.get("ok") for s in d["prose"]["read"].values()):
                raise Refused("정한 목차가 있습니다. 먼저 「다시 고치기」를 눌러 풀어 주세요.")
            d.update(prose=None, read=None, chat=[])
            self.I.save(name, d)

    def role(self, name, sheet, role):
        with self.I.lock:
            d = self._doc(name)
            s = next((s for s in d["prose"]["sheets"] if s["name"] == sheet), None)
            if not s or role not in ROLES:
                raise Refused("할 수 없는 일입니다.")
            if (d["prose"]["read"].get(sheet) or {}).get("ok"):
                raise Refused("목차를 정한 시트입니다. 먼저 「다시 고치기」를 눌러 주세요.")
            s.update(role=role, sure=True, why=None, by="사람")
            self.I.save(name, d)

    def _reads(self, d):
        return [s["name"] for s in d["prose"]["sheets"] if s["role"] == "read"]

    def outline(self, name, sheet):
        """시트 하나의 목차를 읽는다. 이미 읽었으면 그대로 둔다."""
        d = self._doc(name)
        if sheet in d["prose"]["read"]:
            return
        self._llm()
        if sheet not in self._reads(d):
            raise Refused("읽는 시트가 아닙니다.")
        got = self._work("outline", name, doc_id=self._id(name), sheet=sheet, read=self._reads(d), done=[n for n in d["prose"]["read"]])
        with self.I.lock:
            d = self._doc(name)
            d["prose"]["read"].setdefault(sheet, {**got, "undo": [], "ok": False})
            self.I.save(name, d)

    @staticmethod
    def _id(name):
        return "_".join(Path(name).stem.split())                           # 엔진의 `cli.ingest.doc_id_of`와 같은 규칙

    # ------------------------------------------------------------ 고치기
    def _try(self, name, sheet, s, ops):
        return self._work("change", name, sheet=sheet, tree=s["tree"], ops=ops, more=s.get("more") or [])

    def _put(self, name, sheet, rev, got, tree, extra=None):
        """고친 것을 적는다. 그 사이 다른 창에서 바뀌었으면 적지 않는다."""
        with self.I.lock:
            d = self._doc(name)
            if d["rev"] != rev:
                raise Refused("그사이 내용이 바뀌었습니다. 다시 해 주세요.")
            s = d["prose"]["read"][sheet]
            if tree is not None:
                s["undo"] = [*s["undo"], {"tree": tree, "more": s.get("more") or []}][-self.I.P.settings()["undo"]:]
            s.update({k: got[k] for k in KEEP if k in got})
            if extra:
                extra(d)
            self.I.save(name, d)

    def edit(self, name, sheet, ops):
        d = self._doc(name)
        s = self._sheet(d, sheet, True)
        got = self._try(name, sheet, s, ops)
        if got["changed"]:
            self._put(name, sheet, d["rev"], got, s["tree"])

    def undo(self, name, sheet):
        d = self._doc(name)
        s = self._sheet(d, sheet, True)
        if not s["undo"]:
            raise Refused("되돌릴 것이 없습니다.")
        old = s["undo"][-1]
        got = self._work("change", name, sheet=sheet, tree=old["tree"], ops=[], more=old["more"])
        self._put(name, sheet, d["rev"], got, None, lambda d: d["prose"]["read"][sheet]["undo"].pop())

    def fix(self, name, sheet, on):
        """이 목차로 정한다(잠근다) 또는 푼다."""
        with self.I.lock:
            d = self._doc(name)
            s = self._sheet(d, sheet)
            s["ok"], s["changed"] = bool(on), []
            self.I.save(name, d)

    # ------------------------------------------------------------ 뽑기
    def extract(self, name, layer, values):
        """정한 조각에서 뽑는다. `values`는 값도 받을 종류 `{종류: 받는가}` — 그 정보층의 설정이 된다. 이미 읽은 조각은 LLM에 다시 묻지 않는다."""
        d, P = self._doc(name), self.I.P
        p = d["prose"]
        if not fixed(p):
            raise Refused("먼저 모든 시트의 조각을 정해 주세요.")
        if layer not in P.kinds():
            raise Refused("정보층을 골라 주세요.")
        self._llm()
        P.take_values({k: bool(v) for k, v in values.items()})
        of, trees = mark(p), {n: p["read"][n]["tree"] for n in self._reads(d)}
        got = self._work("extract", name, tool=PICK, timeout=3600, doc_id=self._id(name), sheets=p["sheets"], trees=trees, layer=layer)
        with self.I.lock:
            d = self._doc(name)
            p, ids = d["prose"], {x["id"] for x in got["items"]}
            got["items"] += [x for x in (p.get("got") or {}).get("items") or [] if x["id"] not in ids and "name" in p.get("mine", {}).get(x["id"], {})]      # 사람이 고친 것은 이번에 뽑히지 않아도 남는다
            p["got"] = {**got, "layer": layer, "of": of}
            self.I.save(name, d)

    def mend(self, name, item, to):
        """뽑은 것 하나를 고친다 `{name, value, own}` · 뺀다 `{drop: true}` · 처음대로 둔다 `null`."""
        with self.I.lock:
            d = self._doc(name)
            p = d["prose"]
            if not any(x["id"] == item for x in (p.get("got") or {}).get("items") or []):
                raise Refused("없는 것입니다.")
            mine = p.setdefault("mine", {})
            if to is None:
                mine.pop(item, None)
            elif to.get("drop"):
                mine[item] = {**mine.get(item, {}), "drop": True}
            else:
                new = {k: str(to.get(k) or "").strip() or None for k in ("name", "value", "own")}
                if not new["name"]:
                    raise Refused("이름을 적어 주세요.")
                mine[item] = new
            self.I.save(name, d)

    # ------------------------------------------------------------ 대화
    def ask(self, name, sheet, text, row=None, to=None):
        P, text = self.I.P, str(text or "").strip()
        self._llm()
        if not text:
            raise Refused("할 말을 적어 주세요.")
        d = self._doc(name)
        s, rev = self._sheet(d, sheet), d["rev"]
        past = [{"role": "user" if m["who"] == "me" else "assistant", "content": m["text"]} for m in d["chat"] if m.get("sheet") == sheet][-P.settings()["chat_turns"]:]
        body = {"요청": text, "시트": sheet, "가리킨 행": row if to in (None, row) else f"{min(row, to)}~{max(row, to)}", "정한 목차": bool(s.get("ok")), **seen(s, row, to or row, P.settings()["outline_rows"])}
        (P.root / "log").mkdir(exist_ok=True)
        try:
            a = llm.ask(P.env_of(P.state), [{"role": "system", "content": llm.text("screen_outline")}, *past, {"role": "user", "content": json.dumps(body, ensure_ascii=False)}],
                        TALK, "copilot", P.root / "log" / "prose.jsonl")
            m = {"who": "ai", "text": a["answer"], "sheet": sheet}
        except llm.NoAnswer:
            a, m = {"ops": []}, {"who": "ai", "text": "LLM이 답하지 않았습니다. 잠시 뒤 다시 해 보세요.", "bad": True, "sheet": sheet}
        ops, no = [], []
        for o in [] if s.get("ok") else a["ops"]:                          # 할 수 없는 고침은 안에서 뺀다
            o = tidy(o)
            try:
                got = self._try(name, sheet, s, [*[x["op"] for x in ops], o["op"]])
            except Refused as e:
                no.append(str(e))
                continue
            if got["changed"]:
                ops.append(o)
                m["edit"] = {"state": "open", "sheet": sheet, "ops": ops, "rows": self._try(name, sheet, s, [x["op"] for x in ops])["changed"] if len(ops) > 1 else got["changed"], "n": len(got["pieces"])}
        if no:
            m["text"] += "\n\n할 수 없어 뺀 것: " + " ".join(dict.fromkeys(no))
        with self.I.lock:
            d = self._doc(name)
            if d["rev"] != rev:
                raise Refused("그사이 내용이 바뀌었습니다. 다시 말해 주세요.")
            for x in d["chat"]:
                if (x.get("edit") or {}).get("state") == "open":
                    x["edit"]["state"] = "no"
            d["chat"] = [*d["chat"], {"who": "me", "text": text, "sheet": sheet}, m][-100:]
            self.I.save(name, d)

    def answer(self, name, yes):
        d = self._doc(name)
        i = next((i for i in range(len(d["chat"]) - 1, -1, -1) if (d["chat"][i].get("edit") or {}).get("state") == "open"), None)
        if i is None:
            raise Refused("받을 안이 없습니다.")
        e = d["chat"][i]["edit"]

        def close(d):
            d["chat"][i]["edit"]["state"] = "done" if yes else "no"
        if not yes:
            with self.I.lock:
                d = self._doc(name)
                close(d)
                self.I.save(name, d)
            return
        s = self._sheet(d, e["sheet"], True)
        self._put(name, e["sheet"], d["rev"], self._try(name, e["sheet"], s, [o["op"] for o in e["ops"]]), s["tree"], close)


def tidy(o):
    """LLM의 고침 하나 → 일꾼의 고침과 화면에 보일 말."""
    do, r, lv, role = o["do"], o["row"], o["level"], o["role"]
    op = {"do": do, "row": r}
    if do in ("cut", "uncut"):
        op.update(do="cut", on=do == "cut")
    if do == "up" or do == "head" and o["up"] is not None:
        op["up"] = o["up"]
    if do in ("role", "level"):
        op["role"] = role
    if do in ("span", "skip", "unskip"):
        op["to"] = o["to"]
    if do == "name":
        op["name"] = o["name"]
    if do in ("level", "cutlevel"):
        op = {**op, "level": lv, "row": None}
    rs = f"{r}~{o['to']}행" if o["to"] not in (None, r) else f"{r}행"
    say = {"span": f"{rs}을 조각 하나로", "unspan": f"{r}행의 조각을 줄로 정한 것 풀기", "join": f"{r}행의 조각을 위 제목째로 합치기", "split": f"{r}행의 조각을 아래 제목마다 나누기", "head": f"{r}행을 제목으로", "body": f"{r}행은 제목 아님", "up": f"{r}행의 위 제목을 {o['up']}행으로" if o["up"] else f"{r}행을 맨 위 제목으로", "role": f"{r}행을 {SAY.get(role)}(으)로",
           "name": f"{r}행의 이름을 「{o['name']}」(으)로", "top": f"{r}행을 시트의 제목으로", "skip": f"{rs}은 읽지 않음", "unskip": f"{rs}을 읽기", "cut": f"{r}행부터 그 조각의 끝까지를 새 조각으로", "uncut": f"{r}행에서 자르지 않음",
           "level": f"{lv}단을 {SAY.get(role)}(으)로", "cutlevel": f"{lv}단에서 자르기"}[do]
    return {"op": op, "say": say, "why": str(o["why"])[:200]}


def seen(s, row, to, most):
    """LLM에 보이는 목차와 글 — 제목은 모두, 본문은 줄이 많으면 가리킨 행의 둘레만."""
    t = s["tree"]
    by, up = {h["row"]: h for h in t["heads"]}, {h["row"]: h["up"] for h in t["heads"]}

    def deep(r):
        n = 1
        while up.get(r) in up:
            r, n = up[r], n + 1
        return n
    out, few = [], len(s["lines"]) <= most
    for x in s["lines"]:
        r, h = x["row"], by.get(x["row"])
        if h:
            out.append(f"{r}행 [제목, {deep(r)}단, 위 {h['up'] or '없음'}, {SAY.get(h['role'], '역할 없음')}{', 새 조각' if h['cut'] else ''}] {x['text'][:120]}")
        elif r == t["head"]:
            out.append(f"{r}행 [시트의 제목] {x['text'][:120]}")
        elif few or row and min(row, to) - 20 <= r <= max(row, to) + 20:
            out.append(f"{r}행 [{'읽지 않음' if r in t['ignore'] else '본문'}] {x['text'][:60]}")
    return {"단마다": [f"{c['level']}단에서 자르면 {c['n']}조각({c['min']}~{c['max']}줄){' (지금)' if c['on'] else ''}" for c in s["cuts"]], "지금 조각": [f"조각 {i}: {c['from']}~{c['to']}행, {c['chars']}자, 제목 {c['path'][-1] if c['path'] else '없음'}" + (", 줄로 정함" if c.get("span") else "") for i, c in enumerate(s["pieces"], 1)], "줄": out}


def line(d):
    """문서 목록의 한 줄에 싣는 것."""
    p = d.get("prose")
    if not p:
        return None
    reads = [s["name"] for s in p["sheets"] if s["role"] == "read"]
    return {"all": len(reads), "ok": sum(bool((p["read"].get(n) or {}).get("ok")) for n in reads)}


def fixed(p):
    """읽는 시트의 조각을 모두 정했나."""
    reads = [s["name"] for s in p["sheets"] if s["role"] == "read"]
    return bool(reads) and all((p["read"].get(n) or {}).get("ok") for n in reads)


def mark(p):
    """무엇에서 뽑았나 — 시트의 역할이나 목차가 바뀌면 달라진다."""
    return hashlib.sha1(json.dumps([[s["name"], s["role"], (p["read"].get(s["name"]) or {}).get("tree")] for s in p["sheets"]], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def result(p):
    """화면이 그리는 뽑은 것 — 사람이 고친 것을 얹는다. 뽑은 뒤 목차가 바뀌었으면 `old`."""
    g, mine = p.get("got"), p.get("mine") or {}
    if not g:
        return None
    items = [{**x, **mine[x["id"]], "was": {k: x[k] for k in ("name", "value", "own")}, "bad": []} if x["id"] in mine else x for x in g["items"]]
    return {**{k: g[k] for k in ("failed", "left", "layer", "spent")}, "items": items, "old": g["of"] != mark(p)}


def view(d):
    p = d["prose"]
    return {"got": result(p), "fixed": fixed(p), "sheets": p["sheets"], "read": {n: {k: v for k, v in s.items() if k != "undo"} | {"undo": len(s["undo"])} for n, s in p["read"].items()}}


def guide(p):
    reads = [s for s in p["sheets"] if s["role"] == "read"]
    if not reads:
        return {"now": "읽을 시트가 없습니다.", "todo": "시트의 역할을 「읽기」로 바꾸면 그 시트의 목차를 읽습니다."}
    left = [s["name"] for s in reads if not p["read"].get(s["name"])]
    if left and not p["read"] and len(p["sheets"]) > 1:
        return {"now": f"시트가 {len(p['sheets'])}개 있습니다. LLM은 {len(reads)}개를 읽자고 합니다.", "todo": "읽을 시트를 확인하고 「목차 읽기」를 누르세요."}
    if left:
        return {"now": f"목차를 아직 읽지 않은 시트가 {len(left)}개 있습니다.", "todo": "「목차 읽기」를 누르면 LLM이 시트마다 한 번 읽습니다."}
    wait = [s["name"] for s in reads if not p["read"][s["name"]]["ok"]]
    if wait:
        return {"now": f"조각과 제목을 확인할 시트가 {len(wait)}개 있습니다.", "todo": "조각이 알맞게 나뉘고 제목이 맞으면 「이대로 정하기」를 누르세요. 말로 고쳐도 됩니다."}
    g = result(p)
    if not g or g["old"]:
        return {"now": "뽑은 뒤에 조각이나 제목이 바뀌어 다시 뽑아야 합니다." if g else "모든 시트의 조각을 정했습니다.", "todo": "정보층과 값도 받을 종류를 고르고 「뽑기」를 누르세요."}
    if g["failed"]:
        return {"now": f"LLM이 답하지 않아 못 읽은 조각이 {len(g['failed'])}개 있습니다.", "todo": "「못 읽은 조각 다시 읽기」를 누르면 그 조각만 다시 묻습니다."}
    n = sum(bool(x["bad"]) and not x.get("drop") for x in g["items"])
    return {"now": f"{sum(not x.get('drop') for x in g['items'])}개를 뽑았습니다." + (f" 살펴볼 것이 {n}개 있습니다." if n else ""), "todo": "문서의 줄과 견주어 보고, 틀린 것은 눌러서 고치거나 빼세요. 그래프에 넣는 단계는 아직 만들지 않았습니다."}
