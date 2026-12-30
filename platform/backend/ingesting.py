# -*- coding: utf-8 -*-
"""문서 인입 — 문서 목록, 사람이 정한 것, 넣기와 되돌리기. 읽기와 넣기는 일꾼(`ingest_work.py`)에 시킨다.

원본은 `<프로젝트>/state/raw/`에 두고, 정한 것은 `<프로젝트>/ingest/<문서>.json` 하나에 둔다.
정한 이름은 「넣기」를 누를 때만 엔진에 적는다. 그래서 그 전에는 마음대로 바꿀 수 있다.
넣기 전에 상태를 `history/`에 복사해 두고, 실패하면 그대로 되돌린다. 마지막에 넣은 것은 그 뒤에 바뀐 것이 없으면 사람이 되돌릴 수 있다.
넣은 뒤 「확실하지 않은 값」을 정하는 것(`decide`)도 같다: 마지막 하나를 되돌릴 수 있고, 넣은 것을 되돌리면 그 뒤에 정한 것도 함께 되돌아간다.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import llm
import prose
from project import SAMPLE, Refused, _read

WORK = Path(__file__).with_name("ingest_work.py")
KEEPS = ("layers", "data", "registry")                    # 넣을 때 바뀌는 상태
DO = {"name": ("same", "new", "out"), "pair": ("same", "new", "keep", "out"), "out": ("same", "new", "out")}      # out: 앞에서 제외한 이름


def _o(**p):
    return {"type": "object", "additionalProperties": False, "required": list(p), "properties": p}


_S = {"type": "string"}
TALK_SCHEMA = _o(answer=_S, picks={"type": "array", "items": _o(no={"type": "integer"}, do={"type": "string", "enum": ["same", "new", "keep", "out", "clear"]}, to=_S, why=_S)})


class Ingest:
    def __init__(self, project):
        self.P, self.dir, self.raw = project, project.root / "ingest", project.state / "raw"
        self.lock, self.by = threading.Lock(), WORK.stat().st_mtime_ns      # by: 읽는 코드가 바뀌면 전에 읽어 둔 것을 쓰지 않는다
        self.seen, self.tree = {}, self.dir / "folders.json"               # seen: 목록의 한 줄(문서 → 파일 시각, 줄), tree: 폴더의 이름과 문서의 자리
        self.prose = prose.Prose(self)
        self.pics = threading.Lock()                                       # 그림을 꺼내는 일은 한 번에 하나
        self.last, self.step = self.dir / "last.json", self.dir / "step.json"      # 마지막에 넣은 것, 그 뒤에 마지막으로 정한 것

    # ------------------------------------------------------------ 저장
    def docs(self):
        return [p.name for p in sorted(self.raw.iterdir()) if SAMPLE.match(p.name)] if self.raw.is_dir() else []

    def _file(self, name):
        if name not in self.docs():
            raise Refused("없는 문서입니다.")
        return self.dir / f"{name}.json"

    def load(self, name):
        return _read(self._file(name)) or {"rev": 0, "picks": {}, "chat": []}

    def save(self, name, d):
        self.dir.mkdir(exist_ok=True)
        d["rev"] += 1
        f = self._file(name)
        t = f.with_suffix(".tmp")
        t.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        t.replace(f)

    # ------------------------------------------------------------ 폴더
    def folders(self):
        """`{"names": [폴더], "at": {문서: 폴더}}` — 폴더는 「위/아래」 꼴의 경로다. 목록에서만 나눈다. 원본의 자리와 넣는 방법은 바뀌지 않는다."""
        return _read(self.tree) or {"names": [], "at": {}}

    def _folders(self, d):
        d["names"].sort(key=lambda n: n.casefold().split("/"))
        self.dir.mkdir(exist_ok=True)
        t = self.tree.with_suffix(".tmp")
        t.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        t.replace(self.tree)

    def folder(self, do, of=None, to=None, docs=()):
        """새 폴더(new, `of` 아래에 `to`), 이름 바꾸기(name), 폴더 옮기기(nest, `to` 아래로), 지우기(drop, 문서는 바로 위로 간다), 문서 옮기기(move). 빈 경로는 맨 위다."""
        with self.lock:
            d, of, to = self.folders(), str(of or ""), " ".join(str(to or "").split())
            names, up = d["names"], of.rpartition("/")[0]
            if do in ("name", "nest", "drop") and of not in names or do == "new" and of and of not in names or do in ("nest", "move") and to and to not in names:
                raise Refused("없는 폴더입니다.")
            if do in ("new", "name") and (not to or len(to) > 40 or "/" in to):
                raise Refused("폴더 이름은 1자에서 40자까지이고 「/」는 쓸 수 없습니다.")
            if do == "nest" and f"{to}/".startswith(f"{of}/"):
                raise Refused("폴더를 자기 안으로 옮길 수 없습니다.")
            if do == "move":
                have = set(self.docs())
                if any(n not in have for n in docs):
                    raise Refused("없는 문서입니다.")
                d["at"] = {k: v for k, v in d["at"].items() if k not in docs} | ({n: to for n in docs} if to else {})
            elif do == "drop":
                d["names"] = [n for n in names if not f"{n}/".startswith(f"{of}/")]
                d["at"] = {k: up if f"{v}/".startswith(f"{of}/") else v for k, v in d["at"].items()}
            elif do in ("new", "name", "nest"):
                new = "/".join(x for x in ((of, to) if do == "new" else (up, to) if do == "name" else (to, of.rpartition("/")[2])) if x)
                if any(n.casefold() == new.casefold() and (do == "new" or n != of) for n in names):
                    raise Refused(f"같은 자리에 「{new.rpartition('/')[2]}」 폴더가 이미 있습니다.")
                if do == "new":
                    names.append(new)
                else:                                                      # 아래에 딸린 것도 함께 옮긴다
                    turn = lambda n: new + n[len(of):] if f"{n}/".startswith(f"{of}/") else n      # noqa: E731
                    d["names"], d["at"] = [turn(n) for n in names], {k: turn(v) for k, v in d["at"].items()}
            else:
                raise Refused("할 수 없는 일입니다.")
            d["at"] = {k: v for k, v in d["at"].items() if v}
            self._folders(d)

    def add(self, name, raw=None, folder=None):
        """문서를 올린다. `raw`가 없으면 양식 등록에 쓴 표본을 가져온다. 원본은 덮어쓰지 않는다."""
        if raw is None:
            if name not in self.P.samples():
                raise Refused("없는 표본입니다.")
            raw = (self.P.root / "samples" / name).read_bytes()
        name = self.P.check_book(name, raw)
        self.raw.mkdir(parents=True, exist_ok=True)
        f = self.raw / name
        if any(Path(x).stem == Path(name).stem and x != name for x in self.docs()) or (f.is_file() and f.read_bytes() != raw):
            raise Refused(f"내용이 다른 「{f.stem}」 문서가 이미 있습니다. 다른 문서면 파일 이름을 바꿔서 올려 주세요. 잘못 올린 것이면 먼저 그 문서를 빼 주세요.")
        if not f.is_file():
            f.write_bytes(raw)
            if folder in self.folders()["names"]:
                self.folder("move", to=folder, docs=[name])
        return {"name": name}

    def drop(self, name):
        if self.load(name).get("put"):
            raise Refused("이미 그래프에 넣은 문서라 목록에서 뺄 수 없습니다.")
        self._file(name).unlink(missing_ok=True)
        (self.raw / name).unlink()
        d = self.folders()
        if d["at"].pop(name, None):
            self._folders(d)

    # ------------------------------------------------------------ 일꾼
    def work(self, act, name, timeout=600, tool=WORK, log="ingest.jsonl", **kw):
        P = self.P
        (P.root / "log").mkdir(exist_ok=True)
        job = {"act": act, "file": str(self.raw / name), "log": str(P.root / "log" / log), **kw}
        try:
            r = subprocess.run([sys.executable, str(tool)], input=json.dumps(job, ensure_ascii=False), cwd=str(WORK.parents[2]), env=P.env_of(P.state),
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            raise Refused("시간이 너무 오래 걸려 멈췄습니다.") from None
        if r.returncode:
            print(r.stderr[-3000:], file=sys.stderr)
            raise Refused(("LLM이 답하지 않아 멈췄습니다. 잠시 뒤 다시 눌러 주세요." if llm.ready(self.P.live) else "LLM이 필요한 일인데 연결되지 않았습니다.") if "gateway" in r.stderr.lower() else "처리하지 못했습니다. 서버 창의 오류를 담당 개발자에게 전하세요.")
        out = json.loads(r.stdout.strip().splitlines()[-1])
        if not out.pop("ok"):
            raise Refused(out["why"])
        return out

    def _print(self):
        """상태의 지문 — 골격, 등록한 양식, 그래프가 바뀌면 달라진다."""
        fs = [f for d in KEEPS for f in (self.P.state / d).rglob("*.json")]
        return hashlib.sha1(json.dumps(sorted((str(f.relative_to(self.P.state)), f.stat().st_size, f.stat().st_mtime_ns) for f in fs)).encode()).hexdigest()[:16]

    def _fresh(self, name, d):
        """읽은 것이 지금 골격과 양식으로 읽은 것이 아니면 다시 읽는다."""
        key = self._print()
        r = d.get("read") or {}
        if r.get("at") != key or r.get("by") != self.by:
            kw = {"coord": d["coord"]} if "coord" in d else {}
            d["read"] = {**self.work("read", name, **kw), "at": key, "by": self.by}
            keys = {x["key"] for x in d["read"].get("names") or []}
            d["picks"] = {k: v for k, v in d["picks"].items() if k in keys or v.get("put")}
            self.save(name, d)
        return d

    # ------------------------------------------------------------ 화면
    def line(self, name):
        """목록의 한 줄. 문서가 많아도 바뀐 것만 다시 연다."""
        f = self.dir / f"{name}.json"
        at = (f.stat().st_mtime_ns if f.is_file() else 0, (self.raw / name).stat().st_mtime)
        if self.seen.get(name, (None,))[0] != at:
            d = self.load(name)
            x, r = d.get("put"), d.get("read")
            self.seen[name] = at, {"name": name, "up": time.strftime("%Y-%m-%d", time.localtime(at[1])), "form": ((r or {}).get("form") or {}).get("dt"), "need": bool(r) and not r.get("form") and not d.get("prose"), "prose": prose.line(d),
                                   "later": len((r or {}).get("later") or []) if x else 0, "put": x and {"at": x["at"], "in": len(x["result"]["in"]), "rows": x["result"]["rows"]}}
        return self.seen[name][1]

    def view(self, name=None):
        P = self.P
        types = _read(P.state / "registry" / "doc_types.json") or {}
        F = self.folders()
        rows = [{**self.line(n), "at": F["at"].get(n, "")} for n in self.docs()]
        out = {"ready": bool(P.applied()), "forms": sorted(types), "docs": rows, "folders": F["names"], "samples": [s for s in P.samples() if s not in self.docs()],
               "llm": llm.ready(P.live), "name": None, "chat": [], "picks": {}, "names": []}
        d = self.load(name) if name and out["ready"] else None
        if d and d.get("prose"):                                          # 산문은 양식도 골격도 보지 않으므로 다시 읽지 않는다
            out.update(name=name, chat=d["chat"], prose={**prose.view(d), "layers": P.kinds()}, guide=prose.guide(d["prose"]))
            return out
        if d is not None:
            with self.lock:
                d = self._fresh(name, self.load(name))
            r, last, step, now = d["read"], _read(self.last), _read(self.step), self._print()
            out.update({"name": name, **{k: r.get(k) for k in ("form", "no", "coord", "suggest", "names", "rows", "tree", "layout", "later")}, "picks": d["picks"], "chat": d["chat"], "put": d.get("put"),
                        "undo": bool(last and last["name"] == name and last["print"] == now), "back": step["what"] if step and step["name"] == name and step["print"] == now else None})
            out["count"] = count(out) if r.get("form") else None
        out["guide"] = guide(out)
        return out

    def grid(self, name):
        self._file(name)
        g = self.P._grid(self.raw / name)
        if not g:
            raise Refused("문서를 읽지 못했습니다.")
        return {"sheets": g["sheets"]}

    def image(self, name, ref):
        """문서 속 그림 하나 `(바이트, 확장자)`. 처음 볼 때 한 번 꺼내 두고, 문서가 바뀌면 새로 꺼낸다."""
        self._file(name)
        raw = self.raw / name
        at = self.P.root / "pictures" / hashlib.sha256(raw.read_bytes()).hexdigest()[:16]
        with self.pics:
            if not (at / "names.json").is_file():
                g = self.P._grid(raw, at)
                if not g:
                    raise Refused("문서를 읽지 못했습니다.")
                (at / "names.json").write_text(json.dumps(g.get("images") or {}), encoding="utf-8")
        f = json.loads((at / "names.json").read_text(encoding="utf-8")).get(ref)
        if not f or not (at / f).is_file():
            raise Refused("없는 그림입니다.")
        return (at / f).read_bytes(), (at / f).suffix

    def coord(self, name, coord):
        """이 문서가 어느 공정의 것인가. 바뀌면 다시 읽는다."""
        with self.lock:
            d = self.load(name)
            if coord and coord not in {x["id"] for x in d["read"]["tree"]}:
                raise Refused("골격에 없는 공정입니다.")
            d["coord"] = coord or None
            d["read"] = None
            self.save(name, d)

    def _pick(self, d, x, do, to, why=""):
        """이름 하나에 대한 결정을 확인하고 적는다."""
        tree = {t["id"]: t for t in d["read"]["tree"]}
        if do not in DO.get(x["kind"], ()):
            raise Refused(f"「{x['surface']}」에는 할 수 없는 일입니다.")
        if do == "same" and to not in tree or do == "new" and to and to not in tree:
            raise Refused(f"「{x['surface']}」: 골격에서 공정을 골라 주세요.")
        if do == "new":
            up = to or x["up"]
            deep = max(t["depth"] for t in tree.values())
            if up and tree[up]["depth"] >= deep:
                raise Refused(f"「{tree[up]['path']}」 아래에는 공정을 더 만들 수 없습니다. 골격의 가장 아래 단계입니다. 위 공정을 골라 주세요.")
        d["picks"][x["key"]] = {"do": do, "to": to or None, "why": str(why or "")[:200], "surface": x["surface"], "up": x["up"], "kind": x["kind"], "ref": x.get("ref"), "pair": x.get("pair")}

    def pick(self, name, keys, do, to=None, why=""):
        """고른 이름(여럿도 된다)을 정한다. `do`가 비면 정한 것을 거둔다(보류)."""
        with self.lock:
            d = self.load(name)
            by = {x["key"]: x for x in d["read"]["names"]}
            for k in keys:
                if k not in by:
                    raise Refused("그사이 내용이 바뀌었습니다. 다시 골라 주세요.")
                if do:
                    self._pick(d, by[k], do, to, why)
                else:
                    d["picks"].pop(k, None)
            self.save(name, d)

    # ------------------------------------------------------------ 넣기
    def put(self, name):
        """정한 이름을 적고 문서를 넣는다. 정하지 않은 이름의 행은 보류로 남는다."""
        P = self.P
        with P.lock, self.lock:
            d = self.load(name)
            if not (d.get("read") or {}).get("form"):
                raise Refused("이 문서에 맞는 양식이 없습니다. 먼저 양식을 등록해 주세요.")
            if d["read"]["at"] != self._print():
                raise Refused("읽은 뒤에 골격이나 양식이 바뀌었습니다. 다시 읽었으니 확인하고 다시 눌러 주세요.")
            keys = {x["key"] for x in d["read"]["names"]}
            todo = {k: v for k, v in d["picks"].items() if k in keys and not v.get("put")}
            self._forget("-ingest", self.last)                             # 앞 문서의 것은 이제 되돌릴 수 없다
            self._forget("-step", self.step)
            bak = P.backup("-ingest", KEEPS)
            try:
                out = self.work("put", name, coord=d["read"]["coord"], picks=list(todo.values()))
                P.learn(out["learned"])
            except BaseException:
                P.restore(bak)
                raise
            finally:
                P.unmark()
            was = {k: d.get(k) for k in ("put", "picks")}
            d["picks"] = {k: {**v, "put": True} if k in todo else v for k, v in d["picks"].items()}      # `was`가 가리키는 것은 고치지 않는다
            d["put"] = {"at": time.strftime("%m-%d %H:%M"), "result": out["result"], "coord": d["read"]["coord"]}
            self.save(name, d)
            self.last.write_text(json.dumps({"name": name, "bak": bak.name, "print": self._print(), "learned": out["learned"], "was": was}, ensure_ascii=False), encoding="utf-8")

    def undo(self, name):
        """마지막에 넣은 것을 되돌린다. 정한 이름은 다시 바꿀 수 있는 상태로 남는다."""
        P = self.P
        with P.lock, self.lock:
            last = _read(self.last)
            if not last or last["name"] != name or not (P.root / "history" / last["bak"]).is_dir():
                raise Refused("되돌릴 것이 없습니다.")
            if last["print"] != self._print():
                raise Refused("넣은 뒤에 골격이나 양식, 다른 문서가 바뀌어 되돌릴 수 없습니다.")
            P.restore(P.root / "history" / last["bak"])
            P.learn(last["learned"], back=True)
            d = self.load(name)
            d.update(put=last["was"]["put"], picks=last["was"]["picks"], read=None)
            self.save(name, d)
            self.last.unlink()
            self._forget("-step", self.step)

    def _forget(self, tail, note):
        """되돌리는 데 쓰던 사본과 그 쪽지를 지운다."""
        for old in (self.P.root / "history").glob("*" + tail):
            shutil.rmtree(old, ignore_errors=True)
        note.unlink(missing_ok=True)

    def _follow(self, name, was):
        """이 문서를 넣은 뒤 정한 것 때문에 상태가 바뀌었다 — 넣은 것은 여전히 되돌릴 수 있다."""
        last = _read(self.last)
        if last and last["name"] == name and last["print"] == was:
            self.last.write_text(json.dumps({**last, "print": self._print()}, ensure_ascii=False), encoding="utf-8")

    def decide(self, name, node, to=None):
        """넣은 뒤 「확실하지 않은 값」 하나: `to`와 합치거나(같은 것), 따로 둔다(다른 것)."""
        P = self.P
        with P.lock, self.lock:
            d, was = self.load(name), self._print()
            r = d.get("read") or {}
            x = next((x for x in r.get("later") or [] if x.get("id") == node and x["kind"] == "uncertain_match"), None)
            if not x or r["at"] != was:
                raise Refused("그사이 내용이 바뀌었습니다. 다시 골라 주세요.")
            self._forget("-step", self.step)
            bak = P.backup("-step", KEEPS)
            try:
                self.work("decide", name, id=node, to=to or None, doc_id=r["doc_id"])
            except BaseException:
                P.restore(bak)
                raise
            finally:
                P.unmark()
            self._follow(name, was)
            near = next((y["name"] for y in x["near"] if y["id"] == to), None)
            what = f"「{x['name']}」을 「{near}」과 합침" if near else f"「{x['name']}」을 다른 것으로 둠"
            self.step.write_text(json.dumps({"name": name, "bak": bak.name, "print": self._print(), "what": what}, ensure_ascii=False), encoding="utf-8")

    def back(self, name):
        """마지막에 정한 「확실하지 않은 값」 하나를 되돌린다."""
        P = self.P
        with P.lock, self.lock:
            step, was = _read(self.step), self._print()
            if not step or step["name"] != name or step["print"] != was or not (P.root / "history" / step["bak"]).is_dir():
                raise Refused("그 뒤에 바뀐 것이 있어 되돌릴 수 없습니다.")
            P.restore(P.root / "history" / step["bak"])
            self._follow(name, was)
            self._forget("-step", self.step)

    # ------------------------------------------------------------ 대화
    def ask(self, name, text, key=None):
        """코파일럿에 한 말 → 답과 정할 안. 안은 사람이 눌러야 정해진다. 골격에 없는 이름을 댄 안은 버린다."""
        P, text = self.P, str(text or "").strip()
        if not llm.ready(P.live):
            raise Refused("LLM이 연결되어 있지 않습니다. 이름마다 직접 고를 수 있습니다.")
        if not text:
            raise Refused("할 말을 적어 주세요.")
        d = self.load(name)
        r, rev = d["read"], d["rev"]
        if not r.get("form"):
            raise Refused("먼저 이 문서의 양식을 등록해 주세요.")
        ask = [x for x in r["names"] if x["kind"] in DO]
        now = [{"번호": i, "이름": x["surface"], "행 수": len(x["rows"]), "들어온 자리": x["up"], "문서의 상위 공정": x["groups"], **({"골격에서의 자리": x["real"]} if x["kind"] == "pair" else {}),
                "정한 것": (lambda p: p and {"do": p["do"], "to": p["to"]})(d["picks"].get(x["key"])), "가리킴": x["key"] == key} for i, x in enumerate(ask, 1)]
        tree = [{"번호": i, "이름": t["path"], **({"다른 표기": t["aliases"]} if t["aliases"] else {})} for i, t in enumerate(r["tree"], 1)]
        past = [{"role": "user" if m["who"] == "me" else "assistant", "content": m["text"]} for m in d["chat"]][-P.settings()["chat_turns"]:]
        (P.root / "log").mkdir(exist_ok=True)
        msgs = [{"role": "system", "content": llm.text("screen_match")}, *past,
                {"role": "user", "content": json.dumps({"요청": text, "문서": name, "문서의 공정": r["coord"], "이름들": now, "골격": tree}, ensure_ascii=False)}]
        try:
            a = llm.ask(P.env_of(P.state), msgs, TALK_SCHEMA, "copilot", P.root / "log" / "ingest.jsonl")
            m = {"who": "ai", "text": a["answer"]}
        except llm.NoAnswer:
            a, m = {"picks": []}, {"who": "ai", "text": "LLM이 답하지 않았습니다. 잠시 뒤 다시 해 보세요.", "bad": True}
        with self.lock:
            d = self.load(name)
            if d["rev"] != rev:
                raise Refused("그사이 내용이 바뀌었습니다. 다시 말해 주세요.")
            edit = {}
            for p in a["picks"]:
                x = ask[p["no"] - 1] if 0 < p["no"] <= len(ask) else None
                n = str(p["to"]).strip()
                to = r["tree"][int(n) - 1]["id"] if n.isdigit() and 0 < int(n) <= len(tree) else None
                if not x or n and to is None:
                    continue
                if p["do"] == "clear":
                    edit[x["key"]] = {"do": None}
                    continue
                try:
                    self._pick({**d, "picks": {}}, x, p["do"], to)
                except Refused:
                    continue
                edit[x["key"]] = {"do": p["do"], "to": to, "why": str(p["why"])[:200]}
            for x in d["chat"]:                                   # 앞에서 낸 안은 새 말을 하면 닫는다
                if (x.get("edit") or {}).get("state") == "open":
                    x["edit"]["state"] = "no"
            if edit:
                m["edit"] = {"picks": edit, "state": "open"}
            d["chat"] = [*d["chat"], {"who": "me", "text": text}, m][-100:]
            self.save(name, d)

    def answer(self, name, yes, key=None):
        """코파일럿의 안을 받거나(전부 또는 하나만) 그만둔다."""
        with self.lock:
            d = self.load(name)
            m = next((x for x in reversed(d["chat"]) if (x.get("edit") or {}).get("state") == "open"), None)
            if not m:
                raise Refused("받을 안이 없습니다.")
            by, picks = {x["key"]: x for x in d["read"]["names"]}, m["edit"]["picks"]
            for k in ([key] if key else list(picks)) if yes else []:
                p = picks.pop(k, None)
                if p and k in by:
                    if p["do"]:
                        self._pick(d, by[k], p["do"], p["to"])
                    else:
                        d["picks"].pop(k, None)
            if not yes or not picks:
                m["edit"] = {"state": "done" if yes else "no"}
            self.save(name, d)

    def clear(self, name):
        with self.lock:
            d = self.load(name)
            d["chat"] = []
            self.save(name, d)


def count(v):
    """지금 정한 대로 넣으면 몇 행이 들어가고 몇 행이 남는가."""
    out = {"rows": len(v["rows"]), "in": 0, "hold": 0, "out": 0, "names": 0, "empty": sum(r["empty"] for r in v["rows"])}
    kind = {x["key"]: x["kind"] for x in v["names"]}
    for r in v["rows"]:
        if r["empty"] or r["bare"]:                                        # 공정 칸이 빈 행은 문서의 공정을 정해야 들어간다
            out["hold"] += 1
            continue
        do = (v["picks"].get(r["key"]) or {}).get("do")
        out["in" if not r["key"] or do in ("same", "new", "keep") else "out" if do == "out" or kind[r["key"]] == "out" else "hold"] += 1
    out["names"] = sum(1 for x in v["names"] if x["kind"] in ("name", "pair") and x["key"] not in v["picks"])
    out["todo"] = sum(1 for x in v["names"] if x["key"] in v["picks"] and not v["picks"][x["key"]].get("put")) + bool(v["put"] and v["put"]["coord"] != v["coord"])
    return out


EMPTY = "공정 칸이 빈 행이 {}개 있습니다. 위의 「이 문서의 공정」을 정하면 그 공정의 것으로 들어갑니다. 정하면 다른 행의 이름도 그 공정 아래에서만 찾습니다."


def guide(v):
    """코파일럿의 안내 — 지금 무엇을 하면 되나."""
    if not v["ready"]:
        return {"now": "준비가 끝나지 않았습니다.", "todo": "준비 화면에서 정보층과 골격을 먼저 적용해 주세요."}
    if not v["name"]:
        return {"now": "넣을 문서를 올려 주세요.", "todo": "표는 양식마다 처음 한 번 등록합니다. 등록한 양식과 맞으면 바로 읽습니다."}
    if v["no"]:
        return {"now": v["no"]["why"], "todo": "가까운 양식이 있으면 그 양식의 변형으로 맞추고, 처음 보는 모양이면 새 양식으로 등록하세요. 등록하면 이 문서로 돌아옵니다." if v["no"].get("near") else "원문을 확인하고 필요하면 새 양식으로 등록하세요."}
    c, p = v["count"], v["put"]
    if p and not c["todo"]:
        n, ask = len(p["result"]["in"]), sum(x["kind"] == "uncertain_match" for x in v["later"])
        if ask and not c["names"]:
            return {"now": f"{p['result']['rows']}행 가운데 {n}행을 넣었습니다. 같은 것인지 확실하지 않은 이름이 {ask}개 있습니다.", "todo": "「확인할 것」에서 이미 있는 것과 견주어 같은지 다른지 정해 주세요. 정하지 않으면 따로 있는 채로 남습니다."}
        return {"now": f"{p['result']['rows']}행 가운데 {n}행을 넣었습니다." + (f" {len(p['result']['left'])}행은 들어가지 않았습니다." if p["result"]["left"] else ""),
                "todo": "남은 이름을 정하고 「다시 넣기」를 누르면 그 행도 들어갑니다." if c["names"] else EMPTY.format(c["empty"]) if c["empty"] else "더 정할 이름이 없습니다."}
    if c["names"]:
        return {"now": f"골격에서 찾지 못한 이름이 {c['names']}개 있습니다.", "todo": "골격의 어느 공정과 같은지, 새 공정인지 정해 주세요. 정하지 않은 이름의 행은 보류로 남고, 나중에 이어서 정할 수 있습니다. 「추천 받기」를 누르면 LLM이 안을 냅니다."}
    if c["empty"]:
        return {"now": "이름을 모두 정했습니다.", "todo": EMPTY.format(c["empty"]) + f" 지금 넣으면 {c['in']}행이 들어갑니다."}
    return {"now": "이름을 모두 정했습니다.", "todo": f"「넣기」를 누르면 {c['in']}행이 그래프에 들어갑니다."}
