# -*- coding: utf-8 -*-
"""양식 등록 1, 2단계의 서버 쪽 시험 — 레포의 샘플 층과 지어낸 표로 본다. **LLM의 답은 가짜다**(`register_fake.py`).

여기서 보는 것은 코드가 지켜야 할 약속이다: 사람이 정한 것의 잠금, 버려지는 글을 알림, 고침과 되돌리기. LLM이 잘 판정하는지는 보지 못한다.

    python platform/tools/register_check.py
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
    "shape": {"notes": [{"what": "참고 사항이 적혀 있다.", "rows": "5", "quote": "참고 사항"}, {"what": "지어낸 근거", "rows": "3", "quote": "원문에 없는 글"}]},
    "talk": []}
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
    c = Case(root)
    s = c.do("judge")
    assert s["rows"]["header"] == [2, 2] and s["rows"]["unread"] == [5] and s["rows"]["read"] == 3, s["rows"]
    assert kinds(s) == ["rows", "drop"] and "참고 사항" in s["todo"][0]["ex"][0][1], s["todo"]
    assert [n["what"] for n in c.view()["notes"]] == ["참고 사항이 적혀 있다."]
    s = c.do("edit", [{"do": "leave", "rows": [5]}, {"do": "col", "col": "D", "as": "skip"}])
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


TESTS = [t_setup, t_judge, t_lock, t_undo, t_carry, t_talk, t_before, t_empty, t_parent]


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
        out = list(ex.map(one, TESTS))
    for t, err in out:
        print("실패" if err else "통과", "·", (t.__doc__ or t.__name__).split("\n")[0], *([err] if err else []))
    bad = sum(bool(e) for _t, e in out)
    print(f"{len(out) - bad}/{len(out)}, LLM의 답은 가짜다")
    return int(bool(bad))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
