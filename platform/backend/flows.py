# -*- coding: utf-8 -*-
"""작업대 흐름 목록 — 화면의 「문서함」에서 고르는 시스템 명령 묶음(인입 · 등록 · 준비).

흐름 하나 = 준비(`pre` — 작업 자리에 파일 사본 · 시험용 덱 만들기 · 손잡이) + 명령 줄들(`steps`).
명령 줄마다 `ask`가 참이면 **사람이 화면에서 답한다**(판단 자리마다 카드), 거짓이면 **준비 단계**라 서버가 그 자리의 기본 답
(그 묻는 줄의 Enter — [Y/n]은 예 · [y/N]은 아니오 · 글은 제안 그대로 · 계속/멈춤은 계속)을 자동으로 보낸다(작업 기록에 「자동」으로 남는다).

여기 적는 명령 · 인자는 `tools/io_scenarios` · 레포의 시험이 이미 쓰는 길 그대로다 — 새 표본을 만들지 않는다(덱은 레포의
`tests/fixtures/make_ppt.build_interpret`가 만드는 시험 덱). 경로의 `{GEN}`은 작업 자리의 `gen/` 폴더다.
`sites`는 그 흐름에서 화면 카드로 나오는 판단 자리(조사 실측 — mock · 기본 답 기준)다.
"""
from __future__ import annotations

RAW = "tests/fixtures/raw/"


def _ing(doc, *extra, dt=None):
    return ["ingest-file", doc, *(["--doc-type", dt] if dt else []), "--allow-mock", *extra]


def _gen(dt, layer, doc, *extra):
    return ["register", "generate", dt, layer, doc, "--allow-mock", *extra]


def _confirm(dt):
    return ["register", "confirm", dt, "--by", "작업대", "--allow-mock"]


def _review(dt):
    return ["register", "review", dt, "--allow-mock"]


def _auto(*cmds):
    return [{"cmd": c, "ask": False} for c in cmds]


def _ask(*cmds):
    return [{"cmd": c, "ask": True} for c in cmds]


DECK = {"ppt": "B233S.pptx"}

#: mock 재생성 답 — mock은 `fixtures/adapters/<형식>_rev<N>.py`가 없으면 첫 초안(`ipqc.py` — LLM 3회차 스냅숏, 관문 G13 · G14 FAIL)으로
#: 돌아간다(cli/register/draft.py D-10). 그러면 지시 한 번마다 같은 FAIL로 되돌아가 확정까지 못 간다. 그래서 **작업대의 임시 세계에만**
#: 레포 `kit/참조어댑터/ipqc.py · ipqc.json`(같은 초안의 규약 10 전환본 — 산출 바이트 동일, 스키마 동일)을 재생성 1~N판의 답으로 둔다.
#: 레포 · core · 원본 사본은 건드리지 않는다(사본은 매 세계 tests/fixtures에서 새로 뜬다). 첫 초안은 그대로라 관문 FAIL → 자동 재생성 → PASS가 화면에 보인다.
MOCK_REGEN = {"regen": "ipqc", "src": "kit/참조어댑터/ipqc", "upto": 30}

