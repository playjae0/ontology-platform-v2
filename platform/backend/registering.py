# -*- coding: utf-8 -*-
"""양식 등록 — 표본 하나의 등록 초안을 프로젝트 폴더에 두고, 판정과 고침은 일꾼(`register_work.py`)에 시킨다.

초안은 `<프로젝트>/register/<표본>.json` 하나다: 고른 것(시트, 층, 문서 종류), 판정, 사람이 정한 것, 되돌리기, 대화.
엔진의 등록부에는 사람이 「확정」을 눌렀을 때만 쓴다. 확정 뒤에 고치면 다시 확정할 때까지 등록부의 것은 앞 내용 그대로다.
"""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from project import Refused, _read
from register_work import STATE_V

WORK = Path(__file__).with_name("register_work.py")
KEEP = ("draft", "dec", "state")                          # 되돌리기에 담는 것


class Register:
    def __init__(self, project):
        self.P, self.dir, self.lock = project, project.root / "register", threading.Lock()

    # ------------------------------------------------------------ 저장
    def _file(self, name):
        if name not in self.P.samples():
            raise Refused("없는 표본입니다.")
        return self.dir / f"{name}.json"

    def load(self, name):
        return _read(self._file(name)) or {"rev": 0, "chat": [], "undo": []}

    def save(self, name, d):
        self.dir.mkdir(exist_ok=True)
        d["rev"] += 1
        f = self._file(name)
        t = f.with_suffix(".tmp")
        t.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        t.replace(f)

    def drop(self, name):
        self.P.drop_sample(name)
        (self.dir / f"{name}.json").unlink(missing_ok=True)

    # ------------------------------------------------------------ 일꾼
    def work(self, name, act, d=None, timeout=300, model=None, **kw):
        P = self.P
        (P.root / "log").mkdir(exist_ok=True)
        job = {"act": act, "file": str(P.root / "samples" / name), "log": str(P.root / "log" / "register.jsonl"), "set": P.settings(), **kw}
        if d and d.get("setup"):
            job.update({k: d["setup"].get(k) for k in ("sheet", "layer", "kind", "base")}, sheets=[s["name"] for s in d["sheets"]],
                       draft=d.get("draft"), dec=d.get("dec") or {}, notes=d.get("notes"))
        try:
            r = subprocess.run([sys.executable, str(WORK)], input=json.dumps(job, ensure_ascii=False), cwd=str(WORK.parents[2]), env={**P.env_of(P.state), **self._model(model)},
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            raise Refused("시간이 너무 오래 걸려 멈췄습니다. 고른 것은 그대로 남아 있습니다. 다시 눌러 주세요.") from None
        if r.returncode:
            print(r.stderr[-3000:], file=sys.stderr)
            gw = "Gateway" in r.stderr or "gateway" in r.stderr or "Exhausted" in r.stderr
            raise Refused("LLM이 답하지 않았습니다. 잠시 뒤 다시 눌러 주세요." if gw else "처리하지 못했습니다. 고치던 것은 그대로 남아 있습니다. 서버 창의 오류를 담당 개발자에게 전하세요.")
        out = json.loads(r.stdout.strip().splitlines()[-1])
        if not out.pop("ok"):
            raise Refused(out["why"])
        return out

    def models(self):
        """고를 수 있는 모델 — 설정 파일에 적힌 것만. 앞의 것이 기본이다(양식의 구조를 판단하는 일에 쓰기로 한 것)."""
        c = _read(Path(self.P.live)) if self.P.live and Path(self.P.live).is_file() else None
        c = c or {}
        by = c.get("CHAT_MODEL_BY_POINT") or {}
        return list(dict.fromkeys(m for m in (by.get("generate"), c.get("CHAT_MODEL"), *by.values()) if m))

    def _model(self, m):
        """이 일에서만 쓸 모델 → 엔진에 줄 환경변수. 목록에 없는 이름은 받지 않는다."""
        ms = self.models()
        if not ms:
            return {}
        if m and m not in ms:
            raise Refused("고를 수 없는 모델입니다.")
        return {"CHAT_MODEL_BY_POINT": json.dumps({k: m or ms[0] for k in ("generate", "table_map", "table_rows", "sheet_role")})}

    def _form(self, d, form):
        """정하는 중인 시트, 층, 종류. 화면에서 고르던 것을 함께 받아 둔다."""
        now = {"sheet": "", "layer": "", "kind": "", **(d.get("form") or {})}
        if now.get("base") or (form or {}).get("base"):
            raise Refused("먼저 「역할 맞추기」를 눌러 주세요. 그다음부터 말로 고칠 수 있습니다.")
        now.update({k: str(v)[:60] for k, v in (form or {}).items() if k in now})
        d["form"] = now
        return now

    def _cfg(self):
        """판정이 기대는 설정의 지문 — 정보층 설정. 골격의 이름은 넣는 문서마다 늘어나고 판정에 쓰이지 않으므로 뺀다."""
        return self.P.sha({k: t for k, t in self.P.applied().items() if not k.startswith("skeleton:")})

    def _need_llm(self):
        if not self.P.view()["llm"]:
            raise Refused("LLM이 연결되어 있지 않아 판정할 수 없습니다.")

    def _run(self, name, act, d, **kw):
        """일꾼을 부르고, 그사이 초안이 바뀌지 않았을 때만 받아들인다."""
        out = self.work(name, act, d, **kw)
        if self.load(name)["rev"] != d["rev"]:
            raise Refused("그사이 내용이 바뀌었습니다. 다시 해 주세요.")
        return out

    # ------------------------------------------------------------ 화면
    def view(self, name=None):
        P, applied = self.P, self.P.applied()
        cfg = {k[7:]: json.loads(t) for k, t in applied.items() if k.startswith("config:")}
        base = {"applied": bool(applied), "samples": P.samples(), "layers": [{"name": k, "cats": list(c.get("categories") or {}), "defs": {x: str(v.get("정의문") or v.get("definition") or "") if isinstance(v, dict) else str(v) for x, v in (c.get("categories") or {}).items()}} for k, c in sorted(cfg.items())],
                "llm": P.view()["llm"], "models": self.models(), "name": None, "forms": self.forms()}
        if not name or not applied:
            return base
        d = self.load(name)
        if self._sheets(name, d):
            self.save(name, d)
        if d.get("draft") and d["state"].get("v") != STATE_V:       # 앞 판의 화면이 저장한 초안 — 정한 것은 그대로 두고 보이는 꼴만 새로 만든다
            d.update({k: v for k, v in self.work(name, "edit", d, ops=[]).items() if k in KEEP})
            self.save(name, d)
        sha = self._cfg()
        out = {**base, "name": name, **{k: d.get(k) for k in ("sheets", "setup", "guess", "state", "notes", "chat", "rev", "form", "runs")},
               "rows": (d.get("dec") or {}).get("rows") if not d.get("state") else None,
               "undo": [x["what"] for x in d["undo"][-1:]], "stale": bool(d.get("state")) and d.get("cfg") not in (sha, P.sha(applied))}
        out["back"] = (P.state / "raw" / name).is_file()                   # 문서 인입에 올려 둔 문서다 — 등록하면 거기로 돌아가 넣는다
        out["done"] = {"at": d["done"]["at"], "now": d["done"]["key"] == self._key(d)} if d.get("done") else None
        out["guide"] = guide(out)
        return out

    def _sheets(self, name, d):
        if d.get("sheets"):
            return False
        d["sheets"] = self.work(name, "sheets")["sheets"]
        d["form"] = {"sheet": next((s["name"] for s in d["sheets"] if s["main"]), ""), "layer": "", "kind": ""}
        return True

    def _base(self, dt):
        """변형을 딸릴 양식."""
        x = next((x for x in self.forms() if x["dt"] == dt), None)
        if not x:
            raise Refused("확정한 양식 목록에 없습니다. 다른 양식을 골라 주세요.")
        return x

    def take(self, name, base=None, sheet=None):
        """문서 인입에 올린 문서를 이 화면으로 가져온다. `base`가 있으면 그 양식의 변형으로, 없으면 새 양식으로 등록한다. 판정은 아직 하지 않는다."""
        raw = self.P.state / "raw" / str(name)
        if name not in ([p.name for p in raw.parent.iterdir()] if raw.parent.is_dir() else []):
            raise Refused("문서 인입에 없는 문서입니다.")
        with self.lock:
            data, own = raw.read_bytes(), self.P.root / "samples" / name
            if not own.is_file():
                self.P.add_sample(name, data)
            elif own.read_bytes() != data:
                raise Refused(f"양식 등록에 이름이 같고 내용이 다른 표본 「{name}」이 있습니다. 문서의 파일 이름을 바꿔 다시 올려 주세요.")
            d = self.load(name)
            self._sheets(name, d)
            f = d["form"] = {"sheet": "", "layer": "", "kind": "", **(d.get("form") or {})}
            if sheet in [s["name"] for s in d["sheets"] if not s["hidden"]]:
                f["sheet"] = sheet
            if base:
                x = self._base(base)
                f.update(base=base, layer=x["layer"], kind=base)
            elif f.pop("base", None):
                f.update(layer="", kind="")
            self.save(name, d)

    def setup(self, name, sheet, layer, kind, base=None):
        """사람이 정하는 것. 바뀌면 앞 판정은 쓸 수 없으므로 비운다. `base`가 있으면 그 양식의 변형이고, 정보층과 종류는 그 양식의 것이다."""
        with self.lock:
            d, kind = self.load(name), str(kind or "").strip()
            if base:
                layer, kind = self._base(base)["layer"], base
            if sheet not in [s["name"] for s in d.get("sheets") or [] if not s["hidden"]]:
                raise Refused("읽을 시트를 골라 주세요.")
            if f"config:{layer}" not in self.P.applied():
                raise Refused("정보층을 골라 주세요.")
            if not kind:
                raise Refused("문서 종류를 적어 주세요. 예를 들어 관리계획서처럼 부르는 이름이면 됩니다.")
            new = {"sheet": sheet, "layer": layer, "kind": kind[:60], **({"base": base} if base else {})}
            old = d.get("setup")
            if d.get("done") and old and old.get("base") != new.get("base"):
                raise Refused("이 표본으로 확정한 것이 있어 등록 방법을 바꿀 수 없습니다. 「결과 보고 확정」에서 확정을 먼저 취소해 주세요.")
            if old and (old["sheet"], old["layer"], old.get("base")) != (sheet, layer, new.get("base")):
                for k in (*KEEP, "notes", "cfg", "runs"):
                    d.pop(k, None)
                d["undo"], d["chat"] = [], []
            d["setup"] = d["form"] = new
            self.save(name, d)

    def guess(self, name, form=None, model=None):
        """LLM의 추천. 비어 있는 칸만 채운다. 사람이 고른 것은 바꾸지 않는다."""
        self._need_llm()
        d = self.load(name)
        now = self._form(d, form)
        out = self._run(name, "guess", d, layers=[k[7:] for k in self.P.applied() if k.startswith("config:")], model=model)
        for k, x in out["guess"].items():
            x["put"] = bool(x["value"]) and not now[k]
            now[k] = now[k] or x["value"]
        d["guess"] = out["guess"]
        self.save(name, d)

    def _put(self, name, d, out, what):
        if d.get("state"):
            d["undo"] = [*d["undo"], {"what": what, **{k: d[k] for k in KEEP}}][-self.P.settings()["undo"]:]
        d.update({k: out[k] for k in KEEP})
        if out.get("notes") is not None:
            d["notes"] = out["notes"]

    def judge(self, name, model=None):
        """LLM 판정. 다시 눌러도 사람이 정한 것은 남는다."""
        self._need_llm()
        d = self.load(name)
        if not d.get("setup"):
            raise Refused("시트, 정보층, 문서 종류를 먼저 정해 주세요.")
        t0 = time.time()
        n0 = self._spent()
        out = self._run(name, "judge", d, model=model)
        use = [b - a for a, b in zip(n0, self._spent())]
        m = model or next(iter(self.models()), "")
        d["runs"] = [x for x in d.get("runs") or [] if x["model"] != m] + [      # 모델마다 마지막 판정(사람이 고친 것을 덮기 전)을 견주어 볼 수 있게 둔다
            {"model": m, "at": time.strftime("%m-%d %H:%M"), "secs": round(time.time() - t0), "in": use[0], "out": use[1], "rows": out["raw_rows"], "cols": out["raw"]}]
        self._put(name, d, out, "다시 판정")
        d["cfg"] = self._cfg()
        self.save(name, d)

    def _spent(self):
        x = self.P.llm_log()
        return x["in"], x["out"]

    def edit(self, name, ops, what="고침"):
        d = self.load(name)
        if not d.get("draft") and len(ops) == 1 and ops[0].get("do") == "rows":   # 판정하기 전에도 header와 데이터 행은 정해 둘 수 있다
            h, x = [int(r) for r in ops[0]["header"]], ops[0]["data"]
            if not 1 <= h[0] <= h[1] < int(x["start"]) <= int(x["end"]):
                raise Refused("header가 위, 데이터가 아래에 있어야 합니다.")
            d["dec"] = {**(d.get("dec") or {}), "rows": {"header": h, "data": {"start": int(x["start"]), "end": int(x["end"]), "skip": sorted({int(r) for r in x.get("skip") or []})}}}
            self.save(name, d)
            return
        if not d.get("draft"):
            raise Refused("먼저 판정을 시작해 주세요.")
        self._put(name, d, self._run(name, "edit", d, ops=ops), what)
        self.save(name, d)

    # ------------------------------------------------------------ 결과와 확정
    @staticmethod
    def _key(d):
        return hashlib.sha1(json.dumps([d.get("draft"), d.get("setup")], sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def _judged(self, name):
        d = self.load(name)
        if not d.get("draft"):
            raise Refused("먼저 판정을 시작해 주세요.")
        return d

    def result(self, name):
        """지금 고른 역할로 만든 결과. 저장하지 않는다 — 고칠 때마다 달라진다."""
        return self._run(name, "result", self._judged(name))["result"]

    def export(self, name):
        """결과를 엑셀로."""
        import openpyxl
        r, wb = self.result(name), openpyxl.Workbook()
        by, wb_rows = {n["id"]: n for n in r["nodes"]}, lambda x: ", ".join(map(str, x))      # noqa: E731
        sheets = {"노드": [["번호", "종류", "이름", "상위 공정", "열", "원문 행"], *([n["id"], n["cat"], n["name"], n.get("up") or "", n.get("col") or "", wb_rows(n["rows"])] for n in r["nodes"])],
                  "관계": [["번호", "종류", "이름", "관계", "번호", "종류", "이름", "원문 행"], *([a["id"], a["cat"], a["name"], e["rel"], b["id"], b["cat"], b["name"], wb_rows(e["rows"])] for e in r["edges"] for a, b in [(by[e["a"]], by[e["b"]])])],
                  "값": [["번호", "종류", "이름", "열", "항목", "역할", "값", "적용 범위", "원문 행", "다른 값과 부딪침"], *([n["id"], n["cat"], n["name"], v["col"], v["name"], v["as"], v["v"], v["on"], wb_rows(v["rows"]), "예" if v.get("clash") else ""] for n in r["nodes"] for v in n["values"])],
                  "빠진 것": [["까닭", "열", "원문 행"], *([m["what"], wb_rows(m["cols"]), wb_rows(m["rows"])] for m in r["miss"])]}
        wb.remove(wb.active)
        for t, rows in sheets.items():
            ws = wb.create_sheet(t)
            for i, row in enumerate(rows, 1):
                for j, v in enumerate(row, 1):
                    c = ws.cell(i, j)
                    c.value = v
                    if isinstance(v, str):                                # 「=」로 시작하는 글을 수식으로 만들지 않는다
                        c.data_type = "s"
            ws.freeze_panes = "A2"
        b = io.BytesIO()
        wb.save(b)
        return b.getvalue()

    # ------------------------------------------------------------ 확정한 양식의 목록 — 무엇이 있는지는 엔진의 등록부가, 내용은 확정할 때 남긴 사본이 말한다
    def _kept(self, dt):
        return self.dir / "forms" / f"{dt}.json"

    def _keep(self, name, d, dt):
        """확정한 그때의 역할과 결과를 남긴다. 나중에 초안을 고쳐도 이 사본은 그대로다."""
        s = d["state"]
        cols = [{k: c[k] for k in ("col", "head", "ms", "state")} for c in s["cols"]]
        f = self._kept(dt)
        f.parent.mkdir(parents=True, exist_ok=True)
        t = f.with_suffix(".tmp")
        t.write_text(json.dumps({"sample": name, "setup": d["setup"], "at": d["done"]["at"], "rows": s["rows"], "cols": cols, "edges": s["edges"], "result": self.result(name)}, ensure_ascii=False), encoding="utf-8")
        t.replace(f)

    def forms(self):
        """확정한 양식마다 하나. 변형은 `dt`가 「종류@자리」이고 `of`가 원래 양식이다."""
        done = {(x.get("done") or {}).get("dt"): (n, x) for n in self.P.samples() for x in [self.load(n)]}
        out, name_of = [], {}
        for of, e in (_read(self.P.state / "registry" / "doc_types.json") or {}).items():
            for dt in (of, *(f"{of}@{v}" for v in e.get("variants") or {})):
                k, (name, d) = _read(self._kept(dt)) or {}, done.get(dt) or (None, {})
                r, mine, name = k.get("result"), name is not None, k.get("sample") or name
                name_of.setdefault(of, (k.get("setup") or d.get("setup") or {}).get("kind") or of)
                out.append({"dt": dt, "of": of if dt != of else None, "layer": e.get("layer"), "sample": name, "here": mine, "now": mine and d["done"]["key"] == self._key(d), "kind": name_of[of],
                            "at": k.get("at") or (d.get("done") or {}).get("at") or "", "n": [len(r["nodes"]), len(r["edges"]), sum(len(x["values"]) for x in r["nodes"])] if r else None})
        return out

    def form(self, dt):
        """확정한 양식 하나의 내용."""
        x = next((x for x in self.forms() if x["dt"] == dt), None)
        if not x:
            raise Refused("확정한 양식 목록에 없습니다.")
        if not self._kept(dt).is_file():                                  # 이 목록이 생기기 전에 확정한 것 — 그 뒤로 고치지 않았을 때만 지금 초안으로 채운다
            if not x["now"]:
                raise Refused("확정한 때의 결과가 남아 있지 않습니다. 다시 확정하면 여기에 보입니다.")
            self._keep(x["sample"], self.load(x["sample"]), dt)
        return {**_read(self._kept(dt)), "dt": dt}

    def confirm(self, name):
        with self.P.lock:
            d = self._judged(name)
            if d.get("cfg") not in (self._cfg(), self.P.sha(self.P.applied())):
                raise Refused("판정한 뒤에 정보층 설정이 바뀌었습니다. 다시 판정한 뒤 확정해 주세요.")
            was = (d.get("done") or {}).get("dt")
            out = self._run(name, "confirm", d, was=was)
            if out["draft"] != d["draft"]:                                # 정하지 않았던 것이 「읽지 않음」으로 정해졌다. 되돌릴 수 있다
                self._put(name, d, out, "확정하며 정한 것")
            d["done"] = {"dt": out["dt"], "at": time.strftime("%m-%d %H:%M"), "key": self._key(d)}
            self.save(name, d)
            if was and was != out["dt"]:
                self._kept(was).unlink(missing_ok=True)
            self._kept(out["dt"]).unlink(missing_ok=True)                 # 앞 확정의 내용이 새 확정의 것으로 보이지 않게
            self._keep(name, d, out["dt"])

    def unconfirm(self, name):
        with self.P.lock:
            d = self._judged(name)
            if not d.get("done"):
                raise Refused("확정한 것이 없습니다.")
            self._run(name, "unconfirm", d, was=d["done"]["dt"])
            self._kept(d.pop("done")["dt"]).unlink(missing_ok=True)
            self.save(name, d)

    def undo(self, name):
        with self.lock:
            d = self.load(name)
            if not d["undo"]:
                raise Refused("되돌릴 것이 없습니다.")
            x = d["undo"].pop()
            d.update({k: x[k] for k in KEEP})
            self.save(name, d)

    # ------------------------------------------------------------ 대화
    def ask(self, name, text, pick=None, form=None, model=None):
        self._need_llm()
        text = str(text or "").strip()
        if not text:
            raise Refused("할 말을 적어 주세요.")
        d = self.load(name)
        early = not d.get("draft")
        now = self._form(d, form) if early else None
        past = [{"role": "user" if m["who"] == "me" else "assistant", "content": m["text"]} for m in d["chat"]][-self.P.settings()["chat_turns"]:]
        d["chat"].append({"who": "me", "text": text, "pick": pick})
        try:
            kw = {"now": {**now, "header": ((d.get("dec") or {}).get("rows") or {}).get("header")}, "layers": [k[7:] for k in self.P.applied() if k.startswith("config:")]} if early else {}
            t = self._run(name, "pretalk" if early else "talk", d, text=text, pick=pick, past=past, model=model, **kw)["talk"]
            m = {"who": "ai", "text": t["answer"], **({"bad": True} if t.get("bad") else {})}
            if t.get("put"):
                m["edit"] = {"put": t["put"], "from": now, "state": "open"}
            elif t.get("ops"):
                m["edit"] = {"ops": t["ops"], "head": bool(t.get("head")), "before": d["state"], "after": t.get("after"), "state": "open"}
            err = None
        except Refused as e:
            m, err = {"who": "ai", "text": str(e), "bad": True}, e
        for x in d["chat"]:                               # 앞에서 낸 안은 새 말을 하면 닫는다
            if (x.get("edit") or {}).get("state") == "open":
                x["edit"] = {"state": "no"}
        d["chat"] = [*d["chat"], m][-100:]
        self.save(name, d)
        if err:
            raise err

    def answer(self, name, yes):
        """코파일럿의 안을 받거나 그만둔다."""
        d = self.load(name)
        m = next((x for x in reversed(d["chat"]) if (x.get("edit") or {}).get("state") == "open"), None)
        if not m:
            raise Refused("받을 안이 없습니다.")
        if yes and "put" in m["edit"]:
            put = dict(m["edit"]["put"])
            rows = put.pop("rows", None)
            d["form"] = {**(d.get("form") or {}), **put}
            if rows:
                d["dec"] = {**(d.get("dec") or {}), "rows": rows}
        elif yes:
            if m["edit"]["before"] != d["state"]:
                raise Refused("그 뒤에 내용이 바뀌었습니다. 다시 말해 주세요.")
            self._put(name, d, self._run(name, "edit", d, ops=m["edit"]["ops"]), "코파일럿이 고친 것")
        m["edit"] = {"state": "done" if yes else "no"}
        self.save(name, d)

    def clear(self, name):
        with self.lock:
            d = self.load(name)
            d["chat"] = []
            self.save(name, d)


def guide(v):
    """코파일럿의 안내 — 지금 무엇을 하면 되나."""
    st = v["state"]
    if (v["setup"] or v["form"] or {}).get("base"):
        return guide_variant(v, st)
    if not v["setup"]:
        return {"now": "시트, 층, 문서 종류를 고르고 「열 역할 판정 시작」을 누르세요.", "todo": "판정하면 header 행과 열마다의 역할이 원문 위에 표시됩니다. 고르기 어려우면 「빈칸 추천」을 누르거나 여기에 물어보세요. 어느 쪽이든 표본의 내용이 사내 LLM으로 전송됩니다.", "target": "setup"}
    if not st:
        return {"now": "판정을 시작할 수 있습니다.", "todo": "「열 역할 판정 시작」을 누르면 LLM이 header 행과 열의 뜻을 찾습니다. 이때 표본의 내용이 사내 LLM으로 전송됩니다.", "target": "judge"}
    if v["stale"]:
        return {"now": "판정한 뒤에 정보층 설정이 바뀌었습니다.", "todo": "「열 역할 다시 판정」을 눌러 주세요. 직접 정한 것은 그대로 남습니다.", "target": "judge"}
    b, t = len(st["blocks"]), sum(len(x.get("cols") or [1]) for x in st["todo"])
    if (v.get("done") or {}).get("now"):
        return {"now": "이 양식을 확정했습니다.", "todo": "읽는 방법이 저장되었습니다. 「문서 인입으로」를 누르면 이 양식의 문서를 넣을 수 있습니다. 여기서 고치면 다시 확정해야 바뀝니다.", "target": "result"}
    if b or t:
        say = ", ".join(x for x in (f"막힌 것 {b}개" if b else "", f"확인할 것 {t}개" if t else "") if x)
        return {"now": f"판정했습니다. {say}가 남았습니다.", "todo": "header 행이 맞는지 먼저 보고, 표 위의 「다음」을 눌러 빨간 표시를 차례로 정해 주세요. 열 머리나 행 번호를 누르면 언제든 바꿀 수 있고, 여기에 말로 적어도 됩니다. 다 정하지 않아도 「결과 보고 확정」을 누르면 지금 상태의 결과를 보고 확정할 수 있습니다.", "target": "todo"}
    return {"now": "표의 모양과 열의 뜻을 모두 정했습니다.", "todo": "표 위의 「결과 보고 확정」을 누르면 이대로 읽은 노드와 관계가 보입니다. 맞으면 거기서 확정하세요.", "target": "result"}


def guide_variant(v, st):
    """변형 모드의 안내."""
    if not st:
        return {"now": "이 문서를 이미 등록한 양식의 변형으로 맞춥니다.", "todo": "「역할 맞추기」를 누르면 LLM이 역할마다 맞는 열을 이 문서에서 찾습니다. 이때 문서의 내용이 사내 LLM으로 전송됩니다. 다른 양식이 더 가까우면 위에서 바꾸세요.", "target": "judge"}
    if v["stale"]:
        return {"now": "맞춘 뒤에 정보층 설정이 바뀌었습니다.", "todo": "「다시 맞추기」를 눌러 주세요. 직접 정한 것은 그대로 남습니다.", "target": "judge"}
    if (v.get("done") or {}).get("now"):
        return {"now": "변형으로 등록했습니다.", "todo": "이제 header가 같은 문서는 묻지 않고 읽습니다. " + ("「인입으로 돌아가기」를 누르면 이 문서를 넣을 수 있습니다." if v["back"] else "「문서 인입으로」를 누르면 문서를 넣을 수 있습니다."), "target": "result"}
    rs = [r for r in st["roles"] if r["as"] != "meta"]
    say = f"역할 {len(rs)}개 가운데 {sum(bool(r['cols']) for r in rs)}개의 열을 찾았습니다."
    if st["blocks"]:
        return {"now": say, "todo": "꼭 있어야 하는 것이 남았습니다. 오른쪽 위의 표에서 빨간 역할의 열을 골라 주세요. 맞는 열이 없으면 다른 양식이거나 새 양식입니다.", "target": "todo"}
    if st["todo"]:
        return {"now": say, "todo": "오른쪽 위의 표에서 노란 역할을 확인해 주세요. 이 문서에 없는 역할이면 「이 문서에는 없음」을 고르면 됩니다. 그대로 두고 등록해도 없는 것으로 봅니다.", "target": "todo"}
    return {"now": say, "todo": "역할마다 열이 맞는지 보고 「결과 보고 등록」을 눌러 주세요.", "target": "result"}
