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
import queue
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


def _win_path(r, fn):
    """Windows 긴 이름 · 짧은 이름(8.3) — 실패하면 None."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        n = getattr(ctypes.windll.kernel32, fn)(str(r), buf, 32768)
        return buf.value if 0 < n < 32768 else None
    except Exception:  # noqa: BLE001 — 없으면 그 꼴만 빠진다
        return None


def root_forms(r):
    """경로 하나가 글 속에 나타날 수 있는 꼴 — 고정 길이 목록(같은 차례 = 같은 꼴).

    Windows는 같은 폴더가 짧은 이름(`RUNNER~1` · 한글 사용자 이름의 임시 폴더)과 긴 이름으로 섞여 찍히고,
    JSON 안에서는 역슬래시가 두 번 · 네 번(JSON 속 JSON)으로 늘어난다. Linux에서는 모든 꼴이 원래 경로 하나다."""
    r = str(r)
    bases = [r, r, r, r]
    if os.name == "nt":
        bases[1] = _win_path(r, "GetLongPathNameW") or r
        bases[2] = _win_path(r, "GetShortPathNameW") or r
        with contextlib.suppress(OSError, RuntimeError):
            bases[3] = str(Path(r).resolve())
    out = []
    for n in (4, 2, 1):
        out += [b.replace("\\", "\\" * n) for b in bases]
    out += [b.replace("\\", "/") for b in bases]
    return out


def norm_text(s, roots=()):
    """녹화 키용 정규형 — 임시 경로 · 시각 · ULID를 지운다. 줄끝(CRLF)과 JSON 속 역슬래시 경로(Windows)도 같은 꼴로."""
    s = s.replace("\r\n", "\n").replace("\\r\\n", "\\n")
    forms = {f for x in roots if x for f in root_forms(x) if f}
    for r in sorted(forms, key=len, reverse=True):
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
    """답 책에서 그 요청의 답 — `[{"tag", "contains"?, "answer"}]` 중 태그가 같고 `contains`가 요청 글에 있는 첫 줄 ·
    `{"$include": "<레포 경로>"}` 줄은 그 자리에서 다른 책을 이어 찾는다(앞 줄이 먼저)."""
    for row in book:
        if row.get("$include"):
            got = _book_answer(json.loads((ROOT / row["$include"]).read_text(encoding="utf-8")), point, tag, text)
            if got is not None:
                return got
            continue
        if row.get("tag") not in (tag, point):
            continue
        c = row.get("contains")
        if c and c not in text:
            continue
        return row["answer"]
    return None


def _ids(s):
    """요청 · 응답 안의 ULID(노드 id) — 나온 순서대로 · 겹침 없이. 실행마다 새로 나므로 재생은 **자리**로 옮긴다."""
    seen = []
    for m in ULID.findall(s):
        if m not in seen:
            seen.append(m)
    return seen


def key_parts(payload, roots=()):
    """녹화 키를 이루는 조각별 정규형 — 메시지마다, user 글이 JSON이면 그 키마다. 재생 누락 때 **어느 조각이 달라졌는지** 짚는 데 쓴다."""
    body = {k: v for k, v in payload.items() if k != "model"}
    out = {}
    for k, v in body.items():
        if k != "messages":
            out[k] = norm_text(json.dumps(v, ensure_ascii=False, sort_keys=True), roots)
            continue
        for i, m in enumerate(v or []):
            c = m.get("content")
            if isinstance(c, list):
                c = "".join(p_.get("text", "") if isinstance(p_, dict) and p_.get("type") == "text" else "<IMG>" for p_ in c)
            try:
                obj = json.loads(c) if isinstance(c, str) else None
            except ValueError:
                obj = None
            if isinstance(obj, dict):
                for kk, vv in obj.items():
                    out[f"m{i}.{kk}"] = norm_text(json.dumps(vv, ensure_ascii=False, sort_keys=True), roots)
            else:
                out[f"m{i}"] = norm_text(c if isinstance(c, str) else json.dumps(c, ensure_ascii=False), roots)
    return out


def _h(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:10]


def miss_detail(tape, row, payload, roots):
    """재생 누락 — 같은 태그 녹화 중 조각이 가장 많이 같은 것과 비교해, 다른 조각 이름과 이번 값의 앞부분."""
    d = tape / re.sub(r"[^A-Za-z0-9_]", "Q", row["tag"]) if tape else None
    if not d or not d.is_dir():
        return {"nearest": "(이 태그 녹화 폴더 없음)", "differ": []}
    now = key_parts(payload, roots)
    best = None
    for f in sorted(d.glob("*.json")):
        parts = json.loads(f.read_text(encoding="utf-8")).get("parts") or {}
        diff = sorted(k for k in set(now) | set(parts) if _h(now.get(k, "")) != parts.get(k))
        if best is None or len(diff) < len(best[1]):
            best = (f.stem, diff)
    if best is None:
        return {"nearest": "(이 태그 녹화 없음)", "differ": []}
    return {"nearest": best[0], "differ": [{"part": k, "now": now.get(k, "<없음>")[:300]} for k in best[1][:6]]}


def tape_put(tape, row, payload, res, roots):
    """녹화 한 줄 — `<tape>/<태그>/<키>.json` = {요청 정규형 요약 · 요청 속 id 순서 · 응답 원문}."""
    body = json.dumps({k: v for k, v in payload.items() if k != "model"}, ensure_ascii=False, sort_keys=True)
    d = tape / re.sub(r"[^A-Za-z0-9_]", "Q", row["tag"])
    d.mkdir(parents=True, exist_ok=True)
    rec = {"tag": row["tag"], "key": row["key"], "ids": _ids(body), "res": res,
           "chars": len(body), "parts": {k: _h(v) for k, v in key_parts(payload, roots).items()}}
    (d / f"{row['key']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")


def tape_get(tape, row, payload, roots):
    """재생 — 같은 키의 녹화 응답 · 녹화 때 요청의 id를 **같은 자리**의 이번 id로 바꿔서."""
    if tape is None:
        return None
    p = tape / re.sub(r"[^A-Za-z0-9_]", "Q", row["tag"]) / f"{row['key']}.json"
    if not p.exists():
        return None
    rec = json.loads(p.read_text(encoding="utf-8"))
    now = _ids(json.dumps({k: v for k, v in payload.items() if k != "model"}, ensure_ascii=False, sort_keys=True))
    txt = json.dumps(rec["res"], ensure_ascii=False)
    for old, new in zip(rec.get("ids") or [], now):
        txt = txt.replace(old, new)
    return {**rec, "res": json.loads(txt)}


def install(lazy=False, gw=None):
    if gw is None:
        from core.llm import gateway as gw
    if getattr(gw, "_LIVE_INSTALLED", False):        # 자식 프로세스(sitecustomize)와 child가 겹쳐도 한 번만
        return
    gw._LIVE_INSTALLED = True
    out = Path(os.environ["ONTO_LIVE_OUT"])
    mode = os.environ.get("ONTO_LIVE_ANSWER", "synth")
    bad = dict(x.split(":", 1) for x in filter(None, os.environ.get("ONTO_LIVE_BAD", "").split(",")))
    # `태그:꼴@n` — 그 태그의 n번째 호출부터만 틀린 꼴(예: embed:empty@3 — 사전 점검 · 첫 호출은 지나 본 단계에서 깨지는지)
    bad_from = {t: int(k.split("@", 1)[1]) for t, k in bad.items() if "@" in k}
    bad = {t: k.split("@", 1)[0] for t, k in bad.items()}
    seen_n = {}

    def is_bad(t):
        seen_n[t] = seen_n.get(t, 0) + 1
        return t in bad and seen_n[t] >= bad_from.get(t, 1)
    book = json.loads(Path(os.environ["ONTO_LIVE_BOOK"]).read_text(encoding="utf-8")) if os.environ.get("ONTO_LIVE_BOOK") else []
    roots = tuple(filter(None, os.environ.get("ONTO_LIVE_ROOTS", "").split(os.pathsep))) + (str(ROOT),)
    # 부른 자리(`at`)를 셀 때 건너뛸 파일 — 이 파일 · 게이트웨이 · 작업대의 LLM 관측(llm_tap — 화면 경로에서 chat을 한 겹 더 감싼다)
    skip = {str(HERE), gw.__file__, str(ROOT / "platform" / "backend" / "llm_tap.py")}
    chat0, post0 = gw.chat, gw._post
    tape = Path(os.environ["ONTO_LIVE_TAPE"]) if os.environ.get("ONTO_LIVE_TAPE") else None
    # 녹화(record)의 진짜 호출 수 상한 — 태그마다 cap건만 진짜로 보내고 나머지는 답 책 답(테이프에도 남김 · 재생이 같게)
    cap = int(os.environ.get("ONTO_LIVE_RECORD_CAP") or 0)
    only = set(filter(None, os.environ.get("ONTO_LIVE_RECORD_ONLY", "").split(",")))
    reserved = {}

    def may_record(tag):
        if only and tag not in only:
            return False
        if cap <= 0:
            return True
        with _LOCK:                                                # 자식 프로세스 몫까지 — requests.jsonl의 녹화 줄을 센다
            done = sum(1 for l in (out / "requests.jsonl").read_text(encoding="utf-8").splitlines()
                       if l.strip() and json.loads(l).get("tag") == tag and json.loads(l).get("answered") == "record")
            if done + reserved.get(tag, 0) >= cap:
                return False
            reserved[tag] = reserved.get(tag, 0) + 1
            return True

    def recorded(tag):
        with _LOCK:
            reserved[tag] = reserved.get(tag, 1) - 1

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
        imgs = sum(1 for m in msgs if isinstance(m.get("content"), list)
                   for p_ in m["content"] if isinstance(p_, dict) and p_.get("type") == "image_url")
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
            if is_bad("embed"):                                      # 받는 쪽 시험 — 임베딩 응답의 틀린 꼴(13 회차 · 지점 ③)
                kind = bad["embed"]
                row.update(answered=f"bad:{kind}")
                write(row)
                if kind == "notjson":                                # 진짜 `_post`는 본문을 json.loads 한다 — 그 자리의 예외 그대로
                    raise json.JSONDecodeError("Expecting value", "<html>gateway error</html>", 0)
                return {"empty": {"data": [], "usage": {"prompt_tokens": 0, "total_tokens": 0}},
                        "nokeys": {},
                        "wrongtype": {"data": [{"embedding": "벡터 아님", "index": 0}],
                                      "usage": {"prompt_tokens": 0, "total_tokens": 0}}}[kind]
            if mode == "record" and may_record("embed"):          # 진짜 게이트웨이 — 받은 그대로 녹화
                try:
                    res = post0(url, payload, key, timeout)
                    tape_put(tape, row, payload, res, roots)
                    row.update(answered="record")
                    write(row)
                finally:
                    recorded("embed")
                return res
            if mode == "replay":
                got = tape_get(tape, row, payload, roots)
                if got is not None:
                    row.update(answered="replay")
                    write(row)
                    return got["res"]
                if (Path(tape) / "embed").is_dir():                  # 임베딩을 녹화한 테이프에서 빠진 요청 — 조용히 대체하지 않고 멈춘다
                    row.update(answered="replay-miss", miss=miss_detail(tape, row, payload, roots))
                    write(row)
                    raise gw.GatewayError(f"녹화에 없는 임베딩 요청 — 키 {row['key']}(입력이 녹화 때와 다르다)") \
                        if hasattr(gw, "GatewayError") else RuntimeError(f"녹화에 없는 임베딩 요청 — 키 {row['key']}")
                row.update(answered="hash(테이프에 임베딩 없음)")    # 답 책으로 만든 테이프 — 임베딩은 해시 벡터(표시해 둔다)
            vecs = []
            for s in inp:
                h = hashlib.sha256(str(s).encode("utf-8")).digest()
                vecs.append([(h[i] - 128) / 128 for i in range(EMBED_DIM)])
            res = {"data": [{"embedding": v, "index": i} for i, v in enumerate(vecs)], "usage": {"prompt_tokens": 0, "total_tokens": 0}}
            if mode == "record":                                     # 상한 밖 임베딩 — 해시 벡터를 테이프에도(재생이 같게)
                row.update(answered="hash(녹화 상한 밖)")
                tape_put(tape, row, payload, res, roots)
            write(row)
            return res
        if is_bad(tag):
            content, how = bad_answer(bad[tag], schema), f"bad:{bad[tag]}"
        elif mode == "record" and may_record(tag):                   # 진짜 게이트웨이 — 받은 응답 그대로 녹화 · 돌려준다
            try:
                res = post0(url, payload, key, timeout)
                tape_put(tape, row, payload, res, roots)
                content = ((res.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                row.update(answered="record", answer=content[:4000])
                write(row)
            finally:
                recorded(tag)
            return res
        elif mode == "replay":
            got = tape_get(tape, row, payload, roots)
            if got is None:
                row.update(answered="replay-miss", miss=miss_detail(tape, row, payload, roots))
                write(row)
                raise gw.GatewayError(f"녹화에 없는 요청 — 키 {row['key']} · 태그 {tag}(입력이 녹화 때와 다르다)") \
                    if hasattr(gw, "GatewayError") else RuntimeError(f"녹화에 없는 요청 — 키 {row['key']}")
            row.update(answered="replay", answer=json.dumps(got["res"], ensure_ascii=False)[:4000])
            write(row)
            return got["res"]
        elif mode in ("book", "record"):                             # record에서 여기 오면 상한 · 거름 밖 — 답 책 답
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
            if mode == "record":
                how = f"{how}(녹화 상한 밖)"
        else:
            content, how = (json.dumps(synth(schema), ensure_ascii=False) if schema else ""), "synth"
        row.update(answered=how, answer=content[:4000])
        write(row)
        res = {"choices": [{"message": {"role": "assistant", "content": content}}],
               "usage": {"prompt_tokens": len(text) // 4, "completion_tokens": len(content) // 4,
                         "total_tokens": (len(text) + len(content)) // 4}}
        if tape and (os.environ.get("ONTO_LIVE_TAPE_WRITE") == "1" or mode == "record"):   # 답 책 답도 녹화 꼴로(재생 장치 시험 · 상한 밖)
            tape_put(tape, row, payload, res, roots)
        return res

    mock0 = gw.mock

    def mock(point, detail=""):                                   # mock 쌍둥이 — 어느 지점이 조립 전에 답했는가
        write({"kind": "mock", "tag": point, "at": _where(skip), "detail": str(detail)[:200]})
        return mock0(point, detail)

    gw.chat, gw._post, gw.mock = chat, _post, mock
    # 답 책 함수가 「그 호출의 재료」(조립 전 인자)를 보게 — mock 갈래가 같은 재료로 냈을 답을 실응답 꼴로 만들 때 쓴다.
    # 조립 · 보내기는 손대지 않는다(인자를 적어 두기만) · 원본 함수는 그대로 부른다.
    gw._LIVE_CTX = threading.local()

    def wrap_extract(_ex):
        cand0 = _ex._candidates_for

        def _candidates_for(chunk_id, chunk, cfg, vocab, image=None):
            gw._LIVE_CTX.extract = (chunk_id, chunk, cfg, vocab)
            try:
                return cand0(chunk_id, chunk, cfg, vocab, image=image) if image is not None else cand0(chunk_id, chunk, cfg, vocab)
            finally:
                gw._LIVE_CTX.extract = None
        _ex._candidates_for = _candidates_for
    if lazy:                                   # 자식 프로세스 — 그 프로세스가 스스로 부를 때만(적재 모듈 목록을 바꾸지 않는다 · 관문 G54)
        after_import("core.build.extract", wrap_extract)
        return
    try:
        from core.build import extract as _ex
        wrap_extract(_ex)
    except Exception as e:                                        # noqa: BLE001
        write({"kind": "error", "tag": "install", "error": f"extract 재료 기록 못 함 — {e}"})


def after_import(name, fn):
    """모듈 `name`이 **그 프로세스 스스로** 적재될 때 `fn(모듈)` — 이미 있으면 바로. 적재를 일으키지 않는다."""
    import importlib.abc
    import importlib.machinery
    if name in sys.modules:
        fn(sys.modules[name])
        return

    class _Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path, target=None):
            if fullname != name:
                return None
            spec = importlib.machinery.PathFinder.find_spec(fullname, path)
            if spec is None or spec.loader is None:
                return spec
            ld = spec.loader
            exec0 = ld.exec_module

            def exec_module(module):
                exec0(module)
                try:
                    fn(module)
                finally:
                    with contextlib.suppress(ValueError):
                        sys.meta_path.remove(self)
            ld.exec_module = exec_module
            return spec
    sys.meta_path.insert(0, _Finder())


def child_main(argv):
    if os.environ.get("ONTO_LIVE_HIDE"):
        hide_tools(os.environ["ONTO_LIVE_HIDE"].split(","))
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    install()
    import runpy
    sys.argv = [str(ROOT / "run.py"), *argv]
    runpy.run_path(str(ROOT / "run.py"), run_name="__main__")


# ===================================================================== 바깥(세계 준비 · 운전)
def live_env(home, out, *, answer="synth", book=None, bad=None, extra_roots=(), tape=None, tape_write=False, real_config=None,
             record_cap=0, record_only=()):
    """실호출 갈래 환경 — 셸의 ONTO_* · 게이트웨이 설정을 빼고, 가짜 주소 · 모델을 준다(설정 파일 판독 끔)."""
    sys.path.insert(0, str(ROOT))
    from core.llm import gateway
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONTO_") and k not in gateway.CONFIG_KEYS}
    env.update(USE_MOCK="0", ONTO_CONFIG=os.devnull, ONTO_HOME=str(home), LLM_GATEWAY_URL=FAKE_URL, CHAT_MODEL=FAKE_MODEL,
               EMBED_MODEL=FAKE_EMBED, LLM_RETRY="0", LLM_TIMEOUT="5", PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", ONTO_LIVE_OUT=str(out), ONTO_LIVE_ANSWER=answer,
               ONTO_LIVE_ROOTS=os.pathsep.join(map(str, (home, out, *extra_roots))),
               LLM_CONCURRENCY=os.environ.get("PROBE_CONCURRENCY") or "1")   # 탐침 동시 수 — 기본 1(요청 차례 대조) · 서버 probe_env와 같다
    if book:
        env["ONTO_LIVE_BOOK"] = str(book)
    if bad:
        env["ONTO_LIVE_BAD"] = ",".join(bad)
    if real_config:                     # 녹화(record) — **진짜 게이트웨이**: 사람이 둔 llm.json을 읽고 가짜 주소 · 모델을 뺀다
        env["ONTO_CONFIG"] = str(real_config)
        for k in ("LLM_GATEWAY_URL", "CHAT_MODEL", "EMBED_MODEL", "LLM_RETRY", "LLM_TIMEOUT"):
            env.pop(k, None)
        if "embed" not in (record_only or ()):
            # 임베딩을 녹화하지 않으면 **이 장치의 해시 벡터**로 — 사내 설정이 로컬 모델(EMBED_BACKEND=local)이어도.
            # 로컬 모델 벡터는 테이프에 남지 않아 다른 기계의 재생(해시 벡터)과 후보 좁힘이 갈라진다.
            env["EMBED_BACKEND"] = "gateway"
    if record_cap:
        env["ONTO_LIVE_RECORD_CAP"] = str(record_cap)
    if record_only:
        env["ONTO_LIVE_RECORD_ONLY"] = ",".join(record_only)
    if tape:
        env["ONTO_LIVE_TAPE"] = str(tape)
        if tape_write:
            env["ONTO_LIVE_TAPE_WRITE"] = "1"
    # 원본이 따로 띄우는 파이썬 프로세스(예: 등록 예행 cli/register/rehearsal.py:175)도 가짜 응답기를 거치게
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(HERE.parent / "live_site"), env.get("PYTHONPATH"))))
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


def _wchan(pid):
    try:
        return Path(f"/proc/{pid}/wchan").read_text()
    except OSError:
        return "?"


def _pump(stream, q):
    while True:
        try:
            ch = stream.read1(65536)
        except (OSError, ValueError):
            ch = b""
        q.put(ch)
        if not ch:
            return


def drive(argv, answers, picks, env, wait=600, idle=90, expect=None):
    """`--io json`으로 돌리며 need마다 시나리오 답 · 다 쓰면 첫 선택지(실호출 전용 표시)."""
    p = subprocess.Popen(_child([*argv, "--io", "json", "--by", BY]), cwd=str(ROOT), env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    screen, needs, events, buf, t0 = [], [], [], b"", time.time()
    last, cur, j = time.time(), None, [0]
    # 출력은 읽는 실 하나가 큐로 넘긴다 — select는 Windows에서 파이프를 못 기다린다(사내 PC 녹화 · 리눅스와 같은 한 길)
    q, ended = queue.Queue(), None
    threading.Thread(target=_pump, args=(p.stdout, q), daemon=True).start()
    while True:
        try:
            ch = q.get(timeout=1.0)
        except queue.Empty:
            if p.poll() is not None:
                ended = ended or time.time()
                if time.time() - ended > 10:        # 끝났는데 파이프가 안 닫힌다(손자 프로세스) — 더 기다리지 않는다
                    break
            elif time.time() - last > idle:
                # 출력 없이 오래 멈췄다 — need를 내지 않고 표준 입력을 기다리면 이렇게 된다(판단 통로 밖의 물음 · 발견으로 남긴다)
                screen.append(f"[llm_live] {idle}초 동안 출력 없음 — need 없이 멈춤(입력 대기 {_wchan(p.pid)}) · 끝냈다")
                p.kill()
                break
            elif time.time() - t0 > wait:
                p.kill()
                screen.append("[llm_live] 기다림 초과 — 끝냈다")
                break
            continue
        if not ch:
            break
        last = time.time()
        buf += ch
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if not line.startswith(RS):
                screen.append(line.decode("utf-8", "replace"))
                continue
            msg = json.loads(line[1:].decode("utf-8"))
            if msg.get("t") == "event" and msg.get("ev") == "통로 오류" and cur:
                # 시나리오 답이 이 자리 선택지에 맞지 않았다(실호출 쪽 자리 차례 · 선택지가 mock과 다름) — 첫 선택지로 다시 답한다
                ans = _first_say(cur)
                needs[-1].update(retry=msg.get("why"), sent2=ans, extra=True)
                with contextlib.suppress(BrokenPipeError):
                    p.stdin.write((json.dumps({"need": cur["id"], "by": BY, **ans}, ensure_ascii=False) + "\n").encode("utf-8"))
                    p.stdin.flush()
                continue
            if msg.get("t") != "need":
                events.append(msg)
                continue
            cur = msg
            site = msg.get("site")
            # 답은 **자리 이름으로 맞춘다**(mock 쌍둥이의 자리 차례가 있으면) — 실호출에만 있는 자리가 끼어도 뒤 답이 밀리지 않게
            use = (j[0] < len(answers)) and (expect is None or (j[0] < len(expect) and expect[j[0]] == site))
            if use:
                pk = (picks or [])[j[0]] if j[0] < len(picks or []) else None
                ans, extra = ({"pick": pk} if pk is not None else {"say": answers[j[0]]}), False
                j[0] += 1
            else:
                ans, extra = _first_say(msg), True
            needs.append({"site": site, "kind": msg.get("kind"), "q": (msg.get("q") or msg.get("text") or "")[:300],
                          "options": [o.get("verb") for o in msg.get("options") or []], "sent": ans, "extra": extra})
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


# 내장 이름 그대로는 실호출에서 등록할 수 없다 — `core/state/registry.register`가 내장 이름 충돌을 모드와 무관하게 거부한다
# (조회 `all_doc_types`는 실호출에서 내장을 빼는데 등록 거부는 빼지 않는다 — 원본 회차 안건). 그래서 `_live`를 붙여 등록한다.
PREP_BUILTIN = (("cp_live", "process", "tests/fixtures/raw/CP01.xlsx"), ("pfmea_live", "quality", "tests/fixtures/raw/PFMEA01.xlsx"))


def run_one(name, *, out=None, answer="synth", book=None, bad=None, keep=True, mock=False, prep_builtin=False, expect=None,
            tape=None, tape_write=False, real_config=None, record_cap=0, record_only=(), hide=None):
    sc = find(name)
    if hide is None and answer == "replay" and tape:
        hide = tape_hide(tape)                             # 녹화한 기계에 없던 도구(PyMuPDF · soffice)는 가리고 재생한다(캡처 · 쪽 그림이 같아야 같은 요청)
    hide = tuple(hide or ())
    out = Path(out or tempfile.mkdtemp(prefix=f"live_{name}_"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "requests.jsonl").write_text("", encoding="utf-8")
    home, gen = out / "home", out / "gen"
    env = mock_twin_env(home, out, out / "fixtures") if mock else live_env(home, out, answer=answer, book=book, bad=bad,
                                                                          tape=tape, tape_write=tape_write, real_config=real_config,
                                                                          record_cap=record_cap, record_only=record_only)
    if hide and not mock:
        env["ONTO_LIVE_HIDE"] = ",".join(hide)
    if answer == "replay" and tape and (Path(tape) / "machine.json").exists():
        # 원본은 모델 이름을 상태에 남긴다(예: 표기 검토 기록) — 녹화 때 이름으로 재생해야 상태가 같다
        m = json.loads((Path(tape) / "machine.json").read_text(encoding="utf-8"))
        env.update({k: m[n] for k, n in (("CHAT_MODEL", "chat_model"), ("EMBED_MODEL", "embed_model")) if m.get(n)})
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
    if not mock and prep_builtin:
        # mock 세계는 내장 doc_type(cp · pfmea)을 등록 없이 쓴다(core/state/registry.py:108 — 내장은 mock 자산 · B70 ①).
        # 실호출 세계를 같은 출발점에 두려면 **그 이름을 등록해야 한다** — 사내도 같다(쓸 유형을 먼저 register).
        for dt, layer, doc in PREP_BUILTIN:
            for argv in (["register", "generate", dt, layer, doc], ["register", "confirm", dt, "--by", "시험"]):
                scr, nd, _e, rc_ = drive(argv, [], None, env)
                setup.append({"argv": argv, "rc": rc_, "needs": [n["site"] for n in nd], "tail": scr[-1500:]})
    for x in sc.get("pre", []):
        pre(x, gen, env)
    for argv in sc.get("setup", []):
        argv = [a for a in sub(argv) if not (a == "--allow-mock" and not mock)]
        scr, nd, _e, rc_ = drive(argv, [], None, env)                     # 준비 줄도 need에 첫 선택지로 답한다(멈추지 않게)
        setup.append({"argv": argv, "rc": rc_, "needs": [n["site"] for n in nd], "tail": scr[-1500:]})
    chain = sc.get("chain") or [{"run": sc["run"], "say": sc.get("say", []), "pick": sc.get("pick")}]
    screen, needs, rcs, subst = "", [], [], []
    for i, st in enumerate(chain):
        with open(out / "requests.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "step", "step": i, "run": st["run"]}, ensure_ascii=False) + "\n")
        argv_ = [a for a in sub(st["run"]) if not (a == "--allow-mock" and not mock)] + \
            (["--allow-mock"] if mock and "--allow-mock" not in st["run"] and st["run"][:1] in (["ingest-file"], ["register"]) else [])   # mock 산출 허락(cli/_gate.py — 화면 서버와 같다 · ops는 받지 않는다)
        if not mock and _no_capture_needed(argv_, hide):
            argv_ += ["--no-capture"]       # 이 기계(또는 테이프 조건)에 캡처 길이 없다 — 원본이 안내하는 대체 손잡이(기록에 남는다)
            subst.append({"step": i, "add": "--no-capture",
                          "why": "캡처 길 없음(" + (f"테이프 조건으로 {'·'.join(hide)} 가림" if hide else "PyMuPDF · soffice/옆 PDF") +
                                 ") — 사전 점검이 파싱 전에 멈춘다"})
        ex_ = None if expect is None else [n["site"] for n in expect if n.get("step") == i and not n.get("extra")]
        sc_, nd, _ev, rc_ = drive(argv_, st.get("say", []), st.get("pick"), env, expect=ex_)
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
            "answered": sorted({f"{r['tag']}={r.get('answered')}" for r in reqs if r.get("answered")}), "subst": subst, "out": str(out)}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    if tape and (tape_write or answer == "record"):
        Path(tape).mkdir(parents=True, exist_ok=True)       # 녹화한 기계 조건을 테이프에 남긴다(재생이 같은 조건을 고른다)
        names = {"chat_model": env.get("CHAT_MODEL"), "embed_model": env.get("EMBED_MODEL")}
        if real_config:                                     # 녹화 — 모델 이름은 사람이 둔 설정 파일에서(열쇠는 적지 않는다)
            with contextlib.suppress(Exception):
                cfg = json.loads(Path(real_config).read_text(encoding="utf-8-sig"))
                names = {"chat_model": cfg.get("CHAT_MODEL"), "embed_model": cfg.get("EMBED_MODEL")}
        (Path(tape) / "machine.json").write_text(json.dumps({**machine(hide), **names, "platform": sys.platform},
                                                            ensure_ascii=False), encoding="utf-8")
    (out / "setup.json").write_text(json.dumps(setup, ensure_ascii=False, indent=1), encoding="utf-8")
    return summ, screen


def _captures(argv):
    """PPT · PDF 인입 — 캡처 길(PyMuPDF)이 끼는 줄인가."""
    return bool(argv) and argv[0] == "ingest-file" and "--no-capture" not in argv and \
        any(str(a).lower().endswith((".pptx", ".ppt", ".pdf")) for a in argv[1:])


def machine(hide=()):
    """캡처에 끼는 이 기계의 도구 — PyMuPDF · soffice(원본 parser/render.py의 판정 그대로 · 가린 것은 없음으로)."""
    sys.path.insert(0, str(ROOT))
    from parser import render
    return {"pymupdf": "pymupdf" not in hide and render.pymupdf() is not None,
            "soffice": "soffice" not in hide and render.find_soffice()[0] is not None}


def tape_hide(tape):
    """테이프를 녹화한 기계에 없던 도구 중 여기에 있는 것 — 재생에서 가린다(machine.json이 없으면 가리지 않는다)."""
    f = Path(tape) / "machine.json"
    if not f.exists():
        return ()
    m, here = json.loads(f.read_text(encoding="utf-8")), machine()
    return tuple(k for k in ("pymupdf", "soffice") if m.get(k) is False and here[k])


PYMUPDF_MODS = ("pymupdf", "fitz", "pymupdf4llm", "pymupdf_layout")


def hide_tools(hide):
    """이 프로세스에서 도구를 없는 것처럼 — 그 도구 없이 녹화한 테이프를 같은 조건으로 재생(원본 코드는 그대로 · 찾기만 막는다)."""
    import importlib.abc
    if "pymupdf" in hide:
        class _Hide(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if fullname.split(".")[0] in PYMUPDF_MODS:
                    raise ModuleNotFoundError(f"No module named '{fullname}' (llm_live: 테이프 조건으로 가림)", name=fullname)
                return None
        for m in [m for m in sys.modules if m.split(".")[0] in PYMUPDF_MODS]:
            del sys.modules[m]
        sys.meta_path.insert(0, _Hide())
    if "soffice" in hide:
        after_import("parser.render", lambda m: setattr(m, "find_soffice", lambda: (None, None, "llm_live: 테이프 조건으로 가림")))


def _no_capture_needed(argv, hide=()):
    """실호출 PPT · PDF 인입에 캡처 길이 이 기계에 없는가 — 원본 판정(parser/render.capture_path) 그대로 · 가린 도구는 없음으로.
    있으면 원본 그대로(캡처 붙여) 돈다."""
    if not _captures(argv):
        return False
    try:
        sys.path.insert(0, str(ROOT))
        from parser import render
        f = next(a for a in argv[1:] if str(a).lower().endswith((".pptx", ".ppt", ".pdf")))
        if "pymupdf" in hide:
            return True
        ok, route, _why = render.capture_path(f)
        return not ok or ("soffice" in hide and route == render.SOFFICE)
    except Exception:
        return True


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
    return io_compare.snapshot(run / "home", roots=tuple(root_forms(x) for x in (run / "home", run / "fixtures", run, ROOT)))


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


def _one_pair(name, out, book):
    sc = find(name)
    bk = str(ROOT / sc["book"]) if sc.get("book") else str(ROOT / book)
    mk, _ = run_one(name, out=out / f"{name}__mock", mock=True)
    exp = [json.loads(l) for l in (out / f"{name}__mock" / "needs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    lv, _ = run_one(name, out=out / f"{name}__live", answer="book", book=bk, prep_builtin=True, expect=exp)
    d = diff_snaps(snap_of(out / f"{name}__mock"), snap_of(out / f"{name}__live"))
    noise = lambda k: k.endswith(".lock") or "/review/" in k and ("_rev" in k or k.endswith(("told.json", "adapter.py", "schema.json", "state.json", "view.html")))  # noqa: E731
    sites = lambda s_: [n for n in s_["needs"]]                                                                       # noqa: E731
    return {"name": name, "rc": [mk["rc"], lv["rc"]], "needs_same": sites(mk) == sites(lv),
            "needs_mock": mk["needs"], "needs_live": lv["needs"],
            "only_live_sites": sorted(set(lv["needs"]) - set(mk["needs"])), "only_mock_sites": sorted(set(mk["needs"]) - set(lv["needs"])),
            "live_calls": lv["calls"], "mock_calls": mk["calls"], "errors": lv["errors"], "strict_bad": lv["strict_bad"],
            "answered": lv["answered"], "graphs_same": d["graphs_same"], "rejects": d["rejects"],
            "files_differ": sorted(k for k in d["differ"] if not noise(k)),
            "only_mock_files": [k for k in d["only_a"] if not noise(k)], "only_live_files": [k for k in d["only_b"] if not noise(k)],
            "prep": [(x["argv"][:3], x["rc"]) for x in json.loads((out / f"{name}__live" / "setup.json").read_text(encoding="utf-8"))]}


def sweep_main(a):
    from concurrent.futures import ThreadPoolExecutor
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    names = a.only or sorted(f.stem for f in (ROOT / "tools" / "io_scenarios").glob("*.json"))
    with ThreadPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(lambda n: _one_pair(n, out, a.book), names))
    (out / "sweep.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(f"{r['name']:28} rc mock/live {r['rc']} · need 같음 {r['needs_same']} · 그래프 같음 {r['graphs_same']} · "
              f"다른 파일 {len(r['files_differ'])} · 실호출 {r['live_calls']} · mock {r['mock_calls']}")
        if r["only_live_sites"] or r["only_mock_sites"]:
            print(f"{'':28} 실호출에만 {r['only_live_sites']} · mock에만 {r['only_mock_sites']}")
        if r["errors"]:
            print(f"{'':28} 오류 {r['errors'][:2]}")
    return 0


#: 받는 쪽 점검 — 태그마다 그 태그가 실제로 불리는 가장 작은 시나리오(sweep 실측)
BAD_PLAN = {
    "?": "register_basic", "generate": "register_basic", "interview": "register_interview", "sheet_role": "register_roles",
    "structure": "ingest_sheet_roles", "outline": "ingest_sheet_roles", "extract": "ingest_sheet_roles",
    "image_summary": "register_rehearsal", "deck": "ingest_interpret", "judge": "ingest_table", "gate_judge": "ingest_table",
    "coord_tag": "ingest_provisional",
    # 13 회차 — 미검증 줄(시나리오는 platform/tools/live_scenarios · 제 답 책이 있으면 그것으로)
    "struct_map": "live_struct_map", "gate_say": "live_gate_say", "reinforce": "live_reinforce",
    "alias_review": "live_alias_review", "embed": "ingest_table", "interpret": "live_interpret", "reading": "live_struct_map",
}
BAD_KINDS = ("notjson", "empty", "nokeys", "wrongtype")
#: 틀린 꼴을 그 태그의 n번째 호출부터 — 첫 호출이 사전 점검인 태그(임베딩)는 본 단계에서 깨질 때를 따로 본다
BAD_FROM = {"embed": 3}


def _parsed_chunks(run):
    """`work/parsed/*.json`의 청크(자리 · 글) — 문서마다."""
    out = {}
    for f in sorted((Path(run) / "home" / "work" / "parsed").glob("*.json")):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except Exception:                                    # noqa: BLE001
            continue
        out[f.name] = [(c.get("locator"), c.get("text")) for c in j.get("chunks") or []]
    return out


def _classify(run, good):
    scr = (run / "screen.txt").read_text(encoding="utf-8")
    sm = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    tb = "Traceback (most recent call last)" in scr
    d = diff_snaps(snap_of(good), snap_of(run))
    tail = [l for l in scr.splitlines() if l.strip()][-4:]
    pc = _parsed_chunks(good) != _parsed_chunks(run)          # 그래프를 안 만드는 실행(--split-only)도 나뉜 청크가 다르면 다른 결과다
    if pc:
        d = {**d, "differ": {**(d.get("differ") or {}), "work/parsed (청크)": [("청크 목록", "good", "이번")]}}
    if tb:
        how = "Traceback(처리 안 된 예외)"
    elif sm["rc"] != 0:
        how = "명시 실패(rc %s)" % sm["rc"]
    elif d["graphs_same"] and not d["differ"]:
        how = "영향 없음(같은 결과)"
    else:
        how = "조용히 다른 결과"
    return {"how": how, "rc": sm["rc"], "graphs_same": d["graphs_same"], "errors": sm["errors"][:3],
            "needs": sm["needs"], "tail": tail}


def badsweep_main(a):
    from concurrent.futures import ThreadPoolExecutor
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bk = str(ROOT / a.book)
    plan = {t: s for t, s in BAD_PLAN.items() if not a.only or t in a.only}
    scens = sorted(set(plan.values()))

    def book_of(name):                                  # 시나리오가 제 답 책을 정했으면 그것(예: live_reinforce — 추출에 개체를 더한 책)
        b = find(name).get("book")
        return str(ROOT / b) if b else bk

    def good(name):
        mk, _ = run_one(name, out=out / f"{name}__mock", mock=True)
        exp = [json.loads(l) for l in (out / f"{name}__mock" / "needs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        run_one(name, out=out / f"{name}__good", answer="book", book=book_of(name), prep_builtin=True, expect=exp)
        return name, exp
    with ThreadPoolExecutor(a.jobs) as ex:
        exps = dict(ex.map(good, scens))

    def one(job):
        tag, kind = job
        name = plan[tag]
        o = out / f"{name}__{re.sub(r'[^a-z_]', 'Q', tag)}__{kind}"
        at = f"@{BAD_FROM[tag]}" if tag in BAD_FROM else ""
        run_one(name, out=o, answer="book", book=book_of(name), bad=[f"{tag}:{kind}{at}"], prep_builtin=True, expect=exps[name])
        hit = sum(1 for l in (o / "requests.jsonl").read_text(encoding="utf-8").splitlines()
                  if l.strip() and json.loads(l).get("answered", "").startswith("bad:"))
        return {"tag": tag, "kind": kind, "scenario": name, "bad_sent": hit, **_classify(o, out / f"{name}__good")}
    with ThreadPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(one, [(t, k) for t in plan for k in BAD_KINDS]))
    (out / "badsweep.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(f"{r['tag']:14} {r['kind']:9} 보냄 {r['bad_sent']:3} · {r['how']:22} · {r['tail'][-1][:110] if r['tail'] else ''}")
    return 0


TAPES = HERE.parent / "live_tapes"


def replaycheck_main(a):
    """재생 장치 지킴 — 레포 테이프마다 (답 책 실행, 재생 실행)의 상태가 같고 재생 누락 0인가."""
    bad = 0
    names = a.only or sorted(p.name for p in TAPES.iterdir() if p.is_dir())
    for name in names:
        out = Path(tempfile.mkdtemp(prefix=f"replay_{name}_"))
        tape = TAPES / name
        own = find(name).get("book")                       # 시나리오가 제 답 책을 정했으면 그것(테이프를 만든 책과 같아야 한다)
        hide = tape_hide(tape)                              # 녹화 조건(캡처 도구 유무)을 두 실행에 똑같이
        b, _ = run_one(name, out=out / "book", answer="book", book=str(ROOT / (own or a.book)), prep_builtin=True, hide=hide)
        r, _ = run_one(name, out=out / "replay", answer="replay", tape=tape, prep_builtin=True)
        reqs = [json.loads(l) for l in (out / "replay" / "requests.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        miss = [x["tag"] for x in reqs if x.get("answered") == "replay-miss"]
        hit = sum(1 for x in reqs if x.get("answered") == "replay")
        hashed = sum(1 for x in reqs if str(x.get("answered", "")).startswith("hash("))
        d = diff_snaps(snap_of(out / "book"), snap_of(out / "replay"))
        ok = b["rc"] == r["rc"] and not miss and d["graphs_same"] and not d["differ"] and not d["only_a"] and not d["only_b"]
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name:22} 재생 {hit} · 누락 {len(miss)} {sorted(set(miss))} · rc {b['rc']}/{r['rc']} · "
              f"임베딩 해시 대체 {hashed} · 그래프 같음 {d['graphs_same']} · 다른 파일 {len(d['differ'])} · 한쪽만 {len(d['only_a'])}/{len(d['only_b'])}")
        for x in reqs:
            if x.get("answered") == "replay-miss" and x.get("miss"):
                m = x["miss"]
                print(f"     누락 {x['tag']} 키 {x.get('key')} · 가장 가까운 녹화 {m['nearest']} · 다른 조각:")
                for dd in m["differ"]:
                    print(f"       - {dd['part']}: {dd['now']!r}")
        if ok and not a.keep:
            shutil.rmtree(out, ignore_errors=True)
    return 1 if bad else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for st in (sys.stdout, sys.stderr):                    # Windows 콘솔(cp949)에서도 한글 · 기호가 깨져 멈추지 않게
        with contextlib.suppress(Exception):
            st.reconfigure(encoding="utf-8", errors="replace")
    if argv and argv[0] == "child":
        return child_main(argv[1:])
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("name")
    r.add_argument("--out")
    r.add_argument("--answer", default="synth", choices=("synth", "book", "record", "replay"),
                   help="record=진짜 게이트웨이로 보내고 녹화(--config · --tape) · replay=녹화에서 답(키 없음이면 멈춤)")
    r.add_argument("--tape", help="녹화 폴더(<태그>/<키>.json)")
    r.add_argument("--tape-write", action="store_true", help="답 책 답도 녹화 꼴로 남긴다(재생 장치 자체 시험)")
    r.add_argument("--config", help="record용 진짜 게이트웨이 설정 파일(llm.json — 원본 gateway.py 규칙)")
    r.add_argument("--record-cap", type=int, default=2, help="record — 태그마다 진짜로 보낼 건수(나머지는 답 책 · 테이프에 남김) · 0이면 상한 없음")
    r.add_argument("--record-only", nargs="*", default=[], help="record — 진짜로 보낼 태그만(합격 줄) · 없으면 전부")
    r.add_argument("--prep", action="store_true", help="실호출 세계에 cp_live · pfmea_live를 먼저 등록(sweep과 같은 출발점)")
    r.add_argument("--book")
    r.add_argument("--bad", action="append", default=[])
    r.add_argument("--tail", type=int, default=25)
    r.add_argument("--mock", action="store_true", help="같은 시나리오를 mock 갈래로(대조용 쌍둥이)")
    r.add_argument("--hide", default="", help="이 실행에서 없는 것처럼 둘 캡처 도구(pymupdf,soffice) — 녹화 조건 고정 · 테이프에 남는다")
    d = sp.add_parser("diff", help="두 실행(out 폴더)의 상태 스냅샷 대조 — io_compare.snapshot 규칙")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--show", type=int, default=3, help="다른 파일마다 보일 차이 줄 수")
    w = sp.add_parser("sweep", help="시나리오 전부를 실호출(mock 같은 답) · mock 쌍둥이로 돌려 대조표")
    w.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "live" / "sweep"))
    w.add_argument("--only", nargs="*")
    w.add_argument("--jobs", type=int, default=4)
    w.add_argument("--book", default="platform/tools/live_books/mock_equiv.json")
    b = sp.add_parser("badsweep", help="받는 쪽 — 태그마다 틀린 형식 답(notjson · empty · nokeys · wrongtype)을 넣고 처리를 분류")
    b.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "live" / "bad"))
    b.add_argument("--only", nargs="*")
    b.add_argument("--jobs", type=int, default=4)
    b.add_argument("--book", default="platform/tools/live_books/mock_equiv.json")
    c = sp.add_parser("replaycheck", help="재생 장치 지킴 — platform/tools/live_tapes의 테이프를 재생해 답 책 실행과 같은가")
    c.add_argument("--only", nargs="*")
    c.add_argument("--keep", action="store_true")
    c.add_argument("--book", default="platform/tools/live_books/mock_equiv.json")
    sp.add_parser("list")
    a = ap.parse_args(argv)
    if a.cmd == "replaycheck":
        return replaycheck_main(a)
    if a.cmd == "badsweep":
        return badsweep_main(a)
    if a.cmd == "sweep":
        return sweep_main(a)
    if a.cmd == "list":
        for d in SCEN_DIRS:
            for f in sorted(d.glob("*.json")) if d.is_dir() else []:
                print(f"{f.stem:28} {json.loads(f.read_text(encoding='utf-8')).get('what', '')[:90]}")
        return 0
    if a.cmd == "diff":
        return diff_main(Path(a.a), Path(a.b), a.show)
    sc = find(a.name)
    book = a.book or (str(ROOT / sc["book"]) if sc.get("book") else None)
    answer = a.answer if a.answer in ("record", "replay") else ("book" if book else a.answer)
    if answer == "record" and not book:
        book = str(ROOT / "platform/tools/live_books/mock_equiv.json")
    if answer == "record" and not a.config:
        raise SystemExit("[llm_live] record는 진짜 게이트웨이 설정이 필요하다 — --config <llm.json>")
    if answer in ("record", "replay") and not a.tape:
        raise SystemExit("[llm_live] record · replay는 --tape <폴더>가 필요하다")
    summ, screen = run_one(a.name, out=a.out, answer=answer, book=book, bad=a.bad, mock=a.mock,
                           tape=a.tape, tape_write=a.tape_write, real_config=a.config,
                           record_cap=a.record_cap if answer == "record" else 0, record_only=a.record_only if answer == "record" else (),
                           prep_builtin=a.prep or answer in ("record", "replay"),
                           hide=tuple(filter(None, a.hide.split(","))) or None)
    print(json.dumps(summ, ensure_ascii=False, indent=1))
    if a.tail:
        print("\n".join(screen.splitlines()[-a.tail:]))
    return 0 if summ["rc"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
