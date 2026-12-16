# -*- coding: utf-8 -*-
"""판단 자리 카드용 표본 — 레포 표본(tests/fixtures/raw)을 **한 군데만** 바꾼 사본을 만든다(새 내용 0 · 원본 표본은 그대로).

- IPQC01_extra.xlsx — IPQC01 끝에 열 하나(「비고」)를 더하고 공정명 한 칸(C32)을 골격에 없는 이름으로 → 등록된 ipqc와 헤더 하나 다름(register.variant 「새」) ·
  스키마에 없는 열(register.orphans) · 검수 리허설 좌표 미스(register.coord_llm — 실호출 경로에서만 묻는다)
- MIX01_twin.xlsx — MIX01에 「사양」 시트 사본 「사양(2)」를 더한다 → 힌트로 고친 반복 줄이 뒤 시트로 번질지(ingest.structure.spread)
- IPQC01_2head.xlsx — IPQC01 헤더 위에 묶음 행 하나를 끼운다(헤더 2행) → 헤더 끝이 사실로 안 갈림(register.header_range)
- PLAIN01.pptx — 공정 표기가 한 곳도 없는 덱(창작 3장 · 표 1 · 그림 1 — 레포 표본은 전부 공정 덱이라 사본으로는 못 만든다) →
  공정 자리를 화면에서 접는지(작업대 덱 구조 · 슬라이드 옆 · 관문 기록). 원본 동작은 그대로
- TWD01.pptx — 실무형 공정 덱(창작 10장 · 탭용접 미용착 불량 개선 · 표 3 · 그림 4 · 차트 2). 만들 때만 Pillow가 필요하다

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


def plain_deck():
    import io
    from pptx import Presentation
    from pptx.util import Inches
    import importlib.util
    spec = importlib.util.spec_from_file_location("make_ppt", ROOT / "tests/fixtures/make_ppt.py")
    mp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mp)
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[0])                       # 1 — 표지
    s.shapes.title.text, s.placeholders[1].text = "분기 운영 회의", "총무팀 · 3분기"
    s = prs.slides.add_slide(prs.slide_layouts[5])                       # 2 — 본문 + 표
    s.shapes.title.text = "교육 일정"
    s.shapes.add_textbox(Inches(0.5), Inches(1.4), Inches(8), Inches(0.5)).text_frame.text = "신규 입사자 안전 교육은 매월 첫째 주에 연다."
    tb = s.shapes.add_table(3, 2, Inches(0.5), Inches(2.2), Inches(5), Inches(1.2)).table
    for (r, c), v in {(0, 0): "과정", (0, 1): "시간", (1, 0): "안전 기초", (1, 1): "4시간", (2, 0): "보호구 착용", (2, 1): "2시간"}.items():
        tb.cell(r, c).text = v
    s = prs.slides.add_slide(prs.slide_layouts[5])                       # 3 — 본문 + 그림
    s.shapes.title.text = "사무 공간 배치"
    s.shapes.add_textbox(Inches(0.5), Inches(1.4), Inches(8), Inches(0.5)).text_frame.text = "회의실 두 곳을 3층으로 옮기고 휴게 공간을 넓힌다."
    s.shapes.add_picture(io.BytesIO(mp._png(rgb=(0x6A, 0x9F, 0x3C))), Inches(0.5), Inches(2.2), Inches(3), Inches(2.2))
    prs.save(OUT / "PLAIN01.pptx")


def _pic(kind):
    """덱 그림 — Pillow로 그린 도식(글자 0 · 글꼴 의존 0). 만들 때만 Pillow가 필요하다(덱 파일은 레포에 실린다)."""
    import io
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (640, 360), (250, 250, 250))
    d = ImageDraw.Draw(im)
    if kind == "flow":                                   # 공정 흐름 — 네 상자와 화살표, 셋째(탭용접)만 붉게
        for i, col in enumerate([(70, 120, 190)] * 2 + [(200, 70, 60), (70, 120, 190)]):
            x = 20 + i * 155
            d.rounded_rectangle([x, 140, x + 120, 220], 12, fill=col)
            if i < 3:
                d.polygon([(x + 125, 170), (x + 150, 180), (x + 125, 190)], fill=(90, 90, 90))
    elif kind == "burr":                                 # 전극 탭 가장자리 버 — 회색 판 끝의 톱니
        d.rectangle([60, 150, 460, 210], fill=(160, 160, 165))
        for k in range(8):
            d.polygon([(460, 150 + k * 7), (460 + 18 + (k % 3) * 10, 153 + k * 7), (460, 157 + k * 7)], fill=(120, 120, 125))
        d.ellipse([440, 110, 560, 250], outline=(200, 60, 60), width=4)
    elif kind in ("before", "after"):                    # 타발면 확대 — 전은 거친 끝, 후는 매끈한 끝
        d.rectangle([80, 60, 360, 300], fill=(150, 150, 155))
        if kind == "before":
            for k in range(24):
                d.polygon([(360, 60 + k * 10), (372 + (k * 7) % 15, 65 + k * 10), (360, 70 + k * 10)], fill=(110, 110, 115))
        else:
            d.rectangle([360, 60, 364, 300], fill=(130, 130, 135))
        d.rectangle([420, 120, 600, 240], outline=(60, 140, 80) if kind == "after" else (200, 60, 60), width=5)
    b = io.BytesIO()
    im.save(b, "PNG")
    b.seek(0)
    return b


def work_deck():
    """TWD01.pptx — 실무형 공정 덱(창작 10장 · 탭용접 미용착 불량 개선 보고). 표 3 · 그림 4 · 차트 2 · 공정 표기는 골격 이름과
    별칭(노칭 타발 · 비전검사 · main용접 · vision check · 탭 용접 …)이 섞여 있다 — 작업대 PPT 흐름을 실무 덱으로 보이려는 표본."""
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.util import Inches, Pt

    prs = Presentation()

    def page(title):
        s = prs.slides.add_slide(prs.slide_layouts[5])
        s.shapes.title.text = title
        t = s.shapes.title; t.left, t.top, t.width, t.height = Inches(0.5), Inches(0.25), Inches(9), Inches(0.9)     # 본문 상자와 겹치지 않게
        return s

    def text(s, x, y, w, h, body, size=16):
        tf = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        tf.word_wrap = True
        for i, line in enumerate(body.split("\n")):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.text = line
            para.font.size = Pt(size)

    def table(s, x, y, w, rows, size=12):
        t = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(0.38 * len(rows))).table
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                t.cell(r, c).text = v
                t.cell(r, c).text_frame.paragraphs[0].font.size = Pt(size)

    def chart(s, kind, cats, series, x, y, w, h, title):
        cd = CategoryChartData()
        cd.categories = cats
        for name, vals in series:
            cd.add_series(name, vals)
        ch = s.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
        ch.has_title = True
        ch.chart_title.text_frame.text = title
        ch.has_legend = len(series) > 1
        if ch.has_legend:
            ch.legend.position = XL_LEGEND_POSITION.BOTTOM
            ch.legend.include_in_layout = False

    s = prs.slides.add_slide(prs.slide_layouts[0])                                  # 1 표지
    s.shapes.title.text = "탭 용접 미용착 불량 개선 결과 보고"
    s.placeholders[1].text = "셀 조립1팀 · 2026년 11월 공정 회의"
    s = page("목차")                                                                # 2 목차
    text(s, 0.8, 1.6, 8, 3.5, "1. 배경 — 탭 용접 불량률 상승\n2. 공정 흐름과 불량 유형\n3. 원인 분석 — 노칭 버\n"
         "4. 개선 조치와 설비 변경\n5. 효과와 후속 계획", 20)
    s = page("배경 — 탭 용접 미용착 불량률 상승")                                      # 3 배경 + 선 차트
    text(s, 0.5, 1.3, 9, 0.9, "10월 2주차부터 탭용접 공정의 미용착 불량률이 0.8%에서 2.1%로 올랐다. "
         "같은 기간 노칭 금형 교체 주기가 늘어났다.")
    chart(s, XL_CHART_TYPE.LINE_MARKERS, ["W38", "W39", "W40", "W41", "W42", "W43", "W44", "W45"],
          [("미용착 불량률(%)", (0.8, 0.7, 0.9, 1.2, 1.6, 1.9, 2.1, 2.0))], 0.8, 2.3, 8.4, 4.4, "주차별 미용착 불량률(%)")
    s = page("조립 공정 흐름")                                                       # 4 흐름 + 그림
    text(s, 0.5, 1.3, 9, 0.6, "조립 공정은 노칭 → 스태킹 → 탭용접 → 패키징 순서로 진행된다.")
    s.shapes.add_picture(_pic("flow"), Inches(1.0), Inches(2.1), Inches(8), Inches(4.5))
    text(s, 0.5, 6.7, 9, 0.5, "※ 미용착은 탭용접의 main용접 단계에서 생기고 vision check에서 검출된다.", 12)
    s = page("불량 유형별 현황 (10월 2~4주)")                                          # 5 표
    text(s, 0.5, 1.3, 9, 0.6, "미용착이 전체 불량의 58%로 가장 많다.")
    table(s, 0.8, 2.1, 8.4, [["불량 유형", "건수", "비율", "검출 단계"], ["미용착", "412", "58%", "vision check"],
                             ["용접 버", "156", "22%", "vision check"], ["탭 접힘", "89", "13%", "pre vision"],
                             ["기타", "51", "7%", "-"]], 14)
    s = page("원인 분석 — 노칭 타발 버")                                              # 6 원인 + 그림 + 표
    text(s, 0.5, 1.3, 9, 1.0, "노칭 타발 금형이 마모되면 전극 탭 가장자리에 버가 생긴다. "
         "버가 있는 탭은 main용접에서 접촉 면적이 줄어 미용착으로 이어진다.")
    s.shapes.add_picture(_pic("burr"), Inches(0.5), Inches(2.6), Inches(4.6), Inches(2.6))
    table(s, 5.4, 2.6, 4.2, [["금형 사용 타수", "버 높이(μm)"], ["50만", "8"], ["100만", "15"], ["150만", "24"],
                             ["관리 기준", "15 이하"]], 12)
    s = page("개선 조치")                                                            # 7 조치 표
    table(s, 0.4, 1.5, 9.2, [["조치", "대상 공정", "담당", "완료"],
                             ["금형 교체 주기 150만 → 90만 타", "노칭 타발", "설비기술팀", "11/04"],
                             ["버 높이 판정 추가(15μm)", "노칭 비전검사", "품질팀", "11/08"],
                             ["가압력 상향 0.30 → 0.35 MPa", "main용접", "공정기술팀", "11/11"],
                             ["미용착 판정 기준 재설정", "vision check", "품질팀", "11/15"]], 13)
    text(s, 0.4, 4.0, 9.2, 0.8, "네 조치 모두 11월 중순까지 끝냈고, 금형 교체 주기는 공정 표준서 개정 대기다.", 14)
    s = page("설비 변경 전·후 — 노칭 타발면")                                          # 8 전/후 그림
    text(s, 0.6, 1.3, 4, 0.5, "변경 전 (150만 타 금형)", 14)
    text(s, 5.2, 1.3, 4, 0.5, "변경 후 (새 금형 · 90만 타 교체)", 14)
    s.shapes.add_picture(_pic("before"), Inches(0.6), Inches(1.9), Inches(4.2), Inches(2.4))
    s.shapes.add_picture(_pic("after"), Inches(5.2), Inches(1.9), Inches(4.2), Inches(2.4))
    text(s, 0.6, 4.6, 8.8, 0.8, "노칭 타발 금형을 새 금형으로 바꾸고 비전검사에 버 높이 판정을 넣었다. 타발면 끝의 거친 부분이 사라졌다.", 14)
    s = page("개선 효과")                                                            # 9 막대 차트
    text(s, 0.5, 1.3, 9, 0.6, "개선 후 2주간 미용착 불량률은 2.1%에서 0.6%로 내려갔다.")
    chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, ["미용착", "용접 버", "탭 접힘"],
          [("개선 전(%)", (2.1, 0.8, 0.5)), ("개선 후(%)", (0.6, 0.5, 0.4))], 0.8, 2.1, 8.4, 4.6, "불량 유형별 불량률 전·후(%)")
    s = page("후속 계획")                                                            # 10 후속
    text(s, 0.6, 1.5, 8.8, 3.0, "• 금형 교체 주기 90만 타를 공정 표준서에 반영한다(12월).\n"
         "• 스태킹 적층 정렬 불량과 버의 관계를 추가로 확인한다.\n"
         "• 패키징 사이드 실링 영향은 1월에 검토한다.", 18)
    prs.save(OUT / "TWD01.pptx")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    extra()
    two_head()
    twin()
    plain_deck()
    work_deck()
    print("만듦 —", *sorted(p.name for p in OUT.glob("*.xlsx")), *sorted(p.name for p in OUT.glob("*.pptx")))
