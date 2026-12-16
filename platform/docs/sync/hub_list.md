# 허브 전달 목록 — ontology_system 원본 수정 · 확인 요청 (v1, 12-15)

v2(ontology-platform-v2)가 원본 흐름 지도(296줄)로 원본 코드를 점검하면서 찾은 것 중 **원본을 고쳐야 맞거나 의도를 확인해야 하는 것**만 모았다.
- 기준: 점검은 원본 e37fedc 사본(= v2 루트)에서, mock(`USE_MOCK=1`)으로 돌려 확인. 위치 줄 번호는 **원본 HEAD 96978e9** 기준으로 다시 찾았다(B247 · B248 뒤에도 같은 코드).
- 「지도 줄」은 v2 레포 `platform/docs/flow_map/` 줄 id(조건 · 코드 근거 · 시험 포함).
- v2는 원본을 수정하지 않았다. 각 항목은 원본 회차에서 판단해 주면 된다.

## A. 결함 — 원본 수정이 필요해 보이는 것 (9)

| # | 지도 줄 | 위치(96978e9) | 증상 | 제안 |
|---|---|---|---|---|
| A1 | REG-HDR-10 · 11 · 12 | `parser/preflight.py:89` · `:105`, `cli/register/gate.py:725` | 생성 답이 헤더를 한 줄로 잘못 짚으면 헤더 후보 탐색이 그 범위 안에서만 돌아 실제 범위(예: 3~5행)를 스스로 찾지 못한다. 묶음 줄 하나를 헤더로 읽어도 이름 검사를 통과하고, 데이터 시작 행 오답은 경고 없이 지나간다. | 후보 탐색을 표 위쪽 전체로 넓히거나, 헤더 범위 · 데이터 시작이 불확실하면 사람에게 묻는 갈래를 둔다. |
| A2 | REG-HDR-13 | `cli/register/gate.py:725` | 헤더 물음 뒤 `continue`가 같은 FAIL 반복 감지(tries · prev_codes)와 「더 돌릴까」를 건너뛴다. 「헤더 끝 오답 무한 반복」의 원인 후보. | 헤더 물음 뒤에도 반복 감지를 거치게 한다(같은 물음 N번이면 멈춤). |
| A3 | REG-HDR-02 | `cli/register/variant.py:265` | 생성 답의 told가 사람이 지시한 told보다 앞에 적용된다. 같은 값이면 생성 답의 인용이 남고, 그 인용이 사람 글에 없으면 ok=False로 적용이 0이 된다. 사람이 헤더를 지정해도 반영되지 않고 같은 물음이 다시 나오는 경로. | 사람 지시 told를 생성 답보다 우선 적용한다. |
| A4 | REG-HDR-07 | `parser/preflight.py:153` | 헤더 칸이 빈 열은 그 아래 데이터가 있어도 경고 없이 빠진다. | 데이터가 있는 빈 헤더 열은 경고 또는 물음으로 올린다. |
| A5 | REG-CNF-03 | `cli/register/confirm.py:35` | `register status`는 리허설(view_gate) FAIL을 막는데 `register confirm`은 관문 PASS만 보고 확정한다. 리허설 파싱이 실패한 형식이 확정될 수 있다. | confirm도 view_gate FAIL이면 막는다(status와 같은 기준). |
| A6 | BOOT-CONF-01 | `cli/skeleton.py:293` | 골격 확정 기록(by · at · sha)과 bootstrap 심기가 연결되지 않아, 확정하지 않은 골격도 그대로 좌표계로 심긴다. 구조도는 「확정 뒤 심는다」고 적는다. | 심기 전에 확정 기록(sha 일치)을 확인하거나, 구조도 서술을 코드에 맞춘다(둘 중 의도 결정). |
| A7 | ING-T-13 · ING-T-45 · ING-T-46 | `cli/ingest.py:142`, `core/build/entry.py:387`, `core/build/also_stage.py:418` | 사람이 단계에서 q로 멈추면 SKIP · 종료코드 1이고 「큐 1건」이라 쓰지만 큐는 되돌려져 0건이다. 판정 단계의 q는 플래그를 주지 않았는데 「--extract-only — 판정까지」로 적히고 문서 대장도 남지 않는다. 명세 7 「멈춤은 실패가 아니다」와 다르다. | 사람 멈춤을 별도 상태(예: HELD)와 rc 0으로 적고, 큐 · 대장 문구를 실제와 맞춘다. |
| A8 | BOOT-SEED-02 | `core/state/bootstrap.py:151` | 좌표 층 골격 파일(`layers/<층>/skeleton.json`)이 없어 bootstrap이 SeedError로 멈춰도, 그 뒤 인입은 사전 점검에서 멈추지 않고 성공한다(옛 골격 노드가 그래프에 남아서로 보이나 코드로는 미확인). | 사전 점검에서 좌표 층 골격 유무를 검사한다. |
| A9 | (지도 밖 · 사용법) | `cli/register/__main__.py:180·183·185` | `register status` · `register confirm --allow-mock` · `register review --allow-mock`를 doc_type 없이 치면 사용법 안내 대신 「[결함] IndexError」로 멈춘다(96978e9에서 직접 쳐서 확인). | doc_type이 없으면 사용법을 보여 준다(다른 명령처럼 「[사용법]」). |

