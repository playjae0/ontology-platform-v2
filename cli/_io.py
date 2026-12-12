# -*- coding: utf-8 -*-
"""칸 0.3 — **판단 통로**(B255 — 작업대 S1) — `--io json`의 한 자리 · 기본은 지금 그대로(`tty`).

화면 줄은 바꾸지 않는다. 통로 메시지만 줄 머리 `\\x1e`(RS) + JSON 한 줄로 표준 출력에 낸다(문서 7 §7.1 · 문서 2 통로 계약):
  `{"t":"need",…}` 사람 판단 한 건(묻는 줄 하나 = need 하나 · 순번 id) · `{"t":"event","ev":…}` 진행(stage · gate_round · usage ·
  통로 오류) · `{"t":"end","rc":…}` 끝.
답은 표준 입력 JSON 한 줄 — `{"need":<id>,"by":"<이름>","say":"<글>"}`(친 글과 같은 글이 같은 길을 탄다) 또는
`{"need":<id>,"by":"<이름>","pick":{"verb":…, <인자>…}}`(구조 답 — S2 첫 자리 · need의 `options` 중 하나 · 그 option의 `say` 꼴에
인자를 채운 글이 친 글과 같은 길을 탄다 — 말 해석 0 · `pick_say`).
json 모드는 「사람이 있다」로 친다(`_screen.interactive()`) — 그래서 `--by <이름>`이 없으면 시작을 거부한다.
이 모듈은 `_screen`을 부르지 않는다(`_screen`이 이것을 부른다 — 순환 0).
"""
from __future__ import annotations

import collections
import json
import sys

RS = "\x1e"
#: 묻는 자리 이름 — 요청문 §4 표 그대로(레포 전체에서 고유 · 점 표기). need의 `site`는 이 중 하나다(`tools/io_compare.py`가 잰다).
SITES = frozenset({
    "prep.skeleton_confirm", "register.form", "register.basic", "register.variant", "register.sheet_roles", "register.interview",
    "register.interview_prior", "register.header_range", "register.orphans", "register.gate_more", "register.coord_llm",
    "register.rehearsal", "ingest.doc_coord", "ingest.sheet_roles", "ingest.structure.sheet", "ingest.structure.spread",
    "ingest.deck", "ingest.reading", "ingest.interpret", "ingest.gate_table", "ingest.provisional", "ingest.human_gate",
    "ingest.go.step", "ingest.go.judge_preview", "ingest.go.extract", "ingest.go.lens_preview", "ingest.go.lens_cap",
    "ingest.go.outline_nodes", "ingest.go.process_group", "ingest.go.judge_mid", "ingest.go.write_result",
    "ops.review", "ops.approve"})
#: site 머리 → 구간(need의 `stage.구간`)
PART = {"prep": "준비", "register": "등록", "ingest": "인입", "ops": "정리"}
MODES = ("tty", "json")

MODE = "tty"
BY = None
ERR = None
#: 명령 이름(진입점이 건다) — 같은 함수가 등록 · 인입 양쪽에서 물을 때 자리를 가른다(시트 역할)
COMMAND = ""
#: 문서 문맥(진입점의 문서 머리줄이 채운다) — need의 `stage`에 얹는다
CTX = {}
#: 그 need 직전 화면 줄(폴백 need의 `screen`)
SCREEN = collections.deque(maxlen=12)
#: 앞 need 이후 화면 줄(모든 need의 `block` — 화면 카드의 본문 · S2 공통) — 길면 끝 `BLOCK_MAX`줄만
BLOCK = collections.deque(maxlen=200)
BLOCK_MAX = 200
#: 갈래(`_screen.answer`의 kind)마다 저절로 붙는 선택지 — 자리가 제 options를 안 줄 때(S2 공통 · 친 글과 같은 글 · 해석 0)
KIND_OPTIONS = {
    "go": [{"verb": "continue", "say": "c", "label": "계속"}, {"verb": "stop", "say": "q", "label": "멈춤"}],
    "yes": [{"verb": "yes", "say": "y", "label": "예"}, {"verb": "no", "say": "n", "label": "아니오"}],
    "Yes": [{"verb": "yes", "say": "y", "label": "예"}, {"verb": "no", "say": "n", "label": "아니오"}],
    "text": [{"verb": "enter", "say": "", "label": "그대로(Enter)"}],
}
#: 글 답을 받는 자리의 「말로」 선택지 — kind text · 또는 go에 `other`(고침 글)가 있는 자리
FREE = {"verb": "text", "say": "{text}", "text": "text", "label": "글로 답"}
_ST = {"n": 0, "out": None, "raw": None, "inp": None}


