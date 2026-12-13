# -*- coding: utf-8 -*-
"""실호출 경로 실행 기록(`llm_live.py`의 requests.jsonl)을 태그마다 모아 **보내는 쪽 · 녹화 키**를 표로 낸다.

    python platform/tools/live_report.py send  <실행 폴더 …>          # 1단계 — 태그별 조립물 요약(JSON · 표)
    python platform/tools/live_report.py keys  <첫 sweep 폴더> <둘째 sweep 폴더>   # 3단계 — 같은 입력 → 같은 녹화 키인가

읽기만 한다(시스템 · 원본 무수정). 지시문 판별은 `prompts/*.md` 본문이 system 메시지에 들어 있는가로 한다.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _reqs(run):
    p = Path(run) / "requests.jsonl"
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def _prompts():
    out = {}
    for f in sorted((ROOT / "prompts").glob("*.md")):
        body = f.read_text(encoding="utf-8")
        if body.startswith("---"):                       # 머리말(version · owner)은 보내지 않는다
            body = body.split("---", 2)[-1]
        lines = [l.strip() for l in body.splitlines()
                 if len(l.strip()) > 30 and not l.lstrip().startswith(("#", ">", "<!--", "|", "-", "`"))]
        out[f.stem] = lines[0] if lines else ""
    return out


def _sys_prompts(msgs, prompts):
    sysm = next((m.get("content") for m in msgs if m.get("role") == "system"), "") or ""
    if not isinstance(sysm, str):
        sysm = json.dumps(sysm, ensure_ascii=False)
    return sorted(k for k, probe in prompts.items() if probe and probe[:60] in sysm)


def _user_keys(msgs):
    u = next((m.get("content") for m in msgs if m.get("role") == "user"), None)
    if isinstance(u, list):
        u = next((p.get("text") for p in u if isinstance(p, dict) and p.get("type") == "text"), "")
    try:
        d = json.loads(u)
        return sorted(d) if isinstance(d, dict) else [f"<{type(d).__name__}>"]
    except Exception:                                    # noqa: BLE001 — 글 그대로 보내는 줄(꾸러미 아님)
        return ["<글>"]


def send(runs):
    prompts = _prompts()
    agg = defaultdict(lambda: {"calls": 0, "runs": set(), "prompts": set(), "user_keys": set(), "images": 0,
                               "schema": set(), "strict": set(), "temperature": set(), "at": set(), "chars": [], "answered": set()})
    for run in runs:
        for r in _reqs(run):
            if r.get("kind") not in ("chat", "embed"):
                continue
            a = agg[r["tag"]]
            a["calls"] += 1
            a["runs"].add(Path(run).name.split("__")[0])
            a["at"].add(r.get("at") or "")
            if r["kind"] == "embed":
                a["user_keys"].add(f"input × {r.get('n_inputs')}")
                continue
            msgs = r.get("messages") or []
            a["prompts"].update(_sys_prompts(msgs, prompts))
            a["user_keys"].update(_user_keys(msgs))
            a["images"] += r.get("images") or 0
            sc = r.get("schema") or {}
            a["schema"].add(",".join(sorted((sc.get("properties") or {}).keys())) or "(없음)")
            for x in r.get("strict_issues") or []:
                a["strict"].add(str(x))
            a["temperature"].add(str(r.get("temperature")))
            a["chars"].append(r.get("chars") or 0)
            a["answered"].add(str(r.get("answered")).split("(")[0])
    rows = []
    for tag, a in sorted(agg.items()):
        ch = sorted(a["chars"])
        rows.append({"tag": tag, "calls": a["calls"], "scenarios": sorted(a["runs"]), "prompts": sorted(a["prompts"]),
                     "user_keys": sorted(a["user_keys"]), "images": a["images"], "schema_props": sorted(a["schema"]),
                     "strict_issues": sorted(a["strict"]), "temperature": sorted(a["temperature"]),
                     "at": sorted(x for x in a["at"] if x)[:4], "chars_median": ch[len(ch) // 2] if ch else 0,
                     "chars_max": ch[-1] if ch else 0, "answered": sorted(a["answered"])})
    return rows


_VOL = re.compile(r"(\d{4}-\d{2}-\d{2}[T ][\d:.]+Z?|[0-9A-HJKMNP-TV-Z]{26}|/tmp/[^\s\"']+)")


def keys(a, b):
    """두 번 돈 같은 시나리오 — 태그마다 녹화 키 열이 같은가 · 다르면 무엇이 흔들렸나(시각 · ULID · 임시 경로 후보)."""
    out = []
    for run_a in sorted(Path(a).glob("*__live")):
        run_b = Path(b) / run_a.name
        ra = [r for r in _reqs(run_a) if r.get("kind") in ("chat", "embed")]
        rb = [r for r in _reqs(run_b) if r.get("kind") in ("chat", "embed")]
        by = defaultdict(lambda: [[], []])
        for i, rs in enumerate((ra, rb)):
            for r in rs:
                by[r["tag"]][i].append(r)
        for tag, (xa, xb) in sorted(by.items()):
            ka, kb = [r["key"] for r in xa], [r["key"] for r in xb]
            same = ka == kb
            why = []
            if not same:
                for p, q in zip(xa, xb):
                    if p["key"] == q["key"]:
                        continue
                    sa, sb = json.dumps(p.get("messages"), ensure_ascii=False), json.dumps(q.get("messages"), ensure_ascii=False)
                    va, vb = set(_VOL.findall(sa)), set(_VOL.findall(sb))
                    i = next((j for j in range(min(len(sa), len(sb))) if sa[j] != sb[j]), None)
                    why.append({"volatile_only_a": sorted(va - vb)[:3], "first_diff": None if i is None else
                                [sa[max(0, i - 60):i + 60], sb[max(0, i - 60):i + 60]]})
                    break
            out.append({"scenario": run_a.name.split("__")[0], "tag": tag, "n": [len(ka), len(kb)],
                        "same_order": same, "same_set": sorted(ka) == sorted(kb), "why": why})
    return out


def main(argv):
    cmd, *rest = argv
    if cmd == "send":
        rows = send(rest)
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    elif cmd == "keys":
        print(json.dumps(keys(*rest), ensure_ascii=False, indent=1))
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
