> **옛 기록이다(2026-12-29에 옮김).** 여기 나오는 옛 작업대(`system_server.py`, `web/wb`, `precards`, 비교와 녹화 도구)는 지웠다. 꺼내 보려면 `git show d842404f:<경로>`. 지금 상태는 `platform/STATUS.md`다.

# 10 LLM 지점 대조표 (v1 · 2026-12-12)

LLM에 무엇을 보내고 무엇을 받는지, mock에서는 무엇이 대신 답하는지, 화면 어디에 보이는지, 지금 무엇으로 검증하는지를 한 표로 맞춘다.
숫자는 모두 코드에서 직접 셌다. 다시 세는 명령과 근거 파일은 맨 아래에 있다.

## 0. 한눈에

| 항목 | 수 | 근거 |
|---|---|---|
| 공식 LLM 지점 (`gateway.POINTS`) | **12** | extract · judge · embed · image_summary · generate · link · struct_map · answer · coord_tag · sheet_role · outline · reinforce |
| 호출 태그 (지점 12 + 별칭 `CALL_TAGS` 9) | **21** | 별칭: interview→generate · column_map→generate(원본 05b65d8 B250) · structure·deck→outline · reading·interpret→image_summary · alias_review·gate_judge·gate_say→judge |
| 태그 없는 LLM 역할 | **1** | 등록 지시 해석(`told`) — 실호출은 generate 답의 `told.json`, mock은 `variant.mock_told` 규칙 |
| **표의 LLM 줄** | **22** | 호출 태그 21 + 지시 해석 1 |
| 지시문 파일 (`prompts/*.md`) | **21** | 모두 코드에서 쓰임 · 없는 파일 0 |
| 실호출 자리 | chat 16 · ask 5 · embed 0(B247 ⑤부터 판정 좁히기 벡터는 `core/query/vectors` 저장 벡터 — `embeddings.embed_many` 동시 N개) · 넘겨 부름 1 | `platform/docs/llm_points.json` |
| 판단 자리 (`cli/_io.py SITES`) | **33** | 준비 1 · 등록 11 · 인입 19 · 정리 2 |
| mock에서 실제로 도는 LLM 줄 | **11 / 21** | io 시나리오 20개를 LLM 관측으로 돌려 셈(`llm_reach.json`) · 작업대 동치 시나리오 4개도 이 11 안에서만 돎 |
| mock에서 한 번도 안 도는 LLM 줄 | **10 / 21** | gate_say · alias_review · embed · image_summary · coord_tag · sheet_role · struct_map · reinforce · link · answer |

**이전 보고와 다른 점.** 지난 대화에서 「LLM 지점 16」이라고 한 것은 `point=` 문자열만 센 수였다.
코드 기준으로는 호출 태그가 20개이고, 태그 없이 LLM 몫을 하는 지시 해석 1개가 더 있어 **21줄**이다.

### mock 상태 세 갈래

- **미리 넣은 정답**: 사람이나 외부 LLM이 미리 만들어 둔 파일이 답한다. generate(어댑터 스냅숏) · deck · outline · structure · reading · interpret(힌트 파일).
- **고정 로직**: 코드 규칙이 LLM 대신 답한다. interview · 지시 해석 · gate_judge · extract(문형 규칙) · judge(문자열 유사도) · embed(sha256 벡터) · gate_say · alias_review · answer.
- **꺼짐**: mock이면 부르지 않거나 `None`을 돌려 기능이 빠진다. image_summary · coord_tag · sheet_role · struct_map · reinforce · link.

### 화면에 보이는 자리 (이번 판)

이번 판부터 작업대 서버는 시스템 명령을 `platform/backend/llm_tap.py`로 감싸 돈다.
게이트웨이(`chat` · `ask` · `mock`), 지시 해석, 등록 생성, 힌트 답 함수에 들어간 것과 나온 것이 명령 줄마다 `llm/step<N>.jsonl`에 남는다.
화면은 이 기록을 「상세 보기 → LLM — 보낸 것 · 받은 것 · 반영」에 보인다.
이전 판까지는 21줄 모두 화면 자리가 **없었다**.

## 1. LLM 줄 22 — 단계 순서

