> **옛 기록이다(2026-12-29에 옮김).** 여기 나오는 옛 작업대(`system_server.py`, `web/wb`, `precards`, 비교와 녹화 도구)는 지웠다. 꺼내 보려면 `git show d842404f:<경로>`. 지금 상태는 `platform/STATUS.md`다.

# v2 진행 현황 (STATUS)

> 2026-12-28: 만들 화면과 합격 기준은 [`docs/22_화면_합격기준.md`](docs/22_화면_합격기준.md), 지울 후보는 [`docs/23_제거_후보.md`](docs/23_제거_후보.md)를 본다. 준비 화면은 만들었고(`python platform/backend/service.py --project <레포 밖 폴더> --live <llm.json>`, 주소 `/prepare`) 통과한 기준은 `22`에 표시했다. 온톨로지 맵은 준비 화면 아래에 있다. 화면마다 설명 문서를 [`docs/화면/`](docs/화면/)에 쓴다. 양식 등록은 1단계(표의 모양)와 2단계(열의 뜻)까지 되고, 결과 만들어 보기, 엑셀 내려받기, 확정까지 된다. LLM이 어댑터를 만드는 단계는 아직 없고, 문서 인입과 결과 화면은 아직 없다. 아래는 원본 `04a16e3`을 가져오기 전의 기록이며, 표 등록 화면은 지금 엔진에서 동작하지 않는다.

