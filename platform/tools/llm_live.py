# -*- coding: utf-8 -*-
"""원본 **실호출 경로**(USE_MOCK=0)를 API 없이 실행한다 — 게이트웨이 HTTP 한 자리(`gateway._post`)만 가짜 응답기로 바꾼다.

왜 이 자리인가:
- 원본의 실호출은 모두 `core/llm/gateway._post` 하나로 모인다(chat · ask → chat → _post · 임베딩 → _post).
  그 위의 조립(지시문 · 메시지 · 구조화 출력 스키마 · 엄격 규칙 검사 `strict_issues`)과 그 아래의 처리(파싱 · 하류 관문)는
  **원본 코드 그대로** 돈다. 바뀌는 것은 HTTP 한 번이 가짜 응답기로 가는 것뿐이다. core · parser는 고치지 않는다.
- mock 갈래(USE_MOCK=1)는 많은 줄에서 조립 **전에** 답한다(미리 넣은 정답 · 힌트 · 고정 로직 · 꺼짐). 그래서 mock 시험이
  통과해도 실호출 조립 · 받는 쪽 처리는 한 번도 돌지 않았을 수 있다. 이 도구는 그 길을 실제로 돌린다.

쓰기:
    python platform/tools/llm_live.py run <시나리오>           # 실호출 경로 · 가짜 응답(스키마 최소 답) · 기록
    python platform/tools/llm_live.py run <시나리오> --answer book --book <답 책.json>
    python platform/tools/llm_live.py run <시나리오> --bad <지점>:<꼴>   # 그 지점에만 틀린 형식(notjson · nokeys · wrongtype · empty)
    python platform/tools/llm_live.py list                     # 시나리오 목록

시나리오: `tools/io_scenarios/<이름>.json`(io_compare와 같은 꼴) 또는 `platform/tools/live_scenarios/<이름>.json`.
실호출에서만 생기는 need(mock이면 묻지 않는 자리)는 첫 선택지(계속 · 예 · 그대로)로 답하고 **따로 표시한다**.

남기는 것(`--out` 폴더, 기본 임시):
  requests.jsonl — 보내기 직전 요청 한 건 한 줄: 지점 · 태그 · 부른 자리 · url · 메시지(전문) · 스키마 · 엄격 규칙 결과 · 그림 수 · 글자 수
                   · 녹화 키(`key` — 요청 정규형의 sha256) · 준 답 · 그 뒤 예외
  needs.jsonl · screen.txt · summary.json(지점별 횟수 · 실호출 전용 need · 종료 코드 · 상태 스냅샷)

가짜 응답은 사람이 읽을 답이 아니다 — 형식이 맞는 최소 답이다. 판정 근거로 쓰지 않는다(CLAUDE.md 「창작 표본의 수치는 근거가 아니다」).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve()
RS = b"\x1e"
BY = "시험"
SCEN_DIRS = (ROOT / "platform" / "tools" / "live_scenarios", ROOT / "tools" / "io_scenarios")
#: 가짜 게이트웨이 주소 — 이름 풀이가 안 되는 자리(실수로 _post 밖으로 나가도 아무 데도 닿지 않는다)
FAKE_URL = "http://llm-live-probe.invalid/v1"
FAKE_MODEL = "probe-chat"
FAKE_EMBED = "probe-embed"
EMBED_DIM = 16
#: 녹화 키에서 지우는 것 — 시각 · ULID · 임시 경로(같은 입력 → 같은 키)
ULID = re.compile(r"\b[0-9A-HJKMNP-TV-Z]{26}\b")
ISO = re.compile(r"\b\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z?\b")


# ===================================================================== 자식 프로세스(실호출 경로 안)
class _Ctx(threading.local):
    point = None
    tag = None
    at = None


_CTX = _Ctx()
_SEQ = [0]
_LOCK = threading.Lock()


def _where(skip_files):
    f = sys._getframe(2)
    while f and (f.f_code.co_filename in skip_files):
        f = f.f_back
    if not f:
        return "?"
    try:
        rel = Path(f.f_code.co_filename).resolve().relative_to(ROOT)
    except ValueError:
        rel = Path(f.f_code.co_filename).name
    return f"{rel.as_posix()}:{f.f_lineno} {f.f_code.co_name}"


def norm_text(s, roots=()):
    """녹화 키용 정규형 — 임시 경로 · 시각 · ULID를 지운다."""
    for r in sorted({str(x) for x in roots if x}, key=len, reverse=True):
        s = s.replace(r, "<ROOT>")
    s = ULID.sub("<ULID>", s)
    return ISO.sub("<T>", s)


def rec_key(payload, roots=()):
    """녹화 키 — 모델 이름을 뺀 요청(메시지 · 스키마 · 온도)의 정규형 sha256. 같은 입력이면 같은 키여야 한다."""
    body = {k: v for k, v in payload.items() if k != "model"}
    s = json.dumps(body, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(norm_text(s, roots).encode("utf-8")).hexdigest()[:16]


def synth(schema, depth=0):
    """구조화 출력 스키마의 **최소 적합 답** — 필수 키 전부 · enum은 첫 값 · 배열은 최소 개수 · 문자열은 빈 글."""
    if not isinstance(schema, dict) or depth > 12:
        return None
    if "enum" in schema:
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    for k in ("anyOf", "oneOf"):
        if k in schema:
            return synth(schema[k][0], depth + 1)
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), t[0])
    if t == "object" or "properties" in schema:
        props = schema.get("properties") or {}
        req = schema.get("required") or list(props)
        return {k: synth(props.get(k, {}), depth + 1) for k in req}
    if t == "array":
        n = int(schema.get("minItems") or 0)
        return [synth(schema.get("items") or {}, depth + 1) for _ in range(n)]
    if t == "string":
        return ""
    if t in ("number", "integer"):
        return schema.get("minimum", 0)
    if t == "boolean":
        return False
    if t == "null":
        return None
    return None


def bad_answer(kind, schema):
    """틀린 형식 답 — 받는 쪽 처리를 보려고."""
    good = synth(schema) if schema else {"text": ""}
    if kind == "notjson":
        return "이것은 JSON이 아니다 {"
    if kind == "empty":
        return ""
    if kind == "nokeys":
        return json.dumps({}, ensure_ascii=False)
    if kind == "wrongtype":
        if isinstance(good, dict) and good:
            k = next(iter(good))
            return json.dumps({**good, k: 12345 if not isinstance(good[k], (int, float)) else "글"}, ensure_ascii=False)
        return json.dumps(["배열"], ensure_ascii=False)
    raise SystemExit(f"[llm_live] 모르는 틀린 꼴: {kind}")


def _book_answer(book, point, tag, text):
    """답 책에서 그 요청의 답 — `[{"tag", "contains"?, "answer"}]` 중 태그가 같고 `contains`가 요청 글에 있는 첫 줄."""
    for row in book:
        if row.get("tag") not in (tag, point):
            continue
        c = row.get("contains")
        if c and c not in text:
            continue
        return row["answer"]
    return None


def install():
    from core.llm import gateway as gw
    out = Path(os.environ["ONTO_LIVE_OUT"])
    mode = os.environ.get("ONTO_LIVE_ANSWER", "synth")
    bad = dict(x.split(":", 1) for x in filter(None, os.environ.get("ONTO_LIVE_BAD", "").split(",")))
    book = json.loads(Path(os.environ["ONTO_LIVE_BOOK"]).read_text(encoding="utf-8")) if os.environ.get("ONTO_LIVE_BOOK") else []
    roots = tuple(filter(None, os.environ.get("ONTO_LIVE_ROOTS", "").split(os.pathsep))) + (str(ROOT),)
    skip = {str(HERE), gw.__file__}
    chat0, post0 = gw.chat, gw._post

    def write(row):
        with _LOCK:
            _SEQ[0] += 1
            row = {"seq": _SEQ[0], **row}
            with open(out / "requests.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def chat(messages, *a, **kw):
        prev = (_CTX.point, _CTX.tag, _CTX.at)
        tag = kw.get("point", "chat")
        _CTX.tag, _CTX.point, _CTX.at = tag, gw.CALL_TAGS.get(tag, tag), _where(skip)
        try:
            return chat0(messages, *a, **kw)
        except BaseException as e:
            write({"kind": "error", "tag": tag, "at": _CTX.at, "error": f"{type(e).__name__}: {str(e)[:600]}"})
            raise
        finally:
            _CTX.point, _CTX.tag, _CTX.at = prev

    def _post(url, payload, key, timeout):
        embed = url.rstrip("/").endswith("/embeddings")
        tag = "embed" if embed else (_CTX.tag or "?")
        at = _where(skip) if embed else _CTX.at
        msgs = payload.get("messages") or []
        text = json.dumps(msgs, ensure_ascii=False)
        imgs = text.count('"image_url"')
        schema = ((payload.get("response_format") or {}).get("json_schema") or {}).get("schema")
        row = {"kind": "embed" if embed else "chat", "tag": tag, "point": gw.CALL_TAGS.get(tag, tag), "at": at,
               "url": url, "key": rec_key(payload, roots), "n_messages": len(msgs), "chars": len(text), "images": imgs,
               "schema": schema, "strict_issues": gw.strict_issues(schema) if schema else None,
               "temperature": payload.get("temperature"),
               "messages": [{"role": m.get("role"), "content": m.get("content") if isinstance(m.get("content"), str)
                             else [p if p.get("type") != "image_url" else {"type": "image_url", "bytes": len(json.dumps(p))}
                                   for p in m.get("content")]} for m in msgs]}
        if embed:
            inp = payload.get("input") or []
            inp = [inp] if isinstance(inp, str) else inp
            row.update(n_inputs=len(inp), sample=inp[:3])
            vecs = []
            for s in inp:
                h = hashlib.sha256(str(s).encode("utf-8")).digest()
                vecs.append([(h[i] - 128) / 128 for i in range(EMBED_DIM)])
            write(row)
            return {"data": [{"embedding": v, "index": i} for i, v in enumerate(vecs)], "usage": {"prompt_tokens": 0, "total_tokens": 0}}
        if tag in bad:
            content, how = bad_answer(bad[tag], schema), f"bad:{bad[tag]}"
        elif mode == "book":
            ans = _book_answer(book, row["point"], tag, text)
            if isinstance(ans, dict) and ans.get("$py"):             # 답 함수(platform/tools/live_answers.py) — mock 답을 실응답 형식으로
                sys.path.insert(0, str(HERE.parent))
                import live_answers
                ans = getattr(live_answers, ans["$py"])(row, schema, text, payload, **(ans.get("args") or {}))
            if isinstance(ans, dict) and ans.get("$merge"):          # 스키마 최소 답 위에 덮기 · 값 "@경로"는 레포 파일 내용
                base = synth(schema) if schema else {}
                for k, v in ans["$merge"].items():
                    base[k] = (ROOT / v[1:]).read_text(encoding="utf-8") if isinstance(v, str) and v.startswith("@") else v
                ans = base
            if ans is None:
                content, how = json.dumps(synth(schema), ensure_ascii=False) if schema else "", "synth(책에 없음)"
            else:
                content, how = (ans if isinstance(ans, str) else json.dumps(ans, ensure_ascii=False)), "book"
        else:
            content, how = (json.dumps(synth(schema), ensure_ascii=False) if schema else ""), "synth"
        row.update(answered=how, answer=content[:4000])
        write(row)
        return {"choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": {"prompt_tokens": len(text) // 4, "completion_tokens": len(content) // 4,
                          "total_tokens": (len(text) + len(content)) // 4}}

    mock0 = gw.mock

    def mock(point, detail=""):                                   # mock 쌍둥이 — 어느 지점이 조립 전에 답했는가
        write({"kind": "mock", "tag": point, "at": _where(skip), "detail": str(detail)[:200]})
        return mock0(point, detail)

    gw.chat, gw._post, gw.mock = chat, _post, mock


def child_main(argv):
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    install()
    import runpy
    sys.argv = [str(ROOT / "run.py"), *argv]
    runpy.run_path(str(ROOT / "run.py"), run_name="__main__")


# ===================================================================== 바깥(세계 준비 · 운전)
def live_env(home, out, *, answer="synth", book=None, bad=None, extra_roots=()):
    """실호출 갈래 환경 — 셸의 ONTO_* · 게이트웨이 설정을 빼고, 가짜 주소 · 모델을 준다(설정 파일 판독 끔)."""
    sys.path.insert(0, str(ROOT))
    from core.llm import gateway
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONTO_") and k not in gateway.CONFIG_KEYS}
    env.update(USE_MOCK="0", ONTO_CONFIG=os.devnull, ONTO_HOME=str(home), LLM_GATEWAY_URL=FAKE_URL, CHAT_MODEL=FAKE_MODEL,
               EMBED_MODEL=FAKE_EMBED, LLM_RETRY="0", LLM_TIMEOUT="5", PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", ONTO_LIVE_OUT=str(out), ONTO_LIVE_ANSWER=answer,
               ONTO_LIVE_ROOTS=os.pathsep.join(map(str, (home, out, *extra_roots))))
    if book:
        env["ONTO_LIVE_BOOK"] = str(book)
    if bad:
        env["ONTO_LIVE_BAD"] = ",".join(bad)
    return env


def mock_twin_env(home, out, fixtures):
    """같은 시나리오를 **mock 갈래**로 — 화면 서버 `mock_env` · `io_compare._env`와 같은 규칙(USE_MOCK=1 · fixture 사본 · mock 루트).

    가짜 응답기도 그대로 깐다 — mock 갈래에서 `_post`가 불리면 그 자체가 발견이다(기록에 남는다). `gateway.mock(tag)`도 적는다."""
    sys.path.insert(0, str(ROOT))
    from core.llm import gateway
    env = {k: v for k, v in gateway.isolated_env().items() if k not in gateway.MOCK_WORLD_ENV}
    shutil.copytree(ROOT / "tests" / "fixtures", fixtures, ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
    env.update(USE_MOCK="1", ONTO_CONFIG=os.devnull, ONTO_FIXTURES=str(fixtures), ONTO_MOCK_HOME=str(home),
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", ONTO_LIVE_OUT=str(out),
               ONTO_LIVE_ANSWER="synth", ONTO_LIVE_ROOTS=os.pathsep.join(map(str, (home, out, fixtures))))
    return env


def _child(argv):
    return [sys.executable, str(HERE), "child", *argv]


def _first_say(need):
    opts = need.get("options") or []
    return {"say": opts[0].get("say", "")} if opts else {"say": ""}


def drive(argv, answers, picks, env, wait=300):
    """`--io json`으로 돌리며 need마다 시나리오 답 · 다 쓰면 첫 선택지(실호출 전용 표시)."""
    p = subprocess.Popen(_child([*argv, "--io", "json", "--by", BY]), cwd=str(ROOT), env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    screen, needs, events, buf, t0 = [], [], [], b"", time.time()
    while True:
        ch = p.stdout.read1(65536)
        if not ch:
            break
        buf += ch
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if not line.startswith(RS):
                screen.append(line.decode("utf-8", "replace"))
                continue
            msg = json.loads(line[1:].decode("utf-8"))
            if msg.get("t") != "need":
                events.append(msg)
                continue
            k = len(needs)
            if k < len(answers):
                pk = (picks or [])[k] if k < len(picks or []) else None
                ans, extra = ({"pick": pk} if pk is not None else {"say": answers[k]}), False
            else:
                ans, extra = _first_say(msg), True
            needs.append({"site": msg.get("site"), "kind": msg.get("kind"), "q": (msg.get("q") or msg.get("text") or "")[:300],
                          "sent": ans, "extra": extra})
            with contextlib.suppress(BrokenPipeError):
                p.stdin.write((json.dumps({"need": msg["id"], "by": BY, **ans}, ensure_ascii=False) + "\n").encode("utf-8"))
                p.stdin.flush()
        if time.time() - t0 > wait:
            p.kill()
            screen.append("[llm_live] 기다림 초과 — 끝냈다")
            break
    rc = p.wait()
    return "\n".join(screen) + buf.decode("utf-8", "replace"), needs, events, rc


def find(name):
    for d in SCEN_DIRS:
        f = d / f"{name}.json"
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
    raise SystemExit(f"[llm_live] 시나리오 없음: {name}")


def pre(x, gen, env):
    gen.mkdir(parents=True, exist_ok=True)
    if "copy" in x:
        shutil.copy(ROOT / x["copy"], gen / x["to"])
    elif "ppt" in x:
        code = "import sys;sys.path.insert(0,'tests');from fixtures.make_ppt import build_interpret;build_interpret(sys.argv[1])"
        subprocess.run([sys.executable, "-c", code, str(gen / x["ppt"])], cwd=str(ROOT), env=env, check=True,
                       capture_output=True, timeout=120)
    elif "regen" in x:                  # mock 재생성 답(flows.MOCK_REGEN) — mock 쌍둥이 세계의 fixture 사본에만(화면 서버 `_pre`와 같다)
        if env.get("USE_MOCK") != "1":
            return
        fx = Path(env["ONTO_FIXTURES"]) / "fixtures"
        for n in range(1, int(x.get("upto", 30)) + 1):
            shutil.copy(ROOT / (x["src"] + ".py"), fx / "adapters" / f"{x['regen']}_rev{n}.py")
            shutil.copy(ROOT / (x["src"] + ".json"), fx / "schemas" / f"{x['regen']}_rev{n}.json")
    elif "knobs" in x:
        home = Path(env.get("ONTO_HOME") or env["ONTO_MOCK_HOME"])
        home.mkdir(parents=True, exist_ok=True)
        (home / "knobs.json").write_text(json.dumps(x["knobs"]), encoding="utf-8")
    elif "file" in x:                   # 실호출 시나리오 전용 — 상태 루트 안에 파일 하나(사람이 쓴 자산 자리)
        f = Path(env.get("ONTO_HOME") or env["ONTO_MOCK_HOME"]) / x["file"]
        f.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / x["from"], f)


def run_one(name, *, out=None, answer="synth", book=None, bad=None, keep=True, mock=False):
    sc = find(name)
    out = Path(out or tempfile.mkdtemp(prefix=f"live_{name}_"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "requests.jsonl").write_text("", encoding="utf-8")
    home, gen = out / "home", out / "gen"
    env = mock_twin_env(home, out, out / "fixtures") if mock else live_env(home, out, answer=answer, book=book, bad=bad)
    sub = lambda argv: [a.replace("{GEN}", str(gen)) for a in argv]          # noqa: E731
    setup = []
    # 실호출 루트는 레포 seed를 덮지 않는다(운영과 같다 — B79 ①) · 사내는 사람이 층 자산을 놓는다(런북 단계 1 `cp -r`).
    # 여기서는 mock 세계와 같은 레포 seed 층을 놓는다 — 층 내용이 mock 세계와 같아야 두 길을 비교할 수 있다.
    home.mkdir(parents=True, exist_ok=True)
    if not (home / "layers").exists():
        shutil.copytree(ROOT / "layers", home / "layers", ignore=shutil.ignore_patterns("__pycache__"))
    for argv in (["init", "--fresh", "--all", "--yes"], ["bootstrap"]):
        r = subprocess.run(_child(argv), cwd=str(ROOT), env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           encoding="utf-8", errors="replace")
        setup.append({"argv": argv, "rc": r.returncode, "tail": (r.stdout + r.stderr)[-1500:]})
    for x in sc.get("pre", []):
        pre(x, gen, env)
    for argv in sc.get("setup", []):
        r = subprocess.run(_child(sub(argv)), cwd=str(ROOT), env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           encoding="utf-8", errors="replace")
        setup.append({"argv": argv, "rc": r.returncode, "tail": (r.stdout + r.stderr)[-1500:]})
    chain = sc.get("chain") or [{"run": sc["run"], "say": sc.get("say", []), "pick": sc.get("pick")}]
    screen, needs, rcs = "", [], []
    for i, st in enumerate(chain):
        with open(out / "requests.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "step", "step": i, "run": st["run"]}, ensure_ascii=False) + "\n")
        argv_ = sub(st["run"]) + (["--allow-mock"] if mock and "--allow-mock" not in st["run"] else [])   # mock 산출 허락(cli/_gate.py — 화면 서버와 같다)
        sc_, nd, _ev, rc_ = drive(argv_, st.get("say", []), st.get("pick"), env)
        screen += f"\n===== [{i}] {' '.join(st['run'])} → rc {rc_}\n" + sc_
        needs += [{**n, "step": i} for n in nd]
        rcs.append(rc_)
        if rc_ != 0 and not st.get("may_fail"):
            break
    rc = next((r for r in rcs if r), 0) if len(rcs) == len(chain) else (rcs[-1] or 1)
    (out / "screen.txt").write_text(screen, encoding="utf-8")
    (out / "needs.jsonl").write_text("".join(json.dumps(n, ensure_ascii=False) + "\n" for n in needs), encoding="utf-8")
    reqs = [json.loads(l) for l in (out / "requests.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    by = {}
    for r in reqs:
        if r["kind"] == "step":
            continue
        k = f"{r['kind']}:{r.get('tag')}"
        by[k] = by.get(k, 0) + 1
    summ = {"scenario": name, "mode": "mock" if mock else "live", "rc": rc, "rcs": rcs, "setup": [(s["argv"], s["rc"]) for s in setup], "calls": by,
            "needs": [n["site"] for n in needs], "extra_needs": [n["site"] for n in needs if n["extra"]],
            "errors": [r["error"] for r in reqs if r["kind"] == "error"],
            "strict_bad": [r["tag"] for r in reqs if r.get("strict_issues")],
            "answered": sorted({f"{r['tag']}={r.get('answered')}" for r in reqs if r.get("answered")}), "out": str(out)}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "setup.json").write_text(json.dumps(setup, ensure_ascii=False, indent=1), encoding="utf-8")
    return summ, screen


def _flat(x, pre=""):
    if isinstance(x, dict):
        for k in sorted(x):
            yield from _flat(x[k], f"{pre}.{k}" if pre else str(k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _flat(v, f"{pre}[{i}]")
    else:
        yield pre, x


def snap_of(run):
    sys.path.insert(0, str(ROOT))
    from tools import io_compare
    run = Path(run)
    return io_compare.snapshot(run / "home", roots=(str(run / "home"), str(run / "fixtures"), str(run), str(ROOT)))


def diff_snaps(sa, sb):
    """`{"graphs": 같음/다름, "only_a", "only_b", "differ": {파일: [(경로, a, b)…]}}` — 판 기록(시각 · 판 번호)은 스냅숏 규칙이 이미 뺐다."""
    fa, fb = sa["files"], sb["files"]
    res = {"graphs_same": sa["graphs"] == sb["graphs"], "graphs_a": sorted(sa["graphs"]), "graphs_b": sorted(sb["graphs"]),
           "rejects": [sa["rejects"], sb["rejects"]], "only_a": sorted(set(fa) - set(fb)), "only_b": sorted(set(fb) - set(fa)),
           "differ": {}}
    for k in sorted(set(fa) & set(fb)):
        if fa[k] == fb[k]:
            continue
        if isinstance(fa[k], (dict, list)) and isinstance(fb[k], (dict, list)):
            da, db = dict(_flat(fa[k])), dict(_flat(fb[k]))
            res["differ"][k] = [(p, da.get(p), db.get(p)) for p in sorted(set(da) | set(db)) if da.get(p) != db.get(p)]
        else:
            res["differ"][k] = [("(전체)", str(fa[k])[:120], str(fb[k])[:120])]
    return res


def diff_main(a, b, show=3):
    r = diff_snaps(snap_of(a), snap_of(b))
    print(f"그래프 해시 {'같음' if r['graphs_same'] else '다름'} · 층 {r['graphs_a']} / {r['graphs_b']} · 거부 {r['rejects']}")
    print(f"한쪽에만: a {len(r['only_a'])} · b {len(r['only_b'])} · 내용 다름 {len(r['differ'])}")
    for k in r["only_a"]:
        print(f"  a만  {k}")
    for k in r["only_b"]:
        print(f"  b만  {k}")
    for k, rows in r["differ"].items():
        print(f"  다름 {k} — {len(rows)}곳")
        for p, x, y in rows[:show]:
            print(f"       {p}: {json.dumps(x, ensure_ascii=False)[:90]}  ↔  {json.dumps(y, ensure_ascii=False)[:90]}")
    (a / f"diff_vs_{b.name}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return 0 if r["graphs_same"] and not (r["only_a"] or r["only_b"] or r["differ"]) else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "child":
        return child_main(argv[1:])
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("name")
    r.add_argument("--out")
    r.add_argument("--answer", default="synth", choices=("synth", "book"))
    r.add_argument("--book")
    r.add_argument("--bad", action="append", default=[])
    r.add_argument("--tail", type=int, default=25)
    r.add_argument("--mock", action="store_true", help="같은 시나리오를 mock 갈래로(대조용 쌍둥이)")
    d = sp.add_parser("diff", help="두 실행(out 폴더)의 상태 스냅샷 대조 — io_compare.snapshot 규칙")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--show", type=int, default=3, help="다른 파일마다 보일 차이 줄 수")
    sp.add_parser("list")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for d in SCEN_DIRS:
            for f in sorted(d.glob("*.json")) if d.is_dir() else []:
                print(f"{f.stem:28} {json.loads(f.read_text(encoding='utf-8')).get('what', '')[:90]}")
        return 0
    if a.cmd == "diff":
        return diff_main(Path(a.a), Path(a.b), a.show)
    sc = find(a.name)
    book = a.book or (str(ROOT / sc["book"]) if sc.get("book") else None)
    summ, screen = run_one(a.name, out=a.out, answer="book" if book else a.answer, book=book, bad=a.bad, mock=a.mock)
    print(json.dumps(summ, ensure_ascii=False, indent=1))
    if a.tail:
        print("\n".join(screen.splitlines()[-a.tail:]))
    return 0 if summ["rc"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
