# -*- coding: utf-8 -*-
"""견본 묶음 — 레포 안 mock · 견본 문서를 **올리지 않고** 첫 화면에서 하나씩 골라 같은 세계(같은 그래프)에 넣어 본다.

견본 하나 = 원본 CLI 명령 줄 몇 개(`cmds`). 서버(`system_server.World.more("lib_add", <견본 id>)`)가 그 줄을 **같은 세계**에 차례로 붙여 돈다.
명령 · 인자는 `flows.py`의 흐름이 이미 쓰는 길 그대로다(새 명령 0). 묻는 자리는 모두 기본 답(CLI에서 Enter — 계속은 c)으로 넘긴다
(`"ask": False` — 서버의 준비 줄 규칙 그대로 · 화면 기록에 「자동」). 판단을 사람이 직접 하려면 문서함의 그 문서 흐름을 연다.

`reg` — 이 견본을 읽을 형식(doc_type)이 세계에 아직 없으면 먼저 칠 등록 줄(생성 → [검수] → 확정). 이미 있으면(앞 견본이 등록) 건너뛴다
(원본도 같은 형식을 두 번 등록하지 않는다 — 문서만 바꿔 인입한다). 순서는 사람이 고른 순서 그대로다.

`pre` — 세계를 세울 때 한 번 놓는 것(파일 사본 · 시험 덱 · mock 힌트) — `flows.py` 흐름의 `pre`와 같은 꼴 · 같은 파일.
`platform/tools/path_scenarios/lib_*.json`이 견본마다 화면 경로 ↔ CLI 경로를 잰다.
"""
from __future__ import annotations

RAW = "tests/fixtures/raw/"
PC = "platform/precards/"


def _ing(doc, *extra, dt=None):
    return ["ingest-file", doc, *(["--doc-type", dt] if dt else []), "--allow-mock", *extra]


def _gen(dt, layer, doc):
    return ["register", "generate", dt, layer, doc, "--allow-mock"]


def _review(dt):
    return ["register", "review", dt, "--allow-mock"]


def _confirm(dt):
    return ["register", "confirm", dt, "--by", "작업대", "--allow-mock"]


def _reg(dt, doc, review=False):
    """형식 등록 줄 — 생성 → (검수) → 확정. flows.py의 같은 형식 흐름(rfq · doc01 · ppt · deck · wb_work …)과 같은 줄."""
    return [_gen(dt, "process", doc), *([_review(dt)] if review else []), _confirm(dt)]


#: 세계 준비(한 번) — flows.py 흐름들의 pre와 같은 것만 모았다. 재생성 답(MOCK_REGEN)은 IPQC01 등록이 관문 FAIL → 재생성 → PASS로 가게 한다.
PRE = [
    {"regen": "ipqc", "src": "kit/참조어댑터/ipqc", "upto": 30},
    {"ppt": "B233S.pptx"},
    {"copy": RAW + "CP01.xlsx", "to": "노칭_CP01.xlsx"},
    {"copy": PC + "docs/TWD01.pptx", "to": "TWD01.pptx"}, {"hint": PC + "hints/TWD01@deck.json"},
    {"hint": PC + "hints/TWD01@interpret.json"}, {"hint": PC + "hints/TWD01.json"},
    {"copy": PC + "docs/PLAIN01.pptx", "to": "PLAIN01.pptx"}, {"hint": PC + "hints/PLAIN01@deck.json"},
    {"hint": PC + "hints/PLAIN01@interpret.json"},
]

