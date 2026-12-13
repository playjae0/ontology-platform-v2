# -*- coding: utf-8 -*-
"""실호출 경로에 넣을 답 — **mock이 내는 답을 실응답 형식으로 바꾼 것**(답 책 `$py`가 부른다 · 자식 프로세스 안에서 돈다).

목적은 「같은 답을 넣으면 실호출 경로가 mock 경로와 같은 산출을 내는가」다. 다르면 mock 경로에만 있는 지름길이 있다.
여기 답은 판정 근거가 아니다(창작 표본 · fixture 스냅숏). 원본 코드는 부르기만 하고 고치지 않는다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def generate(row, schema, text, payload, *, first, regen, rename=None, drop_unread=False):
    """지점 ⑤ 생성 — 어댑터 · 스키마는 mock fixture와 같은 파일, `told`는 mock 지시 해석(`variant.mock_told`)을 그 자리에서.

    mock은 `told`를 답에 싣지 않고 읽을 때마다 사람 글에서 만든다(`variant.told_of`의 mock 갈래). 실호출은 생성 답의 `told`를
    `told.json`에 쓰고 그것을 읽는다. 그래서 같은 사람 글 → 같은 해석이 되도록, mock 갈래가 쓰는 함수를 같은 인자로 부른다."""
    from cli.register import variant, ledger, interview as ivlog
    from cli.register import draft as dm
    sysmsg = (payload.get("messages") or [{}])[0].get("content") or ""
    is_regen = "이번 지시" in sysmsg
    src = regen if is_regen else first                          # (어댑터 경로, 스키마 경로)
    pkg = json.loads((payload.get("messages") or [{}, {}])[1].get("content") or "{}")
    name = (pkg.get("human") or {}).get("doc_type")
    told = []
    try:
        heads = [(r["col"], r.get("label")) for r in ledger.read_ledger(name)] if ledger.read_ledger(name) else []
        # 모델이 보는 것은 요청뿐이다 — 요청의 [재생성 지시] 절에서 **사람이 준 지시**(자동(하네스) 줄 빼고)를 모아 읽는다.
        # 생성 지시문(1.4 「told」 절)이 「재생성 지시 중 사람이 준 것」을 told로 옮기라고 하고, 앞선 지시도 유효하다고 한다.
        told = variant.mock_told("\n".join(human_instructions(sysmsg)), heads=heads, decisions=[])
        if not is_regen:
            st = dm._state(name) or {}
            told = variant.mock_told(variant._told(st, name), heads=heads, decisions=ivlog.live(name))
    except Exception as e:                                       # noqa: BLE001 — 해석을 못 하면 빈 해석(mock도 그렇다)
        told = []
        print(f"[live_answers] told 계산 실패 — {type(e).__name__}: {e}")
    base = {k: None for k in (schema or {}).get("required") or []}
    from llm_live import synth                                   # noqa: E402 — 같은 폴더
    base.update(synth(schema) or {})
    ad_txt, sc_txt = _read(src[0]), _read(src[1])
    if rename:                                   # 모델은 요청의 doc_type 이름을 쓴다 — fixture가 품은 옛 이름을 그 이름으로
        old, new = rename
        ad_txt = re.sub(r'(["\']doc_type["\']\s*:\s*)["\']%s["\']' % re.escape(old), r'\g<1>"%s"' % new, ad_txt)
        sc_txt = re.sub(r'("doc_type"\s*:\s*)"%s"' % re.escape(old), r'\g<1>"%s"' % new, sc_txt)
    if drop_unread:                              # 어댑터가 어느 열에도 잇지 않은 스키마 필드 — 실 모델이 낼 꼴(현 관문 G4G가 요구)로 뺀다
        sc_txt, dropped = _drop_unread_fields(src[0], sc_txt)
        if dropped:
            print(f"[live_answers] 스키마에서 뺀 필드(어댑터가 읽지 않음) — {', '.join(dropped)}")
    base.update(adapter_py=ad_txt, schema_json=sc_txt, told=told,
                unmappable=_unmappable_like_mock(src))
    return base


def human_instructions(sysmsg):
    """요청 지시문 [재생성 지시] 절의 항목 중 **사람이 준 것** — `- (n회 · 자동(하네스)) …` 항목은 뺀다 · `- **이번 지시** — …`는 넣는다."""
    i = sysmsg.find("## [재생성 지시]")
    if i < 0:
        return []
    items, cur = [], None
    for line in sysmsg[i:].splitlines()[1:]:
        if line.startswith("## ") or line.startswith("---"):
            break
        if line.startswith("- "):
            cur = {"auto": "자동(하네스)" in line.split("—")[0] or "[FAIL]" in line[:40], "text": [line.split("—", 1)[-1].strip()]}
            items.append(cur)
        elif cur is not None:
            cur["text"].append(line)
    return ["\n".join(x["text"]).strip() for x in items if not x["auto"]]


def _unmappable_like_mock(src):
    """mock fixture 스키마는 `unmappable` 키가 없는 **구판**이라 원본이 헤더 차집합을 전부 `undecided`로 본다(`ledger.unmappable_of`).

    실호출은 답의 `unmappable`을 스키마에 병합한다(`draft._draft_live` B49) — 빈 배열이면 차집합 열이 `orphan`이 되어 관문을 막는다.
    mock과 같은 판정이 되도록 그 차집합을 `undecided`로 실어 보낸다. 사유 문구는 원본 구판 갈래의 것을 그대로 쓴다."""
    import importlib.util
    from cli.register import ledger
    spec = importlib.util.spec_from_file_location("_live_ad", ROOT / src[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    exp = (getattr(mod, "ADAPTER", {}) or {}).get("expects") or {}
    try:
        cols = ledger._unmapped_cols(exp, mod)
    except Exception as e:                                       # noqa: BLE001
        print(f"[live_answers] 차집합 계산 실패 — {type(e).__name__}: {e}")
        return []
    return [{"field": lab, "kind": "undecided", "reason": "구판 스키마 — 판정 기록이 없다"}
            for lab in dict.fromkeys(lab for _c, lab in cols)]


def judge(row, schema, text, payload, **_):
    """지점 ⑨ 같은지 판단 — mock 고정 로직(`core/matcher.py` mock 갈래: 이름 유사도 · 별칭 정확 일치 · 문턱)을 실응답 꼴로.

    2차 판정(`context`가 붙은 다시 묻기)은 mock이 하지 않는다(1차 그대로) — 그래서 `uncertain`을 답해 1차가 그대로 남게 한다.
    같은 답을 넣었을 때 그래프 · 검토 큐가 mock과 같아야 한다 — 다르면 실호출 경로에만 있는 갈래다."""
    from core import matcher
    body = json.loads((payload.get("messages") or [{}, {}])[1].get("content") or "{}")
    if body.get("context"):
        return {"type": "uncertain", "matched_id": None, "confidence": 0.0}
    surface = body.get("mention") or ""
    best, score = None, 0.0
    for c in body.get("candidates") or []:
        s = max([matcher._similarity(surface, c["canonical"])]
                + [1.0 for a in c.get("aliases") or [] if matcher.norm(a) == matcher.norm(surface)])
        if s > score:
            best, score = c["id"], s
    if score >= matcher.threshold():
        return {"type": "match", "matched_id": best, "confidence": score}
    if score > 0.0:
        return {"type": "uncertain", "matched_id": best, "confidence": score}
    return {"type": "new", "matched_id": None, "confidence": 0.0}


FX = ROOT / "tests" / "fixtures"


def _regen_count(sysmsg):
    i = sysmsg.find("## [재생성 지시]")
    if i < 0:
        return 0
    n = 0
    for line in sysmsg[i:].splitlines()[1:]:
        if line.startswith("## ") or line.startswith("---"):
            break
        n += line.startswith("- ")
    return n


def _drop_unread_fields(adapter_path, sc_txt):
    """스키마 fields 중 어댑터 `expects.columns`에 없는 것을 뺀다 — (새 스키마 글, 뺀 이름들)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_ad_probe", str(ROOT / adapter_path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cols = ((getattr(mod, "ADAPTER", {}) or {}).get("expects") or {}).get("columns") or {}
    sc = json.loads(sc_txt)
    flds = sc.get("fields") or {}
    dropped = [k for k in list(flds) if k not in cols]
    for k in dropped:
        flds.pop(k)
    return json.dumps(sc, ensure_ascii=False, indent=2), dropped


