> **옛 기록이다(2026-12-29에 옮김).** 여기 나오는 옛 작업대(`system_server.py`, `web/wb`, `precards`, 비교와 녹화 도구)는 지웠다. 꺼내 보려면 `git show d842404f:<경로>`. 지금 상태는 `platform/STATUS.md`다.

# platform

작업대 화면과 서버(P0·P6·P7)를 둔다. 시스템은 루트의 사본을 `--io json` 판단 통로로 실행한다.

- 합격 기준: Drive `03_시안_작업대_1판.html`의 조작이 CP01 mock으로 동작하는가
- 시스템 사본 규칙: 루트 `SYSTEM_BASE.md`
- 진행 현황: [`STATUS.md`](STATUS.md) · 판정 기준: [`docs/00_판정기준.md`](docs/00_판정기준.md)
- 설치 조건 · 인터넷 없는 설치 · 사전 점검 · API 설정 · 녹화: [`docs/20_반입_실행_안내.md`](docs/20_반입_실행_안내.md)

## 작업대 실행 — 판단 자리를 화면에서 끝까지

필요한 것: **Python 3.10 이상**(3.11 권장) · `openpyxl`(원본 격자를 읽는다). Node · WSL은 필요 없다.
서버는 표준 라이브러리만 쓰고 pty · /proc에 기대지 않아 Windows(PowerShell)에서 그대로 돈다.
LLM은 부르지 않는다(mock · `USE_MOCK=1`을 서버가 건다).

Windows (PowerShell, VS Code 터미널):

```
git clone https://github.com/playjae0/ontology-platform-v2.git
cd ontology-platform-v2              # main 그대로. 이미 받아 두었으면: git checkout main; git pull
py -3.11 -m venv .venv            # py가 없으면: python -m venv .venv
.venv\Scripts\Activate.ps1        # 막히면: Set-ExecutionPolicy -Scope Process Bypass
python -m pip install -r platform/requirements-lock.txt   # 최소 설치는 openpyxl 하나
python platform/tools/precheck.py --quick                  # 사전 점검(결과: platform/precheck_*.txt)
python platform/backend/system_server.py --open
```

macOS · Linux: 같은 순서에서 `python3 -m venv .venv` · `source .venv/bin/activate`.

브라우저에서 http://127.0.0.1:8765 를 연다. 흐름을 시작할 때마다 임시 자리에 새 mock 세계를 만든다
(`tests/fixtures` 사본 · `init --fresh --all` · `bootstrap` · 흐름의 준비). 레포와 운영 상태 폴더에는 쓰지 않는다.

### 화면

- **문서함**(첫 화면): 흐름 목록 — 기능(인입 · 등록 · 준비) · 문서 · 그 흐름이 지나는 판단 자리. 흐름 옆 「고르기」 → 위 상자의 「시작」. 위 상자는 그 흐름이 돌릴 명령을 글로 보인다.
- **왼쪽 원본 보기**: 형식마다 다르다 — 엑셀은 격자(병합 · 굵게 · 채움 색), docx는 문단 · 표, pptx는 슬라이드 · 도형 글, pdf는 쪽 글.
  판단 재료가 가리키는 행 · 문단 · 슬라이드에 빨강 테두리가 켜진다.
- **오른쪽 판단 카드**: 자리마다 재료(단계 예고 · 처분 표 · 사람 후보 · 문서 좌표 제안 · 시트 역할 · 덱 구조 · 쓰기 전 판정 · 상한 · 그룹 · 판정 중간)와
  단추(시스템이 내준 선택지 그대로). 말 칸이 있는 자리는 글로도 답한다. 재료가 없는 자리는 접힌 화면 줄과 기본 단추.
- 아래 **화면 줄**: 시스템이 터미널에 찍었을 줄 그대로.

### 작업대 — 한 문서로: 문서 고르기 → 초안 → 검토(행 · 열 ↔ 필드) → 등록 확정 → 인입 → 결과

서버를 켜면 첫 흐름은 **wb_reg**(IPQC01)다. 머리띠의 **진행 목록**(지난 단계 ✔ · 지금 ● · 남은 것)과 그 아래 **안내 한 줄**
(하는 일 · 지금 정할 것 · 정하면 바뀌는 것 · 다음)이 단계마다 바뀐다.

