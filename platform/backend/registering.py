# -*- coding: utf-8 -*-
"""양식 등록 — 표본 하나의 등록 초안을 프로젝트 폴더에 두고, 판정과 고침은 일꾼(`register_work.py`)에 시킨다.

초안은 `<프로젝트>/register/<표본>.json` 하나다: 고른 것(시트, 층, 문서 종류), 판정, 사람이 정한 것, 되돌리기, 대화.
엔진의 등록부에는 아무것도 쓰지 않는다. 확정은 읽은 결과를 확인하는 다음 단계가 생긴 뒤에 붙인다.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

from project import TURNS, Refused, _read

WORK = Path(__file__).with_name("register_work.py")
UNDO = 20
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
    def work(self, name, act, d=None, timeout=300, **kw):
        P = self.P
        (P.root / "log").mkdir(exist_ok=True)
        job = {"act": act, "file": str(P.root / "samples" / name), "log": str(P.root / "log" / "register.jsonl"), **kw}
        if d and d.get("setup"):
            job.update({k: d["setup"][k] for k in ("sheet", "layer", "kind")}, sheets=[s["name"] for s in d["sheets"]],
                       draft=d.get("draft"), dec=d.get("dec") or {}, notes=d.get("notes"))
        try:
            r = subprocess.run([sys.executable, str(WORK)], input=json.dumps(job, ensure_ascii=False), cwd=str(WORK.parents[2]), env=P.env_of(P.state),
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
        base = {"applied": bool(applied), "samples": P.samples(), "layers": [{"name": k, "cats": list((c.get("categories") or {}))} for k, c in sorted(cfg.items())],
                "llm": P.view()["llm"], "name": None}
        if not name or not applied:
            return base
        d = self.load(name)
        if not d.get("sheets"):
            d["sheets"] = self.work(name, "sheets")["sheets"]
            self.save(name, d)
        sha = P.sha(applied)
        out = {**base, "name": name, **{k: d.get(k) for k in ("sheets", "setup", "guess", "state", "notes", "chat", "rev")},
               "undo": [x["what"] for x in d["undo"][-1:]], "stale": bool(d.get("state")) and d.get("cfg") != sha}
        out["guide"] = guide(out)
        return out

    def setup(self, name, sheet, layer, kind):
        """사람이 정하는 셋. 바뀌면 앞 판정은 쓸 수 없으므로 비운다."""
        with self.lock:
            d, kind = self.load(name), str(kind or "").strip()
            if sheet not in [s["name"] for s in d.get("sheets") or [] if not s["hidden"]]:
                raise Refused("읽을 시트를 골라 주세요.")
            if f"config:{layer}" not in self.P.applied():
                raise Refused("정보층을 골라 주세요.")
            if not kind:
                raise Refused("문서 종류를 적어 주세요. 예를 들어 관리계획서처럼 부르는 이름이면 됩니다.")
            new = {"sheet": sheet, "layer": layer, "kind": kind[:60]}
            old = d.get("setup")
            if old and (old["sheet"], old["layer"]) != (sheet, layer):
                for k in (*KEEP, "notes", "cfg"):
                    d.pop(k, None)
                d["undo"], d["chat"] = [], []
            d["setup"] = new
            self.save(name, d)

    def guess(self, name):
        self._need_llm()
        d = self.load(name)
        out = self._run(name, "guess", d, layers=[k[7:] for k in self.P.applied() if k.startswith("config:")])
        d["guess"] = out["guess"]
        self.save(name, d)

    def _put(self, name, d, out, what):
        if d.get("state"):
            d["undo"] = [*d["undo"], {"what": what, **{k: d[k] for k in KEEP}}][-UNDO:]
        d.update({k: out[k] for k in KEEP})
        if out.get("notes") is not None:
            d["notes"] = out["notes"]

    def judge(self, name):
        """LLM 판정. 다시 눌러도 사람이 정한 것은 남는다."""
        self._need_llm()
        d = self.load(name)
        if not d.get("setup"):
            raise Refused("시트, 정보층, 문서 종류를 먼저 정해 주세요.")
        out = self._run(name, "judge", d)
        self._put(name, d, out, "다시 판정")
        d["cfg"] = self.P.sha(self.P.applied())
        self.save(name, d)

    def edit(self, name, ops, what="고침"):
        d = self.load(name)
        if not d.get("draft"):
            raise Refused("먼저 판정을 시작해 주세요.")
        self._put(name, d, self._run(name, "edit", d, ops=ops), what)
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
    def ask(self, name, text, pick=None):
        self._need_llm()
        text = str(text or "").strip()
        if not text:
            raise Refused("할 말을 적어 주세요.")
        d = self.load(name)
        if not d.get("draft"):
            raise Refused("판정을 시작한 뒤에 물어볼 수 있습니다.")
        past = [{"role": "user" if m["who"] == "me" else "assistant", "content": m["text"]} for m in d["chat"]][-TURNS:]
        d["chat"].append({"who": "me", "text": text, "pick": pick})
        try:
            t = self._run(name, "talk", d, text=text, pick=pick, past=past)["talk"]
            m = {"who": "ai", "text": t["answer"], **({"bad": True} if t.get("bad") else {})}
            if t["ops"]:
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
        if yes:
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
    if not v["setup"]:
        return {"now": "읽을 시트, 정보층, 문서 종류를 정해 주세요.", "todo": "정하기 어려우면 「제안 받기」를 누르세요. LLM이 표본을 보고 제안하고, 근거가 없으면 비워 둡니다.", "target": "setup"}
    if not st:
        return {"now": "판정을 시작할 수 있습니다.", "todo": "「판정 시작」을 누르면 LLM이 header 행과 열의 뜻을 찾습니다. 이때 표본의 내용이 사내 LLM으로 전송됩니다.", "target": "judge"}
    if v["stale"]:
        return {"now": "판정한 뒤에 정보층 설정이 바뀌었습니다.", "todo": "「다시 판정」을 눌러 주세요. 직접 정한 것은 그대로 남습니다.", "target": "judge"}
    b, t = len(st["blocks"]), len(st["todo"])
    if b or t:
        say = ", ".join(x for x in (f"막힌 것 {b}개" if b else "", f"확인할 것 {t}개" if t else "") if x)
        return {"now": f"판정했습니다. {say}가 남았습니다.", "todo": "먼저 원문에 칠해진 header와 데이터 행이 맞는지 보고, 표 위의 목록을 차례로 정해 주세요. 열 머리나 행 번호를 누르면 바꿀 수 있고, 여기에 말로 적어도 됩니다.", "target": "todo"}
    return {"now": "표의 모양과 열의 뜻을 모두 정했습니다.", "todo": "원문 위의 표시를 한 번 더 훑어봐 주세요. 이 판정으로 실제 읽은 결과를 확인하는 다음 단계는 아직 만드는 중이라, 지금은 여기까지 저장됩니다.", "target": "grid"}
