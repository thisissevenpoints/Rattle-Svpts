"""Language features: programs that use more than the compiler's own subset.

Each one is compiled by the self-built compiler, built, and run, and its output
must be what the comment at the top of the file says. They are here because the
compiler started as a copier for the subset it needed and was then pointed at
structs, enums and impl blocks, which it had never been asked to handle.

    python features.py
"""
import pathlib
import os
import shutil
import re
import subprocess
import sys

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
SELFHOST = HERE.parent
BUILD = HERE / "build"
# $RUSTC wins; otherwise whatever rustc is on PATH. A toolchain path is a
# machine, and the repository should not name one.
RUSTC = os.environ.get("RUSTC") or shutil.which("rustc") or "rustc"


def run(cmd):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def expected_of(source: str) -> str:
    """The answer, from the first comment line that gives one."""
    match = re.search(r"//\s*expects (.+)", source)
    return match.group(1).strip() if match else ""


def main() -> None:
    compiler = BUILD / "compiler.exe"
    if not compiler.exists():
        raise SystemExit(f"no {compiler} - run bootstrap.py first")
    BUILD.mkdir(exist_ok=True)
    same = differ = 0
    for source in sorted((SELFHOST / "tests").glob("*.rt")):
        text = source.read_text(encoding="utf-8")
        want = expected_of(text)
        # The path, not the text: see corpus.py.
        done = run([compiler, source])
        if done.returncode != 0:
            print(f"  {source.stem:<10} refused: {done.stdout.strip()[:80]}")
            differ += 1
            continue
        out = BUILD / f"{source.stem}.rs"
        wrap.build(done.stdout, out)
        got = run([out.with_suffix(".exe")]).stdout.strip()
        if got == want:
            print(f"  {source.stem:<10} {got}")
            same += 1
        else:
            print(f"  {source.stem:<10} got {got!r}, expected {want!r}")
            differ += 1
    print(f"{same} pass, {differ} fail")


if __name__ == "__main__":
    sys.exit(main())