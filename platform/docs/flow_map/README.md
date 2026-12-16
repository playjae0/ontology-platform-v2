# 원본 흐름 지도 — 줄 양식 (v2)

지도 한 줄 = JSON 객체 하나. 한 줄에서 시험 하나를 바로 만들 수 있어야 한다.
코드 기준 = v2 레포 루트(원본 ontology_system 05b65d8과 core · parser · kit · run.py 동일, cli/는 S2를 얹음).
구조도·명세 기준 = 원본 최신 HEAD 96978e9 (docs/구조도 · docs/spec).

{
 "id": "REG-HDR-03",                 // 흐름약자-구간-번호 (BOOT / REG / ING-T(표) / ING-P(산문 엑셀) / ING-D(PPT·deck) / SCH(스키마 영향))
 "flow": "등록",                      // bootstrap | 등록 | 인입-표 | 인입-산문 | 인입-PPT | 스키마영향
 "stage": "헤더 범위 후보 — 고를 목록",   // 단계·기능 (짧은 명사형)
 "input": "표본 시트 셀 · 어댑터 expects.header_row/data_start_row",
 "condition": "끝 행과 데이터 첫 행 사이 빈 행이 없고(e == d-1), 시작~데이터 위 행 중 매핑한 열 전부에 이름이 서고 병합을 가르지 않는 행이 둘 이상",
 "site": "register.header_range",     // cli/_io.py SITES 이름, 없으면 null
 "options": ["헤더 끝 행 후보 중 하나", "데이터 첫 행 후보 중 하나"],
 "human_can_set": "끝 행·데이터 첫 행만 고름(시작 행은 코드가 정함). 비대화형이면 --instruct 줄 안내",
 "output": "state.instructions[] 에 told(header_row [a,e], data_start_row d) 기록",
 "next": ["REG-HDR-02"],
 "code": [{"file": "parser/preflight.py", "line": 105, "func": "header_candidate", "anchor": "if len(ends) > 1:"}],
 "structure_doc": {"ref": "01_등록_흐름.md 「사람이 정하는 셋」", "match": "일치|어긋남|없음", "note": ""},
 "spec": {"ref": "docs/spec/6_파서와구축모드.md §6.x", "match": "일치|어긋남|없음|패치섞임", "note": ""},
 "screen": {"match": "같음|같음 · 지정 일부 없음|없음|해당 없음|다름|미확인", "where": "platform/web/index.html:702", "note": ""},
 "reached": "화면=CLI 대조|원본=v2 CLI 대조|못 닿음 — 까닭",   // 시험으로 그 갈래에 실제로 닿았는가(흐름 추적기)
 "test": "t_reg_hdr_03_candidate_list",   // 시험 이름(아직 없으면 지을 이름)
 "test_how": "조건을 강제할 표본·답과 기대(물음이 서는가/후보 목록/산출)",
 "scope": "범위 안|범위 밖",              // 범위 밖 = 맞추려면 원본 코드를 고쳐야 함
 "defect": ""                            // 원본 결함·의문이면 한 줄
}

규칙
- condition은 코드의 if 조건을 사람 말로 풀되 빠짐없이. 분기 하나 = 줄 하나(같은 함수라도 갈래가 다르면 줄을 나눈다).
- code.anchor는 그 줄 원문 일부(줄 번호가 바뀌어도 찾을 수 있게). line은 v2 레포 기준.
- structure_doc / spec은 실제로 열어 읽은 것만. 안 읽었으면 "미확인".
- screen: 화면(작업대)이 그 갈래를 어떻게 다루는가.
  - 같음 = 화면 경로가 같은 갈래로 들어가고 같은 선택지·문면을 보인다(path_compare 지도 줄 대조로 확인한 것 포함).
  - 같음 · 지정 일부 없음 = 화면 경로가 같은 갈래로 들어간다. 다만 그 줄의 CLI 옵션 일부(--hint · --sheets 등)를 화면에서 고를 수 없다.
  - 없음 = 화면에서 그 갈래를 일으킬 조작이 없다(CLI 옵션 · 정보층 선언 편집 등). 원본=v2 동작은 branch_compare로 따로 잰다.
  - 해당 없음 = 비대화형 갈래(작업대는 늘 대화형 --io json이라 서지 않는다).
  - 다름 = 화면이 원본과 **다르게 동작**한다 — 0이어야 한다(있으면 v2 결함으로 고친다).
- reached: `flow_map.py mark --path <path_compare 추적 폴더> --branch <branch_compare 결과.json…> --why why_unreached.json`이 다시 쓴다. 화면=CLI는 path_compare, 원본=v2는 branch_compare. 못 닿은 줄의 사유는 [`why_unreached.json`](why_unreached.json)(없으면 지난 사유를 둔다). 지난번 닿았다가 빠진 줄이 있으면 mark가 rc 1로 알린다.
- 요청문(docs/안건, B번호 요청문)은 근거로 쓰지 않는다.

시험 도구(이 회차)
- `platform/tools/flow_map.py check | index | render | cover | mark` — 근거 검사 · 추적 색인 · 사람용 표 · 닿은 줄 집계 · 닿음 칸 다시 쓰기
- `platform/tools/flow_trace/` — 흐름 추적기(켤 때만 · core·parser 무수정). 지도 줄의 코드 근거에 닿은 차례·횟수를 프로세스마다 적는다.
- `platform/tools/path_compare.py --trace DIR` — 화면 경로 ↔ CLI 경로, 단계마다 산출물 + **닿은 지도 줄(조건 갈래)** 대조
- `platform/tools/branch_compare.py` — 원본(기준 커밋 사본) ↔ v2, 화면이 일으키지 않는 갈래(정보층 선언 변경 · CLI 옵션 · 실패 길) 대조
- `platform/tools/ui_header_check.cjs` — 격자에서 헤더 범위(첫 행 → 끝 행 → 데이터 첫 행)를 눌러 지시 · 대장 반영까지