열 설명:
- **보내는 것 / 받는 것**: 실호출 기준.
- **mock 상태**: 지금 mock이 어떻게 대신 답하는지.
- **지금 검증**: 시험이 이 줄을 실제로 지나가는지(관측 실측).
- **앞으로 검증**: 다음에 붙일 것.

### 1-1. 등록

| 줄 | 태그 → 지점 | 코드 위치 | 지시문 | 보내는 것 | 받는 것(형식) | mock 상태 | 화면 자리 | 지금 검증 | 앞으로 검증 |
|---|---|---|---|---|---|---|---|---|---|
| R1 | interview → generate | cli/interview.py:336 · 474 (mock 304 · 435) | 1.3_interview | 표본 요약 · 어휘 발췌 · 지난 문답 | 질문 · 선택지 · 이해 요약(JSON) | 고정 로직 | 문답 카드 상세 보기 | register_interview 외 2(mock 표시) | 실LLM 답 녹화 → 재생 대조 |
| R2 | generate | cli/register/draft.py:398 (mock 47) | 1.4_generate | 입력 꾸러미(표본 · 문답 결정 · 재생성 지시)로 조립한 지시문 | 어댑터 코드 + 매칭 스키마(파일 2개) | 미리 넣은 정답(fixture `ipqc.py` 등) | 등록 「지시」 칸 아래 LLM 상자 · 지시문 전문 | path_compare wb_reg 생성 · 지시 · io 3개 | 재생성 지시가 지시문에 실렸는지 조립 대조 · 녹화 재생 |
| R2b | column_map → generate | cli/register/colmap.py:134 `build` (mock: fixture `<작업>@colmap.json` · 없으면 빈 답) | 1.4_column_map | 이름이 다른 기존 열(정의 · 역할 · 값 예) · 이번 열(값 예) · 이름 같은 열 확인 | 열마다 field ↔ header · 확신 · 까닭 | 미리 넣은 답 또는 빈 답(남은 열은 사람) | 컬럼 대응표(2단계 화면) | path probe_reg_variant_new · probe_variant_confirm | 녹화 재생 대조 |
| R3 | (태그 없음) 지시 해석 | cli/register/variant.py:265 `told_of` (mock 244 `mock_told`) | 1.4_generate의 told 절 | 사람 지시 글 · 헤더 목록 | 키별 해석(header_row · columns.<필드> · role.<열> · unlock · decision)과 근거 문구 | 고정 로직(문장 쪼개 정규식) | 「보낼 지시」 문장마다 ✔/✗ · 상세 보기 | path_compare wb_reg 지시 · io 7개 | 실LLM `told.json` 녹화 → 같은 글에 같은 해석인지 |
| R4 | coord_tag | core/llm/points.py:82 → matcher.decide | (judge 지시문 공유) | 좌표 못 맞춘 표기 | 골격 노드 하나 | 꺼짐(`register.coord_llm`이 mock이면 묻지도 않음) | 없음 | 없음 | 사내 소량 실호출 회차 |
| R5 | sheet_role | core/llm/points.py:112 | 3.8_sheet_role | 시트 머리 · 크기 | 시트 역할(read · ref · skip) | 꺼짐 — 시트 역할은 규칙(`sheet_gate`)이 제안 | 시트 역할 카드(규칙 제안만) | 없음(규칙 쪽은 register_roles · ingest_sheet_roles) | 녹화 재생 |

### 1-2. 인입