def generate_mock(row, schema, text, payload, *, builtin=True, alias=None, drop_unread=False):
    """지점 ⑤ 생성 — **mock 갈래가 고르는 fixture를 그대로**(`cli/register/draft.py` mock 갈래: `<이름>_rev<n>` → `<이름>`) · 실응답 꼴로.

    `builtin`이면 내장 doc_type(`tests/fixtures/{adapters,schemas}` — mock은 등록 없이 쓰는 것)도 답으로 낸다: 실호출 세계에서
    mock 세계와 같은 등록 상태를 만들려면 그 이름을 먼저 **등록**해야 하기 때문이다(`core/state/registry.py:108` — 내장은 mock 전용).
    fixture가 없으면 None — 답 책에 없는 것과 같이 최소 답(빈 어댑터)이 나가고, 원본이 그것을 어떻게 다루는지가 기록된다."""
    sysmsg = (payload.get("messages") or [{}])[0].get("content") or ""
    pkg = json.loads((payload.get("messages") or [{}, {}])[1].get("content") or "{}")
    name = (pkg.get("human") or {}).get("doc_type")
    asked = name
    name = (alias or {}).get(name, name)                 # 실호출 세계에서 내장 이름은 등록이 거부된다(registry.register — llm_live PREP 참고)
    n = _regen_count(sysmsg)
    pick = None
    for stem in ([f"{name}_rev{n}"] if n else []) + [name]:
        ad, sc = FX / "fixtures" / "adapters" / f"{stem}.py", FX / "fixtures" / "schemas" / f"{stem}.json"
        if ad.exists() and sc.exists():
            pick = (ad, sc)
            break
    if pick is None and builtin and (FX / "adapters" / f"{name}.py").exists():
        pick = (FX / "adapters" / f"{name}.py", FX / "schemas" / f"{name}.json")
    if pick is None:
        return None
    rel = tuple(str(p.relative_to(ROOT)) for p in pick)
    return generate(row, schema, text, payload, first=rel, regen=rel, rename=(name, asked) if asked != name else None,
                    drop_unread=bool(drop_unread) and (drop_unread is True or asked in drop_unread))


