"""실호출 스위치 점검 — 화면의 「실호출」(서버 `--live <llm.json>`)이 탐침에서 잰 길과 같은 명령 · 환경으로 도는가.

탐침(`--probe`)은 원본 실호출 경로(USE_MOCK=0)를 타되 게이트웨이 HTTP 한 자리만 가짜 응답기가 받는다. path_compare의 탐침 시나리오가
그 길에서 「화면 = CLI 보내기 직전 요청」을 잰다. 실호출 스위치가 그 결과를 물려받으려면 둘이 **게이트웨이 상대만** 달라야 한다:
  ① 명령 줄 — 같은 흐름 · 같은 단계에서 `World._argv`가 짓는 argv가 탐침과 실호출에서 같다(--allow-mock 뺌 · --no-capture 규칙).
  ② 환경 — `live_env`와 `probe_env`의 차이가 게이트웨이 설정(설정 파일 · 주소 · 모델 · 재시도 · 시간)과 가짜 응답기 몫(ONTO_LIVE_* ·
     live_site의 PYTHONPATH)뿐이고, 둘 다 USE_MOCK=0 · 상태 루트는 세계 안이다.
  ③ 실호출 환경은 가짜 응답기를 싣지 않는다(PYTHONPATH에 live_site 없음) — 사람이 둔 설정 파일만 본다(원본 gateway: ONTO_CONFIG를 주면 그 파일만).
실제 전송은 하지 않는다(세계를 띄우지 않고 함수만 잰다).

    python3 platform/tools/live_switch_check.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
import flows  # noqa: E402
import system_server as S  # noqa: E402

#: 탐침과 실호출이 달라도 되는 환경 키 — 게이트웨이 상대(설정 파일 · 주소 · 모델 · 재시도 · 시간)와 가짜 응답기 몫
ALLOWED = {"ONTO_CONFIG", "LLM_GATEWAY_URL", "CHAT_MODEL", "EMBED_MODEL", "LLM_RETRY", "LLM_TIMEOUT", "PYTHONPATH",
           "ONTO_LIVE_OUT", "ONTO_LIVE_ROOTS", "ONTO_LIVE_ANSWER", "ONTO_LIVE_BOOK", "ONTO_LIVE_TAPE"}


def _world(probe, work):
    w = S.World.__new__(S.World)                    # 세계를 띄우지 않는다 — 명령 짓기만 잰다
    w.probe, w.work, w.notes = probe, work, []
    return w


def main():
    bad = []
    work = Path(tempfile.mkdtemp(prefix="live_switch_"))
    cfg = work / "llm.json"
    cfg.write_text("{}", encoding="utf-8")
    pe, le = S.probe_env(work), S.live_env(work, cfg)
    for k in sorted(set(pe) | set(le)):
        if pe.get(k) != le.get(k) and k not in ALLOWED and k != "ONTO_HOME":
            bad.append(f"환경 {k}: 탐침 {pe.get(k)!r} · 실호출 {le.get(k)!r}")
    if pe.get("ONTO_HOME") != le.get("ONTO_HOME"):
        bad.append("상태 루트가 다르다")
    for e, n in ((pe, "탐침"), (le, "실호출")):
        if e.get("USE_MOCK") != "0":
            bad.append(f"{n} USE_MOCK이 0이 아니다")
    if str(S.LIVE_SITE) in le.get("PYTHONPATH", ""):
        bad.append("실호출 환경에 가짜 응답기(live_site)가 실렸다")
    if le.get("ONTO_CONFIG") != str(cfg.resolve()):
        bad.append("실호출 환경이 사람이 준 설정 파일을 보지 않는다")
    pw, lw = _world({"book": None, "tape": None}, work), _world({"live": str(cfg)}, work)
    n = 0
    for f in flows.FLOWS:
        for st in f.get("steps", []):
            n += 1
            a, b = pw._argv(st["cmd"]), lw._argv(st["cmd"])
            if a != b:
                bad.append(f"명령 {f['id']}: 탐침 {a} · 실호출 {b}")
    print(f"[live_switch_check] 환경 키 {len(set(pe) | set(le))} · 흐름 명령 {n}줄 — " + ("통과" if not bad else f"다름 {len(bad)}"))
    for x in bad:
        print("  ·", x)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
