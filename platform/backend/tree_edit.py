# -*- coding: utf-8 -*-
"""공정 골격을 나무로 고친다 — 이름, 다른 표기, 순서, 더하기, 빼기, 옮기기.

골격 파일의 꼴은 엔진 `core/state/skeleton.py`가 정본이다: `{"이름": [하위]}`, `"이름"`, `{"@unordered": 항목}`(순서에 안 낌),
배열 첫 자리의 `"@noflow"`(그 아래 전체가 순서 없음). 별칭의 열쇠는 1·2단이면 이름, 3단부터는 `부모::이름`이고, 이름이 하나뿐이면 이름만 써도 된다.
별칭은 나무에 붙여 들고 있다가 다시 적는다. 그래서 이름을 바꾸거나 옮겨도 별칭이 따라간다.
"""
from __future__ import annotations

import json

SEP, UN, NOFLOW = "::", "@unordered", "@noflow"


class BadTree(ValueError):
    """나무로 읽을 수 없거나 할 수 없는 고침. 글은 화면에 그대로 보인다."""


def _item(x):
    if isinstance(x, str) and not x.startswith("@"):
        return {"name": x, "un": False, "noflow": False, "kids": [], "aliases": [], "key": None}
    if isinstance(x, dict) and len(x) == 1:
        (k, v), = x.items()
        if k == UN:
            return {**_item(v), "un": True}
        if isinstance(v, list) and not k.startswith("@"):
            return {**_item(k), **_level(v)}
    raise BadTree("골격의 구조가 맞지 않아 나무로 고칠 수 없습니다. 「파일 내용」에서 먼저 고쳐 주세요.")


def _level(xs):
    if not isinstance(xs, list):
        raise BadTree("골격의 구조가 맞지 않아 나무로 고칠 수 없습니다. 「파일 내용」에서 먼저 고쳐 주세요.")
    nf = bool(xs) and xs[0] == NOFLOW
    return {"noflow": nf, "kids": [_item(x) for x in xs[1 if nf else 0:]]}


def _walk(node, canon=None, depth=0, path=()):
    """`(마디, 엔진이 쓰는 이름, 자리)` 위에서 아래로."""
    for i, n in enumerate(node["kids"]):
        c = n["name"] if depth < 2 else f"{canon}{SEP}{n['name']}"
        yield n, c, (*path, i)
        yield from _walk(n, c, depth + 1, (*path, i))


def load(seed):
    """골격 → `(뿌리, 나무에 없는 별칭 열쇠)`"""
    root = {"name": None, **_level((seed or {}).get("TREE"))}
    rows = list(_walk(root))
    canon = {c: n for n, c, _p in rows}
    short = {}
    for n, _c, _p in rows:
        short.setdefault(n["name"], []).append(n)
    stray = {}
    for k, v in ((seed or {}).get("ALIASES") or {}).items():
        n = canon.get(k) or (short[k][0] if len(short.get(k, [])) == 1 else None)
        if n is None or n["key"] is not None or not isinstance(v, list):
            stray[k] = v
        else:
            n["aliases"], n["key"] = list(v), k
    return root, stray


def _emit(node):
    out = [NOFLOW] if node["noflow"] else []
    for n in node["kids"]:
        x = {n["name"]: _emit(n)} if n["kids"] or n["noflow"] else n["name"]
        out.append({UN: x} if n["un"] else x)
    return out


