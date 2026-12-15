# -*- coding: utf-8 -*-
"""지저분한 표 표본(흐름 지도 점검 — 헤더 구간) — 레포 표본 IPQC01을 **위 · 옆만** 바꾼 사본 + 그 표본의 가짜 생성 답 + 답 책.

열 위치(A~P)와 데이터 값은 IPQC01 그대로라 레포 참조 어댑터(kit/참조어댑터/ipqc.py)의 열 짝이 맞는다. 바꾸는 것은 헤더 · 그 위 · 데이터 첫 행뿐.

- IPQC01_h35d8.xlsx — **헤더 3~5행 · 데이터 8행부터**(사용자 질문 그대로): 3행 묶음(병합) · 4행 이름 · 5행 단위 · 6행 작성 기준 메모 · 7행 빈 행
- IPQC01_title5h.xlsx — 제목 · 결재란(작성/검토/승인 칸 병합)이 1~4행 · **5~6행 병합 2단 헤더**(한 단 열은 세로 병합) · 데이터 7행부터
- IPQC01_blankhead.xlsx — IPQC01 + Q열 **머리 빈칸**인데 값이 든 열(측정값)

가짜 답(answers/*.py · *.json — 참조 어댑터의 expects 몇 값만 바꿈) · 답 책(books/messy_*.json). **모든 답은 가짜다** — LLM이 이렇게 답한다는
근거가 아니라, 원본의 헤더 갈래(G26 · 헤더 범위 물음 · 지시 told · enforce)를 조건대로 세우려고 둔 것이다.

    python platform/precards/make_messy.py
"""
import copy
import json
import re
from pathlib import Path

import openpyxl
from openpyxl.worksheet.cell_range import CellRange

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SRC = ROOT / "tests/fixtures/raw/IPQC01.xlsx"
REF = ROOT / "kit/참조어댑터/ipqc"
GROUP = [("A", "D", "공정 정보"), ("E", "J", "검사 기준"), ("K", "K", "적용"), ("L", "N", "기록"), ("O", "P", "참고")]
UNIT = {"G": "단위 포함", "M": "YYYY-MM-DD hh:mm"}


def _shift(ws, at, n):
    """`at`행부터 n행 내린다(openpyxl insert_rows는 병합을 옮기지 않는다 — 풀고 다시 건다)."""
    merged = [str(m) for m in ws.merged_cells.ranges]
    for m in merged:
        ws.unmerge_cells(m)
    ws.insert_rows(at, n)
    for m in merged:
        r = CellRange(m)
        if r.min_row >= at:
            r.shift(row_shift=n)
        ws.merge_cells(r.coord)


def h35d8():
    wb = openpyxl.load_workbook(SRC)
    ws = wb.active
    names = [ws.cell(3, c).value for c in range(1, 17)]
    _shift(ws, 4, 4)                                   # 데이터를 4행 내린다 → 8행부터 · 3행은 묶음으로 덮고 이름은 4행에
    for a, b, g in GROUP:
        ws[f"{a}3"] = g
        if a != b:
            ws.merge_cells(f"{a}3:{b}3")
    for c, v in enumerate(names, 1):
        ws.cell(4, c, v)
    for col, u in UNIT.items():
        ws[f"{col}5"] = u
    ws["A6"] = "※ 작성 기준: 공정검사 표준 QS-07 · 측정값은 단위 행 기준"
    return wb


def title5h():
    wb = openpyxl.load_workbook(SRC)
    ws = wb.active
    names = [ws.cell(3, c).value for c in range(1, 17)]
    _shift(ws, 3, 3)                                   # 원본 3행(이름)이 6행 · 데이터 7행부터
    for m in [str(x) for x in ws.merged_cells.ranges if x.min_row <= 2]:
        ws.unmerge_cells(m)
    ws["A1"] = "공정검사성적서 — 조립공정"
    ws.merge_cells("A1:L2")
    for i, k in enumerate(("작성", "검토", "승인")):     # 결재란 — M~O 열 1행 이름 · 2~3행 서명 칸(병합)
        col = "MNO"[i]
        ws[f"{col}1"] = k
        ws.merge_cells(f"{col}2:{col}3")
    ws["A3"] = None
    ws["A4"] = ("양식번호: QF-IPQC-01(Rev.2)    승인: 2026-01-10    페이지: 1/1    적용모델(기본): M1    작성부서: 조립품질팀")
    ws.merge_cells("A4:P4")
    for a, b, g in GROUP:                              # 5행 묶음 · 6행 이름 — 묶음이 한 열이면 5~6행 세로 병합(한 단 열)
        ws[f"{a}5"] = g
        if a != b:
            ws.merge_cells(f"{a}5:{b}5")
    for c, v in enumerate(names, 1):
        ws.cell(6, c, v)
    ws["K6"] = None
    ws["K5"] = "적용모델"
    ws.merge_cells("K5:K6")
    return wb


