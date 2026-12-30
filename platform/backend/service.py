# -*- coding: utf-8 -*-
"""서비스 서버 — 메인, 준비, 양식 등록, 문서 인입, 스키마, 결과 화면(`platform/docs/22_화면_합격기준.md`). 지금은 결과 화면만 없다.

    python platform/backend/service.py --project <레포 밖 폴더> [--live <llm.json>] [--port 8770] [--open]

프로젝트 폴더 하나를 계속 쓴다. 엔진은 자식 프로세스로만 부른다(`engine.py`).
`--live`가 없으면 준비 화면의 검사와 적용은 되고, 말로 고치기는 안 된다. 표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project import Project, Refused  # noqa: E402
from registering import Register  # noqa: E402
from ingesting import Ingest  # noqa: E402
import schemas  # noqa: E402
from main_view import Main  # noqa: E402
from engine import CONFIG_KEYS, ROOT, system  # noqa: E402

WEB = ROOT / "platform" / "web" / "app"
PAGES = {"/": "main.html", "/prepare": "prepare.html", "/register": "register.html", "/ingest": "ingest.html", "/schema": "schema.html"}
PICS = {".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp"}
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
MAX_BODY = 40 * 1024 * 1024


def env_of(live):
    """상태 폴더 → 엔진의 환경 변수. 언제나 실제 모드(USE_MOCK=0)다. 준비 단계는 LLM을 부르지 않는다."""
    def make(state):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ONTO_") and k not in CONFIG_KEYS}
        env.update(USE_MOCK="0", ONTO_CONFIG=str(Path(live).resolve()) if live else os.devnull, ONTO_HOME=str(state),
                   PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        return env
    return make


class Map:
    """지도 재료 — 엔진을 자식 프로세스로 불러 읽는다. 상태가 바뀌지 않았으면 앞의 것을 쓴다."""

    def __init__(self):
        self.key, self.val = None, None

    def ask(self, P):
        r = subprocess.run([sys.executable, str(ROOT / "platform/backend/map_dump.py")], cwd=str(ROOT), env=P.env_of(P.state),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=120)
        if r.returncode:
            print(r.stderr[-2000:], file=sys.stderr)
            raise Refused("지도를 그리지 못했습니다. 서버 창의 오류를 담당 개발자에게 전하세요.")
        return json.loads(r.stdout.strip().splitlines()[-1])

    def all(self, P):
        with P.lock:
            if not P.applied():
                raise Refused("아직 적용한 것이 없습니다. 준비 화면에서 먼저 적용하세요.")
            files = [*P.state.glob("data/**/*.json"), *P.state.glob("layers/**/*.json"), *P.state.glob("registry/**/*.json")]
            key = tuple(sorted((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in files))
            if key != self.key:
                self.val, self.key = self.ask(P), key
            return self.val


class Handler(BaseHTTPRequestHandler):
    project: Project = None
    reg: Register = None
    ing: Ingest = None
    maps = Map()
    _main = None

    @property
    def main(self):
        if not Handler._main or Handler._main.P is not self.project:
            Handler._main = Main(self.project, self.ing, self.maps)
        return Handler._main

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", **head):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in head.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path, _, q = self.path.partition("?")
        q = {k: v[0] for k, v in parse_qs(q).items()}
        try:
            return self._get(path, q)
        except Refused as e:
            return self._send(409, {"ok": False, "why": str(e)})
        except Exception as e:                            # noqa: BLE001
            print(f"[오류] {path}: {type(e).__name__}: {e}", file=sys.stderr)
            return self._send(500, {"ok": False, "why": f"처리하지 못했습니다({type(e).__name__})."})

    def _get(self, path, q):
        if path == "/map":                                # 지도는 메인 화면 안에 있다(앞서 쓰던 주소)
            return self._send(302, b"", Location="/")
        if path in PAGES:
            return self._send(200, (WEB / PAGES[path]).read_bytes(), "text/html; charset=utf-8")
        m = re.fullmatch(r"/app/([A-Za-z0-9_\-]+\.(?:js|css))", path)
        if m and (WEB / m.group(1)).is_file():
            f = WEB / m.group(1)
            return self._send(200, f.read_bytes(), TYPES[f.suffix])
        if path == "/api/prepare":
            return self._send(200, self.project.view())
        if path in ("/api/prepare/versions", "/api/prepare/version"):
            try:
                return self._send(200, self.project.versions(q.get("key")) if path.endswith("s") else self.project.version(q.get("key"), q.get("id")))
            except Refused as e:
                return self._send(404, {"ok": False, "why": str(e)})
        if path == "/api/llm":
            return self._send(200, self.project.llm_log())
        if path == "/api/sample":
            return self._send(200, self.project.grid(q.get("name")))
        if path == "/api/register/form":
            return self._send(200, self.reg.form(str(q.get("dt"))))
        if path == "/api/register/file":
            n = str(q.get("name"))
            return self._send(200, self.reg.export(n), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                              **{"Content-Disposition": f"attachment; filename*=UTF-8''{quote(Path(n).stem + '_결과.xlsx')}"})
        if path == "/api/register":
            return self._send(200, self.reg.view(q.get("name")))
        if path == "/api/ingest":
            return self._send(200, self.ing.view(q.get("name")))
        if path == "/api/ingest/grid":
            return self._send(200, self.ing.grid(str(q.get("name"))))
        if path == "/api/ingest/image":
            raw, ext = self.ing.image(str(q.get("name")), q.get("ref"))
            return self._send(200, raw, PICS[ext]) if ext in PICS else self._send(404, {"ok": False, "why": "화면에 보일 수 없는 그림입니다."})
        if path == "/api/schemas":
            return self._send(200, schemas.view(self.project, self.reg, self.ing))
        if path == "/api/main":
            return self._send(200, self.main.view())
        if path == "/api/main/nodes":
            return self._send(200, self.main.nodes(q.get("kind"), q.get("q"), q.get("start")))
        if path == "/api/main/node":
            return self._send(200, self.main.node(q.get("id")))
        if path == "/api/main/pairs":
            return self._send(200, self.main.pairs(q.get("src"), q.get("rel"), q.get("dst"), q.get("start")))
        return self._send(404, {"ok": False, "why": "없는 주소입니다."})

    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):      # 다른 사이트가 보낸 요청
            return self._send(403, {"ok": False, "why": "이 화면에서 보낸 요청이 아닙니다."})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            self.close_connection = True
            return self._send(413, {"ok": False, "why": "한 번에 올린 양이 너무 큽니다."})
        try:
            b = json.loads(self.rfile.read(n) or b"{}")
            assert isinstance(b, dict)
        except (ValueError, AssertionError):
            return self._send(400, {"ok": False, "why": "요청을 읽지 못했습니다."})
        P = self.project

        def data():
            try:
                return base64.b64decode(b["data"], validate=True)
            except (binascii.Error, ValueError):
                raise Refused("파일을 읽지 못했습니다.") from None
        acts = {"undo": P.undo, "tree": lambda: P.edit_tree(b["key"], b["op"]), "gather": P.gather, "decline": lambda: P.decline(b["sha"]),
                "clear": P.clear_chat, "sample": lambda: P.add_sample(b["name"], data()), "drop_sample": lambda: self.reg.drop(b["name"]),
                "add": lambda: P.add(b["files"]), "save": lambda: P.save(b["key"], b["text"], b.get("what"), b.get("base")), "define": lambda: P.define(b["target"], b.get("kinds") or [], b.get("relations") or []), "drop": lambda: P.drop(b["key"]),
                "assign": lambda: P.assign(b["layer"]), "revert": P.revert, "check": P.check, "apply": lambda: P.apply(b["sha"]),
                "ask": lambda: P.ask(b["text"]), "accept": lambda: P.accept(b["sha"], b["after"])}
        G, n = self.reg, b.get("name")
        regs = {"setup": lambda: G.setup(n, b["sheet"], b["layer"], b["kind"], b.get("base")), "take": lambda: G.take(n, b.get("base"), b.get("sheet")), "guess": lambda: G.guess(n, b.get("form"), b.get("model")), "judge": lambda: G.judge(n, b.get("model")),
                "edit": lambda: G.edit(n, b["ops"], b.get("what") or "고침"), "undo": lambda: G.undo(n), "ask": lambda: G.ask(n, b["text"], b.get("pick"), b.get("form"), b.get("model")),
                "answer": lambda: G.answer(n, bool(b["yes"])), "clear": lambda: G.clear(n),
                "result": lambda: G.result(n), "confirm": lambda: G.confirm(n), "unconfirm": lambda: G.unconfirm(n)}
        D = self.ing
        ings = {"add": lambda: D.add(n, data() if "data" in b else None, b.get("folder")), "drop": lambda: D.drop(n), "folder": lambda: D.folder(b["do"], b.get("of"), b.get("to"), b.get("docs") or []), "coord": lambda: D.coord(n, b["coord"]),
                "prose": lambda: D.prose.start(n), "table": lambda: D.prose.stop(n), "role": lambda: D.prose.role(n, b["sheet"], b["role"]), "outline": lambda: D.prose.outline(n, b["sheet"]),
                "toc": lambda: D.prose.edit(n, b["sheet"], b["ops"]), "tocundo": lambda: D.prose.undo(n, b["sheet"]), "tocfix": lambda: D.prose.fix(n, b["sheet"], bool(b["on"])),
                "tocask": lambda: D.prose.ask(n, b["sheet"], b["text"], b.get("row"), b.get("to")), "tocanswer": lambda: D.prose.answer(n, bool(b["yes"])),
                "extract": lambda: D.prose.extract(n, b["layer"], b.get("values") or {}), "mend": lambda: D.prose.mend(n, b["id"], b["to"]),
                "pick": lambda: D.pick(n, b["keys"], b["do"], b.get("to"), b.get("why")), "put": lambda: D.put(n), "undo": lambda: D.undo(n),
                "decide": lambda: D.decide(n, b["id"], b.get("to")), "back": lambda: D.back(n), "ask": lambda: D.ask(n, b["text"], b.get("key")), "answer": lambda: D.answer(n, bool(b["yes"]), b.get("key")), "clear": lambda: D.clear(n)}
        name = self.path[len("/api/prepare/"):] if self.path.startswith("/api/prepare/") else None
        view = P.view
        if self.path.startswith("/api/register/"):
            name, acts, view = self.path[len("/api/register/"):], regs, lambda: G.view(n)
        if self.path.startswith("/api/main/"):
            name, acts, view = self.path[len("/api/main/"):], {"ask": lambda: self.main.ask(b["text"]), "clear": self.main.clear}, self.main.view
        if self.path.startswith("/api/ingest/"):
            name, acts, view = self.path[len("/api/ingest/"):], ings, lambda: D.view(n if n in D.docs() else None)
        if name not in acts:
            return self._send(404, {"ok": False, "why": "없는 주소입니다."})
        try:
            out = acts[name]()
        except Refused as e:
            return self._send(409, {"ok": False, "why": str(e)})
        except KeyError as e:
            return self._send(400, {"ok": False, "why": f"빠진 값이 있습니다: {e}"})
        except Exception as e:                            # noqa: BLE001 — 화면이 멈추지 않게 까닭을 돌려준다
            print(f"[오류] {name}: {type(e).__name__}: {e}", file=sys.stderr)
            return self._send(500, {"ok": False, "why": f"처리하지 못했습니다({type(e).__name__}). 고치던 내용은 남아 있습니다."})
        return self._send(200, {"ok": True, "out": out, "view": view()})


def main(argv=None):
    ap = argparse.ArgumentParser(description="서비스 서버")
    ap.add_argument("--project", required=True, help="프로젝트 폴더(레포 밖). 없으면 만든다")
    ap.add_argument("--live", metavar="LLM_JSON", help="LLM 설정 파일")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--open", action="store_true", help="브라우저로 연다")
    a = ap.parse_args(argv)
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    if a.live and not Path(a.live).is_file():
        ap.error(f"LLM 설정 파일이 없다: {a.live}")
    Handler.project = Project(a.project, system, env_of(a.live), live=a.live, repo=ROOT)
    Handler.reg, Handler.ing = Register(Handler.project), Ingest(Handler.project)
    ThreadingHTTPServer.allow_reuse_address = os.name != "nt"      # 윈도우에서는 켜 두면 서버 둘이 같은 포트를 함께 잡는다
    try:
        srv = ThreadingHTTPServer((a.host, a.port), Handler)
    except OSError:
        raise SystemExit(f"[서비스] {a.port} 포트를 이미 쓰고 있다. 켜 둔 서버를 끄거나 --port로 다른 번호를 준다") from None
    print(f"[서비스] http://{a.host}:{a.port}/ · 프로젝트 {Handler.project.root}", flush=True)
    if a.open:
        import webbrowser
        webbrowser.open(f"http://{a.host}:{a.port}/")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