| 단계 | 화면에서 하는 것 | 시스템 명령 |
|---|---|---|
| 1 문서 고르기 | 문서함에서 흐름 고르기 → 「시작」 | — |
| 2 초안 만들기 | 기다린다. 첫 초안이 관문 G13 · G14 FAIL → 시스템이 스스로 재생성 → PASS | `register generate ipqc process IPQC01.xlsx` |
| 3 검토 | 행 번호 클릭(헤더 끝 · 데이터 시작) · **열 머리 클릭 → 스키마 필드 메뉴** · 「이 지시로 다시 돌리기」 · 시스템이 읽은 결과 ✔/✗ · 시스템이 받은 상태(관문 · 대장 · 스키마 · 확정) | `register review ipqc --instruct "<필드>는 <열>열 · …"` |
| 4 등록 확정 | 「등록 확정」(관문을 다 넘어야 켜진다) | `register confirm ipqc` |
| 5 인입 | 「같은 문서 인입 시작」 → 걸음 카드 · 쓰기 전 판정 · 셀 판정 색 | `ingest-file IPQC01.xlsx --doc-type ipqc --step` |
| 6 결과 | 셀 클릭 → 노드 · 근거 · 관계, 오른쪽 아래 작은 그래프 | — |

**열 ↔ 스키마 필드**: 열 머리 꼬리표는 위에서부터 원본 헤더 · **필드** · 역할 · 카테고리다(점선 = 아직 보내지 않은 고름).
열 머리를 누르면 메뉴가 뜬다 — 이 형식 스키마의 필드(블록 process_coord 포함) · 구조 필드 · 다른 등록 형식의 필드(참고) · 새 필드 · 필드 없이 역할만.
필드를 고르면 그 필드가 원래 있던 열과 맞바꾼다. 오른쪽 아래 **정보층 스키마 패널**은 층 카테고리(정의문은 마우스를 올리면) · 부모 관계 ·
이 형식의 필드 ↔ 열(열 판정 대장 기준) · 빈 필드 · 필드 없는 열을 보이고, 패널 줄과 열 머리를 누르면 서로 강조된다.

mock에서 못 하는 것(메뉴에 꺼진 채 이유가 붙는다): 이름에 빈칸이 있는 필드(「부적합 조치」 · 「관련 표준문서」 — mock 지시 해석이 못 읽는다),
다른 형식의 필드 · 새 필드(재생성 = LLM 몫), 「안 읽음」(변형 등록 자리 몫).

**mock 재생성 답**: mock은 재생성 판마다 `fixtures/adapters/ipqc_rev<N>.py`를 찾고 없으면 첫 초안(관문 G13 · G14 FAIL)으로 돌아간다.
작업대는 **임시 세계의 fixture 사본에만** 레포 `kit/참조어댑터/ipqc.py · ipqc.json`(같은 초안의 규약 10 전환본 — 산출 바이트 동일)을 1~30판 답으로 둔다
(`flows.MOCK_REGEN`). 레포 · core · 원본 사본은 그대로다.

**wb_ing**(골격 칸 처분 예시 — CP01, 이미 등록된 형식 cp): 공정 색 띠 · 상동(〃) 겹침 · 골격 칸 처분(원본 행 강조 + 골격 나무 클릭)을 보는 흐름이다.
IPQC01은 33행이 모두 골격에 맞아 처분 카드가 뜨지 않으므로 이 예시는 CP01로 남긴다.

판단 카드는 위에 쉬운 말 요약(번호 붙은 문장)만 보이고, 신호값 · 경로 · 시스템 화면 줄은 「상세 보기 (개발용)」 안에 있다.
요약 문장을 누르면 같은 번호의 상세가 열리고 강조된다.

클릭 확인 차례(작업대):

1. 서버를 켜고 「시작」 → 진행 목록이 「3 검토」에 오고, 열 머리 꼬리표에 필드 · 역할 · 카테고리가 보이는지(E = 검사설비 · entity · Unit).
2. 오른쪽 아래 스키마 패널에서 「검사설비」 줄을 누르면 격자의 E열이 강조되는지, 열 머리 **L**을 누르면 패널의 「검사자」 줄이 강조되는지.
3. L열 메뉴에서 「성적서번호」 → 보낼 지시가 「성적서번호는 L열 · 검사자는 N열」(맞바꿈)인지, **O** 머리 → 「필드 없이 역할만」의 meta.
4. 「이 지시로 다시 돌리기」 → 「✔ 필드 성적서번호 → L열 — 받아 적용 · 열 판정 대장 L열 = 성적서번호 ✔」와 「시스템이 받은 상태」를 본다.
5. 「등록 확정」 → 「✔ 등록 확정」 → 「같은 문서 인입 시작」 → 걸음 카드마다 「계속」 → 결과에서 셀 하나를 누른다.
6. 문서함 → **wb_ing** → 「시작」으로 골격 칸 처분 예시(CP01)를 본다.

