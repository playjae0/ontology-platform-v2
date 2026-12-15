# -*- coding: utf-8 -*-
"""실호출 경로 실행 장치(`platform/tools/llm_live.py`)의 **자식 파이썬 프로세스용** 설치.

원본은 일부 단계를 따로 프로세스로 돈다(예: `cli/register/rehearsal.py` — `python -m cli.register.rehearsal`).
그 프로세스도 `_post` 가짜 응답기 · 기록을 거치게, `llm_live.live_env`가 이 폴더를 PYTHONPATH 앞에 둔다.
ONTO_LIVE_OUT이 없으면 아무것도 하지 않는다(다른 실행에 영향 0).
"""
import os
import sys

if os.environ.get("ONTO_LIVE_OUT") and os.environ.get("USE_MOCK") == "0":
    _here = os.path.dirname(os.path.abspath(__file__))
    _tools = os.path.dirname(_here)
    _root = os.path.dirname(os.path.dirname(_tools))
    for _p in (_root, _tools):
        if _p not in sys.path:
            sys.path.insert(0, _p)
    try:
        import llm_live as _ll
        if os.environ.get("ONTO_LIVE_HIDE"):
            _ll.hide_tools(os.environ["ONTO_LIVE_HIDE"].split(","))   # 테이프 조건(그 도구 없이 녹화)을 자식 프로세스에도
        # 그 프로세스가 게이트웨이를 스스로 적재할 때만 설치한다 — 미리 적재하면 「관문은 LLM을 부르지 않는다」(G54)가 깨진다
        _ll.after_import("core.llm.gateway", lambda m: _ll.install(lazy=True, gw=m))
    except Exception as _e:                      # noqa: BLE001 — 설치 실패는 기록하고 원본을 그대로 돈다
        sys.stderr.write(f"[llm_live] 자식 프로세스 설치 실패 — {type(_e).__name__}: {_e}\n")

if os.environ.get("FLOW_TRACE_INDEX"):            # 흐름 추적기(platform/tools/flow_trace) — 파이썬은 sitecustomize를 하나만 읽는다
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "flow_trace"))
    try:
        import _flowtrace  # noqa: F401
    except Exception as _e:                      # noqa: BLE001
        sys.stderr.write(f"[flow_trace] 꺼짐 — {_e}\n")
    finally:
        sys.path.pop(0)