class _MockShim:
    """`gateway` 대역 — `use_mock()`만 참으로 · 나머지는 진짜 모듈로(스레드마다 안전: 전역을 바꾸지 않는다)."""
    def __init__(self, real):
        self._real = real

    def use_mock(self):
        return True

    def mock(self, *a, **k):            # mock 기록 줄은 남기지 않는다(실호출 세계다)
        return None

    def __getattr__(self, k):
        return getattr(self._real, k)


def _as_mock(fn, **swap):
    import types
    from core.llm import gateway as gw
    while (getattr(fn, "__kwdefaults__", None) or {}).get("_f0"):   # 화면 경로는 mock 함수를 기록 탭으로 감싼다(platform/backend/llm_tap) — 원래 함수로
        fn = fn.__kwdefaults__["_f0"]
    g = dict(fn.__globals__)
    g["gateway"] = _MockShim(gw)
    g.update(swap)
    return types.FunctionType(fn.__code__, g, fn.__name__, fn.__defaults__, fn.__closure__)


def extract(row, schema, text, payload):
    """지점 ⑧ 추출 — mock 갈래 문형 규칙(`core/build/extract._mock_candidates`)을 **이 호출의 재료**(청크 · 층 config · 어휘)로.

    실호출은 슬라이드 · 쪽 단위로 묶어 한 번 부르고 근거 청크로 나눈다(호출 단위가 mock과 다르다) — 그 차이는 그대로 남는다."""
    from core.llm import gateway as gw
    from core.build import extract as ex
    ctx = getattr(getattr(gw, "_LIVE_CTX", None), "extract", None)
    if not ctx:
        return None
    cid, chunk, cfg, vocab = ctx
    out = _as_mock(ex._mock_candidates)(cid, chunk.get("text", ""), cfg, vocab)
    return {k: v for k, v in out.items() if k != "chunk_id"}


# ---------------------------------------------------------------- 13 회차 — 미검증 줄(⑦ · ⑪ 말 해석 · ⑫ · ② 동의어 검토)
def _user_json(payload):
    return json.loads((payload.get("messages") or [{}, {}])[1].get("content") or "null")


