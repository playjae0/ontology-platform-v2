"""원본 변경 대장 — 원본 ontology_system의 기준 커밋 이후 변경을 흐름 지도 줄에 대어 적는다(SYNC.md ②·③).

v2는 원본의 어느 한 커밋(기준, 지금 e37fedc)을 사본으로 따른다. 원본이 그 뒤로 바뀌면 이 도구가
  ② 원본 커밋마다 — 바뀐 파일, 커밋 글의 B번호 · hub 번호, 영향받는 흐름 지도 줄(줄이 바뀜 / 같은 함수가 바뀜),
     v2가 얹은 파일과 겹치는지
  ③ v2가 얹은 변경 — v2 루트(시스템 사본)에서 기준 커밋과 다른 파일, 그 파일을 바꾼 v2 커밋
을 `platform/docs/sync/ledger.json`에 쓰고, `platform/docs/SYNC.md`의 표 칸(표시 사이)을 다시 그린다.

흐름이 같은지 다른지는 정적으로 알 수 없다 — `--compare`를 주면 `branch_compare --base <대상 커밋>`을 돌려
(v2 = 지금 사본, 원본 = 대상 커밋) 같은/다른 시나리오와 줄을 대장에 함께 적는다. 원본 레포는 읽기만 한다(git log · show · archive).

    python3 platform/tools/sync_ledger.py                      # 기준 e37fedc → 원본 HEAD
    python3 platform/tools/sync_ledger.py --to 96978e9 --compare
    python3 platform/tools/sync_ledger.py --check              # 대장이 원본 HEAD까지 와 있는지(늦으면 rc 1)
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAT = HERE.parent
ROOT = PLAT.parent
sys.path.insert(0, str(HERE))
import flow_map  # noqa: E402

ORIG = Path(os.environ.get("ONTO_ORIGINAL_REPO", "/home/claude/playjae0/ontology_system"))
BASE = "e37fedc"
OUT = PLAT / "docs" / "sync" / "ledger.json"
SYNC_MD = PLAT / "docs" / "SYNC.md"
MARK = ("<!-- ledger:start -->", "<!-- ledger:end -->")
OWN = ("platform/",)                       # v2 자기 것 — 사본 비교에서 뺀다
TAG = re.compile(r"\b(B\d{2,4}|hub_\d+)\b")


def git(repo, *a):
    return subprocess.run(["git", "-c", "core.quotepath=false", "-C", str(repo), *a],
                          capture_output=True, text=True, check=True).stdout


def tree(repo, rev):
    out = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "-z", rev], capture_output=True, check=True).stdout
    t = {}
    for ent in out.split(b"\0"):
        if ent:
            meta, path = ent.split(b"\t", 1)
            t[path.decode()] = meta.split()[2].decode()
    return t


def show(rev, file):
    r = subprocess.run(["git", "-C", str(ORIG), "show", f"{rev}:{file}"], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def hunks(parent, sha):
    """파일 → 부모 쪽 바뀐 줄 구간 [(첫 줄, 끝 줄)] (-U0, 순수 추가는 그 자리 한 줄)."""
    out, cur = {}, None
    for ln in git(ORIG, "diff", "-U0", "--no-color", parent, sha).splitlines():
        if ln.startswith("--- "):
            cur = ln[6:] if ln.startswith("--- a/") else None
        elif ln.startswith("+++ ") and cur is None and ln.startswith("+++ b/"):
            cur = ln[6:]
            out.setdefault(cur, [])
        elif ln.startswith("@@") and cur:
            m = re.match(r"@@ -(\d+)(?:,(\d+))?", ln)
            a, n = int(m.group(1)), int(m.group(2) or 1)
            out.setdefault(cur, []).append((max(a, 1), max(a, 1) + max(n, 1) - 1))
    return out


def _funcs(src):
    try:
        mod = ast.parse(src)
    except SyntaxError:
        return []
    return [(n.name, n.lineno, n.end_lineno) for n in ast.walk(mod) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def _find(lines, anchor, near):
    hit = [i + 1 for i, l in enumerate(lines) if anchor and anchor in l]
    if not hit:
        return None
    return min(hit, key=lambda i: abs(i - (near or i)))


def affected(rev, changed):
    """원본 `rev` 사본에서 흐름 지도 근거가 바뀐 구간에 들면 그 줄. 줄 자체 = 「줄」, 근거를 품은 함수 안 = 「함수」."""
    hit = {}
    cache = {}
    for r in flow_map.rows():
        for c in r.get("code") or []:
            f = c["file"]
            if f not in changed:
                continue
            if f not in cache:
                src = show(rev, f)
                cache[f] = (src.splitlines(), _funcs(src)) if src is not None else (None, [])
            lines, funcs = cache[f]
            if lines is None:
                hit.setdefault(r["id"], "파일 없음")
                continue
            at = _find(lines, (c.get("anchor") or "").strip(), c.get("line"))
            if at is None:
                continue
            spans = changed[f]
            if any(a <= at <= b for a, b in spans):
                hit[r["id"]] = "줄"
                continue
            inside = [(s, e) for name, s, e in funcs if s <= at <= e and (not c.get("func") or name == c.get("func"))]
            if inside and any(s <= b and a <= e for s, e in inside for a, b in spans):
                hit.setdefault(r["id"], "함수")
    return dict(sorted(hit.items()))


def v2_changes(base):
    """v2 루트(platform/ 밖)에서 원본 기준 커밋과 다른 파일 · 그 파일을 바꾼 v2 커밋."""
    v, o = tree(ROOT, "HEAD"), tree(ORIG, base)
    files = sorted(f for f in v if not f.startswith(OWN) and o.get(f) != v[f])
    gone = sorted(f for f in o if f not in v and not f.startswith(OWN))
    commits, eq = {}, base_equal(o)
    if files:
        rng = ["HEAD", f"^{eq}"] if eq else ["HEAD"]
        for ln in git(ROOT, "log", "--no-merges", "--format=%h\t%ad\t%s", "--date=short", *rng, "--", *files).splitlines():
            h, d, s = ln.split("\t", 2)
            fs = [f for f in git(ROOT, "show", "--name-only", "--format=", h).splitlines() if f in files]
            if fs:
                commits[h] = {"date": d, "subject": s, "files": fs}
    return {"files": [{"file": f, "kind": "추가" if f not in o else "변경"} for f in files], "removed": gone,
            "commits": commits, "base_equal": eq}


def base_equal(o):
    """v2 역사에서 루트(platform/ 밖)가 원본 기준 커밋과 똑같던 마지막 커밋 — 그 앞 커밋은 「얹은 변경」이 아니다."""
    want = {f: b for f, b in o.items() if not f.startswith(OWN)}
    for h in git(ROOT, "rev-list", "HEAD").split():
        t = {f: b for f, b in tree(ROOT, h).items() if not f.startswith(OWN)}
        if t == want:
            return git(ROOT, "rev-parse", "--short", h).strip()
    return None


def compare(to):
    """branch_compare --base to — v2(지금) 대 원본(to)의 시나리오별 같음/다름과 갈린 지도 줄."""
    tmp = Path(os.environ.get("TMPDIR", "/tmp")) / f"sync_bc_{to}.json"
    r = subprocess.run([sys.executable, str(HERE / "branch_compare.py"), "--base", to, "--out", str(tmp)],
                       capture_output=True, text=True, cwd=ROOT)
    res = {"rc": r.returncode, "tail": r.stdout.strip().splitlines()[-1:], "same": [], "diff": {}, "rows": []}
    dump = json.loads(tmp.read_text(encoding="utf-8")) if tmp.exists() else {}
    rows = set()
    for n, sides in dump.items():
        bad = []
        for x, y in zip(sides["원본"], sides["v2"]):
            if "rc" not in x:
                continue
            if x["rc"] != y["rc"] or x["needs"] != y["needs"] or x["snap"] != y["snap"]:
                bad.append(x["step"])
            d = {flow_map.rid(k) for k in set(x["trace"]["set"]) ^ set(y["trace"]["set"])}
            if d:
                bad.append(x["step"])
                rows |= d
        (res["diff"].__setitem__(n, sorted(set(bad))) if bad else res["same"].append(n))
    res["rows"] = sorted(rows)
    return res


def dump_ok(led):
    c = led.get("compare") or {}
    return bool(c.get("same") or c.get("diff"))


def build(base, to, do_compare):
    v2 = v2_changes(base)
    touched = {f["file"] for f in v2["files"]}
    rows = []
    for ln in git(ORIG, "log", "--reverse", "--no-merges", "--format=%h\t%ad\t%s%x00%b%x01", "--date=short", f"{base}..{to}").split("\x01"):
        ln = ln.strip("\n")
        if not ln:
            continue
        head, body = ln.split("\x00", 1)
        h, d, s = head.split("\t", 2)
        stat = [l.split("\t") for l in git(ORIG, "show", "--numstat", "--format=", h).splitlines() if l]
        files = [{"file": p, "add": a, "del": dl} for a, dl, p in stat]
        ch = hunks(f"{h}^", h)
        rows.append({
            "commit": h, "date": d, "subject": s, "tags": sorted(set(TAG.findall(s + " " + body))),
            "files": files, "rows": affected(f"{h}^", ch),
            "overlap_v2": sorted(f["file"] for f in files if f["file"] in touched),
            "code": any(f["file"].endswith(".py") for f in files),
            "flow": "미확인", "applied": "안 함 — 당시 기준 유지(12-15 사용자)",
        })
    led = {"base": git(ORIG, "rev-parse", "--short", base).strip(), "checked": git(ORIG, "rev-parse", "--short", to).strip(),
           "original": rows, "v2": v2}
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if do_compare:
        led["compare"] = compare(led["checked"])
    elif old.get("checked") == led["checked"] and old.get("compare"):
        led["compare"] = old["compare"]          # 같은 원본 커밋의 지난 대조를 이어 쓴다(v2 루트가 바뀌었으면 --compare로 다시)
    if led.get("compare"):
        diff_rows = set(led["compare"]["rows"])
        for o in rows:
            if o["rows"]:
                bad = sorted(set(o["rows"]) & diff_rows)
                o["flow"] = ("다름 — " + ", ".join(bad)) if bad else ("같음(대조 시나리오 기준)" if dump_ok(led) else "미확인")
            elif not o["code"]:
                o["flow"] = "해당 없음(코드 변경 없음)"
            else:
                o["flow"] = "지도 줄 영향 없음"
    return led


def _c(x):
    return str(x).replace("|", "\\|").replace("\n", " ")


def render(led):
    o = [f"기준 원본 커밋 **{led['base']}** · 마지막으로 확인한 원본 커밋 **{led['checked']}** "
         f"(`python3 platform/tools/sync_ledger.py`로 다시 채운다)", "",
         "### ② 원본 변경 대장", "",
         "| 원본 커밋 | 날짜 | B번호 · hub | 내용 | 바뀐 파일 | 영향받는 지도 줄 | v2 통로와 겹침 | 흐름 | 반영 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in led["original"]:
        fs = ", ".join(f"`{f['file']}` +{f['add']}/-{f['del']}" for f in r["files"][:6]) + (f" 외 {len(r['files']) - 6}" if len(r["files"]) > 6 else "")
        rw = ", ".join(f"{k}({v})" for k, v in r["rows"].items()) or "—"
        o.append(f"| {r['commit']} | {r['date']} | {', '.join(r['tags']) or '—'} | {_c(r['subject'][:70])} | {_c(fs) or '—'} | {_c(rw)} | "
                 f"{', '.join(f'`{x}`' for x in r['overlap_v2']) or '없음'} | {_c(r['flow'])} | {r['applied']} |")
    c = led.get("compare")
    if c:
        o += ["", f"대조(`branch_compare --base {led['checked']}`, v2 지금 대 원본 {led['checked']}): 같음 {len(c['same'])} 시나리오 · "
              f"다름 {len(c['diff'])} 시나리오" + (" — " + "; ".join(f"{k}: {', '.join(v)}" for k, v in c["diff"].items()) if c["diff"] else "")
              + (f" · 갈린 지도 줄 {', '.join(c['rows'])}" if c["rows"] else "")]
    o += ["", "「줄」 = 지도 근거 줄이 바뀜, 「함수」 = 근거를 품은 함수의 다른 줄이 바뀜.", "",
          "### ③ v2가 얹은 변경 (v2 루트에서 기준 커밋과 다른 파일)", "",
          "| v2 커밋 | 날짜 | 내용 | 파일 |", "|---|---|---|---|"]
    for h, c in led["v2"]["commits"].items():
        o.append(f"| {h} | {c['date']} | {_c(c['subject'][:80])} | {_c(', '.join(f'`{f}`' for f in c['files'][:8]))}{' 외 ' + str(len(c['files']) - 8) if len(c['files']) > 8 else ''} |")
    n = len(led["v2"]["files"])
    eq = led["v2"].get("base_equal")
    if eq:
        o += ["", f"v2 루트가 원본 기준 커밋과 똑같던 마지막 v2 커밋은 **{eq}** — 그 뒤 커밋만 「얹은 변경」으로 센다."]
    o += ["", f"다른 파일 {n}개(추가 {sum(f['kind'] == '추가' for f in led['v2']['files'])}) · 지운 파일 {len(led['v2']['removed'])}개. 전체 목록은 `platform/docs/sync/ledger.json`."]
    return "\n".join(o)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--to", default="HEAD")
    ap.add_argument("--compare", action="store_true", help="branch_compare --base <to>로 흐름 같음/다름까지")
    ap.add_argument("--render", action="store_true", help="대장 JSON에서 SYNC.md 표만 다시 그림")
    ap.add_argument("--check", action="store_true", help="대장의 마지막 확인 커밋이 원본 --to와 같은지")
    a = ap.parse_args(argv)
    if a.check:
        led = json.loads(OUT.read_text(encoding="utf-8"))
        now = git(ORIG, "rev-parse", "--short", a.to).strip()
        ok = led["checked"] == now
        print(f"[sync_ledger] 대장 {led['checked']} · 원본 {now} — {'맞음' if ok else '늦음(다시 채우기)'}")
        return 0 if ok else 1
    if a.render:
        led = json.loads(OUT.read_text(encoding="utf-8"))
    else:
        led = build(a.base, a.to, a.compare)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(led, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if SYNC_MD.exists():
        t = SYNC_MD.read_text(encoding="utf-8")
        i, j = t.find(MARK[0]), t.find(MARK[1])
        if i >= 0 and j > i:
            SYNC_MD.write_text(t[:i + len(MARK[0])] + "\n" + render(led) + "\n" + t[j:], encoding="utf-8")
    print(f"[sync_ledger] {led['base']} → {led['checked']} · 원본 커밋 {len(led['original'])} · "
          f"영향 줄 {len({k for r in led['original'] for k in r['rows']})} · v2 얹은 파일 {len(led['v2']['files'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
