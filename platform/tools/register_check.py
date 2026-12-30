# -*- coding: utf-8 -*-
"""양식 등록 1, 2단계의 서버 쪽 시험 — 레포의 샘플 층과 지어낸 표로 본다. **LLM의 답은 가짜다**(`register_fake.py`).

여기서 보는 것은 코드가 지켜야 할 약속이다: 사람이 정한 것의 잠금, 버려지는 글을 알림, 고침과 되돌리기. LLM이 잘 판정하는지는 보지 못한다.

    python platform/tools/register_check.py [이름의 일부 ...]      적으면 그 시험만
"""
from __future__ import annotations

import copy
import io
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_check as PC  # noqa: E402
import registering as RG  # noqa: E402

RG.WORK = Path(__file__).with_name("register_fake.py")
ROWS = [["점검표", None, None, None], ["공정", "관리 항목", "규격", "비고"], ["노칭", "버 높이", "12", "가"], ["노칭", "폭", "80", None], ["참고 사항", None, None, None], ["적층", "정렬도", "0.5", "나"]]


def field(name, role, **k):
    return {"name": name, "role": role, "category": "", "attach_to_field": "", "attr_name": "", "target_category": "", "target_layer": "", "optional": True, "contextual": False, **k}


FAKE = {
    "rows": {"more": False, "header": {"from": 2, "to": 2, "quote": "관리 항목"}, "data": {"start": 3, "end": 6, "skip": [5], "quote": "노칭"}, "said": []},
    "map": {"columns": [{"col": "A", "field": "process_ref", "quote": "노칭"}, {"col": "B", "field": "item", "quote": "버 높이"}, {"col": "C", "field": "spec", "quote": "규격"}],
            "unread": [{"col": "D", "state": "읽지 않음", "why": "비고 열이다."}],
            "blank": [{"field": f, "meaning": "값 없음", "quote": "", "approve": ""} for f in ("process_ref", "item", "spec")],
            "multi": [], "context_key": "", "fields": [field("item", "entity", category="Property", optional=False), field("spec", "content", attach_to_field="item")],
            "edges": [{"from": "@process_ref", "relation": "has_property", "to": "item", "optional": False}], "said": [], "fix": []},
    "shape": {"notes": []},
    "talk": []}
NOTES = {"notes": [{"what": "참고 사항이 적혀 있다.", "rows": "5", "quote": "참고 사항"}, {"what": "지어낸 근거", "rows": "3", "quote": "원문에 없는 글"}]}
EDIT0 = {"do": "col", "col": "", "as": "", "name": "", "to": "", "by_model": False, "meaning": "", "on": False, "header_from": 0, "header_to": 0, "start": 0, "end": 0, "skip": [], "rel": "", "other": ""}


