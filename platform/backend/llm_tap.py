# -*- coding: utf-8 -*-
"""LLM 지점 관측(tap) — `run.py`를 그대로 돌리면서, 게이트웨이에 들어간 것 · 나온 것을 JSONL로 떨군다(관측만 · 동작 0).

사용(서버가 자식 프로세스로):
    ONTO_LLM_TAP=<작업 자리>/llm_tap.jsonl python platform/backend/llm_tap.py <run.py 인자…>

왜 이 자리인가:
- `core`·`parser`는 고치지 않는다(SYSTEM_BASE.md 규칙 1). 그래서 시스템 안에 기록 줄을 넣지 않고, **자식 프로세스 안에서**
  게이트웨이 함수(`chat` · `ask` · `mock`)를 감싼 뒤 `run.py`를 `__main__`으로 돈다.
- 감싼 함수는 원래 함수를 그대로 부르고 그 값을 그대로 돌려준다. 바뀌는 것은 **tap 파일 한 개가 생기는 것뿐**이다.
  이것이 참인지는 `platform/tools/path_compare.py`가 잰다(tap 없이 돈 CLI 경로와 산출물이 같아야 통과).
- 서버(`system_server.py`)는 여전히 시스템을 import하지 않는다. import는 이 자식 프로세스 안에서만 일어난다.

한 줄 = 한 번의 들어감(같은 자리 · 같은 지점이 수천 번 도는 mock 표시(임베딩 · 문자열 유사도)는 처음 몇 번만 줄로 남기고,
나머지는 `<tap>.counts.json`의 횟수로만 센다).
"""
from __future__ import annotations

import atexit
import json
import os
import runpy
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = str(Path(__file__).resolve())
TAP = os.environ.get("ONTO_LLM_TAP")
#: 같은 (갈래, 지점, 자리)에서 줄로 남기는 최대 횟수 — 넘으면 횟수만 센다
SAMPLES = 3
#: 한 칸(보낸 것 · 받은 것)에 남기는 최대 글자 — 화면 상세 보기에서 다 펼쳐 볼 만큼
CAP = 6000

_lock = threading.Lock()
_count: dict = {}
_seq = [0]
_last = [0.0]


def _short(v, cap=CAP):
    try:
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    except Exception:                       # noqa: BLE001 — 관측은 실패해도 시스템을 멈추지 않는다
        s = repr(v)
    return s if len(s) <= cap else s[:cap] + f" … (+{len(s) - cap}자)"


def _where():
    """부른 자리 — 이 파일 · 게이트웨이 밖의 첫 프레임(`core/x.py:12 함수`)."""
    f = sys._getframe(2)
    while f and (f.f_code.co_filename in (HERE, _GW_FILE)):
        f = f.f_back
    if not f:
        return "?"
    try:
        rel = Path(f.f_code.co_filename).resolve().relative_to(ROOT)
    except ValueError:
        rel = Path(f.f_code.co_filename).name
    return f"{rel.as_posix()}:{f.f_lineno} {f.f_code.co_name}"


def _rec(kind, point, at, **kw):
    if not TAP:
        return
    key = f"{kind}|{point}|{at.split(' ')[0]}"
    with _lock:
        n = _count[key] = _count.get(key, 0) + 1
        if n > SAMPLES:
            if time.time() - _last[0] > 1.0:
                _last[0] = time.time()
                Path(TAP + ".counts.json").write_text(json.dumps(_count, ensure_ascii=False), encoding="utf-8")
            return
        _seq[0] += 1
        row = {"seq": _seq[0], "t": round(time.time(), 3), "kind": kind, "point": point, "at": at, "n": n, **kw}
        with open(TAP, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def _flush_counts():
    if TAP:
        with _lock:
            Path(TAP + ".counts.json").write_text(json.dumps(_count, ensure_ascii=False, indent=0), encoding="utf-8")


_GW_FILE = ""


def install():
    """게이트웨이를 감싼다 — 원래 함수를 부르고 그 값을 그대로 돌려준다."""
    global _GW_FILE
    from core.llm import gateway as gw
    _GW_FILE = gw.__file__

    chat0, ask0, mock0 = gw.chat, gw.ask, gw.mock

    def chat(messages, *a, **kw):
        at = _where()
        out = chat0(messages, *a, **kw)
        _rec("chat", kw.get("point", "chat"), at, sent=_short(messages), got=_short(out), schema=bool(kw.get("json_schema")))
        return out

    def ask(point, prompt_name, data, schema, *a, **kw):
        at = _where()
        mocked = kw.get("mock") is not None and gw.use_mock()
        out = ask0(point, prompt_name, data, schema, *a, **kw)
        _rec("ask", point, at, prompt=prompt_name, sent=_short(data), got=_short(out), mock=mocked)
        return out

    def mock(point, detail=""):
        _rec("mock", point, _where(), detail=_short(detail, 400))
        return mock0(point, detail)

    gw.chat, gw.ask, gw.mock = chat, ask, mock

    # 힌트 파일로 답하는 mock(덱 · 쪽 해석 · 쪽 판독 · 시트 구조 · 목차) — 게이트웨이를 거치지 않으므로 그 함수를 감싼다.
    # 받은 것 = 힌트 파일(사람이 미리 적어 둔 답) 내용. 실호출이면 이 함수들은 불리지 않는다.
    import importlib
    for mod, fn, point in (("core.build.deck", "hint_answer", "deck"), ("core.build.interpret", "_mock", "interpret"),
                           ("core.build.reading", "hint_answer", "reading"), ("core.build.sheet_tree", "_mock", "structure"),
                           ("core.build.outline", "_mock", "outline")):
        m = importlib.import_module(mod)
        f0 = getattr(m, fn)

        def wrap(*a, _f0=f0, _point=point, **kw):
            out = _f0(*a, **kw)
            _rec("hint", _point, _where(), sent=_short(list(a) + ([kw] if kw else []), 2000), got=_short(out), mock=True)
            return out

        setattr(m, fn, wrap)

    # 쪽 해석의 **파일 요약**(core/build/interpret.py — file())은 mock에서 `hint_answer`를 바로 부른다(`_mock`을 거치지 않음).
    # 그 자리도 줄로 남긴다 — 쪽마다의 `_mock` 안에서 불린 것은 위 줄이 이미 보이므로 건너뛴다.
    im = importlib.import_module("core.build.interpret")
    h0 = im.hint_answer

    def hint_answer(*a, **kw):
        out = h0(*a, **kw)
        if sys._getframe(1).f_code.co_name != "_mock":
            _rec("hint", "interpret", _where(), sent=_short(["파일 요약", *a], 2000), got=_short((out or {}).get("file")), mock=True)
        return out

    im.hint_answer = hint_answer


def main():
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    install()
    atexit.register(_flush_counts)
    sys.argv = [str(ROOT / "run.py"), *sys.argv[1:]]
    runpy.run_path(str(ROOT / "run.py"), run_name="__main__")


if __name__ == "__main__":
    main()
