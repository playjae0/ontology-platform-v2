# -*- coding: utf-8 -*-
"""엔진을 부르는 자리. 화면 서버는 엔진(`run.py`, `core`, `parser`, `cli`)을 자식 프로세스로만 부른다. 엔진은 화면을 모른다."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _config_keys():
    """게이트웨이 설정의 키 목록. 엔진(`core/llm/gateway.py`)의 것을 그대로 쓴다(두 벌로 적지 않는다)."""
    sys.path.insert(0, str(ROOT))
    from core.llm import gateway
    return gateway.CONFIG_KEYS


CONFIG_KEYS = _config_keys()


def system(args, env, timeout=300):
    """엔진 명령 한 번. (종료 코드, 출력)을 돌려준다."""
    r = subprocess.run([sys.executable, str(ROOT / "run.py"), *args], cwd=str(ROOT), env=env, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout)
    return r.returncode, r.stdout + r.stderr
