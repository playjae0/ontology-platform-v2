> **옛 기록이다(2026-12-29에 옮김).** 여기 나오는 옛 작업대(`system_server.py`, `web/wb`, `precards`, 비교와 녹화 도구)는 지웠다. 꺼내 보려면 `git show d842404f:<경로>`. 지금 상태는 `platform/STATUS.md`다.

# 11 mock 분기 목록 (v1 · 2026-12-12)

기준은 실호출 경로(`USE_MOCK=0`)다. 실호출은 모두 `core/llm/gateway._post`로 모인다(`chat` → `_post` · `ask` → `chat` · 임베딩 → `_post`).

## 0. 만든 방법

- 명령(2026-12-12, 레포 사본 그대로 · 실행 0):
  - `grep -rn "use_mock()" cli core` → 71줄. 그중 주석 · 머리말 · 정의 8줄(cli/_gate.py:9 · core/paths.py:262 · 279 · core/llm/check.py:41 · core/llm/gateway.py:5 · 101 · core/llm/preflight.py:67 · core/state/registry.py:67)을 빼면 **호출 63곳**(cli 25 · core 38).
  - `grep -rn "gateway.mock(\|gw.mock(" cli core` → 11줄. 모두 위 분기 안 또는 `ask(mock=)` 람다 안이다.
  - `grep -rn "\.ask(" cli core` → `gateway.ask(…, mock=…)` 4곳(core/matcher.py:652 · core/state/alias_review.py:222 · gate_say.py:79 · gate_judge.py:190). 분기 자체는 core/llm/gateway.py:768 한 곳이다.
  - 모드가 아니라 루트로 가르는 자리 `paths.is_mock_home()` 3곳(cli/_gate.py:74 · core/state/init.py:164 · 206)을 함께 적었다.
- 한 칸은 코드에서 읽은 사실만 적는다. 확인하지 못한 것은 「불명 — 까닭」으로 적는다.
- 차이 종류: [같은 계약] · [조립 건너뜀] · [자리 안 물음] · [기능 끔] · [mock 자산] · [상태 자리] · [기타].

## 1. cli · core 분기 — 줄별