## B. 의도 확인 — 결함인지 설계인지 물어야 하는 것 (17)

| # | 지도 줄 | 위치(96978e9) | 관찰 | 질문 |
|---|---|---|---|---|
| B1 | ING-P-45 | `cli/ingest_screen.py:131`, `core/build/entry.py:482` | `human.Board`에 참 · 거짓 판정이 없어 늘 참 → 산문 단계 8의 `ingest.go.judge_preview` 물음은 도달 불가(죽은 자리, SITES에 남음). | 산문 8단계에서 judge_preview를 묻는 것이 의도인가? 아니면 SITES에서 지울까? |
| B2 | REG-GEN-09 | `cli/register/generate.py:278` | 판단이 섰는데 비대화형이면 기본값으로 가지 않고 종료한다. | 비대화형 기본값 진행이 없는 것이 의도인가? |
| B3 | REG-MG-09 | `cli/register/gate.py:710` | `WITH_EVIDENCE`(G51~G53)가 정의만 되고 자동 고침 / 물음 분류에 쓰이지 않는다. | 쓰일 자리가 빠진 것인가? |
| B4 | REG-MG-16 | `cli/register/variant.py:352` | 비대화형이면 남는 열을 정하지 못한 채 자동 재생성이 계속된다. | 비대화형에서는 멈추는 것이 맞지 않나? |
| B5 | REG-REV-04 | `cli/register/view.py:408` | 재생성 어댑터가 없으면 경고만 하고 옛 초안을 유지하는데, revision · 이력은 이미 올라가 있다. | 판 번호와 내용이 어긋나는 것을 막아야 하지 않나? |
| B6 | ING-T-11 | `cli/ingest.py:128` | 어댑터 미선택이 SKIP인데 종료코드 1이라 실패와 구분이 안 된다. | 미선택은 rc 0(또는 별도 코드)이 맞지 않나? |
| B7 | ING-T-19 | `cli/ingest.py:190` | Ctrl-C(KeyboardInterrupt)가 `ingest_file`의 try 밖에서 나서 문서 단위 독립(C14) 밖으로 실행 전체가 중단된다. | 의도인가? |
| B8 | ING-T-25 | `cli/ingest.py:296` | adapter_mismatch도 인입 경로에서는 큐 kind `parse_failure` 1건으로만 남는다. 02 문서 · ingest_select 주석은 「큐 adapter_mismatch」라 적는다. | 큐 kind를 나눌지, 문서를 고칠지? |
| B9 | ING-T-40 | `core/build/ingest.py:85` | 같은 내용(doc_hash)이 다른 doc_id로 있으면 보류되는데, `ingest-file`에 `--allow-duplicate`가 없어 인입 명령으로 해제할 수 없다. | 인입 명령에 해제 옵션을 둘지? |
| B10 | ING-T-44 | `cli/ingest_screen.py:761` | 멈춤 문면 「판정 값 {n}/{total}」의 n은 호출 수인데 값 개수처럼 읽힌다. | 문면 수정? |
| B11 | ING-T-49 | `cli/ingest_screen.py:596` | 저장 뒤에는 q가 효과가 없는데 같은 [계속/멈춤] 물음을 낸다. 되돌림으로 오해할 수 있다. | 저장 뒤 물음을 빼거나 문구를 바꿀지? |
| B12 | BOOT-SEED-01 | `core/state/bootstrap.py:296` | 골격 없는 층은 registry.json · 스냅샷에 적히지 않는다(registration 값 무시). | 의도인가? |
| B13 | BOOT-SEED-09 | `core/state/bootstrap.py:260` | discover()에서 빠진 층의 스냅샷 항목을 지우지 않아, G4K · polarity.axis가 낡은 노드를 맞춤에 섞을 수 있다. | 빠진 층 정리를 넣을지? |
| B14 | BOOT-CAT-04 | `run.py:292` | common.json이 없을 때(첫 실행)는 카테고리 관문을 건너뛰고, 맞추기가 common.json을 쓴 뒤 problems로 멈춘다. 제안은 둘째 실행에서야 나온다. | 첫 실행에서도 같은 관문을 돌릴지? |
| B15 | BOOT-CAT-05 | `run.py:299` | 자리 판정(is_mock_home)과 모드 판정(use_mock)이 갈리면 mock 루트 + 실호출에서 bootstrap이 멈춘다. | 두 판정을 하나로 맞출지? |
| B16 | SCH-04 | `kit/gate_checks.py:47` | 등록 관문은 생성 시점 패키지 어휘(input_package.json layer_vocabulary)로 검사해서, 정보층이 바뀐 뒤 낡은 어휘로 통과할 수 있다. 재대조 · 사전 점검은 지금 어휘를 본다. | 등록 관문도 지금 어휘로 볼지? |
| B17 | REG-GEN (mock) | `cli/register/generate.py:241·572` | mock에서는 등록 초안을 fixture에서만 꺼내서, 새 doc_type 이름으로는 generate가 「부재 (D-10)」로 멈춘다. 표 엑셀은 `--use-basic`도 거절(분할 자명 아님)이라, 실LLM 없이는 새 표 양식 등록 흐름 전체를 시험할 길이 없다. | mock용 초안(예: 열 이름을 그대로 필드로 쓰는 최소 초안)을 둘지, 새 양식 시험은 실호출로만 할지? |