| 줄 | 태그 → 지점 | 코드 위치 | 지시문 | 보내는 것 | 받는 것(형식) | mock 상태 | 화면 자리 | 지금 검증 | 앞으로 검증 |
|---|---|---|---|---|---|---|---|---|---|
| I1 | structure → outline | core/build/sheet_tree.py:221 (mock 203) | 2.4_sheet_tree | 시트 재료 · 힌트 | 머리 · 무시 · 제목 행(JSON) | 미리 넣은 정답(힌트) | 단계 카드 상세 보기 | io 5개(힌트) | 녹화 재생 |
| I2 | deck → outline | core/build/deck.py:175 (힌트 191) | 2.4_deck | 슬라이드 제목 · 본문 | 슬라이드별 제목 · 이어짐 · 공정(JSON) | 미리 넣은 정답(힌트) | 덱 카드 상세 보기 | io 2개 · path_compare deck · interpret | 녹화 재생 |
| I3 | outline | core/build/outline.py:222 (mock 230) | 3.3_outline | 제목 경로 | 제목별 이름 · 범주 | 미리 넣은 정답(힌트) | 단계 카드 상세 보기 | io 5개 | 녹화 재생 |
| I4 | reading → image_summary | core/build/reading.py:164 (힌트 168) | 2.4_reading | 쪽 재료 · 그림 | 쪽 판독(JSON) | 미리 넣은 정답(힌트) | 판독 카드 상세 보기 | io 1개(ingest_deck) | 녹화 재생 |
| I5 | interpret → image_summary | core/build/interpret.py:211 · 266 (mock 220) | 2.4_interpret | 쪽 그림 · 글 | 쪽 해석 블록 | 미리 넣은 정답(힌트) | 해석 카드 상세 보기 | io 1개 · path_compare interpret | 녹화 재생 |
| I6 | image_summary | core/llm/points.py:41 | 2.8_image_summary | 그림 1장 | 요약 글 | 꺼짐 | 없음 | 없음 | 사내 소량 실호출 |
| I7 | struct_map | core/llm/struct_map_pass.py:96 | 2.4_struct_map | 문서 구조 | 구조 대응 | 꺼짐 | 없음 | 없음 | 사내 소량 실호출 |
| I8 | extract | core/build/extract.py:321 (mock 310) | 3.3_extract · 3.3_extract_reading | system = 추출 지시문 + 층 힌트(판독 표시 조각이면 판독 절 덧붙임) · user JSON = 카테고리(겸용 포함) · 관계 · 값 카테고리 · 소속 후보(attach) · 부모 후보 · 제목 후보 · 구조 사슬 · 조각(맥락 줄 + 조각 글) · 캡처가 있으면 그림 한 장 (extract.py:315~351 · 13 회차 보완) | 후보 노드 · 관계(JSON) | 고정 로직(문형 규칙) | 추출 · 사람 후보 카드 상세 보기 | io 5개 · path_compare deck | 녹화 재생 · 같은 조각에 같은 후보 |
| I9 | judge | core/matcher.py:436 match (mock) · 652 judge_page | 3.4_judge · 3.4_judge_page | 표기 · 후보 노드 | match · new · uncertain | 고정 로직(문자열 유사도) | 판정 예고 · 쓰기 전 판정 카드 · 셀 판정 색 | io 5개 · path_compare cp01 · wb_reg 인입 | 녹화 재생(판정 대장 비교) |
| I10 | embed | core/matcher.py `_vec` → core/query/vectors.py `vectors("판정")` → embeddings.embed_many(동시 N개 · B247 ⑤) (mock embeddings.py) | (없음) | 표기 글 | 벡터(저장 — 같은 판이면 다음 실행에서 다시 만들지 않음) | 고정 로직(sha256) — 시험에서 안 닿음 | 없음 | 없음 | 후보 좁히기 수 대조 |
| I11 | gate_judge → judge | core/state/gate_judge.py:190 (mock 178) | 0.3_gate_judge | 골격 칸 처분 재료 | 추천 처분 · 까닭 | 고정 로직 | 골격 칸 처분 카드(추천) · 상세 보기 | io 4개 · path_compare cp01 | 녹화 재생 |
| I12 | gate_say → judge | core/state/gate_say.py:79 (mock 72) | 0.3_gate_say | 사람이 친 처분 말 | 구조 처분 | 고정 로직 — 시험에서 안 닿음(사람이 말로 답할 때만) | 처분 카드 「글로 답」 | 없음 | 「글로 답」 시나리오 추가 |
| I13 | reinforce | core/build/reinforce.py:166 | 3.4_reinforce | uncertain 표기 | 보강 판정 | 꺼짐(mock이면 고를 것 0) | 없음 | 없음 | 녹화 재생 |

### 1-3. 정리 · 질의

| 줄 | 태그 → 지점 | 코드 위치 | 지시문 | 보내는 것 | 받는 것 | mock 상태 | 화면 자리 | 지금 검증 | 앞으로 검증 |
|---|---|---|---|---|---|---|---|---|---|
| O1 | alias_review → judge | core/state/alias_review.py:222 (mock 200) | 0.3_alias_review | 동의어 후보 쌍 | 같다 · 다르다 · 까닭 | 고정 로직 — 시험에서 안 닿음 | 없음(정리 단계는 화면 밖) | 없음 | 정리 회차에서 |
| O2 | link | core/query/query.py:89 | 4.1_link | 질의 · 노드 | 연결 | 꺼짐 | 없음(질의는 범위 밖) | 없음 | 범위 밖 |
| O3 | answer | cli/query.py:359 (mock 350) | 4.4_answer | 질의 · 근거 | 답 글 | 고정 로직(정형 나열) | 없음(범위 밖) | 없음 | 범위 밖 |