### 흐름 — 인입

| 흐름 | 문서 | 지나는 판단 자리 |
|---|---|---|
| cp01 | CP01.xlsx | 단계 · 골격 칸 처분 · 판정 예고 · 공정 그룹 · 쓰기 전 판정 |
| cp01_mid | CP01.xlsx | 판정 중간 멈춤(10호출마다) |
| pfmea | PFMEA01.xlsx | 단계 · 골격 칸 처분 · 보류 노드(모두에?) · 쓰기 전 판정 |
| coord | 노칭_CP01.xlsx | 문서 좌표 제안 |
| mix | MIX01.xlsx | 시트 역할 |
| mix_step | MIX01.xlsx `--step` | 시트 역할 · 시트 구조 · 목차 노드화(뒤 둘은 실호출 경로에서만 선다 — `--probe`로 띄울 때) |
| rfq | RFQ01.xlsx | 단계 · 사람 후보 · 쓰기 전 판정 |
| doc01 · doc02 | DOC01/02.docx | 단계 · 추출 예고(doc02) · 사람 후보 · 쓰기 전 판정 |
| ppt | PPT_basic.pptx | 단계 · 사람 후보 · 쓰기 전 판정 |
| deck · interpret | 시험 덱(pptx, `tests/fixtures/make_ppt`) | 덱 구조 고치기 · 추출 예고 · 쪽 해석 확인 |
| toc · toc_cap | TOC01.xlsx | 렌즈 예고 · 렌즈 호출 상한 |

mock으로 닿지 않는 인입 자리 넷(구조 시트 · 구조 펼침 · 읽기 확인 · 개요 노드) 가운데 **구조 시트 · 개요 노드**는 실호출 탐침(아래)으로 `mix_step` 흐름에서 서고 자리 전용 카드가 있다. 구조 펼침(구조 시트에서 명령을 친 뒤)과 읽기 확인(쪽 캡처 — PyMuPDF 필요)은 아직 흐름이 없다.

### 흐름 — 등록

| 흐름 | 문서 | 지나는 판단 자리 |
|---|---|---|
| reg_form | FONT01.xlsx | 표인가 산문인가 |
| reg_basic | DOC01.docx | 고정 어댑터로 갈까 |
| reg_roles | RFQ01.xlsx | 시트 역할 · 고정 어댑터 |
| reg_rehearsal | DOC01.docx(검수) | 추출 리허설 켤까 |
| reg_interview | IPQC01.xlsx | 문답 — 질문 · 라운드 끝 교정 · 확정 요약 |
| reg_prior | IPQC01.xlsx | 이전 문답을 넣을까 · 문답 |
| reg_gate_more | CP01.xlsx(IPQC 양식) | 문답 · 관문 FAIL 뒤 더 돌릴까 |

문답이 있는 흐름 셋은 mock에 생성 답이 없어 관문에서 멈춘다(rc 1 · 화면 「흐름이 멈췄다」) — 문답 화면까지가 흐름이다.
mock으로 닿지 않는 등록 자리 넷(변형 이름 · 헤더 범위 · 안 읽은 열 · 좌표 LLM)은 카드만 있고 흐름이 없다.

### 흐름 — 준비(골격 확정)

| 흐름 | 문서 | 지나는 판단 자리 |
|---|---|---|
| prep_confirm | 없음(골격 seed) | 골격 확정 — 파생 대표 흐름 뷰 대조 |

json 통로는 지금 골격 확정을 받지 않는다(B255 — 「사람이 뷰를 봤다」를 통로로 받을지 결정 전). 화면은 흐름 뷰를 화면 줄로 보이고
거부 문면으로 멈춘다. 확정 카드(사실 줄 · 맞다 · 아니다)는 준비돼 있어 결정이 나면 거부 한 자리만 바뀐다.

### 클릭 확인 차례(PC)

