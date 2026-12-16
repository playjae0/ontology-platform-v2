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

**실호출 탐침 시나리오**(`"probe": true`): 두 길 모두 원본 실호출 경로(`USE_MOCK=0`)로 돈다 — 서버는 `--probe`, CLI 세계는
`World(..., probe=…)`. 게이트웨이 HTTP 한 자리(`gateway._post`)만 가짜 응답기(`llm_live.py` · 실제 전송 0건)가 받고, 보내기 직전
요청을 남긴다. 위의 대조에 더해 **LLM 입력 동치**를 잰다: 단계마다 두 길이 보낸 요청(지시문 · 메시지 전문 · 구조화 출력 스키마 ·
온도 · 임베딩 입력)이 태그별로 같은가. 비교는 녹화 키(`llm_live.rec_key` — 모델 이름을 뺀 요청 정규형 · 그 세계의 작업 자리 ·
시각 · ULID만 지움)로 하고, 다르면 첫 어긋난 메시지 글을 보인다. `expect_tags`의 태그가 그 단계에서 불리지 않으면 실패다.
`expect_sites`의 판단 자리가 그 단계 화면 경로에 서지 않아도 실패다(실호출 경로에서만 서는 자리를 화면이 받는지).
끝에 합격 줄(11 보고 9줄 + 13 보고 4줄) 태그별 동치 요약을 낸다.
"""
from __future__ import annotations

import argparse
import base64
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
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tools.io_compare import RS, _canon, _delta, _sha, snapshot  # noqa: E402 — 정규형 스냅샷은 io_compare와 한 규칙
from tools import io_compare as _ioc  # noqa: E402
# 실호출 경로의 인입 기록 「LLM 갈래」 줄에 걸린 시간 `secs`(원본 05b65d8 B247 — 갈래 · 지점별 사용량)가 실린다 — 실행마다 다른 시각 값이라
# 정규형에서 뺀다(io_compare의 시각 키 TS에 더함 · 원본 파일은 고치지 않는다. mock 길에는 그 줄이 없어 io_compare에는 영향이 없다)
_ioc.TS = tuple(dict.fromkeys(_ioc.TS + ("secs",)))
import views  # noqa: E402 — 층 그래프 읽기(GraphStore.for_layer 한 입구)
import layers_edit  # noqa: E402 — 정보층 패널 조작(층 config · 공통 config 고침)
import system_server  # noqa: E402 — 세계 준비(fixture 사본 · init · bootstrap · pre)를 화면과 같은 코드로
import flow_map  # noqa: E402 — 지도 줄 · 지점 id

SCEN = Path(__file__).resolve().parent / "path_scenarios"
#: 합격 줄의 태그 — 실호출 탐침 요약 표의 줄(11 보고 9줄 + 13 보고 4줄: gate_say · reinforce · alias_review · embed)
PASS9 = ("interview", "generate", "coord_tag", "sheet_role", "deck", "outline", "extract", "judge", "gate_judge",
         "gate_say", "reinforce", "alias_review", "embed")
# 두 길 모두 .pyc를 쓰지 않는다 — 등록 관문은 어댑터 파일을 같은 초 안에 같은 길이로 다시 쓰고(판 번호 "1.1" → "1.2")
# 곧바로 다시 읽는다. 파이썬 바이트코드 캐시는 (초 단위 수정 시각, 크기)로 낡음을 가리므로 그때 옛 판을 읽을 수 있다
# (실측: 8번 중 1번 view.json adapter_version 1.2 ≠ 1.1). 길 차이가 아닌 시각 우연이라 두 길에 똑같이 끈다(서버 · 자식이 물려받는다).
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
BY = "작업대"
WAIT = 600


def snap(home, work):
    """io_compare의 스냅샷(그래프 정규형 해시 · data · registry) + 작업 단(인입 기록 · 파싱 결과 · 내보낸 판정표)
    + 층별 그래프 노드 · 엣지 수(다를 때 사람이 읽을 숫자)."""
    import llm_live
    home, roots = Path(home), (llm_live.root_forms(work),)   # 한 자리 = 그 경로의 모든 꼴(Windows 짧은 · 긴 이름)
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


# ---------------------------------------------------------------- 흐름 추적(지도 줄)
TRACE = None                                               # --trace 폴더(켰을 때) — platform/tools/flow_trace


def trace_on(d):
    """흐름 추적기를 켠다 — 색인을 만들고 이 프로세스 환경에 둔다(서버 · 세계 · 자식이 물려받는다)."""
    global TRACE
    import flow_map
    TRACE = Path(d).resolve()
    TRACE.mkdir(parents=True, exist_ok=True)
    ix = TRACE / "index.json"
    ix.write_text(json.dumps(flow_map.index(), ensure_ascii=False), encoding="utf-8")
    os.environ.update(FLOW_TRACE_INDEX=str(ix), FLOW_TRACE_ROOT=str(ROOT))
    here = str(Path(__file__).resolve().parent / "flow_trace")
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, (here, os.environ.get("PYTHONPATH"))))


def trace_dir(name, side):
    if TRACE is None:
        return None
    d = TRACE / name / side
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    os.environ["FLOW_TRACE_OUT"] = str(d)
    return d


def trace_take(d, seen):
    """그 단계에 새로 생긴 추적 기록(시스템 명령 프로세스만 — 서버 자신 · 세계 준비는 뺀다) → {seq, hits}."""
    if d is None:
        return None
    seq, hits = [], {}
    for f in sorted(d.glob("*.json")):
        if f.name in seen:
            continue
        seen.add(f.name)
        t = json.loads(f.read_text(encoding="utf-8"))
        if any(str(a).endswith("system_server.py") for a in t.get("argv") or []):
            continue
        for k in t.get("seq") or []:
            if k not in hits:
                seq.append(k)
        for k, n in (t.get("hits") or {}).items():
            hits[k] = hits.get(k, 0) + n
    return {"seq": seq, "hits": hits}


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
def cli_run(argv, stage, env, k0=0):
    """k0 — 한 단계에 묻는 명령이 여럿일 때 앞 명령들이 받은 답 수(답 목록은 화면 경로처럼 단계 하나로 센다)."""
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
            ans = _ans(stage, k0 + len(needs), msg)
            needs.append({"site": msg.get("site"), "kind": msg.get("kind"), "answer": ans})
            p.stdin.write((json.dumps({"need": msg["id"], "by": BY, **ans}, ensure_ascii=False) + "\n").encode("utf-8"))
            p.stdin.flush()
        if time.time() - t0 > WAIT:
            p.kill()
            break
    got = p.wait()
    return {"rc": rc if rc is not None else got, "needs": needs}


def _probe(sc):
    """시나리오의 탐침 설정 — 없으면 None(mock)."""
    if not sc.get("probe"):
        return None
    return {"book": str(ROOT / sc["book"]) if sc.get("book") else None, "tape": str(ROOT / sc["tape"]) if sc.get("tape") else None}


def read_reqs(dirs):
    """가짜 응답기 기록(requests.jsonl) — 요청 줄(chat · embed)과 오류 줄만, 폴더 순서 · 기록 순서대로."""
    rows = []
    for d in dirs:
        f = Path(d) / "requests.jsonl"
        for ln in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
            if ln.strip():
                r = json.loads(ln)
                if r.get("kind") in ("chat", "embed", "error"):
                    rows.append(r)
    return rows


def _upload_body(sc):
    """내 파일 흐름(`"custom"`) — 올릴 파일의 몸통(화면이 FileReader로 보내는 것과 같은 꼴)."""
    f = ROOT / sc["custom"]["file"]
    return {"name": f.name, "data": base64.b64encode(f.read_bytes()).decode("ascii")}


def _custom_body(sc):
    c = sc["custom"]
    return {"file": Path(c["file"]).name, "reg_type": c.get("reg_type", ""), "layer": c.get("layer", ""), "start": c.get("start", "gen")}


def cli_path(sc, name=""):
    td = trace_dir(name, "cli")
    w = system_server.World(sc["flow"], BY, _probe(sc))
    out, seen = [], set()
    if sc.get("custom"):                                    # 내 파일 흐름 — 화면 단추와 같은 World 함수로 올리고 · 고른다
        for ok, why in (w.upload(_upload_body(sc)), w.set_custom(_custom_body(sc))):
            if not ok:
                raise RuntimeError(f"내 파일 흐름 준비 실패 — {why}")
    trace_take(td, seen)                                    # 세계 준비(init · bootstrap · pre)의 기록은 단계에 넣지 않는다
    try:
        for i, st in enumerate(sc["stages"]):
            # 한 단계 = 명령 한 줄, 또는 여러 줄([{"argv", "auto"}] — 흐름의 준비 줄은 auto: 서버처럼 기본 답)
            cmds = st["cli"] if isinstance(st["cli"][0], dict) else [{"argv": st["cli"]}]
            for b in st.get("layers", []):                  # 사람이 손으로 고치던 층 config · 공통 config — 화면 패널과 같은 함수
                ok, why = layers_edit.edit(w.home(), b)
                if not ok:
                    raise RuntimeError(f"단계 {st['name']} 정보층 고침 실패 — {why}")
            needs, r, dirs = [], {"rc": 0}, []
            for j, c in enumerate(cmds):
                env = w.env
                if w.probe is not None:                    # 탐침 — 이 명령의 보내기 직전 요청은 이 명령의 폴더에
                    d = w.work / "live" / f"cli{i}_{j}"
                    d.mkdir(parents=True, exist_ok=True)
                    env, dirs = {**w.env, "ONTO_LIVE_OUT": str(d)}, dirs + [d]
                r = cli_run(w._argv(c["argv"]), {} if c.get("auto") else st, env, 0 if c.get("auto") else len(needs))
                needs += [] if c.get("auto") else r["needs"]
                if r["rc"] != 0 and not c.get("keep"):
                    break
            r = {"rc": r["rc"], "needs": needs}
            out.append({**r, "snap": snap(w.home(), w.work), "llm": None, "reqs": read_reqs(dirs) if w.probe is not None else None,
                        "trace": trace_take(td, seen)})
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


def screen_path(sc, name=""):
    td = trace_dir(name, "screen")
    seen = set()
    port = _port()
    pr = _probe(sc)
    extra = [] if pr is None else ["--probe"] + (["--book", pr["book"]] if pr["book"] else []) + (["--tape", pr["tape"]] if pr["tape"] else [])
    srv = subprocess.Popen([sys.executable, str(ROOT / "platform" / "backend" / "system_server.py"), "--port", str(port),
                            "--flow", sc["flow"], "--by", BY, *extra], cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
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
        if sc.get("custom"):                                # 내 파일 흐름 — 화면의 올리기 · 「이 파일로 흐름 짜기」와 같은 요청
            for path, body in (("/api/upload", _upload_body(sc)), ("/api/custom", _custom_body(sc))):
                r = api.post(path, body)
                if not r.get("ok"):
                    raise RuntimeError(f"내 파일 흐름 준비 화면 거부 — {r.get('why')}")
            s = api.get("/api/state")
        work = Path(s["home"]).parent
        trace_take(td, seen)
        for i, st in enumerate(sc["stages"]):
            sv = st["screen"]
            bad = next((x for x in (api.post("/api/layers", b) for b in st.get("layers", [])) if not x.get("ok")), None)
            if bad:                                         # 정보층 패널 조작(화면) — CLI 경로는 같은 함수로 파일을 고친다
                out.append({"rc": f"화면 거부 — {bad.get('why')}", "needs": [], "snap": {}, "llm": None})
                break
            n0 = len(s["steps"])                           # 이 단계가 붙이는 줄의 첫 번호 — 「더」 한 번이 여러 줄을 붙여도(견본 넣기) 다 잰다
            r = api.post("/api/start", {}) if sv.get("start") else api.post("/api/more", {"kind": sv["more"], "text": sv.get("text", "")})
            if not r.get("ok"):
                out.append({"rc": f"화면 거부 — {r.get('why')}", "needs": [], "snap": {}, "llm": None})
                break
            s = api.get("/api/state")
            step0 = n0 if not sv.get("start") else 0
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
            reqs = read_reqs([work / "live" / f"step{k}" for k in range(step0, len(s["steps"]))]) if pr is not None else None
            out.append({"rc": rc, "needs": needs, "snap": snap(s["home"], work), "llm": llm, "reqs": reqs, "trace": trace_take(td, seen)})
            if rc != 0 and not st.get("may_fail"):
                break
    finally:
        srv.kill()
        srv.wait()
    return out, work


# ---------------------------------------------------------------- 대조
def _req_text(r):
    """요청 한 건의 비교 글 — 메시지 전문 · 스키마 · 온도(임베딩은 입력 표본)."""
    return json.dumps({k: r.get(k) for k in ("messages", "schema", "temperature", "n_inputs", "sample")}, ensure_ascii=False, sort_keys=True)


#: 병렬 대조(`--concurrency N`, N>1) — 동시 호출은 보내는 차례가 실행마다 갈리므로 모든 태그를 **차례 없이**(보낸 요청 · 건수 · 부른 자리 ·
#: 산출물은 그대로) 대조한다. 기본(동시 수 1)은 차례까지 대조한다
PARALLEL = {"on": False}


def req_compare(a, b, work_a, work_b):
    """두 길의 요청 목록 → 태그별 `{화면, CLI, 같음, 첫 차이}` · 전체 같음. 같음 = 태그마다 녹화 키의 **차례까지** 같다."""
    import llm_live
    tags, out, ok = [], {}, True
    for r in a + b:
        t = r.get("tag")
        if r.get("kind") in ("chat", "embed") and t not in tags:
            tags.append(t)
    for t in tags:
        # 같음 = 녹화 키(요청 정규형) + 부른 자리(원본 코드의 파일:줄 함수)가 차례까지 같다
        ka = [(r["key"], r.get("at")) for r in a if r.get("tag") == t and r.get("kind") in ("chat", "embed")]
        kb = [(r["key"], r.get("at")) for r in b if r.get("tag") == t and r.get("kind") in ("chat", "embed")]
        # 임베딩은 **차례 없이** 대조한다 — 원본 05b65d8(B247 ⑤)부터 판정 좁히기 벡터를 저장 벡터로 만들며 만들 글을 노드 id(ULID —
        # 실행마다 새로 난다) 차례로 보낸다(`core/query/vectors._split`의 sorted). 같은 길을 두 번 돌려도 차례가 갈린다(원본 동작).
        # 보낸 글 · 건수 · 부른 자리는 그대로 같아야 한다
        unordered = t == "embed" or PARALLEL["on"]
        same = sorted(ka) == sorted(kb) if unordered else ka == kb
        first = None
        if not same:
            ra = [r for r in a if r.get("tag") == t and r.get("kind") in ("chat", "embed")]
            rb = [r for r in b if r.get("tag") == t and r.get("kind") in ("chat", "embed")]
            if unordered:
                ra, rb = sorted(ra, key=lambda r: r["key"]), sorted(rb, key=lambda r: r["key"])
            for i in range(max(len(ra), len(rb))):
                if i >= len(ra) or i >= len(rb):
                    first = f"{i + 1}번째 요청이 {'화면' if i >= len(ra) else 'CLI'} 쪽에 없다"
                    break
                if ra[i].get("at") != rb[i].get("at"):
                    first = f"{i + 1}번째 요청을 부른 자리가 다르다 — 화면 {ra[i].get('at')} / CLI {rb[i].get('at')}"
                    break
                xa = llm_live.norm_text(_req_text(ra[i]), (str(work_a), str(ROOT)))
                xb = llm_live.norm_text(_req_text(rb[i]), (str(work_b), str(ROOT)))
                if xa != xb:
                    k = next((j for j in range(min(len(xa), len(xb))) if xa[j] != xb[j]), min(len(xa), len(xb)))
                    first = f"{i + 1}번째 요청 {k}자째부터 — 화면 …{xa[max(0, k - 60):k + 80]}… / CLI …{xb[max(0, k - 60):k + 80]}…"
                    break
            if first is None:
                first = "녹화 키가 다르나 비교 글은 같다(모델 이름 밖의 칸 — 직접 볼 것)"
        ok = ok and same
        out[t] = {"screen": len(ka), "cli": len(kb), "same": same, "first": first}
    errs = [(r.get("tag"), r.get("error")) for r in a if r.get("kind") == "error"], [(r.get("tag"), r.get("error")) for r in b if r.get("kind") == "error"]
    if [e[0] for e in errs[0]] != [e[0] for e in errs[1]]:
        ok = False                                         # 요청 뒤 예외가 한 길에만 — 받는 쪽 처리가 갈렸다
    return out, ok, errs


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


def compare(name, sc, scr, cli, works=(None, None), tagsum=None):
    lines, ok = [f"■ {name} — {sc.get('what', '')}" + (" [실호출 탐침]" if sc.get("probe") else "")], True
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
        head = len(lines)
        lines.append(f"  [{i + 1}] {st['name']}: {'같음' if good else '다름'} — rc 화면 {a['rc']} / CLI {b['rc']} · "
                     f"물음 {len(sa)} / {len(sb)} · 산출물 {'같음' if not d else '다름(' + ', '.join(kinds) + ')'}")
        lines.append(f"       물은 자리: {' · '.join(s for s, _ in sa) or '없음'}")
        if sa != sb:
            lines.append(f"       CLI 쪽 자리: {' · '.join(s for s, _ in sb) or '없음'}")
        lines.append(f"       LLM 기록(화면 경로): {_llm_line(a['llm'])}" + (f" — 기대했는데 없음 {miss}" if miss else ""))
        nosite = [x for x in st.get("expect_sites") or [] if x not in {s for s, _ in sa}]
        if nosite:                               # 이 단계에서 서야 할 판단 자리(실호출 전용 자리 등)가 화면 경로에 서지 않았다
            good = ok = False
            lines[head] = lines[head].replace(": 같음 —", ": 다름 —")
            lines.append(f"       기대한 판단 자리가 서지 않음: {nosite}")
        if sc.get("probe"):
            rq, rok, errs = req_compare(a.get("reqs") or [], b.get("reqs") or [], works[0], works[1])
            want_t = list(st.get("expect_tags") or [])
            gone = [t for t in want_t if t not in rq or not rq[t]["screen"]]
            if not rok or gone:
                good = False
                ok = False
                lines[head] = lines[head].replace(": 같음 —", ": 다름 —")
            lines.append(f"       LLM 입력(보내기 직전 요청 · 화면 / CLI): "
                         + (" · ".join(f"{t} {v['screen']}/{v['cli']} {'같음' if v['same'] else '다름'}" for t, v in rq.items()) or "없음")
                         + (f" — 기대한 태그가 불리지 않음 {gone}" if gone else ""))
            for t, v in rq.items():
                if not v["same"]:
                    lines.append(f"         {t}: {v['first']}")
            if errs[0] or errs[1]:
                lines.append(f"       요청 뒤 오류(화면 {len(errs[0])} / CLI {len(errs[1])}): {(errs[0] or errs[1])[:2]}")
            if tagsum is not None:
                for t, v in rq.items():
                    s_ = tagsum.setdefault(t, {"n": 0, "same": True, "where": []})
                    s_["n"] += v["screen"]
                    s_["same"] = s_["same"] and v["same"]
                    s_["where"].append(f"{name}/{st['name']}")
        ta, tb = a.get("trace"), b.get("trace")
        if ta is not None and tb is not None:              # 지도 줄(흐름 추적) — 두 길이 같은 조건 · 같은 갈래를 지났나
            ha, hb = set(ta["hits"]), set(tb["hits"])
            if ha != hb:
                good = ok = False
                lines[head] = lines[head].replace(": 같음 —", ": 다름 —")
            nr = lambda h: len({flow_map.rid(k) for k in h})               # noqa: E731 — 줄 수(지점 id는 줄로 모은다)
            lines.append(f"       지도 줄(닿은 조건 · 갈래): 화면 {nr(ha)} / CLI {nr(hb)} · 지점 화면 {sum('#' in k for k in ha)} / "
                         f"CLI {sum('#' in k for k in hb)} · {'같음' if ha == hb else '다름'}"
                         + (f" — 화면만 {sorted(ha - hb)[:12]}" if ha - hb else "") + (f" · CLI만 {sorted(hb - ha)[:12]}" if hb - ha else ""))
            sq = [k for k in ta["seq"] if "#" not in k]
            lines.append(f"         차례: {' → '.join(sq[:30])}{' …' if len(sq) > 30 else ''}")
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
    ap.add_argument("--concurrency", type=int, default=1, help="실호출 탐침의 LLM 동시 수(원본 B247 LLM_CONCURRENCY) — 기본 1은 요청 차례까지 "
                    "대조 · 2 이상이면 두 길 모두 그 동시 수로 돌리고 요청은 차례 없이 대조한다")
    ap.add_argument("--trace", metavar="DIR", help="흐름 추적기를 켠다 — 단계마다 지도 줄(조건 · 갈래) 닿음을 두 길에서 대조하고 DIR에 남긴다"
                    " (덮음: platform/tools/flow_map.py cover DIR)")
    a = ap.parse_args(argv)
    os.environ["PROBE_CONCURRENCY"] = str(max(1, a.concurrency))   # 화면 서버(probe_env) · CLI 세계(llm_live.live_env)가 같은 값을 읽는다
    PARALLEL["on"] = a.concurrency > 1
    if a.trace:
        trace_on(a.trace)
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    scs = sorted(SCEN.glob("*.json"))
    if a.only:
        scs = [p for p in scs if p.stem in a.only]
    all_ok, tagsum = True, {}
    for p in scs:
        sc = json.loads(p.read_text(encoding="utf-8"))
        scr, w1 = screen_path(sc, p.stem)
        cli, w2 = cli_path(sc, p.stem)
        lines, ok = compare(p.stem, sc, scr, cli, (w1, w2), tagsum)
        print("\n".join(lines), flush=True)
        all_ok = all_ok and ok
        if a.keep:
            print(f"  (화면 세계 {w1} · CLI 세계 {w2})")
        else:
            for w in (w1, w2):
                if w:
                    shutil.rmtree(w, ignore_errors=True)
    if tagsum:
        print("\n[실호출 탐침] 합격 줄 — 화면 경로와 CLI 경로가 보낸 요청(보내기 직전 전문)")
        for t in PASS9:
            v = tagsum.get(t)
            print(f"  {t:11} " + (f"{'같음' if v['same'] else '다름'} · 화면 요청 {v['n']}건 · {', '.join(v['where'])}" if v else "닿지 않음"))
        rest = sorted(set(tagsum) - set(PASS9))
        if rest:
            print("  (그 밖 태그) " + " · ".join(f"{t} {'같음' if tagsum[t]['same'] else '다름'} {tagsum[t]['n']}건" for t in rest))
    print(f"\n[path_compare] {'통과 — 화면 경로와 CLI 경로가 단계마다 같다' if all_ok else '다름 있음'} ({len(scs)} 시나리오)")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
