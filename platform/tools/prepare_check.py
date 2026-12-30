# -*- coding: utf-8 -*-
"""준비 화면의 서버 쪽 시험 — 레포의 샘플 층을 임시 프로젝트에 넣어 본다. LLM은 부르지 않는다(말로 고치기는 가짜 답으로 본다).

    python platform/tools/prepare_check.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "platform" / "backend"))
import llm  # noqa: E402
import project as PJ  # noqa: E402
import service  # noqa: E402
from service import env_of  # noqa: E402
from engine import system  # noqa: E402

L = ROOT / "layers"
T = {k: (L / p).read_text(encoding="utf-8") for k, p in
     {"common": "common.json", "process": "process/config.json", "quality": "quality/config.json", "skeleton": "process/skeleton.json"}.items()}


def make(root, live=None):
    return PJ.Project(root, system, env_of(None), live=live, repo=ROOT)


def put(p, *names, **texts):
    return p.add([{"name": n, "text": T[n]} for n in names] + [{"name": n, "text": t} for n, t in texts.items()])


def refused(fn):
    try:
        fn()
    except PJ.Refused as e:
        return str(e)
    return None


def t_missing(root):
    """빠진 파일이 있으면 막고, 엔진이 common.json을 만들어 넘어가지 않는다."""
    p = make(root)
    assert p.view()["guide"]["target"] == "drop"
    put(p, "process", "quality", "skeleton")
    c = p.check()
    assert not c["ok"] and [s["key"] for s in c["stops"]] == ["common"], c
    assert refused(lambda: p.apply(c["sha"])) and not (p.state / "layers").exists()
    p.drop("skeleton:process")
    put(p, "common")
    assert [s["key"] for s in p.check()["stops"]] == ["skeleton:process"]


def t_apply(root):
    """골격을 먼저 넣어도 제 층에 붙고, 적용한 것이 다시 켜도 남고, 사라질 것을 미리 보인다."""
    p = make(root)
    put(p, "skeleton")
    assert "skeleton:?" in p.items()
    put(p, "common", "quality", "process")
    assert set(p.items()) == {"common", "config:process", "config:quality", "skeleton:process"}
    c = p.check()
    assert c["ok"], c["stops"]
    f = p.apply(c["sha"])
    assert f == {k: c["preview"][k] for k in f}, "미리 본 수와 적용한 수가 다르다"
    g = json.loads((p.state / "data/process/graph.json").read_text(encoding="utf-8"))
    assert f["nodes"]["Process"] == sum(n["category"] == "Process" for n in g["nodes"].values()) > 0
    p2 = make(root)                                                       # 서버를 다시 켬
    v = p2.view()
    assert v["applied"] == f and not v["dirty"] and v["guide"]["target"] == "facts"
    sk = json.loads(p2.items()["skeleton:process"])
    gone = PJ._names(PJ.draft_text.tree({"TREE": sk["TREE"][-1:], "ALIASES": {}}))[-1]

    def cut(x):
        return [({k: cut(v) if isinstance(v, list) else v for k, v in i.items()} if isinstance(i, dict) else i) for i in x if i != gone]
    sk["TREE"] = cut(sk["TREE"])
    sk["ALIASES"] = {k: v for k, v in sk["ALIASES"].items() if k.split("::")[-1] != gone}
    p2.save("skeleton:process", json.dumps(sk, ensure_ascii=False, indent=1))
    p3 = make(root)                                                       # 고치던 것도 남는다
    assert p3.view()["dirty"]
    c = p3.check()
    assert c["ok"] and any(x.split(" > ")[-1] == gone for x in c["preview"]["gone"]), (gone, c)
    assert p3.view()["applied"] == f, "검사만 했는데 적용된 것이 바뀌었다"
    assert c["preview"]["nodes"]["Process"] == f["nodes"]["Process"] - 1 and not c["preview"]["stay"]
    reg = p3.state / "data" / "doc_registry.json"                         # 문서가 있으면 지우지 않고 남는 것을 알린다
    keep = reg.read_text(encoding="utf-8")
    reg.write_text('{"가짜문서": {"doc_type": "x"}}', encoding="utf-8")
    d = p3.check()
    assert d["ok"] and d["preview"]["stay"] == [gone] and not d["preview"]["gone"] and d["preview"]["docs"] == 1, d
    reg.write_text(keep, encoding="utf-8")
    assert p3.check()["ok"]
    p3.save("common", p3.items()["common"] + "\n")
    assert "바뀌었습니다" in refused(lambda: p3.apply(c["sha"]))
    assert "뺄 수 없습니다" in refused(lambda: p3.drop("config:quality"))
    p3.revert()
    assert not p3.view()["dirty"]


def t_stops(root):
    """깨진 JSON은 줄을 말하고, 엔진이 거른 것은 그 항목에 붙는다."""
    p = make(root)
    put(p, "common", "quality", "process", "skeleton")
    p.save("common", T["common"].replace(",", "", 1))
    c = p.check()
    assert c["stops"][0]["key"] == "common" and c["stops"][0]["line"], c
    p.save("common", '{"parent_pairs": [1],\n"parent_pairs": [],' + T["common"].lstrip()[1:].replace('"parent_pairs"', '"x"'))
    s = p.check()["stops"][0]
    assert "두 번" in s["what"] and s["line"] == 2, s
    p.save("common", T["common"])
    sk = json.loads(T["skeleton"])
    top = next(iter(sk["TREE"][0]))
    sk["TREE"][0][top].append({"@split": "가짜"})
    p.save("skeleton:process", json.dumps(sk, ensure_ascii=False, indent=1))
    c = p.check()
    assert not c["ok"] and c["stops"][0]["key"] == "skeleton:process", c
    p.save("skeleton:process", T["skeleton"])
    cfg = json.loads(T["quality"])
    cfg["relatoins"] = []                                                 # 모르는 항목
    p.save("config:quality", json.dumps(cfg, ensure_ascii=False, indent=1))
    c = p.check()
    assert not c["ok"] and c["stops"][0]["key"] == "config:quality", c


def t_crash(root):
    """적용이 실패하거나 도중에 꺼지면 직전 상태로 돌아간다."""
    p = make(root)
    put(p, "common", "quality", "process", "skeleton")
    before = p.apply(p.check()["sha"])
    p.save("common", T["common"] + "\n")
    c = p.check()
    real, p.run = p.run, lambda a, e: (1, "") if a == ["bootstrap"] else system(a, e)
    assert "되돌렸습니다" in refused(lambda: p.apply(c["sha"]))
    p.run = real
    assert p.view()["applied"] == before and p.view()["dirty"]
    bak = sorted((p.root / "history").iterdir())[-1]
    shutil.rmtree(p.state / "layers")                                     # 적용 도중에 꺼진 모양
    (p.root / "applying.json").write_text(json.dumps({"id": bak.name}), encoding="utf-8")
    assert make(root).view()["applied"] == before


def t_input(root):
    """들여쓴 공정 목록, 못 알아본 글, 위험한 이름."""
    p = make(root)
    put(p, "process")
    r = p.add([{"name": "목록", "text": "- 가공정\n  - 가하나 (A1)\n  - 가둘\n", "kind": "skeleton"}])
    assert r["done"][0]["key"] == "skeleton:process" and PJ._names(PJ.draft_text.tree(json.loads(p.items()["skeleton:process"]))) == ["가공정", "가하나", "가둘"]
    bad = p.add([{"name": "a", "text": "{}"}, {"name": "b", "text": "{,"}, {"name": "c", "text": '{"layer":"../x"}'}, {"name": "d", "text": " "},
                 {"name": "e", "text": T["common"], "kind": "config"}])
    assert len(bad["left"]) == 5 and not bad["done"], bad
    cfg = json.loads(T["process"])
    cfg["skeleton"]["source"] = "../../밖.json"
    p.save("config:process", json.dumps(cfg, ensure_ascii=False))
    assert any("파일 이름이 올바르지" in s["what"] for s in p.check()["stops"])
    try:
        make(ROOT / "안쪽")
        raise AssertionError("레포 안 폴더를 받았다")
    except SystemExit:
        pass


def t_ask(root):
    """말로 고치기 — 안 맞는 교체는 까닭을 돌려주고 다시 시키고, 사람이 받아들여야 초안이 바뀐다(가짜 답)."""
    p = make(root, live="x")
    put(p, "common", "quality", "process", "skeleton")
    old = '"common_version": 1'
    assert T["common"].count(old) == 1
    answers = [{"answer": "안", "edits": [{"file": "common", "old": '"', "new": "'"}]},
               {"answer": "안", "edits": [{"file": "common", "old": old, "new": '"common_version": '}]},
               {"answer": "바꿀 안입니다", "edits": [{"file": "common", "old": old, "new": '"common_version": 2'}]}]
    sent = []
    keep = llm.ready, llm.ask
    llm.ready = lambda _p: True
    llm.ask = lambda _e, m, *_a: (sent.append([dict(x) for x in m]), answers[len(sent) - 1])[1]
    try:
        r = p.ask("판을 올려 줘")
        assert len(sent) == 3 and "번 나온다" in sent[1][-1]["content"] and T["common"] in json.loads(sent[0][1]["content"])["파일"]["common"]
        assert json.loads(p.items()["common"])["common_version"] == 1, "묻기만 했는데 바뀌었다"
        p.accept(r["sha"], r["after"])
        assert json.loads(p.items()["common"])["common_version"] == 2
        c = make(root, live="x").chat()                                   # 대화는 다시 켜도 남는다
        assert [m["who"] for m in c] == ["me", "ai"] and c[1]["edit"]["state"] == "done"
        answers.append({"answer": "네", "edits": []})
        p.ask("고마워")
        assert [m["content"] for m in sent[-1][1:3]] == ["판을 올려 줘", "바꿀 안입니다"], "앞 대화를 보내지 않았다"
        assert refused(lambda: p.accept(r["sha"], r["after"]))
    finally:
        llm.ready, llm.ask = keep


def t_settings(root):
    """화면 쪽 숫자는 프로젝트의 settings.json에서 바꾼다. 없는 이름과 틀린 값은 그렇다고 말한다."""
    p = make(root)
    assert p.settings()["talk_rows"] == 60
    f = p.root / "settings.json"
    f.write_text('{"talk_rows": 5}', encoding="utf-8")
    assert p.settings()["talk_rows"] == 5 and p.settings()["undo"] == 20
    for bad in ('{"talk_row": 5}', '{"talk_rows": 0}', '{"talk_rows": "5"}', "[]", "{"):
        f.write_text(bad, encoding="utf-8")
        assert refused(p.settings), bad


def t_gather(root):
    """공통 설정을 층 설정으로 옮기면 엔진이 같은 뜻으로 다시 만들고, 층 설정을 고치면 공통 설정이 따라간다."""
    p = make(root)
    com = json.loads(T["common"])
    com["null_markers"] = ["-", "없음"]
    com["categories"]["Failure"]["no_path"] = "공용 분류"
    com["categories"]["Process"]["also"] = {"Unit": ["sub", "detail"]}
    put(p, "quality", "process", "skeleton", common=json.dumps(com, ensure_ascii=False, indent=2))
    p.gather()
    e = p.chat()[-1]["edit"]
    assert e["after"]["common"] is None and "common" in p.items(), "보기만 했는데 옮겨졌다"
    p.accept(e["sha"], e["after"])
    assert "common" not in p.items() and p.chat()[-1]["edit"]["state"] == "done"
    c = p.check()
    assert c["ok"], c["stops"]
    p.apply(c["sha"])
    made = json.loads((p.state / "layers/common.json").read_text(encoding="utf-8"))
    assert PJ._shared(made) == PJ._shared(com), (PJ._shared(made), PJ._shared(com))
    v = p.view()
    assert not v["dirty"] and v["made"]["text"] and not v["need"] and v["applied"]["relations_between"] == len(com["parent_pairs"])
    q = json.loads(p.items()["config:quality"])
    q["common"]["no_path"] = {}
    q["common"]["parent_pairs"] = [{"lower": "Unit", "upper": "Process", "rel": "part_of", "src": "lower"}]   # 남의 층 것
    p.save("config:quality", json.dumps(q, ensure_ascii=False, indent=2))
    c = p.check()
    assert not c["ok"] and c["stops"][0]["key"] == "config:quality", c
    del q["common"]["parent_pairs"]
    p.save("config:quality", json.dumps(q, ensure_ascii=False, indent=2))
    c = p.check()
    assert c["ok"], c
    p.apply(c["sha"])
    made = json.loads((p.state / "layers/common.json").read_text(encoding="utf-8"))
    assert "no_path" not in made["categories"]["Failure"] and made["null_markers"] == ["-", "없음"]
    put(p, "common")
    assert any("두 곳" in s["what"] for s in p.check()["stops"])


def t_tree(root):
    """공정 나무 고치기 — 이름을 바꾸거나 옮겨도 다른 표기가 따라가고, 하나씩 되돌린다."""
    p = make(root)
    sk = {"seed_format": 3, "AXIS_LABELS": {}, "_note": "남는다", "TREE": [{"갑": [{"을": ["ㄱ", {"@unordered": "ㄴ"}]}, {"병": ["@noflow", "ㄱ", "ㄷ"]}]}],
          "ALIASES": {"갑": ["A"], "을::ㄱ": ["g1"], "병::ㄱ": ["g2"], "ㄷ": ["d"]}}
    put(p, "common", "quality", "process", s=json.dumps(sk, ensure_ascii=False, indent=2))
    k = "skeleton:process"
    cur = lambda: json.loads(p.items()[k])                                # noqa: E731
    n0 = len(json.loads((p.root / "undo.json").read_text(encoding="utf-8")))
    p.edit_tree(k, {"do": "set", "path": "0.0", "name": "을2", "aliases": ["B", " B ", ""]})
    assert cur()["ALIASES"] == {"갑": ["A"], "을2::ㄱ": ["g1"], "병::ㄱ": ["g2"], "ㄷ": ["d"], "을2": ["B"]} and cur()["_note"] == "남는다", cur()
    p.edit_tree(k, {"do": "into", "path": "0.1.1", "to": "0.0"})
    assert cur()["TREE"] == [{"갑": [{"을2": ["ㄱ", {"@unordered": "ㄴ"}, "ㄷ"]}, {"병": ["@noflow", "ㄱ"]}]}] and cur()["ALIASES"]["ㄷ"] == ["d"], cur()
    p.edit_tree(k, {"do": "add", "path": "0.0.0", "name": "새것"})
    p.edit_tree(k, {"do": "move", "path": "0.0", "by": 1})
    p.edit_tree(k, {"do": "del", "path": "0.0"})
    assert cur()["TREE"] == [{"갑": [{"을2": [{"ㄱ": ["새것"]}, {"@unordered": "ㄴ"}, "ㄷ"]}]}] and "병::ㄱ" not in cur()["ALIASES"], cur()
    assert p.check()["ok"], p.last
    for bad in ({"do": "add", "path": "0.0", "name": "ㄴ"}, {"do": "set", "path": "0", "name": "@x"}, {"do": "into", "path": "0", "to": "0.0"},
                {"do": "del", "path": "9"}, {"do": "add", "path": "", "name": " "}):
        assert refused(lambda: p.edit_tree(k, bad)), bad
    for _ in range(5):
        p.undo()
    assert cur() == sk and len(json.loads((p.root / "undo.json").read_text(encoding="utf-8"))) == n0
    for f in ROOT.glob("layers/*/skeleton.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        assert json.loads(PJ.tree_edit.dump(d, *PJ.tree_edit.load(d))) == d, f


def t_versions(root):
    """판 — 고칠 때마다 항목의 글이 남고, 이전 판의 글을 다시 저장하면 그대로 돌아온다. 잇단 나무 고치기는 한 판이다."""
    p = make(root)
    put(p, "common", "quality", "process", "skeleton")
    k, s = "config:quality", "skeleton:process"
    first = p.items()[k]
    assert [v["what"] for v in p.versions(k)] == ["파일 넣기"] and p.versions(k)[0]["now"]
    d = json.loads(first)
    d["categories"]["새종류"] = "시험으로 더한 종류"
    p.save(k, json.dumps(d, ensure_ascii=False, indent=2), "양식에서 고침")
    p.save(k, first + "\n", "JSON에서 고침")
    vs = p.versions(k)
    assert [v["what"] for v in vs] == ["JSON에서 고침", "양식에서 고침", "파일 넣기"] and [v["now"] for v in vs] == [True, False, False], vs
    old = p.version(k, vs[2]["id"])
    assert old["text"] == first and refused(lambda: p.version(k, 99)) and p.versions("config:none") == []
    p.save(k, old["text"], "이전 판으로 되돌림")
    assert p.items()[k] == first and [v["now"] for v in p.versions(k)] == [True, False, False, True]
    assert len(p.versions("common")) == 1, "고치지 않은 항목에는 판이 늘지 않는다"
    p.undo()
    assert p.versions(k)[0]["what"] == "한 번 되돌리기" and p.items()[k] == first + "\n"
    n = len(p.versions(s))
    p.edit_tree(s, {"do": "add", "path": "", "name": "판시험1"})
    p.edit_tree(s, {"do": "add", "path": "", "name": "판시험2"})
    assert len(p.versions(s)) == n + 1 and "판시험2" in p.version(s, p.versions(s)[0]["id"])["text"]
    assert "다른 곳" in refused(lambda: p.save(k, first, "겹침", base="화면이 보던 옛 글")) and p.save(k, p.items()[k] + " ", "같은 글에서", base=p.items()[k]) is None
    assert "LLM" in refused(lambda: p.define({"무엇": "종류", "이름": "새것"}, [], [])), "LLM이 없으면 초안을 쓰지 않는다"
    assert all(r["was"] is None for r in p.view()["items"]), "적용한 것이 없으면 견줄 글도 없다"
    (p.root / "settings.json").write_text('{"versions": 2}', encoding="utf-8")
    p.save(k, first, "넘침")
    assert len(p.versions(k)) == 2


def t_map(root):
    """지도와 표본 — 맵의 재료(관계, 종류의 층)를 주고, 엑셀 원문을 그대로 돌려준다."""
    p, m = make(root), service.Map()
    assert refused(lambda: m.all(p))
    put(p, "common", "quality", "process", "skeleton")
    f = p.apply(p.check()["sha"])
    d = m.all(p)
    assert d["lines"] and "svg" not in d and set(d["homes"]) == set(f["categories"]) and set(d["homes"].values()) <= set(d["layers"]) and m.all(p) is d
    assert {(x["src"], x["rel"], x["dst"]) for x in d["lines"]}
    x = (ROOT / "tests/fixtures/raw/CP01.xlsx").read_bytes()
    p.add_sample("../../표본.xlsx", x)
    assert p.samples() == ["표본.xlsx"] and p.grid("표본.xlsx")["sheets"][0]["cells"]["A1"]
    assert refused(lambda: p.add_sample("가짜.xlsx", b"x")) and refused(lambda: p.add_sample("a.exe", x)) and p.samples() == ["표본.xlsx"]
    assert refused(lambda: p.grid("../state/data/registry.json"))
    p.drop_sample("표본.xlsx")
    assert not p.samples()


def main():
    for f in (sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8", errors="replace")
    tests = [v for k, v in globals().items() if k.startswith("t_")]

    def one(t):
        d = Path(tempfile.mkdtemp(prefix="prepare_check_"))
        try:
            t(d / "p")
            return t, None
        except Exception as e:                                            # noqa: BLE001
            import traceback
            return t, traceback.format_exc(limit=-2) or str(e)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, tests))
    for t, err in res:
        print(f"[{'실패' if err else '통과'}] {t.__name__}: {t.__doc__.strip().splitlines()[0]}" + (f"\n{err}" if err else ""))
    return 1 if any(e for _t, e in res) else 0


if __name__ == "__main__":
    sys.exit(main())