def struct_map(row, schema, text, payload, **_):
    """지점 ⑦ 구조 지도 — mock 갈래가 없다(`struct_mapper()`가 mock에서 None → 파서 휴리스틱). 그 휴리스틱(`parser.struct_map.HEADING_RE`)이
    낼 제목을 실응답 꼴(`headings[{row, level}]`)로 — 같은 답이면 실호출 지도 = 휴리스틱 지도여야 한다."""
    from parser.struct_map import HEADING_RE
    body = (payload.get("messages") or [{}, {}])[1].get("content") or ""
    heads = []
    for line in body.splitlines():
        n, _, t = line.partition("\t")
        m = HEADING_RE.match(t.strip())
        if m and n.strip().isdigit():
            heads.append({"row": int(n), "level": len(m.group(1).split("."))})
    return {"headings": heads, "note": None}


def gate_say(row, schema, text, payload, **_):
    """지점 ⑪ 사람 말 해석 — mock 픽스처(`tests/fixtures/gate_say.json` · 말 → 답 · 없으면 「모름」)를 **엄격 스키마 꼴**(쓰지 않는 칸 null)로."""
    from core.state import fixtures
    from core.state import gate_say as GS
    said = str((_user_json(payload) or {}).get("사람 말") or "").strip()
    a = fixtures.answers("gate_say").get(said) or {"kind": GS.UNKNOWN, "confidence": 0.0, "why": "mock — 창작 답 없음"}
    out = {k: None for k in GS.SCHEMA["required"]}
    out.update(a)
    return out


def alias_review(row, schema, text, payload, **_):
    """지점 ② 동의어 검토 — mock 갈래(`core/state/alias_review._mock` — 픽스처 창작 답 · 그 밖은 맞음 · 후보는 애매)를 그 요청의 짝 목록으로."""
    from core.state import fixtures
    book = fixtures.answers("alias_review")
    out = []
    for it in _user_json(payload) or []:
        hit = None
        for verdict in ("틀림", "애매", "후보"):
            for e in book.get(verdict) or []:
                if e.get("표기") == it.get("표기") and (verdict == "후보" or e.get("canonical") == it.get("canonical")):
                    hit = (verdict, e)
        if hit is None:
            out.append({"id": it["id"], "verdict": "맞음" if it.get("종류") == "짝" else "애매",
                        "why": "mock — 창작 답 없음", "suggest": None})
        else:
            v, e = hit
            out.append({"id": it["id"], "verdict": "애매" if v == "후보" else v, "why": e.get("까닭") or "mock",
                        "suggest": e.get("제안")})
    return {"answers": out}


def reinforce(row, schema, text, payload, **_):
    """지점 ⑫ 연결 보강 — mock 갈래가 없다(`SELECT` None → 호출 0). 받는 쪽 검사(`_check`)를 통과하는 꼴의 답:
    첫 후보 · 관계 null(카테고리쌍 매핑) · 근거 = 청크 원문에서 개체 이름이 든 줄. 판정의 옳고 그름은 보지 않는다(조립 · 받기 시험)."""
    body = _user_json(payload) or {}
    cands = body.get("candidates") or []
    if not cands:
        return {"pick": None}
    ch = body.get("chunk")
    txt = ch.get("text", "") if isinstance(ch, dict) else str(ch or "")
    name = ((body.get("entity") or {}).get("name") or "").split("::")[-1].strip()     # canonical `공정::이름` — 원문에는 이름만
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.startswith("[문서:")]   # 맥락 줄(with_context)은 원문이 아니다
    ev = next((ln for ln in lines if name and name in ln), lines[0] if lines else "")
    return {"pick": {"id": cands[0]["id"], "rel": None, "evidence": ev}}


def extract_plus(row, schema, text, payload, *, add=()):
    """지점 ⑧ 추출 + **덧붙인 개체**(청크 원문에 있는 것만) — 보강(⑫)의 대상(엣지 없는 · 좌표 아닌 개체)을 만들기 위한 시험 답.
    `add` = `[{"surface", "category"}]` · 원문에 없는 것은 넣지 않는다(지어낸 개체는 구축이 버린다)."""
    base = extract(row, schema, text, payload) or {"entities": [], "relations": []}
    from core.llm import gateway as gw
    ctx = getattr(getattr(gw, "_LIVE_CTX", None), "extract", None)
    body = (ctx[1].get("text", "") if ctx else "") or ""
    have = {e.get("surface") for e in base.get("entities") or []}
    for e in add:
        if e["surface"] in body and e["surface"] not in have:
            base.setdefault("entities", []).append(dict(e))
    return base