준비 단계(골격)는 LLM을 부르지 않는다. 골격은 bootstrap이 레포 문서에서 만든다.

## 2. 판단 자리 33 — 단계 순서

- **앞 LLM**: 사람이 그 자리에서 무엇의 결과를 판단하는지를 적는다. 「없음」이면 규칙 결과다.
- **화면 자리**: 그 자리를 여는 작업대 흐름 이름이다.
- **지금 검증**:
  - io = `tools/io_compare.py` 시나리오. 원본 · 지금 TTY · 지금 json 세 길의 상태가 같은지 잰다.
  - path = `platform/tools/path_compare.py`. 화면 API 경로와 CLI 경로의 상태가 같은지 잰다.

### 2-1. 준비 1

| 자리 | 코드 위치 | 묻는 것 | 답 꼴 | 앞 LLM | mock 상태 | 화면 자리 | 지금 검증 | 앞으로 |
|---|---|---|---|---|---|---|---|---|
| prep.skeleton_confirm | cli/skeleton.py:305 | 이 흐름이 근거 문서와 맞는가 | 예 · 아니오 | 없음 | 닿음 — 시스템이 거부(B255) | prep_confirm(거부 문면) | 없음 | 판단 ①(계약) 뒤 |

### 2-2. 등록 11

| 자리 | 코드 위치 | 묻는 것 | 답 꼴 | 앞 LLM | mock 상태 | 화면 자리 | 지금 검증 | 앞으로 |
|---|---|---|---|---|---|---|---|---|
| register.form | cli/register/draft.py:538 | 표인가 산문인가 | table · prose | 없음(형태 판정 규칙) | 닿음 | reg_form | io register_form | path 추가 |
| register.basic | cli/register/generate.py:391 | 고정 어댑터로 갈까 | 예 · 아니오 | 없음 | 닿음 | reg_basic · reg_roles | io register_basic · prose · roles | path 추가 |
| register.variant | cli/register/generate.py:280 · colmap.py(컬럼 대응 · 담을 수 없음 · 예외 길 — 원본 B250) | 같은 종류의 다른 양식인가 · 컬럼 대응표 확정 | 예 · 이름 · 아니오 · 대응표(엔터 · 고칠 줄 · n) | R5 column_map | 닿음(실호출 탐침 · 한 번 대조 5길) | reg_variant · reg_variant_new | path probe_reg_variant_new · probe_variant_confirm | 컬럼 대응표 화면(2단계) |
| register.sheet_roles | cli/sheet_screen.py:123 | 시트마다 역할 | 번호:역할 | R5 sheet_role(mock 꺼짐 → 규칙) | 닿음 | reg_roles | io register_roles · prose | path 추가 |
| register.interview | cli/interview.py:27 | 문답 질문 | 고르기 · 글 · 진행 | R1 interview | 닿음(고정 로직) | reg_interview · reg_prior · reg_gate_more | io register_interview 외 2 | 녹화 재생 |
| register.interview_prior | cli/register/interview.py:131 | 지난 문답을 넣을까 | 예 · 아니오 | 없음 | 닿음 | reg_prior | io register_interview_prior | — |
| register.header_range | cli/register/variant.py:383 | 헤더 끝 행 | 행 번호 | 없음 | **안 닿음** | 카드만 | 없음 | mock 흐름 필요 |
| register.orphans | cli/register/variant.py:352 | 안 읽은 열 처리 | 열별 | 없음 | **안 닿음** | 카드만 | 없음 | mock 흐름 필요 |
| register.gate_more | cli/register/gate.py:409 | 관문 FAIL 뒤 더 돌릴까 | 예 · 아니오 | R2 generate | 닿음 | reg_gate_more | io register_gate_more | 녹화 재생 |
| register.coord_llm | cli/register/view.py:276 | 좌표 LLM 보조 켤까 | 예 · 아니오 | R4 coord_tag | **안 닿음**(mock이면 묻지 않음) | 카드만 | 없음 | 사내 실호출 |
| register.rehearsal | cli/register/view.py:443 | 추출 리허설 켤까 | 예 · 아니오 | I8 extract | 닿음 | reg_rehearsal | io register_rehearsal | — |
| (등록 격자 · 지시) | `register review --instruct` | 화면 클릭과 글 → 지시 | 글 | R2 · R3 | 닿음 | wb_reg 등록 칸 | **path wb_reg 지시 단계** | 녹화 재생 |