| 위치 | 줄 | mock은 무엇을 하는가 | 실호출이면 무엇을 하는가 | 차이 | 사람이 먼저 놓을 것 |
|---|---|---|---|---|---|
| cli/interview.py:434 | R1 | 조립 후 답함 — 헤더 나열 · 규칙 질문 · 열 판정 규칙 · `mock_told`로 told · `checks`는 기억 있을 때만 | `1.3_interview` + 어휘 발췌 + 지난 문답 → chat(`INTERVIEW_SCHEMA` — required에 checks · match · told) | [기타] 답 꼴 일부(checks 조건부) | 없음 |
| cli/interview.py:303 | R1 | 조립 전에 답함 — 사람 답 하나를 결정 하나로 옮기는 규칙 | 같은 지시문 + 「마지막 턴」 요청 → chat(`DECISIONS_SCHEMA`) | [조립 건너뜀] | 없음 |
| cli/register/draft.py:46 | R2 | 조립 전에 답함 — fixture `fixtures/{adapters,schemas}/<형식>[_revN]` 경로 반환 · 없으면 (None, None) · 조립은 `ONTO_DUMP_PROMPT=1`일 때만 | `_draft_live` — `1.4_generate` 렌더(재생성 지시 치환) + 패키지 JSON → 어댑터 · 스키마를 `review/<형식>/`에 씀 · `unmappable` 병합(410–422) · `told.json` 덮어씀(424) · role_counts 등 상태 저장 | [mock 자산] [상태 자리] | 없음 — 입력 패키지는 시스템이 씀 |
| cli/register/ledger.py:163 (모드 분기 아님) | R2 | fixture 스키마에 `unmappable` 키 없음 → 구판 갈래(헤더 차집합 전부 undecided) | 답의 `unmappable`이 병합된 새 판 갈래(빈 배열이면 차집합 열이 orphan — platform/tools/live_answers.py:70–73) | [mock 자산] | 없음 |
| cli/register/recheck.py:71 | R2 | 다음 줄 안내에 `--allow-mock` 붙임 | 붙이지 않음 | [기타] 문면 | 없음 |
| cli/register/variant.py:273 | R3 | 읽을 때마다 지금 사람 글에서 `mock_told`(정규식)로 해석 | 마지막 generate 답이 쓴 `review/<형식>/told.json`을 읽음(없으면 []) | [상태 자리] 시점 다름 | 없음 |
| core/llm/points.py:92 | R4 | 꺼짐 — None → 파서 `tag()` 닫힌 목록 정확 일치 | `pick_coord` → `matcher.decide`(3.4_judge · 애매면 문장 붙여 2차) · 인입 파싱에 주입(cli/parse.py:58) · 상한 coord_cap | [기능 끔] | 없음 |
| cli/register/view.py:273 | R4 | 묻지 않고 False | `register.coord_llm` need(276) — 켜면 표기 종수만큼 호출 | [자리 안 물음] | 없음 |
| core/matcher.py:550 | R4 · 닫힌 분류 | None(부르지 않음) | judge 1회 + `second` + 애매면 보류 큐 후보 이름(HELD_TOP 5) | [기능 끔] | 없음 |
| core/llm/points.py:129 | R5 | 꺼짐 — None | `judge_sheet` — `3.8_sheet_role`(시트 이름 + 표본 줄) | [기능 끔] | 없음 |
| cli/sheet_gate.py:289 | R5 | 묻지 않는 실행(dry-run 등)에서도 `judge(llm=True)` → llm = 로직 · by=mock | 물을 때만 부름 · 답이 로직과 어긋나면 제안 `ref`(sheet_gate.py:41) · 이유 기록 | [기타] mock 제안은 늘 로직 | 없음 |
| core/build/sheet_tree.py:219 | I1 | 힌트 `<doc>@sheet_tree.json`(레포 fixture에 없음 — 시험이 실행 중에 씀) · 없으면 None | `2.4_sheet_tree` + 시트 재료 · 힌트 · retry · before → chat(point=structure) · 사용량 `<doc>@그림자` | [mock 자산] [조립 건너뜀] | 없음 |
| core/build/sheet_tree.py:434 | I1 | source=hint | source=live | [기타] 꼬리표 | 없음 |
| core/build/deck.py:200 | I2 | 힌트 `<doc>@deck.json`(레포에 B233S만) · 없으면 None | `2.4_deck` 묶음마다 chat(앞 묶음 끝을 넘김) · 실패면 결함 기록 후 지금 방식 | [mock 자산] [조립 건너뜀] | 없음 |
| core/build/outline.py:357 (+238) | I3 | 힌트 `<doc>@outline.json` · 없으면 None → 체크포인트 안 씀 · 예고 호출 0 | `3.3_outline` + 층 힌트(structure) + 묻는 목록 + 목차 → chat · 체크포인트 씀 | [mock 자산] [조립 건너뜀] | 없음 |
| core/build/reading.py:179 | I4 | 힌트 `<doc>@reading.json`(레포 fixture에 없음) · 없으면 None(판독 없음) | `2.4_reading` + 읽기 지식 + 캡처 · 그림 → chat · 실패면 결함 기록 | [mock 자산] [조립 건너뜀] | 없음 |
| core/build/interpret.py:232 | I5 | 힌트 `<doc>@interpret.json` 쪽별 first · again · final · 파일 요약도 힌트 `file` · 없으면 None | `2.4_interpret` + 캡처 · 상세 그림 → chat · closer 있으면 같은 쪽 2차 · 파일 요약 chat | [mock 자산] [조립 건너뜀] | 없음 |
| core/llm/points.py:62 | I6 | 꺼짐 — None → 파서 고정 문자열 `MOCK_IMAGE_SUMMARY`(parser/tagger.py:731) · source=mock | `2.8_image_summary` + 그림 + 쪽 전체 → chat · 보존분 저장 · 재사용 · 400이면 NotConfigured | [기능 끔] [상태 자리] | 없음 |
| cli/parse.py:69 | I4 · I5 · I8 | capture=False — 쪽 캡처 안 붙임 | capture=True — 판독 · 해석 · 추출에 쪽 캡처 | [기능 끔] | 없음 |
| cli/parse.py:70 | 기반 | 주입 함수 None 검사 안 함 | 주입 함수가 하나라도 None이면 NotConfigured | [기타] | 없음 |
| core/llm/struct_map_pass.py:127 | I7 | 꺼짐 — None → 파서 번호 패턴 휴리스틱 | `2.4_struct_map` → 제목 행 · 급 지도 · 크기 예산 넘으면 unavailable | [기능 끔] | 없음 |
| core/build/extract.py:309 | I8 | 조립 전에 답함 — 문형 규칙 `_mock_candidates` | `3.3_extract` + 층 힌트 + 판독 절(3.3_extract_reading) + payload + 캡처 → chat | [조립 건너뜀] | 없음 |
| core/build/extract.py:363 | I8 | 호출 보존 재료 비움 | 호출 보존 열쇠(지시문 판 · 모델 · 온도 · 층 힌트 · 스키마 해시) → 같은 입력 답 재사용(extract_calls) | [상태 자리] | 없음 |
| core/build/extract.py:405 | I8 | 문형 규칙 허용 | NotImplementedError(우회 감시) | [기타] 가드 | 없음 |
| core/build/extract.py:444 | I8 | `extract_hints/<doc>.json` 읽음 → 청크 답 대체(482) | 읽지 않음 | [mock 자산] | 없음 |
| core/build/extract.py:468 | I8 | 청크마다 한 번 | 슬라이드 · 쪽을 묶어 한 호출(+캡처) 뒤 근거 청크로 나눔 | [기타] 호출 단위 | 없음 |
| core/build/extract.py:648 · 650 | I8 | 캡처 안 만듦 · 예고에 캡처 칸 없음 | `EU.capture` · 예고에 있음 · 없음 · 사유 | [기능 끔] | 없음 |
| core/matcher.py:434 | I9 | 고정 로직 — 문자열 유사도 · 별칭 정확 일치 · 문턱 | `judge`(3.4_judge) | [조립 건너뜀] | 없음 |
| core/matcher.py:474 | I9 | 1차 그대로(2차 없음) | uncertain + 문장 → 2차 judge(context) | [기능 끔] | 없음 |
| core/matcher.py:594 | I9 | None — 재생 불확실 행에 2차 없음 | 재생 불확실 행에 2차 1회 | [기능 끔] | 없음 |
| core/matcher.py:584 | I9 | nearest.by="mock 판정" | "LLM" | [기타] 꼬리표 | 없음 |
| core/matcher.py:652 ← core/build/link.py:152 | I9(쪽 연결) | 입력 JSON은 만들고 답은 힌트 `<doc>@link.json`(레포 fixture에 없음) · 없으면 판단 0 | `3.4_judge_page` + 쪽 · 요약 · 대상 → ask | [mock 자산] | 없음 |
| core/llm/embeddings.py:165 | I10 | sha256 정규화 벡터 | gateway `_post /embeddings` 또는 local 모델 | [같은 계약] list[float] | 없음 |
| core/llm/embeddings.py:102 | I10 | 묶음 없음 | local이면 묶음 encode | [기타] | 없음 |
| core/llm/embeddings.py:222 | I10 | 판 `mock-sha256-<DIM>` | 판 `<backend>:<model>` — 벡터 판 · 질의 캐시 무효 기준 | [상태 자리] | 없음 |
| core/llm/narrow.py:42 | I10 | auto → overlap(임베딩으로 좁히지 않음) | embed_model 있으면 embed로 좁힘 | [기능 끔] | 없음 |
| cli/vectors.py:43 | I10 | 사전 점검 건너뜀 | preflight(embed) 실패면 rc 1 | [기타] | 없음 |
| core/state/gate_judge.py:190 (→ gateway.py:768) | I11 | 입력 JSON은 만들고 답 책 `fixtures/gate_judge.json`(표기 · 표기@힌트) · 없으면 uncertain | `0.3_gate_judge` + 입력 JSON → chat | [mock 자산] [조립 건너뜀] | 없음 |
| core/state/gate_say.py:79 (→ gateway.py:768) | I12 | 입력 JSON은 만들고 답 책 `fixtures/gate_say.json`(사람 말 글자) · 없으면 UNKNOWN | `0.3_gate_say` + 입력 JSON → chat | [mock 자산] [조립 건너뜀] | 없음 |
| core/build/reinforce.py:253 | I13 | `SELECT` 주입 있으면 그 규칙(tools/four_way.py:252) · 없으면 호출 0 | `3.4_reinforce` + 층 힌트 → chat · 상한 reinforce_call_cap | [기능 끔] | 없음 |
| core/state/alias_review.py:222 · 224 | O1 | 답 책 `fixtures/alias_review.json` · 없으면 맞음(짝) · 애매 · 모델 이름 None | `0.3_alias_review` → ask · 판정 목록에 모델 이름 | [mock 자산] [조립 건너뜀] | 없음 |
| cli/ops.py:249 | O1 | 사전 점검 건너뜀 | preflight(chat) | [기타] | 없음 |
| core/query/query.py:74 · 86 | O2 | `hybrid.SELECT` 주입 · 없으면 빈 목록 · require 건너뜀 | require("link") · `4.1_link` + 후보 → chat picks | [기능 끔] | 없음 |
| cli/query.py:349 | O3 | 조립 전에 답함 — `render(res)` 정형 나열 · trace mode=mock | `4.4_answer` + 번호 붙인 사실 · 청크 → chat · used_facts · used_chunks | [조립 건너뜀] | 없음 |
| cli/query.py:572 | O3 | 화면 답 = 나열 | 나열 + LLM 답 | [기타] 문면 | 없음 |
| core/llm/gateway.py:768 | 공통(ask) | `mock` 인자가 있으면 지시문 로드 · chat 전에 `mock()` 반환 | `prompt(name)` + JSON → chat | [조립 건너뜀] | 없음 |
| core/llm/preflight.py:68 | 기반 | 채팅 · 임베딩 · 그림 단계 건너뜀(설정 · 공통 config · 쓰기만) | 왕복 점검 · 첫 실패에서 멈춤 · 지시문 파일 유무 | [기능 끔] | llm.json 키(url · model · embed_model) |
| core/paths.py:71 | 기반 | 루트 `state_mock`(또는 ONTO_MOCK_HOME) · ONTO_HOME 무시 | ONTO_HOME 또는 `./state` | [상태 자리] | ONTO_HOME과 llm.json(gateway.py:110 — 없으면 멈춤) |
| core/state/init.py:206 (is_mock_home) | 기반(init) | mock 루트에 레포 seed 층 심음 | 심지 않음 · 층 없으면 cli/_gate.py:74에서 멈춤 | [기타] | `layers/` 층 자산 |
| core/state/init.py:119 · 164 | 기반(init) | 클린 확인 없음 · ops_log 지움 | `--fresh --all`에 확인(`--yes`) | [기타] | 없음 |
| core/state/catalog.py:55(98) | 기반 | 공통 config 없으면 층 선언에서 초안 | CatalogError — bootstrap 필요 · 여러 층 카테고리의 home은 사람이 채움 | [기타] | 공통 config(home) |
| core/state/registry.py:108 | 기반(registry) | 내장 doc_type(cp · pfmea · ppt_process · ppt_quality — tests/fixtures/schemas) 포함 | 등록부만 | [mock 자산] | 등록된 문서 유형(register generate → confirm) |
| cli/scan.py:74 | 기반(scan) | ADAPTER_DIRS(fixture 어댑터 폴더)도 지문 스캔 | 등록 어댑터만 | [mock 자산] | 등록된 어댑터 |
| cli/_gate.py:90 | 기반 | 운영 명령은 `--allow-mock` 없으면 멈춤(rc 2) | 통과 | [기타] | 없음 |
| cli/_screen.py:461 | 기반 | 호출이 늘지 않으면 박자 줄 안 찍음 | 늘 찍음 | [기타] 문면 | 없음 |
| 표시 전용 12곳 | 기반 | 「mock」 문면 · 꼬리표 | 「실호출」 문면 · 꼬리표 | [기타] 동작 같음 | 없음 |

