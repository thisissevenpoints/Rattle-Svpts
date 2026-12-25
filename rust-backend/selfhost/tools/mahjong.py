"""Run the mahjong cases through both binaries and compare.

`mahjong_cli.rt` is the largest program in the repository that the self-hosting
compiler has been pointed at: 148 lines, recursion, array copies, three system
calls. This checks that what the compiler produces answers the same as what
rattlec produces from the same source.

    python mahjong.py
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
CASES = ROOT / "TestDemos/mahjong/checks/cases.txt"
REFERENCE = ROOT / "temp/mahjong/mahjong.exe"
SELF = HERE / "build/mahjong_self.exe"


def answers(exe: pathlib.Path, parts: list[str]) -> str:
    done = subprocess.run([str(exe)] + parts, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return done.stdout.strip()


def main() -> None:
    if not REFERENCE.exists():
        raise SystemExit(f"no {REFERENCE} - run TestDemos/mahjong/build.py first")
    if not SELF.exists():
        raise SystemExit(f"no {SELF} - build it first")
    same = differ = 0
    for line in CASES.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        a = answers(REFERENCE, parts)
        b = answers(SELF, parts)
        if a == b:
            same += 1
        else:
            differ += 1
            print(f"  DIFFER {line}: rattlec={a!r} self={b!r}")
    print(f"{same} agree, {differ} differ")


if __name__ == "__main__":
    sys.exit(main())