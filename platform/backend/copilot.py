"""코파일럿 — 작업대 옆 패널에서 「지금 무슨 단계인가 · 무엇을 해야 하나 · 무엇이 문제인가」에 답한다.

원칙: 답의 근거는 **지금 세계가 낸 글**(시스템 줄 · 열린 판단 자리 · 되돌린 답 · 명령 목록 · 화면 패널 글)뿐이다.
근거 인용은 그 글의 한 줄을 그대로 옮겨야 하고, 서버가 맥락 안에 있는지 다시 대조해 없으면 「근거 확인 안 됨」으로 표시한다.
코파일럿은 묻고 답할 뿐 — 판단 자리에 답을 넣거나 명령을 돌리지 않는다(사람이 누른다).
실호출이면 플랫폼 LLM(plat_llm 지점 copilot) · 아니면 규칙 답(mock — 구조 확인용).
"""
import json
import re

import plat_llm

TAIL = 80          # 시스템 줄 끝에서 맥락에 넣는 줄 수


def context(st, flow, panel=""):
    """state()와 흐름 정의 → 코파일럿 맥락(근거가 될 수 있는 글 줄들과 그 출처)."""
    steps = st.get("steps") or []
    at = st.get("at", -1)
    need = None
    if st.get("running") and st.get("needs"):
        n = st["needs"][-1]
        key = f"{n.get('step')}:{n.get('id')}"
        if key not in (st.get("answers") or {}) and not n.get("auto") and not n.get("gate"):
            need = n
    lines = []                                   # (출처, 글) — 근거 대조 재료

    def add(where, text):
        for ln in str(text or "").splitlines():
            if ln.strip():
                lines.append((where, ln.rstrip()))
    for i, s in enumerate(steps):
        add("명령 목록", f"{i + 1}. python run.py {' '.join(s.get('cmd') or [])}" if isinstance(s.get("cmd"), list)
            else f"{i + 1}. {s.get('cmd')}")
    if need:
        add("판단 자리", need.get("prompt"))
        for o in need.get("options") or []:
            add("판단 자리 답", o.get("label") or o.get("say") or o.get("verb"))
    for k, v in (st.get("rejected") or {}).items():
        add("되돌린 답", f"{k} — {v}")
    add("시스템 줄", "\n".join((st.get("screen") or [])[-TAIL:]))
    add("화면 패널", panel)
    return {"flow": flow.get("id"), "flow_name": flow.get("name") or flow.get("id"), "stage": flow.get("stage"),
            "cmd": st.get("cmd"), "at": at, "n_steps": len(steps), "rc": st.get("rc"), "running": bool(st.get("running")),
            "need": ({"site": need.get("site"), "단계": (need.get("stage") or {}).get("단계"), "prompt": need.get("prompt"),
                      "options": [o.get("label") or o.get("say") or o.get("verb") for o in need.get("options") or []]} if need else None),
            "lines": lines}


def _find(ctx, pat, where=None, last=True):
    hits = [(w, t) for w, t in ctx["lines"] if (where is None or w == where) and re.search(pat, t)]
    return (hits[-1] if last else hits[0]) if hits else None


def _ev(hit):
    return {"quote": hit[1].strip(), "where": hit[0], "ok": True} if hit else None


def _human(label):
    """판단 자리 답 이름을 화면에서 사람이 할 행동으로 — 원본 글쇠 문법(「고칠 줄(3=공정명 · …)」)은 그대로 옮기지 않는다."""
    label = str(label or "")
    m = re.match(r"고칠 줄\((.*)\)$", label)
    if not m:
        return [{"이대로 확정": "대응이 맞으면 「이대로 확정」 누르기",
                 "다른 종류의 문서": "이 표가 다른 종류의 문서면 「다른 종류의 문서」 누르기"}.get(label, label)]
    out = []
    for t in (x.strip() for x in m.group(1).split("·")):
        if re.fullmatch(r"\d+=없음", t):
            out.append(f"이번 문서에 없는 컬럼은 그 줄에서 「없음」 고르기(예: {t.split('=')[0]}번 줄)")
        elif re.fullmatch(r"\d+=.+", t):
            n, v = t.split("=", 1)
            out.append(f"{n}번 줄의 이번 컬럼을 「{v}」 컬럼으로 고르기")
        elif re.fullmatch(r"[가-힣]=\d+", t):
            a, n = t.split("=")
            out.append(f"안 읽는 컬럼 「{a}」를 쓰려면 {n}번 줄의 이번 컬럼으로 고르기")
    hd = re.search(r"헤더=(\S+)", m.group(1)); dt = re.search(r"데이터=(\S+)", m.group(1))
    if hd or dt:
        out.append(f"헤더 · 데이터 시작 행이 다르면 위 칸에 적기(예: 헤더 {hd.group(1) if hd else '-'}행 · 데이터 {dt.group(1) if dt else '-'}행부터)")
    out.append("다 고친 뒤 「고친 것 보내기」 누르기")
    return out


