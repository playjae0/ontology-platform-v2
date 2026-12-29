# -*- coding: utf-8 -*-
"""`register_check.py`가 쓰는 일꾼 — LLM 호출만 가짜 답으로 바꾸고 나머지는 진짜 일꾼을 그대로 돌린다.

가짜 답은 환경변수 `REGISTER_FAKE`가 가리키는 JSON이다: {"rows", "map", "shape", "talk": [차례로]}. 부른 것은 옆 `.calls` 파일에 적는다.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import register_work as W  # noqa: E402
import register_variant as WV  # noqa: E402  — 레포 루트도 여기서 경로에 들어간다
from core.llm import gateway  # noqa: E402

F = Path(os.environ["REGISTER_FAKE"])


def note(k, v):
    with open(F.with_suffix(".calls"), "a", encoding="utf-8") as f:
        f.write(json.dumps([k, v], ensure_ascii=False) + "\n")


def ask(point, _prompt, data, _schema, **_k):
    k = {"table_rows": "rows", "table_map": "map"}[point]
    note(k, data)
    return json.loads(F.read_text(encoding="utf-8"))[k]


def chat(messages, **k):
    d = json.loads(F.read_text(encoding="utf-8"))
    what = {id(W.SHAPE_SCHEMA): "shape", id(W.TALK_SCHEMA): "talk", id(W.GUESS_SCHEMA): "guess", id(W.PRE_SCHEMA): "pre", id(WV.VAR_SCHEMA): "talk"}[id(k["json_schema"])]
    note(what, messages[-1]["content"])
    note("model", [what, json.loads(os.environ.get("CHAT_MODEL_BY_POINT") or "{}").get("table_map")])
    if what != "talk":
        return d[what]
    out = d["talk"].pop(0)
    F.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return out


gateway.ask, gateway.chat, W.llm.record = ask, chat, lambda *_a: None
W.main()
