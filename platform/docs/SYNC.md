# 원본 재반영 관리 (SYNC)

v2 루트는 원본 `playjae0/ontology_system`의 한 커밋을 사본으로 따른다. 원본은 계속 바뀌므로, **기준 이후 원본에서 바뀐 것**과 **v2가 원본 위에 얹은 것**을 이 문서 하나로 관리한다.
방침(12-15 사용자): 코드는 당시 기준으로 두고, 원본이 다 업데이트된 뒤 한 번에 다시 반영한다. 그때까지 원본 변경은 아래 ②에 쌓아 두기만 한다.

| 칸 | 무엇 | 누가 · 어떻게 채우나 |
|---|---|---|
| ① 기준 | v2가 따르는 원본 커밋, 마지막으로 확인한 원본 커밋 | `sync_ledger.py`가 자동 |
| ② 원본 변경 대장 | 원본 커밋 · B번호마다 바뀐 파일, 영향받는 흐름 지도 줄, v2 통로와 겹침, 흐름 같음/다름, 반영 상태 | `sync_ledger.py --compare`가 자동(흐름 판정은 `branch_compare`) |
| ③ v2가 얹은 변경 | 원본 기준과 다른 v2 루트 파일과 그 커밋 | `sync_ledger.py`가 자동 |
| ④ 재반영 기록 | 날짜, 얹은 원본 커밋, 원본=v2 · 화면=CLI 결과 | 재반영 회차가 손으로 한 줄 |
| ⑤ 허브 전달 목록 | 원본을 고쳐야 맞는 결함 · 의도 확인 질문 | [`sync/hub_list.md`](sync/hub_list.md) — 허브에 그대로 붙여 넣는 판 |

다시 채우기: `python3 platform/tools/sync_ledger.py --compare` (원본 HEAD까지) · 늦었는지만 보기: `--check` · 표만 다시 그리기: `--render`.
원본 레포는 읽기만 한다(git log · diff · archive).

## ① 기준

