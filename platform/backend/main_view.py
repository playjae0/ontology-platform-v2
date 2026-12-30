# -*- coding: utf-8 -*-
"""메인 화면 — 지금 온톨로지에 무엇이 얼마나 들어 있는지 보이고, 눌러서 종류 → 노드 → 값과 관계까지 내려간다.

읽기만 한다. 그래프는 상태 폴더의 `data/<층>/graph.json`을 그대로 읽고, 종류와 관계의 선언은 온톨로지 맵(`map_dump.py`)의 것을 쓴다.
코파일럿은 현황의 수와 문서 목록만 받아 답한다(고치지 않는다).
"""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

import llm
from project import Refused, _read

PAGE = 200
SAY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer"], "properties": {"answer": {"type": "string"}}}
JOBS = (("양식 구조 판단", "generate"), ("추출, 같은 이름 판정, 코파일럿", None))


def _name(n):
    """노드의 이름과 그 위(「위::이름」으로 적힌 것)."""
    up, _s, name = str(n.get("canonical") or "").rpartition("::")
    return name, up.replace("::", " › ")


def _alias(a):
    return str(a.get("surface") if isinstance(a, dict) else a)


def _docs(prov):
    return list(dict.fromkeys(str(p).split("#")[0] for p in prov or [] if p != "seed"))


def _where(prov):
    return [str(p) for p in prov or [] if p != "seed"][:5]