표시 전용 12곳: cli/show_near.py:49 · cli/doctor_view.py:172 · 234 · 237 · cli/_entry.py:280 · cli/viewer/data.py:29 · 30 · core/llm/check.py:44 · core/llm/gateway.py:166 · cli/register/confirm.py:163 · cli/register/rehearsal.py:235 · (cli/interview.py:433 `_sent_size`는 mock도 같은 크기 줄 — 분기 아님, 참고).

## 2. 플랫폼 쪽 mock 장치

| 위치 | 무엇을 하는가 | 실호출 경로에서 대신 필요한 것 |
|---|---|---|
| platform/backend/system_server.py:44–48 `mock_env` | USE_MOCK=1 강제 · ONTO_CONFIG=devnull · 설정 키 제거 · ONTO_FIXTURES · ONTO_MOCK_HOME을 임시 자리로 | USE_MOCK=0 · llm.json(게이트웨이 키) · ONTO_HOME |
| system_server.py:74 · 77 `World.fresh` | `tests/fixtures` 사본 → `work/fixtures` · `init --fresh --all` + `bootstrap` | fixture를 읽지 않음(내장 유형 · 힌트 · 답 책 무효) · 클린 확인 `--yes` · 층 자산 먼저 |
| platform/backend/flows.py:47 `MOCK_REGEN` + system_server.py:103–107 | `kit/참조어댑터/ipqc.py · json`을 fixture 사본에 `ipqc_rev1..30`으로 복사 → 재생성 답 | 재생성마다 generate 실호출 · 관문 PASS는 LLM 답에 달림 · told.json 덮어씀 |
| flows.py:18 · 22 · 26 · 30 · system_server.py:141–143 | 모든 명령 줄에 `--allow-mock` | 플래그 불필요(cli/_gate.py:90 — 떼기만 함) |
| flows.py:51–52 (CP01 흐름 설명) | 형식 cp는 내장이라 등록 없이 인입 | cp를 먼저 등록해야 함(registry.py:108) |
| platform/backend/llm_tap.py:94–115 | `gw.chat` · `ask` · `mock`을 감싸 기록 | chat 기록은 실호출 메시지 그대로 남음 · mock 줄 없음 |
| llm_tap.py:117–128 | `variant.mock_told`를 감싸 기록 | 실호출은 told.json을 읽음 — 이 감싸기는 안 불림 |
| llm_tap.py:133–158 | mock generate에서 `_render_template`로 system 지시문만 조립해 「보낸 것」으로 기록 · 받은 것 = fixture 파일 | 실호출은 system + user(패키지 JSON) 두 메시지 · 받은 것 = LLM 답 |
| llm_tap.py:163–172 | 힌트 함수 5개(deck · reading `hint_answer` · interpret · sheet_tree · outline `_mock`) 감싸기 | 실호출이면 불리지 않음 |
| llm_tap.py 밖 | interpret 파일 요약의 `hint_answer`(interpret.py:268) · 꺼짐 줄(파서 고정 문자열 · 휴리스틱 · 정확 일치 · SELECT)은 기록 없음 | 실호출은 해당 chat이 기록됨 |
| platform/backend/views.py:177–179 · 247 | 스키마 대체 자리로 `work/fixtures/fixtures/schemas` · 다른 유형 목록에 `work/fixtures/schemas`(내장) | 등록부(`registry/schemas`)만 |
| platform/tools/llm_live.py:258–270 `live_env` | USE_MOCK=0 · 가짜 주소 · `_post`만 가짜 응답기 · 실호출 전용 need는 첫 선택지로 답하고 표시 | 진짜 게이트웨이 |
| llm_live.py:376–380 | 실호출 루트에 레포 `layers/`를 복사(비교용) | 사람이 층 자산을 놓음(376–377 주석) |
| llm_live.py:273–284 · 350–352 · 396 | mock 쌍둥이 세계 · regen 사본은 mock 쌍둥이에만 · mock이면 `--allow-mock` 붙임 | — |
| platform/tools/live_answers.py:20–103 | 답 책 — 어댑터 · 스키마는 fixture 파일 · told는 `mock_told` · unmappable은 mock 구판과 같게 undecided · judge는 mock 유사도 · 2차엔 uncertain | 진짜 LLM 답(형식 · 내용 모두 다를 수 있음) |
| platform/tools/path_compare.py:134 · llm_reach.py:81 · tools/io_compare.py:265–271 | 두 길 모두 mock 세계(fixture 사본 · isolated_env) | 실호출 세계 대조는 llm_live.py만 |