- **v2가 따르는 원본 커밋: 05b65d8** (원본 PR #216 「B252 지점별 모델」). 12-16 재반영 커밋 e691d81이 원본 e37fedc..05b65d8 변경분(B247 병렬 · B249 · B250/251 컬럼 대응표 · B252)을 얹었다 — core · parser · kit · run.py는 원본 05b65d8과 같다.
- S1 판단 통로(`--io json` · 묻는 자리 한 손 · io_compare)는 원본에 들어가 있다. v2가 다시 얹은 것은 S2(`cli/` 층의 재료 · 선택지)뿐이다. 이전 기준(e37fedc)의 대장은 `sync/ledger_e37fedc.json`.
- 흐름 지도(`docs/flow_map/`)의 코드 근거도 이 기준(= v2 루트) 줄 번호다.

## ② · ③ 대장 (자동)

<!-- ledger:start -->
기준 원본 커밋 **05b65d86** · 마지막으로 확인한 원본 커밋 **d65d32c7** (`python3 platform/tools/sync_ledger.py`로 다시 채운다)

### ② 원본 변경 대장

| 원본 커밋 | 날짜 | B번호 · hub | 내용 | 바뀐 파일 | 영향받는 지도 줄 | v2 통로와 겹침 | 흐름 | 반영 |
|---|---|---|---|---|---|---|---|---|
| 85db426c | 2026-12-16 | hub_253 | hub_253 반입 | `docs/안건/B253_요청문.md` +64/-0, `docs/안건/B254_요청문.md` +78/-0 | — | 없음 | 미확인 | 안 함 — 당시 기준 유지(12-15 사용자) |
| 9406d96c | 2026-12-16 | B253 | B253 대응표의 사람 말은 LLM이 읽는다 · 짝 없는 이번 컬럼 평가 | `cli/register/colmap.py` +113/-92, `core/llm/gateway.py` +1/-1, `core/llm/preflight.py` +1/-1, `docs/spec/6_파서와구축모드.md` +2/-2, `docs/spec/7_구현규격과검증.md` +1/-1, `docs/구조도/00_칸_대장.md` +1/-1 외 7 | — | 없음 | 미확인 | 안 함 — 당시 기준 유지(12-15 사용자) |
| a1bcd6a6 | 2026-12-16 | B253, B254 | B254 변형은 코드 생성 0 · 사람이 친 이름도 LLM이 읽는다 · 부르는 곳 0 일곱 · 흔들리는 시험 둘 | `CLAUDE.md` +1/-0, `DECISIONS.md` +2/-0, `PROGRESS.md` +56/-104, `cli/doc_coord.py` +11/-9, `cli/prompt.py` +0/-26, `cli/provisional_ask.py` +22/-6 외 51 | ING-D-03(함수), ING-P-17(함수), ING-P-18(함수), ING-P-19(함수), ING-P-20(함수), ING-T-19(함수), ING-T-55(줄), REG-DRF-01(줄), REG-DRF-02(줄), REG-DRF-03(함수), REG-FIN-01(함수), REG-FIN-02(함수), REG-FIN-03(함수), REG-FRM-01(함수), REG-GEN-03(함수), REG-GEN-10(줄), REG-GEN-11(함수), REG-GEN-12(함수), REG-GEN-15(함수), REG-GEN-20(함수), REG-HDR-01(함수), REG-HDR-12(함수), REG-HDR-13(함수), REG-IV-01(함수), REG-IV-02(함수), REG-IV-06(함수), REG-MG-01(함수), REG-MG-02(함수), REG-MG-03(함수), REG-MG-04(함수), REG-MG-05(함수), REG-MG-06(함수), REG-MG-07(함수), REG-MG-08(함수), REG-MG-09(함수), REG-MG-10(함수), REG-MG-11(함수), REG-MG-12(함수), REG-MG-13(함수), REG-MG-15(함수), REG-MG-17(함수), REG-MG-18(함수), REG-MG-21(함수), REG-PKG-01(줄), REG-REV-02(함수), REG-REV-03(함수), REG-REV-04(함수), REG-STS-01(함수), REG-STS-02(함수), REG-STS-03(함수), REG-STS-04(함수), SCH-04(함수), SCH-07(함수) | `CLAUDE.md`, `DECISIONS.md`, `cli/doc_coord.py`, `cli/provisional_ask.py`, `cli/register/draft.py`, `cli/register/gate.py`, `cli/register/generate.py`, `cli/register/variant.py`, `cli/register/view.py`, `docs/구조도/10_코드_지도.md`, `tools/io_compare.py` | 미확인 | 안 함 — 당시 기준 유지(12-15 사용자) |

「줄」 = 지도 근거 줄이 바뀜, 「함수」 = 근거를 품은 함수의 다른 줄이 바뀜.

### ③ v2가 얹은 변경 (v2 루트에서 기준 커밋과 다른 파일)

| v2 커밋 | 날짜 | 내용 | 파일 |
|---|---|---|---|
| e691d81b | 2026-12-16 | 원본 05b65d8 변경분 반영(e37fedc..05b65d8, 96파일) — core·parser·kit·run.py는 원본과 같음 | `CLAUDE.md`, `DECISIONS.md`, `cli/_screen.py`, `cli/register/draft.py`, `cli/register/gate.py`, `cli/register/generate.py`, `cli/register/interview.py`, `cli/register/variant.py` 외 3 |
| a150a31e | 2026-12-16 | 노코드 작업대: 산문·PPT 등록 화면, PPT 원본 그림, 정보층 영향, 공정 표기 없는 덱 접기 | `cli/show_grid.py` |
| d6879073 | 2026-12-15 | 대조 도구: Windows에서 같은 임시 폴더의 짧은·긴 이름과 역슬래시 겹침을 한 자리로 | `tools/io_compare.py` |
| e0637482 | 2026-12-15 | system_guard: Windows 콘솔(cp1252·cp949)에서 출력 인코딩으로 멈추지 않게 | `.github/workflows/platform_checks.yml` |
| 881f4410 | 2026-12-15 | 반입 준비: Windows·Linux 공통 설치 목록, 사전 점검, 반입·실행 안내 | `.github/workflows/platform_checks.yml` |
| d96c2c30 | 2026-12-12 | 작업대 실호출 탐침 모드 · 화면↔CLI 보내기 직전 요청 대조 | `.github/workflows/platform_checks.yml` |
| 90b9cc36 | 2026-12-12 | llm_live: 실호출 전 구조 검토 — 받는 쪽 badsweep · 녹화/재생 · 녹화 상한 · 마감보고 11 | `.github/workflows/platform_checks.yml` |
| 58700458 | 2026-12-12 | ci: path_compare 덱 시나리오용 python-pptx 설치 | `.github/workflows/platform_checks.yml` |
| 68c402fa | 2026-12-12 | platform: LLM 지점 관측(tap) · 지점 목록 · mock 도달 · 화면↔CLI 단계별 동치 검사 + CI | `.github/workflows/platform_checks.yml` |
| e39a930d | 2026-12-12 | S2 준비 — 골격 확정 need 재료 · 선택지(json 거부 그대로) · 화면 흐름 prep_confirm · 문서 없는 흐름의 원본 보기  | `DECISIONS.md`, `cli/skeleton.py`, `docs/구조도/10_코드_지도.md` |
| 993a7bfa | 2026-12-12 | S2 등록 — 등록 판단 자리 재료 · 선택지(문답 질문 · 교정 · 확정 요약 · 예/아니오 다섯 · 형태 · 변형 · 헤더 범위 · 안 읽은 | `DECISIONS.md`, `cli/interview.py`, `cli/need_material.py`, `cli/register/draft.py`, `cli/register/gate.py`, `cli/register/generate.py`, `cli/register/interview.py`, `cli/register/variant.py` 외 9 |
| 9e245070 | 2026-12-12 | S2 인입 — 장부(D-333 · PROGRESS) · platform/README 실행 · 흐름 · 클릭 차례 | `DECISIONS.md` |
| cf999ee0 | 2026-12-12 | 코드 지도 다시 만듦(생성기 · S2 인입 모듈) | `docs/구조도/10_코드_지도.md` |
| feae8565 | 2026-12-12 | S2 인입 — show grid 머리말 칸 번호 · 형식 이름표는 확장자(봉투 format 읽기 0) · io_compare 낱말 | `cli/show_grid.py`, `tools/io_compare.py` |
| 9116c9d8 | 2026-12-12 | tools/io_compare: 시나리오 pre(레포 파일 사본 · 시험 덱 · 손잡이 · {GEN}) · 인입 자리 시나리오 8개(pick) | `tools/io_compare.py`, `tools/io_scenarios/ingest_coord.json`, `tools/io_scenarios/ingest_deck.json`, `tools/io_scenarios/ingest_extract_human.json`, `tools/io_scenarios/ingest_interpret.json`, `tools/io_scenarios/ingest_judge_mid.json`, `tools/io_scenarios/ingest_lens_cap.json`, `tools/io_scenarios/ingest_provisional.json` 외 1 |
| d2ca81c8 | 2026-12-12 | S2 인입 — 모든 묻는 자리에 갈래 선택지 · 화면 줄(block) · 자리별 재료(단계 · 사람 후보 · 문서 좌표 · 시트 역할 · 덱 · | `cli/_io.py`, `cli/_screen.py`, `cli/also_screen.py`, `cli/doc_coord.py`, `cli/human_gate.py`, `cli/ingest_screen.py`, `cli/need_material.py`, `cli/provisional_ask.py` 외 3 |
| 79ef9c3b | 2026-12-12 | platform 첫 데모 — 원본 격자 + 골격 칸 처분을 클릭으로 (표준 라이브러리 서버) | `SYSTEM_BASE.md` |
| 56bdfae2 | 2026-12-12 | S2 첫 자리 — 인입 골격 칸 처분의 재료·선택지를 need에 싣고 pick 답을 받는다 · show grid | `cli/_io.py`, `cli/gate_table.py`, `cli/show.py`, `cli/show_grid.py`, `docs/구조도/10_코드_지도.md`, `tools/io_compare.py`, `tools/io_scenarios/ingest_gate_pick.json` |
| ae7c0d9b | 2026-12-12 | v2 구조 — 시스템 사본 기준(SYSTEM_BASE.md) · platform/ 자리 · core·parser 지킴 검사 | `.github/workflows/system_guard.yml`, `CLAUDE.md`, `SYSTEM_BASE.md` |
| 3d90d334 | 2026-12-12 | B255 작업대 S1 — 판단 통로 --io json · 묻는 자리 한 손 · raw put · io_compare | `DECISIONS.md`, `cli/_io.py`, `cli/_screen.py`, `cli/also_screen.py`, `cli/doc_coord.py`, `cli/gate_table.py`, `cli/human_gate.py`, `cli/ingest_screen.py` 외 13 |
| 705739fe | 2026-12-12 | system: ontology_system c30abd7 사본 (수정 없음) | `CLAUDE.md`, `DECISIONS.md`, `cli/_screen.py`, `cli/also_screen.py`, `cli/doc_coord.py`, `cli/gate_table.py`, `cli/human_gate.py`, `cli/ingest_screen.py` 외 13 |

다른 파일 45개(추가 22) · 지운 파일 0개. 전체 목록은 `platform/docs/sync/ledger.json`.
<!-- ledger:end -->

## ④ 재반영 기록

| 날짜 | 얹은 원본 커밋 | 다시 얹은 v2 변경 | 원본=v2 (`branch_compare`) | 화면=CLI (`path_compare`) | io (`tools/io_compare.py`) | 비고 |
|---|---|---|---|---|---|---|
| 12-12 | c30abd7 → e37fedc | S1(3d90d33) | — | — | 같음 | 첫 사본. S1은 원본 PR #210과 트리 동일 |
| 12-16 | e37fedc → 05b65d8 (86774f0 · 9a0f987 B248 · B249 · B250/251 · B252 외, 원본 커밋 7) | S2(재료 · 선택지) 7파일 겹침을 글자 단위로 다시 얹음 · 컬럼 대응표 3자리에 재료 `colmap` · 선택지 | — | mock 22 같음 · 실호출 탐침 17 같음(병렬 1 · 4) | 20 시나리오 같음 + 변형 5 갈래 같음(일회 스크립트) | 흐름 지도 8줄 근거 다시 잡음(변형 충돌 거부 줄 REG-CNF-05는 원본에서 없어져 뺌) · system_guard 기준 05b65d8 · 「처리 중」 고착 고침 |

재반영 순서(정해진 때): ① 새 원본 커밋을 루트에 사본으로 얹기 → ② ③의 v2 커밋을 차례로 다시 얹기(core · parser 수정 없음) → ③ `system_guard` · `io_compare --base <새 커밋>` · `branch_compare --base <새 커밋>` · `path_compare` → ④ 흐름 지도 `flow_map check`로 근거 줄 다시 찾기 → ⑤ 이 표에 한 줄.

## ⑤ 허브 전달 목록

[`sync/hub_list.md`](sync/hub_list.md). 흐름 지도 줄의 defect 칸과 보고 18 §5에서, 원본을 고쳐야 맞는 것과 의도를 물어야 하는 것만 모았다. 원본 HEAD(대장의 「마지막 확인」 커밋) 줄 번호로 적는다.