def on():
    return MODE == "json"


def take(argv):
    """`--io <모드>`를 늘 떼고, json 모드면 `--by <이름>`도 떼어 `BY`에 둔다(TTY는 `--by`를 그 명령이 그대로 받는다)."""
    global MODE, BY, ERR
    out, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--io" or a.startswith("--io="):
            v = a.split("=", 1)[1] if "=" in a else (argv[i + 1] if i + 1 < len(argv) else "")
            i += 1 if "=" in a else 2
            if v not in MODES:
                ERR = f"[통로] --io {v or '(값 없음)'} — 모르는 모드다(tty · json)\n  ▶ 다음 줄: 같은 명령에 --io json --by <이름>"
            else:
                MODE = v
            continue
        out.append(a)
        i += 1
    if MODE != "json":
        return out
    rest, i = [], 0
    while i < len(out):
        if out[i] == "--by" and i + 1 < len(out):
            BY, i = out[i + 1], i + 2
            continue
        if out[i].startswith("--by="):
            BY, i = out[i].split("=", 1)[1], i + 1
            continue
        rest.append(out[i])
        i += 1
    return rest


def refusal():
    """시작 거부 문면(없으면 None) — 모르는 모드 · json 모드에 `--by` 없음."""
    if ERR:
        return ERR
    if on() and not (BY or "").strip():
        return ("[통로] --io json은 --by <이름>이 있어야 시작한다 — json 통로는 「사람이 있다」로 치는 길이라 그 사람이 누구인지 남긴다\n"
                "  ▶ 다음 줄: 같은 명령에 --io json --by <이름>")
    return None


def bind(command, out, inp=None):
    """진입점이 화면 스트림(`_entry._Tee`)과 입력을 건다 — 통로 줄은 그 밑 스트림에 바로 쓴다(로그 · 화면 줄 셈에 섞지 않는다)."""
    global COMMAND
    COMMAND = command
    _ST.update(out=out, raw=getattr(out, "inner", out), inp=inp or sys.stdin)


def note(line):
    """화면 한 줄(색 벗김) — 폴백 need의 `screen` 재료."""
    if on():
        SCREEN.append(line)
        BLOCK.append(line)


def emit(obj):
    raw = _ST["raw"]
    if not on() or raw is None:
        return
    out = _ST["out"]
    if getattr(out, "buf", ""):              # 묻는 줄 따위가 줄 가운데 — 통로 줄은 줄 머리에 선다
        out.write("\n")
    raw.write(RS + json.dumps(obj, ensure_ascii=False, default=str) + "\n")
    raw.flush()


def event(ev, **kw):
    if on():
        emit({"t": "event", "ev": ev, **kw})


def end(rc):
    if on():
        emit({"t": "end", "rc": rc})


def at(site, step=None, material=None, options=None, **kw):
    """call 자리의 need 머리 — `{"site", "stage": {구간, 단계, …}}`(구간은 site 머리에서) · 구조화한 자리는 `material`(판단 재료 —
    core 값 그대로) · `options`(고를 답 — `[{"verb", "say": "<글 꼴>", <인자>: "int"|"text"}]`)도(S2)."""
    stage = {"구간": PART.get(site.split(".", 1)[0], "?")}
    if step:
        stage["단계"] = step
    stage.update({k: v for k, v in kw.items() if v is not None})
    out = {"site": site, "stage": stage}
    if material is not None:
        out["material"] = material
    if options:
        out["options"] = options
    return out