def interpret(row, schema, text, payload, *, doc):
    """지점 ④ 쪽 해석 — mock 힌트(`tests/fixtures/extract_hints/<doc>@interpret.json` — `core/build/interpret._mock`과 같은 고르기)를 실응답 꼴로.
    쪽 요청(사용자 글이 목록 — 첫 글 조각이 `{"page": 입력, "hint"?, "draft"?}`)이면 그 쪽 답(초안이 붙은 둘째 요청은 `final`) ·
    파일 요약 요청(사용자 글이 `{"file": …}`)이면 힌트의 `file`. 힌트에 없는 쪽은 None(mock은 해석 없음 — 실호출은 최소 답이 나간다)."""
    h = json.loads((FX / "extract_hints" / f"{doc}@interpret.json").read_text(encoding="utf-8"))
    um = (payload.get("messages") or [{}, {}])[1].get("content")
    if isinstance(um, str):
        return h.get("file") if "file" in (json.loads(um or "{}") or {}) else None
    data = json.loads(next((p["text"] for p in um if p.get("type") == "text"), "{}"))
    got = (h.get("pages") or {}).get(str((data.get("page") or {}).get("page")))
    if got is None:
        return None
    if "first" in got or "again" in got:
        got = (got.get("again") or got) if data.get("hint") else got
        got = got.get("final" if data.get("draft") else "first", got) if "first" in got else got
    from llm_live import synth                                   # noqa: E402 — 같은 폴더
    base = synth(schema) or {}
    base.update(got)
    return base


def deck(row, schema, text, payload, *, doc):
    """지점 ⑪ 덱 구조 — mock 힌트(`<doc>@deck.json` — `core/build/deck.hint_answer`)를 실응답 꼴로. 묶음 요청이면 그 묶음의 슬라이드만."""
    h = json.loads((FX / "extract_hints" / f"{doc}@deck.json").read_text(encoding="utf-8"))
    nums = {int(n) for n in re.findall(r'"slide":\s*(\d+)', (payload.get("messages") or [{}, {}])[1].get("content") or "")}
    out = dict(h)
    if nums:
        out["slides"] = [s for s in h.get("slides") or [] if s.get("slide") in nums]
    from llm_live import synth                                   # noqa: E402
    base = synth(schema) or {}
    base.update(out)
    return base


# ---------------------------------------------------------------- 13 회차 보완 — 녹화 대상인데 답 책에 없던 줄(⑪ 목차 · 구조 · 문답 · ④ 그림 · ⑩ 시트 역할)
def _caller(fname, file_end):
    """그 요청을 낸 원본 함수의 지역 변수 — mock 갈래가 쓰는 재료(요청 글에 다 안 실리는 것)를 같은 자리에서 읽는다. 없으면 None."""
    import sys
    f = sys._getframe(1)
    while f is not None:
        if f.f_code.co_name == fname and f.f_code.co_filename.replace("\\", "/").endswith(file_end):
            return f.f_locals
        f = f.f_back
    return None


def outline(row, schema, text, payload, **_):
    """지점 ⑪ 목차 노드화 — mock 힌트(`<doc>@outline.json` · 경로 또는 제목 글자 → `{name?, category}`)를 실응답 꼴
    (`headings[{id, role, name, category}]`)로. 옛 꼴 힌트는 역할이 없다 → `role: null`(원본 `_role_target`이 둘을 같게 읽는다)."""
    if row.get("tag") != "outline":                 # 같은 지점 이름을 쓰는 다른 태그(gateway.CALL_TAGS)는 이 줄이 아니다
        return None
    from core.build import outline as ol
    loc = _caller("run", "core/build/outline.py") or {}
    doc_id, rest = loc.get("doc_id"), loc.get("rest") or []          # 묻는 제목 = 그 자리의 `rest`(요청 toc는 글자를 자른다)
    if not doc_id:
        return {"headings": []}
    got = _as_mock(ol._mock)(doc_id, rest) or {}
    out = []
    for h in rest:
        v = got.get(h["id"])
        if isinstance(v, dict):
            out.append({"id": h["id"], "role": v.get("role"), "name": v.get("name"), "category": v.get("category")})
    return {"headings": out}


