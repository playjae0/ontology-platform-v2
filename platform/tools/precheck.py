# -*- coding: utf-8 -*-
"""사전 점검 — 이 기계에서 v2가 도는지 차례로 재고, 결과를 텍스트 파일 하나로 남긴다(Windows · Linux 공통).

    python platform/tools/precheck.py                          # 전체(API 설정이 있으면 연결 확인까지)
    python platform/tools/precheck.py --quick                  # 흐름 실행(IPQC01)을 뺀 빠른 점검
    python platform/tools/precheck.py --config <llm.json>      # 그 설정 파일로 API 연결 확인
    python platform/tools/precheck.py --no-api                 # 설정이 있어도 API는 부르지 않는다
    python platform/tools/precheck.py --out <폴더>             # 결과 파일 자리(기본: platform/)

순서: ① 기계 · 파이썬 ② 인코딩 · 한글 경로 ③ 패키지 ④ 코드 지문 · 사본 지킴 ⑤ 원본 환경 점검(doctor --env)
⑥ 화면 서버 기동 ⑦ mock 흐름 IPQC01(등록 생성 → 지시 → 확정 → 인입, 화면 경로와 CLI 경로) ⑧ API 연결(설정이 있을 때만).
한 단계가 실패해도 멈추지 않고 끝까지 돈다. 종료 코드는 실패한 단계가 있으면 1, 없으면 0이다.

결과 파일(`precheck_<날짜_시각>.txt`)은 밖으로 가져가는 것을 전제로 쓴다.
- 문서 내용은 싣지 않는다(점검은 레포의 시험 문서 `tests/fixtures`만 쓴다).
- API 주소 · 키 · 모델 이름 · 사내 호스트 · IP · 기기 이름 · 사용자 이름 · 홈과 레포 경로는 가린 채로 쓴다.
- 그래도 붙여 넣기 전에 한 번 읽어 본다.

원본 코드(core · parser · cli)는 import하지 않고 자식 프로세스로만 부른다.
"""
from __future__ import annotations

import argparse
import contextlib
import getpass
import hashlib
import importlib.util
import json
import locale
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PY_MIN = (3, 10)
PY_TESTED = "3.10 · 3.11 · 3.12 · 3.13 · 3.14"

#: 패키지 — (import 이름, 배포 이름, 최소 판, 쓰임, 필수 여부)
PACKAGES = [
    ("openpyxl", "openpyxl", "3.1", "엑셀 격자 읽기 — 화면 서버와 엑셀 인입", True),
    ("pptx", "python-pptx", "0.6.21", "PPT 흐름 · 시험 덱 만들기", True),
    ("pymupdf", "PyMuPDF", "1.23", "쪽 캡처(PPT · PDF 판독) — 없으면 그 줄만 빠진다", False),
    ("PIL", "Pillow", "9", "쪽 캡처 보관(JPEG) — 없으면 보관만 꺼진다", False),
]

#: 코드 지문을 잴 자리 — 두 PC의 코드가 같은지 맞춰 보는 값(실행이 쓰는 폴더는 뺀다)
FP_DIRS = ("adapters", "cli", "core", "kit", "layers", "parser", "prompts", "schemas", "tests", "tools", "platform")
FP_SKIP_DIRS = {"__pycache__", ".git", ".venv", "venv", "state", "state_mock", "data", "parsed", "extract", "review",
                "export", "golden", "node_modules"}
FP_SKIP_FILES = {"llm.local.json", "llm.json", "PPT_shapes.pptx", "PDF_basic.pdf"}

STATUS = {"OK": "  OK  ", "WARN": " 주의 ", "FAIL": " 실패 ", "SKIP": " 건너뜀"}


