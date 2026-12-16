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
import base64
import json
import os
import re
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
import layers_edit  # noqa: E402 — 정보층 패널(작업 세계의 층 config · 공통 config 고침)
import boot_draft  # noqa: E402 — 정보층 초안(외부 초안 → 원본 판정 → 보정 제안 → 적용)
import plat_llm  # noqa: E402 — 작업대가 스스로 부르는 LLM(보정 제안 · 코파일럿)
import copilot  # noqa: E402 — 코파일럿 옆 패널(근거 인용 답)
import samples  # noqa: E402 — 견본 묶음(첫 화면에서 하나씩 넣어 보기)
import graphview  # noqa: E402 — 결과 보기(묶음 그래프 · 되감기 · 연결 근거 · 노드/관계 표 — 읽기만)

ROOT = Path(__file__).resolve().parents[2]          # 레포 루트 = 시스템 사본
WEB = ROOT / "platform" / "web"
RS = b"\x1e"

#: 노코드 작업대의 **단계 관문** — 계속할지 멈출지만 묻는 자리(판정 기준 §4.1). 작업대가 관문 자동을 켜면(`/api/gates`) 서버가 그 자리의
#: 기본 답(계속 c)을 보낸다 — 화면은 단계와 예고 수치를 보이고 「멈춤」 하나만 둔다. 끄면(기본) 예전처럼 화면이 답한다.
GATE_SITES = {"ingest.go.step", "ingest.go.judge_preview", "ingest.go.process_group", "ingest.go.judge_mid",
              "ingest.go.lens_preview", "ingest.go.outline_nodes", "ingest.go.extract"}
#: 같은 때 기본 답(Enter — [Y/n]은 예)으로 넘기는 등록 자리 — 기본 계속 · 기본 유지 · 기본 켬(판정 기준 §4.2 자동 처리)
GATE_DEFAULT = {"register.gate_more", "register.interview_prior", "register.rehearsal"}
TAP = ROOT / "platform" / "backend" / "llm_tap.py"
#: 게이트웨이 설정 키 — 하위 실행에서 뺀다(시스템 `core/llm/gateway.CONFIG_KEYS`와 같은 목록 · import 하지 않으려고 적어 둔다)
CONFIG_KEYS = ("LLM_GATEWAY_URL", "LLM_API_KEY", "CHAT_MODEL", "EMBED_MODEL", "EMBED_BACKEND", "EMBED_GATEWAY_URL",
               "CANDIDATE_NARROW", "CHAT_TEMPERATURE", "PROGRESS_EVERY", "LLM_TIMEOUT", "LLM_RETRY", "LLM_CONTEXT_TOKENS",
               "LLM_CONCURRENCY", "EMBED_BATCH", "EMBED_SAVE_EVERY", "IMAGE_MAX_EDGE", "IMAGE_QUALITY",
               "CHAT_MODEL_BY_POINT", "REASONING_EFFORT", "REASONING_EFFORT_BY_POINT")   # 원본 05b65d8(B247 동시 수 · B252 지점별 모델)
#: 실호출 탐침의 LLM 동시 수 — 기본 1(요청 차례까지 화면=CLI 대조) · `PROBE_CONCURRENCY`로 바꾼다(병렬 대조 — path_compare --concurrency)
PROBE_CONCURRENCY = "PROBE_CONCURRENCY"


#: 실호출 탐침 — 가짜 게이트웨이 주소 · 모델(`platform/tools/llm_live.py`의 FAKE_URL · FAKE_MODEL · FAKE_EMBED와 같다)
FAKE_URL = "http://llm-live-probe.invalid/v1"
LIVE_SITE = ROOT / "platform" / "tools" / "live_site"
DEFAULT_BOOK = ROOT / "platform" / "tools" / "live_books" / "mock_equiv.json"
#: 실호출 세계에서 내장 이름(cp · pfmea)은 등록할 수 없다(원본 registry — 11 보고 원본 안건 1) — `_live`를 붙여 먼저 등록한다
#: (`llm_live.PREP_BUILTIN`과 같다 · 사내도 쓸 유형을 먼저 register한다). 그 뒤 CP01 · PFMEA01은 지문 스캔이 이 형식을 고른다.
PREP_BUILTIN = (("cp_live", "process", "tests/fixtures/raw/CP01.xlsx"), ("pfmea_live", "quality", "tests/fixtures/raw/PFMEA01.xlsx"))


#: 올릴 수 있는 문서(원본 인입이 읽는 꼴) · 크기 상한 · 파일 이름 꼴(경로 · 셸 문자 0 — argv 한 칸으로만 간다)
UPLOAD_EXT = (".xlsx", ".xlsm", ".pptx", ".docx", ".pdf")
MAX_UPLOAD = 50 * 1024 * 1024
UPLOAD_NAME = re.compile(r'^[^\\/:*?"<>|\x00-\x1f]{1,120}$')
TYPE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,40}$")
REG_LINE = re.compile(r"^\s{2}(\S+)\s+status=(\S+)\s+층=(\S+)")


