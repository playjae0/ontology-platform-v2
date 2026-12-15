# -*- coding: utf-8 -*-
"""**원본 ↔ v2 조건 갈래 대조** — 화면이 일으키지 않는 갈래(정보층 선언 변경 → bootstrap → 인입 영향 · CLI 옵션 · 실패 길)를
같은 층 선언 변경 · 같은 명령 · 같은 답으로 두 사본에서 돌려
단계마다 종료 코드 · 묻는 자리 · 상태(정규형) · **닿은 지도 줄(조건 갈래)**이 같은지 잰다.

    python platform/tools/branch_compare.py                    # platform/tools/branch_scenarios/*.json (schema_* = 정보층 · cli_* = CLI 갈래) 전부
    python platform/tools/branch_compare.py cat_add_one        # 하나만
    python platform/tools/branch_compare.py --keep             # 임시 자리를 남긴다

두 사본:
- **원본** — 원본 레포(playjae0/ontology_system)의 기준 커밋(`--base`, 기본 e37fedc)을 `git archive`로 임시 자리에 푼 것(원본 레포는 읽기만).
- **v2** — 이 레포의 루트(시스템 사본 + 판단 통로)를 임시 자리에 복사한 것(platform/ · .git 제외).

매 사본은 제 임시 mock 루트에서 `init --fresh --all`로 시작하고, 시나리오의 `steps`를 차례로 돈다:
  `{"run": [argv…], "say": [답…]}` — `--io json --by 시험`으로 돌리며 need마다 다음 답(떨어지면 EOF)
  `{"run": [argv…], "plain": true}` — 통로 없이 표준 입력을 닫고(비대화형 — 배치 · CI가 치는 길) 돌린다
  `{"edit": "layers/<층>/config.json", "path": ["categories"], "put": [이름, 정의문] | "remove" | "set" | "append" | "delete"}` — 상태 루트의 층 파일을 고친다
  `{"copy": "tests/fixtures/raw/X.xlsx", "to": "x.xlsx"}` — 표본을 `{GEN}` 자리로
  `{"write": "layers/common.draft.json", "text": "{}"}` · `{"unlink": "layers/process/skeleton.json"}` — 상태 루트의 파일 하나를 쓰거나 치운다
지도 줄 대조는 흐름 추적기(`flow_trace`)를 두 사본에 같이 걸고, 사본마다 제 코드로 지은 색인을 쓴다(줄 번호는 anchor로 다시 찾는다).
원본에서 anchor를 못 찾는 줄(판단 통로가 바꾼 자리)은 대조에서 빼고 그 수를 적는다.
종료 코드 0 = 모두 같음 · 1 = 다름.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from tools.io_compare import _delta, drive_json, snapshot  # noqa: E402
import flow_map  # noqa: E402

SCEN = HERE / "branch_scenarios"
ORIG = Path(os.environ.get("ONTO_ORIGINAL_REPO", "/home/claude/playjae0/ontology_system"))
BASE = "e37fedc"
BY = "시험"


def trees(work, base):
    o, v = work / "orig", work / "v2"
    o.mkdir(parents=True)
    a = subprocess.run(["git", "-C", str(ORIG), "archive", base], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(o)], input=a, check=True)
    shutil.copytree(ROOT, v, ignore=shutil.ignore_patterns(".git", "platform", "__pycache__", "*.pyc"))
    out = {}
    for name, t in (("원본", o), ("v2", v)):
        flow_map.use_source(t)
        ix, miss = {}, set()
        idx = flow_map.index()
        for r in flow_map.rows():
            if any(flow_map.resolve(c)[1] is None and flow_map.resolve(c)[2] != flow_map.STATIC for c in r.get("code") or []):
                miss.add(r["id"])
        p = work / f"index_{name}.json"
        p.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
        out[name] = {"tree": t, "index": p, "miss": miss}
    flow_map.use_source(ROOT)
    return out


def _env(tree, run, index, tdir):
    from core.llm import gateway
    env = {k: v for k, v in gateway.isolated_env().items() if k not in gateway.MOCK_WORLD_ENV}
    shutil.copytree(tree / "tests" / "fixtures", run / "fixtures", ignore=shutil.ignore_patterns("__pycache__"))
    env.update(ONTO_FIXTURES=str(run / "fixtures"), ONTO_MOCK_HOME=str(run / "state_mock"), PYTHONDONTWRITEBYTECODE="1",
               FLOW_TRACE_INDEX=str(index), FLOW_TRACE_ROOT=str(tree), FLOW_TRACE_OUT=str(tdir),
               PYTHONPATH=os.pathsep.join(filter(None, (str(HERE / "flow_trace"), env.get("PYTHONPATH")))))
    return env, run / "state_mock"


def _edit(home, st):
    p = home / st["edit"]
    d = json.loads(p.read_text(encoding="utf-8"))
    cur = d
    for k in st["path"][:-1]:
        cur = cur[k]
    k = st["path"][-1]
    if "set" in st:
        cur[k] = st["set"]
    elif "put" in st:                                            # 사전 칸 하나 넣기 — 층 config의 categories는 {이름: 정의문}
        cur[k] = dict(cur.get(k) or {}, **{st["put"][0]: st["put"][1]})
    elif "append" in st:
        cur[k] = list(cur.get(k) or []) + [st["append"]]
    elif "remove" in st:
        if isinstance(cur[k], dict):
            cur[k].pop(st["remove"], None)
        else:
            cur[k] = [x for x in cur[k] if x != st["remove"]]
    elif "delete" in st:
        cur.pop(k, None)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _trace(tdir, miss):
    seq, hits = [], {}
    for f in sorted(Path(tdir).glob("*_*.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        for k in t.get("seq") or []:
            if flow_map.rid(k) in miss:                         # 판단 통로가 바꾼 자리(원본에 anchor 없음) — 줄 · 지점 모두 뺀다
                continue
            if k not in hits:
                seq.append(k)
            hits[k] = hits.get(k, 0) + 1
    return {"seq": seq, "set": sorted(hits)}


def one(side, sc, work):
    t = side["tree"]
    run = Path(tempfile.mkdtemp(prefix="se_", dir=work))
    out, k = [], 0
    for st in [{"run": ["init", "--fresh", "--all"], "say": []}] + sc["steps"]:
        k += 1
        tdir = run / f"trace_{k:02d}"
        env, home = _env(t, run / f"r{k:02d}", side["index"], tdir) if k == 1 else (env_, home_)
        if k == 1:
            env_, home_ = env, home
        env = dict(env_, FLOW_TRACE_OUT=str(tdir))
        gen = run / "gen"
        gen.mkdir(exist_ok=True)
        if "edit" in st:
            _edit(home_, st)
            out.append({"step": f"고침 {st['edit']} {st['path']}"})
            continue
        if "write" in st or "unlink" in st:
            p = home_ / (st.get("write") or st["unlink"])
            if "write" in st:
                p.write_text(st["text"], encoding="utf-8")
            elif p.exists():
                p.unlink()
            out.append({"step": f"{'씀' if 'write' in st else '치움'} {st.get('write') or st['unlink']}"})
            continue
        if "copy" in st:
            shutil.copy(t / st["copy"], gen / st["to"])
            out.append({"step": f"사본 {st['to']}"})
            continue
        argv = [a.replace("{GEN}", str(gen)) for a in st["run"]]
        if st.get("plain"):                                      # 비대화형(사람 없는 배치 · CI) — 통로 없이 표준 입력 닫고
            r = subprocess.run([sys.executable, str(t / "run.py"), *argv], cwd=str(t), env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=600)
            screen, needs, rc = (r.stdout + r.stderr).decode("utf-8", "replace"), [], r.returncode
        else:
            screen, needs, _ev, rc = drive_json(argv, st.get("say") or [], cwd=t, env=env, by=BY, wait=600)
        out.append({"step": " ".join(st["run"]), "rc": rc, "needs": [(n.get("site"), n.get("kind")) for n in needs],
                    "snap": snapshot(home_, roots=(str(run), str(t), str(gen))), "trace": _trace(tdir, side["miss"]),
                    "tail": [ln for ln in screen.splitlines() if ln.strip()][-6:]})
    return out


def compare(name, sc, a, b, miss_n):
    lines, ok = [f"■ {name} — {sc.get('what', '')}"], True
    for x, y in zip(a, b):
        if "rc" not in x:
            lines.append(f"  · {x['step']}")
            continue
        d = []
        if x["rc"] != y["rc"]:
            d.append(f"    종료 코드 원본 {x['rc']} ≠ v2 {y['rc']}")
        if x["needs"] != y["needs"]:
            d.append(f"    묻는 자리 원본 {x['needs']} ≠ v2 {y['needs']}")
        d += _delta("상태", x["snap"], y["snap"])
        if x["trace"]["set"] != y["trace"]["set"]:
            only_o = sorted(set(x["trace"]["set"]) - set(y["trace"]["set"]))
            only_v = sorted(set(y["trace"]["set"]) - set(x["trace"]["set"]))
            d.append(f"    지도 줄 원본만 {only_o} · v2만 {only_v}")
        elif [k for k in x["trace"]["seq"] if "#" not in k] != [k for k in y["trace"]["seq"] if "#" not in k]:
            d.append("    지도 줄 차례가 다르다")
        ok &= not d
        lines.append(f"  [{x['step']}] {'같음' if not d else '다름'} — rc {x['rc']} · 물음 {len(x['needs'])}"
                     f" · 지도 줄 {sum('#' not in k for k in x['trace']['set'])} · 지점 {sum('#' in k for k in x['trace']['set'])}" + ("" if not x["needs"] else f" · 자리 {' · '.join(s for s, _ in x['needs'])}"))
        lines.append("       끝 줄(원본): " + " | ".join(x["tail"][-3:])[:400])
        lines += d
    lines.append(f"  → {'같음' if ok else '다름'}" + (f" (판단 통로가 바꾼 자리 {miss_n}줄은 대조에서 뺌)" if miss_n else ""))
    return ok, lines


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("only", nargs="*")
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--out", help="두 사본의 단계 결과를 JSON으로 남길 자리")
    a = ap.parse_args(argv)
    names = a.only or sorted(p.stem for p in SCEN.glob("*.json"))
    work = Path(tempfile.mkdtemp(prefix="branch_compare_"))
    sides = trees(work, a.base)
    miss = sides["원본"]["miss"] | sides["v2"]["miss"]
    for s in sides.values():
        s["miss"] = miss
    all_ok, dump = True, {}
    for n in names:
        sc = json.loads((SCEN / f"{n}.json").read_text(encoding="utf-8"))
        ra, rb = one(sides["원본"], sc, work), one(sides["v2"], sc, work)
        ok, lines = compare(n, sc, ra, rb, len(miss))
        all_ok &= ok
        dump[n] = {"원본": ra, "v2": rb}
        print("\n".join(lines), flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps(dump, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
    print(f"[branch_compare] {'통과' if all_ok else '다름 있음'} — {len(names)} 시나리오 · 자리 {work}")
    if all_ok and not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
