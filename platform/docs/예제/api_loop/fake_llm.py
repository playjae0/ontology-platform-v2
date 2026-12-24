# -*- coding: utf-8 -*-
"""loop.py와 check_api.py가 도는지 API 없이 보는 가짜 LLM 서버. 답은 정해져 있어 능력을 재는 데 쓰지 않는다.

    python fake_llm.py 8765 good     # 모두 맞는 답
    python fake_llm.py 8765 mixed    # 틀린 답 · 코드 울타리 · 빈 답 · 두 번에 한 번 틀리는 답을 섞는다
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE, mode, seen = Path(__file__).resolve().parent, sys.argv[2], {}
TALK = json.loads((HERE / "talk.json").read_text(encoding="utf-8"))["문제"]
CH = {"op": "", "col": "", "as": "", "to": "", "blank": "", "why": "", "header": None, "start": None, "end": None, "rows": [], "on": None, "check": ""}


def talk(say):
    p = next(x for x in TALK if x["말"] == say)
    e = p["정답"]
    a = {"understood": "가짜 답", "kind": e["종류"][0], "changes": [{**CH, **w} for w in e.get("꼭 있을 변경", [])], "question": "", "answer": "",
         "options": [{"label": str(i), "changes": []} for i in range(e.get("보기 최소", 0))],
         "evidence": [{"cell": "H4", "quote": "비전 측정기"}] * e.get("인용 최소", 0), "left": [], "suggest": None}
    n = seen[p["id"]] = seen.get(p["id"], 0) + 1
    if mode == "mixed":
        if p["id"] == "H열 측정기":
            a["changes"][0]["to"] = "E"                       # 틀린 답
        if p["id"] == "J열 모델" and n % 2 == 0:
            a["changes"].append({**CH, "op": "col", "col": "G", "as": "서술"})   # 흔들리는 답
        if p["id"] == "H열 까닭":
            a["evidence"][0]["quote"] = "원문에 없는 글"
        if p["id"] == "헤더 2행":
            return "```json\n" + json.dumps(a, ensure_ascii=False) + "\n```"
        if p["id"] == "되돌려줘":
            return ""
    return json.dumps(a, ensure_ascii=False)


def rows():
    return json.dumps({"more": False, "header": {"from": 3, "to": 3, "quote": "공정구분"},
                       "data": {"start": 4, "end": 33, "skip": [], "quote": "조립"}, "said": []}, ensure_ascii=False)


def table():
    c = lambda col, field, quote: {"col": col, "field": field, "quote": quote}
    f = lambda name, role, **k: {"name": name, "role": role, "category": "", "attach_to_field": "", "attr_name": "", "target_category": "",
                                 "target_layer": "", "optional": False, "contextual": False, **k}
    b = lambda field, meaning, quote, ok="": {"field": field, "meaning": meaning, "quote": quote, "approve": ok}
    to = "설비" if mode == "mixed" else "관리항목"              # mixed: 측정방법을 설비에 붙인 틀린 답
    return json.dumps({
        "columns": [c("A", "process_group", "공정구분"), c("B", "process_no", "공정번호"), c("C", "process_ref", "공정명"), c("D", "electrode_type", "극성"),
                    c("E", "설비", "설비"), c("F", "관리항목", "관리항목"), c("G", "규격", "규격"), c("H", "측정방법", "측정방법"),
                    c("I", "대응계획", "대응계획"), c("J", "context", "적용모델")],
        "unread": [{"col": "K", "state": "읽지 않음", "why": "문서 이력"}],
        "blank": [b("process_group", "윗행과 같음", "조립", "빈 칸은 윗행과 같다"), b("process_ref", "윗행과 같음", "노칭", "빈 칸은 윗행과 같다"),
                  b("설비", "있어야 하는데 없음", "노칭 프레스"), b("관리항목", "있어야 하는데 없음", "노칭 정밀도")],
        "multi": ["설비", "관리항목"], "context_key": "model",
        "fields": [f("설비", "entity", category="Unit"), f("관리항목", "entity", category="Property"),
                   f("규격", "attribute", attach_to_field="관리항목", attr_name="spec", contextual=True, optional=True),
                   f("측정방법", "attribute", attach_to_field=to, optional=True), f("대응계획", "content", attach_to_field="관리항목", optional=True)],
        "edges": [{"from": "설비", "relation": "part_of", "to": "@process_ref", "optional": False},
                  {"from": "설비", "relation": "has_property", "to": "관리항목", "optional": False}],
        "said": [], "fix": []}, ensure_ascii=False)


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        msg = {}
        if "tools" in q:
            msg = {"content": None, "tool_calls": [{"function": {"name": "column_values", "arguments": "{\"col\": \"H\"}"}}]} if mode == "good" else {"content": "글로만 답함"}
        keys = q.get("response_format", {}).get("json_schema", {}).get("schema", {}).get("properties", {})
        if not msg:
            say = q["messages"][-1]["content"].rsplit("[사람의 말] ", 1)[-1].strip()
            msg = {"content": talk(say) if "understood" in keys else rows() if "more" in keys else table() if "columns" in keys
                   else '{"action": "column_values", "args": {"col": "H"}}'}
        body = json.dumps({"choices": [{"message": msg}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_a):
        pass


HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