마지막 줄은 판단 자리(need)가 아니다. 화면이 명령 줄을 지어 보내는 자리라서 따로 적었다.

### 2-3. 인입 19

| 자리 | 코드 위치 | 묻는 것 | 답 꼴 | 앞 LLM | mock 상태 | 화면 자리 | 지금 검증 | 앞으로 |
|---|---|---|---|---|---|---|---|---|
| ingest.doc_coord | cli/doc_coord.py:105 | 어느 골격 노드의 문서인가 | 이름 · 없음 | 없음(파일명 조각) | 닿음 | coord | io ingest_coord | path 추가 |
| ingest.sheet_roles | cli/sheet_screen.py:123 | 시트마다 역할 | 번호:역할 | I* sheet_role(꺼짐 → 규칙) | 닿음 | mix | io ingest_sheet_roles | path 추가 |
| ingest.structure.sheet | cli/structure_screen.py:356 | 시트 구조 확정 | 계속 · 고침 글 | I1 structure | **안 닿음** | 카드만 | 없음 | mock 흐름 필요 |
| ingest.structure.spread | cli/structure_screen.py:272 | 같은 고침을 다른 시트에도 | 예 · 아니오 | I1 structure | **안 닿음** | 카드만 | 없음 | mock 흐름 필요 |
| ingest.deck | cli/structure_screen.py:182 | 덱 구조 확정 | 계속 · 고침 글 | I2 deck | 닿음(힌트) | deck · interpret | io ingest_deck · interpret · **path deck · interpret** | 녹화 재생 |
| ingest.reading | cli/reading_screen.py:90 | 쪽 판독 확인 | 계속 · 고침 글 | I4 reading | **안 닿음**(판독 확인은 묻지 않고 지나감) | 카드만 | 없음 | mock 흐름 필요 |
| ingest.interpret | cli/reading_screen.py:160 | 쪽 해석 확인 | 계속 · 고침 글 | I5 interpret | 닿음(힌트) | interpret | io ingest_interpret · **path interpret** | 녹화 재생 |
| ingest.gate_table | cli/gate_table.py:191 · 370 | 골격 칸 처분 | 처분 표 · 글 | I11 gate_judge(+I12) | 닿음 | wb_ing · cp01 · pfmea | io 3개 · **path cp01** | 「글로 답」 path |
| ingest.provisional | cli/provisional_ask.py:54 · 68 | 같은 짧은 이름 노드 모두에 넣을까 | 예 · 아니오 | 없음 | 닿음 | pfmea | io ingest_provisional | path 추가 |
| ingest.human_gate | cli/human_gate.py:74 · 121 · 181 | 사람 후보 — 노드 추가 · 같은 것 | 번호 · 이름 | I8 extract | 닿음 | rfq · doc01 · doc02 · ppt · deck · toc | io 4개 · **path deck** | — |
| ingest.go.step | cli/ingest_screen.py:211 · cli/provisional_ask.py:195 | 다음 단계로 | 계속 · 멈춤 | 없음(단계 예고) | 닿음 | 거의 모든 인입 흐름 | io 다수 · **path 3개** | — |
| ingest.go.judge_preview | cli/ingest_screen.py:131 | 판정 예고 — 계속할까 | 계속 · 멈춤 | I9 judge | 닿음 | wb_reg · wb_ing · cp01 | io 3개 · **path cp01 · wb_reg** | — |
| ingest.go.extract | cli/ingest_screen.py:131 | 추출 예고 | 계속 · 멈춤 | I8 extract | 닿음 | doc02 · deck | io 3개 · **path deck** | — |
| ingest.go.lens_preview | cli/ingest_screen.py:541 | 렌즈 예고 | 계속 · 멈춤 | I8 extract | 닿음 | toc · toc_cap | io ingest_lens_cap | path 추가 |
| ingest.go.lens_cap | cli/ingest_screen.py:549 | 렌즈 호출 상한 넘음 — 그래도 | 예 · 아니오 | I8 extract | 닿음 | toc_cap | io ingest_lens_cap | path 추가 |
| ingest.go.outline_nodes | cli/extract_screen.py:113 | 목차 노드화 계속 | 계속 · 멈춤 | I3 outline | **안 닿음**(mock 호출 0이면 묻지 않음) | 카드만 | 없음 | mock 흐름 필요 |
| ingest.go.process_group | cli/ingest_screen.py:783 | 공정 그룹 하나 끝 — 계속 | 계속 · 멈춤 | I9 judge | 닿음 | wb_ing · cp01 | io 2개 · **path cp01** | — |
| ingest.go.judge_mid | cli/ingest_screen.py:797 | 판정 중간 — 계속 | 계속 · 멈춤 | I9 judge | 닿음 | cp01_mid | io ingest_judge_mid | path 추가 |
| ingest.go.write_result | cli/also_screen.py:113 | 쓰기 전 판정 — 쓸까 | 계속 · 멈춤 | I9 judge | 닿음 | 인입 흐름 대부분 | io 다수 · **path 3개** | — |

