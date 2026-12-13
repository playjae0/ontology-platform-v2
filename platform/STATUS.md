# v2 진행 현황 (STATUS)

기준: main `a364bfb` (2026-12-13, PR #12까지 병합). 판정 기준은 [`docs/00_판정기준.md`](docs/00_판정기준.md), 실행법은 [`README.md`](README.md).
아래 수치는 이 커밋의 코드와 `docs/`의 보고 10 · 11 · 12에서 직접 대조한 것이며, 대조하지 못한 칸은 「확인 못함」으로 적는다.

**새 판정 결과가 나오면 갱신할 칸**: §3의 미검증 줄(동시 진행 중인 「녹화 전 미검증 LLM 줄 구조 검토」 회차), §8의 녹화 결과.

## 1. 한 줄 요약

- **코드가 실제로 도는 범위**: 원본 CLI의 `bootstrap` · `register`(generate · review `--instruct` · confirm · lenses) · `ingest-file --step` · `skeleton-confirm`을 화면 서버가 자식 프로세스로 부른다. `ingest`는 `ingest-file`로 덮인다.
- **LLM 없이 도는가**: 화면은 기본이 mock(`USE_MOCK=1`, 서버가 강제)이라 LLM 없이 끝까지 돈다. mock 답은 「미리 넣은 정답」 · 「고정 로직」이며, 이것이 실호출과 같은지는 §3 판정으로만 말할 수 있다.
- **실LLM으로 화면 실행**: 아직 안 된다. `--probe`는 실호출 **경로**를 타지만 응답은 가짜 응답기(전송 0)다. 실답은 녹화(§8) 뒤 재생으로 붙인다.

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

v2에서 고치지 않는다(루트 core · parser 수정 금지). 원본 `playjae0/ontology_system` 회차로 넘길 목록이다.

| # | 안건 | 출처 |
|---|---|---|
| 1 | 실호출 모드에서 내장 doc_type 이름(cp 등) 등록 거부 → 실호출로 cp 등록 불가 | 11 §1 · 12 |
| 2 | fixture pfmea 스키마의 `effect_detail`에 대응 열 없음 → 실호출 generate 관문 실패 | 11 §1 |
| 3 | `told.json`을 generate마다 덮어씀 → 지난 지시가 유지되려면 LLM이 다시 보고해야 함 | 11 §1 |
| 4 | I1 structure 받는 쪽 검사 없음(키 없는 답을 「확정 0」으로 받음) | 11 §2 |
| 5 | I6 image_summary 받는 쪽 형식 검사 없음 | 11 §2 |
| 6 | 받는 쪽 실패가 원시 예외 문면(KeyError · JSONDecodeError)으로 나옴 | 11 §2 |
| 7 | mock interview 꼬리표가 「generate」 · fixture에 힌트 · `unmappable` 키 없음 | 11 §1 |
| 8 | 힌트형 mock이 gateway를 거치지 않음 | 10 판단 3 |
| 9 | `.pyc` 시각 겹침(가설) | 10 판단 4 |
| 10 | 필드 이름에 빈칸이 있으면 mock_told가 못 읽음(원본 안건 여부 미정) | 09 C |

보고 12는 「원본 수정이 필요한 새 차이는 확인 범위에서 없음」으로 끝났다.

## 6. 사용자 판단 보류 목록

보고마다 남긴 판단을 한 표로 모았다. 「상태」는 이후 회차의 보고로 확인한 것만 적고, 확인하지 못한 것은 「열림」이다.

| 출처 | 판단 | 상태 |
|---|---|---|
| 07 ① | 골격 확정 「맞다」를 뷰를 본 것으로 인정(계약 변경, B255) | 열림 |
| 07 ② | mock 미도달 인입 4자리 | 일부 진행 — structure.sheet · outline_nodes는 탐침에서 섬(12). reading · structure.spread 미도달 |
| 07 ③ | mock 미도달 등록 4자리 | 열림 — coord_llm · header_range · orphans · variant 모두 io 0 |
| 07 ④ | 헤더 · 열 역할 격자 클릭 | 해결 — 08에서 구현 |
| 07 ⑤ | §9-6 frame_format 결과 계약 | 열림 — 셀 ↔ 노드에는 필요 없었음(08) |
| 07 ⑥ | provisional 둘째 물음 | 열림 |
| 07 ⑦ | 판 · hub · B번호, Playwright 브라우저 다운로드 | 열림 |
| 09 A | 「재생성 PASS」는 미리 넣은 답(MOCK_REGEN) | 열림 — 녹화 재생으로 대체 예정(11) |
| 09 B | 새 필드 · 다른 형식 필드는 LLM 재생성 필요 | 열림 — 녹화 대상 |
| 09 C | 빈칸 있는 필드 이름 | 열림 — §5-10 |
| 09 D | 「안 읽음」 보낼 수 없음 · O열 미정 유지 | 열림 |
| 09 E | IPQC01에 관문 카드 없음 → 예시는 CP01(wb_ing) | 열림(현행 유지) |
| 09 F | IPQC 흐름 층 quality → process 변경 | 열림(현행 유지) |
| 09 G | 스크린숏 없음(Playwright 막힘) | 열림 — 07 ⑦과 같음 |
| 09 H | 이월(§9-6 · 판/번호 · B255) | 07 ① ⑤ ⑦과 같음 |
| 10-1 | 녹화-재생 다음 회차 · 사내 LLM 허용량 | 진행 중 — 녹화 장소 미정(§8) |
| 10-2 | 미도달 8자리 · 10줄용 mock 흐름 | 열림 — §3 · §4 미검증과 겹침 |
| 10-3 | 힌트형 mock의 gateway 우회 | 원본 안건(§5-8) |
| 10-4 | `.pyc` 시각 겹침 | 원본 안건(§5-9) |
| 10-5 | ✔/✗를 문장 단위로 다는 방식 | 열림(참고) |
| 10-6 | 지시 칸 편집 규칙 | 참고 |
| 10-7 | 경계 위반 수정 | 참고(10에서 수정) |
| 10-8 | CI 첫 실행 | 참고 — 이 커밋에서 네 검사 통과 |

보고 08의 판단 A~D는 이 표에 넣지 않았다(이번 회차에서 원문을 다시 대조하지 못함). 08 E는 07 ④ · ⑤의 상태로 반영했다.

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
python platform/backend/system_server.py --probe         # 원본 실호출 경로 · 가짜 응답기(전송 0)
python platform/tools/system_guard.py                    # 사본 지킴
python platform/tools/llm_points.py --check              # 지점 수 대조
python platform/tools/path_compare.py                    # 화면 = CLI
python platform/tools/llm_live.py replaycheck            # 테이프 재생
python tools/io_compare.py --base 705739f                # v2 = 원본
```

필요한 것: Python 3.10 이상, `openpyxl`(path_compare는 `python-pptx`도). 설치 순서는 README.
