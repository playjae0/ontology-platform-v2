# -*- coding: utf-8 -*-
"""작업대 서버 — 흐름(`flows.py` — 인입 · 등록 · 준비 명령 묶음)의 시스템 명령을 자식 프로세스로 `--io json` 실행하고 need · 이벤트를 화면에 중계한다.

사용:
    python platform/backend/system_server.py [--port 8765] [--by 이름] [--flow cp01] [--open]
    → http://127.0.0.1:8765

지키는 것 (SYSTEM_BASE.md · 요청문 P6):
- 시스템을 import하지 않는다. 시스템은 `run.py` 자식 프로세스로만 부른다.
- 상태 루트에 직접 쓰지 않는다. 쓰기는 시스템 명령이 한다. 서버가 쓰는 것은 제 작업 자리(`work/`)의 작업 기록뿐이다.
- 기본은 mock 세계다. 띄울 때마다 임시 자리에 `tests/fixtures` 사본 + `init --fresh --all` + `bootstrap`으로 새 세계를 만든다.
- **실호출 탐침 모드**(`--probe`): 원본 실호출 경로(`USE_MOCK=0`)로 돈다. 게이트웨이 HTTP 한 자리(`gateway._post`)만
  `platform/tools/llm_live.py`의 가짜 응답기가 받는다(자식 프로세스에 `live_site/sitecustomize.py`가 깔린다 · 주소는 풀리지 않는
  `llm-live-probe.invalid` — **실제 전송 0건**). 보내기 직전 요청 전문은 명령 줄마다 `work/live/step<i>/requests.jsonl`에 남는다.
  답은 답 책(기본 `platform/tools/live_books/mock_equiv.json`) 또는 녹화 테이프(`--tape`)에서 온다.

표준 라이브러리만 쓴다(설치 0 — 사내 PC 반입이 쉽다). 요청문의 웹소켓 대신 오래 기다리는 GET(long-poll)으로 중계한다.
Windows(PowerShell) · macOS · Linux 같은 코드 — pty · /proc · 셸에 기대지 않는다. 자식과는 UTF-8 파이프로만 주고받는다.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flows  # noqa: E402 — 같은 폴더의 흐름 목록
import views  # noqa: E402 — 시스템 산출물 읽기(쓰기 0)

ROOT = Path(__file__).resolve().parents[2]          # 레포 루트 = 시스템 사본
WEB = ROOT / "platform" / "web"
RS = b"\x1e"
TAP = ROOT / "platform" / "backend" / "llm_tap.py"
#: 게이트웨이 설정 키 — 하위 실행에서 뺀다(시스템 `core/llm/gateway.CONFIG_KEYS`와 같은 목록 · import 하지 않으려고 적어 둔다)
CONFIG_KEYS = ("LLM_GATEWAY_URL", "LLM_API_KEY", "CHAT_MODEL", "EMBED_MODEL", "EMBED_BACKEND", "EMBED_GATEWAY_URL",
               "CANDIDATE_NARROW", "CHAT_TEMPERATURE", "PROGRESS_EVERY", "LLM_TIMEOUT", "LLM_RETRY", "LLM_CONTEXT_TOKENS",
               "EMBED_BATCH", "EMBED_SAVE_EVERY", "IMAGE_MAX_EDGE", "IMAGE_QUALITY")


#: 실호출 탐침 — 가짜 게이트웨이 주소 · 모델(`platform/tools/llm_live.py`의 FAKE_URL · FAKE_MODEL · FAKE_EMBED와 같다)
FAKE_URL = "http://llm-live-probe.invalid/v1"
LIVE_SITE = ROOT / "platform" / "tools" / "live_site"
DEFAULT_BOOK = ROOT / "platform" / "tools" / "live_books" / "mock_equiv.json"
#: 실호출 세계에서 내장 이름(cp · pfmea)은 등록할 수 없다(원본 registry — 11 보고 원본 안건 1) — `_live`를 붙여 먼저 등록한다
#: (`llm_live.PREP_BUILTIN`과 같다 · 사내도 쓸 유형을 먼저 register한다). 그 뒤 CP01 · PFMEA01은 지문 스캔이 이 형식을 고른다.
PREP_BUILTIN = (("cp_live", "process", "tests/fixtures/raw/CP01.xlsx"), ("pfmea_live", "quality", "tests/fixtures/raw/PFMEA01.xlsx"))


def capture_missing():
    """쪽 캡처 길(PyMuPDF)이 이 기계에 없는가 — 없으면 실호출 pptx · pdf 인입은 사전 점검이 파싱 전에 멈춘다(preflight)."""
    import importlib.util
    return importlib.util.find_spec("pymupdf") is None and importlib.util.find_spec("fitz") is None


def probe_env(work, book=None, tape=None):
    """실호출 탐침 환경 — `llm_live.live_env`와 같은 규칙(USE_MOCK=0 · 설정 파일 끔 · 가짜 주소 · 재시도 0 · 바이트코드 끔).

    서버는 시스템을 import하지 않으므로 게이트웨이 설정 키 목록은 위 `CONFIG_KEYS`(원본과 같은 목록)를 쓴다."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONTO_") and k not in CONFIG_KEYS}
    env.update(USE_MOCK="0", ONTO_CONFIG=os.devnull, ONTO_HOME=str(work / "state_live"), LLM_GATEWAY_URL=FAKE_URL,
               CHAT_MODEL="probe-chat", EMBED_MODEL="probe-embed", LLM_RETRY="0", LLM_TIMEOUT="5",
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               ONTO_LIVE_OUT=str(work / "live" / "setup"), ONTO_LIVE_ROOTS=str(work),
               ONTO_LIVE_ANSWER="replay" if tape else "book", ONTO_LIVE_BOOK=str(book or DEFAULT_BOOK))
    if tape:
        env["ONTO_LIVE_TAPE"] = str(tape)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(LIVE_SITE), env.get("PYTHONPATH"))))
    (work / "live" / "setup").mkdir(parents=True, exist_ok=True)
    return env