def live_env(work, config):
    """**실호출** 환경 — 사람이 둔 `llm.json`(원본 gateway 규칙: `ONTO_CONFIG`를 주면 그 파일만 본다)으로 사내 LLM에 실제로 보낸다.

    탐침(`probe_env`)과 같은 규칙에서 가짜 응답기 몫(가짜 주소 · 모델 · 재시도 0 · 시간 5초 · `live_site`)만 뺀 것이다 — 명령 줄(`_argv`)은
    탐침과 같은 길로 짓는다(--allow-mock 뺌 · 캡처 길 없으면 --no-capture). 그래서 탐침에서 잰 「화면 = CLI 보내기 직전 요청」이
    실호출에서도 같다(`platform/tools/live_switch_check.py`가 두 환경의 차이를 잰다). `USE_MOCK`은 0으로 박는다(설정 파일의 값과 무관)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONTO_") and k not in CONFIG_KEYS}
    env.update(USE_MOCK="0", ONTO_CONFIG=str(Path(config).resolve()), ONTO_HOME=str(work / "state_live"),
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    return env


def capture_missing(doc=None):
    """쪽 캡처 길이 이 기계에 없는가 — 없으면 실호출 pptx · pdf 인입은 사전 점검이 파싱 전에 멈춘다(preflight).
    판정은 원본 `parser.render.capture_path` 그대로(PyMuPDF + PDF 문서 · 옆 PDF · LibreOffice 중 하나).
    PyMuPDF는 있는데 LibreOffice가 없는 기계(흔한 Windows)도 PPTX는 캡처 길이 없다."""
    import importlib.util
    if importlib.util.find_spec("pymupdf") is None and importlib.util.find_spec("fitz") is None:
        return True
    if doc is None:
        return False
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from parser import render
        return not render.capture_path(doc)[0]
    except Exception:  # noqa: BLE001 — 판정을 못 하면 원본 사전 점검에 맡긴다
        return False


def probe_env(work, book=None, tape=None):
    """실호출 탐침 환경 — `llm_live.live_env`와 같은 규칙(USE_MOCK=0 · 설정 파일 끔 · 가짜 주소 · 재시도 0 · 바이트코드 끔).

    서버는 시스템을 import하지 않으므로 게이트웨이 설정 키 목록은 위 `CONFIG_KEYS`(원본과 같은 목록)를 쓴다."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONTO_") and k not in CONFIG_KEYS}
    env.update(USE_MOCK="0", ONTO_CONFIG=os.devnull, ONTO_HOME=str(work / "state_live"), LLM_GATEWAY_URL=FAKE_URL,
               CHAT_MODEL="probe-chat", EMBED_MODEL="probe-embed", LLM_RETRY="0", LLM_TIMEOUT="5",
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               ONTO_LIVE_OUT=str(work / "live" / "setup"), ONTO_LIVE_ROOTS=str(work),
               ONTO_LIVE_ANSWER="replay" if tape else "book", ONTO_LIVE_BOOK=str(book or DEFAULT_BOOK),
               LLM_CONCURRENCY=os.environ.get(PROBE_CONCURRENCY) or "1")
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


#: 좌표 미해소 처방의 글 — 문서 id | 골격 이름(argv 칸으로만 간다 · 셸 0)
RELINK = r"^[A-Za-z0-9_.\-가-힣]{1,120}\|[A-Za-z0-9_.\-가-힣 :·()/]{1,80}$"


