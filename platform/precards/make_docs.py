# -*- coding: utf-8 -*-
"""판단 자리 카드용 표본 — 레포 표본(tests/fixtures/raw)을 **한 군데만** 바꾼 사본을 만든다(새 내용 0 · 원본 표본은 그대로).

- IPQC01_extra.xlsx — IPQC01 끝에 열 하나(「비고」)를 더하고 공정명 한 칸(C32)을 골격에 없는 이름으로 → 등록된 ipqc와 헤더 하나 다름(register.variant 「새」) ·
  스키마에 없는 열(register.orphans) · 검수 리허설 좌표 미스(register.coord_llm — 실호출 경로에서만 묻는다)
- MIX01_twin.xlsx — MIX01에 「사양」 시트 사본 「사양(2)」를 더한다 → 힌트로 고친 반복 줄이 뒤 시트로 번질지(ingest.structure.spread)
- IPQC01_2head.xlsx — IPQC01 헤더 위에 묶음 행 하나를 끼운다(헤더 2행) → 헤더 끝이 사실로 안 갈림(register.header_range)

    python platform/precards/make_docs.py        # 같은 바이트가 나오는지는 보지 않는다(xlsx 시각 · 열 너비) — 셀 값만 같으면 된다
"""
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "tests/fixtures/raw/IPQC01.xlsx"
OUT = Path(__file__).resolve().parent / "docs"


def extra():
    wb = openpyxl.load_workbook(SRC)
    ws = wb.active
    c = ws.max_column + 1
    ws.cell(3, c, "비고")
    for r in range(4, ws.max_row + 1):
        if any(ws.cell(r, k).value not in (None, "") for k in range(1, c)):
            ws.cell(r, c, "특이사항 없음" if r % 2 else "재검 1회")
    ws["C32"] = "레이저 마킹"                          # 골격에 없는 공정 이름 하나(병합 C32:C33의 첫 칸) → 검수 리허설 좌표 미스(register.coord_llm)
    wb.save(OUT / "IPQC01_extra.xlsx")


GROUP = {1: "공정 정보", 2: "공정 정보", 3: "공정 정보", 4: "공정 정보", 5: "검사 기준", 6: "검사 기준", 7: "검사 기준",
         8: "검사 기준", 9: "검사 기준", 10: "검사 기준", 11: "적용", 12: "기록", 13: "기록", 14: "기록"}


def two_head():
    wb = openpyxl.load_workbook(SRC)
    ws = wb.active
    merged = [str(m) for m in ws.merged_cells.ranges]
    for m in merged:                                  # openpyxl insert_rows는 병합을 옮기지 않는다 — 풀고 한 행 아래로 다시 건다
        ws.unmerge_cells(m)
    ws.insert_rows(3)
    from openpyxl.worksheet.cell_range import CellRange
    for m in merged:
        r = CellRange(m)
        if r.min_row >= 3:
            r.shift(row_shift=1)
        ws.merge_cells(r.coord)
    for c in range(1, ws.max_column + 1):
        ws.cell(3, c, GROUP.get(c, "기타"))           # 병합하지 않는다 — 병합이면 코드가 헤더 끝을 가른다(preflight.header_candidate)
    wb.save(OUT / "IPQC01_2head.xlsx")


def twin():
    """MIX01 「사양」 시트를 한 장 더(「사양(2)」 — 같은 글 줄) → 한 시트의 힌트가 반복 줄 처분을 바꾸면 뒤 시트로 번질지 묻는다(ingest.structure.spread)."""
    wb = openpyxl.load_workbook(ROOT / "tests/fixtures/raw/MIX01.xlsx")
    wb.copy_worksheet(wb["사양"]).title = "사양(2)"
    wb.save(OUT / "MIX01_twin.xlsx")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    extra()
    two_head()
    twin()
    print("만듦 —", *sorted(p.name for p in OUT.glob("*.xlsx")))