FLOWS = [
    # ---------------------------------------------------------------- 작업대(03 시안 흐름 — ① 올리기 ② 등록 ③ 인입 ④ 결과)
    # 등록은 새 형식이어야 보인다 — mock에서 생성 초안(fixture)이 있는 표 형식은 ipqc뿐이라 IPQC01이다. CP01의 형식 cp는
    # bootstrap이 이미 등록해 두므로 CP01은 등록을 건너뛰고 인입으로 간다(지문 스캔 → cp).
    {"id": "wb_reg", "func": "작업대", "stage": "reg", "reg_type": "ipqc", "layer": "process",
     "label": "IPQC01 공정검사성적서 — 등록(새 형식 ipqc) → 확정 → 인입 → 결과, 한 문서로", "doc": RAW + "IPQC01.xlsx",
     "pre": [MOCK_REGEN],
     "steps": _ask(_gen("ipqc", "process", RAW + "IPQC01.xlsx")),
     "then": ["instruct", "confirm", "ingest"],
     "hint": "① 시스템이 열 판정 · 어댑터 초안을 만들고 기계 관문을 돌린다 → ② 격자에서 헤더 · 데이터 행, 열 머리를 눌러 그 열에 "
             "연결할 스키마 필드를 고친다(지시 글 → register review --instruct) → ③ 등록 확정(register confirm) → ④ 같은 문서를 "
             "인입(ingest-file --doc-type ipqc --step) → ⑤ 셀을 눌러 노드 · 엣지. mock 재생성 답은 레포의 참조 어댑터다(아래 MOCK_REGEN).",
     "sites": ["register.view(카드 없음 — 격자 · 지시 글)", "ingest.go.step", "ingest.go.judge_preview", "ingest.go.write_result"]},
    {"id": "wb_ing", "func": "작업대", "stage": "ing",
     "label": "골격 칸 처분 예시 — CP01 관리계획서(이미 등록된 형식 cp) 인입 · 결과", "doc": RAW + "CP01.xlsx",
     "steps": _ask(_ing(RAW + "CP01.xlsx", "--step")),
     "hint": "골격 칸 처분 예시 — CP01의 형식 cp는 bootstrap이 이미 등록해 두어 등록을 건너뛴다. 파싱 뒤 원본에 공정 띠 · 상동(〃) 겹침, 골격 칸 처분은 빨간 행 + 오른쪽 나무 클릭, 쓰기 전에는 셀마다 판정 색, "
             "끝나면 셀을 눌러 노드 · 엣지를 본다.",
     "sites": ["ingest.go.step", "ingest.gate_table", "ingest.go.judge_preview", "ingest.go.process_group", "ingest.go.write_result"]},
    # ---------------------------------------------------------------- 인입
    {"id": "cp01", "func": "인입", "label": "CP01 관리계획서 — 표 인입 한 걸음씩", "doc": RAW + "CP01.xlsx",
     "steps": _ask(_ing(RAW + "CP01.xlsx", "--step")),
     "sites": ["ingest.go.step", "ingest.gate_table", "ingest.go.judge_preview", "ingest.go.process_group", "ingest.go.write_result"]},
    {"id": "cp01_mid", "func": "인입", "label": "CP01 — 판정 중간 멈춤 자리(10호출마다)", "doc": RAW + "CP01.xlsx",
     "steps": _ask(_ing(RAW + "CP01.xlsx", "--step-every", "10")), "sites": ["ingest.go.judge_mid"]},
    {"id": "pfmea", "func": "인입", "label": "PFMEA01 — 골격 칸 처분 · 같은 짧은 이름", "doc": RAW + "PFMEA01.xlsx",
     "steps": _ask(_ing(RAW + "PFMEA01.xlsx", "--step")),
     "hint": "골격 칸에서 「스태킹::비전검사」를 누르면 같은 짧은 이름(노칭::비전검사) 물음이 뜬다.",
     "sites": ["ingest.go.step", "ingest.gate_table", "ingest.provisional", "ingest.go.write_result"]},
    {"id": "coord", "func": "인입", "label": "노칭_CP01 — 파일명으로 문서 좌표 제안", "doc": "{GEN}/노칭_CP01.xlsx",
     "pre": [{"copy": RAW + "CP01.xlsx", "to": "노칭_CP01.xlsx"}],
     "steps": _ask(_ing("{GEN}/노칭_CP01.xlsx")), "sites": ["ingest.doc_coord"]},
    {"id": "mix", "func": "인입", "label": "MIX01 — 시트 역할(여러 시트 문서)", "doc": RAW + "MIX01.xlsx",
     "steps": _auto(_gen("brfq", "process", RAW + "RFQ01.xlsx"), _confirm("brfq")) + _ask(_ing(RAW + "MIX01.xlsx", dt="brfq")),
     "sites": ["ingest.sheet_roles"]},
    {"id": "mix_step", "func": "인입", "label": "MIX01 --step — 시트 구조 · 목차 노드화(실호출 경로에서만 묻는다 · 탐침 모드로 띄울 때)", "doc": RAW + "MIX01.xlsx",
     "steps": _auto(_gen("brfq", "process", RAW + "RFQ01.xlsx"), _confirm("brfq")) + _ask(_ing(RAW + "MIX01.xlsx", "--step", dt="brfq")),
     "sites": ["ingest.sheet_roles", "ingest.structure.sheet", "ingest.go.step", "ingest.go.outline_nodes", "ingest.go.write_result"]},
    {"id": "rfq", "func": "인입", "label": "RFQ01 — 산문 엑셀 인입 · 사람 후보", "doc": RAW + "RFQ01.xlsx",
     "steps": _auto(_gen("brfq", "process", RAW + "RFQ01.xlsx"), _review("brfq"), _confirm("brfq"))
     + _ask(_ing(RAW + "RFQ01.xlsx", "--step", dt="brfq")),
     "sites": ["ingest.go.step", "ingest.human_gate", "ingest.go.write_result"]},
    {"id": "doc01", "func": "인입", "label": "DOC01 사양서(docx) — 산문 인입", "doc": RAW + "DOC01.docx",
     "steps": _auto(_gen("bdoc", "process", RAW + "DOC01.docx"), _review("bdoc"), _confirm("bdoc"))
     + _ask(_ing(RAW + "DOC01.docx", "--step", dt="bdoc")),
     "sites": ["ingest.go.step", "ingest.human_gate", "ingest.go.write_result"]},
    {"id": "doc02", "func": "인입", "label": "DOC02(docx) — 추출 예고 · 사람 후보", "doc": RAW + "DOC02.docx",
     "steps": _auto(_gen("bdoc2", "process", RAW + "DOC02.docx"), _confirm("bdoc2")) + _ask(_ing(RAW + "DOC02.docx", "--step", dt="bdoc2")),
     "sites": ["ingest.go.step", "ingest.go.extract", "ingest.human_gate", "ingest.go.write_result"]},
    {"id": "ppt", "func": "인입", "label": "PPT_basic 설비 현황(pptx) — 산문 인입", "doc": RAW + "PPT_basic.pptx",
     "steps": _auto(_gen("bppt", "process", RAW + "PPT_basic.pptx"), _review("bppt"), _confirm("bppt"))
     + _ask(_ing(RAW + "PPT_basic.pptx", "--step", dt="bppt")),
     "sites": ["ingest.go.step", "ingest.human_gate", "ingest.go.write_result"]},
    {"id": "deck", "func": "인입", "label": "시험 덱(pptx) — 덱 구조 고치기", "doc": "{GEN}/B233S.pptx", "pre": [DECK],
     "steps": _auto(_gen("bppt", "process", "{GEN}/B233S.pptx"), _confirm("bppt")) + _ask(_ing("{GEN}/B233S.pptx", "--step", dt="bppt")),
     "sites": ["ingest.go.step", "ingest.deck", "ingest.go.extract", "ingest.human_gate", "ingest.go.write_result"]},
    {"id": "interpret", "func": "인입", "label": "시험 덱(pptx) — 쪽 해석 확인", "doc": "{GEN}/B233S.pptx", "pre": [DECK],
     "steps": _auto(_gen("bppt", "process", "{GEN}/B233S.pptx"), _confirm("bppt"))
     + _ask(_ing("{GEN}/B233S.pptx", "--split-only", "--step", "--interpret", dt="bppt")),
     "sites": ["ingest.go.step", "ingest.deck", "ingest.interpret"]},
    {"id": "toc", "func": "인입", "label": "TOC01 — 렌즈 둘(공정 · 품질) 예고", "doc": RAW + "TOC01.xlsx",
     "steps": _auto(_gen("btoc", "process", RAW + "TOC01.xlsx"), _confirm("btoc"), ["register", "lenses", "btoc", "process,quality"])
     + _ask(_ing(RAW + "TOC01.xlsx", "--step", dt="btoc")),
     "sites": ["ingest.go.step", "ingest.go.lens_preview", "ingest.human_gate", "ingest.go.write_result"]},
    {"id": "toc_cap", "func": "인입", "label": "TOC01 — 렌즈 호출 상한(1) 넘음", "doc": RAW + "TOC01.xlsx",
     "pre": [{"knobs": {"lens_call_cap": 1}}],
     "steps": _auto(_gen("btoc", "process", RAW + "TOC01.xlsx"), _confirm("btoc"), ["register", "lenses", "btoc", "process,quality"])
     + _ask(_ing(RAW + "TOC01.xlsx", "--step", dt="btoc")),
     "sites": ["ingest.go.step", "ingest.go.lens_preview", "ingest.go.lens_cap"]},
]

