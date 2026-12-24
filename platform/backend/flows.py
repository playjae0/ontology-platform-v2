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

import samples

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

#: mock 관문 FAIL 갈래 — 같은 첫 초안(LLM 3회차 스냅숏 · G13 · G14 FAIL)을 **재생성 답 없이** 다른 이름 `ipqcx`로 둔다(작업대 세계의 fixture 사본에만).
#: 화면에서 「새 이름으로 등록 · ipqcx」를 고르면 관문 FAIL로 서고, 상태 보기(REG-STS-03) · 이어서 다시(REG-GEN-17 — 지난 판정을 지시로)가
#: 원본 코드 그대로 지난다. 손으로 쓴 초안이 아니다(같은 스냅숏을 이름만 바꿈).
MOCK_FAIL = {"fx": "ipqcx", "py": "tests/fixtures/fixtures/adapters/ipqc.py", "json": "tests/fixtures/fixtures/schemas/ipqc.json"}

#: **실호출 경로에서만 서는 판단 자리**(PRECARD — 녹화 전 카드 미리 만들기) — 흐름이 `probe`를 지니면 서버가 mock이어도 그 흐름만
#: 실호출 탐침 세계(`system_server.World._probe_of` — USE_MOCK=0 · 가짜 응답기 · 실전송 0)로 돈다. 답 책은 레포 상대 경로다.
#: `platform/precards/books/`의 답은 **가짜 답**이다(원본이 받는 꼴 그대로 · 녹화 뒤 진짜 답으로 재확인) — 정답으로 읽지 않는다.
#: 표본 사본은 `platform/precards/make_docs.py`(레포 표본을 한 군데만 바꾼 것). 쪽 판독(deck_read)은 쪽 캡처 길(PyMuPDF)이 있는
#: 기계에서만 선다 — 없으면 원본이 안내하는 --no-capture가 붙고 판독은 건너뛴다(화면 줄에 이유).
EQUIV = "platform/tools/live_books/mock_equiv.json"
PC = "platform/precards/"

#: 등록 · 인입 뒤에 이어 칠 수 있는 원본 CLI 갈래(사람이 고르는 조작 — 흐름 지도 화면 「없음」 (a)) · 서버 `World.MORE`
REG_MORE = ["status", "regen", "revise", "schema_only", "as", "use_basic", "resume"]
ING_MORE = ["ingest_auto", "ingest_dt", "ingest_copy", "ingest_copy_revise"]

