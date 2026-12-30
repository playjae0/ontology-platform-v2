# -*- coding: utf-8 -*-
"""프로젝트 저장소와 준비 단계 — 층 설정, 공통 설정, 공정 골격을 한 묶음으로 받고 검사하고 적용한다(`22_화면_합격기준.md` P1~P5).

저장소(레포 밖, 서버를 껐다 켜도 남는다):
    <프로젝트>/state/     엔진의 상태 폴더(ONTO_HOME). 네 화면이 함께 쓴다
    <프로젝트>/draft/     고치는 중인 입력. 적용하기 전에는 state/를 건드리지 않는다
    <프로젝트>/history/   적용하기 직전의 layers/와 data/
    <프로젝트>/log/       LLM에 보낸 것과 받은 것

- 규칙의 판정은 엔진(`run.py bootstrap --dry-run`, `skeleton-status`)이 한다. 여기서 더 보는 것은 「빠진 파일」이다. 엔진은
  common.json이 없으면 관계 선언이 빈 채로 만들어 넘어가므로 여기서 막는다.
- 검사는 임시 사본에서 실제로 적용까지 해 본다. 그래서 적용 전에 개수와 사라질 공정을 보일 수 있다.
"""
from __future__ import annotations

import collections
import json
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

import draft_text
import llm
import settings
import tree_edit

LAYER = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,40}$")
SOURCE = re.compile(r"^[\w\-]+(?:\.[\w\-]+)*\.json$")
COMMON = "common"
TREE_EDIT = "공정 나무 고치기"
DEFINE_NAMES = 40                                       # 설명 초안에 함께 보내는 공정 이름 수
DEFINE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["text"], "properties": {"text": {"type": "string"}}}
MAX_TEXT = 5 * 1024 * 1024
SHARED = ("also", "no_path", "parent_pairs", "null_markers")   # 층 설정의 common 칸(엔진 catalog_sync.collect)
SAMPLE = re.compile(r'^[^\\/:*?"<>|\x00-\x1f.][^\\/:*?"<>|\x00-\x1f]{0,120}\.xls[xm]$', re.I)


class Refused(Exception):
    """화면에 그대로 보일 거절."""