def _need(prompt, need):
    _ST["n"] += 1
    need = dict(need or {})
    stage = {**CTX, **(need.pop("stage", None) or {})}
    free = need.pop("free", False)
    body = {"t": "need", "id": _ST["n"], "site": need.pop("site", "?"), "stage": stage, **need}
    if not body.get("options") and not body.get("material"):     # 자리 고유 재료 없음 — 화면 줄 · 갈래 선택지로 카드를 그린다
        body.update(fallback=True, screen=list(SCREEN))
    if not body.get("options"):
        opts = [dict(o) for o in KIND_OPTIONS.get(body.get("kind"), [])]
        if body.get("kind") == "text" or free:
            opts.append(dict(FREE))
        if opts:
            body["options"] = opts
    body["block"] = list(BLOCK)[-BLOCK_MAX:]
    BLOCK.clear()
    body["prompt"] = prompt.strip("\n")
    return body


def ask(prompt, need):
    """json 모드의 묻는 한 줄 — need를 내고 · 묻는 줄을 화면에 쓰고 · 답 JSON 한 줄을 받아 그 `say` 글을 돌려준다(EOF는 `EOFError`)."""
    from cli._screen import strip_ansi
    body = _need(strip_ansi(prompt), need)
    emit(body)
    out, raw, inp = _ST["out"], _ST["raw"], _ST["inp"]
    out.write(prompt)
    out.flush()
    while True:
        line = inp.readline()
        if not line:
            raise EOFError
        got, why = _read(line, body["id"], body.get("options"))
        if why:
            event("통로 오류", need=body["id"], why=why)
            continue
        if hasattr(out, "answer"):
            out.answer(got)                  # 로그 — 묻는 줄에 붙여 한 줄(TTY의 친 답과 같은 꼴)
        raw.write(got + "\n")                # 화면 — 터미널이 되보이던 답 줄
        raw.flush()
        return got


def pick_say(pick, options):
    """**구조 답 → 친 글**(S2) — `pick`의 `verb`가 options 중 하나이고 인자가 꼴에 맞으면 그 option의 `say` 꼴에 인자를 채운 글 ·
    아니면 `(None, 까닭)`. 글은 TTY에서 친 글과 같은 길(그 자리의 지금 해석)을 탄다 — 같은 답이면 같은 산출."""
    if not isinstance(pick, dict):
        return None, "pick이 JSON 객체가 아니다"
    opt = next((o for o in options or [] if o.get("verb") == pick.get("verb")), None)
    if opt is None:
        return None, f"pick verb {pick.get('verb')!r} — 이 need의 options에 없다"
    args = {}
    for k, form in opt.items():
        if k in ("verb", "say", "label"):
            continue
        v = pick.get(k)
        if form == "int" and not (isinstance(v, int) or (isinstance(v, str) and v.isdigit())):
            return None, f"pick {k} — 정수가 와야 한다"
        if form == "text" and not (isinstance(v, str) and v.strip() and "\n" not in v):
            return None, f"pick {k} — 한 줄 글이 와야 한다"
        args[k] = str(v).strip()
    return opt["say"].format(**args), None


def _read(line, nid, options=None):
    try:
        a = json.loads(line)
    except ValueError:
        return None, "JSON 한 줄이 아니다"
    if not isinstance(a, dict):
        return None, "JSON 객체가 아니다"
    if a.get("need") != nid:
        return None, f"need {a.get('need')!r} — 지금 묻는 need는 {nid}"
    if "pick" in a and "say" not in a:
        if not options:
            return None, "이 need는 아직 구조 답(pick)을 받지 않는다 — say 글로 답한다"
        return pick_say(a["pick"], options)
    if not isinstance(a.get("say"), str):
        return None, "say 글이 없다"
    return a["say"], None