class World:
    """mock 세계 하나와 그 위에서 도는 흐름 하나(명령 줄 여럿) — need · 이벤트 · 화면 줄을 모아 둔다."""

    def __init__(self, flow, by, probe=None, live=None):
        """`probe` — 없으면 mock 세계 · `{"book": 답 책, "tape": 녹화 폴더}`면 실호출 탐침 세계(위 `probe_env`).
        흐름이 `probe`를 지니면(실호출 경로에서만 서는 판단 자리 — flows.PRECARD) 서버가 mock이어도 그 흐름만 탐침 세계로 돈다(`_probe_of`)."""
        self.by, self.flow, self.server_probe = by, flows.BY_ID[flow], probe
        self.live_cfg = Path(live).resolve() if live else None   # 실호출 설정 파일(서버 --live) — 있어도 기본은 꺼짐(화면 스위치)
        self.want_live = False
        self.uploads = Path(tempfile.mkdtemp(prefix="workbench_up_"))   # 올린 파일 — 세계를 새로 떠도 남는다(세계마다 gen/에 사본)
        self.custom = None                                 # 내 파일 흐름(wb_any)의 고른 것 {file, reg_type, layer, start}
        self.gate = {"auto": False, "hold": False}         # 단계 관문 자동(노코드 작업대) · 멈춤 — 세계를 새로 떠도 남는다
        self.probe = self._probe_of(self.flow)
        self.lock, self.cond = threading.Lock(), threading.Condition(threading.Lock())
        self.proc, self.ver, self.gen = None, 0, 0
        self.fresh()

    # ---------------------------------------------------------------- 세계
    def _probe_of(self, flow):
        """그 흐름의 세계 — 흐름의 `probe`(답 책 · 레포 상대 경로)가 있으면 탐침(서버의 테이프는 그대로 쓴다) · 없으면 서버가 띄운 그대로."""
        if self.want_live and self.live_cfg:                # 실호출 스위치 — 모든 흐름이 사내 LLM으로(탐침 답 책보다 앞)
            return {"live": str(self.live_cfg)}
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

    def keep_from(self):
        """이 세계를 다음 흐름이 이어 받을 수 있나 — 정보층 흐름(mock 세계)에서만 · 돌고 있지 않을 때."""
        return bool(getattr(self, "work", None)) and self.probe is None and self.flow.get("stage") == "boot" and not self.running()

    def _carry(self):
        """정보층 흐름에서 넘길 것 — 그 흐름 · 마지막 bootstrap 명령과 그 줄(원문 그대로) · 그 뒤에 층을 또 고쳤나."""
        sc, last = self.screen, None
        for i in range(len(sc) - 1, -1, -1):
            if sc[i].startswith("$ python run.py bootstrap"):
                last = i
                break
        lines = sc[last + 1:] if last is not None else []
        return {"from": self.flow["id"], "label": self.flow.get("label"), "boot": sc[last][2:] if last is not None else None,
                "dry": last is not None and "--dry-run" in sc[last], "lines": [ln for ln in lines if ln.strip()][-120:],
                "dirty": self.layers_dirty,
                "rc": next((st["rc"] for st in reversed(self.steps) if st["cmd"][:1] == ["bootstrap"]), None), "steps": [" ".join(s["cmd"]) for s in self.steps if s.get("more")]}

    def fresh(self, flow=None, keep=False):
        keep = keep and self.keep_from()
        carried = self._carry() if keep else None
        self.stop()
        self.setup_out = []
        if flow:
            self.flow = flows.BY_ID[flow]
        if self.flow.get("any"):
            self.flow = self._any_flow()
        if keep and self._probe_of(self.flow) is None:
            # 같은 세계를 이어 받는다 — 앞 흐름(정보층)이 고친 layers · 다시 세운 그래프 · 등록부가 그대로 남는다(새 세계 0)
            self.carried = carried
            self.setup = [(["이어 받음", carried["from"]], 0)]
            self.setup += [(["준비", json.dumps(x, ensure_ascii=False)], self._pre(x)) for x in self.flow.get("pre", [])]
            self._reset_run()
            return
        self.carried = None
        self.layers_dirty = False
        self.probe = self._probe_of(self.flow)
        self.work = Path(tempfile.mkdtemp(prefix="workbench_"))
        (self.work / "gen").mkdir()
        self.notes = []                                   # 탐침 세계가 명령에 손댄 것(화면 줄 · 보고에 남긴다)
        if self.probe is None:
            shutil.copytree(ROOT / "tests" / "fixtures", self.work / "fixtures", ignore=shutil.ignore_patterns("__pycache__"))
            self.env = mock_env(self.work)
            self.setup = [self._prep(a, system(a, self.env)) for a in (["init", "--fresh", "--all"], ["bootstrap"])]
        elif self.probe.get("live"):                       # 실호출 — 사내 LLM(설정 파일). 레포 seed 층을 놓고 init · bootstrap만(준비 등록 0 — 실호출 비용)
            self.env = live_env(self.work, self.probe["live"])
            shutil.copytree(ROOT / "layers", self.home() / "layers", ignore=shutil.ignore_patterns("__pycache__"))
            self.setup = [self._prep(a, system(a, self.env)) for a in (["init", "--fresh", "--all", "--yes"], ["bootstrap"])]
        else:
            self.env = probe_env(self.work, self.probe.get("book"), self.probe.get("tape"))
            # 실호출 루트는 레포 seed를 덮지 않는다(운영과 같다 — 사내는 사람이 층 자산을 놓는다) · 여기서는 mock 세계와 같은 레포 seed 층을 놓는다
            shutil.copytree(ROOT / "layers", self.home() / "layers", ignore=shutil.ignore_patterns("__pycache__"))
            self.setup = [self._prep(a, system(a, self.env)) for a in (["init", "--fresh", "--all", "--yes"], ["bootstrap"])]
            for dt, layer, doc in PREP_BUILTIN:
                for a in (["register", "generate", dt, layer, doc], ["register", "confirm", dt, "--by", self.by]):
                    self.setup.append(self._prep(a, drive_auto(a, self.env, self.by)))
        self.base_layers = layers_edit.snap(self.home())        # 세계를 세운 직후의 층 선언 — 등록 화면의 「바뀐 것」 바닥
        self.setup += [(["준비", json.dumps(x, ensure_ascii=False)], self._pre(x)) for x in self.flow.get("pre", [])]
        self._reset_run()

    def _reset_run(self):
        self.lib, self.lib_cur = [], None                  # 견본 묶음 — 넣은 견본(차례 · 명령 줄 범위 · 새로 생긴 노드) · 지금 보는 견본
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
        doc = next((c for c in out[1:] if c.lower().endswith((".pptx", ".ppt", ".pdf"))), None)
        if out[:1] == ["ingest-file"] and "--no-capture" not in out and doc and capture_missing(doc):
            out.append("--no-capture")                           # 원본이 안내하는 대체 손잡이 — 화면 줄에 이유를 남긴다
            note = ("쪽 캡처 길(PyMuPDF와 LibreOffice 또는 옆 PDF)이 이 기계에 없다 — 원본 사전 점검이 파싱 전에 멈추므로 "
                    "--no-capture를 붙였다")
            if note not in self.notes:
                self.notes.append(note)
        return out

    def doc(self):
        if self.flow.get("stage") == "lib":                # 견본 묶음 — 지금 보는 견본의 문서
            sp = samples.BY_ID.get(self.lib_cur or "")
            return self._argv([sp["doc"]])[0] if sp else None
        return self._argv([self.flow["doc"]])[0] if self.flow.get("doc") else None

    # ---------------------------------------------------------------- 견본 묶음(wb_lib)
    def lib_add(self, sid):
        """견본 하나를 **이 세계에** 넣는다 — 그 견본의 원본 CLI 줄(형식이 아직 없으면 등록 줄부터)을 명령 줄 끝에 붙여 돈다.
        묻는 자리는 기본 답(CLI Enter · 계속은 c — 준비 줄 규칙). 넣기 전 그래프 노드 · 엣지 열쇠를 적어 「이 파일이 더한 것」을 가른다."""
        sp = samples.BY_ID.get(str(sid or ""))
        if sp is None:
            return False, "없는 견본"
        if self.running():
            return False, "시스템이 아직 돌고 있다 — 앞 견본이 끝난 뒤 고른다"
        cmds = list(sp["cmds"])
        if sp.get("reg"):
            dt, reg = sp["reg"]
            have = {t["doc_type"] for t in self.types()["types"] if t.get("status") in ("registered", "builtin")}
            if dt not in have:
                cmds = list(reg) + cmds
        before = graphview.keys(self.home())
        with self.lock:
            if self.cmd is None:
                self.cmd = []
            start = len(self.steps)
            for c in cmds:
                st = {"cmd": self._argv(c), "ask": False, "keep": False, "rc": None, "more": True, "kind": "lib_add", "sample": sp["id"]}
                self.steps.append(st)
                self.cmd.append(st["cmd"])
            self.rc = None
            self.lib.append({"id": sp["id"], "from": start, "to": len(self.steps), "before": before, "n": len(self.lib) + 1})
            self.lib_cur = sp["id"]
            self._grid = None
        self.log(lib_add=sp["id"], cmds=[self._argv(c) for c in cmds], by=self.by)
        threading.Thread(target=self._run, args=(self.gen, start), daemon=True).start()
        self._bump()
        return True, None

    def lib_pick(self, sid):
        """넣은 견본 가운데 하나를 보기로 — 명령 0(원문 · 되감기 · 근거가 그 견본으로 바뀐다)."""
        if not any(x["id"] == sid for x in self.lib):
            return False, "아직 넣지 않은 견본"
        with self.lock:
            self.lib_cur, self._grid = sid, None
        self._bump()
        return True, None

    def lib_view(self, sid=None):
        """결과 보기 재료 — 이 세계 그래프 전부(묶음 · 연결 수 · 견본별 새 것) + 고른 견본의 되감기 단계 · 근거(읽기만)."""
        sid = sid or self.lib_cur
        with self.lock:
            lib = [dict(x) for x in self.lib]
            steps = [dict(s) for s in self.steps]
        return graphview.lib_view(self.home(), lib, steps, sid, self.grid() if sid == self.lib_cur else None)

    # ---------------------------------------------------------------- 내 파일 흐름(wb_any) · 실호출 스위치
    def _any_flow(self):
        """내 파일 흐름 — 틀(flows wb_any)에 사람이 고른 파일 · 형식 · 층 · 시작 방법을 채운 흐름(명령은 원본 CLI 그대로)."""
        t, c = flows.BY_ID["wb_any"], self.custom
        if not c:
            return dict(t)
        doc, dt, layer, how = "{GEN}/" + c["file"], c.get("reg_type"), c.get("layer"), flows.ANY_START[c["start"]]
        steps = flows._ask(flows._ing(doc, "--step", dt=dt) if how is None else flows._gen(dt, layer, doc, *how))
        return {**t, "doc": doc, "reg_type": dt, "layer": layer, "steps": steps, "pre": t["pre"] + [{"upload": c["file"]}],
                "label": f"{c['file']} — 형식 {dt or '(지문으로 고름)'} · 층 {layer or '—'} · "
                         + {"gen": "등록(원본 판단)", "gen_basic": "등록(기본 어댑터)", "gen_llm": "등록(LLM 생성)", "ingest": "인입만"}[c["start"]]}

    def upload(self, body):
        """올린 파일 하나 — `{name, data(base64)}` → 서버의 올림 자리(세계 밖). 이름 꼴 · 확장자 · 크기만 본다(내용 판정은 시스템이)."""
        name = str(body.get("name") or "")
        if Path(name).name != name or not UPLOAD_NAME.match(name) or name.startswith((".", "-")):
            return False, "파일 이름 꼴이 아니다(경로 · 특수 문자 없이)"
        if Path(name).suffix.lower() not in UPLOAD_EXT:
            return False, "올릴 수 있는 꼴은 " + " · ".join(UPLOAD_EXT)
        try:
            data = base64.b64decode(str(body.get("data") or ""), validate=True)
        except ValueError:
            return False, "파일 내용(base64)이 깨졌다"
        if not data or len(data) > MAX_UPLOAD:
            return False, f"파일이 비었거나 {MAX_UPLOAD // 1024 // 1024}MB를 넘는다"
        (self.uploads / name).write_bytes(data)
        self.log(upload=name, size=len(data), by=self.by)
        self._bump()
        return True, None

    def uploaded(self):
        return sorted(p.name for p in self.uploads.iterdir() if p.is_file())

    def set_custom(self, body):
        """내 파일 흐름의 고른 것 — 파일 · 형식 · 층 · 시작 방법. 맞으면 그 흐름으로 새 세계를 뜬다."""
        f, dt, layer, how = (str(body.get(k) or "").strip() for k in ("file", "reg_type", "layer", "start"))
        if f not in self.uploaded():
            return False, "먼저 파일을 올린다"
        if how not in flows.ANY_START:
            return False, "시작 방법은 " + " · ".join(flows.ANY_START)
        if (dt or how != "ingest") and not TYPE_NAME.match(dt):
            return False, "형식 이름은 영문자로 시작하는 영문 · 숫자 · _ (원본 doc_type 꼴)"
        if how != "ingest":
            have = sorted((layers_edit.view(self.home()).get("layers") or {}))
            if layer not in have:
                return False, f"층은 지금 세계의 층 중에서({' · '.join(have) or '없음'}) — 새 층 만들기는 아직 화면에 없다(원본은 layers/<층>/config.json을 두고 bootstrap)"
        if self.running():
            return False, "시스템이 아직 돌고 있다"
        self.custom = {"file": f, "reg_type": dt or None, "layer": layer or None, "start": how}
        self.log(custom=self.custom, by=self.by)
        self.fresh("wb_any")
        return True, None

    def set_mode(self, live):
        """실호출 스위치 — 켜면 이 서버의 모든 흐름이 사내 LLM으로(설정 파일은 서버를 띄울 때 `--live`로). 바꾸면 세계를 새로 뜬다."""
        live = bool(live)
        if live and not self.live_cfg:
            return False, "실호출 설정 파일이 없다 — 서버를 --live <llm.json>로 띄운다"
        if self.running():
            return False, "시스템이 아직 돌고 있다"
        if live != self.want_live:
            self.want_live = live
            self.log(mode="live" if live else "mock", by=self.by)
            self.fresh()
        return True, None

    def mode(self):
        return "mock" if self.probe is None else ("live" if self.probe.get("live") else "probe")

    def types(self):
        """고를 형식(doc_type) · 층 — 원본 `register list`의 줄 그대로(내장은 mock 세계에만 — 원본 registry.all_doc_types) · 층은 작업 세계 config."""
        rc, out = system(["register", "list"], self.env)
        found = [{"doc_type": m.group(1), "status": m.group(2), "layer": m.group(3)}
                 for m in (REG_LINE.match(ln) for ln in out.splitlines()) if m]
        return {"types": found, "rc": rc, "layers": sorted((layers_edit.view(self.home()).get("layers") or {})),
                "uploads": self.uploaded(), "custom": self.custom, "mode": self.mode(), "live_ready": bool(self.live_cfg)}

    def _pre(self, x):
        """흐름의 준비 한 가지 — 파일 사본 · 시험 덱(레포 `tests/fixtures/make_ppt`) · 손잡이(`knobs.json`) · 돌려주는 것 0/1."""
        try:
            if "upload" in x:                           # 내 파일 흐름 — 올린 파일을 이 세계의 gen/에
                shutil.copy(self.uploads / x["upload"], self.work / "gen" / x["upload"])
            elif "copy" in x:
                (self.work / "gen" / x["to"]).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / x["copy"], self.work / "gen" / x["to"])
            elif "ppt" in x:
                code = ("import sys;sys.path.insert(0,'tests');from fixtures.make_ppt import build_interpret;"
                        f"build_interpret(sys.argv[1])")
                subprocess.run([sys.executable, "-c", code, str(self.work / "gen" / x["ppt"])], cwd=str(ROOT), env=self.env,
                               check=True, capture_output=True, timeout=120)
            elif "fx" in x:                             # mock 초안 하나를 다른 이름으로(flows.MOCK_FAIL — 관문 FAIL 갈래) — 이 세계의 fixture 사본에만
                if self.probe is not None:
                    return 0
                fx = self.work / "fixtures" / "fixtures"
                shutil.copy(ROOT / x["py"], fx / "adapters" / f"{x['fx']}.py")
                shutil.copy(ROOT / x["json"], fx / "schemas" / f"{x['fx']}.json")
            elif "regen" in x:                          # mock 재생성 답(flows.MOCK_REGEN) — 이 세계의 fixture 사본에만
                if self.probe is not None:                 # 실호출 탐침 — 재생성 답은 답 책 · 테이프가 준다(llm_live.pre와 같다)
                    return 0
                fx = self.work / "fixtures" / "fixtures"
                for n in range(1, int(x.get("upto", 30)) + 1):
                    shutil.copy(ROOT / (x["src"] + ".py"), fx / "adapters" / f"{x['regen']}_rev{n}.py")
                    shutil.copy(ROOT / (x["src"] + ".json"), fx / "schemas" / f"{x['regen']}_rev{n}.json")
            elif "hint" in x:                           # mock 힌트 하나(덱 구조 · 쪽 해석 — `<doc_id>@deck.json` 등) — 이 세계의 fixture 사본에만
                if self.probe is not None:
                    return 0
                shutil.copy(ROOT / x["hint"], self.work / "fixtures" / "extract_hints" / Path(x["hint"]).name)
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
        if not self.steps:
            return False, "파일을 올리고 형식 · 층 · 시작 방법을 먼저 고른다"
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
            "confirm": lambda w, text: ["register", "confirm", text or w.flow["reg_type"], "--allow-mock"],
            "ingest": lambda w, text: ["ingest-file", w.doc(), "--doc-type", w.flow["reg_type"], "--allow-mock", "--step"],
            # 덱 구조 · 쪽 해석 — 원본은 쪽 해석을 시험 운행(--split-only)으로만 돈다(cli/ingest.py · 그래프 쓰기 0)
            "interpret": lambda w, text: ["ingest-file", w.doc(), "--doc-type", w.flow["reg_type"], "--allow-mock", "--split-only", "--step",
                                          "--interpret"],
            # ---- 원본 CLI 갈래 중 사람이 고르는 조작(흐름 지도 화면 「없음」 (a) — platform/docs/flow_map/README.md)
            "status": lambda w, text: ["register", "status", text or w.flow["reg_type"]],               # REG-STS-* (글 = 다른 이름 — --as로 만든 것)
            "regen": lambda w, text: w._gen(),                                                          # 등록된 형식 다시 → 헤더로 판단(REG-GEN-03~05)
            "revise": lambda w, text: w._gen("--revise"),                                               # REG-GEN-13
            "schema_only": lambda w, text: w._gen("--schema-only"),                                     # REG-GEN-14 → 확정 REG-CNF-07
            "as": lambda w, text: w._gen("--as", text),                                                 # REG-GEN-12
            "use_basic": lambda w, text: w._gen("--use-basic"),                                         # REG-FRM-07
            "resume": lambda w, text: w._gen("--resume", *(["--as", text] if text else [])),            # REG-GEN-15~18 (글 = --as로 만든 이름)
            "ingest_auto": lambda w, text: ["ingest-file", w.doc(), "--allow-mock", "--step"],          # 지문 스캔 ING-T-08~10
            "ingest_dt": lambda w, text: ["ingest-file", w.doc(), "--doc-type", text, "--allow-mock", "--step"],   # 사람이 고름
            "ingest_copy": lambda w, text: ["ingest-file", w.doc2(), "--doc-type", w.flow["reg_type"], "--allow-mock", "--step"],
            "ingest_copy_revise": lambda w, text: ["ingest-file", w.doc2(), "--doc-type", w.flow["reg_type"], "--revise",
                                                   "--allow-mock", "--step"],                                  # ING-T-15
            "boot_dry": lambda w, text: ["bootstrap", "--dry-run"],                                     # BOOT-DRY-01
            "boot": lambda w, text: ["bootstrap"],                                                      # BOOT-CAT-*
            # 좌표 미해소 — 문서 좌표 기록 + 재연결(cli/ops.py _relink · 원본 처방 줄 그대로 · 글 = "<doc_id>|<골격 이름>")
            "relink_plan": lambda w, text: ["ops", "relink", "all", "--doc", *w._coord(text), "--actor", w.by],
            "relink": lambda w, text: ["ops", "relink", "all", "--doc", *w._coord(text), "--actor", w.by, "--apply"],
            "doc_report": lambda w, text: ["show", "report", text, "--rows"]}                          # 재연결 뒤 판정 대장(읽기만)
    #: 글을 받는 조작과 그 글의 꼴(argv 한 칸으로만 간다 — 셸 0) · 나머지 조작은 글을 받지 않는다
    TEXT = {"instruct": None, "as": r"^[A-Za-z][A-Za-z0-9_]{0,40}$", "status": r"^[A-Za-z][A-Za-z0-9_]{0,40}$",
            "resume": r"^[A-Za-z][A-Za-z0-9_]{0,40}$", "ingest_dt": r"^[A-Za-z][A-Za-z0-9_@.\-가-힣]{0,80}$",
            "confirm": r"^[A-Za-z][A-Za-z0-9_]{0,40}(@[A-Za-z0-9_.\-가-힣]{1,80})?$",
            "relink_plan": RELINK, "relink": RELINK, "doc_report": r"^[A-Za-z0-9_.\-가-힣]{1,120}$"}

    #: 흐름의 형식(reg_type) 없이도 치는 조작 — 문서만 쓴다
    NO_TYPE = ("ingest_auto", "ingest_dt", "boot_dry", "boot", "relink_plan", "relink", "doc_report")
    #: 인입이 있는 흐름이면 좌표 미해소 처방(재연결)을 이어 칠 수 있다 — 인입 결과 화면의 「문서 좌표 없음」 줄에서
    RELINK_AFTER = ("ingest", "ingest_auto", "ingest_dt", "ingest_copy", "ingest_copy_revise")

    @staticmethod
    def _coord(text):
        doc, _, coord = str(text).partition("|")
        return [doc.strip(), "--coord", coord.strip()]

    def _gen(self, *extra):
        return ["register", "generate", self.flow["reg_type"], self.flow["layer"], self.doc(), "--allow-mock", *extra]

    def doc2(self):
        """흐름의 둘째 문서(같은 이름 · 다른 폴더 사본 — 개정 인입 갈래)."""
        return self._argv([self.flow["doc2"]])[0]

    def more(self, kind, text):
        """등록 격자 조작(헤더 행 · 열 ↔ 필드 클릭)이 지은 지시 글 → `register review <형식> --instruct "<글>"`, 또는 확정 · 인입 한 줄을 이어 돈다."""
        # 사람이 친 글 그대로 보낸다 — 줄은 살리고(시스템의 지시 해석이 줄을 문장 경계로 읽는다) 줄 안의 겹친 빈칸만 하나로
        text = "\n".join(" ".join(ln.split()) for ln in str(text or "").splitlines() if ln.strip())
        then = list(self.flow.get("then", ["instruct"]) or [])
        if kind in ("relink_plan", "relink", "doc_report") and (self.flow.get("stage") == "ing" or any(k in then for k in self.RELINK_AFTER)):
            then = [*then, kind]
        if kind == "lib_add" and kind in then:
            return self.lib_add(text)
        if kind not in self.MORE or kind not in then \
                or not (self.flow.get("reg_type") or kind in self.NO_TYPE):
            return False, "이 흐름에는 이어 칠 명령이 없다"
        if kind == "instruct" and not text:
            return False, "보낼 지시 글이 비었다"
        if kind in ("as", "ingest_dt", "relink_plan", "relink", "doc_report") and not text:
            return False, "이름을 적는다"
        if text and kind != "instruct" and not (kind in self.TEXT and re.match(self.TEXT[kind], text)):
            return False, "이 조작은 그 글을 받지 않는다" if kind not in self.TEXT else "이름 꼴이 아니다"
        if kind.startswith("ingest_copy") and not self.flow.get("doc2"):
            return False, "이 흐름에는 다른 폴더 사본이 없다"
        if kind.startswith("boot") and self.probe is not None:
            return False, "정보층 고치기는 mock 세계에서만"
        if kind == "relink" and self.probe is not None:
            return False, "재연결 적용(그래프 쓰기)은 mock 세계에서만 — 계획은 볼 수 있다"
        if not self.cmd:
            return False, "흐름을 먼저 시작한다"
        if self.running():
            return False, "시스템이 아직 돌고 있다"
        if kind == "boot":
            self.layers_dirty = False                      # 적용이 고친 것을 읽는다(그 뒤 고치면 다시 참)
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

    def layers(self, body):
        """정보층 패널의 사람 조작 — 작업 세계의 층 config · 공통 config 한 곳을 고친다(판정은 bootstrap 명령이 한다)."""
        if "boot" not in self.flow.get("then", []):
            return False, "이 흐름에서는 정보층을 고치지 않는다"
        if self.running():
            return False, "시스템이 아직 돌고 있다"
        ok, why = layers_edit.edit(self.home(), body)
        if ok:
            self.layers_dirty = True
        self.log(layers=body, ok=ok, by=self.by)
        self._bump()
        return ok, why

    def plat_cfg(self):
        """플랫폼 LLM 설정 — 화면의 실호출 스위치가 켜졌고 서버가 --live를 받았을 때만 · 그 밖은 None(mock 규칙)."""
        return plat_llm.config(self.live_cfg) if (self.want_live and self.live_cfg) else None

    def boot(self, body):
        """정보층 초안 — op: fit(양식 맞춤) · check(원본 판정, 임시 세계) · propose(보정 제안 전/후) · apply(작업 세계에 적용).
        적용은 **바로 앞 원본 판정이 같은 글에서 통과했을 때만**(판정은 원본 · 적용은 사람)."""
        if "boot" not in self.flow.get("then", []):
            return False, "이 흐름에서는 정보층을 고치지 않는다", None
        if self.running():
            return False, "시스템이 아직 돌고 있다", None
        op, ly, kind, text = body.get("op"), body.get("layer") or "", body.get("kind"), body.get("text") or ""
        if kind not in boot_draft.KINDS or ly not in layers_edit.layers(self.home()):
            return False, "층 · 자리(config · skeleton)를 고른다", None
        log = self.work / "plat_llm.jsonl"
        if op == "fit":
            out = boot_draft.fit(kind, text, ly, self.plat_cfg(), log)
        elif op == "check":
            out = boot_draft.check(self.home(), self.env, system, ly, kind, text)
            out["before"] = boot_draft.current(self.home(), ly, kind)
            out["diff"] = boot_draft.diff(out["before"], text)
            if kind == "skeleton":                     # 골격이 줄거나 바뀌면 적용 전에 보이게 — 층 그래프가 세워진 골격과 견준다
                out["skel"] = boot_draft.skel_change(self.skel_base().get(ly, out["before"]), text)
            self.boot_checked = {"layer": ly, "kind": kind, "sha": out["sha"], "ok": out["ok"]}
        elif op == "propose":
            out = boot_draft.propose(kind, text, ly, body.get("problems") or [], self.plat_cfg(), log)
        elif op == "apply":
            last = getattr(self, "boot_checked", None) or {}
            if last != {"layer": ly, "kind": kind, "sha": boot_draft.sha(text), "ok": True}:
                return False, "이 글은 원본 판정을 통과하지 않았다 — 다시 판정한 뒤 적용한다", None
            base = boot_draft.current(self.home(), ly, kind) if kind == "skeleton" else None
            ok, why = boot_draft.apply(self.home(), ly, kind, text)
            if ok and kind == "skeleton":              # 층 그래프가 세워진 골격 — 다음 bootstrap까지 첫 판을 붙든다
                self.skel_base().setdefault(ly, base)
                self._skel_at = len(self.steps)
            if not ok:
                return False, why, None
            self.layers_dirty = True
            out = {"applied": True}
        else:
            return False, "모르는 조작", None
        self.log(boot={"op": op, "layer": ly, "kind": kind}, by=self.by)
        self._bump()
        return True, None, out

    def skel_base(self):
        """층마다 「층 그래프가 세워진 골격 글」 — 골격 초안을 적용한 뒤 bootstrap이 돌기 전까지만 있다."""
        if not isinstance(getattr(self, "_skel_base", None), dict):
            self._skel_base = {}
        return self._skel_base

    def skel_pending(self):
        """적용했지만 아직 층 그래프에 들지 않은 골격 변화 — 층마다 skel_change."""
        at = getattr(self, "_skel_at", 0)
        if any(st.get("kind") == "boot" and st.get("rc") == 0 for st in self.steps[at:]):
            self._skel_base = {}                       # 적용 뒤 bootstrap이 통과했다 — 층 그래프가 새 골격으로 섰다
        out = {}
        for ly, base in self.skel_base().items():
            ch = boot_draft.skel_change(base, boot_draft.current(self.home(), ly, "skeleton"))
            if ch and (ch["gone"] or ch["added"] or ch["alias_gone"] or ch["alias_added"]):
                out[ly] = ch
        return out

    def copilot(self, body):
        """코파일럿 — 지금 세계의 글(시스템 줄 · 판단 자리 · 되돌린 답 · 명령 · 화면 패널)만 근거로 답한다. 쓰기 0 · 명령 0."""
        st = self.state()
        name = next((d.get("name") for d in flows.WB_DOCS if d.get("flow") == self.flow["id"]), None)
        ctx = copilot.context(st, {**self.flow, "name": name or self.flow.get("name") or self.flow["id"]}, str(body.get("panel") or "")[:4000])
        out = copilot.answer(ctx, str(body.get("q") or "")[:500], self.plat_cfg(), self.work / "plat_llm.jsonl")
        self.log(copilot={"q": body.get("q"), "by": out["by"]}, by=self.by)
        return out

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
            if self.mode() == "probe":                 # 탐침 — 이 줄의 보내기 직전 요청은 이 줄의 폴더에(가짜 응답기 기록)
                (self.work / "live" / f"step{i}").mkdir(parents=True, exist_ok=True)
                env["ONTO_LIVE_OUT"] = str(self.work / "live" / f"step{i}")
            p = subprocess.Popen([sys.executable, str(TAP), *st["cmd"], "--io", "json", "--by", self.by], cwd=str(ROOT),
                                 env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            with self.lock:
                self.proc = p
            if self.mode() == "live" and i == start:
                self.screen.append(f"[실호출] USE_MOCK=0 · 설정 파일 {Path(self.probe['live']).name} — 사내 LLM으로 실제로 보낸다")
            elif self.probe is not None and i == start:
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
                    elif self._gate_auto(msg):          # 노코드 작업대 — 단계 관문은 기본 답(멈춤이 눌려 있으면 그 자리에 선다)
                        msg["gate"] = True
                        auto = {"say": "c" if msg.get("kind") == "go" else ""}
                elif msg.get("t") == "end":
                    rc = msg.get("rc")
                else:
                    self.events.append(msg)
                    key = (step, msg.get("need"))
                    if msg.get("ev") == "통로 오류" and key in self.answers:
                        # 시스템이 그 답을 거부했다 — 같은 need를 다시 묻고 있다(화면에 다시 연다). 답 · 거부 기록의 열쇠는 (단계, need) —
                        # need만으로 찾으면 늘 빗나가 답이 남고 화면이 「처리 중」에 멈춘다(12-16 고침)
                        self.rejected[key] = {"answer": self.answers.pop(key), "why": msg.get("why")}
        if auto is not None:
            self._send(msg, auto, "관문 자동" if msg.get("gate") else "자동")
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
            self.answers[(need["step"], need["id"])] = {**ans, **({"auto": True} if by == "자동" else {}),
                                                        **({"gate": True} if by == "관문 자동" else {})}
            self.rejected.pop((need["step"], need["id"]), None)
        self.log(step=need["step"], need=need["id"], site=need.get("site"), by=by, answer=ans)
        return True, None

    def _gate_auto(self, msg):
        if not self.gate["auto"] or self.gate["hold"]:
            return False
        return msg.get("site") in GATE_SITES or msg.get("site") in GATE_DEFAULT

    def set_gate(self, body):
        """노코드 작업대의 관문 — `{auto}` 켜고 끄기 · `{hold}` 멈춤 누름/풂. 풀 때 지금 열린 관문이 있으면 그 기본 답을 보낸다."""
        if "auto" in body:
            self.gate["auto"] = bool(body["auto"])
        if "hold" in body:
            self.gate["hold"] = bool(body["hold"])
        self.log(gate=dict(self.gate), by=self.by)
        n = self.open_need()
        if n is not None and self._gate_auto(n):
            with self.lock:
                n["gate"] = True
            self._send(n, {"say": "c" if n.get("kind") == "go" else ""}, "관문 자동")
        self._bump()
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
            return {"ver": ver, "mode": self.mode(), "live_ready": bool(self.live_cfg), "custom": self.custom, "uploads": self.uploaded(), "notes": self.notes, "flow": self.flow["id"], "doc": self.doc(), "by": self.by, "cmd": self.cmd, "running": self.running(),
                    "rc": self.rc, "at": self.at, "steps": self.steps, "gate": self.gate, "gen": self.gen, "setup": self.setup, "setup_out": self.setup_out, "needs": self.needs,
                    "answers": {f"{k[0]}:{k[1]}": v for k, v in self.answers.items()},
                    "rejected": {f"{k[0]}:{k[1]}": v for k, v in self.rejected.items()},
                    "events": self.events, "screen": self.screen[-600:], "home": str(self.home()),
                    "carried": ({k: v for k, v in self.carried.items() if k != "lines"} if getattr(self, "carried", None) else None),
                    "lib": [{k: v for k, v in x.items() if k != "before"} for x in self.lib], "lib_cur": self.lib_cur,
                    "keep_ok": self.keep_from()}

    def llm(self):
        """명령 줄마다 LLM 지점에 들어간 것 · 나온 것(tap 기록 — llm_tap.py) — 화면의 「보낸 것 · 받은 것 · 반영」 재료."""
        out = []
        for i, st in enumerate(self.steps):
            f = self.work / "llm" / f"step{i}.jsonl"
            rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] if f.exists() else []
            c = Path(str(f) + ".counts.json")
            counts = json.loads(c.read_text(encoding="utf-8")) if c.exists() else {}
            out.append({"step": i, "cmd": st["cmd"], "kind": st.get("kind"), "rows": rows, "counts": counts, "live": self.live_rows(i)})
        return {"steps": out, "mode": self.mode()}

    def live_rows(self, i, cap=6000):
        """탐침 — 그 명령 줄이 가짜 응답기에 보낸 요청(보내기 직전 전문 · 녹화 키 · 엄격 규칙 · 준 답). mock 세계면 빈 목록."""
        f = self.work / "live" / f"step{i}" / "requests.jsonl"
        if self.mode() != "probe" or not f.exists():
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
        d = self.doc()
        return Path(d).stem if d else None

    def views(self, what):
        """화면 재료 — 시스템 산출물 읽기(`views.py`) · 등록 열 대장 · 구조 겹침(파싱 계약) · 셀 판정(판정 대장 + 그래프)."""
        if what == "ledger":
            return views.ledger_view(self.home(), self.flow.get("reg_type")) if self.flow.get("reg_type") else {"none": True}
        if what == "schema":
            return views.schema_view(self.home(), self.work, self.flow.get("reg_type")) if self.flow.get("reg_type") else {"none": True}
        if what == "reg":   # 산문 · PPT 등록 — 고정 어댑터가 원문을 나눈 결과(검수 자리 view.json · state.json)
            return views.register_view(self.home(), self.flow.get("reg_type")) if self.flow.get("reg_type") else {"none": True}
        if what == "ppt":   # PPT 격자는 시트가 아니라 슬라이드다
            return views.ppt_view(self.home(), self.doc_id()) if self.doc_id() else {"none": True}
        if not self.doc_id() or not self.grid().get("sheets"):
            return {"none": True}
        if what == "parsed":
            return views.parsed_view(self.home(), self.doc_id(), self.grid())
        if what == "cells":
            return views.cells_view(self.home(), self.doc_id(), self.grid())
        if what == "prose":
            return views.prose_view(self.home(), self.doc_id(), self.grid())
        return {"none": True}

    def grid(self):
        if self._grid is None and not self.doc():            # 문서 없는 흐름(골격 확정 · 견본을 아직 안 넣은 견본 묶음) — 원본 보기 대신 안내
            self._grid = {"none": True, "note": self.flow.get("hint") or "이 흐름은 문서를 읽지 않는다 — 판단 재료는 오른쪽 카드"}
        if self._grid is None:
            rc, out = system(["show", "grid", self.doc(), "--images", str(self.work / "grid_img"), "--json"], self.env)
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
        if path in ("/", "/wb", "/wb/"):                 # 노코드 작업대(실무자 화면)
            return self._send(200, (WEB / "wb" / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path in ("/dev", "/index.html"):              # 개발용 작업대(흐름 · 명령 줄이 보이는 예전 화면)
            return self._send(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path.startswith("/wb/") and re.fullmatch(r"/wb/[A-Za-z0-9_\-]+\.(js|css)", path):
            f = WEB / "wb" / path[4:]
            if f.is_file():
                return self._send(200, f.read_bytes(), "text/javascript; charset=utf-8" if f.suffix == ".js" else "text/css; charset=utf-8")
        if path == "/api/docs":
            return self._send(200, {"docs": flows.WB_DOCS, "now": self.world.flow["id"]})
        if path == "/api/state":
            since = int(qs.get("since", "0") or 0)
            return self._send(200, self.world.state(since, wait=min(float(qs.get("wait", "0") or 0), 25.0)))
        if path == "/api/grid":
            return self._send(200, self.world.grid())
        if path.startswith("/api/img/") and re.fullmatch(r"/api/img/[A-Za-z0-9_\-]+\.[a-z]{2,4}", path):   # 슬라이드 그림(show grid --images)
            f = self.world.work / "grid_img" / path[9:]
            if f.is_file():
                ct = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "bmp": "image/bmp", "svg": "image/svg+xml",
                      "webp": "image/webp"}.get(f.suffix[1:], "application/octet-stream")
                return self._send(200, f.read_bytes(), ct)
            return self._send(404, {"error": "없는 그림"})
        if path in ("/api/ledger", "/api/schema", "/api/parsed", "/api/cells", "/api/prose", "/api/ppt", "/api/reg"):
            return self._send(200, self.world.views(path.rsplit("/", 1)[1]))
        if path == "/api/llm":
            return self._send(200, self.world.llm())
        if path == "/api/layers":
            return self._send(200, layers_edit.view(self.world.home()))
        if path == "/api/boot":
            return self._send(200, {**boot_draft.slots(self.world.home()), "llm": "실호출" if self.world.plat_cfg() else "mock 규칙",
                                    "pending": self.world.skel_pending()})
        if path == "/api/layers_diff":
            w = self.world
            return self._send(200, {**layers_edit.diff(getattr(w, "base_layers", {}) or {}, layers_edit.snap(w.home())),
                                    "carried": getattr(w, "carried", None), "flow_layer": w.flow.get("layer"),
                                    "reg_type": w.flow.get("reg_type")})
        if path == "/api/types":
            return self._send(200, self.world.types())
        if path == "/api/samples":                       # 견본 묶음 — 레포 견본 목록(첫 화면 · 올리기 0)
            return self._send(200, {"samples": samples.public()})
        if path == "/api/libview":                       # 결과 보기 — 묶음 그래프 · 되감기 · 근거 · 표(읽기만)
            try:
                return self._send(200, self.world.lib_view(qs.get("s") or None))
            except Exception as e:                       # noqa: BLE001 — 화면이 멈추지 않게 까닭을
                return self._send(200, {"none": True, "why": f"{type(e).__name__}: {e}"})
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
        elif self.path == "/api/boot":
            try:
                ok, why, out = self.world.boot(body)
            except Exception as e:                    # noqa: BLE001 — 화면이 「처리 중」에 멈추지 않게 까닭을 돌려준다
                ok, why, out = False, f"플랫폼 오류 — {type(e).__name__}: {e}", None
            return self._send(200 if ok else 409, {"ok": ok, "why": why, **(out or {})})
        elif self.path == "/api/copilot":
            try:
                return self._send(200, {"ok": True, **self.world.copilot(body)})
            except Exception as e:                    # noqa: BLE001
                return self._send(200, {"ok": False, "why": f"플랫폼 오류 — {type(e).__name__}: {e}"})
        elif self.path == "/api/layers":
            ok, why = self.world.layers(body)
        elif self.path == "/api/upload":
            ok, why = self.world.upload(body)
        elif self.path == "/api/custom":
            ok, why = self.world.set_custom(body)
        elif self.path == "/api/gates":
            ok, why = self.world.set_gate(body)
        elif self.path == "/api/mode":
            ok, why = self.world.set_mode(body.get("live"))
        elif self.path == "/api/lib_pick":
            ok, why = self.world.lib_pick(body.get("id"))
        elif self.path == "/api/reset":
            self.world.fresh()
            ok, why = True, None
        elif self.path == "/api/flow":
            if body.get("flow") not in flows.BY_ID:
                return self._send(404, {"ok": False, "why": "없는 흐름"})
            if body.get("keep") and not self.world.keep_from():
                return self._send(409, {"ok": False, "why": "이어 받을 정보층 세계가 없다(정보층 흐름에서만 · 돌고 있지 않을 때)"})
            self.world.fresh(body["flow"], keep=bool(body.get("keep")))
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
    ap.add_argument("--live", metavar="LLM_JSON",
                    help="실호출 설정 파일(llm.json) — 주면 화면의 「실호출」 스위치를 켤 수 있다(기본은 꺼짐 · mock)")
    a = ap.parse_args(argv)
    if a.live and not Path(a.live).is_file():
        ap.error(f"--live 설정 파일이 없다: {a.live}")
    probe = {"book": a.book, "tape": a.tape} if (a.probe or a.book or a.tape) else None
    for f in (sys.stdout, sys.stderr):              # Windows 콘솔(cp949)에서도 한글 줄이 깨져 멈추지 않게
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace")
    own = flows.BY_ID.get(a.flow, {}).get("probe")          # 흐름이 탐침 답 책을 가지면(14 회차 미리 카드) 서버 옵션 없이도 탐침
    print(f"[작업대] {'실호출 탐침' if probe or own else 'mock'} 세계 준비 중 — {a.flow}")
    Handler.world = World(a.flow, a.by, probe, live=a.live)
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
