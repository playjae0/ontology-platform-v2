# -*- coding: utf-8 -*-
"""작업대 첫 데모 서버 — 시스템 명령을 자식 프로세스로 `--io json` 실행하고 need · 이벤트를 화면에 중계한다.

사용:
    python platform/backend/system_server.py [--port 8765] [--by 이름] [--doc tests/fixtures/raw/CP01.xlsx]
    → http://127.0.0.1:8765

지키는 것 (SYSTEM_BASE.md · 요청문 P6):
- 시스템을 import하지 않는다. 시스템은 `run.py` 자식 프로세스로만 부른다.
- 상태 루트에 직접 쓰지 않는다. 쓰기는 시스템 명령이 한다. 서버가 쓰는 것은 제 작업 자리(`work/`)의 작업 기록뿐이다.
- mock 세계만 쓴다. 띄울 때마다 임시 자리에 `tests/fixtures` 사본 + `init --fresh --all` + `bootstrap`으로 새 세계를 만든다.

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

ROOT = Path(__file__).resolve().parents[2]          # 레포 루트 = 시스템 사본
WEB = ROOT / "platform" / "web"
RS = b"\x1e"
#: 게이트웨이 설정 키 — 하위 실행에서 뺀다(시스템 `core/llm/gateway.CONFIG_KEYS`와 같은 목록 · import 하지 않으려고 적어 둔다)
CONFIG_KEYS = ("LLM_GATEWAY_URL", "LLM_API_KEY", "CHAT_MODEL", "EMBED_MODEL", "EMBED_BACKEND", "EMBED_GATEWAY_URL",
               "CANDIDATE_NARROW", "CHAT_TEMPERATURE", "PROGRESS_EVERY", "LLM_TIMEOUT", "LLM_RETRY", "LLM_CONTEXT_TOKENS",
               "EMBED_BATCH", "EMBED_SAVE_EVERY", "IMAGE_MAX_EDGE", "IMAGE_QUALITY")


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
    """mock 세계 하나와 그 위에서 도는 명령 하나 — need · 이벤트 · 화면 줄을 모아 둔다."""

    def __init__(self, doc, by):
        self.doc, self.by = doc, by
        self.lock, self.cond = threading.Lock(), threading.Condition(threading.Lock())
        self.proc, self.ver = None, 0
        self.fresh()

    # ---------------------------------------------------------------- 세계
    def fresh(self):
        self.stop()
        self.work = Path(tempfile.mkdtemp(prefix="workbench_"))
        shutil.copytree(ROOT / "tests" / "fixtures", self.work / "fixtures", ignore=shutil.ignore_patterns("__pycache__"))
        self.env = mock_env(self.work)
        self.setup = [(a, system(a, self.env)[0]) for a in (["init", "--fresh", "--all"], ["bootstrap"])]
        self.needs, self.events, self.screen, self.answers, self.rejected = [], [], [], {}, {}
        self.rc, self.cmd = None, None
        self._bump()

    def log(self, **rec):
        """작업 기록(요청문 P6 — 명령 · 문서 · 사람 · need→답 쌍) — 작업 자리의 JSONL 한 줄."""
        rec["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(self.work / "worklog.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _bump(self):
        with self.cond:
            self.ver += 1
            self.cond.notify_all()

    # ---------------------------------------------------------------- 명령
    def start(self):
        if self.proc and self.proc.poll() is None:
            return False, "이미 돌고 있다"
        if self.cmd:
            self.fresh()
        self.cmd = ["ingest-file", self.doc, "--allow-mock", "--step", "--io", "json", "--by", self.by]
        self.log(cmd=self.cmd, doc=self.doc, by=self.by)
        self.proc = subprocess.Popen([sys.executable, str(ROOT / "run.py"), *self.cmd], cwd=str(ROOT), env=self.env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        threading.Thread(target=self._pump, args=(self.proc,), daemon=True).start()
        self._bump()
        return True, None

    def _pump(self, p):
        buf = b""
        while True:
            ch = p.stdout.read1(65536)
            if not ch:
                break
            buf += ch
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self._line(line)
        if buf:
            self._line(buf)
        rc = p.wait()
        with self.lock:
            self.rc = rc if self.rc is None else self.rc
        self.log(end=self.rc)
        self._bump()

    def _line(self, line):
        with self.lock:
            if not line.startswith(RS):
                self.screen.append(line.decode("utf-8", "replace"))
            else:
                try:
                    msg = json.loads(line[1:].decode("utf-8"))
                except ValueError:
                    self.screen.append(line[1:].decode("utf-8", "replace"))
                    return
                if msg.get("t") == "need":
                    self.needs.append(msg)
                elif msg.get("t") == "end":
                    self.rc = msg.get("rc")
                else:
                    self.events.append(msg)
                    if msg.get("ev") == "통로 오류" and msg.get("need") in self.answers:
                        # 시스템이 그 답을 거부했다 — 같은 need를 다시 묻고 있다(화면에 다시 연다)
                        self.rejected[msg["need"]] = {"answer": self.answers.pop(msg["need"]), "why": msg.get("why")}
        self._bump()

    def answer(self, body):
        """화면의 답 하나를 자식에게 — `{"need", "say"}` 또는 `{"need", "pick"}`(사람 이름은 서버의 `--by`)."""
        with self.lock:
            open_need = self.needs[-1] if self.needs and self.needs[-1]["id"] not in self.answers else None
            if not self.proc or self.proc.poll() is not None or open_need is None:
                return False, "지금 묻는 need가 없다"
            if body.get("need") != open_need["id"]:
                return False, f"지금 묻는 need는 {open_need['id']}"
            ans = {"pick": body["pick"]} if "pick" in body else {"say": str(body.get("say", ""))}
            line = json.dumps({"need": open_need["id"], "by": self.by, **ans}, ensure_ascii=False) + "\n"
            try:
                self.proc.stdin.write(line.encode("utf-8"))
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError) as e:
                return False, f"보내지 못했다 — {e}"
            self.answers[open_need["id"]] = ans
            self.rejected.pop(open_need["id"], None)
        self.log(need=open_need["id"], site=open_need.get("site"), by=self.by, answer=ans)
        self._bump()
        return True, None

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
            running = bool(self.proc and self.proc.poll() is None)
            return {"ver": ver, "doc": self.doc, "by": self.by, "cmd": self.cmd, "running": running, "rc": self.rc,
                    "setup": self.setup, "needs": self.needs, "answers": {str(k): v for k, v in self.answers.items()},
                    "rejected": {str(k): v for k, v in self.rejected.items()},
                    "events": self.events, "screen": self.screen[-400:]}

    def grid(self):
        rc, out = system(["show", "grid", self.doc, "--json"], self.env)
        for ln in out.splitlines():
            if ln.startswith("{"):
                return json.loads(ln)
        return {"error": f"show grid rc {rc}", "out": out[-2000:]}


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
        elif self.path == "/api/reset":
            self.world.fresh()
            ok, why = True, None
        else:
            return self._send(404, {"error": "없는 자리"})
        return self._send(200 if ok else 409, {"ok": ok, "why": why})


def main(argv=None):
    ap = argparse.ArgumentParser(description="작업대 첫 데모 서버 (mock · 표준 라이브러리)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--by", default="작업대")
    ap.add_argument("--doc", default="tests/fixtures/raw/CP01.xlsx")
    ap.add_argument("--open", action="store_true", help="준비되면 기본 브라우저로 연다")
    a = ap.parse_args(argv)
    for f in (sys.stdout, sys.stderr):              # Windows 콘솔(cp949)에서도 한글 줄이 깨져 멈추지 않게
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    print(f"[작업대] mock 세계 준비 중 — {a.doc}")
    Handler.world = World(a.doc, a.by)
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
