# -*- coding: utf-8 -*-
"""스키마 화면의 재료 — 문서 종류마다 역할, 역할을 적은 열의 이름(양식마다), 넣은 문서. 읽기만 한다. 고치는 곳은 양식 등록 화면이다.

확정한 때 남긴 사본(`register/forms/`)과 문서 인입이 읽어 둔 것(`ingest/`)을 모은다. 엔진을 부르지 않으므로 바로 뜬다.
"""
from __future__ import annotations

from project import Refused

GROUP = {"coord": 0, "kind": 1, "point": 1, "value": 2, "text": 3, "meta": 4}          # 표의 차례: 공정, 이름, 값, 글, 문서 정보


def view(P, reg, ing):
    base = reg.view()
    cats = {k: w for lay in base["layers"] for k, w in lay["defs"].items()}
    out = {}
    for x in base["forms"]:
        t = out.setdefault(x["of"] or x["dt"], {"dt": x["of"] or x["dt"], "kind": x["kind"], "layer": x["layer"], "forms": [], "roles": [], "docs": [], "why": None})
        f = {"dt": x["dt"], "variant": bool(x["of"]), "sample": x["sample"], "at": x["at"], "here": x["here"], "edited": x["here"] and not x["now"], "cols": None}
        t["forms"].append(f)
        try:
            k = reg.form(x["dt"])
        except Refused as e:                                                    # 확정한 때의 사본이 없는 양식
            f["why"] = str(e)
            continue
        f.update(sheet=k["setup"]["sheet"], rows=k["rows"], cols=[{**c, "ex": [1]} for c in k["cols"]], edges=k["edges"], choose={"cats": cats, "rels": [], "process": k["result"]["process"]}, unread=sum(not c["ms"] for c in k["cols"]))
    for t in out.values():
        for i, f in enumerate(t["forms"]):
            for c in f["cols"] or []:
                for m in c["ms"]:
                    r = next((r for r in t["roles"] if r["field"] == m["field"]), None)
                    if not r:
                        r = {"field": m["field"], "as": m["as"], "name": m["name"], "must": m.get("optional") is False, "at": {}}
                        t["roles"].append(r)
                    r["at"].setdefault(str(i), []).append({"col": c["col"], "head": c["head"]})
        t["roles"].sort(key=lambda r: GROUP.get(r["as"], 9))
    for name in ing.docs():
        d = ing.load(name)
        r, p = d.get("read") or {}, d.get("put")
        t = out.get((r.get("form") or {}).get("dt"))
        if t:
            t["docs"].append({"name": name, "form": (r.get("layout") or {}).get("sample"), "put": p and {"at": p["at"], "in": len(p["result"]["in"]), "rows": p["result"]["rows"]}, "later": len(r.get("later") or [])})
    return {"ready": base["applied"], "types": list(out.values())}