## C. 문서 · 주석 어긋남 (코드가 맞고 문서가 낡음 — 참고)

- `cli/ingest_select.py:85` 근처 · `cli/scan.py` 모듈 문서: 「유일 일치여도 자동 라우팅하지 않는다(P7)」 — 코드는 자동 선택한다(ING-T-08).
- `cli/ingest.py` 사용법 「기본 100」 — 실제는 손잡이 `coord_tag_cap`(ING-T-27).
- `parser/pipeline.py` `parse` 독스트링의 시트 역할 `"prose"` — 코드 어휘는 `read`.
- 구조도 · spec과 코드가 어긋나는 곳 전체 목록은 v2 Drive 보고 `18_원본흐름지도_점검보고_v1` 부록 A(01_등록_흐름 자동 고침 개수 8 → 실제 21, 「더 돌릴까」 기본값 [y/N] → 실제 [Y/n] 등).

## D. 요청 — v2 판단 통로 S2를 원본으로

S1(`--io json` · 묻는 자리 한 손)은 이미 원본 e37fedc(PR #210)에 있다. v2는 그 위에 **S2(묻는 자리마다 재료 · 선택지 · pick 답, `show grid`)**를 `cli/` 층에만 얹었다(core · parser 수정 0, 커밋 ae7c0d9 · 56bdfae · d2ca81c · 9116c9d · feae856 · 993a7bf · e39a930).
이것을 원본에 넣으면 이후 원본 변경을 v2에 반영할 때 다시 얹을 것이 없어 복사만으로 끝난다. 원본 회차에서 받을지 판단 부탁.
