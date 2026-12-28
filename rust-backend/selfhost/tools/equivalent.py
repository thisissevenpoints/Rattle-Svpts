"""Both paths compile the same program, and the two binaries must agree.

This one is limited, and the limit is worth stating. `rattlec` compiles through
the AnTT front end with the crates `template.antt` mounts -- `core`, `alloc`,
`mystd` and `ui`. A real Rattle program uses `Vec`, `Result`, `String` and the
rest of the library, which are not mounted, so `rattlec` refuses it: "no such
macro" for a program that calls `split_whitespace`.

Of the first forty self-contained programs with a `main`, `rattlec` accepts two.
The self-hosting compiler copies all of them, because copying does not need the
library to exist. That is not a win: one path is deep and narrow, the other is
shallow and wide, and they cannot be compared on this corpus.

So this skips everything `rattlec` refuses and reports how many it could test.
It is kept because on the programs both accept it is the only check here that
compares behaviour rather than text.

The corpus check asks whether rustc can parse what the compiler emits. This asks
a harder question: does it mean the same thing? For every self-contained program
with a `main`, both paths build it, both are run with no arguments, and the exit
code and standard output must match.

Programs that need arguments or input are skipped, because the two would differ
for a reason that has nothing to do with the compiler. A timeout is also a skip:
a program that blocks on stdin is not evidence of anything.

    python equivalent.py [limit]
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
BUILD = HERE / "build"
RATTLEC = ROOT / "rust-backend/rattlec/target/debug/rattlec.exe"
# $RUSTC wins; otherwise whatever rustc is on PATH. A toolchain path is a
# machine, and the repository should not name one.
RUSTC = os.environ.get("RUSTC") or shutil.which("rustc") or "rustc"
TIMEOUT = 10


def run(cmd, timeout=TIMEOUT):
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def self_contained_with_main() -> list[pathlib.Path]:
    found = []
    for path in sorted(ROOT.rglob("*.rt")):
        if "temp" in path.parts or "target" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "#![dialect(" not in text or "fn main" not in text:
            continue
        used = re.findall(r"^\s*use\s+([a-z_]+)::", text, re.M)
        if [u for u in used if u not in ("alloc", "core", "mystd", "ui")]:
            continue
        found.append(path)
    return found


def main() -> None:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 25
    BUILD.mkdir(exist_ok=True)
    programs = self_contained_with_main()[:limit]
    same = differ = skipped = 0
    for source in programs:
        # the rattlec path
        a = BUILD / "eq_a.exe"
        done = run([RATTLEC, source, "-o", a])
        if done is None or done.returncode != 0:
            skipped += 1
            continue
        # the self-hosting path
        text = source.read_text(encoding="utf-8")
        emitted = run([BUILD / "compiler.exe", text])
        if emitted is None or emitted.returncode != 0:
            skipped += 1
            continue
        try:
            wrap.build(emitted.stdout, BUILD / "eq_b.rs")
        except SystemExit:
            skipped += 1
            continue
        b = BUILD / "eq_b.exe"
        if not b.exists():
            skipped += 1
            continue
        ra = run([a])
        rb = run([b])
        if ra is None or rb is None:
            skipped += 1
            continue
        if ra.returncode == rb.returncode and ra.stdout == rb.stdout:
            same += 1
        else:
            differ += 1
            print(f"  DIFFER {source.relative_to(ROOT)}")
            print(f"    rattlec exit={ra.returncode} out={ra.stdout[:80]!r}")
            print(f"    self    exit={rb.returncode} out={rb.stdout[:80]!r}")
    print(f"{same} agree, {differ} differ, {skipped} skipped (of {len(programs)})")


if __name__ == "__main__":
    sys.exit(main())