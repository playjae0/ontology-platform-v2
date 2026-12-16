# 시스템 사본 기준

| 항목 | 값 |
|---|---|
| 원본 레포 | playjae0/ontology_system |
| 원본 커밋 | 05b65d8 (Merge pull request #216 — B252까지) |
| 이 레포의 반영 커밋 | e691d81 — 원본 e37fedc..05b65d8 변경분을 얹음. core·parser·kit·run.py는 원본 05b65d8과 같다 |
| 처음 사본 | 705739f — 원본 c30abd7과 트리 동일(S1은 원본 e37fedc로 들어감) |
| 얹은 변경 | S2 판단 통로(`cli/` 묻는 자리의 재료·선택지·pick 답, `show grid`) · `platform/` |

## 사본 규칙

1. `core/`, `parser/`는 원본 커밋(05b65d8)과 같아야 한다. 통로와 재료 내보내기는 `cli/` 층에서만 한다.
   검사: `python platform/tools/system_guard.py` (PR마다 GitHub Actions가 돌린다).
2. 통로 변경(S1·S2 …)은 회차마다 커밋을 나눈다. 시스템이 완성되면 새 원본 커밋 위에 같은 변경을 다시 얹는다.
3. 다시 얹은 뒤 `python tools/io_compare.py --base <원본 커밋>`으로 원본과 같은 결과인지 확인한다(원본 커밋을 로컬에 fetch해 둔다 — `git fetch <원본 경로> main:refs/remotes/orig/main`).

## 구조

- 레포 루트: 시스템 사본. 원본과 같은 경로라서 `tools/close.py`, `doctor.py`, `tools/io_compare.py`가 그대로 돈다.
- `platform/`: 화면과 서버(P0·P6·P7). 합격 기준은 Drive `03_시안_작업대_1판.html`의 조작이다.
