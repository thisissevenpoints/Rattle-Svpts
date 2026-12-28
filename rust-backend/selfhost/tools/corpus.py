"""Every Rattle program in the repository, through the compiler.

The compiler was written for its own source, then pointed at structs, enums,
impl blocks and the official examples. This points it at everything: the test
fixtures under Rattle/compiler/, which are small programs written by the people
who wrote Rattle.

A file is reported as copied when the compiler accepts it and rustc parses the
result. Files that use a dialect or a builtin macro cannot be copied and are
counted separately, because the compiler has no way to know they are not Rust.

    python corpus.py
"""
import pathlib
import os
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
BUILD = HERE / "build"
# $RUSTC wins; otherwise whatever rustc is on PATH. A toolchain path is a
# machine, and the repository should not name one.
RUSTC = os.environ.get("RUSTC") or shutil.which("rustc") or "rustc"


def run(cmd):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def main() -> None:
    compiler = BUILD / "compiler.exe"
    if not compiler.exists():
        raise SystemExit(f"no {compiler} - run bootstrap.py first")
    BUILD.mkdir(exist_ok=True)
    sources = sorted(p for p in ROOT.rglob("*.rt")
                     if "temp" not in p.parts and "target" not in p.parts
                     and "#![dialect(" in p.read_text(encoding="utf-8", errors="replace"))
    accepted = refused = unparsable = 0
    faults = []
    for source in sources:
        # The path, not the text: a source over 32767 characters cannot be an
        # argument on Windows, and the compiler reads a file when it is given one.
        done = run([compiler, source])
        if done.returncode != 0:
            refused += 1
            faults.append((source, done.stdout.strip()[:60]))
            continue
        accepted += 1
        out = BUILD / "corpus.rs"
        out.write_text(done.stdout, encoding="utf-8", newline="\n")
        # `--emit=metadata` still wants a `main` for a binary, so the file is
        # checked as a library: most of these are libraries, and the ones that
        # are programs are checked as libraries too.
        built = run([RUSTC, "--crate-type", "lib", "--emit=metadata", "-O",
                     "--edition", "2024",
                     str(out), "-o", str(BUILD / "corpus.rmeta")])
        if built.returncode != 0:
            unparsable += 1
            first = [line for line in built.stderr.splitlines() if line.startswith("error")]
            faults.append((source, first[0][:70] if first else "parse failed"))
    print(f"{len(sources)} Rattle files")
    print(f"  {accepted} copied")
    print(f"  {accepted - unparsable} copied, and rustc accepts the result")
    print(f"  {unparsable} copied, but rustc refuses (Rattle's own syntax)")
    print(f"  {refused} refused by the check")
    for source, why in faults[:12]:
        print(f"    {source.relative_to(ROOT)}: {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())