def structure(row, schema, text, payload, **_):
    """시트 구조 판정 — mock은 힌트 `<doc>@sheet_tree.json`만 읽고 없으면 판정 없음(None). 같은 답을 실호출 꼴로 — 없으면 JSON `null`
    (게이트웨이가 None으로 돌려주고 원본은 「판정 없음」으로 읽는다 · 실 모델이 낼 답은 아니다)."""
    if row.get("tag") != "structure":                 # 같은 지점 이름을 쓰는 다른 태그(gateway.CALL_TAGS)는 이 줄이 아니다
        return None
    from core.build import sheet_tree as st
    loc = _caller("ask", "core/build/sheet_tree.py")
    if not loc:
        return "null"
    got = _as_mock(st._mock)(loc["doc_id"], loc["mat"]["sheet"], loc.get("k", 0), bool(loc.get("hints")))
    return "null" if got is None else got


def interview(row, schema, text, payload, **_):
    """지점 ② 문답 — 라운드(`_interview_round`) · 확정 요약(`_summarize`) 둘 다 mock 갈래가 **같은 자리의 재료**(패키지 · 이력 ·
    기억 · 관문 실패)에서 규칙으로 만든다. 그 함수를 mock으로 다시 불러 같은 답을 낸다(보낼 크기 줄은 이미 한 번 찍혔으니 숨긴다)."""
    if row.get("tag") != "interview":                 # 같은 지점 이름을 쓰는 다른 태그(gateway.CALL_TAGS)는 이 줄이 아니다
        return None
    import contextlib
    import io
    from cli import interview as iv
    for fn, args in (("_interview_round", ("pkg", "history", "context", "memory")), ("_summarize", ("pkg", "history", "context"))):
        loc = _caller(fn, "cli/interview.py")
        if loc is None:
            continue
        with contextlib.redirect_stdout(io.StringIO()):
            got = _as_mock(getattr(iv, fn))(*[loc.get(a) for a in args])
        return {"decisions": got} if fn == "_summarize" else got
    return None


def image_summary(row, schema, text, payload, **_):
    """지점 ④ 그림 요약 — mock은 파서 안 고정 문자열(`parser.tagger.MOCK_IMAGE_SUMMARY`). 같은 글을 답으로(출처 표시는 live로 남는다)."""
    from parser.tagger import MOCK_IMAGE_SUMMARY
    if row.get("tag") != "image_summary":        # 같은 지점(④)의 쪽 판독(reading)은 이 줄이 아니다 — 책에 없음(스키마 최소 답)으로
        return None
    parts = (payload.get("messages") or [{}, {}])[1].get("content") or []
    body = " ".join(p.get("text") or "" for p in parts if isinstance(p, dict)) if isinstance(parts, list) else str(parts)
    m = re.search(r"\[그림\]\s*(\S+)", body)
    return MOCK_IMAGE_SUMMARY.format(image_ref=m.group(1) if m else "")


def sheet_role(row, schema, text, payload, **_):
    """지점 ⑩ 시트 역할 — mock은 「로직과 같은 답(호출 0)」. 같은 행의 로직 판정을 실응답 꼴(`{role, reason}`)로."""
    if row.get("tag") != "sheet_role":                 # 같은 지점 이름을 쓰는 다른 태그(gateway.CALL_TAGS)는 이 줄이 아니다
        return None
    loc = _caller("judge", "cli/sheet_gate.py")
    r = (loc or {}).get("r") or {}
    return {"role": r.get("logic") or "ref", "reason": "mock — 로직과 같은 답(호출 0)"}


def schema_min(row, schema, text, payload, **_):
    """스키마 최소 답(`llm_live.synth`) — 「책에 없음」과 같은 답을 책 줄로 앞세울 때(탐침에서 mock 같은 답이 판단 자리를 세우지 않는 줄)."""
    from llm_live import synth                                   # noqa: E402 — 같은 폴더
    return synth(schema) if schema else ""
