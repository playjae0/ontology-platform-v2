# -*- coding: utf-8 -*-
"""온톨로지 맵의 재료 — 서비스 서버가 자식 프로세스로 부른다(읽기만, LLM 0). 상태 폴더는 환경 변수 ONTO_HOME이 정한다.

    python platform/backend/map_dump.py      관계 지도(`cli.ontology_map`의 SVG), 관계 목록, 종류마다 속한 층

마지막 줄에 JSON 하나를 낸다. 그리기는 엔진의 것을 그대로 쓴다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def everything():
    from cli import config_map as M, ontology_map as OM
    model = M.build()
    defs = {(p["lower"], p["upper"], p["rel"]): p.get("정의문") for p in model["pair_defs"]}
    for f in M.read()[1].values():
        for p in f.get("relation_patterns") or []:
            defs[(p.get("src"), p.get("dst"), p.get("rel"))] = p.get("정의문")
    lines = [{"src": x["src"], "rel": x["rel"], "dst": x["dst"], "kind": x["kind"], "cross": bool(x.get("cross")), "n": x.get("edges"),
              "what": defs.get((x["src"], x["dst"], x["rel"])) or defs.get((x["dst"], x["src"], x["rel"]))} for x in model["ontology"]["lines"]]
    return {"svg": OM.svg(model), "lines": lines, "layers": OM.layer_colors(model), "kinds": OM.COLORS,
            "homes": {c: (v or {}).get("home") for c, v in model["categories"].items()}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n" + json.dumps(everything(), ensure_ascii=False, default=str))
