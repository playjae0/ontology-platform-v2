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