def blankhead():
    wb = openpyxl.load_workbook(SRC)
    ws = wb.active
    for r in range(4, ws.max_row + 1):
        if ws.cell(r, 6).value not in (None, ""):
            ws.cell(r, 17, round(0.05 * (r % 7) + 0.1, 2))   # Q열 — 머리(3행)는 비우고 값만
    return wb


def answer(name, **exp):
    """참조 어댑터에서 expects 값만 바꾼 가짜 생성 답 — (answers/<이름>.py, .json)."""
    src = REF.with_suffix(".py").read_text(encoding="utf-8")
    note = ("# 가짜 답(흐름 지도 점검 — 녹화 뒤 진짜 답으로 재확인) — kit/참조어댑터/ipqc.py에서 expects "
            + " · ".join(f"{k}={v!r}" for k, v in exp.items()) + "만 바꿨다\n")
    for k, v in exp.items():
        val = json.dumps(v, ensure_ascii=False)
        if re.search(rf'"{k}":', src):
            src = re.sub(rf'("{k}":\s*)([^\n]+?),\n', lambda m: f"{m[1]}{val},\n", src, count=1)
        else:
            src = src.replace('"expects": {\n', f'"expects": {{\n        "{k}": {val},\n', 1)
    lines = src.splitlines(keepends=True)
    out = HERE / "answers" / f"{name}.py"
    out.write_text(lines[0] + note + "".join(lines[1:]), encoding="utf-8")
    (HERE / "answers" / f"{name}.json").write_text(REF.with_suffix(".json").read_text(encoding="utf-8"), encoding="utf-8")
    return [f"platform/precards/answers/{name}.py", f"platform/precards/answers/{name}.json"]


def book(name, first, regen=None, note=""):
    base = json.loads((HERE / "books" / "header_range.json").read_text(encoding="utf-8"))[1:]   # 둘째부터 = 일반 답(mock 꼴 · 판정 · 추출)
    head = {"tag": "generate", "contains": "doc_type\\\": \\\"ipqc", "$note": "가짜 답(녹화 뒤 진짜 답으로 재확인) — " + note,
            "answer": {"$py": "generate", "args": {"first": first, "regen": regen or first}}}
    (HERE / "books" / f"{name}.json").write_text(json.dumps([head] + base, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


LABELS_35 = None


def main():
    (HERE / "docs").mkdir(exist_ok=True)
    for fn, f in (("IPQC01_h35d8", h35d8), ("IPQC01_title5h", title5h), ("IPQC01_blankhead", blankhead)):
        f().save(HERE / "docs" / f"{fn}.xlsx")
    # 헤더 3~5행 표본 — ① 생성 답이 이름 행 하나(4)만 헤더로 · 데이터 5행으로 짚는다(사람이 「헤더는 3~5행 · 데이터는 8행부터」로 고칠 자리)
    a = answer("ipqc_h35_one", header_row=4, data_start_row=5)
    book("messy_h35_one", a, note="헤더 3~5행 표본에 header_row 4 · data_start_row 5(이름 행 하나만) — 사람 지시로 범위를 고치는 갈래")
    # ② 생성 답이 묶음 행 하나(3)만 헤더로 → 매핑한 열 이름이 서지 않아 G26 → 헤더 범위 물음(또는 후보 하나)
    a = answer("ipqc_h35_group", header_row=3, data_start_row=4)
    book("messy_h35_group", a, note="헤더 3~5행 표본에 header_row 3(묶음 행) — G26 · 헤더 범위 갈래")
    # 제목 · 결재란 · 5~6행 2단 헤더 — 생성 답이 6행(이름 행)만 짚는다(K열은 5~6 세로 병합이라 6행이 비어 보인다)
    a = answer("ipqc_t5h_one", header_row=6, data_start_row=7, context_default_cell="A4")
    book("messy_t5h_one", a, note="제목 · 결재란 · 5~6행 2단 헤더 표본에 header_row 6(이름 행) — 세로 병합 열(K) 이름이 6행에서 비는 갈래")
    # 머리 빈칸 열 — 생성 답은 IPQC01과 같다(Q열을 모른다)
    a = answer("ipqc_blankhead", header_row=3, data_start_row=4)
    book("messy_blankhead", a, note="머리 빈칸 Q열 표본 — 참조 어댑터 그대로(Q열을 읽지 않음) · 남는 열 물음이 서는지")
    print("만듦 —", *sorted(p.name for p in (HERE / "docs").glob("IPQC01_*.xlsx")))


if __name__ == "__main__":
    main()
