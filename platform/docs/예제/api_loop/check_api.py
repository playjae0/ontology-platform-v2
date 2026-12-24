# -*- coding: utf-8 -*-
"""사내 LLM이 정한 JSON 형식과 도구 호출을 지키는지 모델마다 3번씩 본다. 가짜 질문만 보낸다.

    python check_api.py --src <레포 폴더>

`python run.py llm-check --all`이 보지 않는 것(도구 호출, 같은 질문의 흔들림)을 채운다. 키와 주소는 찍지 않는다.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--src", required=True)
ap.add_argument("--n", type=int, default=3)
ap.add_argument("--points", default="generate,extract", help="이 지점들에 정해진 모델로 본다")
a = ap.parse_args()
os.environ["USE_MOCK"] = "0"
src = Path(a.src).resolve()
sys.path.insert(0, str(src))
os.chdir(src)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from core.llm import gateway  # noqa: E402

ASK = [{"role": "user", "content": "표의 H열 헤더는 「측정방법」이고 값은 「비전 측정기」, 「로드셀」이다. H열의 값을 모두 모아 봐야 뜻을 정할 수 있다. 다음 행동을 골라라."}]
ARGS = {"type": "object", "properties": {"col": {"type": "string"}}, "required": ["col"], "additionalProperties": False}
FORM = {"type": "object", "properties": {"action": {"type": "string", "enum": ["column_values", "ask_person"]}, "args": ARGS},
        "required": ["action", "args"], "additionalProperties": False}
TOOL = [{"type": "function", "function": {"name": "column_values", "description": "열 하나의 값을 모아 돌려준다", "parameters": ARGS}}]


def by_json(point):
    got = gateway.chat(ASK, json_schema=FORM, point=point)
    return f"{got['action']} {got['args'].get('col')}"


def by_tool(point):
    cfg = gateway.require(point)
    body = {**gateway._payload(cfg, ASK, point=point), "tools": TOOL, "tool_choice": "auto"}
    msg = gateway._post(f"{cfg['url']}/chat/completions", body, cfg["key"], cfg["timeout"])["choices"][0]["message"]
    if not msg.get("tool_calls"):
        return "도구를 부르지 않음"
    f = msg["tool_calls"][0]["function"]
    return f"{f['name']} {json.loads(f['arguments']).get('col')}"


for point in a.points.split(","):
    for name, call in (("정한 JSON", by_json), ("도구 호출", by_tool)):
        got = []
        for _ in range(a.n):
            try:
                got.append(call(point))
            except gateway.NotConfigured as e:
                sys.exit(f"설정이 비어 있다: {e}")
            except Exception as e:
                got.append(f"실패 {type(e).__name__}: {str(e)[:120]}")
        ok = sum(x == "column_values H" for x in got)
        print(f"{point} · {name}: {ok}/{a.n}" + ("" if ok == a.n else f"  {got}"))