def _read(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _parse(text):
    """`(값, 오류 문장, 줄)`. 같은 묶음에 같은 이름이 둘이면 앞의 것이 조용히 사라지므로 오류로 본다."""
    twice = []

    def pairs(p):
        n = collections.Counter(k for k, _v in p)
        twice.extend(k for k, c in n.items() if c > 1)
        return dict(p)
    try:
        d = json.loads(text, object_pairs_hook=pairs)
        if twice:
            at = [i for i, ln in enumerate(text.splitlines(), 1) if json.dumps(twice[0], ensure_ascii=False) + ":" in ln.replace('" :', '":')]
            return None, f"'{twice[0]}' 항목이 두 번 적혀 있습니다. 그대로 두면 앞에 적은 내용이 사라지니 하나로 합치세요.", at[-1] if at else None
        return d, None, None
    except json.JSONDecodeError as e:
        return None, f"JSON 형식이 깨졌습니다. {e.lineno}번째 줄 {e.colno}번째 글자 근처를 보세요.", e.lineno


def kind_of(data):
    """내용으로 종류를 알아본다. 파일 이름은 config.json이 층마다 같아서 믿을 수 없다."""
    if isinstance(data, dict):
        if "TREE" in data:
            return "skeleton"
        if "layer" in data:
            return "config"
        if "parent_pairs" in data or isinstance(data.get("categories"), dict):
            return COMMON
    return None


def _count_nodes(state):
    """엔진이 만든 그래프에서 직접 센다. `{(층, 카테고리, 이름)}`은 골격에서 온 것만."""
    cats, seeds = collections.Counter(), collections.Counter()
    for g in sorted((Path(state) / "data").glob("*/graph.json")):
        d = _read(g) or {}
        for n in (d.get("nodes") or {}).values():
            cats[n.get("category")] += 1
            if n.get("status") == "seed":
                seeds[(n.get("category"), n.get("canonical"))] += 1
    return dict(cats), seeds


def _gathers(items):
    """층 설정이 공통 몫(`common`)을 갖고 있는가 — 그러면 공통 설정은 엔진이 만드는 파일이다."""
    return any(k.startswith("config:") and isinstance((_parse(t)[0] or {}).get("common"), dict) for k, t in items.items())


def _shared(common):
    """공통 설정에서 사람이 정하는 네 가지만 — 두 공통 설정이 같은 뜻인지 견줄 때 쓴다(차례는 보지 않는다)."""
    cats = (common or {}).get("categories") or {}

    def flat(xs):
        return sorted(json.dumps(x, ensure_ascii=False, sort_keys=True) for x in xs or [])
    return {"also": {c: v["also"] for c, v in sorted(cats.items()) if (v or {}).get("also")},
            "no_path": {c: v["no_path"] for c, v in sorted(cats.items()) if (v or {}).get("no_path")},
            "parent_pairs": flat((common or {}).get("parent_pairs")), "null_markers": flat((common or {}).get("null_markers"))}


def _names(tree):
    out = []
    for n in tree:
        if n.get("mark") != "marker":
            out += [n["name"], *_names(n["kids"])]
    return out


class Project:
    def __init__(self, root, run, env_of, live=None, repo=None):
        """`run(args, env) -> (rc, 출력)`, `env_of(상태 폴더) -> 환경 변수`."""
        self.root = Path(root).resolve()
        if repo and (self.root == Path(repo).resolve() or Path(repo).resolve() in self.root.parents):
            raise SystemExit(f"프로젝트 폴더는 레포 밖에 둔다: {self.root}")
        self.state, self.draft = self.root / "state", self.root / "draft"
        self.run, self.env_of, self.live = run, env_of, live
        self.lock = threading.RLock()
        self.last = None                                  # 마지막 검사 결과(초안 지문이 같을 때만 유효)
        for d in (self.state, self.draft):
            d.mkdir(parents=True, exist_ok=True)
        self._recover()

    # ------------------------------------------------------------ 초안
    def _file(self, key):
        return self.draft / (key.replace(":", "__").replace("?", "-") + ".json")       # 윈도우 파일 이름에 : 와 ? 를 못 쓴다

    def items(self):
        """초안 전부 `{열쇠: 글}` — common, config:<층>, skeleton:<층>, skeleton:?(붙을 층을 아직 모름)."""
        out = {}
        for p in sorted(self.draft.glob("*.json")):
            key = p.stem.replace("__", ":", 1).replace("-", "?")
            out[key] = p.read_text(encoding="utf-8")
        return out

    def applied(self):
        """적용된 입력 `{열쇠: 글}`."""
        return self._layers_items(self.state / "layers")

    @staticmethod
    def _layers_items(root):
        out = {}
        if (root / "common.json").is_file():
            out[COMMON] = (root / "common.json").read_text(encoding="utf-8")
        for c in sorted(root.glob("*/config.json")):
            lay = c.parent.name
            out[f"config:{lay}"] = c.read_text(encoding="utf-8")
            src = ((_read(c) or {}).get("skeleton") or {}).get("source")
            if src and SOURCE.match(src) and (c.parent / src).is_file():
                out[f"skeleton:{lay}"] = (c.parent / src).read_text(encoding="utf-8")
        if _gathers(out):
            out.pop(COMMON, None)                         # 만들어진 파일이다. 고칠 곳은 층 설정이다
        return out

    def _common(self, items, home=None):
        """공통 설정의 내용 — 만들어지는 것이면 상태 폴더에서 읽는다."""
        if COMMON in items and not _gathers(items):
            return _parse(items[COMMON])[0] or {}
        return _read(Path(home or self.state) / "layers" / "common.json") or {}

    # ------------------------------------------------------------ 되돌리기
    def _snap(self, what, before=None):
        p = self.root / "undo.json"
        st = _read(p) or []
        before = self.items() if before is None else before
        self._mark("고치기 전", {k: t for k, t in before.items() if not self._vfile(k).is_file()})
        st.append({"what": what, "items": before})
        p.write_text(json.dumps(st[-self.settings()["undo"]:], ensure_ascii=False), encoding="utf-8")

    # ------------------------------------------------------------ 판: 항목마다 고친 뒤의 글을 남긴다
    def _vfile(self, key):
        return self.root / "versions" / self._file(key).name

    def _vput(self, key, vs):
        f = self._vfile(key)
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps(vs[-self.settings()["versions"]:], ensure_ascii=False), encoding="utf-8")

    def _mark(self, what, items=None):
        """지금 글이 마지막 판과 다르면 새 판으로 남긴다. 공정 나무를 잇달아 고친 것은 한 판으로 친다."""
        now = time.time()
        for k, t in (self.items() if items is None else items).items():
            vs = _read(self._vfile(k)) or []
            if vs and vs[-1]["text"] == t:
                continue
            v = {"id": (vs[-1]["id"] + 1) if vs else 1, "at": now, "what": what, "text": t}
            if vs and what == TREE_EDIT and vs[-1]["what"] == what and now - vs[-1]["at"] < 600:
                v["id"] = vs.pop()["id"]
            self._vput(k, vs + [v])

    def versions(self, key):
        """새것부터 `[{id, at, what, now, applied}]`."""
        with self.lock:
            cur, app = self.items().get(key), self.applied().get(key)
            return [{"id": v["id"], "at": v["at"], "what": v["what"], "now": v["text"] == cur, "applied": v["text"] == app}
                    for v in reversed(_read(self._vfile(key)) or [])]

    def version(self, key, vid):
        with self.lock:
            for v in _read(self._vfile(key)) or []:
                if str(v["id"]) == str(vid):
                    return {"id": v["id"], "at": v["at"], "what": v["what"], "text": v["text"], "diff": draft_text.diff(self.items().get(key), v["text"])}
        raise Refused("없는 판입니다.")

    def undo(self):
        with self.lock:
            p = self.root / "undo.json"
            st = _read(p) or []
            if not st:
                raise Refused("되돌릴 고침이 없습니다.")
            last = st.pop()
            self._reset_draft(last["items"])
            p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
            self._mark("한 번 되돌리기")
            return {"what": last["what"]}

    def _write(self, key, text):
        p = self._file(key)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        tmp.replace(p)

    def _owners(self, items):
        """골격 파일을 읽겠다고 선언한 층."""
        out = []
        for k, t in items.items():
            if k.startswith("config:"):
                d, _e, _l = _parse(t)
                if isinstance(d, dict) and ((d.get("skeleton") or {}) if isinstance(d.get("skeleton"), dict) else {}).get("source"):
                    out.append(k[7:])
        return out

    def _settle(self):
        """붙을 층을 모르던 골격을 제 층에 붙인다. 선언한 층이 하나일 때만."""
        items = self.items()
        own = self._owners(items)
        if "skeleton:?" in items and len(own) == 1 and f"skeleton:{own[0]}" not in items:
            self._write(f"skeleton:{own[0]}", items["skeleton:?"])
            self._file("skeleton:?").unlink()

    def add(self, files):
        """올린 파일들 → 초안. `files=[{name, text, kind?, layer?}]`. 못 알아본 것은 까닭과 함께 돌려준다."""
        done, left = [], []
        with self.lock:
            before = self.items()
            for f in files:
                name, text = str(f.get("name") or "붙여 넣은 글"), str(f.get("text") or "").lstrip("\ufeff")
                kind, layer = f.get("kind") or None, f.get("layer") or None
                try:
                    done.append({"name": name, **self._add(text, kind, layer)})
                except Refused as e:
                    left.append({"name": name, "why": str(e), "text": text})
            self._settle()
            if self.items() != before:
                self._snap("파일 넣기", before)
                self._mark("파일 넣기")
        return {"done": done, "left": left}

    def _add(self, text, kind, layer):
        if not text.strip():
            raise Refused("내용이 비어 있습니다.")
        if len(text) > MAX_TEXT:
            raise Refused("파일이 너무 큽니다(5MB까지).")
        text, notes = draft_text._strip(text) + "\n", []
        data, err, _line = _parse(text)
        if kind == "skeleton" and kind_of(data) != "skeleton":           # 들여쓴 공정 목록도 받는다
            r = draft_text.fit("skeleton", text, layer or "")
            text, notes = r["text"], ["적은 목록을 공정 골격으로 바꿨습니다. 「보기, 고치기」에서 확인하세요."] if r["notes"] else []
            data, err, _line = _parse(text)
        if err:
            raise Refused(err)
        seen = kind_of(data)
        if seen is None:
            raise Refused("무엇인지 알아보지 못했습니다. 종류를 골라 주세요. 층 설정에는 layer, 공통 설정에는 parent_pairs, 공정 골격에는 TREE가 있어야 합니다.")
        if kind and kind != seen:
            raise Refused(f"고른 종류는 {LABEL[kind]}인데 내용은 {LABEL[seen]}입니다.")
        if seen == COMMON:
            key = COMMON
        elif seen == "config":
            layer = data.get("layer")
            if not isinstance(layer, str) or not LAYER.match(layer):
                raise Refused("층 이름(layer)은 영문자로 시작하고 영문자, 숫자, 밑줄만 쓸 수 있습니다.")
            key = f"config:{layer}"
        else:
            own = self._owners(self.items())
            layer = layer or (own[0] if len(own) == 1 else None)
            if layer and not LAYER.match(layer):
                raise Refused("골격을 붙일 층 이름이 올바르지 않습니다.")
            key = f"skeleton:{layer or '?'}"
        replaced = self._file(key).is_file()
        self._write(key, text)
        return {"key": key, "replaced": replaced, "notes": notes}

    def save(self, key, text, what=None, base=None):
        """편집기나 양식에서 고친 글. 깨진 JSON도 저장한다(고치는 중일 수 있다). 검사가 막는다. `base`는 화면이 보고 고친 글이다."""
        with self.lock:
            if key not in self.items():
                raise Refused("없는 항목입니다.")
            if base is not None and self.items()[key] != base:
                raise Refused("그사이 다른 곳에서 이 내용이 바뀌었습니다. 화면을 새로 고친 뒤 다시 고쳐 주세요.")
            if len(text) > MAX_TEXT:
                raise Refused("파일이 너무 큽니다(5MB까지).")
            what = str(what or "내용 고치기")[:60]
            self._snap(what)
            self._write(key, text)
            self._settle()
            self._mark(what)

    def edit_tree(self, key, op):
        """공정 나무에서 고친 것 하나."""
        with self.lock:
            items = self.items()
            if key not in items or not key.startswith("skeleton:"):
                raise Refused("없는 골격입니다.")
            d, err, _l = _parse(items[key])
            if err:
                raise Refused(err)
            try:
                text = tree_edit.edit(d, op)
            except tree_edit.BadTree as e:
                raise Refused(str(e)) from None
            if text != items[key]:
                self._snap(TREE_EDIT)
                self._write(key, text)
                self._mark(TREE_EDIT)

    def drop(self, key):
        with self.lock:
            if key not in self.items():
                raise Refused("없는 항목입니다.")
            if key in self.applied() and key.startswith("config:"):
                raise Refused("이미 적용한 층은 여기서 뺄 수 없습니다. 그 층으로 만든 결과가 남아 있기 때문입니다.")
            self._snap("빼기")
            self._file(key).unlink()

    def assign(self, layer):
        """붙을 층을 모르던 골격에 층을 정한다."""
        with self.lock:
            items = self.items()
            if "skeleton:?" not in items or layer not in self._owners(items):
                raise Refused("골격을 붙일 수 없는 층입니다.")
            self._write(f"skeleton:{layer}", items["skeleton:?"])
            self._file("skeleton:?").unlink()

    def revert(self):
        """고치던 것을 버리고 적용된 입력으로 되돌린다."""
        with self.lock:
            app = self.applied()
            if not app:
                raise Refused("아직 적용한 것이 없어 되돌릴 곳이 없습니다.")
            self._snap("고치던 것 버리기")
            self._reset_draft(app)
            self._mark("적용된 것으로 되돌리기")

    def _reset_draft(self, items):
        for p in self.draft.glob("*.json"):
            p.unlink()
        for k, t in items.items():
            self._write(k, t)

    # ------------------------------------------------------------ 검사
    def sha(self, items=None):
        items = self.items() if items is None else items
        return draft_text.sha(json.dumps(items, ensure_ascii=False, sort_keys=True))

    def missing(self, items):
        """빠진 것과 짝이 안 맞는 것. 하나라도 있으면 엔진을 부르지 않는다."""
        out = []

        def add(key, what, how, line=None):
            out.append({"key": key, "what": what, "how": how, "line": line, "raw": None})
        cfgs = {}
        for k, t in items.items():
            d, err, line = _parse(t)
            if err:
                add(k, err, "그 줄을 고치고 저장하세요. 쉼표가 빠졌거나 따옴표, 괄호의 짝이 안 맞는 경우가 많습니다.", line)
            elif not isinstance(d, dict):
                add(k, "맨 바깥이 { }로 싸인 묶음이 아닙니다.", "파일 전체를 복사했는지 확인하세요.")
            elif k.startswith("config:"):
                cfgs[k[7:]] = d
                if d.get("layer") != k[7:]:
                    add(k, f"층 이름이 '{k[7:]}'에서 '{d.get('layer')}'(으)로 바뀌었습니다.", "이름을 되돌리거나, 새 층이면 파일로 새로 넣으세요.")
                src = d["skeleton"].get("source") if isinstance(d.get("skeleton"), dict) else None
                if src is not None and not (isinstance(src, str) and SOURCE.match(src)):
                    add(k, "골격 파일 이름이 올바르지 않습니다.", "skeleton 안의 source를 skeleton.json처럼 파일 이름만 적으세요.")
        if not any(k.startswith("config:") for k in items):
            add("config:", "층 설정이 없습니다.", "층마다 하나씩 있는 config.json을 넣으세요.")
        if _gathers(items):
            if COMMON in items:
                add(COMMON, "공통 내용이 두 곳에 있습니다.",
                    "층 설정에 공통 내용(common)이 적혀 있어 공통 설정은 자동으로 만들어집니다. 이 파일을 빼 주세요.")
        elif COMMON not in items:
            add(COMMON, "공통 설정이 없습니다.",
                "층 사이의 관계, 겸하는 카테고리, 빈칸 표시를 알 수 없습니다. common.json을 넣거나, 층 설정의 common 칸에 적으면 자동으로 만듭니다.")
        own = self._owners(items)
        for lay in own:
            if f"skeleton:{lay}" not in items:
                add(f"skeleton:{lay}", f"공정 골격이 없습니다. {lay} 층이 골격을 쓴다고 적혀 있습니다.",
                    "skeleton.json을 넣거나, 공정 이름을 들여쓴 목록으로 붙여 넣으세요.")
        for k in items:
            if k == "skeleton:?" and not own and cfgs:
                add(k, "이 골격을 쓰는 층이 없습니다.", "골격을 쓸 층의 설정에 skeleton 항목이 있어야 합니다. 층 설정 파일이 빠졌는지 보세요.")
            elif k == "skeleton:?" and len(own) > 1:
                add(k, "골격을 붙일 층을 정해야 합니다.", "골격을 쓰는 층이 여럿입니다. 아래에서 층을 고르세요.")
            elif k.startswith("skeleton:") and k != "skeleton:?" and k[9:] in cfgs and k[9:] not in own:
                add(k, f"{k[9:]} 층의 설정이 이 골격을 가리키지 않습니다.", "층 설정의 skeleton 항목에 골격 파일 이름이 있는지 보세요.")
            elif k.startswith("skeleton:") and k != "skeleton:?" and f"config:{k[9:]}" not in items:
                add(k, f"{k[9:]} 층의 설정이 없습니다.", "그 층의 config.json을 넣으세요.")
        if cfgs and not own and not any(k.startswith("skeleton:") for k in items) \
                and not any((d.get("skeleton") or {}) for d in cfgs.values()):
            add("skeleton:?", "골격을 쓰는 층이 하나도 없습니다.", "문서의 공정을 알아보려면 공정 골격이 있어야 합니다. 골격을 가진 층의 설정과 골격 파일을 넣으세요.")
        return out

    def warnings(self, items):
        """막지는 않지만 알아야 할 것."""
        out, com = [], _parse(items.get(COMMON, "null"))[0]
        if _gathers(items):
            secs = [s for s in ((_parse(t)[0] or {}).get("common") for k, t in items.items() if k.startswith("config:")) if isinstance(s, dict)]
            com = {"parent_pairs": any(s.get("parent_pairs") for s in secs), **({"null_markers": 1} if any("null_markers" in s for s in secs) else {})}
        if isinstance(com, dict):
            if not com.get("parent_pairs"):
                out.append({"key": COMMON, "what": "층 사이의 관계(parent_pairs)가 비어 있습니다.", "how": "의도한 것인지 확인하세요. 비어 있으면 층 사이의 관계가 만들어지지 않습니다."})
            if "null_markers" not in com:
                out.append({"key": COMMON, "what": "빈칸 표시(null_markers)가 없습니다.", "how": "문서에서 '-'나 'N/A'가 값이 없다는 뜻이면 적어 두세요."})
        return out

    @staticmethod
    def _place(items, home, before=None):
        """입력을 상태 폴더에 놓는다. 공통 설정이 만들어지는 것이면 앞의 것(`before`)을 두고 엔진이 맞추게 한다(집과 판 번호가 이어진다)."""
        root = Path(home) / "layers"
        if before is not None and COMMON not in items:
            root.mkdir(parents=True, exist_ok=True)
            (root / "common.json").write_text(before, encoding="utf-8", newline="\n")
        for k, t in items.items():
            if k == COMMON:
                p = root / "common.json"
            elif k.startswith("config:"):
                p = root / k[7:] / "config.json"
            else:
                src = ((_parse(items[f"config:{k[9:]}"])[0] or {}).get("skeleton") or {}).get("source")
                p = root / k[9:] / src
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(t, encoding="utf-8", newline="\n")

    def check(self):
        """한 묶음 검사. `{ok, sha, stops, warns, preview}`"""
        with self.lock:
            items = self.items()
            sha = self.sha(items)
            stops = self.missing(items)
            warns = self.warnings(items)
            preview = None
            if not stops:
                stops, preview = self._trial(items)
            self.last = {"ok": not stops, "sha": sha, "stops": stops, "warns": warns, "preview": preview,
                         "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            return self.last

    def _before(self):
        p = self.state / "layers" / "common.json"
        return p.read_text(encoding="utf-8") if p.is_file() else None

    def _trial(self, items):
        """임시 사본에서 검사하고, 걸린 것이 없으면 실제로 적용해 개수까지 센다."""
        tmp = Path(tempfile.mkdtemp(prefix="onto_prepare_"))
        home = tmp / "state"
        try:
            shutil.copytree(self.state, home, ignore=shutil.ignore_patterns("layers", "raw", "work", "logs", "__pycache__"))
            self._place(items, home, self._before())
            env = self.env_of(home)
            lines = []
            for lay in self._owners(items):
                _rc, out = self.run(["skeleton-status", lay], env)
                lines += [(f"skeleton:{lay}", x) for x in out.splitlines()]
            rc, out = self.run(["bootstrap", "--dry-run"], env)
            lines += [(None, x) for x in out.splitlines()]
            stops = self._explain(lines, items)
            if rc and not stops:
                stops = [{"key": None, "what": "검사가 끝까지 돌지 못했습니다.", "how": "자세히를 열어 담당 개발자에게 전하세요.",
                          "line": None, "raw": out[-1500:]}]
            if stops:
                return stops, None
            rc, out = self._plant(home)
            bad = self._verify(items, home) if rc == 0 else ["적용이 끝까지 돌지 못했습니다."]
            if bad:
                return [{"key": None, "what": b, "how": "자세히를 열어 담당 개발자에게 전하세요.", "line": None, "raw": out[-1500:]} for b in bad], None
            return [], self._preview(items, home, out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _explain(self, lines, items):
        """엔진이 낸 줄을 사람 말로. 원래 줄은 raw에 남긴다."""
        out, seen = [], set()
        for owner, ln in lines:
            for p in draft_text._problems([ln]):
                if re.search(r"멈출 것 [1-9]", p["line"]) or "⚠" in p["line"]:
                    continue
                ident = (p["tag"], p["detail"])
                if ident in seen:
                    continue
                seen.add(ident)
                key = owner if p["tag"] != "BOOT" else self._place_of(p["line"], items)
                if key is None and p["tag"] != "BOOT":
                    own = self._owners(items)
                    key = f"skeleton:{own[0]}" if own else None
                what, how = SAY.get(p["tag"], (None, "내용을 보고 그 항목을 고치세요."))
                detail = re.sub(r"\s*\((?:B|D|J|K)-?\d+[^)]*\)|python run\.py \S+(?: \S+)?|\[상태\]\s*", "", p["detail"]).strip(" —·")
                out.append({"key": key, "what": f"{what} {detail}" if what else detail, "how": how,
                            "line": (p["lines"] or [None])[0], "raw": p["line"]})
        return out

    @staticmethod
    def _place_of(line, items):
        m = re.search(r"layers[\\/](?:(\w+)[\\/])?([\w.\-]+\.json)", line)
        if m:
            if not m.group(1):
                return COMMON
            return f"config:{m.group(1)}" if m.group(2) == "config.json" else f"skeleton:{m.group(1)}"
        if "공통 config" in line:
            return COMMON
        return next((k for k in items if k.startswith("config:") and re.search(rf"\b{re.escape(k[7:])}\b", line)), None)

    def _verify(self, items, home):
        """「성공」을 산출물로 확인한다 — 골격의 이름이 모두 그래프에 있어야 한다."""
        short, _over, total = self._split(items, home)
        if not total and any(k.startswith("skeleton:") for k in items):
            return ["골격에 공정이 하나도 없습니다."]
        return [f"골격의 이름 {len(short)}개가 결과에 없습니다: {', '.join(short[:5])}"] if short else []

    def facts(self, items, home):
        """적용된(또는 시험 적용한) 상태의 수 — 노드는 그래프에서, 관계는 설정에서 센다."""
        cats, _s = _count_nodes(home)
        cfgs = {k[7:]: _parse(t)[0] or {} for k, t in items.items() if k.startswith("config:")}
        com = self._common(items, home)
        declared = sorted({c for d in cfgs.values() for c in (d.get("categories") or {})} | set(com.get("categories") or {}))
        return {"nodes": cats, "categories": declared, "layers": sorted(cfgs),
                "relations": sum(len(d.get("relation_patterns") or []) for d in cfgs.values()) + len(com.get("parent_pairs") or []),
                "relations_in_layer": sum(len(d.get("relation_patterns") or []) for d in cfgs.values()),
                "relations_between": len(com.get("parent_pairs") or [])}

    @staticmethod
    def _docs(home):
        return len(_read(Path(home) / "data" / "doc_registry.json") or {})

    def docs(self):
        return self._docs(self.state)

    def _split(self, items, home):
        """골격에서 온 노드 가운데 `(골격보다 모자란 이름, 골격에 없는데 남은 이름)`. 엔진은 하위 공정을 「부모::이름」으로 적는다."""
        sep = self._common(items, home).get("sep") or "::"
        want = collections.Counter()
        for k, t in items.items():
            if k.startswith("skeleton:"):
                want.update(_names(draft_text.tree(_parse(t)[0])))
        owned = {((_parse(items[f"config:{k[9:]}"])[0] or {}).get("skeleton") or {}).get("category") for k in items if k.startswith("skeleton:")}
        have = collections.Counter()
        for (cat, n), k in _count_nodes(home)[1].items():
            if cat in owned:
                have[n.rsplit(sep, 1)[-1]] += k
        return sorted((want - have).elements()), sorted((have - want).elements()), sum(want.values())

    def _preview(self, items, home, out):
        _a, old = _count_nodes(self.state)
        _b, new = _count_nodes(home)
        sep = self._common(items, home).get("sep") or "::"

        def name(c):
            return [n.replace(sep, " > ") for (_cat, n) in sorted(c, key=str)]
        impact = [re.sub(r"^\[bootstrap\]\s*", "", x).strip() for x in out.splitlines() if "config 영향" in x]
        return {**self.facts(items, home), "added": name(new - old), "gone": name(old - new), "docs": self.docs(),
                "stay": self._split(items, home)[1], "shared": _shared(self._common(items, home)),
                "impact": impact if self.docs() else []}

    def _plant(self, home):
        """골격을 심는다. 엔진의 bootstrap은 더하기만 해서 골격에서 뺀 공정과 옛 순서가 남는다.
        문서가 없으면 비우고 심는다(등록한 양식은 엔진이 남긴다). 문서가 있으면 지우지 않고, 남는 것을 미리 알린다."""
        env = self.env_of(home)
        rc, out = self.run(["init"] if self._docs(home) else ["init", "--fresh"], env)
        return (rc, out) if rc else self.run(["bootstrap"], env)

    # ------------------------------------------------------------ 적용
    def _recover(self):
        """적용 도중에 꺼졌으면 직전 상태로 되돌린다."""
        mark = self.root / "applying.json"
        m = _read(mark)
        if m and (self.root / "history" / m["id"]).is_dir():
            self.restore(self.root / "history" / m["id"])
        mark.unlink(missing_ok=True)

    def backup(self, tail="", dirs=("layers", "data")):
        """상태를 바꾸기 전의 사본. 바꾸는 동안 표시를 남겨, 도중에 꺼지면 다음에 켤 때 되돌린다(`_recover`)."""
        bak = self.root / "history" / (time.strftime("%Y%m%dT%H%M%S") + tail)
        bak.mkdir(parents=True, exist_ok=False)
        for d in dirs:
            if (self.state / d).is_dir():
                shutil.copytree(self.state / d, bak / d)
        (self.root / "applying.json").write_text(json.dumps({"id": bak.name}), encoding="utf-8")
        return bak

    def unmark(self):
        (self.root / "applying.json").unlink(missing_ok=True)

    def restore(self, bak):
        for d in ("layers", "data", "registry"):
            if d == "registry" and not (bak / d).is_dir():       # 준비 화면의 적용은 등록한 양식을 바꾸지 않는다
                continue
            shutil.rmtree(self.state / d, ignore_errors=True)
            if (bak / d).is_dir():
                shutil.copytree(bak / d, self.state / d)

    def learn(self, names, back=False):
        """문서를 넣으며 정한 「같은 공정의 다른 표기」를 골격 초안에도 넣는다(`back`이면 뺀다). 넣지 않으면 다음 적용 때 사라진다."""
        def put(text, mine):
            d = _parse(text)[0]
            if not isinstance(d, dict):
                return text                                      # 고치는 중이라 형식이 깨진 글은 건드리지 않는다
            al = d.setdefault("ALIASES", {})
            for x in mine:
                have = al.setdefault(x["to"], [])
                if back and x["name"] in have:
                    have.remove(x["name"])
                elif not back and x["name"] not in have:
                    have.append(x["name"])
                if not have:
                    del al[x["to"]]
            return json.dumps(d, ensure_ascii=False, indent=2) + "\n"
        by = {}
        for x in names:
            by.setdefault(f"skeleton:{x['layer']}", []).append(x)
        with self.lock:
            items, app, p = self.items(), self.applied(), self.root / "undo.json"
            past = _read(p) or []
            for k, mine in by.items():
                if k in items:
                    self._write(k, put(items[k], mine))
                    if _parse(self.items()[k])[0] == _parse(app.get(k) or "null")[0]:
                        self._write(k, app[k])                   # 고치던 것이 없으면 적용된 글과 똑같이 둔다
                for x in past:
                    if k in x["items"]:
                        x["items"][k] = put(x["items"][k], mine)
            if past and by:
                p.write_text(json.dumps(past, ensure_ascii=False), encoding="utf-8")

    def kinds(self):
        """적용된 층마다 글에서 뽑는 종류 `{층: [{name, value, what}]}` — `value`는 글에서 값도 받는가. 빌려 쓰는 종류는 정의한 층의 것을 따른다."""
        cs = {k[7:]: _parse(t)[0] or {} for k, t in self.applied().items() if k.startswith("config:")}
        own = {n: (d.get("categories") or {}).get(n) for d in cs.values() for n in d.get("categories") or {}}
        takes = {n for d in cs.values() for n in d.get("value_categories") or {}}
        return {lay: [{"name": n, "value": n in takes, "what": own.get(n) or ""} for n in dict.fromkeys([*(d.get("categories") or {}), *sorted(d.get("uses") or [])]) if n in own] for lay, d in cs.items()}

    def take_values(self, want):
        """글에서 값도 받을 종류를 정한다 `{종류: 받는가}` — 그 종류를 정의한 층의 설정과 초안에 함께 적는다. 값의 이름은 이미 쓰는 것을 따른다."""
        def put(text):
            d = _parse(text)[0]
            mine = {n: on for n, on in want.items() if n in (d.get("categories") or {})} if isinstance(d, dict) else {}
            if all((n in (d.get("value_categories") or {})) == on for n, on in mine.items()):
                return text
            v = {**(d.get("value_categories") or {}), **{n: attr for n, on in mine.items() if on and n not in (d.get("value_categories") or {})}}
            d["value_categories"] = {n: a for n, a in v.items() if mine.get(n, True)}
            return json.dumps(d, ensure_ascii=False, indent=2) + "\n"
        with self.lock:
            app, items = self.applied(), self.items()
            attr = next((a for k, t in app.items() if k.startswith("config:") for a in ((_parse(t)[0] or {}).get("value_categories") or {}).values()), "value")
            new = {k: put(t) for k, t in app.items() if k.startswith("config:")}
            new = {k: t for k, t in new.items() if t != app[k]}
            if not new:
                return False
            self.backup("-values")
            for k, t in new.items():
                (self.state / "layers" / k[7:] / "config.json").write_text(t, encoding="utf-8", newline="\n")
                if k in items:
                    self._write(k, t if items[k] == app[k] else put(items[k]))
            self.unmark()
            self._mark("글에서 값을 받는 종류를 정함")
            return True

    def apply(self, sha):
        """사람이 본 그 검사 결과만 적용한다. 실패하면 직전 상태로 되돌린다."""
        with self.lock:
            items = self.items()
            if not self.last or not self.last["ok"] or self.last["sha"] != sha or self.sha(items) != sha:
                raise Refused("검사한 뒤에 내용이 바뀌었습니다. 다시 검사하고 적용하세요.")
            bak = self.backup()
            why, out, before = None, "", self._before()
            try:
                shutil.rmtree(self.state / "layers", ignore_errors=True)
                self._place(items, self.state, before)
                rc, out = self._plant(self.state)
                bad = self._verify(items, self.state) if rc == 0 else ["적용이 끝까지 돌지 못했습니다."]
                why = " ".join(bad) or None
            except Exception as e:                       # noqa: BLE001 — 어떤 실패든 되돌린 뒤 알린다
                why = f"{type(e).__name__}: {e}"
            if why:
                self.restore(bak)
                self.unmark()
                raise Refused(f"적용하지 못해 직전 상태로 되돌렸습니다. {why}")
            self.unmark()
            self._reset_draft(self.applied())             # 엔진이 공통 설정을 맞춰 적었을 수 있다
            self._mark("적용하며 맞춘 것")
            (self.root / "undo.json").unlink(missing_ok=True)
            self.last = None
            return self.facts(self.applied(), self.state)

    # ------------------------------------------------------------ 설명 초안
    def define(self, target, kinds, relations):
        """종류의 정의나 관계의 뜻을 LLM이 초안으로 쓴다. 아무것도 고치지 않는다. 넣는 것은 사람이 화면에서 한다."""
        if not llm.ready(self.live):
            raise Refused("LLM이 연결되어 있지 않습니다.")
        if not isinstance(target, dict) or not isinstance(kinds, list) or not isinstance(relations, list):
            raise Refused("무엇의 초안인지 알 수 없습니다.")
        names = []
        for k, t in self.items().items():
            if k.startswith("skeleton:"):
                d = _parse(t)[0]
                names += _names(draft_text.tree(d))[:DEFINE_NAMES] if isinstance(d, dict) else []
        job = {"대상": target, "이미 있는 종류": kinds[:60], "이미 있는 관계": relations[:120], "공정 이름 일부": names[:DEFINE_NAMES]}
        (self.root / "log").mkdir(exist_ok=True)
        try:
            d = llm.ask(self.env_of(self.state), [{"role": "system", "content": llm.text("screen_define")}, {"role": "user", "content": json.dumps(job, ensure_ascii=False)}],
                        DEFINE_SCHEMA, "copilot", self.root / "log" / "copilot.jsonl")
        except llm.NoAnswer as e:
            raise Refused(f"LLM이 답하지 않았습니다({e}). 잠시 뒤 다시 해 보세요.") from None
        text = str(d.get("text") or "").strip()
        if not text:
            raise Refused("LLM이 초안을 쓰지 못했습니다. 이름을 더 알기 쉽게 적거나 직접 적어 주세요.")
        return {"text": text}

    # ------------------------------------------------------------ 공통 설정을 층 설정으로
    def gather(self):
        """공통 설정의 네 가지를 층 설정의 `common` 칸으로 옮기는 안. 옮긴 뒤 엔진이 만든 것이 지금과 같은 뜻인지 확인하고 보인다."""
        with self.lock:
            items = self.items()
            if COMMON not in items or _gathers(items) or self.missing(items):
                raise Refused("먼저 층 설정, 공통 설정, 골격을 모두 넣고 걸린 것을 고쳐 주세요.")
            com = _parse(items[COMMON])[0]
            cats = com.get("categories") or {}
            cfgs = {k[7:]: _parse(t)[0] for k, t in items.items() if k.startswith("config:")}
            home = {c: lay for lay, d in cfgs.items() for c in d.get("categories") or {}}
            home.update({d["skeleton"]["category"]: lay for lay, d in cfgs.items() if (d.get("skeleton") or {}).get("category")})
            sec, lost = {}, []

            def put(c, kind):
                lay = home.get(c)
                if lay is None:
                    lost.append(str(c))
                    return {}
                return sec.setdefault(lay, {}).setdefault(kind, [] if kind == "parent_pairs" else {})
            for c, v in cats.items():
                for kind in ("also", "no_path"):
                    if (v or {}).get(kind):
                        put(c, kind)[c] = v[kind]
            for p in com.get("parent_pairs") or []:
                got = put(p.get("lower"), "parent_pairs")
                if isinstance(got, list):
                    got.append(p)
            if lost:
                raise Refused(f"어느 층의 것인지 알 수 없는 카테고리가 있어 옮기지 못했습니다: {', '.join(lost)}")
            first = (self._owners(items) or sorted(cfgs))[0]
            if com.get("null_markers"):
                sec.setdefault(first, {})["null_markers"] = com["null_markers"]
            for k, v in com.items():                      # 사람이 적은 설명은 버리지 않는다
                if k.startswith("_"):
                    sec.setdefault(first, {})[k] = v
            after = {k: t for k, t in items.items() if k != COMMON}
            for lay, s in sec.items():
                t = items[f"config:{lay}"].rstrip()
                body = json.dumps({"common": s}, ensure_ascii=False, indent=2)[1:-1].rstrip()
                after[f"config:{lay}"] = t[:-1].rstrip() + "," + body + "\n}\n"
            stops, pre = self._trial(after)
            if stops or pre["shared"] != _shared(com):
                raise Refused("옮겨 보니 지금 공통 설정과 같은 뜻이 되지 않아 그만두었습니다. " + (stops[0]["what"] if stops else ""))
            ch = {k: t for k, t in after.items() if t != items[k]}
            text = ("공통 설정의 내용을 층 설정으로 옮기는 안입니다. 옮기면 공통 설정은 층 설정에서 자동으로 만들어집니다. "
                    "옮긴 뒤 만들어지는 공통 설정이 지금 것과 같은 뜻인지 확인했습니다.")
            self._say(who="ai", text=text, edit={"sha": self.sha(items), "after": {**ch, COMMON: None}, "state": "open",
                                                 "diff": {k: draft_text.diff(items[k], t) for k, t in ch.items()}})

    # ------------------------------------------------------------ 화면
    def view(self):
        with self.lock:
            items, app = self.items(), self.applied()
            chk = self.last if self.last and self.last["sha"] == self.sha(items) else None
            rows = []
            for k, t in items.items():
                d = _parse(t)[0]
                row = {"key": k, "text": t, "state": "applied" if app.get(k) == t else ("changed" if k in app else "new"), "was": app.get(k) if app.get(k) != t else None,
                       "sum": self._sum(k, d)}
                if k.startswith("skeleton:"):
                    row["tree"] = tree_edit.view(d)
                rows.append(row)
            order = {COMMON: 1}
            rows.sort(key=lambda r: (order.get(r["key"], 0 if r["key"].startswith("config") else 2), r["key"]))
            applied = bool(app) and bool(_count_nodes(self.state)[1])
            made = _gathers(items)
            out = {"made": {"text": self._before() if applied and _gathers(app) else None} if made else None,
                   "undo": [x["what"] for x in _read(self.root / "undo.json") or []][-1:], "chat": self.chat(),
                   "can_gather": bool(COMMON in items and not made and not self.missing(items)), "samples": self.samples(),
                   "items": rows, "need": self.missing(items), "check": chk, "applied": self.facts(app, self.state) if applied else None,
                   "dirty": items != app, "docs": self.docs(), "owners": self._owners(items), "llm": llm.ready(self.live),
                   "where": str(self.root), "sha": self.sha(items), "applied_sha": self.sha(app)}
            out["guide"] = guide(out)
            return out

    @staticmethod
    def _sum(key, d):
        if not isinstance(d, dict):
            return "형식 오류"
        if key == COMMON:
            return f"층 사이 관계 {len(d.get('parent_pairs') or [])}개, 카테고리 {len(d.get('categories') or {})}개"
        if key.startswith("config:"):
            return f"카테고리 {len(d.get('categories') or {})}개, 층 안 관계 {len(d.get('relation_patterns') or [])}개"
        return f"공정 {len(_names(draft_text.tree(d)))}개"

    # ------------------------------------------------------------ 양식 등록의 표본
    def samples(self):
        d = self.root / "samples"
        return [p.name for p in sorted(d.iterdir()) if SAMPLE.match(p.name)] if d.is_dir() else []

    def check_book(self, name, raw):
        """올린 엑셀이 엔진의 리더로 열리는지 보고, 쓸 파일 이름을 돌려준다."""
        name = Path(str(name).replace("\\", "/")).name
        if not SAMPLE.match(name):
            raise Refused("엑셀 파일(.xlsx, .xlsm)만 넣을 수 있습니다.")
        tmp = Path(tempfile.mkdtemp(prefix="onto_sample_")) / name
        try:
            tmp.write_bytes(raw)
            if not (self._grid(tmp) or {}).get("sheets"):
                raise Refused("엑셀 파일로 열리지 않습니다. 암호가 걸렸거나 보안 문서인지 확인하세요.")
        finally:
            shutil.rmtree(tmp.parent, ignore_errors=True)
        return name

    def add_sample(self, name, raw):
        """표본 문서를 프로젝트에 둔다."""
        name = self.check_book(name, raw)
        (self.root / "samples").mkdir(exist_ok=True)
        (self.root / "samples" / name).write_bytes(raw)
        return {"name": name}

    def drop_sample(self, name):
        if name not in self.samples():
            raise Refused("없는 표본입니다.")
        (self.root / "samples" / name).unlink()

    def _grid(self, path, images=None):
        """문서의 격자. `images`(폴더)를 주면 문서 속 그림도 그 폴더에 꺼낸다."""
        rc, out = self.run(["show", "grid", str(path), *(["--images", str(images)] if images else []), "--json"], self.env_of(self.state))
        return next((json.loads(x) for x in reversed(out.splitlines()) if x.startswith("{")), None) if rc == 0 else None

    def grid(self, name):
        if name not in self.samples():
            raise Refused("없는 표본입니다.")
        g = self._grid(self.root / "samples" / name)
        if not g:
            raise Refused("표본을 읽지 못했습니다.")
        return {"sheets": g["sheets"]}

    # ------------------------------------------------------------ 대화
    def chat(self):
        return _read(self.root / "chat.json") or []

    def _say(self, **m):
        c = [*self.chat(), {"at": time.strftime("%H:%M"), **m}][-200:]
        (self.root / "chat.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")

    def clear_chat(self):
        (self.root / "chat.json").unlink(missing_ok=True)

    def llm_log(self, n=40):
        """LLM을 부른 기록 — 새것이 앞. 개발하는 동안 화면에 보인다."""
        out = []
        for p in (self.root / "log").glob("*.jsonl") if (self.root / "log").is_dir() else ():
            for ln in p.read_text(encoding="utf-8").splitlines():
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    continue
        out.sort(key=lambda x: x.get("at") or "")
        u = [x.get("usage") or {} for x in out]
        return {"calls": len(out), "in": sum(int(x.get("prompt_tokens") or 0) for x in u), "out": sum(int(x.get("completion_tokens") or 0) for x in u), "rows": out[-n:][::-1]}

    def settings(self):
        """화면 쪽 숫자(`settings.py`). 부를 때마다 읽으므로 고치면 바로 쓰인다."""
        try:
            return settings.load(self.root)
        except settings.BadSettings as e:
            raise Refused(str(e)) from None

    # ------------------------------------------------------------ 말로 고치기
    def ask(self, text, tries=3):
        """코파일럿에 한 말 → 답과 고칠 안. 고칠 안은 부분 교체이고, 사람이 눌러야 초안에 들어간다.

        LLM에는 지금 내용 전부와 검사 결과를 함께 보낸다. 교체가 안 맞거나 형식이 깨지면 그 까닭을 돌려주고 다시 시킨다."""
        if not llm.ready(self.live):
            raise Refused("LLM이 연결되어 있지 않아 말로 고치기를 쓸 수 없습니다. 항목을 눌러 직접 고칠 수 있습니다.")
        if not str(text or "").strip():
            raise Refused("무엇을 고칠지 적어 주세요.")
        with self.lock:
            items = self.items()
            chk = self.last if self.last and self.last["sha"] == self.sha(items) else None
            past = [{"role": "user" if m["who"] == "me" else "assistant", "content": m["text"]} for m in self.chat()][-self.settings()["chat_turns"]:]
            self._say(who="me", text=str(text).strip())
        try:
            r = self._ask(str(text).strip(), items, chk, past, tries)
        except Refused as e:
            self._say(who="ai", text=str(e), bad=True)
            raise
        self._say(who="ai", text=r["answer"], **({"edit": {"sha": r["sha"], "after": r["after"], "diff": r["diff"], "state": "open"}} if r["after"] else {}))
        return r

    def _ask(self, text, items, chk, past, tries):
        stops = (chk or {}).get("stops") or self.missing(items)
        (self.root / "log").mkdir(exist_ok=True)
        log = self.root / "log" / "copilot.jsonl"
        msgs = [{"role": "system", "content": llm.text("screen_prepare")}, *past,
                {"role": "user", "content": json.dumps({"요청": text, "검사에서 걸린 것": stops, "파일": items}, ensure_ascii=False)}]
        why = None
        for _ in range(tries):
            try:
                d = llm.ask(self.env_of(self.state), msgs, ASK_SCHEMA, "copilot", log)
            except llm.NoAnswer as e:
                raise Refused(f"LLM이 답하지 않았습니다({e}). 잠시 뒤 다시 해 보세요.") from None
            try:
                after = self._edit(items, d.get("edits") or [])
                return {"answer": str(d.get("answer") or ""), "sha": self.sha(items),
                        "after": after, "diff": {k: draft_text.diff(items[k], t) for k, t in after.items()}}
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                why = str(e)
                msgs += [{"role": "assistant", "content": json.dumps(d, ensure_ascii=False)},
                         {"role": "user", "content": f"이 수정은 넣을 수 없다: {why}\n같은 요청에 대해 고쳐서 JSON 전체를 다시 내라."}]
        raise Refused(f"고칠 안을 만들지 못했습니다. {why}")

    @staticmethod
    def _edit(items, edits):
        after = {}
        for e in edits:
            k, old, new = e["file"], e["old"], e["new"]
            if k not in items:
                raise ValueError(f"'{k}'라는 파일이 없다")
            cur = after.get(k, items[k])
            n = cur.count(old) if old else 0
            if n != 1:
                raise ValueError(f"{k}에서 바꿀 글이 {n}번 나온다. 한 번만 나오도록 앞뒤를 더 넣는다")
            after[k] = cur.replace(old, new)
        for k, t in after.items():
            _d, err, _l = _parse(t)
            if err:
                raise ValueError(f"{k}: {err}")
        return {k: t for k, t in after.items() if t != items[k]}

    def _settle_chat(self, sha, state):
        """대화 속 고칠 안의 상태를 적는다(고침, 그만둠)."""
        c = self.chat()
        for m in c:
            if (m.get("edit") or {}).get("sha") == sha and m["edit"]["state"] == "open":
                m["edit"] = {"diff": m["edit"]["diff"], "state": state}
        (self.root / "chat.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")

    def accept(self, sha, after):
        """사람이 받아들인 안을 초안에 넣는다. 값이 None이면 그 항목을 뺀다."""
        with self.lock:
            items = self.items()
            if self.sha(items) != sha:
                raise Refused("그사이 내용이 바뀌었습니다. 다시 말해 주세요.")
            if not after or set(after) - set(items):
                raise Refused("없는 항목입니다.")
            self._snap("코파일럿이 고친 것")
            for k, t in after.items():
                if t is None:
                    self._file(k).unlink()
                else:
                    self._write(k, str(t))
            self._settle_chat(sha, "done")
            self._mark("코파일럿이 고친 것")

    def decline(self, sha):
        with self.lock:
            self._settle_chat(sha, "no")


LABEL = {"config": "층 설정", COMMON: "공통 설정", "skeleton": "공정 골격"}

SAY = {"K01": ("골격을 읽지 못했습니다.", "그 줄의 형식을 고치세요."),
       "K02": ("같은 자리에 같은 이름이 둘 있습니다.", "같은 공정이면 하나로 합치고, 다른 공정이면 이름을 다르게 적으세요."),
       "K05": ("쓸 수 없는 표시가 있습니다.", "@로 시작하는 표시는 @unordered와 @noflow만 쓸 수 있습니다."),
       "K09": ("골격의 구조가 맞지 않습니다.", "가리킨 이름의 위치를 확인하세요.")}

_S = {"type": "string"}
ASK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer", "edits"], "properties": {"answer": _S, "edits": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["file", "old", "new"], "properties": {"file": _S, "old": _S, "new": _S}}}}}


def guide(v):
    """코파일럿의 안내 — 지금 어디이고 무엇을 하면 되는가. `target`은 화면에서 짚을 자리."""
    chk = v["check"]
    if not v["items"]:
        return {"step": 1, "now": "아직 넣은 것이 없습니다.",
                "todo": "층 설정(config.json), 공통 설정(common.json), 공정 골격(skeleton.json)을 한꺼번에 끌어다 놓으세요. 종류는 내용을 보고 알아봅니다.",
                "target": "drop"}
    if v["need"]:
        n = v["need"][0]
        more = f" 이것 말고 {len(v['need']) - 1}가지가 더 있습니다." if len(v["need"]) > 1 else ""
        return {"step": 1, "now": n["what"] + more, "todo": n["how"], "target": n["key"]}
    if not v["dirty"] and v["applied"]:
        return {"step": 4, "now": "적용되어 있습니다.", "todo": "준비가 끝났습니다. 「문서 인입으로」를 눌러 다음으로 가세요. 고칠 것이 있으면 항목을 누르거나 여기에 말로 적으면 됩니다.", "target": "facts"}
    if not chk:
        return {"step": 2, "now": "필요한 파일이 모두 있습니다.", "todo": "검사를 누르세요. 임시 사본에서 실제로 적용해 보고 걸리는 것을 알려 드립니다.", "target": "check"}
    if chk["stops"]:
        s = chk["stops"][0]
        return {"step": 2, "now": f"고칠 곳이 {len(chk['stops'])}군데 있습니다. {s['what']}", "todo": s["how"], "target": s["key"]}
    gone = (chk["preview"] or {}).get("gone") or []
    return {"step": 3, "now": "검사를 통과했습니다." + (f" 다만 지금 있는 공정 {len(gone)}개가 사라집니다." if gone else ""),
            "todo": "아래 개수와 달라지는 것을 확인하고 적용을 누르세요.", "target": "apply"}