### 2-4. 정리 2

| 자리 | 코드 위치 | 묻는 것 | 답 꼴 | 앞 LLM | mock 상태 | 화면 자리 | 지금 검증 | 앞으로 |
|---|---|---|---|---|---|---|---|---|
| ops.review | cli/ops_review.py:262 | 검토 큐 처분 | 글 | I11 gate_judge · O1 alias_review | 닿음 | 없음(범위 밖) | io ops_review | — |
| ops.approve | cli/_gate.py:110 | 실행할까 | 예 · 아니오 | 없음 | 시험 없음 | 없음(범위 밖) | 없음 | — |

**자리 요약.** mock에서 닿는 자리는 24개다(준비 1 · 등록 7 · 인입 15 · 정리 1). 안 닿는 자리는 9개다.
그중 8개는 카드만 있고 mock 흐름이 없다. 나머지 1개(ops.approve)는 범위 밖이다.

## 3. 검증 구성 (이번 판에서 바뀐 것)

| 층 | 무엇을 잰다 | 도구 | CI |
|---|---|---|---|
| 원본 대비 | 판단 통로(--io json)가 원본 TTY와 같은 상태를 내는가 · 20 시나리오 | tools/io_compare.py | (사본 규칙상 손으로) |
| **화면 대비 CLI** | 화면 API 경로가 CLI 경로와 **단계마다** 같은 산출물을 내는가 · 4 시나리오 7 단계 | platform/tools/path_compare.py | platform_checks.yml |
| **LLM 지점 목록** | 코드의 지점 · 지시문 · 판단 자리가 이 표의 근거와 같은가 | platform/tools/llm_points.py --check | platform_checks.yml |
| **mock 도달** | 어떤 LLM 줄이 mock에서 실제로 도는가 | platform/tools/llm_reach.py | (조사용) |
| 사본 지킴 | core · parser가 원본 사본과 같은가 | platform/tools/system_guard.py | system_guard.yml |

**path_compare가 대조하는 산출물**은 다음과 같다. 정규형으로 맞춘 뒤 비교한다(시각 · ULID · 임시 경로를 지운다).
- 등록: 열 판정(columns.json), 등록 대장(data/registry.json · registry/doc_types.json), 스키마, 어댑터, 검수 상태
- 인입: 인입 기록(work/ingest_log), 파싱 결과
- 결과: 판정표(export), 그래프 노드 · 엣지(층별 정규형 해시와 수), 큐, 거부 수
- 진행: 묻는 자리 순서, 종료 코드

일부러 CLI 쪽 지시 글만 바꾸면 「지시」 단계부터 다름이 잡히는 것을 확인했다(음성 대조).

## 4. 다시 세기

```
python platform/tools/llm_points.py            # 지점 · 태그 · 지시문 · 자리 목록
python platform/tools/llm_points.py --check    # 근거 파일(platform/docs/llm_points.json)과 같은지
python platform/tools/llm_reach.py             # mock 도달 실측 → platform/docs/llm_reach.json
python platform/tools/path_compare.py          # 화면 ↔ CLI 단계별 동치
```