기준: main `a364bfb` (2026-12-13, PR #12까지 병합). 판정 기준은 [`docs/00_판정기준.md`](docs/00_판정기준.md), 실행법은 [`README.md`](README.md).
아래 수치는 이 커밋의 코드와 `docs/`의 보고 10 · 11 · 12에서 직접 대조한 것이며, 대조하지 못한 칸은 「확인 못함」으로 적는다.

**새 판정 결과가 나오면 갱신할 칸**: §3의 미검증 줄과 §6.1의 11 §5-6(동시 진행 중인 「녹화 전 미검증 LLM 줄 구조 검토」 회차), §8의 녹화 결과.

## 0. 원본 흐름 지도 점검 (12-15, 가지 claude/v2-flowmap-loop · 2바퀴)

- **지도**: [`docs/flow_map/`](docs/flow_map/README.md) 296줄(헤더 14 · bootstrap·스키마 62 · 등록 96 · 인입 표 55 · 산문·PPT 69). 줄마다 원본 코드 근거(파일:줄), 조건, 판단 자리, 사람이 지정할 수 있는 것, 화면 판정, 시험, 닿음.
- **시험이 닿은 줄 265/296**(1바퀴 250): 화면=CLI 대조 231(`path_compare --trace`, 35 시나리오) · 원본=v2 CLI 대조 34(`branch_compare`, 25 시나리오). 둘 다 「같음」(통로로 바뀐 줄 5개 제외).
- **못 닿은 31줄**: 사유를 줄마다 [`flow_map/why_unreached.json`](docs/flow_map/why_unreached.json)과 지도 reached 칸에 적었다 — 비대화형 갈래 7 · 실호출 답 필요 7 · 예외 경계 5 · 표본 스키마에 없는 선언 조합 4 · 등록 상태 조합 4 · 코드 읽기로 확인(부정 사실 · 상수 · v2 서버 코드) 3 · 지점 재확인 1.
- **2바퀴에 화면에 넣은 것**: 정보층 패널 · 이어 칠 조작 · **내 파일 흐름**(파일 올리기 → 형식 이름·층 고르기 → generate · 지시 · 확정 · 인입 끝까지, `ui_any_check` 통과) · **실호출 스위치**(`system_server.py --live <llm.json>`, 기본 꺼짐, 화면 위에 mock/탐침/실호출 늘 표시). 스위치는 이 환경에서 가짜 주소로만 확인했다(`live_switch_check`).
- **mock 한계(원본 D-10)**: mock은 새 형식의 초안을 만들지 못한다(fixture에 있는 형식만). 사내 새 양식은 실호출 스위치가 있어야 끝까지 돈다. 허브 전달 목록 B17.
- **원본 변경 관리**: [`docs/SYNC.md`](docs/SYNC.md) + `tools/sync_ledger.py`. 12-16 기준을 e37fedc → **05b65d8**로 다시 얹음(재반영 커밋 e691d81, io · 화면=CLI · 흐름 지도 확인은 SYNC ④). 원본은 그 뒤 d65d32c7(B253 · B254, 컬럼 대응표 · 변형 코드 생성 0)까지 나아갔다 — 반영 안 함(당시 기준 유지). 허브 전달 목록 [`docs/sync/hub_list.md`](docs/sync/hub_list.md).
- **화면 판정**: 같음 164(1바퀴 136 — 2바퀴 화면 조작으로 「없음」 28줄이 같음으로) · 같음 · 지정 일부 없음 79 · 없음 37 · 해당 없음(비대화형) 9 · 미확인 7 · **다름 0**. 원본 결함 · 구조도/명세와 어긋남은 지도 줄의 defect · structure_doc · spec 칸과 Drive 보고 18에 모았다(원본 수정 없음).

## 1. 한 줄 요약

- **코드가 실제로 도는 범위**: 원본 CLI의 `bootstrap` · `register`(generate · review `--instruct` · confirm · lenses) · `ingest-file --step` · `skeleton-confirm`을 화면 서버가 자식 프로세스로 부른다. `ingest`는 `ingest-file`로 덮인다.
- **LLM 없이 도는가**: 화면은 기본이 mock(`USE_MOCK=1`, 서버가 강제)이라 LLM 없이 끝까지 돈다. mock 답은 「미리 넣은 정답」 · 「고정 로직」이며, 이것이 실호출과 같은지는 §3 판정으로만 말할 수 있다.
- **실LLM으로 화면 실행**: 스위치는 생겼으나(`--live <llm.json>`, 기본 꺼짐) 실제 호출은 아직 0이다. `--probe`는 실호출 **경로**를 타지만 응답은 가짜 응답기(전송 0)다. 사내 PC에서 켜는 법은 `docs/20` §6.5.

## 2. 회차와 병합 이력

| PR | 가지(삭제됨) | 내용 | 병합 |
|---|---|---|---|
| #1 | v2-setup | 원본 c30abd7 사본(705739f) + S1 판단 통로 `--io json` · io_compare | 12-12 |
| #2 | demo-gate | 첫 데모 | 12-12 |
| #6 | v2-prep-sites | 화면화(#3 · #4 · #5를 묶어 병합) | 12-12 |
| #7 | workbench-mock-sian | 03 시안 재현 | 12-12 |
| #8 | workbench-schema-link | 등록 격자 ↔ 스키마 필드 연결 | 12-12 |
| #9 | llm-compare | LLM 지점 대조표(21줄 · 33자리) | 12-13 |
| #10 | llm-structure | 실호출 전 구조 검토(21줄 합격표) | 12-13 |
| #12 | llm-probe | 화면 서버 실호출 탐침(#11을 다시 묶어 병합) | 12-13 |

남은 원격 가지는 `main` 하나다. 이 커밋에서 CI 네 검사(guard · llm_points · path_compare · llm_replay)는 모두 통과했다.

## 3. LLM 줄 21 판정 (보고 11 §2 · 보고 12 §1 기준)

| 판정 | 줄 | 수 | 근거 |
|---|---|---|---|
| 합격 — 실호출 1~2건 허용 | R1 interview · R2 generate · R4 coord_tag · R5 sheet_role · I2 deck · I3 outline · I8 extract · I9 judge · I11 gate_judge | 9 | 조립 · 받는 쪽 틀린 형식 4종 · 녹화 키 · 재생 PASS(보고 11), 화면 = CLI 요청 동치(보고 12, 탐침 시나리오 7) |
| R2에 포함 | R3 told(지시 해석, 자체 호출 없음) | 1 | R2 답의 told 칸. 단 `told.json` 덮어씀은 원본 안건(§5) |
| 불합격 — 원본 결함 | I1 structure · I6 image_summary | 2 | 받는 쪽 형식 검사 없음. 요청은 화면 = CLI로 같음(보고 12) |
| 미검증 — 환경 | I4 reading · I5 interpret | 2 | 쪽 캡처에 PyMuPDF 필요, 이 환경에 없음(설치는 사용자 허락 필요) |
| 미검증 — 시나리오 미도달 | I7 struct_map · I12 gate_say · I13 reinforce · O1 alias_review | 4 | io 20 시나리오가 닿지 않음 |
| 미검증 — 나쁜 답 미시험 | I10 embed | 1 | 조립 · 녹화는 됨 |
| 범위 밖 | O2 link · O3 answer | 2 | 질의 단계(사용자 범위 bootstrap · register · ingest 밖) |

합 21. 메모 등에서 쓰던 「미검증 8」은 위의 미검증 7에 R3를 더한 셈이다. R3는 독립 호출이 없어 R2와 함께 판정한다.

## 4. 판단 자리 33 — 화면 도달

`cli/_io.py SITES` 33(준비 1 · 등록 11 · 인입 19 · 정리 2). `llm_points.py --check`로 이 커밋에서 33 일치를 확인했다.
「io」는 `docs/llm_reach.json`(io 20 시나리오, mock 관측)에서 그 자리가 선 시나리오 수, 「화면 흐름」은 `backend/flows.py`의 흐름별 `sites`.

| 자리 | 화면 흐름 | io | 비고 |
|---|---|---|---|
| prep.skeleton_confirm | prep_confirm | 0 | 화면에서 서지만 시스템이 거부로 끝남(B255 가결정) |
| register.basic | reg_basic · reg_roles | 3 | |
| register.form | reg_form | 1 | |
| register.gate_more | reg_gate_more | 1 | |
| register.interview | reg_interview · reg_prior · reg_gate_more | 3 | |
| register.interview_prior | reg_prior | 1 | |
| register.rehearsal | reg_rehearsal | 1 | |
| register.sheet_roles | reg_roles | 2 | |
| register.coord_llm | — | 0 | 실호출 + 리허설 좌표 미스에서만 묻음. 미검증(보고 12) |
| register.header_range | — | 0 | mock 미도달 |
| register.orphans | — | 0 | fixture에 `unmappable` 없음 |
| register.variant | — | 0 | mock 미도달 |
| ingest.deck | deck · interpret | 2 | |
| ingest.doc_coord | coord | 1 | |
| ingest.gate_table | wb_ing · cp01 · pfmea | 3 | |
| ingest.go.extract | doc02 · deck | 3 | mix_step에서도 섬(아래) |
| ingest.go.judge_mid | cp01_mid | 1 | |
| ingest.go.judge_preview | wb_reg · wb_ing · cp01 | 3 | |
| ingest.go.lens_cap | toc_cap | 1 | |
| ingest.go.lens_preview | toc · toc_cap | 1 | |
| ingest.go.outline_nodes | mix_step | 0 | **탐침에서만 섬**(probe_mix_step) |
| ingest.go.process_group | wb_ing · cp01 | 2 | |
| ingest.go.step | 여러 흐름 | 8 | |
| ingest.go.write_result | 여러 흐름 | 7 | |
| ingest.human_gate | rfq · doc01 · doc02 · ppt · deck · toc | 4 | |
| ingest.interpret | interpret | 1 | |
| ingest.provisional | pfmea | 1 | |
| ingest.reading | — | 0 | 쪽 캡처 필요(PyMuPDF) |
| ingest.sheet_roles | mix · mix_step | 1 | |
| ingest.structure.sheet | mix_step | 0 | **탐침에서만 섬**(probe_mix_step) |
| ingest.structure.spread | — | 0 | 미도달 |
| ops.approve | — | 0 | 정리 단계(범위 밖) |
| ops.review | — | 1 | io에서는 섰으나 화면 흐름 없음(정리 단계, 범위 밖) |

### 「흐름 목록 25 · 측정 24」의 차이

한 자리가 빠진 것이 아니라 세는 대상이 다르다.

- 흐름 목록 25 = `flows.py` `sites`의 실제 자리(가짜 항목 `register.view(카드 없음)` 제외). 구성은 io 측정 23 − ops.review(흐름 없음) + prep.skeleton_confirm + 탐침 전용 2.
- 측정 24(보고 10) = io 측정 23 + prep.skeleton_confirm.
- 그래서 **흐름 목록에 있으나 mock에서 서지 않는 자리는 둘**이다: `ingest.structure.sheet` · `ingest.go.outline_nodes`. 둘 다 mix_step 흐름에 「실호출 경로에서만 묻는다」로 적혀 있고, `--probe`에서만 선다(보고 12). 이번 회차에서 mock 서버로 mix_step을 직접 돌려 rc 0 · 두 자리 미등장을 확인했다.
- 반대로 `ops.review`는 측정에는 있고 화면 흐름은 없다.
- mix_step 흐름의 `sites` 목록에는 `ingest.go.extract` · `ingest.human_gate`가 빠져 있으나 mock 실행에서 둘 다 선다(목록 표기 누락, 동작 문제 아님).

**전용 카드 없음**(범용 카드 「이 자리는 아직 자리 고유 재료가 없다」, 보고 11에서 11자리, 보고 12에서 structure.sheet · outline_nodes 카드 추가 → 9자리): ops.review · ingest.reading · structure.spread · register.coord_llm(범용 줄 카드로 그려짐) · register.header_range · register.orphans · register.variant · prep.skeleton_confirm · ops.approve. 이번 회차는 화면 코드를 다시 세지 않았고 보고 12의 기술을 따랐다.

## 5. 원본 코드 범위 밖 — 원본 회차 안건 (중복 제거)

v2에서 고치지 않는다(루트 core · parser 수정 금지). 원본 `playjae0/ontology_system` 회차로 넘길 목록이다. §6에서 「범위 밖」으로 분류한 항목의 본문이다.

| # | 안건 | 출처 |
|---|---|---|
| 1 | 실호출 모드에서 내장 doc_type 이름(cp 등) 등록 거부 → 실호출로 cp 등록 불가 | 11 §6-1 · 12 §3 |
| 2 | fixture pfmea 스키마의 `effect_detail`에 대응 열 없음 → 실호출 generate 관문 실패 | 11 §6-2 |
| 3 | `told.json`을 generate마다 덮어씀 → 지난 지시가 유지되려면 LLM이 다시 보고해야 함 | 11 §6-3 · 12 §3 |
| 4 | I1 structure 받는 쪽 검사 없음(키 없는 답을 「확정 0」으로 받음) | 11 §6-4 · 12 §3 |
| 5 | I6 image_summary 받는 쪽 형식 검사 없음 | 11 §6-5 · 12 §3 |
| 6 | 받는 쪽 실패가 원시 예외 문면(KeyError · JSONDecodeError)으로 나옴 | 11 §6-6 |
| 7 | mock interview 꼬리표가 「generate」 · fixture에 @sheet_tree · @reading · @link 힌트와 `unmappable` 없음 | 11 §6-7 |
| 8 | 힌트형 mock 6줄이 gateway를 거치지 않음 | 10 판단 3 · 11 §6-8 |
| 9 | `.pyc` 시각 겹침(가설) — 같은 초 재생성 때 옛 어댑터 판을 읽음 | 10 판단 4 · 11 §6-8 |
| 10 | 필드 이름에 빈칸이 있으면 mock 지시 해석(mock_told)이 못 읽음 | 09 C |
| 11 | 사람 지시로 정한 열 역할을 같은 명령 안의 자동 재생성이 덮음(mock에서 확인, 실LLM은 다를 수 있음) | 08 B |
| 12 | 「안 읽음(unmappable)」을 지시 글로 보낼 수 없음 — mock_told 역할 목록에 없고, 원본 설계상 변형 등록 자리의 몫 | 08 C · 09 D |

보고 12는 「원본 수정이 필요한 새 차이는 확인 범위에서 없음」으로 끝났다.

## 6. 사용자 판단 보류 목록 — 원문 대조

원문(Drive 07 · 08 · 09 · 10 보고, 레포 `docs/`의 11 · 12 보고)의 판단 목록을 빠짐없이 옮겼다. 보고 12에는 사용자 판단 목록이 없다(범위 밖 새 차이 없음). 보고마다 같은 일을 다시 올린 경우는 한 줄로 묶고 출처를 모두 적었다.

분류:
- **안 · 끝남**: 원본 코드 범위 안이고 이미 처리됨
- **안 · v2 할 일**: 범위 안이고 v2에서 판단 없이 처리할 수 있음
- **안 · 녹화/회사 PC**: 범위 안이지만 실호출 녹화나 쪽 캡처 환경이 있어야 확인됨
- **안 · 현행 유지**: 범위 안이고 보고가 현행 유지를 권했으며 반대 의견이 없으면 닫음
- **밖**: 원본 코드나 계약을 바꿔야 함 → 사용자가 정할 것
- **참고**: 결정이 아닌 기록

### 6.1 전체 대조표

| 출처 | 판단 | 분류 | 상태 · 근거 |
|---|---|---|---|
| 07 ① · 09 H | 골격 확정: 화면에서 흐름 뷰를 보고 「맞다」를 누른 것을 사람이 뷰를 본 것으로 칠지(B255, json 통로가 확정 거부) | **밖** | 열림. 계약 변경이라 원본 명세 회차가 먼저(07 추천: 친다) |
| 07 ② · 10-2 | mock이 못 닿는 인입 4자리(structure.sheet · structure.spread · reading · outline_nodes) | 안 · v2 할 일 + 녹화/회사 PC | 일부 끝남. structure.sheet · outline_nodes는 탐침에서 서고 전용 카드 있음(12). structure.spread는 시나리오 · 카드 없음(v2 할 일). reading은 쪽 캡처 필요(회사 PC) |
| 07 ③ · 10-2 | mock이 못 닿는 등록 4자리(variant · header_range · orphans · coord_llm) | 안 · v2 할 일 | 열림. 넷 모두 io 0. coord_llm은 실호출 + 리허설 좌표 미스에서만 섬(12, 미검증). orphans는 §5-7(fixture에 `unmappable` 없음)과 엮임 |
| 07 ④ | 헤더 범위 · 열 역할을 원본 격자에서 직접 클릭 | 안 · 끝남 | 08에서 구현(행 번호 · 열 머리 클릭), 09에서 열 ↔ 스키마 필드 연결로 확장 |
| 07 ⑤ · 09 H | §9-6 frame_format 결과 계약을 열지 | **밖** | 열림. 다만 08에서 셀 ↔ 노드 · 그래프를 계약 없이 읽기 전용 보기로 구현해, 이 계약이 화면의 전제라는 07의 근거는 사라졌다 |
| 07 ⑥ | provisional 둘째 물음(provisional_ask.py 68행)은 어떤 표본으로도 닿지 않음 | 안 · 현행 유지 | 07 추천: 그대로 둔다(첫 물음 카드가 덮음) |
| 07 ⑦ · 09 G · 09 H | 판 · hub · B번호 / Playwright 브라우저 내려받기 막힘(스크린숏 없음) | **밖**(판 · 번호) · 안 · 녹화/회사 PC(Playwright) | 열림. 판 · 번호는 사용자 위임으로 계속(07 추천). 화면 확인은 사용자 PC 브라우저로 대신 |
| 08 A | mock 등록 초안이 관문 G13 · G14에서 늘 FAIL → 「등록 확정 → 인입」을 mock으로 못 이음 | 안 · 끝남(우회) → 09 A로 이어짐 | 09에서 임시 세계에 참조 어댑터를 재생성 답으로 심어 이음(MOCK_REGEN) |
| 08 B | 열 역할 지시를 같은 명령 안의 자동 재생성이 되돌림 | **밖** | 열림. §5-11. 실LLM에서도 그런지는 녹화로 확인 |
| 08 C · 09 D | 「안 읽음(unmappable)」을 지시로 못 보냄 · O열은 「미정」으로 남음 | **밖** | 열림. §5-12. 화면은 메뉴를 꺼 두고 이유를 보임 |
| 08 D | 문서 좌표 트리 클릭이 coord 흐름(노칭_CP01)에서만 보임 | 안 · v2 할 일 | 진행 중 — 화면 카드 회차(별도 스레드) 담당. 작업대 인입 문서를 노칭_CP01로 바꾸면 한 흐름 안에서 보임(08 제안). 시안 요소 4 「부분」의 원인 |
| 08 E | 07 판단 처리 현황 | 참고 | 위 07 줄에 반영 |
| 09 A · 08 A | 「재생성 PASS」는 미리 넣은 정답(MOCK_REGEN) | 안 · 녹화/회사 PC | 열림. 녹화 재생으로 바꿀 예정(11 §5-4) |
| 09 B | 새 필드 · 다른 형식 필드를 열에 붙이려면 LLM 재생성 필요 | 안 · 녹화/회사 PC | 열림. 메뉴에 보이되 꺼 둠 |
| 09 C | 빈칸 있는 필드 이름을 mock_told가 못 읽음 | **밖** | 열림. §5-10 |
| 09 E | IPQC01에는 골격 칸 처분 카드가 없어 처분 예시는 CP01(wb_ing)로 둠 | 안 · 현행 유지 | 09 추천 구성 |
| 09 F | IPQC01 흐름 층을 quality → process로 바꿈(`ipqc.json`의 layer가 process) | 안 · 현행 유지 | 스키마를 따른 것. 품질층에 두려면 스키마 결정이 먼저 |
| 10-1 | 녹화-재생 다음 회차 · 사내 LLM 호출 허용 범위 | 자원 결정(사용자) | 진행 중. 합격 9줄 최대 18건. 장소는 회사 PC 유력, 확정 전(§8) |
| 10-3 | 힌트형 mock이 gateway 우회 | **밖** | §5-8 |
| 10-4 | `.pyc` 시각 겹침 | **밖** | §5-9 |
| 10-5 | ✔/✗ 문장 단위 | 안 · 녹화/회사 PC | 판정 방식은 유지, 실LLM이 한 문장을 여러 키로 읽을 때 표시는 녹화 뒤 재검토 |
| 10-6 | 지시 칸 편집 규칙(사람 글을 지우지 않음) | 참고 | |
| 10-7 | 경계 위반 1건 수정 | 참고 | 10에서 끝남 |
| 10-8 | 새 CI 첫 실행 | 참고 | 이후 계속 통과(main a364bfb 네 검사 통과) |
| 11 §6-1 ~ 8 | 원본 회차 안건 8건 | **밖** | §5-1 ~ 9 |

보고 11 §5 「v2 안에서 바로 할 것」(범위 안, 판단 불필요) 7건의 상태:

| # | 할 일 | 상태 |
|---|---|---|
| 1 | 서버 실호출 탐침 모드 · path_compare 요청 대조 | 끝남(12) |
| 2 | 전용 카드 없는 판단 자리 11개 카드 | 2개 끝남(12: structure.sheet · outline_nodes), 9개 남음(§4) |
| 3 | llm_tap: generate 「보낸 것」을 실호출 꼴로 · interpret `hint_answer` 감싸기 | 열림(main 코드 대조) — 실호출은 system(조립 지시문) + user(입력 패키지 JSON 원문) 두 메시지를 보내는데(`cli/register/draft.py` 385~398행), `platform/backend/llm_tap.py`의 generate 기록은 조립 지시문만 「보낸 것」에 담는다. 쪽 해석은 `core.build.interpret._mock`만 감싸고, 파일 단위 답을 내는 `hint_answer`(interpret.py 268행)는 감싸지 않는다. 탐침 모드의 요청 기록(`live/step<N>/requests.jsonl`)은 두 메시지를 모두 담으므로, 이 차이는 mock 화면의 상세 보기에만 해당한다 |
| 4 | 「재생성 PASS」를 녹화 재생으로 | 열림(녹화 뒤) |
| 5 | 실호출 모드 CP01 흐름은 등록 먼저 · 사전 점검 멈춤을 화면에 | 일부 — 탐침 세계가 `cp_live`를 자동 등록(12). 화면 자리 · 멈춤 표시는 없음 |
| 6 | 미도달 줄 시나리오(struct_map · gate_say · reinforce · alias_review) · badsweep에 embed | 열림 — main의 시나리오에 없음. 동시 진행 중인 미검증 줄 검토 회차의 대상 |
| 7 | 대장(10) 「보내는 것」 칸 갱신 · 답 책 훅 보강 | 열림(main 코드 대조) — `docs/10_LLM지점_대조표.md` I8 extract의 「보내는 것」은 여전히 「조각 글 + 층 힌트」로, 11이 확인한 실제 조립(후보 8종 · 조각 · 층 힌트 · 판독 절 · payload)보다 좁다. 답 책은 `live_books/mock_equiv.json`(generate · judge · extract)과 `ipqc.json`(generate · judge)뿐이고 interview · structure · outline · image_summary 항목이 없다 |

### 6.2 사용자가 정할 것 — 범위 밖만

1. **골격 확정 「맞다」 인정(B255)** — 원본 명세에서 json 통로 확정 조건 ③을 화면 확인까지 넓힐지. 넓히면 원본 회차가 먼저 바꾸고 v2가 옮긴다.
2. **§9-6 frame_format 결과 계약** — 화면에는 이미 필요 없음이 확인되었으므로, 원본 쪽 다른 쓸모가 없다면 닫는 것이 맞다고 본다.
3. **판 · hub · B번호** — 지금처럼 사용자 위임으로 계속할지.
4. **원본 회차 안건 12건(§5)을 원본 회차로 넘길지와 순서** — 실호출 녹화와 직접 엮이는 것은 §5-1(cp 등록 거부: 실호출 CP 흐름을 막음) · §5-3과 §5-11(지시가 재생성에서 유지되는가: 등록의 본질인 열 ↔ 필드 연결과 직결) · §5-4 · §5-5(받는 쪽 검사)다. 이 다섯을 먼저 두는 것을 권한다. 나머지(§5-2 · 6 · 7 · 8 · 9 · 10 · 12)는 mock · fixture · 문면 정리다.

범위 안이지만 사용자 자원이 필요한 결정: 녹화 장소 · 호출 수(10-1, §8), PyMuPDF 설치(회사 PC 쪽 캡처 확인).

## 7. 03 시안 대비

보고 08 기준 시안 요소 8개 중 6개 완료, 2개 부분(열 역할 메뉴 · 문서 좌표 나무 클릭). 이후 09(스키마 연결)가 등록 격자의 열 ↔ 필드 연결을 더했다. 08 이후 시안 요소별 재측정은 하지 않았다.

## 8. 녹화(실호출) 준비

- 녹화 대상: §3 합격 9줄. 최대 18건(`llm_live.py run ... --answer record --record-only`, 보고 11). 원본 결함 2줄 · 미검증 줄은 녹화하지 않는다.
- 장소: 미정. 사내 LLM API(무료)를 쓰는 회사 PC가 유력(사용자 12-13).
- 회사 PC에서 함께 풀 것: I4 · I5(쪽 캡처, PyMuPDF · LibreOffice).
- 녹화 뒤: `live_tapes/`의 합성 테이프를 실녹화로 바꾸고, `--probe --tape`로 화면 재생 확인.

## 9. 검증 도구 — 남길 것 · 지울 후보

녹화가 끝날 때까지 **아무것도 지우지 않는다**. 아래는 표시만이다. 의존 관계는 `system_server.py`의 `--probe` 경로와 `.github/workflows/`를 읽어 확인했다.

| 도구 | 줄 | 분류 | 이유 |
|---|---|---|---|
| `tools/system_guard.py` | 32 | 중심 · CI 유지 | core · parser = 705739f 지킴(system_guard.yml) |
| `tools/path_compare.py` + `path_scenarios/` | 442 | 중심 · CI 유지 | 화면 = CLI 동치(platform_checks.yml) |
| `tools/llm_points.py` + `docs/llm_points.json` | 229 | 중심 · CI 유지 | 지점 · 태그 · 자리 수 고정 |
| `tools/llm_live.py` | 972 | 중심 · 실행 장치 | 녹화 · 재생 · replaycheck(CI), `--probe`의 sitecustomize가 import |
| `tools/live_site/sitecustomize.py` | — | 중심 · 실행 장치 | `--probe`가 gateway._post를 가짜 응답기로 바꾸는 자리 |
| `tools/live_books/` · `tools/live_answers.py` | 213 | 중심 · 실행 장치 | `--probe` 기본 답 책, `$py` 답 |
| `tools/live_tapes/` | 760K | CI 유지 · 실녹화 후 교체 | 지금은 답 책으로 만든 합성 테이프 |
| `tools/llm_reach.py` + `docs/llm_reach.json` | 122 | 실호출 확인 후 삭제 후보 | mock 도달 측정용, CI 없음. 이 STATUS §4가 결과를 옮김 |
| `tools/live_report.py` | 140 | 실호출 확인 후 삭제 후보 | 전송 · 키 조사용 |
| `tools/ui_llm_check.cjs` | 98 | 실호출 확인 후 삭제 후보 | jsdom 대역(설치 필요), 스크린숏 대체 |
| `tools/live_scenarios/live_reg_ipqc.json` | — | 실호출 확인 후 판단 | llm_live run 시나리오. 녹화에 쓰이면 남김 |

## 10. 실행

```
python platform/backend/system_server.py --open          # mock 화면(기본 흐름 wb_reg), http://127.0.0.1:8765
#   첫 화면 「견본 하나씩 넣어 보기」 — 레포 안 견본 12개(platform/backend/samples.py)를 골라 한 세계 · 한 그래프에 차례로 넣는다(흐름 wb_lib)
python platform/backend/system_server.py --probe         # 원본 실호출 경로 · 가짜 응답기(전송 0)
python platform/tools/precheck.py                        # 사전 점검(설치 직후 · 결과 txt 하나)
python platform/tools/system_guard.py                    # 사본 지킴(git 없으면 해시 대조)
python platform/tools/llm_points.py --check              # 지점 수 대조
python platform/tools/path_compare.py                    # 화면 = CLI
python platform/tools/llm_live.py replaycheck            # 테이프 재생
python tools/io_compare.py --base 705739f                # v2 = 원본(git 필요)
```

필요한 것: Python 3.10~3.14(3.11 권장), `platform/requirements-lock.txt`. 설치 · 인터넷 없는 설치 · API 설정 · 녹화 순서는 [`docs/20_반입_실행_안내.md`](docs/20_반입_실행_안내.md).
