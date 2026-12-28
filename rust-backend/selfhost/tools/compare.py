"""Compare the two paths end to end.

Both paths compile the same compiler source, expr.rt, and produce a program
that turns an expression into Rust. The programs are then run on the same
expressions, their output is built, and the exit code -- the value of the
expression -- must agree.

    rattlec  ->  expr.exe        (the front end does the compiling)
    compiler.exe -> expr_self.exe (the Rattle compiler does the compiling)

expr.exe is a complete program and builds as it stands. The self-hosting
compiler emits the program on its own, so the shim and the wrapper go round it.
"""
import pathlib
import os
import shutil
import subprocess

import wrap

# $RUSTC wins; otherwise whatever rustc is on PATH. A toolchain path is a
# machine, and the repository should not name one.
RUSTC = os.environ.get("RUSTC") or shutil.which("rustc") or "rustc"
HERE = pathlib.Path(__file__).resolve().parent

CASES = ["2+3*4", "(1+2)*(3+4)", "10-3-2", "100-1", "7", "1+2+3+4", "8/2+1", "(5)",
         "20-3*4", "((1+2)*(3+4))-5"]


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def value_of(source: str, tag: str) -> int:
    rs = HERE / f"cmp_{tag}.rs"
    exe = HERE / f"cmp_{tag}.exe"
    rs.write_text(source, encoding="utf-8", newline="\n")
    built = run([RUSTC, "-O", str(rs), "-o", str(exe)])
    if built.returncode != 0:
        print(built.stderr[:400])
        return -99
    return run([str(exe)]).returncode


def main() -> None:
    ok = bad = 0
    for case in CASES:
        a = run([str(HERE / "expr.exe"), case]).stdout
        b = run([str(HERE / "expr_self.exe"), case]).stdout
        va = value_of(a, "a")
        vb = value_of(b, "b")
        want = eval(case.replace("/", "//"))
        if va == vb == want:
            ok += 1
        else:
            bad += 1
            print(f"  MISMATCH {case!r}: rattlec={va} selfhost={vb} want={want}")
    print(f"{ok} agree, {bad} differ")


if __name__ == "__main__":
    main()