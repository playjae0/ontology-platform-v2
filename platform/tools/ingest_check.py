# -*- coding: utf-8 -*-
"""문서 인입의 서버 쪽 시험 — 레포의 샘플 층과 지어낸 표로 본다. 양식 등록의 답은 가짜다(`register_fake.py`). 읽기와 넣기는 엔진을 실제로 돌리고, LLM은 부르지 않는다.

    python platform/tools/ingest_check.py [이름의 일부 ...]      적으면 그 시험만
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_check as PC  # noqa: E402
import register_check as RC  # noqa: E402
import ingesting as IG  # noqa: E402
import schemas  # noqa: E402
import service as SV  # noqa: E402
from main_view import Main  # noqa: E402

DOC = "점검표.xlsx"
HEAD = RC.ROWS[:2]


class Case:
    """양식 하나를 확정한 프로젝트. 만드는 데 오래 걸려 한 번 만들어 복사해 쓴다."""
    base = None

    def __init__(self, root, rows):
        shutil.copytree(Case.base, root / "p")
        self.p = PC.PJ.Project(root / "p", PC.system, PC.env_of(None), live=None, repo=PC.ROOT)
        self.i = IG.Ingest(self.p)
        self.i.add(DOC, RC.xlsx([*HEAD, *rows], ["표지"]))
        self.v = self.view()

    @staticmethod
    def make(root):
        c = RC.Case(root)
        c.do("judge")
        c.do("confirm")
        Case.base = root / "p"
        i = IG.Ingest(c.p)
        i.add(DOC, RC.xlsx([*HEAD, ["노칭", "폭", "1", None]], ["표지"]))
        Case.tree = i.view(DOC)["tree"]
        i.drop(DOC)

    def view(self):
        self.v = self.i.view(DOC)
        return self.v

    def do(self, act, *a):
        getattr(self.i, act)(DOC, *a)
        return self.view()

    def key(self, name):
        return next(x["key"] for x in self.v["names"] if x["surface"] == name)

    def graph(self):
        g = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((self.p.state / "data").glob("*/graph.json"))]
        return [n for x in g for n in x["nodes"].values()], [e for x in g for e in x["edges"]]

    def files(self):
        return {str(f.relative_to(self.p.root)): f.read_bytes() for d in ("state/layers", "state/data", "state/registry", "draft") for f in (self.p.root / d).rglob("*") if f.is_file() and f.suffix != ".lock"}


def seeds(c, depth):
    return [t for t in c.v["tree"] if t["depth"] == depth]


def t_read(root):
    """읽기만 해서는 아무것도 바뀌지 않는다. 골격에 있는 이름은 묻지 않고, 없는 이름만 행과 함께 보인다."""
    c = Case(root, [["노칭", "버 높이", "12", None], ["처음 보는 공정", "폭", "80", None], ["처음 보는 공정", "길이", "90", None]])
    was = c.files()
    c.i.save(DOC, {**c.i.load(DOC), "read": None})
    v = c.view()
    assert c.files() == was, "읽기만 했는데 상태가 바뀌었다"
    assert [(x["surface"], x["rows"]) for x in v["names"]] == [("처음 보는 공정", [4, 5])], v["names"]
    assert v["count"] == {"rows": 3, "in": 1, "hold": 2, "out": 0, "names": 1, "todo": 0, "empty": 0} and not v["put"], v["count"]
    a = v["layout"]
    c.i.add("밀림.xlsx", RC.xlsx([["지어낸 제목"], [], *HEAD, ["노칭", "폭", "80", None]], ["표지"]))        # 앞에 두 행이 더 있는 같은 양식
    b = c.i.view("밀림.xlsx")
    ms = {x["col"]: [(m["as"], m["name"], m.get("to")) for m in x["ms"]] for x in a["cols"]}
    assert a["header"] == [2, 2] and ms == {"A": [("coord", "process_ref", None)], "B": [("kind", "Property", None)], "C": [("text", "", "B")], "D": []}, ms
    assert a["edges"] == [{"a": "공정", "rel": "has_property", "b": "B"}] and v["rows"][0]["v"] == {"item": "버 높이", "spec": "12"}, (a["edges"], v["rows"][0])
    assert a["top"] == 2 and a["skip"] == ["D"] and b["layout"] == {**a, "top": 4, "header": [4, 4]} and [r["row"] for r in b["rows"]] == [5], (a, b["layout"], b["no"])


def t_put(root):
    """맞는 행만 들어가고 나머지는 보류로 남는다. 센 수는 그래프와 같고, 이어서 정하면 남은 행도 들어간다."""
    c = Case(root, [["노칭", "버 높이", "12", None], ["새공정가", "폭", "80", None], ["새공정나", "길이", "90", None], ["새공정다", "두께", "70", None]])
    n0 = len(c.graph()[0])
    v = c.do("put")
    r = v["put"]["result"]
    assert r["in"] == [3] and r["left"] == [4, 5, 6], r
    ns, _es = c.graph()
    assert len(ns) == n0 + 1 == n0 + sum(r["nodes"].values()), (n0, len(ns), r)
    top = seeds(c, 0)[0]["id"]
    c.do("pick", [c.key("새공정가")], "new", top)
    c.do("pick", [c.key("새공정나")], "out")
    v = c.do("put")
    r = v["put"]["result"]
    assert r["in"] == [3, 4] and r["left"] == [5, 6], r
    new = next(n for n in c.graph()[0] if n["canonical"].endswith("새공정가") and n["category"] == "Process")
    assert new["status"] == "auto", "새 공정이 골격에 바로 올라갔다"
    assert {x["surface"]: x["kind"] for x in v["names"]} == {"새공정나": "out", "새공정다": "name"} and v["count"]["todo"] == 0, v["names"]


def t_main(root):
    """메인의 수는 그래프와 같다. 종류 → 노드 → 값과 관계로 내려가고, 관계의 수는 두 끝의 종류가 맞는 것만 센다. 읽기만 한다."""
    c = Case(root, [["노칭", "버 높이", "12", None]])
    c.do("put")
    before = c.files()
    m = Main(c.p, c.i, SV.Map())
    v, (ns, es) = m.view(), c.graph()
    assert v["ready"] and v["counts"]["nodes"] == len(ns) and v["counts"]["edges"] == len(es) == sum(x["n"] for x in v["lines"]) and v["counts"]["docs"] == 1, v["counts"]
    assert {k["name"]: k["n"] for k in v["kinds"]}["Property"] == 1 and all(k["layer"] for k in v["kinds"]), v["kinds"]
    line = next(x for x in v["lines"] if x["dst"] == "Property" and x["n"])
    assert line["n"] == 1 and all(x["n"] == 0 for x in v["lines"] if x["src"] not in ("Process",) and x["dst"] == "Property"), v["lines"]
    rows = m.nodes("Property")
    assert rows["total"] == 1 and [x["name"] for x in rows["rows"]] == ["버 높이"] and m.nodes("Property", "버")["total"] == 1 and not m.nodes("Property", "없는")["total"] and m.nodes(None)["total"] == len(ns), rows
    n = m.node(rows["rows"][0]["id"])
    assert n["kind"] == "Property" and [a["value"] for a in n["texts"]] == ["12"] and n["n_in"] == 1 and n["in"][0]["name"] == "노칭" and "점검표" in n["texts"][0]["from"][0], n
    p = m.pairs(line["src"], line["rel"], "Property")
    assert p["total"] == 1 and p["rows"][0]["b"]["name"] == "버 높이" and p["rows"][0]["a"]["name"] == "노칭" and m.node(p["rows"][0]["a"]["id"])["n_out"] >= 1, p
    assert PC.refused(lambda: m.node("없는것")) and PC.refused(lambda: m.ask("몇 개야?")) and c.files() == before


def t_empty(root):
    """공정 칸이 빈 행은 들어갈 행으로 세지 않는다. 문서의 공정을 정하면 이미 넣은 문서도 그 행이 들어갈 행이 되고 「다시 넣기」가 켜진다(넣기까지는 LLM이 있어야 한다)."""
    top = next(t["id"] for t in Case.tree if t["depth"] == 0 and sum(x["up"] == t["id"] for x in Case.tree) >= 4)
    some = [t["name"] for t in Case.tree if t["up"] == top][:4]
    c = Case(root, [[None, "버 높이", "12", None], *([x, y, "80", None] for x, y in zip(some, ("폭", "길이", "두께", "각도")))])
    assert c.v["count"]["in"] == 4 and c.v["count"]["empty"] == c.v["count"]["hold"] == 1, c.v["count"]
    v = c.do("put")
    assert v["put"]["result"]["in"] == [4, 5, 6, 7] and v["count"]["todo"] == 0, v["put"]
    v = c.do("coord", top)
    assert v["count"]["in"] == 5 and v["count"]["todo"] == 1, v["count"]


def t_learn(root):
    """「같은 공정」으로 정한 이름은 준비 화면에서 다시 적용해도 남고, 다음 문서에서는 묻지 않는다."""
    c = Case(root, [["엔씨라인", "버 높이", "12", None]])
    to = next(t["id"] for t in c.v["tree"] if "노칭" in [t["name"], *t["aliases"]])
    c.do("pick", [c.key("엔씨라인")], "same", to)
    v = c.do("put")
    assert v["put"]["result"]["in"] == [3] and not v["names"], v["put"]
    assert not c.p.view()["dirty"], "넣고 나니 준비 화면에 고친 것이 있다고 나온다"
    key = next(k for k in c.p.items() if k.startswith("skeleton:"))
    c.p.save(key, c.p.items()[key].rstrip() + "\n\n")
    c.p.apply(c.p.check()["sha"])
    c.i.add("둘째.xlsx", RC.xlsx([*HEAD, ["엔씨라인", "폭", "80", None]], ["표지"]))
    assert not c.i.view("둘째.xlsx")["names"], "다시 적용하니 정한 이름이 사라졌다"


def t_undo(root):
    """방금 넣은 것을 되돌리면 그래프, 골격, 초안이 넣기 전과 똑같다. 정한 이름은 남는다. 그 뒤에 바뀐 것이 있으면 되돌리지 않는다."""
    c = Case(root, [["엔씨라인", "버 높이", "12", None], ["새공정가", "폭", "80", None]])
    was = c.files()
    c.do("pick", [c.key("엔씨라인")], "same", next(t["id"] for t in c.v["tree"] if "노칭" in [t["name"], *t["aliases"]]))
    assert c.do("put")["undo"] and c.files() != was
    v = c.do("undo")
    assert c.files() == was, [k for k in was if c.files().get(k) != was[k]]
    assert not v["put"] and not v["undo"] and v["count"]["todo"] == 1, v["count"]
    assert c.do("put")["put"]["result"]["in"] == [3], "되돌린 뒤 다시 넣으니 정한 이름이 빠졌다"
    c.p.apply(c.p.check()["sha"])
    assert not c.view()["undo"] and PC.refused(lambda: c.i.undo(DOC))


def t_fail(root):
    """넣다가 실패하면 넣기 전과 똑같다."""
    c = Case(root, [["엔씨라인", "버 높이", "12", None]])
    c.do("pick", [c.key("엔씨라인")], "same", seeds(c, 0)[0]["id"])
    d = c.i.load(DOC)
    d["picks"]["없는 것"] = {"do": "same", "to": "없는 공정", "surface": "아무거나", "up": None, "kind": "name", "why": ""}
    d["read"]["names"].append({"key": "없는 것", "kind": "name", "surface": "아무거나", "rows": [], "up": None, "groups": []})
    c.i.save(DOC, d)
    was = c.files()
    assert "아무거나" in PC.refused(lambda: c.i.put(DOC))
    assert c.files() == was and not (c.p.root / "applying.json").exists(), "실패했는데 바뀐 것이 남았다"


def t_guard(root):
    """맞는 양식이 없으면 넣지 않는다. 원본은 덮어쓰지 않는다. 골격에 없는 곳을 고를 수 없다."""
    c = Case(root, [["새공정가", "버 높이", "12", None]])
    assert PC.refused(lambda: c.i.add(DOC, RC.xlsx([*HEAD, ["노칭", "x", "1", None]], ["표지"])))
    assert PC.refused(lambda: c.i.pick(DOC, [c.key("새공정가")], "same", "없는 공정"))
    deep = max(c.v["tree"], key=lambda t: t["depth"])
    assert "더 만들 수 없습니다" in PC.refused(lambda: c.i.pick(DOC, [c.key("새공정가")], "new", deep["id"]))
    c.i.add("다른양식.xlsx", RC.xlsx([["이름", "나이"], ["가", "1"]]))
    v = c.i.view("다른양식.xlsx")
    assert v["no"] and "python" not in v["no"]["raw"] and not v["form"] and PC.refused(lambda: c.i.put("다른양식.xlsx")), v["no"]
    c.i.drop("다른양식.xlsx")
    c.i.add("빈칸.xlsx", RC.xlsx([*HEAD, [None, "폭", "1", None], ["노칭", "길이", "2", None]], ["표지"]))      # 등록 때보다 빈 칸이 크게 많다
    v = c.i.view("빈칸.xlsx")
    assert "많이 달라" in v["no"]["why"] and "python" not in v["no"]["raw"] and PC.refused(lambda: c.i.put("빈칸.xlsx")), v["no"]
    c.i.drop("빈칸.xlsx")
    assert c.i.docs() == [DOC]


def t_talk(root):
    """코파일럿의 안은 사람이 받아야 정해진다. 골격에 없는 번호를 댄 안은 버린다(가짜 답)."""
    c = Case(root, [["새공정가", "버 높이", "12", None], ["새공정나", "폭", "80", None]])
    IG.llm.ready = lambda _p: True
    IG.llm.ask = lambda *_a, **_k: {"answer": "안입니다.", "picks": [{"no": 1, "do": "new", "to": "1", "why": "가"}, {"no": 2, "do": "same", "to": "99999", "why": "나"}]}
    v = c.do("ask", "추천해 줘")
    assert not v["picks"] and list(v["chat"][-1]["edit"]["picks"]) == [c.key("새공정가")], v["chat"][-1]
    v = c.do("answer", True)
    assert v["picks"][c.key("새공정가")]["do"] == "new" and v["chat"][-1]["edit"]["state"] == "done"


def t_variant(root):
    """맞는 양식이 없으면 등록한 양식을 가까운 순서로 모두 보인다. 변형으로 등록하고 오면 다시 올리지 않아도 읽고, 넣은 뒤에는 그 변형을 거둘 수 없다."""
    c = Case(root, [["노칭", "버 높이", "12", None]])
    c.i.add(RC.V, RC.xlsx(RC.VROWS, ["표지"]))
    v = c.i.view(RC.V)
    assert not v["form"] and [(x["dt"], x["sheet"], x["hit"]) for x in v["no"]["near"]] == [("점검표", "표", 0)] and "규격" in v["no"]["near"][0]["gone"], v["no"]
    f = root / "fake.json"
    f.write_text(json.dumps({**RC.FAKE, **RC.VMAP}, ensure_ascii=False), encoding="utf-8")
    env = c.p.env_of
    c.p.env_of = lambda s: {**env(s), "REGISTER_FAKE": str(f)}
    r = RC.RG.Register(c.p)
    r._need_llm = lambda: None
    r.take(RC.V, "점검표", "표")
    a = r.view(RC.V)
    assert a["back"] and a["form"] == {"sheet": "표", "layer": "process", "kind": "점검표", "base": "점검표"} and not a["state"], a["form"]
    r.setup(RC.V, "표", "", "", "점검표")
    r.judge(RC.V)
    r.edit(RC.V, [{"do": "role", "field": "spec", "cols": ["E"]}])
    r.confirm(RC.V)
    v = c.i.view(RC.V)
    assert v["form"]["dt"] == "점검표" and v["count"]["rows"] == 2 and v["count"]["in"] == 2 and next(x for x in v["layout"]["cols"] if x["col"] == "E")["ms"][0]["to"] == "C", (v["no"], v["count"])
    c.i.add("다음달.xlsx", RC.xlsx([*RC.VROWS[:2], ["1", "노칭", "폭", "다", "80"]], ["표지"]))
    assert c.i.view("다음달.xlsx")["count"]["in"] == 1, "header가 같은 다음 문서를 읽지 못했다"
    c.i.put(RC.V)
    t = schemas.view(c.p, r, c.i)["types"]
    at = {x["field"]: {k: [y["head"] for y in v] for k, v in x["at"].items()} for x in t[0]["roles"]}
    assert len(t) == 1 and [f["variant"] for f in t[0]["forms"]] == [False, True] and at["spec"]["0"] == ["규격"] and at["spec"]["1"] and at["spec"]["1"] != ["규격"], (t[0]["forms"], at)
    assert [x["must"] for x in t[0]["roles"] if x["field"] == "item"] == [True] and {d["name"]: d["form"] for d in t[0]["docs"]} == {DOC: "표본.xlsx", RC.V: RC.V, "다음달.xlsx": RC.V}, t[0]["docs"]
    assert "넣은 문서" in PC.refused(lambda: r.unconfirm(RC.V))


def t_ahead(root):
    """넣기 전에 이름마다 새로 만드는지, 있던 것에 합치는지, LLM이 견줄지를 값의 차이와 함께 보인다. 저절로 맞춘 공정과 빈 칸, 등록할 때의 열도 보인다."""
    m = RC.FAKE["map"]
    r = RC.Case(root, map={**m, "fields": [m["fields"][0], RC.field("spec", "attribute", attach_to_field="item", attr_name="규격")]})
    r.do("judge")
    r.do("confirm")
    i = IG.Ingest(r.p)
    i.add(DOC, RC.xlsx([*HEAD, ["노칭", "버 높이", "12", None]], ["표지"]))
    v = i.view(DOC)
    tree = {t["id"]: t for t in v["tree"]}
    assert "노칭" in [tree[v["rows"][0]["at"]]["name"], *tree[v["rows"][0]["at"]]["aliases"]] and [x["do"] for x in v["rows"][0]["pre"]] == ["new"], v["rows"]
    i.put(DOC)
    v = i.view(DOC)
    assert [x["do"] for x in v["rows"][0]["pre"]] == ["mine"] and v["later"] == [], v["rows"]
    i.add("둘째.xlsx", RC.xlsx([*HEAD, ["노칭", "버 높이", "15", None], ["노칭", "버의 높이", "12", None], ["노칭", "버 높이", None, None], ["처음 보는 공정", "폭", "1", None], ["노칭", None, "3", None]], ["표지"]))
    was = {f: f.read_bytes() for f in (r.p.state / "data").rglob("*.json")}
    v = i.view("둘째.xlsx")
    assert was == {f: f.read_bytes() for f in (r.p.state / "data").rglob("*.json")}, "미리 보기만 했는데 그래프나 보류 목록이 바뀌었다"
    a, b, c, d, e = v["rows"]
    assert e["bare"] and "B" in e["nil"] and v["count"]["in"] == 3 and v["count"]["hold"] == 2, (e, v["count"])
    assert a["pre"][0]["do"] == "in" and a["pre"][0]["docs"] == ["점검표"] and a["pre"][0]["diff"] == [{"name": "규격", "old": "12", "new": "15"}], a
    assert b["pre"][0]["do"] == "ask" and [x["name"] for x in b["pre"][0]["near"]] == ["버 높이"] and b["pre"][0]["near"][0]["has"] == {"규격": "12"}, b
    assert c["pre"][0]["diff"] == [] and c["nil"] == ["C"] and a["nil"] == [] and d["at"] is None and d["key"] and not d["pre"], (c, d)
    assert [x["was"] for x in v["layout"]["cols"]][:3] == ["A", "B", "C"] and v["layout"]["sample"] == "표본.xlsx", v["layout"]


def t_decide(root):
    """확실하지 않은 이름은 합치거나 따로 둔다. 하나씩 되돌릴 수 있고, 넣은 것을 되돌리면 함께 되돌아간다. 견줄 수 없는 것과는 합치지 않는다(물음은 지어서 넣었다)."""
    top = next(t["id"] for t in Case.tree if sum(x["up"] == t["id"] for x in Case.tree) >= 2)
    some = [t["name"] for t in Case.tree if t["up"] == top][:2]
    c = Case(root, [[some[0], "버 높이", "12", None], [some[1], "버의 높이", "12", None]])
    was = c.files()
    c.do("put")
    g, q = c.p.state / "data" / "process" / "graph.json", c.p.state / "data" / "review_queue.json"
    data = json.loads(g.read_text(encoding="utf-8"))
    a, b = (next(n for n in data["nodes"].values() if n.get("base_name") == x) for x in ("버 높이", "버의 높이"))
    b.update(scope=a["scope"], canonical=a["canonical"].replace("버 높이", "버의 높이"))
    g.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    q.write_text(json.dumps([*json.loads(q.read_text(encoding="utf-8")), {"kind": "uncertain_match", "doc_id": "점검표", "reason": "", "payload": {
        "node_id": b["id"], "canonical": b["canonical"], "surface": "버의 높이", "provenance": b["provenance"][0], "layer": "process"}}], ensure_ascii=False), encoding="utf-8")
    c.i.last.write_text(json.dumps({**json.loads(c.i.last.read_text(encoding="utf-8")), "print": c.i._print()}), encoding="utf-8")
    v = c.view()
    assert [(x["name"], x["row"], [y["name"] for y in x["near"]]) for x in v["later"]] == [("버의 높이", 4, ["버 높이"])] and v["undo"], v["later"]
    assert "확실하지 않은" in v["guide"]["now"] and PC.refused(lambda: c.i.decide(DOC, b["id"], "없는 것"))
    before, n0 = c.files(), sum("canonical" in n and "merged_into" not in n for n in c.graph()[0])
    v = c.do("decide", b["id"], a["id"])
    assert not v["later"] and v["undo"] and "합침" in v["back"] and sum("canonical" in n and "merged_into" not in n for n in c.graph()[0]) == n0 - 1, v["later"]
    v = c.do("back")
    assert c.files() == before and len(v["later"]) == 1 and v["undo"] and not v["back"]
    v = c.do("decide", b["id"], None)
    assert not v["later"] and "다른 것" in v["back"] and next(n for n in c.graph()[0] if n["id"] == b["id"])["status"] == "confirmed"
    v = c.do("undo")
    assert c.files() == was and not v["put"] and not v["back"], "넣은 것을 되돌렸는데 그 뒤에 정한 것이 남았다"


def t_folder(root):
    """폴더는 목록만 나눈다: 이름을 바꾸고 지워도 문서는 남고, 읽어 둔 것과 원본은 그대로다."""
    c = Case(root, RC.ROWS[2:4])
    i, at = c.i, lambda: {d["name"]: d["at"] for d in c.i.view()["docs"]}
    was, raw = i._print(), (i.raw / DOC).read_bytes()
    i.folder("new", to="  가  나 ")
    assert i.view()["folders"] == ["가 나"] and PC.refused(lambda: i.folder("new", to="가 나")) and PC.refused(lambda: i.folder("new", to=" "))
    assert PC.refused(lambda: i.folder("move", to="없는 폴더", docs=[DOC])) and PC.refused(lambda: i.folder("move", to="가 나", docs=["없는 문서.xlsx"]))
    i.folder("move", to="가 나", docs=[DOC])
    i.folder("name", of="가 나", to="다")
    assert at() == {DOC: "다"} and i.view()["folders"] == ["다"]
    i.add("둘째.xlsx", RC.xlsx([*HEAD, *RC.ROWS[2:3]], ["표지"]), "다")
    assert at()["둘째.xlsx"] == "다"
    i.drop("둘째.xlsx")
    assert "둘째.xlsx" not in i.folders()["at"]
    i.folder("new", of="다", to="라")
    i.folder("new", of="다/라", to="마")
    i.folder("new", to="바")
    i.folder("move", to="다/라/마", docs=[DOC])
    assert PC.refused(lambda: i.folder("new", of="다", to="라")) and PC.refused(lambda: i.folder("new", to="사/아")) and PC.refused(lambda: i.folder("nest", of="다", to="다/라"))
    i.folder("nest", of="다/라", to="바")
    i.folder("name", of="바", to="하")
    assert i.view()["folders"] == ["다", "하", "하/라", "하/라/마"] and at() == {DOC: "하/라/마"}, i.folders()
    i.folder("nest", of="하/라/마")
    assert at() == {DOC: "마"}
    i.folder("nest", of="마", to="하/라")
    i.folder("drop", of="하/라")
    assert i.view()["folders"] == ["다", "하"] and at() == {DOC: "하"}, i.folders()       # 문서는 바로 위 폴더로 간다
    i.folder("drop", of="하")
    assert at() == {DOC: ""} and i._print() == was and (i.raw / DOC).read_bytes() == raw
    line = i.view()["docs"][0]
    assert line["form"] and not line["need"] and line["put"] is None and line["up"], line


def t_first(root):
    """등록한 양식이 하나도 없어도 문서를 올리고, 거기서 양식 등록으로 이어진다. 목록에는 등록이 필요하다고 나온다."""
    r = RC.Case(root, ready=False)
    i = IG.Ingest(r.p)
    assert "올려" in i.view()["guide"]["now"]
    i.add(DOC, RC.xlsx([*HEAD, ["노칭", "버 높이", "12", None]], ["표지"]))
    v = i.view(DOC)
    assert not v["form"] and v["no"]["near"] == [] and i.view()["docs"][0]["need"] and PC.refused(lambda: i.put(DOC)), v["no"]
    r.r.take(DOC)
    assert r.r.view(DOC)["back"] and not r.r.view(DOC)["form"].get("base")


def t_prose(root):
    """산문: 목차의 고침과 자르기는 엔진으로 하고(LLM 없음), 정한 것은 잠기고, 되돌리면 앞의 조각이 그대로 나온다. LLM의 답 자리에는 지어낸 목차를 넣는다."""
    c = Case(root, [["노칭", "폭", "80", None]])
    name, I = "글.xlsx", c.i
    body = lambda k: [[f"{k}에 대한 지어낸 설명 {i}번째 줄이다. 길이를 채우려고 조금 길게 적는다."] for i in range(3)]                  # noqa: E731
    rows = [["1. 가장치"], ["1.1 가하나"], *body("가하나"), ["1.2 가둘"], *body("가둘"), ["2. 나장치"], ["2.1 나하나"], *body("나하나"), ["2.2 나둘"], *body("나둘"), ["확인란"]]
    I.add(name, RC.xlsx(rows, []))
    v = I.view(name)
    assert v["no"] and v["no"]["like"] != "table" and not v.get("prose"), v["no"]
    sheet = I.grid(name)["sheets"][0]["name"]
    H = lambda r, up, cut: {"row": r, "up": up, "role": "node", "name": None, "cut": cut}                                           # noqa: E731
    tree = {"head": None, "ignore": [19], "heads": [H(1, None, False), H(2, 1, True), H(6, 1, True), H(10, None, False), H(11, 10, True), H(15, 10, True)]}
    real = I.work

    def work(act, n, **kw):
        if act == "sheets":
            return {"sheets": [{"name": sheet, "role": "read", "sure": True, "why": None}]}
        if act == "outline":
            return {"lines": [], "why": {}, **real("change", n, tool=kw["tool"], log=kw["log"], sheet=sheet, tree=tree, ops=[], more=[])}
        return real(act, n, **kw)
    I.work, I.prose._llm = work, lambda: None
    was = c.files()
    I.prose.start(name)
    I.prose.outline(name, sheet)
    S = lambda: I.view(name)["prose"]["read"][sheet]                                                                               # noqa: E731
    a = S()
    cut = lambda s: [(p["from"], p["to"], p["path"]) for p in s["pieces"]]                                                         # noqa: E731
    assert cut(a) == [(3, 5, [1, 2]), (7, 9, [1, 6]), (12, 14, [10, 11]), (16, 18, [10, 15])], cut(a)
    I.prose.edit(name, sheet, [{"do": "cutlevel", "level": 1}])
    b = S()
    assert [p[2] for p in cut(b)] == [[1], [10]] and [x["on"] for x in b["cuts"]] == [True, False], cut(b)
    I.prose.edit(name, sheet, [{"do": "split", "row": 1}])                                                                     # 조각 하나만 나누고, 다시 합친다
    assert [p[2] for p in cut(S())] == [[1, 2], [1, 6], [10]], cut(S())
    I.prose.edit(name, sheet, [{"do": "join", "row": 6}])
    assert cut(S()) == cut(b)
    bad(lambda: I.prose.edit(name, sheet, [{"do": "join", "row": 1}]), "더 합칠 수 없습니다")
    bad(lambda: I.prose.edit(name, sheet, [{"do": "split", "row": 2}]), "더 나눌 수 없습니다")
    I.prose.undo(name, sheet)
    I.prose.undo(name, sheet)
    rng = lambda: [(p["from"], p["to"], p["path"], p["span"]) for p in S()["pieces"]]                                             # noqa: E731
    I.prose.edit(name, sheet, [{"do": "span", "row": 8, "to": 4}])                                                                # 줄로 정한 조각: 거꾸로 끌어도 같고, 앞뒤는 따로 남는다
    assert rng() == [(2, 3, [1], False), (4, 8, [1], True), (9, 9, [1], False), (11, 18, [10], False)] and set(S()["changed"]) == {4, 5, 6, 7, 8}, rng()
    I.prose.edit(name, sheet, [{"do": "span", "row": 6, "to": 9}])                                                                # 겹치면 앞의 것이 풀린다. 고른 줄 모두의 위 제목이 경로다
    assert rng()[1] == (7, 9, [1, 6], True) and len(S()["tree"]["spans"]) == 1, rng()
    I.prose.edit(name, sheet, [{"do": "unspan", "row": 7}])
    assert cut(S()) == cut(b)
    I.prose.edit(name, sheet, [{"do": "cut", "row": 15, "on": True}])                                                             # 큰 조각 안의 제목에서도, 본문 줄에서도 그 줄부터 새 조각이 된다
    assert rng() == [(2, 9, [1], False), (11, 14, [10], False), (16, 18, [10, 15], True)], rng()
    I.prose.edit(name, sheet, [{"do": "cut", "row": 17, "on": True}])
    assert rng()[2:] == [(16, 16, [10, 15], True), (17, 18, [10, 15], True)], rng()
    for _ in range(5):
        I.prose.undo(name, sheet)
    I.prose.edit(name, sheet, [{"do": "body", "row": 6}, {"do": "unskip", "row": 19}])
    assert 6 not in {h["row"] for h in S()["tree"]["heads"]} and cut(S())[-1][1] == 19, cut(S())
    for ops, say in (([{"do": "up", "row": 2, "up": 11}], "앞에 있는 제목"), ([{"do": "cut", "row": 3, "on": False}], "제목이 아니라서"), ([{"do": "role", "row": 999, "role": "node"}], "없습니다")):
        bad(lambda: I.prose.edit(name, sheet, ops), say)
    I.prose.undo(name, sheet)
    assert cut(S()) == cut(b)
    I.prose.edit(name, sheet, [{"do": "skip", "row": 10}])                                                                       # 제목을 빼면 그 아래 글도 함께
    assert [p[2] for p in cut(S())] == [[1]] and S()["tree"]["ignore"] == list(range(10, 20)), S()["tree"]
    I.prose.undo(name, sheet)
    I.prose.undo(name, sheet)
    assert cut(S()) == cut(a) and S()["undo"] == 0
    I.prose.fix(name, sheet, True)
    bad(lambda: I.prose.edit(name, sheet, [{"do": "cutlevel", "level": 1}]), "다시 고치기")
    bad(lambda: I.prose.stop(name), "정한 목차")
    assert I.line(name)["prose"] == {"all": 1, "ok": 1} and c.files() == was, "산문을 읽고 고쳤는데 골격이나 등록부가 바뀌었다"
    one = lambda i, v: {"id": i, "sheet": sheet, "from": 3, "to": 5, "row": 3, "kind": "item", "name": "폭", "cat": "Property", "value": v, "own": None, "bad": ["붙을 대상을 찾지 못했습니다."]}      # noqa: E731
    says = [[one("a", "80"), one("b", "90")], [one("b", "90")]]                                                                   # 뽑기의 답 자리에는 지어낸 것을 넣는다
    I.work = lambda act, n, **kw: {"items": copy.deepcopy(says.pop(0)), "rels": [], "failed": [], "left": [], "takes": {}, "spent": {}} if act == "extract" else work(act, n, **kw)
    got, lay = lambda: I.view(name)["prose"]["got"], next(iter(I.P.kinds()))                                                       # noqa: E731
    bad(lambda: I.prose.extract(name, "없는 층", {}), "정보층")
    I.prose.extract(name, lay, {})
    I.prose.mend(name, "a", {"name": "너비", "value": "80", "own": "가하나"})
    I.prose.mend(name, "b", {"drop": True})
    a, b = got()["items"]
    assert (a["name"], a["was"]["name"], a["bad"], b["drop"]) == ("너비", "폭", [], True) and not got()["old"], got()
    I.prose.extract(name, lay, {})                                                                                                # 다시 뽑아도 사람이 고친 것은 남는다
    assert {x["id"]: (x["name"], x.get("drop")) for x in got()["items"]} == {"a": ("너비", None), "b": ("폭", True)}, got()
    I.prose.mend(name, "b", None)
    assert "drop" not in next(x for x in got()["items"] if x["id"] == "b")
    I.prose.fix(name, sheet, False)
    bad(lambda: I.prose.extract(name, lay, {}), "먼저 모든 시트")
    I.prose.edit(name, sheet, [{"do": "cutlevel", "level": 1}])
    assert got()["old"], "조각이 바뀌었는데 뽑은 것이 그대로 쓰인다"
    I.prose.fix(name, sheet, False)
    bad(lambda: I.image(name, "img_001"), "없는 그림")
    I.prose.stop(name)
    assert I.view(name)["no"], "산문을 그만두면 처음으로 돌아간다"


def bad(fn, say):
    try:
        fn()
    except IG.Refused as e:
        assert say in str(e), e
    else:
        raise AssertionError(f"막아야 하는 일이 되었다: {say}")


TESTS = [t_prose, t_main, t_folder, t_first, t_ahead, t_decide, t_variant, t_read, t_put, t_empty, t_learn, t_undo, t_fail, t_guard, t_talk]


def main():
    def one(t):
        with tempfile.TemporaryDirectory(prefix="ingc_", ignore_cleanup_errors=True) as d:
            try:
                t(Path(d))
                return t, None
            except Exception:                                             # noqa: BLE001
                import traceback
                return t, traceback.format_exc()
    with tempfile.TemporaryDirectory(prefix="ingb_", ignore_cleanup_errors=True) as d:
        Case.make(Path(d))
        with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
            out = list(ex.map(one, [t for t in TESTS if not sys.argv[1:] or any(a in t.__name__ for a in sys.argv[1:])]))
    for t, err in out:
        print("실패" if err else "통과", "·", (t.__doc__ or t.__name__).split("\n")[0], *([err] if err else []))
    bad = sum(bool(e) for _t, e in out)
    print(f"{len(out) - bad}/{len(out)}, 등록과 코파일럿의 답은 가짜다")
    return int(bool(bad))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
