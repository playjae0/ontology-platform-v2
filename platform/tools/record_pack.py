# -*- coding: utf-8 -*-
"""**실LLM 녹화 한 묶음** — 회사 PC(Windows 포함)에서 한 명령으로 녹화하고, 결과를 묶어 여기서 재생 · 대조한다.

녹화 대상은 **구조 검토를 통과한 줄만**이다(11 · 13 회차 판정 · 태그마다 진짜 호출 2건 상한).
불합격 · 미검증 줄(structure · image_summary · struct_map · reading · interpret · I1 · I6 · 조회 O2 · O3)은 넣지 않는다
— 그 줄들은 답 책 답으로 채워 테이프에 남고(재생이 같게), 진짜로 보내지 않는다.

    # 회사 PC — 1) 장치 시험(진짜 호출 0 · 답 책) 2) 녹화(진짜 호출) — 둘 다 같은 명령에 --dry 유무만 다르다
    python platform/tools/record_pack.py record --config <llm.json> --dir <작업 폴더> --dry
    python platform/tools/record_pack.py record --config <llm.json> --dir <작업 폴더>
    #   → <작업 폴더>/onto_tapes_<시각>.zip  (테이프 · 녹화 때 상태 스냅숏 · 요약 — 사내 정보: 레포에 올리지 않는다)

    # 여기(또는 어느 기계든) — zip을 재생해 녹화 때와 같은 상태가 나오는가
    python platform/tools/record_pack.py check <onto_tapes_….zip>

판정: 줄마다 재생 누락 0 · rc 같음 · 그래프 같음 · 상태 파일 같음이면 PASS. 진짜 답 건수(answered=record)를 태그별로 보인다.
원본 코드(core · parser · cli)는 건드리지 않는다 — `llm_live.py run`을 줄마다 자식 프로세스로 부를 뿐이다.
"""
import argparse
import contextlib
import json
import os
import platform as _pf
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
LIVE = HERE / "llm_live.py"

#: 녹화 계획 — (시나리오, 진짜로 보낼 태그, 가릴 캡처 도구). 태그는 구조 검토 합격 줄만.
#: ingest_interpret는 캡처 도구를 가린다 — 캡처를 붙이면 쪽 그림(기계마다 다른 렌더)이 요청에 실려 다른 기계에서 재생이 안 맞는다.
#: 그 줄에서 녹화하는 deck은 그림을 보내지 않는다(캡처 유무와 무관 · 판독 · 해석 · 그림 요약은 불합격이라 녹화 밖).
PLAN = [
    ("register_basic", ["generate"], ""),
    ("register_interview", ["interview"], ""),
    ("ingest_table", ["judge", "gate_judge", "embed"], ""),
    ("ingest_provisional", ["coord_tag"], ""),
    ("ingest_sheet_roles", ["sheet_role", "outline", "extract"], ""),
    ("ingest_interpret", ["deck"], "pymupdf,soffice"),
    ("live_gate_say", ["gate_say"], ""),
    ("live_reinforce", ["reinforce"], ""),
    ("live_alias_review", ["alias_review"], ""),
]


def _utf8_console():
    for st in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            st.reconfigure(encoding="utf-8", errors="replace")


def _env():
    env = dict(os.environ)
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    return env