# ---------------------------------------------------------------- 가리기
class Scrub:
    """결과 파일에 들어가면 안 되는 값을 가린다."""

    def __init__(self):
        self.pairs = []
        with contextlib.suppress(Exception):
            self.add(str(ROOT), "<레포>")
        with contextlib.suppress(Exception):
            self.add(tempfile.gettempdir(), "<임시>")
        with contextlib.suppress(Exception):
            self.add(str(Path.home()), "~")
        with contextlib.suppress(Exception):
            self.add(platform.node(), "<기기이름>", word=True)
        with contextlib.suppress(Exception):
            self.add(getpass.getuser(), "<사용자>", word=True)

    def add(self, value, mark, word=False):
        value = str(value or "").strip()
        if len(value) < 3:
            return
        for v in {value, value.replace("\\", "/"), value.replace("/", "\\")}:
            self.pairs.append((v, mark, word))
        self.pairs.sort(key=lambda x: -len(x[0]))

    def __call__(self, text):
        s = str(text)
        for v, mark, word in self.pairs:
            if word:
                s = re.sub(r"(?<![\w.-])" + re.escape(v) + r"(?![\w-])", mark, s, flags=re.I)
            else:
                s = s.replace(v, mark)
        s = re.sub(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s'\"<>)]+", "<주소>", s)
        s = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b", "<IP>", s)
        s = re.sub(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b", "<메일>", s)
        s = re.sub(r"(?i)\b(bearer|sk-|key[=:])\s*[A-Za-z0-9._\-]{8,}", r"\1<가림>", s)
        return s


SCRUB = Scrub()


# ---------------------------------------------------------------- 기록
class Report:
    def __init__(self):
        self.steps = []
        self.t0 = time.time()

    def step(self, no, title, status, lines=(), seconds=None):
        self.steps.append({"no": no, "title": title, "status": status, "lines": [SCRUB(x) for x in lines],
                           "seconds": seconds})
        tag = STATUS[status]
        sec = f" ({seconds:.0f}초)" if seconds is not None and seconds >= 1 else ""
        print(f"[{tag}] {no} {title}{sec}", flush=True)
        for x in self.steps[-1]["lines"]:
            print(f"          {x}", flush=True)

    def text(self, head):
        out = ["=" * 70, "v2 사전 점검 결과", "=" * 70, *head, ""]
        for s in self.steps:
            sec = f" ({s['seconds']:.0f}초)" if s["seconds"] is not None and s["seconds"] >= 1 else ""
            out.append(f"[{STATUS[s['status']]}] {s['no']} {s['title']}{sec}")
            out += [f"          {x}" for x in s["lines"]]
        n = {k: sum(1 for s in self.steps if s["status"] == k) for k in STATUS}
        out += ["", "-" * 70,
                f"요약: 통과 {n['OK']} · 주의 {n['WARN']} · 실패 {n['FAIL']} · 건너뜀 {n['SKIP']} · 전체 {time.time() - self.t0:.0f}초",
                "가린 값: 레포 · 홈 · 임시 경로, 기기 이름, 사용자 이름, 주소(URL), IP, 메일, API 키 · 모델 이름(설정 파일 값)"]
        return "\n".join(SCRUB(x) for x in out) + "\n"


def _env():
    env = dict(os.environ)
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    return env


def _run(argv, timeout, env=None, cwd=None):
    """자식 실행 — `(rc, 출력)`. 시간 초과는 rc None."""
    try:
        r = subprocess.run(argv, cwd=str(cwd or ROOT), env=env or _env(), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return None, out


def _tail(text, n=6):
    rows = [x.rstrip() for x in str(text).splitlines() if x.strip()]
    return [x[:200] for x in rows[-n:]]


def _ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def _libc_line():
    if platform.system() != "Linux":
        return []
    lib, ver = platform.libc_ver()
    note = ""
    if lib == "glibc" and ver and _ver_tuple(ver) < (2, 17):
        note = " — 2.17 미만은 고정 버전 휠(manylinux2014)이 맞지 않는다"
    return [f"C 라이브러리 {lib or '모름'} {ver or ''}{note}".rstrip()]


def _lock():
    """requirements-lock.txt → {배포 이름(소문자, - _ 통일): 판}"""
    f = HERE.parent / "requirements-lock.txt"
    out = {}
    if f.exists():
        for ln in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*([A-Za-z0-9._-]+)==([^\s#]+)", ln)
            if m:
                out[m.group(1).lower().replace("_", "-")] = m.group(2)
    return out


# ---------------------------------------------------------------- 단계
def s1_machine(rep):
    v = sys.version_info
    lines = [f"운영체제 {platform.system()} {platform.release()} · {platform.machine()}",
             f"Python {platform.python_version()} ({platform.python_implementation()}) · 실행 파일 {sys.executable}",
             f"가상환경 {'사용 중' if sys.prefix != getattr(sys, 'base_prefix', sys.prefix) else '아님'}",
             *_libc_line(),
             f"시험한 판: {PY_TESTED}(개발 · CI는 3.11)"]
    if v < PY_MIN:
        lines.append("3.10 미만은 돌지 않는다 — 3.9 이하에서는 표준 라이브러리 parser 모듈이 레포의 parser 폴더를 가린다")
        rep.step("①", "기계 · 파이썬", "FAIL", lines)
        return False
    rep.step("①", "기계 · 파이썬", "OK", lines)
    return True


def s2_encoding(rep):
    lines, status = [], "OK"
    fs, pref = sys.getfilesystemencoding(), locale.getpreferredencoding(False)
    out = getattr(sys.stdout, "encoding", "") or ""
    lines.append(f"파일 이름 인코딩 {fs} · 기본 인코딩 {pref} · 화면 출력 {out} · UTF-8 모드 {'켜짐' if sys.flags.utf8_mode else '꺼짐'}")
    if pref.lower().replace("-", "") not in ("utf8",) and not sys.flags.utf8_mode:
        lines.append("기본 인코딩이 UTF-8이 아니다 — 자식 프로세스는 UTF-8 모드로 부르므로 동작에는 지장이 없게 돼 있다.")
        lines.append("직접 run.py를 칠 때 한글이 깨지면 PYTHONUTF8=1을 켠다(설명 자료 참조)")
        status = "WARN"
    try:
        base = Path(tempfile.mkdtemp(prefix="precheck_"))
        d = base / "한글 폴더 (점검)"
        d.mkdir()
        f = d / "검사 파일_IPQC.txt"
        f.write_text("공정 · 검사항목 · ①②③", encoding="utf-8")
        ok_txt = f.read_text(encoding="utf-8") == "공정 · 검사항목 · ①②③"
        listed = [p.name for p in d.iterdir()] == ["검사 파일_IPQC.txt"]
        ok_xl = None
        src = ROOT / "tests" / "fixtures" / "raw" / "IPQC01.xlsx"
        if importlib.util.find_spec("openpyxl") and src.exists():
            shutil.copy(src, d / "검사 성적서.xlsx")
            rc, txt = _run([sys.executable, "-c", "import openpyxl,sys;wb=openpyxl.load_workbook(sys.argv[1]);"
                            "print(len(wb.sheetnames))", str(d / "검사 성적서.xlsx")], 120)
            ok_xl = rc == 0
        shutil.rmtree(base, ignore_errors=True)
        lines.append(f"한글 · 빈칸 경로: 파일 쓰기 · 읽기 {'됨' if ok_txt else '안 됨'} · 목록 {'됨' if listed else '안 됨'}"
                     + ("" if ok_xl is None else f" · 엑셀 열기(자식 프로세스) {'됨' if ok_xl else '안 됨'}"))
        if not (ok_txt and listed and ok_xl is not False):
            status = "FAIL"
    except Exception as e:  # noqa: BLE001 — 점검은 끝까지 간다
        lines.append(f"한글 경로 시험 실패 — {type(e).__name__}: {e}")
        status = "FAIL"
    rp = str(ROOT)
    if any(ord(c) > 127 for c in rp) or " " in rp:
        lines.append("레포 경로에 한글 또는 빈칸이 있다 — 위 시험이 통과하면 문제 없다(문제가 생기면 영문 경로로 옮긴다)")
    rep.step("②", "인코딩 · 한글 경로", status, lines)


def s3_packages(rep):
    lines, status = [], "OK"
    for mod, dist, need, why, must in PACKAGES:
        found = importlib.util.find_spec(mod) is not None or (mod == "pymupdf" and importlib.util.find_spec("fitz"))
        ver = ""
        if found:
            with contextlib.suppress(Exception):
                from importlib import metadata
                ver = metadata.version(dist)
        if not found:
            lines.append(f"{dist} 없음 ({'필수' if must else '선택'}) — {why}")
            status = "FAIL" if must else ("WARN" if status == "OK" else status)
        elif ver and _ver_tuple(ver) < _ver_tuple(need):
            lines.append(f"{dist} {ver} — {need} 이상이 필요하다 · {why}")
            status = "FAIL" if must else ("WARN" if status == "OK" else status)
        else:
            lines.append(f"{dist} {ver or '(판 모름)'} — {why}")
    if importlib.util.find_spec("pymupdf") or importlib.util.find_spec("fitz"):
        with contextlib.suppress(Exception):
            from importlib import metadata
            if _ver_tuple(metadata.version("PyMuPDF")) >= (2,):
                lines.append("PyMuPDF 2.x — onnxruntime 등 무거운 의존이 함께 들어온다. 1.x(고정 버전 1.26.0)를 권한다")
                status = "WARN" if status == "OK" else status
    lock, diff = _lock(), []
    with contextlib.suppress(Exception):
        from importlib import metadata
        for name, want in lock.items():
            try:
                have = metadata.version(name)
            except metadata.PackageNotFoundError:
                have = "없음"
            if have != want:
                diff.append(f"{name} {have}(고정 {want})")
    if lock and diff:
        lines.append("고정 버전(requirements-lock.txt)과 다름: " + ", ".join(diff))
        lines.append("두 PC의 판을 맞추려면 고정 버전 파일로 다시 설치한다 — 동작 자체는 위 판정을 따른다")
        status = "WARN" if status == "OK" else status
    elif lock:
        lines.append(f"고정 버전(requirements-lock.txt) {len(lock)}종과 모두 같다")
    lines.append("LibreOffice(soffice)는 pip로 들어오지 않는다 — 있는지는 ⑤가 잰다(PPT 실호출 캡처에만 필요)")
    rep.step("③", "패키지", status, lines)


def fingerprint():
    """코드 지문 — 줄 끝을 LF로 맞춰 잰 sha256 앞 16자와 파일 수. 두 PC가 같으면 코드가 같다."""
    h, n = hashlib.sha256(), 0
    files = [ROOT / x for x in ("run.py", "router.py", "doctor.py", "requirements.txt")]
    for d in FP_DIRS:
        for dp, dns, fns in os.walk(ROOT / d):
            dns[:] = sorted(x for x in dns if x not in FP_SKIP_DIRS)
            for f in sorted(fns):
                if f in FP_SKIP_FILES or f.endswith((".pyc", ".pyo")) or f.startswith("precheck_"):
                    continue
                files.append(Path(dp) / f)
    for p in sorted(files, key=lambda x: x.relative_to(ROOT).as_posix()):
        if not p.is_file():
            continue
        h.update(p.relative_to(ROOT).as_posix().encode("utf-8") + b"\0")
        h.update(p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
        n += 1
    return h.hexdigest()[:16], n


def s4_code(rep):
    t0 = time.time()
    lines, status = [], "OK"
    try:
        fp, n = fingerprint()
        lines.append(f"코드 지문 {fp} · 파일 {n}개 — 두 PC의 값이 같으면 같은 코드다")
    except Exception as e:  # noqa: BLE001
        lines.append(f"코드 지문 실패 — {type(e).__name__}: {e}")
        status = "WARN"
    rc, out = _run([sys.executable, str(HERE / "system_guard.py")], 120)
    lines += _tail(out, 4)
    if rc != 0:
        status = "FAIL"
    git = shutil.which("git") and (ROOT / ".git").exists()
    lines.append("git 저장소" if git else "git 저장소 아님(파일만 옮긴 폴더) — 지킴 검사는 해시로 쟀다")
    rep.step("④", "코드 지문 · 사본 지킴", status, lines, time.time() - t0)


def s5_doctor(rep):
    t0 = time.time()
    rc, out = _run([sys.executable, str(ROOT / "doctor.py"), "--env"], 600)
    rows = []
    for ln in out.splitlines():
        m = re.match(r"^\s*\[\s*([^\]]+?)\s*\]\s+(.*)$", ln)
        if m:
            rows.append((m.group(1), m.group(2).strip()))
    bad = [r for r in rows if r[0] not in ("OK", "주의")]
    warn = [r for r in rows if r[0] == "주의"]
    lines = [f"원본 doctor.py --env — 항목 {len(rows)} · OK {len(rows) - len(bad) - len(warn)} · 주의 {len(warn)} · 그 밖 {len(bad)}"
             + ("" if rc is not None else " · 시간 초과")]
    lines += [f"[{a}] {b[:160]}" for a, b in bad + warn]
    known = [b for a, b in warn if "코어 필수 외부 의존" in b]
    if known:
        lines.append("「코어 필수 외부 의존 1종(parser)」 주의는 원본에서도 같다(원본 안건 — 동작에는 지장 없음)")
    if rc is None or (rc != 0 and not rows):
        lines += _tail(out)
    status = "FAIL" if (rc is None or bad) else ("WARN" if warn else "OK")
    rep.step("⑤", "원본 환경 점검(doctor --env)", status, lines, time.time() - t0)


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def s6_server(rep):
    t0 = time.time()
    port = _free_port()
    lines, status = [], "FAIL"
    log = Path(tempfile.mkdtemp(prefix="precheck_srv_")) / "server.log"
    with open(log, "w", encoding="utf-8") as lf:
        p = subprocess.Popen([sys.executable, str(ROOT / "platform" / "backend" / "system_server.py"), "--port", str(port)],
                             cwd=str(ROOT), env=_env(), stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try:
            deadline, got = time.time() + 240, None
            while time.time() < deadline and p.poll() is None:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/flows", timeout=5) as r:
                        got = json.loads(r.read().decode("utf-8"))
                    break
                except Exception:  # noqa: BLE001 — 아직 안 떴다
                    time.sleep(1)
            if got is not None:
                flows = got if isinstance(got, list) else got.get("flows", got)
                lines.append(f"서버가 떴다 — 흐름 {len(flows)}개 · 첫 mock 세계 준비(init · bootstrap) 포함 {time.time() - t0:.0f}초")
                with contextlib.suppress(Exception):
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
                        html = r.read()
                    lines.append(f"화면 파일 응답 {len(html)} 바이트")
                status = "OK"
            else:
                lines.append("서버가 응답하지 않았다" + (f" — 프로세스가 끝남(rc {p.returncode})" if p.poll() is not None else " — 240초 초과"))
        finally:
            if p.poll() is None:
                p.terminate()
                with contextlib.suppress(Exception):
                    p.wait(10)
                if p.poll() is None:
                    p.kill()
    if status != "OK":
        lines += _tail(log.read_text(encoding="utf-8", errors="replace"), 8)
    shutil.rmtree(log.parent, ignore_errors=True)
    lines.append("포트는 빈 자리를 골라 127.0.0.1에만 열었다(실사용 기본 8765)")
    rep.step("⑥", "화면 서버 기동", status, lines, time.time() - t0)


def s7_flow(rep):
    t0 = time.time()
    if not importlib.util.find_spec("openpyxl") or not importlib.util.find_spec("pptx"):
        rep.step("⑦", "mock 흐름 IPQC01(등록 → 인입)", "SKIP", ["openpyxl · python-pptx가 없어 건너뛴다(③)"])
        return
    rc, out = _run([sys.executable, str(HERE / "path_compare.py"), "wb_reg"], 1500)
    keep = [x for x in out.splitlines() if re.search(r"\[path_compare\]|단계|다름|FAIL|PASS|같음|rc ", x)]
    lines = ["시나리오 wb_reg — IPQC01 등록 생성 → 열 지시 → 등록 확정 → 같은 문서 인입, 화면 서버 API와 CLI로 각각 돌려 단계마다 대조"]
    lines += [x.strip()[:200] for x in keep[-8:]] or _tail(out)
    status = "OK" if rc == 0 else "FAIL"
    if rc is None:
        lines.append("시간 초과(25분)")
    rep.step("⑦", "mock 흐름 IPQC01(등록 → 인입)", status, lines, time.time() - t0)


def find_config(arg):
    """API 설정 자리 — `--config` > ONTO_CONFIG > ~/.onto/llm.json > <레포>/llm.local.json > $ONTO_HOME/llm.json(원본 순서와 같다)."""
    if arg:
        return Path(arg).expanduser()
    cand = [os.environ.get("ONTO_CONFIG"), os.path.expanduser("~/.onto/llm.json"), str(ROOT / "llm.local.json")]
    if os.environ.get("ONTO_HOME"):
        cand.append(os.path.join(os.environ["ONTO_HOME"], "llm.json"))
    for c in cand:
        if c and os.path.isfile(c):
            return Path(c)
    return None


def s8_api(rep, arg, skip):
    t0 = time.time()
    no, title = "⑧", "API 연결(run.py llm-check)"
    if skip:
        rep.step(no, title, "SKIP", ["--no-api로 건너뛰었다"])
        return
    cfg = find_config(arg)
    env_only = bool(os.environ.get("LLM_GATEWAY_URL"))
    if cfg is None and not env_only:
        rep.step(no, title, "SKIP", ["API 설정이 없다(llm.local.json · ~/.onto/llm.json · ONTO_CONFIG · 환경변수 모두 없음)",
                                     "mock 화면만 쓸 때는 정상이다"])
        return
    values = {}
    if cfg is not None:
        if not cfg.is_file():
            rep.step(no, title, "FAIL", [f"--config로 준 파일이 없다: {cfg}"])
            return
        try:
            values = json.loads(cfg.read_text(encoding="utf-8-sig"))
        except Exception as e:  # noqa: BLE001
            rep.step(no, title, "FAIL", [f"설정 파일을 JSON으로 읽지 못했다 — {type(e).__name__}(값은 싣지 않는다)"])
            return
    for k in ("LLM_GATEWAY_URL", "LLM_API_KEY", "CHAT_MODEL", "EMBED_MODEL", "EMBED_GATEWAY_URL"):
        for v in (values.get(k), os.environ.get(k)):
            if v:
                SCRUB.add(str(v), f"<{k}>")
                m = re.match(r"^[a-z]+://([^/:]+)", str(v))
                if m:
                    SCRUB.add(m.group(1), "<호스트>")
    env = _env()
    if cfg is not None:
        env["ONTO_CONFIG"] = str(cfg)
    rc, out = _run([sys.executable, str(ROOT / "run.py"), "llm-check"], 600, env=env)
    rows, started = [], False
    for x in out.splitlines():
        if re.match(r"^\s*\[", x):
            started = True
        if started and x.strip() and not set(x.strip()) <= {"="}:
            rows.append(x.rstrip())
    lines = [f"설정 파일 {'있음' if cfg else '없음(환경변수)'} · 설정한 키: "
             + ", ".join(sorted(k for k in values if values.get(k) not in (None, ""))) if values else
             f"설정 파일 {'있음' if cfg else '없음(환경변수)'}"]
    lines += [x.strip()[:300] for x in rows] or _tail(out)
    status = "OK" if rc == 0 else "FAIL"
    if rc is None:
        lines.append("시간 초과(10분)")
    rep.step(no, title, status, lines, time.time() - t0)


def main(argv=None):
    ap = argparse.ArgumentParser(description="v2 사전 점검 — 결과를 텍스트 파일 하나로 남긴다")
    ap.add_argument("--out", default=str(HERE.parent), help="결과 파일 폴더(기본: platform/)")
    ap.add_argument("--config", help="API 설정 파일(llm.json) — 주면 그것으로 연결 확인")
    ap.add_argument("--no-api", action="store_true", help="API 설정이 있어도 부르지 않는다")
    ap.add_argument("--quick", action="store_true", help="⑦ mock 흐름 실행을 뺀다")
    a = ap.parse_args(argv)
    for st in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            st.reconfigure(encoding="utf-8", errors="replace")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    head = [f"시각 {time.strftime('%Y-%m-%d %H:%M:%S')} · 옵션 {' '.join(sys.argv[1:]) or '(없음)'}"]
    print("\n".join(head), flush=True)
    rep = Report()
    steps = [lambda: s1_machine(rep), lambda: s2_encoding(rep), lambda: s3_packages(rep), lambda: s4_code(rep),
             lambda: s5_doctor(rep), lambda: s6_server(rep)]
    for f in steps:
        try:
            f()
        except Exception as e:  # noqa: BLE001 — 점검은 끝까지 간다
            rep.step("?", "점검 도중 예외", "FAIL", [f"{type(e).__name__}: {e}"])
    if a.quick:
        rep.step("⑦", "mock 흐름 IPQC01(등록 → 인입)", "SKIP", ["--quick으로 건너뛰었다"])
    else:
        try:
            s7_flow(rep)
        except Exception as e:  # noqa: BLE001
            rep.step("⑦", "mock 흐름 IPQC01(등록 → 인입)", "FAIL", [f"{type(e).__name__}: {e}"])
    try:
        s8_api(rep, a.config, a.no_api)
    except Exception as e:  # noqa: BLE001
        rep.step("⑧", "API 연결(run.py llm-check)", "FAIL", [f"{type(e).__name__}: {e}"])
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"precheck_{stamp}.txt"
    f.write_text(rep.text(head), encoding="utf-8")
    fails = sum(1 for s in rep.steps if s["status"] == "FAIL")
    print(f"\n결과 파일: {f}\n실패 {fails}단계 — 붙여 넣기 전에 파일을 한 번 읽어 본다", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