def dump(seed, root, stray):
    """뿌리 → 골격 글. 별칭의 차례는 원래 파일을 따르고 새것은 뒤에 붙는다."""
    rows = list(_walk(root))
    count = {}
    for n, _c, _p in rows:
        count[n["name"]] = count.get(n["name"], 0) + 1
    canon_all = {c for _n, c, _p in rows}
    by_old, new = {}, []
    for n, c, _p in rows:
        if not n["aliases"]:
            continue
        bare = n["key"] is not None and SEP not in n["key"] and count[n["name"]] == 1
        k = n["name"] if bare and (c == n["name"] or n["name"] not in canon_all) else c
        if n["key"] is not None:
            by_old[n["key"]] = (k, n["aliases"])
        else:
            new.append((k, n["aliases"]))
    al = {}
    for k in (seed.get("ALIASES") or {}):
        if k in by_old:
            al[by_old[k][0]] = by_old[k][1]
        elif k in stray:
            al[k] = stray[k]
    al.update(new)
    return json.dumps({**seed, "TREE": _emit(root), "ALIASES": al}, ensure_ascii=False, indent=2) + "\n"


def view(seed):
    """화면 나무 `[{path, name, un, noflow, aliases, kids}]` — 못 읽으면 None."""
    try:
        root, _s = load(seed)
    except BadTree:
        return None

    def go(node, path):
        return [{"path": ".".join(map(str, (*path, i))), "name": n["name"], "un": n["un"], "noflow": n["noflow"], "aliases": n["aliases"],
                 "kids": go(n, (*path, i))} for i, n in enumerate(node["kids"])]
    return {"noflow": root["noflow"], "kids": go(root, ())}


def _name(x):
    x = str(x or "").strip()
    if not x:
        raise BadTree("이름을 적어 주세요.")
    if x.startswith("@") or SEP in x or "\n" in x:
        raise BadTree("이름은 @로 시작하거나 ::를 넣을 수 없습니다.")
    return x


def edit(seed, op):
    """고침 하나 → 새 글. `op = {do, path, ...}` · do: set(name, aliases, un, noflow) · add(name) · del · move(by) · into(to)"""
    root, stray = load(seed)

    def at(path):
        n = root
        for i in ([int(x) for x in str(path).split(".")] if str(path or "") else []):
            if not 0 <= i < len(n["kids"]):
                raise BadTree("그 공정을 찾지 못했습니다. 화면을 새로 고쳐 주세요.")
            n = n["kids"][i]
        return n

    def spot(path):
        head, _, last = str(path).rpartition(".")
        at(path)
        return at(head)["kids"], int(last)

    def fresh(kids, name, me=None):
        if any(k["name"] == name and k is not me for k in kids):
            raise BadTree(f"같은 자리에 '{name}'이(가) 이미 있습니다.")
    do, path = op.get("do"), op.get("path") or ""
    if do == "add":
        n = at(path)
        name = _name(op.get("name"))
        fresh(n["kids"], name)
        n["kids"].append(_item(name))
    elif not path:
        raise BadTree("고칠 공정을 골라 주세요.")
    elif do == "set":
        n, (kids, _i) = at(path), spot(path)
        name = _name(op.get("name", n["name"]))
        fresh(kids, name, n)
        n["name"] = name
        if "aliases" in op:
            n["aliases"] = list(dict.fromkeys(a for a in (str(x).strip() for x in op["aliases"]) if a and a != name))
        n["un"], n["noflow"] = bool(op.get("un", n["un"])), bool(op.get("noflow", n["noflow"])) and bool(n["kids"])
    elif do == "del":
        kids, i = spot(path)
        kids.pop(i)
    elif do == "move":
        kids, i = spot(path)
        j = i + (1 if int(op.get("by", 1)) > 0 else -1)
        if not 0 <= j < len(kids):
            raise BadTree("더 옮길 곳이 없습니다.")
        kids[i], kids[j] = kids[j], kids[i]
    elif do == "into":
        to = str(op.get("to") or "")
        if to == path or to.startswith(path + "."):
            raise BadTree("자기 아래로는 옮길 수 없습니다.")
        dst, (kids, i) = at(to), spot(path)
        if dst["kids"] is kids:
            raise BadTree("이미 그 아래에 있습니다.")
        fresh(dst["kids"], kids[i]["name"])
        dst["kids"].append(kids.pop(i))
    else:
        raise BadTree("할 수 없는 고침입니다.")
    return dump(seed, root, stray)
