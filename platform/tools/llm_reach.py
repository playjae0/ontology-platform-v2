# -*- coding: utf-8 -*-
"""mock에서 LLM 지점이 실제로 어디까지 닿는가 — 시험 시나리오를 LLM 관측(tap)으로 돌려 지점별 도달을 센다(읽기 전용 조사).

    python platform/tools/llm_reach.py            # tools/io_scenarios 20 + platform/tools/path_scenarios → platform/docs/llm_reach.json
    python platform/tools/llm_reach.py --print    # 쓰지 않고 표만

시나리오 하나 = io_compare와 같은 준비(fixture 사본 · init · bootstrap · pre · setup)로 새 mock 세계를 만들고, 실행 줄만
`platform/backend/llm_tap.py`로 감싸 `--io json`으로 돈다(답은 시나리오의 say 그대로 · 모자라면 표준 입력을 닫는다 — io_compare와 같다).
결과 = 시나리오마다 (갈래:지점 → 자리 · 횟수) + 그 시나리오가 물은 판단 자리. 대조표(platform/docs/10_LLM지점_대조표.md)의
「지금 검증」 칸이 이 숫자를 근거로 쓴다.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import io_compare  # noqa: E402

TAP = ROOT / "platform" / "backend" / "llm_tap.py"
OUT = ROOT / "platform" / "docs" / "llm_reach.json"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"


def drive(argv, answers, env, tap, wait=300):
    p = subprocess.Popen([sys.executable, str(TAP), *argv, "--io", "json", "--by", io_compare.BY], cwd=str(ROOT),
                         env={**env, "ONTO_LLM_TAP": str(tap)}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT)
    needs, buf, t0 = [], b"", time.time()
    while True:
        ch = p.stdout.read1(65536)
        if not ch:
            break
        buf += ch
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if not line.startswith(io_compare.RS):
                continue
            msg = json.loads(line[1:].decode("utf-8"))
            if msg.get("t") != "need":
                continue
            needs.append(msg.get("site"))
            try:
                if len(needs) <= len(answers):
                    p.stdin.write((json.dumps({"need": msg["id"], "by": io_compare.BY, "say": answers[len(needs) - 1]},
                                              ensure_ascii=False) + "\n").encode("utf-8"))
                    p.stdin.flush()
                else:
                    p.stdin.close()
            except (BrokenPipeError, ValueError):
                pass
        if time.time() - t0 > wait:
            p.kill()
            break
    return p.wait(), needs


def reach(tap):
    out = {}
    rows = [json.loads(x) for x in tap.read_text(encoding="utf-8").splitlines() if x.strip()] if tap.exists() else []
    c = Path(str(tap) + ".counts.json")
    counts = json.loads(c.read_text(encoding="utf-8")) if c.exists() else {}
    for k, n in counts.items():
        kind, point, at = k.split("|", 2)
        out.setdefault(f"{kind}:{point}", {})[at] = n
    for r in rows:                                 # counts가 없으면(프로세스가 죽었으면) 줄로
        out.setdefault(f"{r['kind']}:{r['point']}", {}).setdefault(r["at"].split(" ")[0], r["n"])
    return out


def io_scenario(name, sc, work):
    run = Path(tempfile.mkdtemp(prefix=f"reach_{name}_", dir=work))
    env, _home = io_compare._env(ROOT, run)
    gen = run / "gen"
    sub = lambda argv: [a.replace("{GEN}", str(gen)) for a in argv]   # noqa: E731
    for argv in (["init", "--fresh", "--all"], ["bootstrap"]):
        subprocess.run([sys.executable, str(ROOT / "run.py"), *argv], cwd=str(ROOT), env=env, capture_output=True,
                       stdin=subprocess.DEVNULL)
    for x in sc.get("pre", []):
        io_compare.pre(x, ROOT, gen, env)
    for argv in sc.get("setup", []):
        subprocess.run([sys.executable, str(ROOT / "run.py"), *sub(argv)], cwd=str(ROOT), env=env, capture_output=True,
                       stdin=subprocess.DEVNULL)
    tap = run / "tap.jsonl"
    rc, needs = drive(sub(sc["run"]), sc["say"], env, tap)
    return {"what": sc.get("what", ""), "rc": rc, "sites": needs, "llm": reach(tap)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--print", action="store_true")
    a = ap.parse_args(argv)
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    work = Path(tempfile.mkdtemp(prefix="llm_reach_"))
    res = {}
    try:
        for p in sorted((ROOT / "tools" / "io_scenarios").glob("*.json")):
            res[p.stem] = io_scenario(p.stem, json.loads(p.read_text(encoding="utf-8")), work)
            r = res[p.stem]
            print(f"{p.stem:28s} rc {r['rc']} · 자리 {' · '.join(sorted(set(filter(None, r['sites'])))) or '없음'}\n"
                  f"{'':28s} LLM {' · '.join(f'{k} {sum(v.values())}' for k, v in sorted(r['llm'].items())) or '없음'}", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not a.print:
        OUT.write_text(json.dumps({"from": "tools/io_scenarios", "scenarios": res}, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
        print(f"썼다 — {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