#: 견본 — kind: 등록(형식을 새로 등록하고 인입) · 인입(등록된 형식으로 인입). form: 화면의 문서 종류(table · prose · ppt · word).
SAMPLES = [
    {"id": "cp01", "name": "CP01 관리계획서", "file": "CP01.xlsx", "form": "table", "kind": "인입",
     "what": "공정 · 특성 · 관리 방법 표. 형식 cp는 처음부터 등록되어 있어 바로 인입합니다.",
     "doc": RAW + "CP01.xlsx", "cmds": [_ing(RAW + "CP01.xlsx", "--step")]},
    {"id": "pfmea01", "name": "PFMEA01 공정 FMEA", "file": "PFMEA01.xlsx", "form": "table", "kind": "인입",
     "what": "고장 모드 · 영향 · 원인 표. 품질 층에 고장 노드를 붙입니다.",
     "doc": RAW + "PFMEA01.xlsx", "cmds": [_ing(RAW + "PFMEA01.xlsx", "--step")]},
    {"id": "notch_cp01", "name": "노칭_CP01 관리계획서", "file": "노칭_CP01.xlsx", "form": "table", "kind": "인입",
     "what": "CP01 사본에 파일 이름으로 공정(노칭) 좌표를 붙여 인입합니다. CP01을 먼저 넣었으면 같은 내용이라 보류됩니다(원본 동작).",
     "doc": "{GEN}/노칭_CP01.xlsx", "cmds": [_ing("{GEN}/노칭_CP01.xlsx", "--step")]},
    {"id": "ipqc01", "name": "IPQC01 공정검사성적서", "file": "IPQC01.xlsx", "form": "table", "kind": "등록",
     "what": "새 형식 ipqc를 등록(초안 → 관문 → 재생성 → 확정)하고 인입합니다.",
     "doc": RAW + "IPQC01.xlsx", "reg": ("ipqc", _reg("ipqc", RAW + "IPQC01.xlsx")),
     "cmds": [_ing(RAW + "IPQC01.xlsx", "--step", dt="ipqc")]},
    {"id": "ipqc02", "name": "IPQC02 공정검사성적서(같은 양식 다른 값)", "file": "IPQC02.xlsx", "form": "table", "kind": "인입",
     "what": "IPQC01과 헤더가 같은 변형 견본. 등록된 ipqc로 인입합니다(없으면 IPQC01로 먼저 등록).",
     "doc": RAW + "IPQC02.xlsx", "reg": ("ipqc", _reg("ipqc", RAW + "IPQC01.xlsx")),
     "cmds": [_ing(RAW + "IPQC02.xlsx", "--step", dt="ipqc")]},
    {"id": "rfq01", "name": "RFQ01 설비 견적 요청서", "file": "RFQ01.xlsx", "form": "prose", "kind": "등록",
     "what": "글로 된 엑셀. 산문 형식 brfq를 등록하고 청크로 인입합니다.",
     "doc": RAW + "RFQ01.xlsx", "reg": ("brfq", _reg("brfq", RAW + "RFQ01.xlsx", review=True)),
     "cmds": [_ing(RAW + "RFQ01.xlsx", "--step", dt="brfq")]},
    {"id": "mix01", "name": "MIX01 설비 사양서(여러 시트)", "file": "MIX01.xlsx", "form": "prose", "kind": "인입",
     "what": "표 시트와 글 시트가 섞인 문서. 시트 역할을 정해 brfq로 인입합니다(없으면 RFQ01로 먼저 등록).",
     "doc": RAW + "MIX01.xlsx", "reg": ("brfq", _reg("brfq", RAW + "RFQ01.xlsx")),
     "cmds": [_ing(RAW + "MIX01.xlsx", dt="brfq")]},
    {"id": "doc01", "name": "DOC01 사양서(Word)", "file": "DOC01.docx", "form": "word", "kind": "등록",
     "what": "Word 산문. 형식 bdoc를 등록하고 인입합니다.",
     "doc": RAW + "DOC01.docx", "reg": ("bdoc", _reg("bdoc", RAW + "DOC01.docx", review=True)),
     "cmds": [_ing(RAW + "DOC01.docx", "--step", dt="bdoc")]},
    {"id": "ppt_basic", "name": "PPT_basic 설비 현황", "file": "PPT_basic.pptx", "form": "ppt", "kind": "등록",
     "what": "기본 PPT. 형식 bppt를 등록하고 쪽마다 인입합니다.",
     "doc": RAW + "PPT_basic.pptx", "reg": ("bppt", _reg("bppt", RAW + "PPT_basic.pptx", review=True)),
     "cmds": [_ing(RAW + "PPT_basic.pptx", "--step", dt="bppt")]},
    {"id": "b233s", "name": "B233S 시험 덱", "file": "B233S.pptx", "form": "ppt", "kind": "인입",
     "what": "덱 구조 · 쪽 해석이 있는 시험 덱. bppt로 인입합니다(없으면 이 덱으로 먼저 등록).",
     "doc": "{GEN}/B233S.pptx", "reg": ("bppt", _reg("bppt", "{GEN}/B233S.pptx")),
     "cmds": [_ing("{GEN}/B233S.pptx", "--step", dt="bppt")]},
    {"id": "twd01", "name": "TWD01 탭용접 미용착 불량 개선 보고", "file": "TWD01.pptx", "form": "ppt", "kind": "등록",
     "what": "실무형 10장 덱(표 · 그림 · 차트). 형식 btwd를 등록하고 인입합니다. 쪽 해석 · 추출은 이 덱에 맞춘 mock 답입니다.",
     "doc": "{GEN}/TWD01.pptx", "reg": ("btwd", _reg("btwd", "{GEN}/TWD01.pptx")),
     "cmds": [_ing("{GEN}/TWD01.pptx", "--step", dt="btwd")]},
    {"id": "plain01", "name": "PLAIN01 운영 회의 덱(공정 표기 없음)", "file": "PLAIN01.pptx", "form": "ppt", "kind": "등록",
     "what": "공정 이름이 없는 덱. 공정 좌표 자리를 접고 인입합니다. 쪽 해석 · 추출은 mock 답입니다.",
     "doc": "{GEN}/PLAIN01.pptx", "reg": ("bplain", _reg("bplain", "{GEN}/PLAIN01.pptx")),
     "cmds": [_ing("{GEN}/PLAIN01.pptx", "--step", dt="bplain")]},
]

BY_ID = {s["id"]: s for s in SAMPLES}


def public():
    """화면에 내는 목록 — 이름 · 파일 · 등록/인입 · 한 줄 설명 · 칠 명령(글)."""
    return [{"id": s["id"], "name": s["name"], "file": s["file"], "form": s["form"], "kind": s["kind"], "what": s["what"],
             "reg": s["reg"][0] if s.get("reg") else None,
             "cmds": [" ".join(c) for c in (s["reg"][1] if s.get("reg") else []) + s["cmds"]]} for s in SAMPLES]
