# platform

작업대 화면과 서버(P0·P6·P7)를 둔다. 시스템은 루트의 사본을 `--io json` 판단 통로로 실행한다.

- 합격 기준: Drive `03_시안_작업대_1판.html`의 조작이 CP01 mock으로 동작하는가
- 시스템 사본 규칙: 루트 `SYSTEM_BASE.md`

## 작업대 실행 — 판단 자리를 화면에서 끝까지

필요한 것: **Python 3.10 이상**(3.11 권장) · `openpyxl`(원본 격자를 읽는다). Node · WSL은 필요 없다.
서버는 표준 라이브러리만 쓰고 pty · /proc에 기대지 않아 Windows(PowerShell)에서 그대로 돈다.
LLM은 부르지 않는다(mock · `USE_MOCK=1`을 서버가 건다).

Windows (PowerShell, VS Code 터미널):

```
git clone https://github.com/playjae0/ontology-platform-v2.git
cd ontology-platform-v2
git checkout claude/v2-prep-sites
py -3.11 -m venv .venv            # py가 없으면: python -m venv .venv
.venv\Scripts\Activate.ps1        # 막히면: Set-ExecutionPolicy -Scope Process Bypass
python -m pip install openpyxl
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

### 흐름 — 인입

| 흐름 | 문서 | 지나는 판단 자리 |
|---|---|---|
| cp01 | CP01.xlsx | 단계 · 골격 칸 처분 · 판정 예고 · 공정 그룹 · 쓰기 전 판정 |
| cp01_mid | CP01.xlsx | 판정 중간 멈춤(10호출마다) |
| pfmea | PFMEA01.xlsx | 단계 · 골격 칸 처분 · 보류 노드(모두에?) · 쓰기 전 판정 |
| coord | 노칭_CP01.xlsx | 문서 좌표 제안 |
| mix | MIX01.xlsx | 시트 역할 |
| rfq | RFQ01.xlsx | 단계 · 사람 후보 · 쓰기 전 판정 |
| doc01 · doc02 | DOC01/02.docx | 단계 · 추출 예고(doc02) · 사람 후보 · 쓰기 전 판정 |
| ppt | PPT_basic.pptx | 단계 · 사람 후보 · 쓰기 전 판정 |
| deck · interpret | 시험 덱(pptx, `tests/fixtures/make_ppt`) | 덱 구조 고치기 · 추출 예고 · 쪽 해석 확인 |
| toc · toc_cap | TOC01.xlsx | 렌즈 예고 · 렌즈 호출 상한 |

mock으로 닿지 않는 인입 자리 넷(구조 시트 · 구조 펼침 · 읽기 확인 · 개요 노드)은 카드만 있고 흐름이 없다.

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

API(화면이 쓰는 것): `GET /api/flows` · `POST /api/flow {"id"}` · `GET /api/grid` ·
`GET /api/state?since=<판>&wait=<초>`(오래 기다리는 GET) · `POST /api/start` ·
`POST /api/answer {"need", "say"|"pick"}` · `POST /api/reset`.
작업 기록은 작업 자리의 `worklog.jsonl`(명령 · 문서 · 사람 · need→답 쌍).

선택: `--port` · `--host` · `--by <이름>` · `--flow <흐름 id>`(처음 고른 흐름).

### CLI와 같은가

`python tools/io_compare.py --base 705739f` — 원본 사본(TTY) · 지금(TTY) · 지금(json)이 같은 답에서 같은 상태로 끝나는지
시나리오(`tools/io_scenarios/`)마다 잰다.
