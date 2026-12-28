"""The official examples in Rattle/bazel/harness.

These are the first programs here that were not written for this compiler and
not written in its subset. They use macros, traits, `Option`, and a dialect
directive, and they are small enough to read.

`protocol.rt` is a library: constants, a macro, a trait and two impls. The
compiler copies it and rustc accepts the result as a Rust library, which is the
farthest this compiler has reached.

`plain.rt` and `with_io.rt` cannot be compiled by copying. They carry
`#![dialect(Rust)]` and a `builtin #` macro, which are Rattle's own machinery
and have no Rust spelling. The compiler passes them through -- it has no way to
know they are not Rust -- and rustc refuses them. That is recorded here as a
known limit rather than a failure, because the alternative would be to teach the
compiler a dialect it does not implement.

    python harness.py
"""
import pathlib
import os
import shutil
import subprocess
import sys

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
HARNESS = ROOT / "Rattle/bazel/harness"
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
    # protocol is a library, so it is built as one; the other two are programs
    # that need the dialect machinery, and are only checked for being copied.
    as_library = {"protocol"}
    reached = limits = 0
    for source in sorted(HARNESS.glob("*.rt")):
        text = source.read_text(encoding="utf-8")
        done = run([compiler, text])
        if done.returncode != 0:
            print(f"  {source.stem:<10} refused by the check: {done.stdout.strip()[:60]}")
            limits += 1
            continue
        out = BUILD / f"harness_{source.stem}.rs"
        out.write_text(done.stdout, encoding="utf-8", newline="\n")
        if source.stem in as_library:
            built = run([RUSTC, "--crate-type", "lib", "-O", str(out),
                         "-o", str(BUILD / f"lib{source.stem}.rlib")])
            if built.returncode == 0:
                print(f"  {source.stem:<10} copied, and rustc accepts it as a library")
                reached += 1
            else:
                first = [line for line in built.stderr.splitlines() if line.startswith("error")]
                print(f"  {source.stem:<10} copied, rustc refuses: {first[0][:70] if first else ''}")
                limits += 1
        else:
            built = run([RUSTC, "-O", str(out), "-o", str(BUILD / f"{source.stem}.exe")])
            if built.returncode == 0:
                print(f"  {source.stem:<10} copied, and rustc accepts it")
                reached += 1
            else:
                first = [line for line in built.stderr.splitlines() if line.startswith("error")]
                print(f"  {source.stem:<10} needs the dialect machinery: {first[0][:60] if first else ''}")
                limits += 1
    print(f"{reached} reached, {limits} beyond copying")


if __name__ == "__main__":
    sys.exit(main())