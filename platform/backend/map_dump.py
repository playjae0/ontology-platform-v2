# -*- coding: utf-8 -*-
"""온톨로지 맵의 재료 — 서비스 서버가 자식 프로세스로 부른다(읽기만, LLM 0). 상태 폴더는 환경 변수 ONTO_HOME이 정한다.

    python platform/backend/map_dump.py all                  관계 지도(`cli.ontology_map`의 SVG)와 전체 그래프(`cli.viewer.data`)
    python platform/backend/map_dump.py node|neighbors <id>  노드 하나의 근거, 이웃
    python platform/backend/map_dump.py doc <문서>            문서 하나

마지막 줄에 JSON 하나를 낸다. 그리기는 엔진의 것을 그대로 쓴다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def everything():
    from cli import config_map as M, ontology_map as OM
    from cli.viewer import data as D
    model = M.build()
    defs = {(p["lower"], p["upper"], p["rel"]): p.get("정의문") for p in model["pair_defs"]}
    for f in M.read()[1].values():
        for p in f.get("relation_patterns") or []:
            defs[(p.get("src"), p.get("dst"), p.get("rel"))] = p.get("정의문")
    lines = [{"src": x["src"], "rel": x["rel"], "dst": x["dst"], "kind": x["kind"], "cross": bool(x.get("cross")), "n": x.get("edges"),
              "what": defs.get((x["src"], x["dst"], x["rel"])) or defs.get((x["dst"], x["src"], x["rel"]))} for x in model["ontology"]["lines"]]
    return {"svg": OM.svg(model), "lines": lines, "layers": OM.layer_colors(model), "kinds": OM.COLORS,
            "graph": D.graph(), "health": D.health()}


def main(a):
    sys.stdout.reconfigure(encoding="utf-8")
    if a[0] == "all":
        out = everything()
    else:
        from cli.viewer import data as D
        out = {"node": D.node, "neighbors": D.neighbors, "doc": D.doc}[a[0]](a[1])
    print("\n" + json.dumps(out, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
