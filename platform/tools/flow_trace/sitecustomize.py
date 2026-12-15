# -*- coding: utf-8 -*-
"""흐름 추적기 켜는 곳 — `FLOW_TRACE_INDEX`가 있을 때만 `_flowtrace`를 읽는다(본체 설명은 그 파일).

실호출 탐침 세계는 `live_site/sitecustomize.py`를 PYTHONPATH 앞에 두므로 그 파일도 같은 두 줄로 추적기를 읽는다
(파이썬은 sitecustomize를 하나만 읽기 때문)."""
import os
import sys

if os.environ.get("FLOW_TRACE_INDEX"):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import _flowtrace  # noqa: F401
    finally:
        sys.path.pop(0)