1. 문서함 → **cp01** 고르기 → 시작: 단계 카드에서 계속 → 골격 칸 처분 카드에서 R14가 켜지는지 → 「그대로 연결」 → 끝까지 → 「흐름이 끝났다」.
2. **pfmea**: 처분 표의 행에서 골격 나무 노드를 눌러 같은 것으로(시나리오는 11번 「스태킹::비전검사」) → 보류 노드 카드에서 예.
3. **mix**: 시트 역할 카드에서 시트마다 역할을 고르고 보낸다(시나리오는 `1-3:ref 4:read`).
4. **doc02** · **ppt**: 왼쪽이 문단 · 슬라이드로 바뀌는지, 사람 후보 카드에서 고르기.
5. **deck**: 덱 구조 카드에서 말 칸에 `2 공정 노칭,스태킹` → 확정.
6. **toc_cap**: 렌즈 호출 상한 카드에서 예.
7. **reg_form**: 형태 카드에서 「산문」(「표」는 LLM 생성으로 가 mock에서 멈춘다).
8. **reg_interview**: 질문 카드에서 선택지 1 → 교정 칸에 `검사자는 I열` → 「진행」 → 확정 요약 카드에서 「맞다」, 결정 행의 「수정」 단추도 눌러 본다.
9. **reg_gate_more**: 흐름 상자의 안내대로 답하면 「더 돌릴까」 카드가 뜬다 → 「여기서 끝」.
10. **prep_confirm**: 왼쪽 「문서 없음」 · 화면 줄에 흐름 뷰 · 끝에 거부 문면과 터미널 다음 줄.
11. 끝 화면의 「새 세계에서 다시」 · 「문서함」, 위쪽 「문서함」 단추가 도는지.

API(화면이 쓰는 것): `GET /api/flows` · `POST /api/flow {"flow"}` · `GET /api/grid` ·
`GET /api/state?since=<판>&wait=<초>`(오래 기다리는 GET) · `POST /api/start` ·
`POST /api/answer {"need", "say"|"pick"}` · `POST /api/reset` ·
`POST /api/more {"kind":"instruct","text"}`(같은 세계에서 등록 지시 한 번 더) · `POST /api/more {"kind":"confirm"}` · `POST /api/more {"kind":"ingest"}`(같은 세계 · 같은 문서로 확정 · 인입) · `GET /api/ledger` · `GET /api/schema`(정보층 스키마 · 필드 ↔ 열) · `GET /api/parsed` · `GET /api/cells`(시스템 산출 파일을 읽기만 하는 보기).
작업 기록은 작업 자리의 `worklog.jsonl`(명령 · 문서 · 사람 · need→답 쌍).

선택: `--port` · `--host` · `--by <이름>` · `--flow <흐름 id>`(처음 고른 흐름, 기본 wb_reg).

### CLI와 같은가

`python tools/io_compare.py --base 705739f` — 원본 사본(TTY) · 지금(TTY) · 지금(json)이 같은 답에서 같은 상태로 끝나는지
시나리오(`tools/io_scenarios/`)마다 잰다.

`python platform/tools/path_compare.py` — **화면 경로와 CLI 경로가 단계마다 같은지**(같은 시나리오를 작업대 서버 API로 한 번, `run.py --io json`으로
한 번 돌려 단계마다 열 판정 · 등록 대장 · 스키마 · 인입 기록 · 판정표 · 층 그래프 정규형을 대조). 시나리오는 `platform/tools/path_scenarios/`
(IPQC01 생성 → 지시 → 확정 → 인입 · CP01 인입 · 덱 · 쪽 해석). CI: `.github/workflows/platform_checks.yml`.

### 내 파일로 돌리기 · 실호출 스위치

- 문서함의 「내 파일」 흐름: 엑셀 · PPT · Word · PDF를 올리고 → 형식 이름(내장 형식 또는 「새 이름…」) · 층을 고르고 → 시작 방법(등록부터 / 바로 인입)을 정한다.
  등록이면 generate → 지시(`review --instruct`) → 확정 → `ingest-file`을 화면에서 끝까지 판단한다. 검사: `node platform/tools/ui_any_check.cjs`.
- **mock 한계(원본 D-10)**: mock은 fixture에 있는 형식만 초안을 낸다. 새 형식은 generate에서 「부재」로 멈추고, 산문 엑셀 · PPT만 `--use-basic` 기본 어댑터로 간다.
- 실호출 스위치: `python platform/backend/system_server.py --live <llm.json>` — 기본 꺼짐. 켜 두면 화면 위 「LLM」 줄에서 mock ↔ 실호출을 바꾼다
  (원본 CLI의 실호출 경로 그대로 · `USE_MOCK=0` · `ONTO_CONFIG=<llm.json>`). 화면 위에 지금이 mock · 탐침 · 실호출 중 무엇인지 늘 보인다.
  이 환경에서는 가짜 주소로만 확인했다(`python platform/tools/live_switch_check.py`). 사내 PC 순서는 `docs/20` §6.5.
