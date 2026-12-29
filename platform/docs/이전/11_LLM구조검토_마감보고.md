> **옛 기록이다(2026-12-29에 옮김).** 여기 나오는 옛 작업대(`system_server.py`, `web/wb`, `precards`, 비교와 녹화 도구)는 지웠다. 꺼내 보려면 `git show d842404f:<경로>`. 지금 상태는 `platform/STATUS.md`다.

# 11 LLM 실호출 전 구조 검토 — 마감 보고 (v1 · 2026-12-12)

가지 `claude/v2-llm-structure` · 출발점 `5870045`(PR #9 가지 — #9는 아직 병합 전이라 이 가지는 #9 위에 얹혀 있다).

## 결론 한 줄

21줄 중 **9줄은 구조가 맞아 실호출(줄당 1~2건)로 넘어가도 된다**(R1 · R2 · R4 · R5 · I2 · I3 · I8 · I9 · I11). **2줄은 받는 쪽 구조가 틀려 실호출 금지**(I1 structure · I6 image_summary — 둘 다 원본 수정 필요). **8줄은 이번 시나리오가 닿지 못해 미검증 — 실호출 금지**(I4 · I5 · I7 · I10 받는 쪽 · I12 · I13 · O1, 그리고 질의 O2 · O3는 범위 밖). R3은 자체 호출이 없고 R2 답에 실린다.

## 무엇을 기준으로 맞다고 판정했나 (회차 시작 전 고정)

- 기준은 **원본 CLI의 실호출 경로(`USE_MOCK=0`)** 다. mock 갈래와 같은가는 기준이 아니다.
- 실호출은 모두 `core/llm/gateway._post` 한 곳으로 모인다(chat · ask · 임베딩). 그래서 `_post`만 **가짜 응답기**(주소 `http://llm-live-probe.invalid/v1` — 이름이 풀리지 않아 아무것도 나가지 않음)로 바꾸고 나머지는 원본 그대로 실행했다. 자식 프로세스(리허설)에도 `sitecustomize`로 같은 응답기가 깔린다. **실제 전송 0건.**
- 한 줄이 합격하려면 다섯이 모두 서야 한다.
  1. **조립**: 실호출 경로에서 요청이 조립되어 기록된다 · 스키마 strict 문제 0.
  2. **받는 쪽**: 틀린 형식 답 4종(JSON 아님 · 빈 답 · 키 없음 · 형 틀림)에 **명시 실패**(rc 1 + 결함 기록) 또는 **보이는 대체**(화면 줄 · 경고)로 끝난다. **조용히 다른 결과**가 나오면 불합격.
  3. **녹화 키**: 같은 입력을 두 번 돌리면 키 순서가 같다.
  4. **재생**: 녹화 → 재생으로 상태(그래프 · 파일)가 같고 녹화에 없는 요청 0.
  5. 위 넷이 서야 **실호출 1~2건**을 허용한다. 하나라도 안 서면 실호출 금지.

## 1. 0단계 판정표 — mock 전용 장치마다 (본체)

판정: **맞음** · **틀림** · **화면 없음**(실호출이면 나오는 판단 자리나 상태가 화면에 없음) · **미검증**(이번에 닿지 못함).
고칠 자리: **v2** = platform 안에서 고칠 수 있음(원본 코드 범위 안) · **원본** = 원본 수정 필요(원본 회차 안건, 범위 밖).

### 기반

| 장치 | 실호출이면 원본은 | v2는 지금 | 판정 | 고칠 자리 |
|---|---|---|---|---|
| 모드 스위치 `mock_env`(system_server.py:44) | USE_MOCK=0 · llm.json 필수(gateway.py:110 없으면 멈춤) · ONTO_HOME | 서버가 USE_MOCK=1 강제 · 설정 키 지움 | **틀림** — 화면은 실호출 경로를 한 번도 타지 못함 | v2 |
| 루트 · 층 자산(`World.fresh`) | 층 자산은 사람이 둠 · `init --fresh --all`에 확인(`--yes`) | mock 루트에 seed 층 자동 | **화면 없음** — 층 준비 · 클린 확인 자리 없음 | v2 |
| 사전 점검(preflight.py:68) | 왕복 점검 · 캡처 경로 없으면 파싱 전에 멈춤(PyMuPDF) | 건너뜀 · 화면에 멈춤 표시 없음 | **화면 없음** | v2 |
| `--allow-mock`(flows.py · system_server.py:141) | 필요 없음 | 모든 명령에 붙임 | 맞음 — 실호출 때 떼기만 하면 됨 | v2 |
| 내장 doc_type(registry.py:108) | 등록부만 · 내장 이름은 실호출 모드에서 등록 거부 → **cp를 등록할 수 없음** | CP01 흐름이 내장 cp에 기댐(flows.py:51) | **틀림** | 원본(이름 정책) + v2(흐름은 등록 먼저) |
| fixture pfmea 스키마 | 실호출 generate 답 기준 관문 G4G — `effect_detail`에 대응 열이 없어 실패 | mock은 관문 전에 fixture를 씀 | **틀림**(fixture 자산) | 원본 |

### 등록

| 장치 | 실호출이면 원본은 | v2는 지금 | 판정 | 고칠 자리 |
|---|---|---|---|---|
| R2 generate (draft.py:46) | `1.4_generate` 조립 + 입력 패키지 → 어댑터 · 스키마 | mock은 fixture 경로 반환(조립 안 함) · llm_tap은 system 지시문만 「보낸 것」으로 기록 | **틀림** — 화면 「보낸 것」이 실호출(system + user 패키지 두 메시지)과 다름 | v2 |
| 재생성 정답 `MOCK_REGEN`(flows.py:47) | 재생성마다 generate 실호출 · 관문 PASS는 LLM 답에 달림 | 참조 어댑터를 `ipqc_rev1..30`으로 심음 | **틀림** — 「재생성 PASS」는 미리 넣은 답 | v2(녹화 재생으로 대체) |
| R3 지시 해석 told (variant.py:273) | 마지막 generate 답이 쓴 `told.json`을 읽음 · generate마다 덮어씀 | mock은 매번 사람 글을 정규식으로 다시 해석 | **틀림** — 실호출은 지난 지시를 LLM이 다시 보고해야 유지됨 | 원본 |
| 열 대응 불가 갈래 `unmappable`(ledger.py:163) | 답의 unmappable 병합 → 고아 열 갈래 | fixture에 키 없음 → 구판 갈래만 · `register.orphans` 전용 카드 없음 | **화면 없음** | 원본(fixture) + v2(카드) |
| R1 interview (interview.py:434) | `1.3_interview` 조립 후 chat · 확정 요약은 2번째 꼴 | mock도 조립 후 답함 · 꼬리표가 「generate」 | 맞음(꼬리표만 틀림) | 원본(작음) |
| R4 coord_tag (points.py:92 · view.py:273) | `register.coord_llm` 물음 → 표기마다 judge | mock은 꺼짐 · 묻지 않음 · 전용 카드 없음 | **화면 없음** | v2 |
| R5 sheet_role (sheet_gate.py:289) | LLM 제안이 로직과 어긋나면 기본 제안 ref + 이유 | mock 제안은 늘 로직 | 맞음(카드 있음) — 카드가 LLM 이유를 보이는지는 확인 못함 | v2(확인) |

### 인입

| 장치 | 실호출이면 원본은 | v2는 지금 | 판정 | 고칠 자리 |
|---|---|---|---|---|
| I1 structure (sheet_tree.py:219) | `2.4_sheet_tree` 호출 + `ingest.structure.sheet` 물음 | 레포 fixture에 힌트 없음 → None · 전용 카드 없음 | **화면 없음** · 받는 쪽 **틀림**(키 없음 답을 「확정 0」으로 조용히 받음) | v2(카드) + 원본(검사) |
| I2 deck (deck.py:200) | 묶음마다 chat · 실패면 결함 기록 후 지금 방식 | 힌트는 B233S만 | 맞음 | — |
| I3 outline (outline.py:357) | `3.3_outline` + `ingest.go.outline_nodes` 물음 | mock None → 예고 0 · 전용 카드 없음 | **화면 없음** | v2 |
| I4 reading · I5 interpret | 쪽 캡처 필요(PyMuPDF + LibreOffice) | 이 환경에 PyMuPDF 없음 → `--no-capture`로 대신 돌림 · `ingest.reading` 카드 없음 | **미검증** · 화면 없음 | 환경(회사 PC) + v2(카드) |
| I6 image_summary (points.py:62) | 그림 1장 + 쪽 → 자유 글 · 보존 | mock은 고정 문자열 | 받는 쪽 **틀림** — 형식 검사 없음, 「{}」나 JSON 아닌 글도 요약으로 저장 | 원본 |
| I8 extract (extract.py:309) | `3.3_extract` + 층 힌트 + 판독 절 + payload | mock 문형 규칙 · extract_hints | 맞음 — 청크 실패는 명시 기록 · 대장(10) 「보내는 것」 칸이 실제보다 좁음 | v2(대장 문구) |
| I9 judge (matcher.py:434 · 474) | judge + 애매면 2차 | mock 유사도 · 2차 없음 | 맞음 — 닫힌 3값 밖은 uncertain + 경고 | — |
| I10 embed | `_post /embeddings` | sha256 벡터 | 맞음(같은 계약) · 나쁜 답 미시험 | — |
| I11 gate_judge (gate_judge.py:190) | `0.3_gate_judge` | 답 책 fixtures/gate_judge.json | 맞음 | — |
| I7 · I12 · I13 · O1 | 각 지시문으로 chat | 이번 시나리오가 닿지 않음 | **미검증** | v2(시나리오 추가) |

### 화면 기록 · 비교 장치

| 장치 | 실호출이면 | v2는 지금 | 판정 | 고칠 자리 |
|---|---|---|---|---|
| llm_tap 힌트 감싸기 5개 | 불리지 않음 · chat 기록만 남음 | mock 화면용 | 맞음(실호출에선 chat 기록만 쓰면 됨) · interpret.py:268 `hint_answer`는 안 감쌈 | v2 |
| 전용 카드 없는 판단 자리 11개 | ingest.structure.sheet · ingest.go.outline_nodes · ops.review · ingest.reading · structure.spread · register.coord_llm · register.header_range · register.orphans · register.variant · prep.skeleton_confirm · ops.approve | 범용 카드 「이 자리는 아직 자리 고유 재료가 없다」 | **화면 없음** | v2 |
| path_compare의 LLM 입력 비교 | 화면과 CLI가 같은 요청을 조립하는지 봐야 함 | mock에서는 대부분 조립 전에 답해 비교할 것이 없음 | **틀림**(지금 비교는 의미 없음) — 서버 실호출 탐침 모드가 먼저 | v2(다음 회차 첫 일) |

## 2. 21줄 합격표

범위 안 = 원본 코드가 이미 그렇게 동작하도록 되어 있음(v2가 시험 · 화면만 맞추면 됨) · 범위 밖 = 합격하려면 원본을 고쳐야 함.

### 범위 안 — 합격 (실호출 1~2건 허용)

| 줄 | 조립 | 받는 쪽(틀린 형식 4종) | 녹화 키 | 재생 | 실호출 |
|---|---|---|---|---|---|
| R1 interview | 두 꼴 모두 조립 · strict 0 | 명시 실패 rc 1(키 없음 · 형 틀림은 원시 예외 문면) | 같음 | PASS(register_interview) | 허용 |
| R2 generate | system + user 패키지 · strict 0 | 명시 실패 rc 1(키 없음 KeyError · 형 틀림 JSONDecodeError — 원시 문면) | 같음 | PASS(register_basic) | 허용 |
| R4 coord_tag | 실호출에만 2건 | JSON 아님 명시 실패 · 나머지 uncertain 대체 | 같음 | PASS(ingest_provisional) | 허용 |
| R5 sheet_role | 시트 머리 · 이름 | 보이는 대체 「답이 닫힌 둘 밖 — ref로 읽었다」 | 같음 | PASS(ingest_sheet_roles) | 허용 |
| I2 deck | 덱 · 앞 묶음 · 슬라이드 | 명시 · 지금 방식 대체 | 같음 | PASS(ingest_interpret) | 허용 |
| I3 outline | 목차 · 범주(대장보다 넓음) | 명시 실패(형 틀림 TypeError) | 같음 | PASS(ingest_sheet_roles) | 허용 |
| I8 extract | 후보 8종 + 조각 · 그림 0(캡처 없음) | 청크 실패로 명시 기록 | 같음 | PASS(register_rehearsal · ingest_sheet_roles) | 허용(판독 절 `3.3_extract_reading`은 미도달) |
| I9 judge | 표기 · 후보 · 범주 · 정의 · 경로 | 명시 실패 · 3값 밖 uncertain + 경고 | 같음 | PASS(ingest_table · 노드 id 위치 치환) | 허용 |
| I11 gate_judge | 한글 키 입력 JSON | JSON 아님 명시 실패 · 나머지 영향 없음 | 같음 | PASS(ingest_table) | 허용 |
| R3 told | 자체 호출 없음(R2 답의 told 칸) | — | — | — | R2에 포함 |

### 범위 밖 — 불합격 (실호출 금지, 원본 회차 안건)

| 줄 | 걸린 자리 | 왜 |
|---|---|---|
| I1 structure | 받는 쪽 | 키 없는 답 `{}`를 「확정 0」으로 받아 조각이 조용히 달라짐(sheet_tree check) |
| I6 image_summary | 받는 쪽 | 자유 글이라 형식 검사가 없음 — 빈 답 · JSON 꼴 답이 그대로 요약으로 저장 |

### 미검증 — 실호출 금지

| 줄 | 까닭 | 풀 길 |
|---|---|---|
| I4 reading · I5 interpret | 쪽 캡처가 있어야 도는데 이 환경에 PyMuPDF가 없음(설치는 사용자 허락 필요라 안 함) | 회사 PC(캡처 가능)에서 1~4단계부터 |
| I7 struct_map · I12 gate_say · I13 reinforce · O1 alias_review | 이번 20 시나리오가 닿지 않음 | v2 시나리오 추가(범위 안) |
| I10 embed | 조립 · 녹화는 됨 · 나쁜 답 미시험 | badsweep에 embed 추가(범위 안) |
| O2 link · O3 answer | 질의 — 이번 범위(bootstrap · register · ingest) 밖 | — |

## 3. 근거 (이번에 돌린 것)

- **실호출 경로 sweep**(20 시나리오, 가짜 응답기 · mock 쌍둥이 대조): rc 같음 20/20 · 판단 자리 같음 15/20 · 그래프 같음 18/20.
  - 판단 자리 차이 5개는 모두 **실호출에만 나오는 자리**(ingest.go.outline_nodes · ingest.structure.sheet)와 interview 답 책 부재(실호출 3라운드 · mock 5라운드)다.
  - 그래프 차이 2개(ingest_lens_cap · ingest_prose)는 structure · outline 답이 합성 답이기 때문(mock은 힌트가 없어 None).
  - register_gate_more · register_interview · register_interview_prior는 두 갈래 모두 rc 1 — fixture ipqc가 관문 G13 · G14에서 실패(09에서 참조 어댑터를 심은 까닭과 같음).
  - ops_review 준비의 CP02_drift · IPQC01 인입은 두 갈래 모두 「미선택」으로 같게 실패(의도된 표류 파일 · 미등록 유형).
- **보내는 쪽**: 조립된 13개 태그 모두 strict 문제 0 · temperature는 보내지 않음(CHAT_TEMPERATURE 미설정). 대장(10) 「보내는 것」 칸보다 실제가 넓은 줄: extract(후보 8종) · outline(목차 + 범주) · interview(두 번째 꼴).
- **받는 쪽 badsweep**: 48회 — 명시 실패 · 보이는 대체가 대부분, 조용히 다른 결과는 I1(키 없음) 하나, 형식 검사 없음은 I6 하나.
- **녹화 키**: 4 시나리오를 두 번씩 — 모든 태그의 키 순서가 같음.
- **재생**: `python platform/tools/llm_live.py replaycheck` — 테이프 7개 모두 PASS(누락 0 · 그래프 · 파일 같음). 이 테이프는 진짜 LLM 답이 아니라 재생 장치 자체를 지키는 시험용이다(live_tapes/README.md). CI 작업 `llm_replay` 추가.
- **기존 검사**: io_compare 20(`--base 705739f`) 모두 같음 · path_compare 4 시나리오 같음 · llm_points `--check` 같음 · doctor 통과 · system_guard 통과(core · parser가 705739f와 같음).

## 4. 실호출 준비 (5단계) — 회사 PC 명령

이 환경에는 프로젝트 LLM 키가 없어 실호출은 하지 않았다. 합격 9줄만, 줄당 1~2건이다.

```
# 1) 녹화 — 합격 줄만, 태그마다 2건만 진짜로 보낸다(--record-cap 기본 2). 나머지는 답 책 답으로 채우고 테이프에도 남긴다
python platform/tools/llm_live.py run register_basic     --answer record --config <llm.json> --tape <테이프폴더>/register_basic     --record-only generate
python platform/tools/llm_live.py run register_interview --answer record --config <llm.json> --tape <테이프폴더>/register_interview --record-only interview
python platform/tools/llm_live.py run ingest_table       --answer record --config <llm.json> --tape <테이프폴더>/ingest_table       --record-only judge gate_judge
python platform/tools/llm_live.py run ingest_provisional --answer record --config <llm.json> --tape <테이프폴더>/ingest_provisional --record-only coord_tag
python platform/tools/llm_live.py run ingest_sheet_roles --answer record --config <llm.json> --tape <테이프폴더>/ingest_sheet_roles --record-only sheet_role outline extract
python platform/tools/llm_live.py run ingest_interpret   --answer record --config <llm.json> --tape <테이프폴더>/ingest_interpret   --record-only deck
# 2) 재생 — 네트워크 없이 녹화 답으로 같은 결과인지
python platform/tools/llm_live.py run ingest_table --answer replay --tape <테이프폴더>/ingest_table
python platform/tools/llm_live.py diff <녹화 out 폴더> <재생 out 폴더>
```

- 진짜로 나가는 양: 위 6줄을 다 돌려도 9개 태그 × 최대 2건 = **최대 18건**(임베딩은 `--record-only`에 넣지 않았으므로 0건 — 해시 벡터로 채움).
- record · replay는 준비(cp_live · pfmea_live 등록)를 자동으로 먼저 한다. 그래서 `--record-only generate`의 2건은 준비 단계 등록 generate가 쓴다. 진짜 답이 관문을 못 넘으면 그 시나리오는 준비에서 멈추고, 그것 자체가 R2 실호출 결과다.
- 장치 확인: 로컬 가짜 게이트웨이(127.0.0.1)로 `ingest_table --record-only judge`를 녹화 → judge 진짜 2건 · 나머지 답 책 · 재생 누락 0 · 그래프 · 파일 같음.
- 녹화 테이프는 사내 정보를 담으므로 레포에 올리지 않는다. 결과를 볼 곳은 out 폴더의 `requests.jsonl`(answered=record 줄이 진짜 답).
- 불합격 · 미검증 줄(I1 · I6 · I4 · I5 · I7 · I10 · I12 · I13 · O1~O3)은 `--record-only`에 넣지 않는다.

## 5. 다음 회차 — v2 안에서 바로 할 것 (범위 안, 판단 불필요)

1. 서버 실호출 탐침 모드 — USE_MOCK 강제 풀기 · 가짜 응답기 / 재생 연결 · 층 자산 · ONTO_HOME. 그 뒤 path_compare에 화면 ↔ CLI LLM 입력 비교.
2. 전용 카드 없는 판단 자리 11개 카드.
3. llm_tap: generate 「보낸 것」을 실호출 꼴(system + user)로 · interpret `hint_answer` 감싸기.
4. 「재생성 PASS」를 미리 넣은 답 대신 녹화 재생으로.
5. 실호출 모드 CP01 흐름은 등록 먼저 · 사전 점검 멈춤을 화면에.
6. 미도달 줄 시나리오(struct_map · gate_say · reinforce · alias_review) · badsweep에 embed.
7. 대장(10) 「보내는 것」 칸 갱신 · 답 책에 interview · structure · outline · image_summary 훅.

## 6. 사용자 판단 — 원본 회차 안건 (범위 밖만)

1. 내장 doc_type 이름(cp 등)이 실호출 모드에서 등록 거부됨 → 실호출 세계에서 CP 양식을 쓰려면 이름 정책을 바꿀지.
2. fixture pfmea 스키마 `effect_detail`(대응 열 없음) — fixture를 고칠지.
3. told.json 덮어쓰기 — 지난 지시를 상태로 누적할지, LLM 재보고에 맡길지.
4. I1 structure 받는 쪽 — 키 없는 답을 실패로 볼지.
5. I6 image_summary 받는 쪽 — 빈 답 · JSON 꼴 답 거르기를 넣을지.
6. 원시 예외 문면(generate · interview · outline) — 형식 메시지로 바꿀지(지금도 명시 실패라 급하지 않음).
7. mock interview 꼬리표 「generate」 · fixture에 @sheet_tree · @reading · @link 힌트와 unmappable이 없어 mock 시험이 그 갈래를 못 밟음.
8. 10 보고에서 넘어온 둘: 힌트 mock 게이트웨이 우회 · .pyc.

## 확인한 범위 · 안 한 것

- 확인: 위 20 시나리오 · badsweep 48 · 키 4 시나리오 × 2 · 테이프 7. 원본(core · parser) 무수정.
- 안 한 것: 진짜 LLM 호출 0 · PyMuPDF 설치 안 함(캡처 줄 미검증) · 화면 실호출 모드 미구현 · R5 카드가 LLM 이유를 보이는지 미확인.
- 장치: `platform/tools/llm_live.py`(run — synth · book · record · replay · `--record-cap` · `--record-only` / sweep · badsweep · replaycheck) · `live_report.py`(send · keys) · `live_answers.py` · `live_site/sitecustomize.py` · `live_tapes/` · 목록 `11_mock_분기_목록.md`.