def drive_auto(args, env, by, timeout=600):
    """준비 줄 한 번 — `--io json`으로 돌리며 묻는 자리마다 **첫 선택지**로 답한다(`llm_live.drive`와 같은 규칙) · `(rc, 화면 줄)`."""
    p = subprocess.Popen([sys.executable, str(ROOT / "run.py"), *args, "--io", "json", "--by", by], cwd=str(ROOT), env=env,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    out, rc, buf = [], None, b""
    try:
        while True:
            ch = p.stdout.read1(65536)
            if not ch:
                break
            buf += ch
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.startswith(RS):
                    out.append(line.decode("utf-8", "replace"))
                    continue
                msg = json.loads(line[1:].decode("utf-8"))
                if msg.get("t") == "end":
                    rc = msg.get("rc")
                if msg.get("t") != "need":
                    continue
                opts = msg.get("options") or []
                ans = {"say": opts[0].get("say", "")} if opts else {"say": ""}
                try:
                    p.stdin.write((json.dumps({"need": msg["id"], "by": by, **ans}, ensure_ascii=False) + "\n").encode("utf-8"))
                    p.stdin.flush()
                except (BrokenPipeError, OSError):
                    break
    finally:
        got = p.wait()
        timer.cancel()
    return (rc if rc is not None else got), "\n".join(out)


def mock_env(work):
    """격리된 mock 실행 환경 — `gateway.isolated_env`와 같은 규칙(ONTO_* · 설정 키 빼기 · USE_MOCK=1 · 설정 파일 끔)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONTO_") and k not in CONFIG_KEYS}
    env.update(USE_MOCK="1", ONTO_CONFIG=os.devnull, ONTO_FIXTURES=str(work / "fixtures"),
               ONTO_MOCK_HOME=str(work / "state_mock"), PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    return env


def system(args, env, timeout=300):
    """시스템 명령 한 번 — `(rc, 표준 출력)`."""
    r = subprocess.run([sys.executable, str(ROOT / "run.py"), *args], cwd=str(ROOT), env=env, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout)
    return r.returncode, r.stdout + r.stderr


class World:
    """mock 세계 하나와 그 위에서 도는 흐름 하나(명령 줄 여럿) — need · 이벤트 · 화면 줄을 모아 둔다."""

    def __init__(self, flow, by, probe=None):
        """`probe` — 없으면 mock 세계 · `{"book": 답 책, "tape": 녹화 폴더}`면 실호출 탐침 세계(위 `probe_env`).
        흐름이 `probe`를 지니면(실호출 경로에서만 서는 판단 자리 — flows.PRECARD) 서버가 mock이어도 그 흐름만 탐침 세계로 돈다(`_probe_of`)."""
        self.by, self.flow, self.server_probe = by, flows.BY_ID[flow], probe
        self.probe = self._probe_of(self.flow)
        self.lock, self.cond = threading.Lock(), threading.Condition(threading.Lock())
        self.proc, self.ver, self.gen = None, 0, 0
        self.fresh()

    # ---------------------------------------------------------------- 세계
    def _probe_of(self, flow):
        """그 흐름의 세계 — 흐름의 `probe`(답 책 · 레포 상대 경로)가 있으면 탐침(서버의 테이프는 그대로 쓴다) · 없으면 서버가 띄운 그대로."""
        own = flow.get("probe")
        if own is None:
            return self.server_probe
        return {"book": str(ROOT / own["book"]) if own.get("book") else (self.server_probe or {}).get("book"),
                "tape": (self.server_probe or {}).get("tape")}

    def _prep(self, a, res):
        """준비 줄 하나 — `(argv, rc)`를 돌려주고, 그 화면 줄(시스템 문면 그대로 · 끝 60줄)은 `setup_out`에 둔다.
        정보층 준비(bootstrap)가 멈추면 원본은 그 까닭과 다음 줄을 화면 줄로 말한다 — 작업대도 rc만이 아니라 그 줄을 보인다."""
        rc, out = res
        lines = out.splitlines() if isinstance(out, str) else [str(x) for x in (out or [])]
        self.setup_out.append({"cmd": " ".join(a), "rc": rc, "lines": [ln for ln in lines if ln.strip()][-60:]})
        return (a, rc)

    def fresh(self, flow=None):
        self.stop()
        self.setup_out = []
        if flow:
            self.flow = flows.BY_ID[flow]
            self.probe = self._probe_of(self.flow)
        self.work = Path(tempfile.mkdtemp(prefix="workbench_"))
        (self.work / "gen").mkdir()
        self.notes = []                                   # 탐침 세계가 명령에 손댄 것(화면 줄 · 보고에 남긴다)
        if self.probe is None:
            shutil.copytree(ROOT / "tests" / "fixtures", self.work / "fixtures", ignore=shutil.ignore_patterns("__pycache__"))
            self.env = mock_env(self.work)
            self.setup = [self._prep(a, system(a, self.env)) for a in (["init", "--fresh", "--all"], ["bootstrap"])]
        else:
            self.env = probe_env(self.work, self.probe.get("book"), self.probe.get("tape"))
            # 실호출 루트는 레포 seed를 덮지 않는다(운영과 같다 — 사내는 사람이 층 자산을 놓는다) · 여기서는 mock 세계와 같은 레포 seed 층을 놓는다
            shutil.copytree(ROOT / "layers", self.home() / "layers", ignore=shutil.ignore_patterns("__pycache__"))
            self.setup = [self._prep(a, system(a, self.env)) for a in (["init", "--fresh", "--all", "--yes"], ["bootstrap"])]
            for dt, layer, doc in PREP_BUILTIN:
                for a in (["register", "generate", dt, layer, doc], ["register", "confirm", dt, "--by", self.by]):
                    self.setup.append(self._prep(a, drive_auto(a, self.env, self.by)))
        self.setup += [(["준비", json.dumps(x, ensure_ascii=False)], self._pre(x)) for x in self.flow.get("pre", [])]
        self.needs, self.events, self.screen, self.answers, self.rejected = [], [], [], {}, {}
        self.rc, self.cmd = None, None
        self.gen += 1
        self.steps = [{"cmd": self._argv(s["cmd"]), "ask": s["ask"], "keep": s.get("keep", False), "rc": None} for s in self.flow["steps"]]
        self.at = -1
        self._grid = None
        self._bump()

    def _argv(self, cmd):
        out = [c.replace("{GEN}", str(self.work / "gen")) for c in cmd]
        if self.probe is None:
            return out
        out = [c for c in out if c != "--allow-mock"]            # 실호출 경로 — mock 산출 허락은 필요 없다(11 판정표 「맞음」)
        if out[:1] == ["ingest-file"] and "--no-capture" not in out and capture_missing() \
                and any(c.lower().endswith((".pptx", ".ppt", ".pdf")) for c in out[1:]):
            out.append("--no-capture")                           # 원본이 안내하는 대체 손잡이 — 화면 줄에 이유를 남긴다
            note = "쪽 캡처 길(PyMuPDF)이 이 기계에 없다 — 원본 사전 점검이 파싱 전에 멈추므로 --no-capture를 붙였다"
            if note not in self.notes:
                self.notes.append(note)
        return out

    def doc(self):
        return self._argv([self.flow["doc"]])[0]

    def _pre(self, x):
        """흐름의 준비 한 가지 — 파일 사본 · 시험 덱(레포 `tests/fixtures/make_ppt`) · 손잡이(`knobs.json`) · 돌려주는 것 0/1."""
        try:
            if "copy" in x:
                shutil.copy(ROOT / x["copy"], self.work / "gen" / x["to"])
            elif "ppt" in x:
                code = ("import sys;sys.path.insert(0,'tests');from fixtures.make_ppt import build_interpret;"
                        f"build_interpret(sys.argv[1])")
                subprocess.run([sys.executable, "-c", code, str(self.work / "gen" / x["ppt"])], cwd=str(ROOT), env=self.env,
                               check=True, capture_output=True, timeout=120)
            elif "regen" in x:                          # mock 재생성 답(flows.MOCK_REGEN) — 이 세계의 fixture 사본에만
                if self.probe is not None:                 # 실호출 탐침 — 재생성 답은 답 책 · 테이프가 준다(llm_live.pre와 같다)
                    return 0
                fx = self.work / "fixtures" / "fixtures"
                for n in range(1, int(x.get("upto", 30)) + 1):
                    shutil.copy(ROOT / (x["src"] + ".py"), fx / "adapters" / f"{x['regen']}_rev{n}.py")
                    shutil.copy(ROOT / (x["src"] + ".json"), fx / "schemas" / f"{x['regen']}_rev{n}.json")
            elif "knobs" in x:
                home = self.home()
                home.mkdir(parents=True, exist_ok=True)
                (home / "knobs.json").write_text(json.dumps(x["knobs"]), encoding="utf-8")
            return 0
        except Exception:                                  # noqa: BLE001 — 준비 실패는 화면에 rc 1로
            return 1

    def log(self, **rec):
        """작업 기록(요청문 P6 — 명령 · 문서 · 사람 · need→답 쌍) — 작업 자리의 JSONL 한 줄."""
        rec["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(self.work / "worklog.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _bump(self):
        with self.cond:
            self.ver += 1
            self.cond.notify_all()

    # ---------------------------------------------------------------- 흐름
    def start(self):
        if self.cmd:
            if self.running():
                return False, "이미 돌고 있다"
            self.fresh()
        self.cmd = [s["cmd"] for s in self.steps]
        self.log(flow=self.flow["id"], cmds=self.cmd, by=self.by)
        threading.Thread(target=self._run, args=(self.gen,), daemon=True).start()
        self._bump()
        return True, None

    #: 흐름이 끝난 뒤 **같은 세계에서** 이어 치는 명령 — 화면 조작이 만든 글을 시스템 명령으로(서버가 명령을 짓는다 · 화면은 글만 보낸다).
    #: 등록 → 확정 → 인입이 **같은 문서 · 같은 세계**로 이어진다(흐름의 `then`에 있는 것만).
    MORE = {"instruct": lambda w, text: ["register", "review", w.flow["reg_type"], "--allow-mock", "--instruct", text],
            "confirm": lambda w, text: ["register", "confirm", w.flow["reg_type"], "--allow-mock"],
            "ingest": lambda w, text: ["ingest-file", w.doc(), "--doc-type", w.flow["reg_type"], "--allow-mock", "--step"]}

    def more(self, kind, text):
        """등록 격자 조작(헤더 행 · 열 ↔ 필드 클릭)이 지은 지시 글 → `register review <형식> --instruct "<글>"`, 또는 확정 · 인입 한 줄을 이어 돈다."""
        # 사람이 친 글 그대로 보낸다 — 줄은 살리고(시스템의 지시 해석이 줄을 문장 경계로 읽는다) 줄 안의 겹친 빈칸만 하나로
        text = "\n".join(" ".join(ln.split()) for ln in str(text or "").splitlines() if ln.strip())
        if kind not in self.MORE or not self.flow.get("reg_type") or kind not in self.flow.get("then", ["instruct"]):
            return False, "이 흐름에는 이어 칠 명령이 없다"
        if kind == "instruct" and not text:
            return False, "보낼 지시 글이 비었다"
        if not self.cmd:
            return False, "흐름을 먼저 시작한다"
        if self.running():
            return False, "시스템이 아직 돌고 있다"
        st = {"cmd": self._argv(self.MORE[kind](self, text)), "ask": True, "keep": False, "rc": None, "more": True, "kind": kind}
        with self.lock:
            self.steps.append(st)
            self.cmd.append(st["cmd"])
            self.rc = None
            start = len(self.steps) - 1
        self.log(more=kind, cmd=st["cmd"], by=self.by)
        threading.Thread(target=self._run, args=(self.gen, start), daemon=True).start()
        self._bump()
        return True, None

    def running(self):
        return self.at >= 0 and self.rc is None

    def _run(self, gen, start=0):
        for i, st in enumerate(self.steps):
            if i < start:
                continue
            if gen != self.gen:                        # 그 사이 새 세계 — 옛 흐름은 끝낸다
                return
            with self.lock:
                self.at = i
            # run.py를 LLM 관측(tap)으로 감싸 돈다 — 게이트웨이에 들어간 것 · 나온 것을 이 줄의 tap 파일에(동작은 run.py 그대로 ·
            # path_compare.py가 tap 없이 돈 CLI 경로와 산출물이 같음을 잰다)
            tap = self.work / "llm" / f"step{i}.jsonl"
            tap.parent.mkdir(exist_ok=True)
            env = {**self.env, "ONTO_LLM_TAP": str(tap)}
            if self.probe is not None:                 # 탐침 — 이 줄의 보내기 직전 요청은 이 줄의 폴더에(가짜 응답기 기록)
                (self.work / "live" / f"step{i}").mkdir(parents=True, exist_ok=True)
                env["ONTO_LIVE_OUT"] = str(self.work / "live" / f"step{i}")
            p = subprocess.Popen([sys.executable, str(TAP), *st["cmd"], "--io", "json", "--by", self.by], cwd=str(ROOT),
                                 env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            with self.lock:
                self.proc = p
            if self.probe is not None and i == start:
                self.screen.append("[탐침] 실호출 경로(USE_MOCK=0) · 가짜 응답기 — 실제 전송 0건 · 답은 "
                                   + ("녹화 테이프" if self.probe.get("tape") else "답 책") + "".join(" · " + x for x in self.notes))
            self.screen.append(f"$ python run.py {' '.join(st['cmd'])}")
            self._bump()
            rc = self._pump(p, i, st["ask"])
            if gen != self.gen:
                return
            with self.lock:
                st["rc"] = rc
            self.log(step=i, end=rc)
            self._bump()
            if rc != 0 and not st.get("keep"):          # keep = 준비 단계가 멈춰도(rc≠0) 남긴 기록으로 다음 줄을 돈다
                break
        with self.lock:
            self.rc = next((s["rc"] for s in self.steps[start:] if s["rc"] not in (None, 0) and not s.get("keep")), 0)
            self.at = len(self.steps) if self.rc == 0 else self.at
        self._bump()

    def _pump(self, p, step, ask):
        buf, rc = b"", None
        while True:
            ch = p.stdout.read1(65536)
            if not ch:
                break
            buf += ch
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                rc = self._line(line, p, step, ask, rc)
        if buf:
            rc = self._line(buf, p, step, ask, rc)
        got = p.wait()
        return rc if rc is not None else got

    def _line(self, line, p, step, ask, rc):
        auto = None
        with self.lock:
            if not line.startswith(RS):
                self.screen.append(line.decode("utf-8", "replace"))
            else:
                try:
                    msg = json.loads(line[1:].decode("utf-8"))
                except ValueError:
                    self.screen.append(line[1:].decode("utf-8", "replace"))
                    return rc
                msg["step"] = step
                if msg.get("t") == "need":
                    msg["auto"] = not ask
                    self.needs.append(msg)
                    if not ask:                        # 준비 단계 — 그 묻는 줄의 기본(Enter · 계속은 c)
                        auto = {"say": "c" if msg.get("kind") == "go" else ""}
                elif msg.get("t") == "end":
                    rc = msg.get("rc")
                else:
                    self.events.append(msg)
                    if msg.get("ev") == "통로 오류" and msg.get("need") in self.answers:
                        # 시스템이 그 답을 거부했다 — 같은 need를 다시 묻고 있다(화면에 다시 연다)
                        self.rejected[msg["need"]] = {"answer": self.answers.pop(msg["need"]), "why": msg.get("why")}
        if auto is not None:
            self._send(msg, auto, "자동")
        self._bump()
        return rc

    def _send(self, need, ans, by):
        line = json.dumps({"need": need["id"], "by": self.by, **ans}, ensure_ascii=False) + "\n"
        try:
            self.proc.stdin.write(line.encode("utf-8"))
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as e:
            return False, f"보내지 못했다 — {e}"
        with self.lock:
            self.answers[(need["step"], need["id"])] = {**ans, **({"auto": True} if by == "자동" else {})}
            self.rejected.pop((need["step"], need["id"]), None)
        self.log(step=need["step"], need=need["id"], site=need.get("site"), by=by, answer=ans)
        return True, None

    def open_need(self):
        n = self.needs[-1] if self.needs else None
        if not n or (n["step"], n["id"]) in self.answers or n["step"] != self.at or not self.proc or self.proc.poll() is not None:
            return None
        return n

    def answer(self, body):
        """화면의 답 하나를 자식에게 — `{"need", "say"}` 또는 `{"need", "pick"}`(사람 이름은 서버의 `--by`)."""
        with self.lock:
            n = self.open_need()
            if n is None:
                return False, "지금 묻는 need가 없다"
            if body.get("need") != n["id"] or body.get("step", n["step"]) != n["step"]:
                return False, f"지금 묻는 need는 {n['step']}·{n['id']}"
        ans = {"pick": body["pick"]} if "pick" in body else {"say": str(body.get("say", ""))}
        ok, why = self._send(n, ans, self.by)
        self._bump()
        return ok, why

    def stop(self):
        p = getattr(self, "proc", None)
        if p and p.poll() is None:
            p.kill()
            p.wait()

    # ---------------------------------------------------------------- 보기
    def state(self, since=0, wait=0.0):
        """`since`보다 새 판이 날 때까지 최대 `wait`초 기다린 뒤 지금 상태 전부."""
        with self.cond:
            if wait and self.ver <= since:
                self.cond.wait(wait)
            ver = self.ver
        with self.lock:
            return {"ver": ver, "mode": "probe" if self.probe is not None else "mock", "notes": self.notes, "flow": self.flow["id"], "doc": self.doc(), "by": self.by, "cmd": self.cmd, "running": self.running(),
                    "rc": self.rc, "at": self.at, "steps": self.steps, "setup": self.setup, "setup_out": self.setup_out, "needs": self.needs,
                    "answers": {f"{k[0]}:{k[1]}": v for k, v in self.answers.items()},
                    "rejected": {f"{k[0]}:{k[1]}": v for k, v in self.rejected.items()},
                    "events": self.events, "screen": self.screen[-600:], "home": str(self.home())}

    def llm(self):
        """명령 줄마다 LLM 지점에 들어간 것 · 나온 것(tap 기록 — llm_tap.py) — 화면의 「보낸 것 · 받은 것 · 반영」 재료."""
        out = []
        for i, st in enumerate(self.steps):
            f = self.work / "llm" / f"step{i}.jsonl"
            rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] if f.exists() else []
            c = Path(str(f) + ".counts.json")
            counts = json.loads(c.read_text(encoding="utf-8")) if c.exists() else {}
            out.append({"step": i, "cmd": st["cmd"], "kind": st.get("kind"), "rows": rows, "counts": counts, "live": self.live_rows(i)})
        return {"steps": out, "mode": "probe" if self.probe is not None else "mock"}

    def live_rows(self, i, cap=6000):
        """탐침 — 그 명령 줄이 가짜 응답기에 보낸 요청(보내기 직전 전문 · 녹화 키 · 엄격 규칙 · 준 답). mock 세계면 빈 목록."""
        f = self.work / "live" / f"step{i}" / "requests.jsonl"
        if self.probe is None or not f.exists():
            return []
        rows = []
        for ln in f.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            if r.get("kind") not in ("chat", "embed", "error"):
                continue
            msgs = json.dumps(r.get("messages"), ensure_ascii=False) if r.get("messages") is not None else None
            rows.append({"seq": r.get("seq"), "kind": r["kind"], "tag": r.get("tag"), "at": r.get("at"), "key": r.get("key"),
                         "n_messages": r.get("n_messages"), "chars": r.get("chars"), "images": r.get("images"),
                         "strict_issues": r.get("strict_issues"), "answered": r.get("answered"), "error": r.get("error"),
                         "messages": msgs if msgs is None or len(msgs) <= cap else msgs[:cap] + f" … (+{len(msgs) - cap}자)",
                         "answer": (r.get("answer") or "")[:cap], "n_inputs": r.get("n_inputs")})
        return rows

    def home(self):
        return Path(self.env["ONTO_HOME"] if self.probe is not None else self.env["ONTO_MOCK_HOME"])

    def doc_id(self):
        return Path(self.doc()).stem if self.flow.get("doc") else None

    def views(self, what):
        """화면 재료 — 시스템 산출물 읽기(`views.py`) · 등록 열 대장 · 구조 겹침(파싱 계약) · 셀 판정(판정 대장 + 그래프)."""
        if what == "ledger":
            return views.ledger_view(self.home(), self.flow.get("reg_type")) if self.flow.get("reg_type") else {"none": True}
        if what == "schema":
            return views.schema_view(self.home(), self.work, self.flow.get("reg_type")) if self.flow.get("reg_type") else {"none": True}
        if not self.doc_id() or not self.grid().get("sheets"):
            return {"none": True}
        if what == "parsed":
            return views.parsed_view(self.home(), self.doc_id(), self.grid())
        if what == "cells":
            return views.cells_view(self.home(), self.doc_id(), self.grid())
        return {"none": True}

    def grid(self):
        if self._grid is None and not self.flow.get("doc"):   # 문서 없는 흐름(골격 확정) — 원본 보기 대신 안내
            self._grid = {"none": True, "note": self.flow.get("hint") or "이 흐름은 문서를 읽지 않는다 — 판단 재료는 오른쪽 카드"}
        if self._grid is None:
            rc, out = system(["show", "grid", self.doc(), "--json"], self.env)
            self._grid = next((json.loads(ln) for ln in out.splitlines() if ln.startswith("{")),
                              {"error": f"show grid rc {rc}", "out": out[-2000:]})
        return self._grid


class Handler(BaseHTTPRequestHandler):
    world: World = None

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path, _, q = self.path.partition("?")
        qs = dict(p.split("=", 1) for p in q.split("&") if "=" in p)
        if path in ("/", "/index.html"):
            return self._send(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/state":
            since = int(qs.get("since", "0") or 0)
            return self._send(200, self.world.state(since, wait=min(float(qs.get("wait", "0") or 0), 25.0)))
        if path == "/api/grid":
            return self._send(200, self.world.grid())
        if path in ("/api/ledger", "/api/schema", "/api/parsed", "/api/cells"):
            return self._send(200, self.world.views(path.rsplit("/", 1)[1]))
        if path == "/api/llm":
            return self._send(200, self.world.llm())
        if path == "/api/flows":
            return self._send(200, {"flows": flows.public(), "now": self.world.flow["id"]})
        return self._send(404, {"error": "없는 자리"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"ok": False, "why": "JSON이 아니다"})
        if self.path == "/api/start":
            ok, why = self.world.start()
        elif self.path == "/api/answer":
            ok, why = self.world.answer(body)
        elif self.path == "/api/more":
            ok, why = self.world.more(body.get("kind"), body.get("text"))
        elif self.path == "/api/reset":
            self.world.fresh()
            ok, why = True, None
        elif self.path == "/api/flow":
            if body.get("flow") not in flows.BY_ID:
                return self._send(404, {"ok": False, "why": "없는 흐름"})
            self.world.fresh(body["flow"])
            ok, why = True, None
        else:
            return self._send(404, {"error": "없는 자리"})
        return self._send(200 if ok else 409, {"ok": ok, "why": why})


def main(argv=None):
    ap = argparse.ArgumentParser(description="작업대 첫 데모 서버 (mock · 표준 라이브러리)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--by", default="작업대")
    ap.add_argument("--flow", default="wb_reg", choices=sorted(flows.BY_ID), help="처음 고른 흐름(화면 문서함에서 바꾼다)")
    ap.add_argument("--open", action="store_true", help="준비되면 기본 브라우저로 연다")
    ap.add_argument("--probe", action="store_true",
                    help="실호출 탐침 — 원본 실호출 경로(USE_MOCK=0) · 가짜 응답기(실제 전송 0건) · 요청 전문 기록")
    ap.add_argument("--book", help="탐침 답 책(기본 platform/tools/live_books/mock_equiv.json)")
    ap.add_argument("--tape", help="탐침 답을 녹화 테이프에서(재생 — 테이프에 없는 요청이면 멈춘다)")
    a = ap.parse_args(argv)
    probe = {"book": a.book, "tape": a.tape} if (a.probe or a.book or a.tape) else None
    for f in (sys.stdout, sys.stderr):              # Windows 콘솔(cp949)에서도 한글 줄이 깨져 멈추지 않게
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    own = flows.BY_ID.get(a.flow, {}).get("probe")          # 흐름이 탐침 답 책을 가지면(14 회차 미리 카드) 서버 옵션 없이도 탐침
    print(f"[작업대] {'실호출 탐침' if probe or own else 'mock'} 세계 준비 중 — {a.flow}")
    Handler.world = World(a.flow, a.by, probe)
    print(f"[작업대] 준비됨 — {Handler.world.setup} · 작업 자리 {Handler.world.work}")
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"[작업대] http://{a.host}:{a.port} 에서 연다 (끝내려면 Ctrl-C)")
    if a.open:
        import webbrowser
        webbrowser.open(f"http://{a.host}:{a.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        Handler.world.stop()
        srv.server_close()


if __name__ == "__main__":
    main()
