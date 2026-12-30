# -*- coding: utf-8 -*-
"""화면 쪽에서 사람이 바꿀 수 있는 숫자. `<프로젝트>/settings.json`에 바꿀 것만 적는다. 없으면 아래 기본값이다.

엔진의 기준값은 여기가 아니라 `<프로젝트>/state/knobs.json`이다(목록: `python run.py show knobs`).
"""
from __future__ import annotations

import json
from pathlib import Path

#: 이름: (기본값, 뜻)
KEYS = {
    "guess_rows": (20, "「빈칸 추천」: 시트마다 LLM에 보내는 앞쪽 행 수"),
    "pretalk_rows": (40, "판정 전 코파일럿: 고른 시트에서 보내는 행 수"),
    "pretalk_other_rows": (12, "판정 전 코파일럿: 다른 시트에서 보내는 행 수"),
    "shape_rows": (60, "판정: 읽을 수 없는 구조를 찾을 때 보내는 데이터 행 수"),
    "shape_left_rows": (20, "판정: 그때 함께 보내는, 읽지 않는 행 수"),
    "talk_rows": (60, "판정 뒤 코파일럿: header 아래에서 보내는 행 수"),
    "outline_rows": (400, "산문 코파일럿: 본문 줄까지 모두 보내는 시트의 줄 수. 넘으면 제목과 가리킨 행의 둘레만 보낸다"),
    "chat_turns": (12, "코파일럿에 함께 보내는 앞 대화 수"),
    "undo": (20, "되돌릴 수 있는 횟수"),
    "versions": (40, "준비 화면: 항목마다 남기는 이전 판의 수"),
}


class BadSettings(ValueError):
    """설정 파일을 쓸 수 없다. 글은 화면에 그대로 보인다."""


def load(root):
    out = {k: v for k, (v, _d) in KEYS.items()}
    f = Path(root) / "settings.json"
    if not f.is_file():
        return out
    try:
        d = json.loads(f.read_text(encoding="utf-8-sig"))
    except ValueError:
        raise BadSettings("프로젝트 폴더의 settings.json이 JSON 형식이 아닙니다.") from None
    if not isinstance(d, dict):
        raise BadSettings("프로젝트 폴더의 settings.json은 {\"이름\": 숫자} 꼴이어야 합니다.")
    for k, v in d.items():
        if k not in KEYS:
            raise BadSettings(f"settings.json의 '{k}'는 없는 이름입니다. 쓸 수 있는 것: {', '.join(KEYS)}")
        if type(v) is not int or v < 1:
            raise BadSettings(f"settings.json의 '{k}'는 1 이상의 정수여야 합니다.")
        out[k] = v
    return out