## 3. mock이 조립 전에 답하는 줄

- R1 확정 요약(cli/interview.py:303) · R2(draft.py:46 — 조립은 ONTO_DUMP_PROMPT일 때만) · R3(variant.py:273)
- I1(sheet_tree.py:219) · I2(deck.py:200) · I3(outline.py:357) · I4(reading.py:179) · I5(interpret.py:232) · I8(extract.py:309) · I9(matcher.py:434 · 쪽 연결 652)
- I11 · I12 · O1(gateway.py:768 — 입력 JSON은 만들고 지시문 · chat 전) · O2(query.py:86) · O3(cli/query.py:349)
- 꺼짐 줄은 조립 자체가 없다: R4 · R5 · I6 · I7 · I13 · I9 2차(matcher.py:474 · 594)
- 조립 후 답하는 줄: R1 라운드(cli/interview.py:434) · I10(embeddings.py:165 — 같은 `fit` 뒤 해시)

## 4. 실호출에서만 나오는 판단 자리

- `register.coord_llm` — cli/register/view.py:276(mock은 273에서 False)
- `ingest.go.outline_nodes` — cli/extract_screen.py:113 · 예고의 호출 수가 0보다 클 때만(outline.py:361 — 실호출이고 물을 제목이 있을 때)
- 실호출에서 재료가 달라지는 자리: `register.sheet_roles` · `ingest.sheet_roles`(cli/sheet_screen.py:123) — 실호출은 LLM 제안이 로직과 어긋나면 기본 제안이 ref(sheet_gate.py:41), mock은 늘 로직
- 불명 — `ingest.reading`(reading_screen.py:90) · `ingest.structure.sheet` · `spread`(structure_screen.py:356 · 272)는 mock에서 힌트 파일이 있을 때만 재료가 서는데 레포 fixture에는 `@reading` · `@sheet_tree` 힌트가 없다. 구조 블록이 힌트 밖 규칙으로도 서는지는 확인하지 못했다.
- 사전 점검 멈춤(preflight.py:68 이하)과 운영 루트 클린 확인(init.py:119)은 실호출에서만 나오지만 need 자리 이름은 확인하지 못했다(불명).