def xlsx(rows, extra=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "표"
    for r in rows:
        ws.append(r)
    for n in extra or []:
        wb.create_sheet(n).append(["표지"])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


class Case:
    """준비가 끝난 임시 프로젝트 하나와 표본 하나."""

    def __init__(self, root, rows=ROWS, layer=None, ready=True, **fake):
        self.f = root / "fake.json"
        self.fake(**fake)
        self.p = PC.PJ.Project(root / "p", PC.system, lambda s: {**PC.env_of(None)(s), "REGISTER_FAKE": str(self.f)}, live="x", repo=PC.ROOT)
        PC.put(self.p, "common", "quality", "skeleton", **{"process.json": layer or PC.T["process"]})
        self.p.apply(self.p.check()["sha"])
        self.p.add_sample("표본.xlsx", xlsx(rows, ["표지"]))
        self.r = RG.Register(self.p)
        self.r._need_llm = lambda: None
        self.view()
        if ready:
            self.r.setup("표본.xlsx", "표", "process", "점검표")

    def fake(self, **k):
        self.f.write_text(json.dumps({**copy.deepcopy(FAKE), **k}, ensure_ascii=False), encoding="utf-8")

    def view(self):
        return self.r.view("표본.xlsx")

    def do(self, act, *a):
        getattr(self.r, act)("표본.xlsx", *a)
        return self.view()["state"]

    def calls(self):
        f = self.f.with_suffix(".calls")
        return [json.loads(x)[0] for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []


col = lambda s, c: next(x for x in s["cols"] if x["col"] == c)                        # noqa: E731
kinds = lambda s: [t["kind"] for t in s["todo"]]                                      # noqa: E731


def t_setup(root):
    """시트, 층, 종류는 사람이 정해야 하고, 정하기 전에는 LLM을 부르지 않는다."""
    c = Case(root)
    v = c.view()
    assert [(s["name"], s["main"]) for s in v["sheets"]] == [("표", True), ("표지", False)], v["sheets"]
    for a in (("없는 시트", "process", "x"), ("표", "", "x"), ("표", "process", " ")):
        assert PC.refused(lambda: c.r.setup("표본.xlsx", *a)), a
    assert not c.calls()


def t_judge(root):
    """읽지 않는 행과 열은 조용히 버리지 않고 묻는다. 원문에 없는 근거는 버린다."""
    c = Case(root, shape=NOTES)
    s = c.do("judge")
    assert s["rows"]["header"] == [2, 2] and s["rows"]["unread"] == [5] and s["rows"]["read"] == 3, s["rows"]
    assert kinds(s) == ["shape", "rows", "drop"] and "참고 사항" in s["todo"][1]["ex"][0][1], s["todo"]
    assert [n["what"] for n in c.view()["notes"]] == ["참고 사항이 적혀 있다."] and s["todo"][0]["rows"] == [5]
    s = c.do("edit", [{"do": "leave", "rows": [5]}, {"do": "col", "col": "D", "as": "skip"}, {"do": "shape", "id": s["todo"][0]["id"], "ok": True}])
    assert not s["todo"] and not s["blocks"], s["todo"]
    assert not kinds(c.do("judge")), "사람이 답한 것을 다시 판정한 뒤 또 물었다"


def t_lock(root):
    """사람이 정한 열, 행, 빈칸, 관계는 다시 판정해도 남는다. 행을 정했으면 행 찾기를 LLM에 묻지 않는다."""
    c = Case(root)
    c.do("judge")
    s = c.do("edit", [{"do": "col", "col": "C", "as": "value", "to": "B"}, {"do": "blank", "col": "B", "meaning": "있어야 하는데 없음"},
                      {"do": "rows", "header": [2, 2], "data": {"start": 3, "end": 4, "skip": []}}])
    assert s["rows"]["lock"] and s["rows"]["end"] == 4 and s["todo"][0] | {"ex": 0} == {"kind": "over", "end": 4, "rows": [5, 6], "ex": 0}, s     # 엔진은 모양이 같으면 끝 행 아래도 읽는다. 말없이 읽지 않는다
    s = c.do("edit", [{"do": "rows", "header": [2, 2], "data": {"start": 3, "end": 6, "skip": [5, 6]}}])
    assert s["rows"]["read"] == 2 and kinds(s) == ["drop"], (s["rows"], s["todo"])
    n = c.calls().count("rows")
    s = c.do("judge")
    assert c.calls().count("rows") == n, "사람이 정한 행을 LLM에 다시 물었다"
    assert s["rows"]["skip"] == [5, 6] and s["rows"]["read"] == 2 and col(s, "C")["lock"] and col(s, "C")["ms"][0]["as"] == "value" and col(s, "B")["blank"]["m"] == "있어야 하는데 없음", s
    assert not col(s, "A")["lock"]
    c.do("edit", [{"do": "edge_del", "col": "공정", "rel": "has_property", "other": "B"}])
    s = c.do("judge")
    assert not s["edges"] and "loose" in kinds(s), "뺀 관계가 다시 생겼다"


def t_undo(root):
    """할 수 없는 고침은 까닭과 함께 거절하고 아무것도 바꾸지 않는다. 되돌리면 앞과 똑같다."""
    c = Case(root)
    a = c.do("judge")
    for op in ({"do": "col", "col": "C", "as": "kind", "name": "없는종류"}, {"do": "col", "col": "C", "as": "value", "to": "A"}, {"do": "col", "col": "Z", "as": "skip"}):
        assert PC.refused(lambda: c.do("edit", [op])), op
    assert c.view()["state"] == a
    b = c.do("edit", [{"do": "col", "col": "C", "as": "value", "to": "B"}])
    assert b != a and c.do("undo") == a


def t_carry(root):
    """LLM이 「윗행과 같음」이라 해도 사람이 답해야 정해진 것이 된다."""
    rows = copy.deepcopy(ROWS)
    rows[3][0] = None
    m = copy.deepcopy(FAKE["map"])
    m["blank"][0].update(meaning="윗행과 같음", quote="노칭", approve="노칭")
    c = Case(root, rows, map=m)
    s = c.do("judge")
    assert "carry" in kinds(s) and not col(s, "A")["blank"]["ok"], s["todo"]
    s = c.do("edit", [{"do": "blank", "col": "A", "meaning": "윗행과 같음"}])
    assert "carry" not in kinds(s) and "carry" not in kinds(c.do("judge"))


def t_talk(root):
    """말로 고치기: 안만 보이고 눌러야 들어간다. 목록에 없는 것을 내면 까닭을 돌려주고 다시 시킨다."""
    bad, good = {**EDIT0, "col": "C", "as": "kind", "name": "없는종류"}, {**EDIT0, "col": "C", "as": "value", "to": "B"}
    c = Case(root, talk=[{"answer": "틀린 안", "edits": [bad]}, {"answer": "값으로 바꾸는 안입니다.", "edits": [good]}, {"answer": "답입니다.", "edits": []}])
    a = c.do("judge")
    c.r.ask("표본.xlsx", "비교할 값이야", "C열")
    v = c.view()
    assert v["state"] == a and v["chat"][-1]["edit"]["state"] == "open" and v["chat"][-1]["text"].startswith("값으로"), v["chat"]
    s = c.do("answer", True)
    assert col(s, "C")["ms"][0]["as"] == "value" and col(s, "C")["lock"]
    c.r.ask("표본.xlsx", "이 표는 뭐야?")
    assert "edit" not in c.view()["chat"][-1] and c.view()["state"] == s
    assert c.do("undo") == a


def t_before(root):
    """판정 전: 추천은 빈 칸만 채우고, 물어볼 수 있고, header를 미리 정할 수 있다. 고른 모델이 그대로 쓰인다."""
    g = {"sheet": {"value": "표지", "quote": "표지", "why": "가"}, "layer": {"value": "Property", "quote": "관리 항목", "why": "나"}, "kind": {"value": "점검표", "quote": "점검표", "why": "다"}}
    c = Case(root, ready=False, guess=g, pre={"answer": "안입니다.", "sheet": "", "layer": "없는 층", "kind": "바꾼 이름", "header_from": 2, "header_to": 2})
    live = root / "llm.json"
    live.write_text(json.dumps({"CHAT_MODEL": "작은 모델", "CHAT_MODEL_BY_POINT": {"generate": "큰 모델"}}, ensure_ascii=False), encoding="utf-8")
    c.p.live = str(live)
    assert c.view()["models"] == ["큰 모델", "작은 모델"]
    c.r.guess("표본.xlsx", {"sheet": "표", "layer": "", "kind": ""}, "작은 모델")
    v = c.view()
    assert v["form"] == {"sheet": "표", "layer": "process", "kind": "점검표"}, v["form"]     # 고른 시트는 그대로, 종류 이름으로 답한 층은 그 층으로
    assert PC.refused(lambda: c.r.guess("표본.xlsx", None, "모르는 모델"))
    c.r.ask("표본.xlsx", "종류 이름을 바꾸고 2행을 header로")
    assert c.view()["form"]["kind"] == "점검표", "누르기 전에 바뀌었다"
    c.r.answer("표본.xlsx", True)
    v = c.view()
    assert v["form"]["kind"] == "바꾼 이름" and v["form"]["layer"] == "process" and v["rows"]["header"] == [2, 2], v
    c.r.setup("표본.xlsx", "표", "process", "점검표")
    n = c.calls().count("rows")
    s = c.do("judge", "작은 모델")
    assert c.calls().count("rows") == n and s["rows"]["lock"], "미리 정한 header를 LLM에 물었다"
    c.do("judge", "큰 모델")
    assert [r["model"] for r in c.view()["runs"]] == ["작은 모델", "큰 모델"] and c.view()["runs"][0]["cols"]["B"]["ms"][0]["name"] == "Property"
    used = [json.loads(x)[1] for x in c.f.with_suffix(".calls").read_text(encoding="utf-8").splitlines() if json.loads(x)[0] == "model"]
    assert ["guess", "작은 모델"] in used and ["shape", "큰 모델"] in used, used


def t_wire(root):
    """공정 열을 나중에 정하면, 이을 길이 하나뿐인 외톨이 대상이 그때 이어진다."""
    m = copy.deepcopy(FAKE["map"])
    m["columns"] = m["columns"][1:]
    m["unread"].append({"col": "A", "state": "모르겠음", "why": "?"})
    m["blank"], m["edges"] = m["blank"][1:], []
    c = Case(root, map=m)
    s = c.do("judge")
    assert not s["edges"] and "loose" in kinds(s), (s["edges"], s["todo"])
    s = c.do("edit", [{"do": "col", "col": "A", "as": "coord", "name": "process_ref"}])
    assert [(e["a"], e["rel"], e["b"]) for e in s["edges"]] == [("공정", "has_property", "B")] and "loose" not in kinds(s), (s["edges"], s["todo"])


def t_adrift(root):
    """서로만 이어지고 공정과는 이어지지 않은 이름들은 어디에 이을지 묻는다. 공정을 이름(entity)으로 따로 세우지 못한다."""
    m = copy.deepcopy(FAKE["map"])
    m["columns"] = [{**x, "field": "effect"} if x["field"] == "spec" else x for x in m["columns"]]
    m["blank"] = m["blank"][:2]
    m["fields"] = [field("item", "entity", category="Failure", optional=False), field("effect", "entity", category="Failure")]
    m["edges"] = [{"from": "item", "relation": "causes", "to": "effect", "optional": True}]
    c = Case(root, map=m, ready=False)
    c.r.setup("표본.xlsx", "표", "quality", "점검표")
    s = c.do("judge")
    t = [t for t in s["todo"] if t["kind"] == "adrift"]
    assert len(t) == 1 and t[0]["mem"] == ["B", "C"] and t[0]["opts"] and all("공정" in o for o in t[0]["opts"]) and "loose" not in kinds(s), s["todo"]
    assert "공정 위치" in PC.refused(lambda: c.do("edit", [{"do": "col", "col": "D", "as": "kind", "name": "Process"}]))
    a, rel, b = t[0]["opts"][0]
    s = c.do("edit", [{"do": "edge_add", "col": a, "rel": rel, "other": b}])
    assert "adrift" not in kinds(s) and len(s["edges"]) == 2, (s["edges"], s["todo"])


def t_of_process(root):
    """이름이 아니라 공정 자체를 설명하는 열은 붙일 곳이 없다. 읽지 않음으로 두고 까닭을 보여 확인받는다."""
    m = copy.deepcopy(FAKE["map"])
    m["fields"] = [{**f, "attach_to_field": "@process_ref"} if f["name"] == "spec" else f for f in m["fields"]]
    assert m["fields"] != FAKE["map"]["fields"]
    s = Case(root, map=m).do("judge")
    t = [t for t in s["todo"] if t.get("col") == "C"]
    assert [x["kind"] for x in t] == ["drop"] and "공정 자체" in json.dumps(s, ensure_ascii=False), s["todo"]


def t_shape(root):
    """틀리게 읽느니 읽지 않는다: 옆으로 나란한 표는 확정하지 못하고, LLM이 본 모양 문제는 사람이 답해야 확정된다. 「읽을 수 없음」이라 답하면 막힌다."""
    rows = [["공정", "관리 항목", "규격", None, "공정", "관리 항목", "규격"], ["노칭", "폭", "80", None, "적층", "정렬도", "0.5"], ["노칭", "버", "12", None, "적층", "두께", "3"]]
    m = copy.deepcopy(FAKE["map"])
    m["columns"] += [{"col": "F", "field": "item", "quote": "정렬도"}, {"col": "G", "field": "spec", "quote": "0.5"}]
    m["unread"] = [{"col": c, "state": "읽지 않음", "why": "?"} for c in "DE"]
    c = Case(root, rows)
    c.fake(rows={**FAKE["rows"], "header": {"from": 1, "to": 1, "quote": "관리 항목"}, "data": {"start": 2, "end": 3, "skip": [], "quote": "노칭"}}, map=m)
    s = c.do("judge")
    t = [t for t in s["todo"] if t["kind"] == "shape"]
    assert len(t) == 1 and t[0]["sure"] and t[0]["cols"] == ["F", "G"], s["todo"]
    assert "읽을 수 없는 표" in PC.refused(lambda: c.do("confirm"))
    s = c.do("edit", [{"do": "col", "col": x, "as": "skip"} for x in "FG"])                 # 한쪽 표만 읽기로 하면 풀린다
    assert "shape" not in kinds(s), s["todo"]
    c = Case(root, shape=NOTES)                                                             # LLM이 본 것
    s = c.do("judge")
    t = [t for t in s["todo"] if t["kind"] == "shape"]
    assert len(t) == 1 and t[0]["llm"] and not t[0]["said"], s["todo"]
    assert "확인할 것" in PC.refused(lambda: c.do("confirm"))
    s = c.do("edit", [{"do": "shape", "id": t[0]["id"], "ok": False}])
    assert [x["said"] for x in s["todo"] if x["kind"] == "shape"] == ["bad"] and "읽을 수 없는 표" in PC.refused(lambda: c.do("confirm"))
    s = c.do("edit", [{"do": "shape", "id": t[0]["id"], "ok": True}])
    assert "shape" not in kinds(s) and "shape" not in kinds(c.do("judge"))                  # 답한 것은 다시 판정해도 남는다


def t_shared(root):
    """두 열이 한 항목으로 묶였을 때 한 열을 같은 뜻으로 다시 골라도 값이 떨어지지 않고, 대상이 사라지면 어디에 붙일지 묻는다."""
    rows = [[*r, x] for r, x in zip(copy.deepcopy(ROWS), (None, "제품 항목", None, None, None, None))]
    m = copy.deepcopy(FAKE["map"])
    m["columns"].append({"col": "E", "field": "item", "quote": "제품 항목"})
    c = Case(root, rows, map=m)
    s = c.do("judge")
    assert col(s, "C")["ms"][0]["to"] == "B" and "loose" not in kinds(s), s["todo"]
    for _ in 1, 2:                                                        # 고른 뒤에도, 다시 판정한 뒤에도
        assert col(s, "B")["ms"][0]["field"] == "item" and col(s, "C")["ms"][0]["to"] == "B", col(s, "C")
        s = c.do("edit", [{"do": "col", "col": "B", "as": "kind", "name": "Property"}])
        s = c.do("judge")
    s = c.do("edit", [{"do": "col", "col": "E", "as": "meta"}])
    assert col(s, "C")["ms"][0]["to"] == "B" and "lost" not in kinds(s), (col(s, "C"), s["todo"])
    s = c.do("edit", [{"do": "col", "col": "E", "as": "kind", "name": "Property"}, {"do": "col", "col": "B", "as": "meta"}])
    assert [(t["cols"], t["opts"]) for t in s["todo"] if t["kind"] == "lost"] == [(["C"], ["E"])], s["todo"]
    s = c.do("edit", [{"do": "col", "col": "C", "as": "text", "to": "E"}])
    assert "lost" not in kinds(s) and col(s, "C")["ms"][0]["to"] == "E"


def t_result(root):
    """결과는 고른 역할 그대로 만들어진다: 노드, 관계, 값이 정답과 같고, 빠지는 값은 알린다. 골격에 없는 공정 이름은 등록을 막지 않는다."""
    rows = copy.deepcopy(ROWS)
    rows += [["골격에 없는 공정", "버 높이", "3", None], ["노칭", "버 높이", "13", None]]
    f = copy.deepcopy(FAKE["rows"])
    f["data"]["end"] = 8
    c = Case(root, rows)
    c.fake(rows=f)
    s = c.do("judge")
    assert not s["blocks"], s["blocks"]
    s = c.do("edit", [{"do": "leave", "rows": [5]}, {"do": "col", "col": "D", "as": "skip"}])
    r = c.r.result("표본.xlsx")
    n = {x["id"]: x for x in r["nodes"]}
    assert sorted((x["cat"], x["name"], x["rows"]) for x in r["nodes"]) == [("Process", "골격에 없는 공정", [7]), ("Process", "노칭", [3, 4, 8]), ("Process", "적층", [6]),
        ("Property", "버 높이", [3, 8]), ("Property", "버 높이", [7]), ("Property", "정렬도", [6]), ("Property", "폭", [4])], r["nodes"]       # 다른 공정의 같은 이름은 다른 노드다
    assert sorted((n[e["a"]]["name"], e["rel"], n[e["b"]]["name"]) for e in r["edges"]) == [("골격에 없는 공정", "has_property", "버 높이"), ("노칭", "has_property", "버 높이"), ("노칭", "has_property", "폭"), ("적층", "has_property", "정렬도")]
    assert sorted((x["name"], v["v"]) for x in r["nodes"] for v in x["values"]) == [("버 높이", "12"), ("버 높이", "13"), ("버 높이", "3"), ("정렬도", "0.5"), ("폭", "80")] and not r["miss"], r
    real, r["nodes"][0]["name"] = c.r.result, "=1+1"
    c.r.result = lambda _n: r
    wb = openpyxl.load_workbook(io.BytesIO(c.r.export("표본.xlsx")))
    c.r.result = real
    assert wb.sheetnames == ["노드", "관계", "값", "빠진 것"] and wb["노드"].max_row == 8 and wb["노드"]["C2"].value == "=1+1" and wb["노드"]["C2"].data_type != "f", "글이 수식이 됐다"
    c.do("edit", [{"do": "col", "col": "B", "as": "meta"}])
    assert [m["cols"] for m in c.r.result("표본.xlsx")["miss"]] == [["C"]], "붙을 곳을 잃은 값을 말없이 뺐다"


def t_stop(root):
    """꼭 있어야 하는 열에 값이 없으면 확정을 막고, 무엇 때문인지 이름을 댄다."""
    rows = [[*r, x] for r, x in zip(copy.deepcopy(ROWS), (None, "빈 항목", None, None, None, None))]
    m = copy.deepcopy(FAKE["map"])
    m["columns"].append({"col": "E", "field": "need", "quote": "빈 항목"})
    m["fields"].append(field("need", "entity", category="Property", optional=False))
    c = Case(root, rows, map=m)
    s = c.do("judge")
    assert [b["col"] for b in s["blocks"]] == ["E"], s["blocks"]
    try:
        c.r.confirm("표본.xlsx")
        raise AssertionError("막지 않았다")
    except RG.Refused as e:
        assert "빈 항목" in str(e), e
    assert c.view()["state"] == s and c.view()["done"] is None


def t_confirm(root):
    """표를 읽을 수 없을 때만 확정을 막는다. 정하지 않은 열과 행은 「읽지 않음」으로 정해지고 되돌릴 수 있다. 확정하면 등록부에 남고, 고치면 확정한 것과 다르다고 알린다."""
    c = Case(root)
    reg = lambda: json.loads((c.p.state / "registry" / "doc_types.json").read_text(encoding="utf-8")) if (c.p.state / "registry" / "doc_types.json").exists() else {}      # noqa: E731
    a = c.do("judge")
    s = c.do("edit", [{"do": "col", "col": "B", "as": "meta"}])            # 값을 붙일 곳이 없어진다
    assert "lost" in kinds(s) and not s["blocks"], (s["todo"], s["blocks"])
    c.r.confirm("표본.xlsx")
    s = c.view()["state"]
    assert "점검표" in reg() and not s["todo"] and col(s, "C")["state"] == "skip" and c.view()["undo"] == ["확정하며 정한 것"], s
    c.do("undo")
    assert c.do("undo") == a and not c.view()["done"]["now"]
    c.r.confirm("표본.xlsx")
    assert "점검표" in reg() and c.view()["done"]["now"] and c.view()["guide"]["now"].startswith("이 양식을 확정"), (reg(), c.view()["done"])
    f = c.view()["forms"]
    assert [(x["dt"], x["sample"], x["now"], x["n"][:2]) for x in f] == [("점검표", "표본.xlsx", True, [5, 3])], f
    kept = c.r.form("점검표")
    m = json.loads((c.p.state / "registry" / reg()["점검표"]["adapter"]).read_text(encoding="utf-8"))
    assert m["columns"]["B"] == ["item"] and m["columns"]["D"] == [], m["columns"]
    c.do("edit", [{"do": "col", "col": "C", "as": "value", "to": "B"}])
    assert not c.view()["done"]["now"] and not c.view()["forms"][0]["now"] and c.r.form("점검표") == kept, "고치는 중인 것이 확정한 것으로 보였다"
    c.r.confirm("표본.xlsx")
    assert c.view()["done"]["now"] and len(reg()) == 1 and c.r.form("점검표") != kept


def t_same_name(root):
    """이름을 바꿔 확정하면 앞 이름은 사라진다. 다른 양식이 쓰는 이름으로는 확정하지 않는다. 취소하면 등록부가 빈다."""
    c = Case(root)
    reg = lambda: json.loads((c.p.state / "registry" / "doc_types.json").read_text(encoding="utf-8"))      # noqa: E731
    c.do("judge")
    c.r.confirm("표본.xlsx")
    assert list(reg()) == ["점검표"], reg()
    c.p.add_sample("다른.xlsx", xlsx([ROWS[0], ["공정", "관리 항목", "규격", "다른 열"], *ROWS[2:]]))
    c.r.setup("표본.xlsx", "표", "process", "새 이름")
    c.r.confirm("표본.xlsx")
    assert list(reg()) == ["새_이름"], reg()
    before = reg()
    c.r.view("다른.xlsx")
    c.r.setup("다른.xlsx", "표", "process", "새 이름")
    c.r.judge("다른.xlsx")
    c.r.edit("다른.xlsx", [{"do": "leave", "rows": c.r.view("다른.xlsx")["state"]["rows"]["unread"]}, {"do": "col", "col": "D", "as": "skip"}])
    s = c.r.view("다른.xlsx")["state"]
    assert not s["todo"] and not s["blocks"], (s["todo"], s["blocks"])
    try:
        c.r.confirm("다른.xlsx")
        raise AssertionError("같은 이름의 다른 양식을 덮었다")
    except RG.Refused as e:
        assert "같은 이름" in str(e) and reg() == before, e
    c.r.setup("표본.xlsx", "표", "process", "cp")
    assert PC.refused(lambda: c.r.confirm("표본.xlsx")) and list(reg()) == ["새_이름"]
    c.r.unconfirm("표본.xlsx")
    assert not reg() and c.view()["done"] is None and c.view()["state"] and not c.view()["forms"] and not list((c.r.dir / "forms").glob("*.json"))


def t_empty(root):
    """값이 하나도 없고 뜻도 모르는 열은 하나씩 묻지 않고 한 번에 묻는다."""
    rows = [[*r, h, h] for r, h in zip(copy.deepcopy(ROWS), (None, "빈 열", None, None, None, None))]
    m = copy.deepcopy(FAKE["map"])
    m["unread"] += [{"col": c, "state": "모르겠음", "why": "값이 없다"} for c in "EF"]
    s = Case(root, rows, map=m).do("judge")
    assert [t["cols"] for t in s["todo"] if t["kind"] == "empty"] == [["E", "F"]] and "unsure" not in kinds(s), s["todo"]


def t_parent(root):
    """공통 설정의 부모 쌍(part_of 등)이 이은 관계를 「코드 문제」로 막지 않는다."""
    cf = json.loads(PC.T["process"])
    cf["relations"] = [r for r in cf["relations"] if r != "part_of"]      # 층에는 없고 공통 설정의 쌍에만 있는 관계
    c = Case(root, layer=json.dumps(cf, ensure_ascii=False))
    c.do("judge")
    s = c.do("edit", [{"do": "col", "col": "B", "as": "kind", "name": "Unit"}, {"do": "edge_add", "col": "B", "rel": "part_of", "other": "공정"}])
    assert [e["rel"] for e in s["edges"]] == ["part_of"] and not s["blocks"], (s["edges"], s["blocks"])


VROWS = [["점검표 (다른 부서)", None, None, None, None], ["순번", "작업 단계", "점검 내용", "추가 열", "판정 기준"], ["1", "노칭", "버 높이", "가", "12"], ["2", "적층", "정렬도", "나", "0.5"]]
VMAP = {"rows": {"more": False, "header": {"from": 2, "to": 2, "quote": "점검 내용"}, "data": {"start": 3, "end": 4, "skip": [], "quote": "노칭"}, "said": []},
        "map": {**FAKE["map"], "fields": [], "edges": [], "columns": [{"col": "B", "field": "process_ref", "quote": "노칭"}, {"col": "C", "field": "item", "quote": "버 높이"}],
                "unread": [{"col": c, "state": "모르겠음" if c == "E" else "읽지 않음", "why": "모름"} for c in "ADE"]}}
V = "변형.xlsx"


def variant(root, **fake):
    """양식 하나를 확정하고, 열 이름이 다른 둘째 표본을 그 양식의 변형으로 시작한다."""
    c = Case(root)
    c.do("judge")
    c.do("confirm")
    c.p.add_sample(V, xlsx(VROWS, ["표지"]))
    c.fake(**{**VMAP, **fake})
    c.r.view(V)
    c.r.setup(V, "표", "", "", "점검표")
    c.v = lambda act=None, *a: (act and getattr(c.r, act)(V, *a), c.r.view(V))[1]
    c.reg = lambda: {str(f.relative_to(c.p.state)): f.read_bytes() for f in (c.p.state / "registry").rglob("*.json")}
    return c


role = lambda v, f: next(r for r in v["state"]["roles"] if r["field"] == f)          # noqa: E731


def t_variant(root):
    """변형은 스키마의 역할로 열을 맞춘다. 사람이 정한 것은 다시 맞춰도 남고, 스키마는 바뀌지 않으며, 원래 양식도 그대로다."""
    c = variant(root)
    v = c.v("judge")
    s = v["state"]
    assert role(v, "item")["cols"] == ["C"] and role(v, "item")["req"] and role(v, "item")["was"] == ["관리 항목"] and role(v, "spec")["cols"] == [], s["roles"]
    assert [t for t in s["todo"]] == [{"kind": "role", "field": "spec"}] and not s["blocks"], (s["todo"], s["blocks"])
    assert [n["col"] for n in s["new"]] == ["A", "D", "E"], s["new"]
    v = c.v("edit", [{"do": "role", "field": "spec", "cols": ["E"]}])
    assert role(v, "spec")["cols"] == ["E"] and role(v, "spec")["lock"] and not v["state"]["todo"] and col(v["state"], "E")["ms"][0]["as"] == "text", v["state"]["todo"]
    v = c.v("judge")
    assert role(v, "spec")["cols"] == ["E"], "사람이 정한 역할이 다시 맞추니 사라졌다"
    assert PC.refused(lambda: c.v("edit", [{"do": "col", "col": "A", "as": "meta"}])), "변형에서 스키마를 바꿨다"
    was = c.reg()
    v = c.v("confirm")
    now = c.reg()
    assert v["done"]["now"] and [k for k in was if now.get(k) != was[k]] == [next(k for k in was if k.endswith("doc_types.json"))] and len(now) == len(was) + 1, [k for k in now if now[k] != was.get(k)]
    fs = v["forms"]
    assert [(f["kind"], f["of"], f["sample"], f["here"]) for f in fs] == [("점검표", None, "표본.xlsx", True), ("점검표", "점검표", V, True)] and c.r.form(fs[1]["dt"])["sample"] == V, fs
    assert {n["name"] for n in c.r.result(V)["nodes"]} >= {"버 높이", "정렬도"}
    c.fake()                                                             # 원래 양식을 다시 확정해도 변형은 남는다
    c.do("edit", [{"do": "col", "col": "D", "as": "meta"}])
    c.do("confirm")
    assert len(c.view()["forms"]) == 2, "원래 양식을 다시 확정하니 변형이 사라졌다"
    assert "변형" in PC.refused(lambda: c.do("edit", [{"do": "col", "col": "C", "as": "skip"}]) and c.do("confirm")), "변형이 읽는 역할을 없앴다"
    assert "변형" in PC.refused(lambda: c.r.unconfirm("표본.xlsx"))
    assert PC.refused(lambda: c.r.setup(V, "표", "process", "다른 이름")), "확정한 것이 있는데 등록 방법을 바꿨다"
    v = c.v("unconfirm")
    assert len(v["forms"]) == 1 and v["forms"][0]["sample"] == "표본.xlsx" and not v["done"] and len(c.reg()) == len(was), v["forms"]


def t_variant_need(root):
    """꼭 있어야 하는 역할이 없으면 변형으로 등록하지 않는다. 이미 등록한 header와 같아도 하지 않는다."""
    c = variant(root)
    c.v("judge")
    v = c.v("edit", [{"do": "role", "field": "item", "cols": []}])
    assert [b["key"] for b in v["state"]["blocks"]] == ["role|item"] and "관리 항목" in PC.refused(lambda: c.v("confirm")), v["state"]["blocks"]
    v = c.v("edit", [{"do": "role", "field": "item", "cols": ["B"]}])
    assert role(v, "process_ref")["cols"] == [] and v["state"]["blocks"][0]["key"] == "role|process_ref", "한 열을 두 역할이 함께 읽는다"
    v = c.v("edit", [{"do": "role", "field": "item", "cols": ["C", "D"]}, {"do": "role", "field": "process_ref", "cols": ["B"]}])
    assert role(v, "item")["cols"] == ["C", "D"] and not v["state"]["blocks"], v["state"]["blocks"]
    assert PC.refused(lambda: c.v("edit", [{"do": "role", "field": "없는 역할", "cols": ["A"]}])) and PC.refused(lambda: c.v("edit", [{"do": "role", "field": "item", "cols": ["ZZ"]}]))
    v = c.v("undo")
    assert role(v, "item")["cols"] == ["B"]
    c.fake()
    c.p.add_sample("같음.xlsx", xlsx(ROWS, ["표지"]))
    c.r.view("같음.xlsx")
    c.r.setup("같음.xlsx", "표", "", "", "점검표")
    c.r.judge("같음.xlsx")
    assert "똑같은" in PC.refused(lambda: c.r.confirm("같음.xlsx"))


def t_variant_talk(root):
    """변형의 코파일럿은 역할의 열만 바꾸고, 받아야 바뀐다. 없는 역할을 대면 한 번 더 묻는다."""
    c = variant(root, talk=[{"answer": "안", "edits": [{"role": "없는 역할", "cols": ["E"]}]}, {"answer": "안", "edits": [{"role": "규격", "cols": ["E"]}]}])
    assert PC.refused(lambda: c.r.ask(V, "뭐야")), "맞추기 전에 새 양식의 대화를 했다"
    c.v("judge")
    v = c.v("ask", "규격은 판정 기준 열이야")
    assert role(v, "spec")["cols"] == [] and v["chat"][-1]["edit"]["ops"] == [{"do": "role", "field": "spec", "cols": ["E"]}], v["chat"][-1]
    assert role(c.v("answer", True), "spec")["cols"] == ["E"]


TESTS = [t_shape, t_adrift, t_of_process, t_variant, t_variant_need, t_variant_talk, t_setup, t_judge, t_lock, t_undo, t_carry, t_talk, t_before, t_wire, t_shared, t_result, t_stop, t_confirm, t_same_name, t_empty, t_parent]


def main():
    def one(t):
        with tempfile.TemporaryDirectory(prefix="regc_", ignore_cleanup_errors=True) as d:
            try:
                t(Path(d))
                return t, None
            except Exception as e:                                        # noqa: BLE001
                import traceback
                return t, traceback.format_exc()
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
        out = list(ex.map(one, [t for t in TESTS if not sys.argv[1:] or any(a in t.__name__ for a in sys.argv[1:])]))
    for t, err in out:
        print("실패" if err else "통과", "·", (t.__doc__ or t.__name__).split("\n")[0], *([err] if err else []))
    bad = sum(bool(e) for _t, e in out)
    print(f"{len(out) - bad}/{len(out)}, LLM의 답은 가짜다")
    return int(bool(bad))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