IV = ("ipqc", "quality")
FLOWS += [
    # ---------------------------------------------------------------- 등록
    {"id": "reg_form", "func": "등록", "label": "FONT01 — 표인가 산문인가(형태 판정이 서지 않음)", "doc": RAW + "FONT01.xlsx",
     "steps": _ask(_gen("bfont", "process", RAW + "FONT01.xlsx")), "sites": ["register.form"]},
    {"id": "reg_basic", "func": "등록", "label": "DOC01 사양서(docx) — 고정 어댑터로 갈까", "doc": RAW + "DOC01.docx",
     "steps": _ask(_gen("bdoc", "process", RAW + "DOC01.docx")), "sites": ["register.basic"]},
    {"id": "reg_roles", "func": "등록", "label": "RFQ01 — 시트 역할 · 고정 어댑터", "doc": RAW + "RFQ01.xlsx",
     "steps": _ask(_gen("brfq", "process", RAW + "RFQ01.xlsx")), "sites": ["register.sheet_roles", "register.basic"]},
    {"id": "reg_rehearsal", "func": "등록", "label": "DOC01 검수 — 추출 리허설 켤까", "doc": RAW + "DOC01.docx",
     "steps": _auto(_gen("bdoc", "process", RAW + "DOC01.docx")) + _ask(_review("bdoc")), "sites": ["register.rehearsal"]},
    {"id": "reg_interview", "func": "등록", "label": "IPQC01 — 문답(질문 · 교정 · 확정 요약)", "doc": RAW + "IPQC01.xlsx",
     "steps": _ask(_gen(*IV, RAW + "IPQC01.xlsx", "--interview")), "sites": ["register.interview"],
     "hint": "mock 답이 없어 문답 뒤 생성은 관문에서 멈춘다(rc 1) — 문답 화면까지가 이 흐름이다."},
    {"id": "reg_prior", "func": "등록", "label": "IPQC01 — 이전 문답이 남아 있을 때", "doc": RAW + "IPQC01.xlsx",
     "steps": [{"cmd": _gen(*IV, RAW + "IPQC01.xlsx", "--interview"), "ask": False, "keep": True}]
     + _ask(_gen(*IV, RAW + "IPQC01.xlsx", "--interview")), "sites": ["register.interview_prior", "register.interview"],
     "hint": "준비 단계(첫 문답)는 mock 관문에서 멈추지만(rc 1) 문답 기록이 남아 다음 명령이 「이전 문답」을 묻는다."},
    {"id": "reg_gate_more", "func": "등록", "label": "CP01을 IPQC 양식으로 — 관문 FAIL 뒤 더 돌릴까", "doc": RAW + "CP01.xlsx",
     "steps": _ask(_gen(*IV, RAW + "CP01.xlsx")), "sites": ["register.interview", "register.gate_more"],
     "hint": "첫 질문에 「검사자는 E열 · 검사일시는 F열」, 다음 교정 칸에 「진행」, 확정 요약은 맞다 → 「더 돌릴까」가 뜬다."},
]

FLOWS += [
    # ---------------------------------------------------------------- 준비(bootstrap 뒤 골격 확정)
    {"id": "prep_confirm", "func": "준비", "label": "process 골격 확정 — 파생 대표 흐름 뷰 대조", "doc": "",
     "steps": _ask(["skeleton-confirm", "process", "--by", "작업대"]), "sites": ["prep.skeleton_confirm"],
     "hint": "json 통로는 아직 확정을 받지 않는다(B255 — 뷰 대조를 통로로 받을지 사용자 결정 대기). 흐름 뷰를 보이고 거부 문면으로 멈춘다."},
]

BY_ID = {f["id"]: f for f in FLOWS}


def public():
    """화면에 내는 목록 — 명령은 글로(사람이 무엇이 도는지 본다)."""
    return [{"id": f["id"], "func": f["func"], "label": f["label"], "doc": f["doc"], "hint": f.get("hint"), "sites": f.get("sites", []),
             "stage": f.get("stage"), "reg_type": f.get("reg_type"), "layer": f.get("layer"), "then": f.get("then", []),
             "steps": [{"cmd": " ".join(s["cmd"]), "ask": s["ask"]} for s in f["steps"]], "pre": f.get("pre", [])} for f in FLOWS]
