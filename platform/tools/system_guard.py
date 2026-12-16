"""시스템 사본 지킴 — `core/`·`parser/`가 사본 커밋과 같은지 본다(SYSTEM_BASE.md 규칙 1).

사용: python platform/tools/system_guard.py [--base <커밋>] [--hash]
같으면 rc 0, 다르면 바뀐 파일을 찍고 rc 1, 잴 수 없으면 rc 2.

두 길로 잰다.
- git 길(기본): `git diff --name-only <기준> -- core parser`. CI와 개발 PC가 쓴다.
- 해시 길: git이 없거나, git 저장소가 아니거나(파일만 옮긴 사내 PC), 기준 커밋이 없으면 이 길로 간다. `--hash`로 강제한다.
  기준 커밋의 파일별 sha256(`system_base_hashes.json`, 줄 끝 CRLF를 LF로 바꿔 잰 값)과 지금 파일을 대조한다.
  Windows에서 줄 끝이 CRLF로 바뀌어 내려받아도 같다고 판정한다. 해시 기록은 기준 커밋 05b65d8(원본) 하나뿐이다. 원본 커밋이 이 저장소에 없으면(CI) git 길이 잴 수 없어 해시 길로 간다.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "05b65d8"   # 원본 커밋(v2 루트 core·parser가 이 커밋과 같다 — 05b65d8 재반영)
GUARDED = ("core", "parser")
HASHES = Path(__file__).resolve().parent / "system_base_hashes.json"


def _sha(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def by_hash(base):
    """해시 길 — `(바뀜, 생김, 없어짐)`. 요청한 기준 커밋의 기록이 없으면 None."""
    rec = json.loads(HASHES.read_text(encoding="utf-8"))
    if rec.get("base") != base:
        return None
    want = rec["files"]
    have = {}
    for g in GUARDED:
        for p in sorted((ROOT / g).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                have[p.relative_to(ROOT).as_posix()] = _sha(p)
    changed = sorted(k for k in want if k in have and have[k] != want[k])
    added = sorted(k for k in have if k not in want)
    gone = sorted(k for k in want if k not in have)
    return changed, added, gone


def by_git(base):
    """git 길 — 바뀐 파일 목록. git이 없거나 저장소가 아니거나 기준 커밋이 없으면 None."""
    if not shutil.which("git"):
        return None
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=off", "diff", "--name-only", base, "--", *GUARDED],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    if r.returncode != 0:
        return None
    return [x for x in r.stdout.splitlines() if x.strip()]


def main(argv):
    for st in (sys.stdout, sys.stderr):  # Windows 콘솔(cp1252·cp949)에서도 한글·기호가 깨져 멈추지 않게
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    base = argv[argv.index("--base") + 1] if "--base" in argv else BASE
    changed = None if "--hash" in argv else by_git(base)
    how = "git"
    if changed is None:
        how = "해시"
        res = by_hash(base)
        if res is None:
            print(f"[system_guard] 확인 불가 — git으로 잴 수 없고, 해시 기록은 {BASE}만 있다(요청 기준 {base})")
            return 2
        ch, add, gone = res
        changed = [f"바뀜 {x}" for x in ch] + [f"생김 {x}" for x in add] + [f"없어짐 {x}" for x in gone]
    if changed:
        print(f"[system_guard] 사본 규칙 위반({how}) — {'·'.join(GUARDED)}가 {base}와 다르다 ({len(changed)}개)")
        print("\n".join(f"  {x}" for x in changed))
        return 1
    print(f"[system_guard] 통과({how}) — {'·'.join(GUARDED)}가 {base}와 같다")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
