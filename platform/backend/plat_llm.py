# -*- coding: utf-8 -*-
"""플랫폼 LLM — 작업대가 **스스로** 부르는 LLM(골격 · config 초안 보정 제안 · 코파일럿). 원본 시스템의 LLM 지점이 아니다.

- 원본 판정은 바꾸지 않는다: 여기서 나온 것은 **제안**이다. 판정은 원본 검사기(`run.py skeleton-status` · `bootstrap --dry-run`)가,
  적용은 사람이 한다.
- 실호출 설정은 서버 `--live llm.json`과 같은 파일 · 같은 키(`LLM_GATEWAY_URL` · `LLM_API_KEY` · `CHAT_MODEL`)를 읽는다.
  지점별 모델은 원본 B252와 같은 꼴(`CHAT_MODEL_BY_POINT`)에 플랫폼 지점 이름(`POINTS`)을 쓴다 — 원본 route.KEYS 검사는 이 파일을
  보지 않는다(원본 지점 이름이 아니므로 원본 쪽 설정에 넣지 않는다).
- mock이면 부르지 않는다 — 부르는 쪽의 규칙 제안이 대신한다(구조 확인용 · 화면에 「mock 규칙」으로 보인다).
- 부를 때마다 보낸 것 · 받은 것을 작업 자리 `plat_llm.jsonl`에 한 줄로 남긴다(실호출 확인 때 대조 재료).
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

POINTS = {"boot_fix": "골격 · config 초안 보정 제안", "copilot": "코파일럿 — 지금 단계 · 할 일 · 문제"}


def config(path):
    """실호출 설정 — 파일이 없거나 주소 · 모델이 비면 None(mock)."""
    if not path:
        return None
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    url, model = str(d.get("LLM_GATEWAY_URL") or "").rstrip("/"), str(d.get("CHAT_MODEL") or "")
    if not url or not model or "<" in url or "<" in model:
        return None
    return {"url": url, "key": str(d.get("LLM_API_KEY") or ""), "model": model,
            "by_point": d.get("CHAT_MODEL_BY_POINT") or {}, "timeout": float(d.get("LLM_TIMEOUT") or 60)}


def chat(cfg, point, messages, log=None, json_mode=False):
    """`/chat/completions` 한 번 — 답 글을 돌려준다. 실패는 예외(부르는 쪽이 화면에 그대로 말한다)."""
    assert point in POINTS, point
    payload = {"model": (cfg["by_point"] or {}).get(point) or cfg["model"], "messages": messages}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(f"{cfg['url']}/chat/completions", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {cfg['key']}"} if cfg["key"] else {})})
    t0, out, err, usage = time.time(), None, None, None
    try:
        with urllib.request.urlopen(req, timeout=cfg["timeout"]) as r:
            d = json.loads(r.read().decode("utf-8"))
        usage, out = d.get("usage"), d["choices"][0]["message"]["content"]
        return out
    except Exception as e:                                     # noqa: BLE001 — 화면에 까닭을 그대로
        err = f"{type(e).__name__}: {e}"
        raise
    finally:
        if log:
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"point": point, "model": payload["model"], "messages": messages, "out": out, "error": err,
                                    "at": time.strftime("%Y-%m-%d %H:%M:%S"), "usage": usage,
                                    "secs": round(time.time() - t0, 2)}, ensure_ascii=False) + "\n")


def record(log, point, messages, out):
    """mock 규칙의 제안도 같은 꼴로 남긴다(실호출과 나란히 볼 수 있게)."""
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"point": point, "model": "mock 규칙", "messages": messages, "out": out, "error": None, "secs": 0},
                               ensure_ascii=False) + "\n")


def json_of(text):
    """LLM 답에서 JSON 하나 — 코드 울타리(```)를 벗긴다."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return json.loads(t)
