"""원본 뷰어(`run.py viewer`)를 플랫폼 덮어쓰기로 띄운다 — 원본 `cli/viewer`는 손대지 않는다.

    python platform/tools/viewer_plus.py [--port N] [--no-browser]

바꾸는 것 둘(파일은 `platform/web/viewer/`):
  · `/static/force_worker.js` → 한 걸음 상한 · 자리 잡으면 멈춤 · 프레임 간격(원본은 0.3초에 151장을 쏟고 끝까지 1500번)
  · 화면 끝에 `settle.js` → 배치가 도는 동안 화면 틀은 넓어지기만 하고, 끝나면 고정(끌 때 다른 노드가 따라 움직이지 않는다)
서버 · 라우트 · 데이터 · 상태 루트는 원본 그대로다(`cli.viewer.server.main`).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OVER = ROOT / "platform" / "web" / "viewer"
sys.path.insert(0, str(ROOT))

from cli.viewer import server as V  # noqa: E402

_orig_file = V.Handler._file


def _file(self, path):
    path = Path(path)
    if path == V.STATIC / "force_worker.js":
        path = OVER / "force_worker.js"
    if path == V.STATIC / "index.html":
        html = path.read_text(encoding="utf-8")
        tag = '<script src="/static/app.js"></script>'
        html = html.replace(tag, tag + '\n<script src="/plat/settle.js"></script>', 1)
        return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
    return _orig_file(self, path)


_orig_route = V.Handler._route


def _route(self, u):
    if u.path == "/plat/settle.js":
        return _orig_file(self, OVER / "settle.js")
    return _orig_route(self, u)


V.Handler._file = _file
V.Handler._route = _route

if __name__ == "__main__":
    raise SystemExit(V.main(sys.argv[1:]))
