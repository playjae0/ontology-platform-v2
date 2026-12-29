# -*- coding: utf-8 -*-
"""화면이 LLM을 부르는 자리. 모두 엔진의 게이트웨이(`core/llm/gateway.py`)로 보낸다.

- 모델, 주소, 키: `llm.json`. 읽는 것도 게이트웨이다.
- 지시문: `prompts/9.x_screen_*.md`. 「## 지시문」 아래만 보낸다.
- 보낸 것, 받은 것, 토큰: 프로젝트의 `log/*.jsonl`(화면 아래의 LLM 사용에 보인다).

서버는 게이트웨이를 자식 프로세스에서만 쓴다(설정이 환경변수로 들어가서 서버의 것과 섞이지 않게). 양식 등록은 일꾼(`register_work.py`)이 자식이고,
준비 화면은 이 파일을 자식으로 부른다(`ask`).
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class NoAnswer(Exception):
    """LLM이 답하지 않았다."""


def text(name):
    """지시문 파일의 본문."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from core.llm import gateway
    p = gateway.prompt_path(name)
    if not p:
        raise FileNotFoundError(f"지시문이 없다: prompts/<번호>_{name}.md")
    return Path(p).read_text(encoding="utf-8").split("\n## 지시문\n", 1)[1].strip()


def ready(path):
    """LLM 설정 파일에 주소와 모델이 적혀 있는가."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8-sig")) if path else {}
    except (OSError, ValueError):
        return False
    v = [str(d.get(k) or "") for k in ("LLM_GATEWAY_URL", "CHAT_MODEL")]
    return all(v) and not any("<" in x for x in v)


def record(log, point):
    """게이트웨이의 전송을 감싸 보낸 것, 받은 것, 토큰을 남긴다. 자식 프로세스 안에서만 부른다."""
    from core.llm import gateway
    post0, lock = gateway._post, threading.Lock()

    def post(url, payload, key, timeout):
        t0, d, err = time.time(), None, None
        try:
            d = post0(url, payload, key, timeout)
            return d
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            raise
        finally:
            if "messages" in payload:
                row = {"point": point, "model": payload.get("model"), "messages": payload["messages"], "error": err,
                       "out": ((((d or {}).get("choices") or [{}])[0]).get("message") or {}).get("content"), "usage": (d or {}).get("usage"),
                       "at": time.strftime("%Y-%m-%d %H:%M:%S"), "secs": round(time.time() - t0, 2)}
                with lock, open(log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
    gateway._post = post


def ask(env, messages, schema, point, log, timeout=300):
    """서버에서 한 번 묻는다. 꼴이 맞는 답(dict)을 돌려주고, 답이 없으면 `NoAnswer`."""
    job = {"messages": messages, "schema": schema, "point": point, "log": str(log)}
    try:
        r = subprocess.run([sys.executable, str(Path(__file__))], input=json.dumps(job, ensure_ascii=False), cwd=str(ROOT), env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise NoAnswer("시간 초과") from None
    if r.returncode:
        print(r.stderr[-2000:], file=sys.stderr)
        raise NoAnswer("오류")
    return json.loads(r.stdout.strip().splitlines()[-1])


def main():
    for f in (sys.stdin, sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(ROOT))
    from core.llm import gateway
    job = json.loads(sys.stdin.read())
    record(job["log"], job["point"])
    print("\n" + json.dumps(gateway.chat(job["messages"], json_schema=job["schema"], point=job["point"]), ensure_ascii=False))


if __name__ == "__main__":
    main()