FLOWS = [
    # ---------------------------------------------------------------- 작업대(03 시안 흐름 — ① 올리기 ② 등록 ③ 인입 ④ 결과)
    # 등록은 새 형식이어야 보인다 — mock에서 생성 초안(fixture)이 있는 표 형식은 ipqc뿐이라 IPQC01이다. CP01의 형식 cp는
    # bootstrap이 이미 등록해 두므로 CP01은 등록을 건너뛰고 인입으로 간다(지문 스캔 → cp).
    {"id": "wb_reg", "func": "작업대", "stage": "reg", "reg_type": "ipqc", "layer": "process",
     "label": "IPQC01 공정검사성적서 — 등록(새 형식 ipqc) → 확정 → 인입 → 결과, 한 문서로", "doc": RAW + "IPQC01.xlsx",
     "pre": [MOCK_REGEN, MOCK_FAIL, {"copy": RAW + "IPQC01.xlsx", "to": "다른폴더/IPQC01.xlsx"}], "doc2": "{GEN}/다른폴더/IPQC01.xlsx",
     "steps": _ask(_gen("ipqc", "process", RAW + "IPQC01.xlsx")),
     "then": ["instruct", "confirm", "ingest", *REG_MORE, *ING_MORE],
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
    {"id": "wb_coord", "func": "작업대", "stage": "ing",
     "label": "문서 좌표 예시 — 노칭_CP01(파일명에 공정 이름) 인입 · 골격 나무 클릭", "doc": "{GEN}/노칭_CP01.xlsx",
     "pre": [{"copy": RAW + "CP01.xlsx", "to": "노칭_CP01.xlsx"}],
     "steps": _ask(_ing("{GEN}/노칭_CP01.xlsx", "--step")),
     "hint": "원본은 파일명 조각이 골격 이름에 맞거나(제안) 골격 1단이 둘 이상일 때만 문서 좌표를 묻는다 — 그래서 파일명에 공정 이름을 붙인 "
             "사본이다. 물음이 뜨면 오른쪽 골격 나무에서 노드를 누른다(누른 노드 = 문서 좌표 · 제안은 굵게). 그 뒤는 CP01 인입과 같다.",
     "sites": ["ingest.doc_coord", "ingest.go.step", "ingest.gate_table", "ingest.go.judge_preview", "ingest.go.process_group",
               "ingest.go.write_result"]},
    {"id": "mix", "func": "인입", "label": "MIX01 — 시트 역할(여러 시트 문서)", "doc": RAW + "MIX01.xlsx",
     "steps": _auto(_gen("brfq", "process", RAW + "RFQ01.xlsx"), _confirm("brfq")) + _ask(_ing(RAW + "MIX01.xlsx", dt="brfq")),
     "sites": ["ingest.sheet_roles"]},
    {"id": "mix_step", "func": "인입", "label": "MIX01 --step — 시트 구조 · 목차 노드화(실호출 경로에서만 묻는다 · 탐침 모드로 띄울 때)", "doc": RAW + "MIX01.xlsx",
     "steps": _auto(_gen("brfq", "process", RAW + "RFQ01.xlsx"), _confirm("brfq")) + _ask(_ing(RAW + "MIX01.xlsx", "--step", dt="brfq")),
     "probe": {},                                  # 탐침만 고정 · 답은 서버 기본(책 없음 = 합성 답) — 답 책을 바꿔도 이 흐름이 묻는 자리는 그대로
     "sites": ["ingest.sheet_roles", "ingest.structure.sheet", "ingest.go.step", "ingest.go.outline_nodes", "ingest.go.write_result"]},
    {"id": "rfq", "func": "인입", "label": "RFQ01 — 산문 엑셀 인입 · 사람 후보", "doc": RAW + "RFQ01.xlsx",
     "steps": _auto(_gen("brfq", "process", RAW + "RFQ01.xlsx"), _review("brfq"), _confirm("brfq"))
     + _ask(_ing(RAW + "RFQ01.xlsx", "--step", dt="brfq")),
     "then": ["ingest_auto", "ingest_dt"],                    # 형식 없이 인입하면 산문은 지문을 못 뜬다(ING-T-10 ①) → 사람이 형식을 고른다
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
    # 노코드 작업대 PPT — ① 등록(형태 판정 · 고정 어댑터 권유 — 사람이 슬라이드 위 근거를 보고 답한다) → ② 등록 확정 →
    # ③ 덱 구조 · 쪽 해석(원본은 쪽 해석(--interpret)을 시험 운행(--split-only)으로만 돈다 — cli/ingest.py · 그래프 쓰기 0) →
    # ④ 같은 문서 인입(덱 구조 · 추출 · 쓰기). ②~④는 화면의 이어 하기(then — 서버 World.MORE)다.
    {"id": "ppt_wb", "func": "작업대", "stage": "reg", "reg_type": "bppt", "layer": "process",
     "label": "시험 덱(pptx) — 등록 → 덱 구조 · 쪽 해석 → 인입(추출 · 쓰기), 한 문서로", "doc": "{GEN}/B233S.pptx", "pre": [DECK],
     "steps": _ask(_gen("bppt", "process", "{GEN}/B233S.pptx")),
     "then": ["confirm", "interpret", "ingest"],
     "sites": ["register.basic", "ingest.go.step", "ingest.deck", "ingest.interpret", "ingest.go.extract", "ingest.human_gate",
               "ingest.go.write_result"]},
    # 노코드 작업대 엑셀 산문 — ① 등록(시트 역할 → 형태 판정 · 고정 어댑터 권유 → 원문 위 청크) → ② 등록 확정 → ③ 인입.
    {"id": "wb_plain", "func": "작업대", "stage": "reg", "reg_type": "bplain", "layer": "process",
     "label": "공정 표기 없는 덱(pptx) — 등록 → 덱 구조 · 쪽 해석 → 인입, 공정 자리 접기", "doc": "{GEN}/PLAIN01.pptx", "pre": [{"copy": PC + "docs/PLAIN01.pptx", "to": "PLAIN01.pptx"}, {"hint": PC + "hints/PLAIN01@deck.json"}, {"hint": PC + "hints/PLAIN01@interpret.json"}],
     "steps": _ask(_gen("bplain", "process", "{GEN}/PLAIN01.pptx")),
     "then": ["confirm", "interpret", "ingest"],
     "sites": ["register.basic", "ingest.go.step", "ingest.deck", "ingest.interpret", "ingest.go.extract", "ingest.human_gate",
               "ingest.go.write_result"]},
    # 노코드 작업대 실무형 덱 — 탭용접 미용착 불량 개선 보고(창작 10장 · 표 3 · 그림 4 · 차트 2). 쪽 해석 · 덱 구조 · 추출은 이 덱에 맞춘 가짜 답.
    {"id": "wb_work", "func": "작업대", "stage": "reg", "reg_type": "btwd", "layer": "process",
     "label": "실무형 덱(pptx) — 탭용접 미용착 불량 개선 보고 10장: 등록 → 덱 구조 · 쪽 해석 → 인입(추출 · 쓰기)", "doc": "{GEN}/TWD01.pptx",
     "pre": [{"copy": PC + "docs/TWD01.pptx", "to": "TWD01.pptx"}, {"hint": PC + "hints/TWD01@deck.json"},
             {"hint": PC + "hints/TWD01@interpret.json"}, {"hint": PC + "hints/TWD01.json"}],
     "steps": _ask(_gen("btwd", "process", "{GEN}/TWD01.pptx")),
     "then": ["confirm", "interpret", "ingest"],
     "sites": ["register.basic", "ingest.go.step", "ingest.deck", "ingest.interpret", "ingest.go.extract", "ingest.human_gate",
               "ingest.go.write_result"]},
    # 노코드 작업대 엑셀 산문 — ① 등록(시트 역할 → 형태 판정 · 고정 어댑터 권유 → 원문 위 청크) → ② 등록 확정 → ③ 인입.
    {"id": "wb_prose", "func": "작업대", "stage": "reg", "reg_type": "brfq", "layer": "process",
     "label": "RFQ01 설비 견적 요청서 — 등록(시트 역할 · 형태 판정 · 고정 어댑터) → 확정 → 인입 → 결과, 한 문서로", "doc": RAW + "RFQ01.xlsx",
     "steps": _ask(_gen("brfq", "process", RAW + "RFQ01.xlsx")),
     "then": ["confirm", "ingest"],
     "sites": ["register.sheet_roles", "register.basic", "ingest.go.step", "ingest.human_gate", "ingest.go.write_result"]},
    # 형태 판정이 서지 않는 문서 — 원본이 표인가 산문인가를 묻는다(register.form). 산문이면 고정 어댑터로 이어진다.
    {"id": "wb_form", "func": "작업대", "stage": "reg", "reg_type": "bfont", "layer": "process",
     "label": "FONT01 — 표인가 산문인가(형태 판정이 서지 않음) → 등록 → 확정", "doc": RAW + "FONT01.xlsx",
     "steps": _ask(_gen("bfont", "process", RAW + "FONT01.xlsx")),
     "then": ["confirm", "ingest"], "sites": ["register.form"]},
    {"id": "ing_spread", "func": "인입", "label": "MIX01_twin --step — 시트 힌트가 뒤 시트로 번질지(실호출 경로 · 가짜 답)",
     "doc": "{GEN}/MIX01_twin.xlsx", "pre": [{"copy": PC + "docs/MIX01_twin.xlsx", "to": "MIX01_twin.xlsx"}],
     "steps": _auto(_gen("brfq", "process", RAW + "RFQ01.xlsx"), _confirm("brfq")) + _ask(_ing("{GEN}/MIX01_twin.xlsx", "--step", dt="brfq")),
     "probe": {"book": PC + "books/structure_spread.json"},
     "hint": "첫 시트 「사양」 구조 카드에서 힌트 「개요 본문 1~2는 무시」를 보내면 가짜 답이 R2~R3을 무시로 바꾸고, 같은 글 줄이 있는 "
             "「사양(2)」로 번질지 묻는다. 답은 가짜(녹화 뒤 진짜 답으로 재확인).",
     "sites": ["ingest.sheet_roles", "ingest.structure.sheet", "ingest.structure.spread", "ingest.go.step", "ingest.go.outline_nodes",
               "ingest.go.write_result"]},
    {"id": "deck_read", "func": "인입", "label": "시험 덱(pptx) — 덱 구조 뒤 쪽 판독 표(실호출 경로 · 쪽 캡처 필요)", "doc": "{GEN}/B233S.pptx",
     "pre": [DECK], "probe": {"book": EQUIV},
     "steps": _auto(_gen("bppt", "process", "{GEN}/B233S.pptx"), _confirm("bppt")) + _ask(_ing("{GEN}/B233S.pptx", "--step", dt="bppt")),
     "hint": "쪽 판독은 쪽 캡처(PyMuPDF)가 있어야 선다. 판독 답은 가짜(최소 답)라 요약 · 상자는 비어 있다 — 녹화 뒤 진짜 답으로 재확인.",
     "sites": ["ingest.go.step", "ingest.deck", "ingest.reading", "ingest.go.outline_nodes", "ingest.go.extract", "ingest.human_gate",
               "ingest.go.write_result"]},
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
    {"id": "reg_variant", "func": "등록", "label": "IPQC02 — 이미 있는 양식과 헤더가 같다(그 새 판으로 고칠까)", "doc": RAW + "IPQC02.xlsx",
     "pre": [MOCK_REGEN], "steps": _auto(_gen("ipqc", "process", RAW + "IPQC01.xlsx"), _confirm("ipqc"))
     + _ask(_gen("ipqc", "process", RAW + "IPQC02.xlsx")), "sites": ["register.variant"],
     "hint": "준비 단계가 IPQC01로 ipqc를 등록 · 확정해 둔다. 같은 헤더의 IPQC02를 같은 이름으로 생성하면 원본이 「그 새 판으로 고칠까」를 묻는다."},
    {"id": "reg_variant_new", "func": "등록", "label": "IPQC01_extra — 헤더 하나 다른 새 양식 · 컬럼 대응표 · 좌표 미스(실호출 경로 · 가짜 답)",
     "doc": "{GEN}/IPQC01_extra.xlsx",
     "pre": [{"copy": PC + "docs/IPQC01_extra.xlsx", "to": "IPQC01_extra.xlsx"}],
     "probe": {"book": PC + "books/variant_orphans.json"},
     "steps": _auto(_gen("ipqc", "process", RAW + "IPQC01.xlsx"), _confirm("ipqc"))
     + _ask(_gen("ipqc", "process", "{GEN}/IPQC01_extra.xlsx"), _review("ipqc@IPQC01_extra")),
     "hint": "① 「비고」 열이 더 있어 새 양식(변형) 이름을 묻는다 — 엔터(기본 이름 IPQC01_extra)로 가야 ③ 검수 명령이 맞는다 · ② 컬럼 대응표(원본 "
             "B250): 기존 컬럼 ↔ 이번 컬럼 한 화면, 이번에만 있는 「비고」 · 「최근 불량 이력」은 표 안에서 안 읽음 — 엔터면 확정 · ③ 검수 리허설에서 골격에 "
             "없는 공정 이름(레이저 마킹)이 좌표 미스로 잡혀 LLM 보조를 켤지 묻는다(mock은 묻지 않고 끈다).",
     "reg_type": "ipqc", "layer": "process", "then": ["confirm", "status", "ingest_auto", "ingest_dt"],
     "sites": ["register.variant", "register.coord_llm"]},
    {"id": "reg_header", "func": "등록", "label": "IPQC01_2head — 헤더 2행, 헤더 끝 · 데이터 첫 행 고르기(실호출 경로 · 가짜 답)",
     "doc": "{GEN}/IPQC01_2head.xlsx", "pre": [{"copy": PC + "docs/IPQC01_2head.xlsx", "to": "IPQC01_2head.xlsx"}],
     "probe": {"book": PC + "books/header_range.json"},
     "steps": _ask(_gen("ipqc", "process", "{GEN}/IPQC01_2head.xlsx")),
     "hint": "가짜 생성 답이 헤더를 2행(양식번호 줄)으로 잡아 관문 G26이 서고, 3 · 4행 중 어디까지 헤더인지 코드가 가르지 못해 사람에게 묻는다. "
             "4행 · 5행을 고르면 관문이 통과한다.",
     "stage": "reg", "reg_type": "ipqc", "layer": "process", "then": ["instruct", "confirm", "ingest", "status"],
     "sites": ["register.header_range"]},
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
    # ---------------------------------------------------------------- 준비(정보층 — 사람이 고치는 층 config · 공통 config)
    {"id": "wb_boot", "func": "준비", "stage": "boot", "reg_type": "cp", "layer": "process",
     "label": "정보층 — 카테고리 더하기 · 빼기 · home 고치고 미리 보기 · 적용(bootstrap)", "doc": RAW + "CP01.xlsx",
     "steps": _ask(["bootstrap", "--dry-run"]), "then": ["boot_dry", "boot", "ingest"],
     "hint": "원본에서 사람이 손으로 고치던 층 config(카테고리 · 정의문)와 공통 config(home)를 표에서 고친다. 미리 보기는 "
             "bootstrap --dry-run(쓰기 0) · 적용은 bootstrap — 판정과 멈춤 줄은 원본이 낸다. 노드가 생긴 뒤의 home 변경을 보려면 "
             "먼저 CP01을 인입한다.",
     "sites": []},
    # ---------------------------------------------------------------- 준비(bootstrap 뒤 골격 확정)
    {"id": "prep_confirm", "func": "준비", "label": "process 골격 확정 — 파생 대표 흐름 뷰 대조", "doc": "",
     "steps": _ask(["skeleton-confirm", "process", "--by", "작업대"]), "sites": ["prep.skeleton_confirm"],
     "hint": "json 통로는 아직 확정을 받지 않는다(B255 — 뷰 대조를 통로로 받을지 사용자 결정 대기). 흐름 뷰를 보이고 거부 문면으로 멈춘다."},
]

#: 지저분한 표 표본(흐름 지도 점검 — 헤더 구간 · platform/precards/make_messy.py) — 실호출 경로 · 가짜 생성 답. 등록 작업대(stage reg)로 띄워
#: 생성 뒤 격자에서 헤더 범위 · 데이터 첫 행을 고르고(지시) → 확정 → 같은 문서 인입까지 간다(헤더가 뒤 단계 값에 미치는 영향).
REGWB = {"func": "등록", "stage": "reg", "reg_type": "ipqc", "layer": "process", "then": ["instruct", "confirm", "ingest", "status"]}


def _messy(fid, doc, book, label, hint, sites):
    return {"id": fid, **REGWB, "label": label, "doc": "{GEN}/" + doc, "pre": [{"copy": PC + "docs/" + doc, "to": doc}],
            "probe": {"book": PC + "books/" + book}, "steps": _ask(_gen("ipqc", "process", "{GEN}/" + doc)), "hint": hint, "sites": sites}


FLOWS += [
    _messy("reg_h35", "IPQC01_h35d8.xlsx", "messy_h35_one.json",
           "IPQC01_h35d8 — 헤더 3~5행 · 데이터 8행부터(생성 답이 이름 행 하나만 짚음 · 가짜 답)",
           "3행 묶음(병합) · 4행 이름 · 5행 단위 · 6행 메모 · 7행 빈 행 · 8행부터 데이터. 가짜 생성 답은 헤더 4행 · 데이터 5행. 격자 행 번호를 "
           "3 → 5 → 8 차례로 누르면 지시 「헤더는 3~5행 · 데이터는 8행부터」가 쓰인다.", ["register.view(격자 · 지시 글)"]),
    _messy("reg_h35_group", "IPQC01_h35d8.xlsx", "messy_h35_group.json",
           "IPQC01_h35d8 — 생성 답이 묶음 행(3행) 하나만 헤더로 짚음(G26 · 헤더 범위 · 가짜 답)",
           "가짜 생성 답이 헤더를 3행(병합 묶음)으로 짚어 매핑한 열 이름이 서지 않는다 — 관문 G26 → 원본이 헤더 범위를 묻거나 후보를 제안한다.",
           ["register.header_range"]),
    _messy("reg_t5h", "IPQC01_title5h.xlsx", "messy_t5h_one.json",
           "IPQC01_title5h — 제목 · 결재란 1~4행 · 5~6행 병합 2단 헤더(생성 답이 6행만 · 가짜 답)",
           "K열 「적용모델」은 5~6행 세로 병합 — 6행만 헤더로 잡으면 K 이름이 빈다. 격자에서 5 → 6 → 7을 누르면 「헤더는 5~6행 · 데이터는 7행부터」.",
           ["register.view(격자 · 지시 글)", "register.header_range"]),
    _messy("reg_blankhead", "IPQC01_blankhead.xlsx", "messy_blankhead.json",
           "IPQC01_blankhead — 머리 빈칸인데 값이 든 Q열(가짜 답 — 참조 어댑터 그대로)",
           "Q열은 헤더 칸이 비어 있고 값만 있다. 원본은 머리 빈 열을 헤더 이름 목록에서 뺀다(parser/preflight.header_labels) — 남는 열로 묻는지 본다.",
           ["register.view(격자 · 지시 글)"]),
]

#: **내 파일 흐름**(wb_any) — 사람이 올린 아무 문서(엑셀 · PPT · Word · PDF)로 등록 → 확정 → 인입. 형식(doc_type) · 층 · 시작 방법은
#: 화면에서 고른다(서버 `World.set_custom`이 이 틀에 채워 흐름을 짓는다 — 명령은 원본 CLI 그대로).
#: mock 세계에서는 생성 초안이 fixture에만 있다(원본 cli/register/draft.py D-10) — 새 이름의 LLM 생성은 실호출에서만 선다.
#: mock에서 끝까지 가는 길: 기본 어댑터(--use-basic — 산문 · PPT처럼 분할이 자명한 문서) 또는 fixture가 있는 형식 이름(ipqc 등).
ANY_START = {"gen": [], "gen_basic": ["--use-basic"], "gen_llm": ["--no-basic"], "ingest": None}
FLOWS += [
    {"id": "wb_any", "func": "작업대", "stage": "reg", "any": True, "reg_type": None, "layer": None, "doc": None,
     "label": "내 파일 — 올리고 형식 · 층을 골라 등록 → 확정 → 인입",
     "pre": [MOCK_REGEN], "steps": [],
     "then": ["instruct", "confirm", "ingest", *REG_MORE, "ingest_auto", "ingest_dt"],
     "hint": "① 파일을 올리고 형식(doc_type) · 층 · 시작 방법을 고른다 → ② 시스템이 열 판정 · 어댑터 초안 · 관문 → ③ 격자에서 헤더 · 데이터 행, "
             "열 ↔ 필드를 고친다(register review --instruct) → ④ 등록 확정 → ⑤ 같은 파일 인입(--step). mock에서 새 이름의 LLM 생성은 "
             "초안이 없어 멈춘다(원본 D-10) — 실호출을 켜거나 기본 어댑터를 고른다.",
     "sites": ["register.view(격자 · 지시 글)", "ingest.go.step", "ingest.go.judge_preview", "ingest.go.write_result"]},
]

#: **견본 묶음**(wb_lib) — 레포 견본(`samples.py`)을 첫 화면에서 하나씩 골라 **같은 세계**에 넣는다(올리기 0). 고를 때마다 서버가 그 견본의
#: 원본 CLI 줄(형식이 없으면 등록 줄부터)을 이 세계에 붙여 돈다(`World.lib_add`) — 결과는 같은 그래프에 쌓인다. 「처음부터 다시」 = 새 세계.
FLOWS += [
    {"id": "wb_lib", "func": "작업대", "stage": "lib", "label": "견본 하나씩 넣어 보기 — 같은 그래프에 쌓기", "doc": None,
     "pre": samples.PRE, "steps": [], "then": ["lib_add"],
     "hint": "견본을 고르면 그 문서를 원본 CLI 순서 그대로(형식이 없으면 등록 → 확정 → 인입) 이 세계에 넣습니다. 묻는 자리는 기본 답(CLI의 Enter)으로 넘깁니다."},
]

BY_ID = {f["id"]: f for f in FLOWS}


def public():
    """화면에 내는 목록 — 명령은 글로(사람이 무엇이 도는지 본다)."""
    return [{"id": f["id"], "func": f["func"], "label": f["label"], "doc": f["doc"], "hint": f.get("hint"), "sites": f.get("sites", []),
             "stage": f.get("stage"), "any": f.get("any", False), "reg_type": f.get("reg_type"), "layer": f.get("layer"), "then": f.get("then", []),
             "steps": [{"cmd": " ".join(s["cmd"]), "ask": s["ask"]} for s in f["steps"]], "pre": f.get("pre", [])} for f in FLOWS]


#: 노코드 작업대(`web/wb/`)의 문서함 — 실무자가 고르는 것은 「문서」다(흐름 id는 화면 뒤). 종류마다 화면 흐름이 다르다
#: (`platform/docs/이전/00_판정기준.md` §2 — 엑셀 표 · 엑셀 산문 · PPT · 정보층). 표본은 위 흐름이 이미 쓰는 레포 표본 그대로다.
#: `real`이 거짓이면 그 문서의 묻는 자리는 실호출 경로 · 가짜 답(탐침)에서만 서서 화면에 그 사실을 적는다.
WB_DOCS = [
    {"flow": "wb_reg", "kind": "table", "name": "IPQC01 공정검사성적서", "file": "IPQC01.xlsx", "task": "새 형식 등록 → 확정 → 인입 → 결과", "real": True},
    {"flow": "wb_ing", "kind": "table", "name": "CP01 관리계획서", "file": "CP01.xlsx", "task": "인입 → 결과 (형식 cp는 등록되어 있음)", "real": True},
    {"flow": "reg_h35", "kind": "table", "name": "IPQC01_h35d8 공정검사성적서(헤더 여러 행)", "file": "IPQC01_h35d8.xlsx",
     "task": "헤더 범위 · 데이터 첫 행을 격자 행 번호로 고치기 → 다시 읽기", "real": False},
    {"flow": "reg_header", "kind": "table", "name": "IPQC01_2head 공정검사성적서(헤더 끝 물음)", "file": "IPQC01_2head.xlsx",
     "task": "시스템이 묻는 헤더 끝 · 데이터 첫 행을 격자에서 고르기", "real": False},
    {"flow": "wb_coord", "kind": "table", "name": "노칭_CP01 관리계획서", "file": "노칭_CP01.xlsx", "task": "문서 좌표 → 인입 → 결과", "real": True},
    {"flow": "wb_prose", "kind": "prose", "name": "RFQ01 설비 견적 요청서", "file": "RFQ01.xlsx", "task": "등록(시트 역할 · 형태 판정) → 확정 → 인입 → 결과", "real": True},
    {"flow": "wb_form", "kind": "prose", "name": "FONT01 표인가 산문인가", "file": "FONT01.xlsx", "task": "형태를 사람이 정함 → 등록 → 확정", "real": True},
    {"flow": "ing_spread", "kind": "prose", "name": "MIX01_twin 설비 사양서", "file": "MIX01_twin.xlsx",
     "task": "시트 역할 → 구조 고치기 → 추출 → 결과", "real": False},
    {"flow": "ppt_wb", "kind": "ppt", "name": "B233S 시험 덱", "file": "B233S.pptx", "task": "등록 → 덱 구조 → 쪽 해석 → 인입(추출 · 쓰기) → 결과", "real": True},
    {"flow": "wb_plain", "kind": "ppt", "name": "PLAIN01 운영 회의 덱(공정 표기 없음)", "file": "PLAIN01.pptx", "task": "등록 → 덱 구조(공정 칸 접힘) → 쪽 해석 → 인입", "real": False},
    {"flow": "wb_work", "kind": "ppt", "name": "TWD01 탭용접 미용착 불량 개선 보고(실무형 10장)", "file": "TWD01.pptx",
     "task": "등록 → 덱 구조 → 쪽 해석 → 인입(추출 · 쓰기) → 결과", "real": False},
    {"flow": "wb_boot", "kind": "layer", "name": "정보층", "file": None, "task": "층 · 카테고리 · home 선언 → 미리 보기 → 적용", "real": True},
]
