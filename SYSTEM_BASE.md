# 시스템 사본 기준

| 항목 | 값 |
|---|---|
| 원본 레포 | playjae0/ontology_system |
| 원본 커밋 | c30abd7 (Merge pull request #209) |
| 이 레포의 사본 커밋 | 705739f — 원본 c30abd7과 트리 동일 |
| 얹은 변경 | S1 판단 통로(원본 e37fedc, 원본 PR #210과 트리 동일) · S2 첫 자리(인입 골격 칸 처분의 재료·선택지·pick 답, `show grid`) |

## 사본 규칙

1. `core/`, `parser/`는 사본 커밋(705739f)과 같아야 한다. 통로와 재료 내보내기는 `cli/` 층에서만 한다.
   검사: `python platform/tools/system_guard.py` (PR마다 GitHub Actions가 돌린다).
2. 통로 변경(S1·S2 …)은 회차마다 커밋을 나눈다. 시스템이 완성되면 새 원본 커밋 위에 같은 변경을 다시 얹는다.
3. 다시 얹은 뒤 `python tools/io_compare.py --base <새 사본 커밋>`으로 원본과 같은 결과인지 확인한다.

## 구조

- 레포 루트: 시스템 사본. 원본과 같은 경로라서 `tools/close.py`, `doctor.py`, `tools/io_compare.py`가 그대로 돈다.
- `platform/`: 화면과 서버(P0·P6·P7). 합격 기준은 Drive `03_시안_작업대_1판.html`의 조작이다.
