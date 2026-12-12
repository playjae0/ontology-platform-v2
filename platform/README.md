# platform

작업대 화면과 서버(P0·P6·P7)를 둔다. 시스템은 루트의 사본을 `--io json` 판단 통로로 실행한다.

- 합격 기준: Drive `03_시안_작업대_1판.html`의 조작이 CP01 mock으로 동작하는가
- 시스템 사본 규칙: 루트 `SYSTEM_BASE.md`

## 첫 데모 — 판단 한 자리 끝까지 (인입 · 골격 칸 처분)

필요한 것: **Python 3.10 이상**(3.11 권장) · `openpyxl`(원본 격자를 읽는다). Node · WSL은 필요 없다.
서버는 표준 라이브러리만 쓰고 pty · /proc에 기대지 않아 Windows(PowerShell)에서 그대로 돈다.

Windows (PowerShell, VS Code 터미널):

```
git clone https://github.com/playjae0/ontology-platform-v2.git
cd ontology-platform-v2
git checkout claude/v2-demo-gate
py -3.11 -m venv .venv            # py가 없으면: python -m venv .venv
.venv\Scripts\Activate.ps1        # 막히면: Set-ExecutionPolicy -Scope Process Bypass
python -m pip install openpyxl
python platform/backend/system_server.py --open
```

macOS · Linux: 같은 순서에서 `python3 -m venv .venv` · `source .venv/bin/activate`.

브라우저에서 http://127.0.0.1:8765 를 연다. 띄울 때마다 임시 자리에 새 mock 세계를 만든다
(`tests/fixtures` 사본 · `init --fresh --all` · `bootstrap`). 레포와 운영 상태 폴더에는 쓰지 않는다.

화면에서 하는 것:
1. 왼쪽에 원본 엑셀 격자가 뜬다(`run.py show grid CP01.xlsx --json` · 병합 · 굵게 · 채움 색).
2. 「인입 시작」 → 시스템이 `ingest-file CP01.xlsx --allow-mock --step --io json --by 작업대`로 돈다.
3. 단계 관문(아직 화면 재료가 없는 자리)은 접힌 상자와 계속 · 멈춤 단추로 답한다.
4. 골격 칸 처분 물음이 뜨면 원본 R14행이 빨강 테두리로 켜지고, 오른쪽에 판단 재료 · 골격 나무가 뜬다.
   - 「그대로 연결」 · 「새로 만들기」 · 「버리기(사유)」 · 「건너뛰기」 · 「다시 판단」 단추
   - 골격 나무의 노드를 누르면 「같은 것으로(m n)」, 「+ 아래에 새로」는 그 밑에 새 공정(k n)
   - 말 칸에 쓰면 시스템이 해석한다(mock은 해석하지 않고 다시 묻는다)
5. 처분 요약에서 계속 → 나머지 관문 → 인입 끝. R14행에 처분 결과 꼬리표가 남는다.

API(화면이 쓰는 것): `GET /api/grid` · `GET /api/state?since=<판>&wait=<초>`(오래 기다리는 GET) ·
`POST /api/start` · `POST /api/answer {"need", "say"|"pick"}` · `POST /api/reset`.
작업 기록은 작업 자리의 `worklog.jsonl`(명령 · 문서 · 사람 · need→답 쌍).

선택: `--port` · `--host` · `--by <이름>` · `--doc <파일>`.
