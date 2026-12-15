# -*- coding: utf-8 -*-
"""흐름 추적기(본체 — `sitecustomize.py`가 읽는다) — 지도 줄의 코드 근거에 닿을 때마다 그 줄 id를 적는다(core · parser 무수정 · 켤 때만).

켜는 법: 환경에 `FLOW_TRACE_INDEX`(색인 — `flow_map.py index`가 만든 것) · `FLOW_TRACE_OUT`(기록 폴더)를 두고
`PYTHONPATH`에 이 폴더(platform/tools/flow_trace)를 앞에 붙인다. 파이썬이 시작할 때 이 파일을 읽어 추적을 건다.
화면 서버가 띄우는 자식(run.py)도 같은 환경을 물려받으므로 화면 경로 · CLI 경로가 같은 방식으로 적힌다.

기록: 프로세스 하나에 파일 하나(`<시작시각>_<pid>.json` — argv · 처음 닿은 차례 seq · 닿은 횟수 hits).
3.12+는 sys.monitoring(지도 파일 밖 코드는 첫 호출에서 끈다 — 느려지지 않게), 그 아래는 sys.settrace.
"""
import atexit
import json
import os
import sys
import time

_IX = os.environ.get("FLOW_TRACE_INDEX")
_OUT = os.environ.get("FLOW_TRACE_OUT")


def _start():
    root = os.path.realpath(os.environ.get("FLOW_TRACE_ROOT") or os.getcwd())
    with open(_IX, encoding="utf-8") as f:
        raw = json.load(f)
    files = {}
    for rel, v in raw.items():
        files[os.path.realpath(os.path.join(root, rel))] = (
            {int(k): ids for k, ids in v.get("line", {}).items()}, {int(k): ids for k, ids in v.get("call", {}).items()})
    seq, hits = [], {}
    t0 = time.time()

    def mark(ids):
        for i in ids:
            if i not in hits:
                hits[i] = 0
                seq.append(i)
            hits[i] += 1

    def dump():
        try:
            os.makedirs(_OUT, exist_ok=True)
            name = os.path.join(_OUT, "%017.6f_%d.json" % (t0, os.getpid()))
            with open(name, "w", encoding="utf-8") as f:
                json.dump({"argv": sys.argv, "pid": os.getpid(), "t0": t0, "seq": seq, "hits": hits}, f, ensure_ascii=False)
        except Exception:
            pass

    atexit.register(dump)
    mon = getattr(sys, "monitoring", None)
    if mon is not None:
        tool = 3
        try:
            mon.use_tool_id(tool, "flow_trace")
        except ValueError:
            return
        E = mon.events
        known = {}

        def on_start(code, off):
            ent = files.get(known.get(code.co_filename) or known.setdefault(code.co_filename, os.path.realpath(code.co_filename)))
            if ent is None:
                return mon.DISABLE
            lines, calls = ent
            if code.co_firstlineno in calls:
                mark(calls[code.co_firstlineno])
            mon.set_local_events(tool, code, E.LINE)
            return None if calls.get(code.co_firstlineno) else mon.DISABLE

        def on_line(code, line):
            ent = files.get(known.get(code.co_filename))
            ids = ent[0].get(line) if ent else None
            if ids is None:
                return mon.DISABLE
            mark(ids)
            return None

        mon.register_callback(tool, E.PY_START, on_start)
        mon.register_callback(tool, E.LINE, on_line)
        mon.set_events(tool, E.PY_START)
        return

    import threading

    def local(frame, ev, arg):
        if ev == "line":
            ids = files[frame.f_code.co_filename and os.path.realpath(frame.f_code.co_filename)][0].get(frame.f_lineno)
            if ids:
                mark(ids)
        return local

    cache = {}

    def glob(frame, ev, arg):
        fn = frame.f_code.co_filename
        if fn not in cache:
            cache[fn] = files.get(os.path.realpath(fn))
        ent = cache[fn]
        if ent is None:
            return None
        if frame.f_code.co_firstlineno in ent[1]:
            mark(ent[1][frame.f_code.co_firstlineno])
        return local if ent[0] else None

    sys.settrace(glob)
    threading.settrace(glob)


if _IX and _OUT and not getattr(sys, "_flow_trace_on", False):
    sys._flow_trace_on = True
    try:
        _start()
    except Exception as e:                          # 추적이 일을 막지 않는다
        sys.stderr.write("[flow_trace] 꺼짐: %s\n" % e)
