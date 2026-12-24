# -*- coding: utf-8 -*-
"""사내 LLM API로 시험 문제를 풀게 하고, 보낸 것과 받은 답을 저장하고, 정답과 비교한다.

    python loop.py talk --src <레포 폴더> --out <레포 밖 폴더> --note "고친 것 한 줄"
    python loop.py read --src <레포 폴더> --out <레포 밖 폴더>      # 최신 원본의 표 등록 코드가 있어야 한다(0회차 뒤)

늘 USE_MOCK=0으로 부른다. 부르는 자리는 레포의 core/llm/gateway.py이고, 설정도 거기 것을 그대로 쓴다.
한 바퀴의 결과는 <out>/<talk|read>/<번호>/ 에 남는다.
  calls.jsonl  부른 것마다 한 줄: 보낸 요청 전문, 받은 원문, 걸린 시간, 오류 (키와 주소는 남기지 않는다)
  result.json  문제·회차별 답과 항목별 맞고 틀림
  summary.md   맞은 수, 흔들린 것, 틀린 것과 차이, 마지막으로 남긴 바퀴와의 비교
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("what", choices=["talk", "read"])
ap.add_argument("--src", required=True, help="core/가 있는 레포 폴더")
ap.add_argument("--out", required=True, help="결과를 둘 폴더. git 레포 안이면 멈춘다")
ap.add_argument("--n", type=int, default=3, help="문제마다 부르는 횟수")
ap.add_argument("--problems", help="문제 파일(기본: talk.json · read.json)")
ap.add_argument("--prompt", default=str(HERE / "prompt_talk.md"), help="말 알아듣기 지시문")
ap.add_argument("--point", default="generate", help="말 알아듣기를 부를 지점(지점별 모델 설정을 따른다)")
ap.add_argument("--only", help="이 id의 문제만. 비교 기준으로 쓰지 않는다")
ap.add_argument("--note", default="", help="이번 바퀴에 고친 것")
a = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows 콘솔

src, out = Path(a.src).resolve(), Path(a.out).resolve()
if any((p / ".git").exists() for p in (out, *out.parents)):
    sys.exit(f"결과 폴더가 git 레포 안이다: {out}\n답에 문서 내용이 들어가므로 레포 밖 폴더를 준다.")
problems = json.loads(Path(a.problems or HERE / f"{a.what}.json").read_text(encoding="utf-8"))
prompt_file = Path(a.prompt).resolve()

os.environ["USE_MOCK"] = "0"                       # 모의 답으로 재지 않는다. 레포를 import하기 전에 정한다
sys.path.insert(0, str(src))
os.chdir(src)
from core.llm import gateway  # noqa: E402

root = out / a.what
root.mkdir(parents=True, exist_ok=True)
before = sorted(p for p in root.iterdir() if p.name.isdigit() and (p / "result.json").exists())
here = root / f"{max([int(p.name) for p in root.iterdir() if p.name.isdigit()], default=0) + 1:02d}"
here.mkdir()
now = {}                                           # 지금 푸는 문제와 회차(기록에 붙는다)
calls = (here / "calls.jsonl").open("w", encoding="utf-8")
_send = gateway._post


def send(url, payload, key, timeout):
    """gateway가 HTTP를 보내는 한 자리를 감싼다. 재시도도 한 줄씩 남는다."""
    t, row = time.time(), {**now, "보낸 것": payload}
    try:
        row["받은 것"] = _send(url, payload, key, timeout)
        return row["받은 것"]
    except Exception as e:
        row["오류"] = f"{type(e).__name__}: {e}"
        raise
    finally:
        row["초"] = round(time.time() - t, 2)
        calls.write(json.dumps(row, ensure_ascii=False) + "\n")
        calls.flush()
        now["마지막"] = row


gateway._post = send


def why_unread():
    """답을 못 쓴 까닭을 원문에서 짚는다. 지시문이 아니라 읽는 코드의 문제일 수 있다."""
    row = now.get("마지막") or {}
    try:
        text = row["받은 것"]["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return row.get("오류", "답이 없다")
    if not text.strip():
        return "빈 답"
    if text.lstrip().startswith("```"):
        return "코드 울타리(```)로 감싼 답"
    try:
        json.loads(text)
        return "JSON이지만 정한 형식과 다름"
    except ValueError:
        return "JSON이 아님"


# ── 말 알아듣기 ──────────────────────────────────────────────────────────
S, I = {"type": "string"}, {"type": ["integer", "null"]}
obj = lambda p: {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}
arr = lambda x: {"type": "array", "items": x}
CHANGE = obj({"op": {"type": "string", "enum": ["col", "rows", "skip", "keep"]}, "col": S, "as": S, "to": S, "blank": S, "why": S,
              "header": I, "start": I, "end": I, "rows": arr({"type": "integer"}), "on": {"type": ["boolean", "null"]}, "check": S})
SUGGEST = obj({"text": S, "changes": arr(CHANGE)})
ANSWER = obj({"understood": S, "kind": {"type": "string", "enum": ["change", "ask", "answer", "cannot", "undo"]}, "changes": arr(CHANGE),
              "question": S, "options": arr(obj({"label": S, "changes": arr(CHANGE)})), "answer": S,
              "evidence": arr(obj({"cell": S, "quote": S})), "left": arr(obj({"quote": S, "why": S})),
              "suggest": {"anyOf": [SUGGEST, {"type": "null"}]}})


def cells(scene):
    """장면에 적힌 원문 표 → {칸: 글자}. 인용이 원문 그대로인지 보는 데 쓴다."""
    got = {}
    for n, line in re.findall(r"^(\d+): (.*)$", scene, re.M):
        for part in line.split(" | "):
            c, _, v = part.partition("=")
            got[f"{c}{n}"] = v
    return got


def talk(p):
    scene = problems["장면"][p["장면"]]
    user = f"{scene}\n[사람이 지금 고른 곳] {p['고른 곳']}\n[사람의 말] {p['말']}\n"
    ans = gateway.chat([{"role": "system", "content": prompt_file.read_text(encoding="utf-8")}, {"role": "user", "content": user}],
                       json_schema=ANSWER, point=a.point)
    e, res, table = p["정답"], {}, cells(scene)
    res["종류"] = (ans["kind"] in e["종류"], f"{'·'.join(e['종류'])}여야 하는데 {ans['kind']}")
    for w in e.get("꼭 있을 변경", []):
        near = [c for c in ans["changes"] if c["op"] == w["op"] and c.get("col") == w.get("col", c.get("col"))]
        res["변경 " + (w.get("col") or w["op"])] = (any(all(c.get(k) == v for k, v in w.items()) for c in near),
                                                  f"{w} 가 있어야 하는데 {[{k: c.get(k) for k in w} for c in near] or '없음'}")
    if "건드려도 되는 열" in e:
        extra = sorted({c["col"] for c in ans["changes"] if c["op"] == "col"} - set(e["건드려도 되는 열"])
                       | {c["op"] for c in ans["changes"] if c["op"] != "col" and not any(w["op"] == c["op"] for w in e["꼭 있을 변경"])})
        res["다른 곳 안 건드림"] = (not extra, f"말하지 않은 곳을 바꿈: {extra}")
    if e.get("바꾸지 않음"):
        res["바꾸지 않음"] = (not ans["changes"], f"바꿀 것이 {len(ans['changes'])}개 있음")
    if e.get("보기 최소"):
        res["보기"] = (len(ans["options"]) >= e["보기 최소"], f"보기 {len(ans['options'])}개")
    wrong = [x for x in ans["evidence"] if not x["quote"] or x["quote"] not in table.get(x["cell"], "")]
    res["인용"] = (not wrong and len(ans["evidence"]) >= e.get("인용 최소", 0),
                 f"원문에 없는 인용 {wrong}" if wrong else f"인용 {len(ans['evidence'])}개")
    return ans, res


# ── 문서 읽기 ────────────────────────────────────────────────────────────
def read(p):
    try:
        from cli.register import table as T
        from cli.register.samples import Sheet
    except ImportError as e:
        sys.exit(f"표 등록 코드가 없다({e}). 가이드 7장의 0회차에서 최신 원본을 가져온 뒤에 돌린다.")
    doc, log = Path(p["문서"]), io.StringIO()
    with contextlib.redirect_stdout(log):
        raw, bind = T.sample_raw(doc, None, p["이름"], p["층"])
        sheet = Sheet(raw, bind=bind)
        desk = T.Desk(p["이름"], p["층"], sheet, doc, [], None, True, False, None, doc.stem, [], {}, [])
        ans, schema, bad, _m, blocks, _props, _first = T._round(desk, None)
    e, res = p["정답"], {}
    col = {x["field"]: x["col"] for x in ans["columns"] if x["field"]}
    field = {c: f for f, c in col.items()}
    skipped = {x["col"] for x in ans["unread"]}
    h, d = ans["header"], ans["data"]
    res["헤더"] = ([h["from"], h["to"]] == e["헤더"], f"{e['헤더']}여야 하는데 {[h['from'], h['to']]}")
    res["데이터"] = ([d["start"], d["end"]] == e["데이터"], f"{e['데이터']}여야 하는데 {[d['start'], d['end']]}")
    for c, want in e["열"].items():
        f = field.get(c)
        spec = schema["fields"].get(f) or {}
        got = {"읽지 않음": True} if c in skipped or not f else {"필드": f} if "필드" in want else \
            {k: v for k, v in (("역할", spec.get("role")), ("종류", spec.get("category")),
                               ("붙는 열", col.get(spec.get("attach_to_field")))) if k in want}
        res[f"열 {c}"] = (got == want, f"{want}여야 하는데 {got}")
    blank = {x["field"]: x["meaning"] for x in ans["blank"]}
    for c, want in e["빈 칸"].items():
        res[f"빈 칸 {c}"] = (blank.get(field.get(c)) == want, f"{want}이어야 하는데 {blank.get(field.get(c))}")
    side = lambda x: col.get(str(x).lstrip("@"), x)
    edges = [[side(x["from"]), x["relation"], side(x["to"])] for x in schema["edges"]]
    for want in e["관계"]:
        res["관계 " + " ".join(want)] = (want in edges, f"나온 관계 {edges}")
    extra = [x for x in edges if x not in e["관계"]]
    res["남는 관계 없음"] = (not extra, f"정답에 없는 관계 {extra}")
    return {"답": ans, "스키마": schema, "어긋남": [str(x) for x in bad], "막음": [b.get("code") for b in blocks]}, res


# ── 한 바퀴 ─────────────────────────────────────────────────────────────
solve, rows, t0 = {"talk": talk, "read": read}[a.what], [], time.time()
todo = [p for p in problems["문제"] if not a.only or p["id"] == a.only]
for p in todo:
    for i in range(1, a.n + 1):
        now.clear()
        now.update({"문제": p["id"], "회": i})
        try:
            ans, res = solve(p)
            row = {"문제": p["id"], "회": i, "맞음": all(ok for ok, _w in res.values()),
                   "항목": {k: ok for k, (ok, _w) in res.items()}, "차이": {k: w for k, (ok, w) in res.items() if not ok}, "답": ans}
        except (gateway.NotConfigured, gateway.SchemaError) as e:
            sys.exit(f"설정이나 형식 문제라 멈춘다: {e}")
        except Exception as e:                      # 답을 못 받은 것도 결과다. 틀린 것으로 세고 까닭을 남긴다
            row = {"문제": p["id"], "회": i, "맞음": False, "항목": {"답 받기": False},
                   "차이": {"답 받기": f"{why_unread()} ({type(e).__name__}: {str(e)[:200]})"}, "답": None}
        rows.append(row)
        print(("맞음 " if row["맞음"] else "틀림 ") + f"{p['id']} {i}/{a.n}" + ("" if row["맞음"] else f"  {row['차이']}")[:300], flush=True)
calls.close()

hits = {p["id"]: sum(r["맞음"] for r in rows if r["문제"] == p["id"]) for p in todo}
items = {}
for r in rows:
    for k, ok in r["항목"].items():
        items.setdefault(f"{r['문제']} / {k}", []).append(ok)
full = {k: all(v) and len(v) == a.n for k, v in items.items()}
stamp = hashlib.sha256(prompt_file.read_bytes()).hexdigest()[:10] if a.what == "talk" else ""
mine = {"고친 것": a.note, "문제 수": len(todo), "횟수": a.n, "늘 맞은 문제": sum(v == a.n for v in hits.values()), "맞은 횟수": hits,
        "늘 맞은 항목": full, "지시문": stamp, "초": round(time.time() - t0, 1), "답": rows}

lines = [f"# {a.what} {here.name}번째 바퀴", "", f"- 고친 것: {a.note or '(적지 않음)'}",
         f"- 늘 맞은 문제 {mine['늘 맞은 문제']}/{len(todo)} · 늘 맞은 항목 {sum(full.values())}/{len(full)} (문제마다 {a.n}번)", ""]
# 견주는 상대는 바로 앞이 아니라 마지막으로 「남긴다」고 한 바퀴다. 되돌린 바퀴와 견주면 나빠진 것이 가려진다
done = [json.loads((p / "result.json").read_text(encoding="utf-8")) for p in before]
last = next((x for x in reversed(done) if x["판정"] in ("출발점", "남긴다")), None)
if a.only:
    mine["판정"] = "일부만 돌림"
elif not last:
    mine["판정"] = "출발점"
else:
    old = last["늘 맞은 항목"]
    # 답을 못 받은 문제는 항목이 없다. 늘 맞던 항목이 사라진 것도 새로 틀린 것이다
    lost = [k for k, ok in old.items() if ok and not full.get(k)]
    won = [k for k, ok in full.items() if ok and not old.get(k)]
    mine["판정"] = "남긴다" if won and not lost and mine["늘 맞은 문제"] >= last["늘 맞은 문제"] else "되돌린다"
    lines += [f"- 마지막으로 남긴 바퀴와 비교: 새로 맞은 항목 {len(won)} · 새로 틀린 항목 {len(lost)} → **{mine['판정']}**",
              *[f"  - 새로 맞음: {k}" for k in won], *[f"  - 새로 틀림: {k}" for k in lost], ""]
(here / "result.json").write_text(json.dumps(mine, ensure_ascii=False, indent=1), encoding="utf-8")
bad = [r for r in rows if not r["맞음"]]
if bad:
    lines += ["## 틀린 답", ""]
    for pid in dict.fromkeys(r["문제"] for r in bad):
        lines.append(f"- **{pid}** {hits[pid]}/{a.n} 맞음" + (" (답이 흔들림)" if hits[pid] else ""))
        lines += [f"  - {r['회']}번째 {k}: {w}" for r in bad if r["문제"] == pid for k, w in r["차이"].items()]
        lines.append("  - 원인: (재료를 못 봤다 / 지시문이 모호하다 / 답을 읽는 코드가 틀렸다 / 모델이 못 한다)")
(here / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n" + "\n".join(lines[:12]) + f"\n\n전문: {here / 'summary.md'}")