def _rules(ctx, q):
    """규칙 답(mock) — 질문 말에서 단계 · 할 일 · 문제 중 무엇을 묻는지 고르고, 맥락 줄을 그대로 근거로 붙인다."""
    want = {"stage": bool(re.search(r"단계|어디|지금 뭐|무슨", q)), "todo": bool(re.search(r"뭘|무엇을|해야|할 일|다음|눌러", q)),
            "trouble": bool(re.search(r"문제|왜|오류|에러|멈|안 ?돼|실패|걸", q))}
    if not any(want.values()):
        want = dict.fromkeys(want, True)
    parts, ev, nxt = [], [], []
    run = _find(ctx, r"^\$ python run\.py ", "시스템 줄")
    if want["stage"]:
        if ctx["need"]:
            parts.append(f"흐름 「{ctx['flow_name']}」에서 시스템이 판단 자리 「{ctx['need']['단계'] or ctx['need']['site']}」에 멈춰 사람 답을 기다립니다.")
        elif ctx["running"]:
            parts.append(f"흐름 「{ctx['flow_name']}」의 명령 {ctx['at'] + 1}/{ctx['n_steps']}을 시스템이 처리하는 중입니다.")
        elif ctx["cmd"]:
            parts.append(f"흐름 「{ctx['flow_name']}」의 명령이 끝났습니다(끝 코드 {ctx['rc']}).")
        else:
            parts.append(f"흐름 「{ctx['flow_name']}」을 아직 시작하지 않았습니다.")
        ev.append(_ev(run))
    if want["todo"]:
        if ctx["need"]:
            parts.append(f"오른쪽 판단 자리 「{ctx['need']['단계'] or ctx['need']['site']}」에 답합니다 — 고를 답은 아래와 같습니다.")
            ev.append(_ev(_find(ctx, r".", "판단 자리")))
            ev.append(_ev(_find(ctx, r".", "화면 패널", last=False)))
            nxt += [h for o in ctx["need"]["options"] if o for h in _human(o)][:7]
        elif ctx["running"]:
            parts.append("지금은 누를 것이 없습니다. 시스템이 다음 판단 자리를 내거나 끝날 때까지 기다립니다.")
        elif ctx["rc"] not in (None, 0):
            parts.append("멈춘 까닭(아래 근거 줄)을 고친 뒤 같은 단계를 다시 돌립니다.")
        else:
            parts.append("오른쪽 패널의 다음 단추(미리 보기 · 적용 · 이어서)를 고릅니다.")
            p = _find(ctx, r"미리 보기|적용|이어서|확정|다음", "화면 패널")
            ev.append(_ev(p))
    if want["trouble"]:
        bad = [(w, t) for w, t in ctx["lines"] if w in ("시스템 줄", "되돌린 답", "화면 패널")
               and re.search(r"\[FAIL\]|오류|Error|Traceback|멈출 것 [1-9]|⚠|미해소|거부|되돌|걸림|rc [1-9]", t)]
        seen, uniq = set(), []
        for h in reversed(bad):
            if h[1] not in seen:
                seen.add(h[1]); uniq.insert(0, h)
        bad = uniq
        if bad:
            parts.append(f"걸린 줄이 {len(bad)}개 있습니다 — 아래 근거 줄이 원본이 낸 그대로입니다.")
            ev += [_ev(h) for h in bad[-3:]]
        else:
            parts.append("지금 맥락(시스템 줄 · 판단 자리 · 되돌린 답)에는 걸린 줄이 없습니다.")
    return {"answer": " ".join(parts), "evidence": [e for e in ev if e], "next": nxt}


def _check(ctx, evidence):
    """근거 인용이 맥락의 줄 안에 그대로 있는지 대조 — 없으면 ok False."""
    out = []
    for e in evidence or []:
        q = (e.get("quote") if isinstance(e, dict) else str(e)).strip()
        hit = next(((w, t) for w, t in ctx["lines"] if q and (q in t or t.strip() in q and len(t.strip()) > 8)), None)
        out.append({"quote": q, "where": hit[0] if hit else (e.get("where") if isinstance(e, dict) else ""), "ok": bool(hit)})
    return out


SYS = ("너는 노코드 작업대의 코파일럿이다. 사용자는 원본 온톨로지 시스템(run.py)을 화면으로 돌린다. "
       "아래 「맥락」만 근거로 한국어로 짧게 답한다: 지금 무슨 단계인가 · 무엇을 해야 하나 · 무엇이 문제인가. "
       "판단은 사람과 원본 검사기 몫 — 답을 대신 고르지 말고 고를 것과 그 차이를 말한다. "
       "근거(evidence)는 맥락의 줄을 **글자 그대로** 옮긴다(바꾸거나 줄이지 않는다). 맥락에 없는 것은 「맥락에 없다」고 말한다. "
       'JSON 하나로만 답한다: {"answer": "...", "evidence": [{"quote": "맥락 줄 그대로", "where": "출처"}], "next": ["사람이 할 수 있는 것"]}')


def answer(ctx, q, cfg=None, log=None):
    """질문 → {by, answer, evidence[{quote, where, ok}], next, error}."""
    q = (q or "").strip() or "지금 무슨 단계이고 무엇을 해야 하나?"
    if not cfg:
        out = _rules(ctx, q)
        plat_llm.record(log, "copilot", [{"role": "user", "content": q}], json.dumps(out, ensure_ascii=False))
        return {"by": "mock 규칙", **out, "evidence": _check(ctx, out["evidence"]), "error": None}
    body = "\n".join(f"[{w}] {t}" for w, t in ctx["lines"])
    head = {k: v for k, v in ctx.items() if k != "lines"}
    msgs = [{"role": "system", "content": SYS},
            {"role": "user", "content": f"맥락 머리: {json.dumps(head, ensure_ascii=False)}\n맥락:\n{body}\n\n질문: {q}"}]
    try:
        d = plat_llm.json_of(plat_llm.chat(cfg, "copilot", msgs, log, json_mode=True))
        return {"by": "LLM", "answer": str(d.get("answer") or ""), "evidence": _check(ctx, d.get("evidence")),
                "next": [str(x) for x in d.get("next") or []][:5], "error": None}
    except Exception as e:                       # noqa: BLE001 — 실호출 실패는 화면에 까닭으로
        out = _rules(ctx, q)
        return {"by": "mock 규칙(실호출 실패)", **out, "evidence": _check(ctx, out["evidence"]), "error": f"LLM 실패 — {e}"}