- 원본 변경 관리: `docs/SYNC.md` · `python platform/tools/sync_ledger.py [--compare] [--check]` · 허브 전달 목록 `docs/sync/hub_list.md`.
- 원본 흐름 지도: `docs/flow_map/`(296줄 · 닿음 265) · `python platform/tools/flow_map.py check`.

### 실호출 탐침 — 화면을 원본 실호출 경로로 띄우기(전송 0)

`python platform/backend/system_server.py --probe [--book <답 책.json>] [--tape <테이프 폴더>]`

- 화면 서버가 `USE_MOCK=0`으로 원본 CLI의 **실호출 경로**를 그대로 돈다. 실호출은 모두 `core/llm/gateway._post`로 모이므로
  `platform/tools/live_site/sitecustomize.py`가 그 한 곳을 가짜 응답기(`http://llm-live-probe.invalid/v1` — 이름이 풀리지 않음)로 바꾼다.
  **실제 LLM 전송 0건.** 답은 답 책(기본 `platform/tools/live_books/mock_equiv.json` — mock과 같은 뜻의 답) 또는 녹화 테이프(`--tape`)에서 온다.
- 세계 준비: 층 자산 복사 → `init --fresh --all --yes` → `bootstrap` → 내장 doc_type 대신 `cp_live` · `pfmea_live` 등록·확정
  (실호출 모드는 내장 이름 등록을 거부한다 — 원본 안건). 명령에서 `--allow-mock`을 떼고, PyMuPDF가 없으면 pptx · pdf 인입에 `--no-capture`를 붙인다(화면 줄에 남김).
- 명령 줄마다 보내기 직전 요청 전문이 작업 자리 `live/step<N>/requests.jsonl`에 남고 `GET /api/llm`의 `live`로 읽힌다.
  화면 오른쪽 아래 배지가 「실호출 경로 · 탐침(전송 0)」으로 바뀌고, 「상세 보기 → 탐침 — 가짜 응답기가 받은 요청 전문」에 태그 · 부른 자리 · 녹화 키 · 전문이 보인다.

`python platform/tools/path_compare.py`는 `"probe": true` 시나리오(`path_scenarios/probe_*.json`)에서 화면 경로와 CLI 경로를 **둘 다 탐침으로** 돌려
단계마다 rc · 물은 자리 · 산출물에 더해 **보내기 직전 요청**을 태그마다 순서대로 대조한다(녹화 키 = 모델 이름 뺀 요청 전문의 해시 ·
시각 · ULID · 임시 경로만 지움 + 부른 자리). `expect_tags`는 그 단계에서 불려야 할 태그, `expect_sites`는 화면에 서야 할 판단 자리다.

### LLM 지점

- 대조표: `platform/docs/10_LLM지점_대조표.md` — LLM 줄 21(호출 태그 20 + 지시 해석 1) · 판단 자리 33 · 단계 · 코드 위치 · 지시문 · mock 상태 · 화면 자리 · 검증.
- `python platform/tools/llm_points.py [--check]` — 코드에서 지점 · 태그 · 지시문 · 자리를 직접 세고 `platform/docs/llm_points.json`과 대조(CI).
- `python platform/tools/llm_reach.py` — io 시나리오 20개를 관측으로 돌려 mock에서 실제로 도는 LLM 줄을 센다 → `platform/docs/llm_reach.json`.
- 화면: 서버는 시스템 명령을 `platform/backend/llm_tap.py`로 감싸 돈다(관측만 · 값은 그대로 · 동치는 path_compare가 잰다).
  명령 줄마다 들어간 것 · 나온 것이 작업 자리 `llm/step<N>.jsonl`에 남고 `GET /api/llm`으로 읽힌다.
  판단 카드와 등록 칸의 「상세 보기 → LLM — 보낸 것 · 받은 것 · 시스템이 반영한 것」에 「mock: 미리 넣은 정답」 · 「mock: 고정 로직」 표시와 함께 보인다.
- 등록 「보낼 지시」는 편집 칸이다. 격자 클릭이 초안 줄을 쓰고, 사람이 고치거나 더 쓴 글을 **쓴 그대로** 보낸다.
  보낸 뒤 문장마다 ✔(받아 반영) · ✗(읽었지만 안 받음 · mock 해석 밖)을 단다.
- 화면 확인(jsdom · 브라우저 스크린숏 대역): `NODE_PATH=<jsdom 설치 폴더>/node_modules node platform/tools/ui_llm_check.cjs`.
