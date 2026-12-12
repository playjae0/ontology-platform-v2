"""시스템 사본 지킴 — `core/`·`parser/`가 사본 커밋과 같은지 본다(SYSTEM_BASE.md 규칙 1).

사용: python platform/tools/system_guard.py [--base <커밋>]
같으면 rc 0, 다르면 바뀐 파일을 찍고 rc 1.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "705739f"
GUARDED = ("core", "parser")


def main(argv):
    base = argv[argv.index("--base") + 1] if "--base" in argv else BASE
    r = subprocess.run(["git", "-c", "core.quotepath=off", "diff", "--name-only", base, "--", *GUARDED],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"[system_guard] git diff 실패 — {r.stderr.strip()}")
        return 2
    changed = [x for x in r.stdout.splitlines() if x.strip()]
    if changed:
        print(f"[system_guard] 사본 규칙 위반 — {'·'.join(GUARDED)}가 {base}와 다르다 ({len(changed)}개)")
        print("\n".join(f"  {x}" for x in changed))
        return 1
    print(f"[system_guard] 통과 — {'·'.join(GUARDED)}가 {base}와 같다")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
