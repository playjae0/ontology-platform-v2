# -*- coding: utf-8 -*-
"""화면 경로 ↔ CLI 경로 단계별 동치 검사 — 같은 시나리오를 두 길로 돌려 **단계마다** 산출물이 같은지 잰다.

    python platform/tools/path_compare.py               # platform/tools/path_scenarios/*.json 전부
    python platform/tools/path_compare.py wb_reg        # 하나만
    python platform/tools/path_compare.py --keep        # 두 세계의 임시 자리를 지우지 않는다(다를 때 열어 보려고)

두 길:
- **화면 경로** — 작업대 서버(`platform/backend/system_server.py`)를 띄우고 화면이 쓰는 API 그대로 민다
  (`/api/flow` → `/api/start` · 묻는 need마다 `/api/answer` · 다음 단계는 `/api/more {kind, text}`). 서버는 명령을 제가 짓고,
  자식 프로세스를 LLM 관측(`llm_tap.py`)으로 감싸 돈다.
- **CLI 경로** — 같은 준비(fixture 사본 · init · bootstrap · 흐름의 pre)로 새 세계를 따로 만들고, 시나리오에 **손으로 적은 명령 줄**을
  `python run.py <명령> --io json --by 작업대`로 직접 돈다(관측 없음 · 서버 없음).

단계마다 대조하는 것(정규형 — `tools/io_compare.snapshot`과 같은 규칙: 시각 · ULID · 임시 경로를 지운다):
  등록 대장(registry/…/ledger · 상태) · 열 판정(registry/review/<형식>/columns.json) · 스키마 · 어댑터 · 인입 기록 · 그래프 노드 · 엣지(정규형 해시)
  · 큐 · 거부 수 · 묻는 자리 순서(need site · kind) · 종료 코드.
그리고 화면 경로에서만: 그 단계에 LLM 지점 기록(tap)이 시나리오가 기대한 대로 남았는가(`expect_llm`).

다르면 rc 1. 같으면 rc 0. 화면이 시스템을 다르게 부르거나(명령 · 지시 글 · 답), tap이 동작을 바꾸면 여기서 걸린다.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "platform" / "backend"))
from tools.io_compare import RS, _canon, _delta, _sha, snapshot  # noqa: E402 — 정규형 스냅샷은 io_compare와 한 규칙
import views  # noqa: E402 — 층 그래프 읽기(GraphStore.for_layer 한 입구)
import system_server  # noqa: E402 — 세계 준비(fixture 사본 · init · bootstrap · pre)를 화면과 같은 코드로

SCEN = Path(__file__).resolve().parent / "path_scenarios"
# 두 길 모두 .pyc를 쓰지 않는다 — 등록 관문은 어댑터 파일을 같은 초 안에 같은 길이로 다시 쓰고(판 번호 "1.1" → "1.2")
# 곧바로 다시 읽는다. 파이썬 바이트코드 캐시는 (초 단위 수정 시각, 크기)로 낡음을 가리므로 그때 옛 판을 읽을 수 있다
# (실측: 8번 중 1번 view.json adapter_version 1.2 ≠ 1.1). 길 차이가 아닌 시각 우연이라 두 길에 똑같이 끈다(서버 · 자식이 물려받는다).
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
BY = "작업대"
WAIT = 600


def snap(home, work):
    """io_compare의 스냅샷(그래프 정규형 해시 · data · registry) + 작업 단(인입 기록 · 파싱 결과 · 내보낸 판정표)
    + 층별 그래프 노드 · 엣지 수(다를 때 사람이 읽을 숫자)."""
    home, roots = Path(home), (str(work),)
    s = snapshot(home, roots)
    nm, counts = {}, {}
    for layer in sorted(p.name for p in (home / "data").iterdir() if p.is_dir()) if (home / "data").is_dir() else []:
        g = views._graph(home, layer)                       # 층 그래프는 GraphStore.for_layer로만 연다(B6 경계 · test_g1_g2)
        if not g.nodes and not g.edges:
            continue
        for n in g.nodes.values():
            nm[n["id"]] = f"{n.get('layer')}:{n.get('category')}:{n.get('canonical')}"
        counts[layer] = {"노드": len(g.nodes), "엣지": len(g.edges)}
    for top in ("work/ingest_log", "work/parsed", "export"):
        for f in sorted((home / top).rglob("*")) if (home / top).is_dir() else []:
            if not f.is_file() or f.name.startswith("."):
                continue
            rel = str(f.relative_to(home)).replace("\\", "/")
            try:
                v = _canon(json.loads(f.read_text(encoding="utf-8")), nm, roots)
            except ValueError:
                v = _canon(f.read_text("utf-8", "replace"), nm, roots)
            s["files"][rel] = _sha(v)
    s["counts"] = counts
    return s


def _default(need):
    """시나리오가 답을 안 적은 need의 답 — 서버의 준비 단계 기본과 같다(계속은 c · 나머지는 Enter)."""
    return {"say": "c" if need.get("kind") == "go" else ""}


def _ans(stage, k, need):
    a = (stage.get("answers") or [])
    if k < len(a):
        return a[k] if isinstance(a[k], dict) else {"say": a[k]}
    return _default(need)


def _kind(path):
    """산출물 갈래 — 다를 때 어디가 다른지 사람 말로."""
    p = path.replace("\\", "/")
    for key, label in (("columns.json", "열 판정"), ("ledger", "등록 대장"), ("data/registry.json", "등록 대장"),
                       ("doc_types", "등록 대장"), ("graph", "그래프"), ("counts", "그래프"), ("parsed", "파싱 결과"),
                       ("export/", "판정표"), ("schemas/", "스키마"), ("schema", "스키마"),
                       ("adapters/", "어댑터"), (".py", "어댑터"), ("ingest_log", "인입 기록"), ("review_queue", "큐"),
                       ("registry", "등록 자산")):
        if key in p:
            return label
    return "상태 파일"


# ---------------------------------------------------------------- CLI 경로
def cli_run(argv, stage, env):
    p = subprocess.Popen([sys.executable, str(ROOT / "run.py"), *argv, "--io", "json", "--by", BY], cwd=str(ROOT), env=env,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    needs, buf, rc, t0 = [], b"", None, time.time()
    while True:
        ch = p.stdout.read1(65536)
        if not ch:
            break
        buf += ch
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if not line.startswith(RS):
                continue
            msg = json.loads(line[1:].decode("utf-8"))
            if msg.get("t") == "end":
                rc = msg.get("rc")
            if msg.get("t") != "need":
                continue
            ans = _ans(stage, len(needs), msg)
            needs.append({"site": msg.get("site"), "kind": msg.get("kind"), "answer": ans})
            p.stdin.write((json.dumps({"need": msg["id"], "by": BY, **ans}, ensure_ascii=False) + "\n").encode("utf-8"))
            p.stdin.flush()
        if time.time() - t0 > WAIT:
            p.kill()
            break
    got = p.wait()
    return {"rc": rc if rc is not None else got, "needs": needs}


def cli_path(sc):
    w = system_server.World(sc["flow"], BY)
    out = []
    try:
        for st in sc["stages"]:
            # 한 단계 = 명령 한 줄, 또는 여러 줄([{"argv", "auto"}] — 흐름의 준비 줄은 auto: 서버처럼 기본 답)
            cmds = st["cli"] if isinstance(st["cli"][0], dict) else [{"argv": st["cli"]}]
            needs, r = [], {"rc": 0}
            for c in cmds:
                r = cli_run(w._argv(c["argv"]), {} if c.get("auto") else st, w.env)
                needs += [] if c.get("auto") else r["needs"]
                if r["rc"] != 0 and not c.get("keep"):
                    break
            r = {"rc": r["rc"], "needs": needs}
            out.append({**r, "snap": snap(w.home(), w.work), "llm": None})
            if r["rc"] != 0 and not st.get("may_fail"):
                break
    finally:
        work = w.work
    return out, work


# ---------------------------------------------------------------- 화면 경로
class Api:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))

    def post(self, path, body):
        req = urllib.request.Request(self.base + path, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return json.loads(e.read().decode("utf-8"))


def _port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    n = s.getsockname()[1]
    s.close()
    return n


def screen_path(sc):
    port = _port()
    srv = subprocess.Popen([sys.executable, str(ROOT / "platform" / "backend" / "system_server.py"), "--port", str(port),
                            "--flow", sc["flow"], "--by", BY], cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    api, out, work = Api(port), [], None
    try:
        t0 = time.time()
        while True:                                        # 서버가 세계를 다 만들고 귀를 열 때까지
            try:
                s = api.get("/api/state")
                break
            except OSError:
                if srv.poll() is not None or time.time() - t0 > WAIT:
                    raise RuntimeError("서버가 뜨지 않았다:\n" + srv.stdout.read().decode("utf-8", "replace")[-2000:])
                time.sleep(0.3)
        work = Path(s["home"]).parent
        for i, st in enumerate(sc["stages"]):
            sv = st["screen"]
            r = api.post("/api/start", {}) if sv.get("start") else api.post("/api/more", {"kind": sv["more"], "text": sv.get("text", "")})
            if not r.get("ok"):
                out.append({"rc": f"화면 거부 — {r.get('why')}", "needs": [], "snap": {}, "llm": None})
                break
            s = api.get("/api/state")
            step0 = len(s["steps"]) - 1 if not sv.get("start") else 0
            needs, t0, ver = [], time.time(), s["ver"]
            while True:
                s = api.get(f"/api/state?since={ver}&wait=5")
                ver = s["ver"]
                open_ = [n for n in s["needs"] if n["step"] >= step0 and f"{n['step']}:{n['id']}" not in s["answers"]
                         and n["step"] == s["at"] and not n.get("auto")]          # 준비 줄의 need는 서버가 기본 답을 보낸다
                if open_ and s["running"]:
                    n = open_[-1]
                    ans = _ans(st, len(needs), n)
                    a = api.post("/api/answer", {"need": n["id"], "step": n["step"], **ans})
                    if not a.get("ok"):
                        time.sleep(0.2)                    # 자식이 아직 그 need를 내는 중 — 다시
                        continue
                    needs.append({"site": n.get("site"), "kind": n.get("kind"), "answer": ans})
                    continue
                if not s["running"] and s["rc"] is not None:
                    break
                if time.time() - t0 > WAIT:
                    raise RuntimeError(f"단계 {st['name']} 기다림 초과")
            rc = next((x["rc"] for x in s["steps"][step0:] if x["rc"] not in (None, 0)), 0)
            llm = [x for x in api.get("/api/llm")["steps"] if x["step"] >= step0]
            out.append({"rc": rc, "needs": needs, "snap": snap(s["home"], work), "llm": llm})
            if rc != 0 and not st.get("may_fail"):
                break
    finally:
        srv.kill()
        srv.wait()
    return out, work


# ---------------------------------------------------------------- 대조
def _llm_keys(llm):
    keys = set()
    for x in llm or []:
        for r in x["rows"]:
            keys.add(f"{r['kind']}:{r['point']}")
        for k in x["counts"]:
            kind, point = k.split("|")[:2]
            keys.add(f"{kind}:{point}")
    return keys


def _llm_line(llm):
    c = {}
    for x in llm or []:
        for k, n in x["counts"].items() if x["counts"] else ((f"{r['kind']}|{r['point']}|{r['at']}", 1) for r in x["rows"]):
            kp = ":".join(k.split("|")[:2])
            c[kp] = c.get(kp, 0) + n
    return " · ".join(f"{k} {v}" for k, v in sorted(c.items())) or "없음"


def compare(name, sc, scr, cli):
    lines, ok = [f"■ {name} — {sc.get('what', '')}"], True
    for i, st in enumerate(sc["stages"]):
        a = scr[i] if i < len(scr) else None
        b = cli[i] if i < len(cli) else None
        if a is None or b is None:
            lines.append(f"  [{i + 1}] {st['name']}: {'화면' if a is None else 'CLI'} 경로가 이 단계까지 못 왔다")
            ok = False
            continue
        same_rc = a["rc"] == b["rc"]
        sa = [(n["site"], n["kind"]) for n in a["needs"]]
        sb = [(n["site"], n["kind"]) for n in b["needs"]]
        d = _delta("상태", a["snap"], b["snap"])
        kinds = sorted({_kind(x.split(":")[0].replace("    상태.files.", "").replace("    상태.", "")) for x in d})
        want = set(st.get("expect_llm") or [])
        got = _llm_keys(a["llm"])
        miss = sorted(want - got)
        good = same_rc and sa == sb and not d and not miss
        ok = ok and good
        lines.append(f"  [{i + 1}] {st['name']}: {'같음' if good else '다름'} — rc 화면 {a['rc']} / CLI {b['rc']} · "
                     f"물음 {len(sa)} / {len(sb)} · 산출물 {'같음' if not d else '다름(' + ', '.join(kinds) + ')'}")
        lines.append(f"       물은 자리: {' · '.join(s for s, _ in sa) or '없음'}")
        if sa != sb:
            lines.append(f"       CLI 쪽 자리: {' · '.join(s for s, _ in sb) or '없음'}")
        lines.append(f"       LLM 기록(화면 경로): {_llm_line(a['llm'])}" + (f" — 기대했는데 없음 {miss}" if miss else ""))
        lines += [f"     {x}" for x in d[:12]]
        files = a["snap"].get("files") or {}
        cnt = a["snap"].get("counts") or {}
        lines.append(f"       대조한 산출물 {len(files)}개(열 판정 {sum(k.endswith('columns.json') for k in files)} · "
                     f"등록 대장 {sum(k.endswith(('data/registry.json', 'doc_types.json')) for k in files)} · "
                     f"스키마 {sum(k.startswith('registry/schemas/') for k in files)} · 인입 기록 {sum('ingest_log' in k for k in files)})"
                     f" · 그래프 " + (" · ".join(f"{k} 노드 {v['노드']} 엣지 {v['엣지']}" for k, v in sorted(cnt.items())) or "없음"))
    lines.append(f"  → {'같음' if ok else '다름'}")
    return lines, ok


def main(argv=None):
    ap = argparse.ArgumentParser(description="화면 경로 ↔ CLI 경로 단계별 동치 검사")
    ap.add_argument("only", nargs="*")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    scs = sorted(SCEN.glob("*.json"))
    if a.only:
        scs = [p for p in scs if p.stem in a.only]
    all_ok = True
    for p in scs:
        sc = json.loads(p.read_text(encoding="utf-8"))
        scr, w1 = screen_path(sc)
        cli, w2 = cli_path(sc)
        lines, ok = compare(p.stem, sc, scr, cli)
        print("\n".join(lines), flush=True)
        all_ok = all_ok and ok
        if a.keep:
            print(f"  (화면 세계 {w1} · CLI 세계 {w2})")
        else:
            for w in (w1, w2):
                if w:
                    shutil.rmtree(w, ignore_errors=True)
    print(f"\n[path_compare] {'통과 — 화면 경로와 CLI 경로가 단계마다 같다' if all_ok else '다름 있음'} ({len(scs)} 시나리오)")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