def _run(argv, log):
    """llm_live.py를 자식으로 — 출력은 로그 파일로(사내 답이 콘솔 기록에 남지 않게) · 마지막 요약 JSON을 돌려준다."""
    t0 = time.time()
    r = subprocess.run([sys.executable, str(LIVE), *argv], cwd=str(ROOT), env=_env(), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    Path(log).write_text(r.stdout + "\n---- stderr\n" + r.stderr, encoding="utf-8")
    summ = None
    i = r.stdout.find("{")
    if i >= 0:
        with contextlib.suppress(ValueError):
            summ, _end = json.JSONDecoder().raw_decode(r.stdout[i:])
    return summ, r.returncode, round(time.time() - t0)


def _snap(out):
    sys.path.insert(0, str(HERE))
    import llm_live
    return llm_live.snap_of(out)


def _reqs(out):
    p = Path(out) / "requests.jsonl"
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def _count(reqs, how):
    c = {}
    for x in reqs:
        if x.get("answered") == how:
            c[x["tag"]] = c.get(x["tag"], 0) + 1
    return c


def _compare(snap_a, snap_b):
    sys.path.insert(0, str(HERE))
    import llm_live
    d = llm_live.diff_snaps(snap_a, snap_b)
    return d["graphs_same"] and not d["differ"] and not d["only_a"] and not d["only_b"], d


def env_report(config=None):
    """기계 점검 — 녹화 전에 보이고 묶음에도 남긴다(열쇠 값은 적지 않는다)."""
    sys.path.insert(0, str(ROOT))
    info = {"python": sys.version.split()[0], "os": _pf.platform(), "encoding": sys.getfilesystemencoding(),
            "stdout": getattr(sys.stdout, "encoding", "?")}
    for m in ("openpyxl", "pptx", "pymupdf"):
        try:
            __import__(m)
            info[m] = "있음"
        except Exception as e:                      # noqa: BLE001
            info[m] = f"없음({type(e).__name__})"
    with contextlib.suppress(Exception):
        from parser import render
        info["soffice"] = render.find_soffice()[0] or "없음"
    if config:
        p = Path(config)
        info["config"] = "있음" if p.is_file() else f"없음 — {p}"
        if p.is_file():
            with contextlib.suppress(Exception):
                c = json.loads(p.read_text(encoding="utf-8-sig"))
                info["config_keys"] = sorted(k for k in c if "key" not in k.lower() and "token" not in k.lower())
                info["embed_backend"] = str(c.get("EMBED_BACKEND") or "gateway").strip().lower()
    return info


def record_main(a):
    work = Path(a.dir).resolve()
    if a.config is None and not a.dry:
        raise SystemExit("[record_pack] 녹화는 --config <llm.json>(원본 gateway 설정 파일)이 필요하다 · 장치 시험은 --dry")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    pack = work / f"pack_{stamp}"
    (pack / "tapes").mkdir(parents=True)
    (pack / "check").mkdir()
    outs = work / f"_out_{stamp}"
    outs.mkdir()
    info = env_report(a.config)
    print("[기계]", json.dumps(info, ensure_ascii=False))
    if info.get("openpyxl", "").startswith("없음") or info.get("pptx", "").startswith("없음"):
        raise SystemExit("[record_pack] openpyxl · python-pptx가 필요하다 — pip install openpyxl python-pptx")
    rows = []
    plan = [p for p in PLAN if not a.only or p[0] in a.only]
    for name, tags, hide in plan:
        tape, out, out_r = pack / "tapes" / name, outs / name, outs / f"{name}.replay"
        base = ["run", name, "--tape", str(tape), "--out", str(out), "--tail", "0"] + (["--hide", hide] if hide else [])
        sys.path.insert(0, str(HERE))
        import llm_live
        book = llm_live.find(name).get("book") or "platform/tools/live_books/mock_equiv.json"   # 녹화하지 않는 태그 · 상한 밖은 mock 같은 답
        if a.dry:                                   # 장치 시험 — 진짜 호출 0 · 답 책 답을 녹화 꼴로(녹화의 상한 밖 답과 같은 책)
            argv = base + ["--answer", "book", "--book", str(ROOT / book), "--tape-write", "--prep"]
        else:
            if "embed" in tags and info.get("embed_backend") == "local":
                tags = [t for t in tags if t != "embed"]   # 사내 임베딩이 로컬 모델 — 게이트웨이로 녹화할 것이 없다(해시 벡터로 채운다)
            argv = base + ["--answer", "record", "--config", str(Path(a.config).resolve()), "--book", str(ROOT / book),
                           "--record-only", *tags]
        print(f"[{name}] {'장치 시험' if a.dry else '녹화'} — 진짜로 보낼 태그 {tags if not a.dry else '없음'}", flush=True)
        summ, rc, sec = _run(argv, outs / f"{name}.log")
        reqs = _reqs(out)
        real = _count(reqs, "record")
        snap = _snap(out) if (out / "home").exists() else None
        # 같은 기계에서 바로 재생 — 녹화 → 재생이 같은가(여기서 어긋나면 다른 기계에서는 볼 것도 없다)
        summ_r, rc_r, _s = _run(["run", name, "--answer", "replay", "--tape", str(tape), "--out", str(out_r), "--tail", "0"],
                                outs / f"{name}.replay.log")
        reqs_r = _reqs(out_r)
        miss = sorted({x["tag"] for x in reqs_r if x.get("answered") == "replay-miss"})
        same, d = _compare(snap, _snap(out_r)) if snap and (out_r / "home").exists() else (False, {})
        ok = summ is not None and summ_r is not None and summ["rc"] == summ_r["rc"] and not miss and same
        row = {"scenario": name, "tags": tags, "hide": hide, "rc": None if summ is None else summ["rc"], "rc_replay":
               None if summ_r is None else summ_r["rc"], "real_calls": real, "replay_miss": miss, "same_state": same,
               "errors": (summ or {}).get("errors", [])[:5], "seconds": sec, "ok": ok}
        rows.append(row)
        (pack / "check" / f"{name}.json").write_text(json.dumps({"row": row, "summary": summ, "snap": snap},
                                                                ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"  {'PASS' if ok else 'FAIL'} rc {row['rc']}/{row['rc_replay']} · 진짜 답 {real or 0} · 재생 누락 {miss} · "
              f"상태 같음 {same} · {sec}초", flush=True)
        if row["errors"]:
            print("  오류:", row["errors"][0][:300], flush=True)
    (pack / "pack.json").write_text(json.dumps({"stamp": stamp, "dry": a.dry, "machine": info, "rows": rows},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
    z = work / f"onto_tapes_{stamp}{'_dry' if a.dry else ''}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(pack.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(pack).as_posix())
    bad = [r["scenario"] for r in rows if not r["ok"]]
    print(f"\n[묶음] {z}  ({z.stat().st_size // 1024} KB) · 줄 {len(rows)} · 통과 {len(rows) - len(bad)} · 실패 {bad}")
    print("  이 zip은 사내 LLM 답을 담는다 — 레포에 올리지 않는다. 실행 폴더(_out_…)는 지워도 된다(로그는 그 안).")
    return 1 if bad else 0


def check_main(a):
    src = Path(a.zip).resolve()
    tmp = Path(tempfile.mkdtemp(prefix="onto_tapes_"))
    pack = tmp / "pack"
    pack.mkdir()
    with zipfile.ZipFile(src) as zf:
        for n in zf.namelist():                     # 묶음 밖으로 나가는 이름은 받지 않는다
            if n.startswith("/") or ".." in Path(n).parts or ":" in n:
                raise SystemExit(f"[record_pack] 이상한 이름 — {n}")
        zf.extractall(pack)
    meta = json.loads((pack / "pack.json").read_text(encoding="utf-8"))
    print("[녹화 기계]", json.dumps(meta.get("machine"), ensure_ascii=False))
    print("[이 기계]", json.dumps(env_report(), ensure_ascii=False))
    bad = 0
    for f in sorted((pack / "check").glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        name = rec["row"]["scenario"]
        tape, out = pack / "tapes" / name, tmp / f"{name}.replay"
        summ, _rc, sec = _run(["run", name, "--answer", "replay", "--tape", str(tape), "--out", str(out), "--tail", "0"],
                              tmp / f"{name}.log")
        reqs = _reqs(out)
        miss = sorted({x["tag"] for x in reqs if x.get("answered") == "replay-miss"})
        same, d = _compare(rec["snap"], _snap(out)) if rec.get("snap") and (out / "home").exists() else (False, {})
        ok = summ is not None and summ["rc"] == rec["row"]["rc"] and not miss and same
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name:20} 진짜 답(녹화) {rec['row']['real_calls']} · 재생 누락 {miss} · "
              f"rc {rec['row']['rc']}/{None if summ is None else summ['rc']} · 상태 같음 {same} · {sec}초")
        if not same and d:
            for k in list(d.get("differ") or {})[:3]:
                print(f"     다른 파일 {k}")
            for k in (d.get("only_a") or [])[:3] + (d.get("only_b") or [])[:3]:
                print(f"     한쪽만 {k}")
        for x in reqs:
            if x.get("answered") == "replay-miss" and x.get("miss"):
                m = x["miss"]
                print(f"     누락 {x['tag']} · 가장 가까운 녹화 {m['nearest']} · 다른 조각 {[dd['part'] for dd in m['differ']]}")
    print(f"\n[대조] 폴더 {tmp} (사내 답이 들어 있다 — 다 보면 지운다)")
    if not a.keep and not bad:
        shutil.rmtree(tmp, ignore_errors=True)
        print("  모두 같아 지웠다.")
    return 1 if bad else 0


def main(argv=None):
    _utf8_console()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("record", help="녹화(회사 PC) — 합격 줄만 진짜로 · 같은 기계 재생 확인 · zip 묶음")
    r.add_argument("--config", help="원본 gateway 설정 파일(llm.json) — 사내 LLM 주소 · 모델 · 열쇠")
    r.add_argument("--dir", default=str(Path.home() / "onto_tapes"), help="작업 폴더(레포 밖 · 묶음과 실행 폴더가 생긴다)")
    r.add_argument("--dry", action="store_true", help="장치 시험 — 진짜 호출 0(답 책) · Windows에서 장치가 도는지 먼저")
    r.add_argument("--only", nargs="*", help="이 시나리오만")
    c = sp.add_parser("check", help="묶음(zip) 재생 — 녹화 때와 같은 상태인가")
    c.add_argument("zip")
    c.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    return record_main(a) if a.cmd == "record" else check_main(a)


if __name__ == "__main__":
    sys.exit(main())
