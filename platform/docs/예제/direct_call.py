# 터미널 문답 없이 원본 함수를 직접 부르는 예. 모의 답으로만 돈다.
# 준비와 실행 방법은 가이드 부록 E. 사용: python direct_call.py <원본 사본 폴더> <빈 상태 폴더>
import contextlib, io, json, os, sys
from pathlib import Path

src, state = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
os.environ.update(USE_MOCK="1", ONTO_MOCK_HOME=str(state))   # 원본을 import하기 전에 정한다
sys.path.insert(0, str(src)); os.chdir(src)
log = io.StringIO()                                          # 원본이 찍는 글은 화면이 아니라 기록으로

from cli.register import blocks as BL, table as T
from cli.register.samples import Sheet

DOC = Path("tests/fixtures/raw/CP01.xlsx")

# 1. 초안
with contextlib.redirect_stdout(log):
    raw, bind = T.sample_raw(DOC, None, "newcp", "process")
    sheet = Sheet(raw, bind=bind)
    desk = T.Desk("newcp", "process", sheet, DOC, [], None, True, False, None, "CP01", [], {}, [])
    ans, schema, bad, m, blocks, props, _first = T._round(desk, None)
print("초안: 막는 것", len(blocks), "· 읽는 열", sum(map(bool, m["columns"].values())), "· 관계", len(schema["edges"]))


# 2. 사람의 클릭을 LLM 없이 반영. 앞 초안(ans, schema)은 그대로 남아 되돌릴 수 있다
def edit(title, patch):
    a2, s2 = BL.apply(ans, schema, patch, True)
    m2, b2 = desk.check(a2, s2)
    lines = [t for _n, t in T.diff_lines(m, m2, sheet) + BL.schema_diff(schema, s2)]
    print(f"{title}: 막는 것 {len(b2)} · 바뀐 것 {lines}")


edit("열 빼기", {"unread": ["측정방법"]})
edit("관계 빼기", {"edge": (schema["edges"][1], None)})
edit("두 열 바꾸기", {"swap": ["설비", "관리항목"]})        # 틀린 답인데 검사는 막지 못한다

# 3. 확정 → 4. 읽기 → 5. 그래프에 넣기
with contextlib.redirect_stdout(log):
    T.confirm("newcp", "process", m, schema, "시험", DOC)
    from cli.ingest_select import select
    from cli.parse import run_parse
    from core.build.entry import finalize, run_document
    sel = select(str(DOC), "newcp", None, None)
    parsed, _out = run_parse(str(sel["adapter"]), sel["doc_id"], str(DOC))
    result, _metrics, _x = run_document(parsed.envelope, routing=sel["basis"])
    finalize()
g = json.loads((state / "data/process/graph.json").read_text(encoding="utf-8"))
print("읽은 행", len(parsed.envelope["records"]), "· 넣기", result.status, "· 노드", len(g["nodes"]), "· 관계", len(g["edges"]))