class Main:
    def __init__(self, project, ing, maps):
        self.P, self.ing, self.maps = project, ing, maps
        self.key, self.g = None, None
        self.chat_file = self.P.root / "main_chat.json"

    # ------------------------------------------------------------ 그래프
    def graph(self):
        """모든 층의 노드와 관계. 파일이 바뀌지 않았으면 앞에 읽은 것을 쓴다."""
        files, tf = sorted(self.P.state.glob("data/*/graph.json")), self.P.state / "data" / "chunks.json"
        key = tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in [*files, *([tf] if tf.is_file() else [])])
        if key != self.key:
            nodes, edges = {}, []
            for f in files:
                d = _read(f) or {}
                ns = d.get("nodes") or {}
                nodes.update(ns if isinstance(ns, dict) else {n["id"]: n for n in ns})
                edges += d.get("edges") or []
            edges = [e for e in edges if e.get("src") in nodes and e.get("dst") in nodes]
            out, into = {}, {}
            for e in edges:
                out.setdefault(e["src"], []).append(e)
                into.setdefault(e["dst"], []).append(e)
            texts = {}                                                    # 글로 읽은 열은 그래프 밖에 있다: 나온 자리로 찾는다
            for c in ((_read(tf) or {}).get("chunks") or {}).values():
                texts.setdefault(f"{c.get('doc_id')}#{c.get('source_locator')}", []).append(c)
            self.g, self.key = {"nodes": nodes, "edges": edges, "out": out, "in": into, "texts": texts}, key
        return self.g

    def _row(self, n, g):
        name, up = _name(n)
        return {"id": n["id"], "name": name, "up": up, "kind": n.get("category"), "layer": n.get("layer"), "vals": sum(len(v) for v in (n.get("attrs") or {}).values()),
                "rels": len(g["out"].get(n["id"], [])) + len(g["in"].get(n["id"], [])), "docs": _docs(n.get("provenance"))[:3]}

    # ------------------------------------------------------------ 화면
    def view(self):
        P = self.P
        base = {"ready": bool(P.applied()), "llm": llm.ready(P.live), "chat": self.chat(), "models": self.models()}
        if not base["ready"]:
            return base
        m, g = self.maps.all(P), self.graph()
        docs = self.ing.view()["docs"]
        cat = lambda i: g["nodes"][i].get("category")                     # noqa: E731
        cats, deg, tri = Counter(n.get("category") for n in g["nodes"].values()), Counter(), Counter((cat(e["src"]), e["rel"], cat(e["dst"])) for e in g["edges"])
        for (a, _r, b), n in tri.items():                                 # 이어진 수는 그래프에서 직접 센다: 두 끝의 종류가 그 관계의 것일 때만
            deg[a] += n
            deg[b] += n
        lines = [{k: x.get(k) for k in ("src", "rel", "dst", "kind", "what")} | {"n": tri.pop((x["src"], x["rel"], x["dst"]), 0)} for x in m["lines"]]
        lines += [{"src": a, "rel": r, "dst": b, "kind": None, "what": "설정에 없는 관계입니다.", "n": n} for (a, r, b), n in tri.items()]
        homes = {**{c: None for c in cats}, **m["homes"]}
        return {**base, "counts": {"docs": len(docs), "nodes": len(g["nodes"]), "edges": len(g["edges"]), "later": sum(d.get("later") or 0 for d in docs)},
                "layers": list(m["layers"]), "kinds": [{"name": c, "layer": homes[c], "n": cats.get(c, 0), "rels": deg.get(c, 0)} for c in sorted(homes, key=lambda c: (str(homes[c] or "~"), c))],
                "lines": lines, "docs": docs}

    def nodes(self, kind=None, q="", start=0):
        """한 종류의 노드(종류가 없으면 모두). 이름으로 찾는다."""
        g, q, start = self.graph(), str(q or "").casefold().strip(), max(0, int(start or 0))
        hit = sorted((n for n in g["nodes"].values() if (not kind or n.get("category") == kind) and (not q or q in str(n.get("canonical") or "").casefold()
                      or any(q in _alias(a).casefold() for a in n.get("aliases") or []))), key=lambda n: str(n.get("canonical") or "").casefold())
        return {"total": len(hit), "start": start, "rows": [self._row(n, g) for n in hit[start:start + PAGE]]}

    def node(self, i):
        g = self.graph()
        n = g["nodes"].get(str(i))
        if not n:
            raise Refused("없는 노드입니다. 그사이 온톨로지가 바뀌었을 수 있습니다.")
        side = lambda es, k: [{"rel": e["rel"], **{x: self._row(g["nodes"][e[k]], g)[x] for x in ("id", "name", "kind")}, "from": _where(e.get("provenance"))} for e in es[:PAGE]]      # noqa: E731
        mine = {_name(n)[0], *(_alias(a) for a in n.get("aliases") or [])}
        at = dict.fromkeys(str(p) for ps in [n.get("provenance"), *(a.get("provenance") for a in n.get("aliases") or [] if isinstance(a, dict))] for p in ps or [])
        return {**self._row(n, g), "aliases": list(dict.fromkeys(_alias(a) for a in n.get("aliases") or [])), "from": _where(n.get("provenance")),
                "texts": [{"name": str((c.get("meta") or {}).get("label") or (c.get("meta") or {}).get("field") or ""), "value": str(c.get("text") or ""), "from": [p]}
                          for p in at for c in g["texts"].get(p, []) if (c.get("meta") or {}).get("owner") in mine],
                "attrs": [{"name": k, "value": str(v.get("value")), "on": ", ".join(f"{a} {b}" for a, b in (v.get("context") or {}).items()), "from": _where(v.get("provenance"))}
                          for k, vs in (n.get("attrs") or {}).items() for v in vs if isinstance(v, dict)],
                "out": side(g["out"].get(n["id"], []), "dst"), "in": side(g["in"].get(n["id"], []), "src"),
                "n_out": len(g["out"].get(n["id"], [])), "n_in": len(g["in"].get(n["id"], []))}

    def pairs(self, src, rel, dst, start=0):
        """한 관계로 이어진 두 노드의 목록."""
        g, start = self.graph(), max(0, int(start or 0))
        cat = lambda i: g["nodes"][i].get("category")                     # noqa: E731
        hit = [e for e in g["edges"] if e["rel"] == rel and cat(e["src"]) == src and cat(e["dst"]) == dst]
        two = lambda i: {k: self._row(g["nodes"][i], g)[k] for k in ("id", "name", "up")}      # noqa: E731
        return {"total": len(hit), "start": start, "rows": [{"a": two(e["src"]), "b": two(e["dst"]), "from": _where(e.get("provenance"))} for e in hit[start:start + PAGE]]}

    def models(self):
        """일마다 쓰는 모델 — 설정 파일에 적힌 이름만 보인다(주소와 키는 읽지 않는다)."""
        c = (_read(Path(self.P.live)) if self.P.live and Path(self.P.live).is_file() else None) or {}
        by, chat = c.get("CHAT_MODEL_BY_POINT") or {}, c.get("CHAT_MODEL")
        out = [{"job": job, "model": str(by.get(k) or chat)} for job, k in JOBS if (by.get(k) if k else chat) or chat]
        if c.get("EMBED_MODEL"):
            out.append({"job": "임베딩", "model": Path(str(c["EMBED_MODEL"])).name})
        return out

    # ------------------------------------------------------------ 대화
    def chat(self):
        return _read(self.chat_file) or []

    def _say(self, **m):
        self.chat_file.write_text(json.dumps([*self.chat(), {"at": time.strftime("%H:%M"), **m}][-200:], ensure_ascii=False), encoding="utf-8")

    def clear(self):
        self.chat_file.unlink(missing_ok=True)

    def ask(self, text):
        """현황을 보고 답한다. 고치지 않는다."""
        text = str(text or "").strip()
        if not llm.ready(self.P.live):
            raise Refused("LLM이 연결되어 있지 않아 대화는 할 수 없습니다.")
        if not text:
            raise Refused("물을 것을 적어 주세요.")
        v = self.view()
        if not v["ready"]:
            raise Refused("아직 준비가 끝나지 않았습니다. 준비 화면에서 먼저 적용해 주세요.")
        facts = {"수": v["counts"], "종류": [{"이름": k["name"], "정보층": k["layer"], "노드": k["n"], "관계": k["rels"]} for k in v["kinds"]],
                 "관계": [{"무엇이": x["src"], "관계": x["rel"], "무엇에": x["dst"], "이어진 수": x["n"]} for x in v["lines"]],
                 "문서": [{"이름": d["name"], "양식": d.get("form") or "", "상태": "양식 등록 필요" if d.get("need") else f"산문, 목차를 정한 시트 {d['prose']['ok']}/{d['prose']['all']}" if d.get("prose") else f"{d['put']['rows']}행 가운데 {d['put']['in']}행 들어감" if d.get("put") else "아직 넣지 않음",
                         "확인할 것": d.get("later") or 0} for d in v["docs"][:200]]}
        past = [{"role": "user" if m["who"] == "me" else "assistant", "content": m["text"]} for m in self.chat() if not m.get("bad")][-self.P.settings()["chat_turns"]:]
        self._say(who="me", text=text)
        (self.P.root / "log").mkdir(exist_ok=True)
        try:
            d = llm.ask(self.P.env_of(self.P.state), [{"role": "system", "content": llm.text("screen_main")}, *past,
                                                      {"role": "user", "content": json.dumps({"물음": text, "현황": facts}, ensure_ascii=False)}], SAY_SCHEMA, "copilot", self.P.root / "log" / "copilot.jsonl")
        except llm.NoAnswer as e:
            self._say(who="ai", text=f"LLM이 답하지 않았습니다({e}). 잠시 뒤 다시 해 보세요.", bad=True)
            raise Refused(f"LLM이 답하지 않았습니다({e}). 잠시 뒤 다시 해 보세요.") from None
        self._say(who="ai", text=str(d.get("answer") or ""))
