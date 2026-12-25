"""Bootstrap: build the compiler with itself, and check the two paths agree.

    stage 0  rattlec compiles compiler.rt      -> compiler.exe
    stage 1  compiler.exe compiles compiler.rt -> Rust -> rustc -> self.exe
    stage 2  self.exe compiles compiler.rt     -> Rust, which must equal stage 1

Then both paths compile expr.rt, and the programs they produce are run on the
same expressions and compared by the value they compute.

Everything is written to a build directory beside this script, so the run
leaves the tree as it found it apart from that directory.
"""
import pathlib
import subprocess
import sys

import compare
import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
SELFHOST = HERE.parent
RATTLEC = ROOT / "rust-backend/rattlec/target/debug/rattlec.exe"
BUILD = HERE / "build"


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)


def compile_with(driver, source: pathlib.Path, out: pathlib.Path) -> None:
    """Compile `source` with `driver`, which is either rattlec or the compiler."""
    if driver == RATTLEC:
        done = run([driver, source, "-o", out])
        if done.returncode != 0:
            raise SystemExit(f"rattlec failed on {source.name}:\n{done.stdout}{done.stderr}")
        return
    text = source.read_text(encoding="utf-8")
    done = run([driver, text])
    if done.returncode != 0:
        raise SystemExit(f"{driver.name} failed on {source.name}:\n{done.stdout}{done.stderr}")
    wrap.build(done.stdout, out)


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    compiler_rt = SELFHOST / "compiler.rt"
    expr_rt = SELFHOST / "expr.rt"

    stage0 = BUILD / "compiler.exe"
    compile_with(RATTLEC, compiler_rt, stage0)
    print("stage 0  rattlec        -> compiler.exe")

    stage1_rs = BUILD / "self.rs"
    stage1 = BUILD / "self.exe"
    compile_with(stage0, compiler_rt, stage1_rs)
    print("stage 1  compiler.exe   -> self.exe")

    again = run([stage1, compiler_rt.read_text(encoding="utf-8")]).stdout
    first = run([stage0, compiler_rt.read_text(encoding="utf-8")]).stdout
    if again != first:
        raise SystemExit("stage 2 differs from stage 1: the compiler is not a fixed point")
    print("stage 2  self.exe       -> identical output (fixed point)")

    expr_a = BUILD / "expr.exe"
    expr_b = BUILD / "expr_self.exe"
    compile_with(RATTLEC, expr_rt, expr_a)
    compile_with(stage1, expr_rt, BUILD / "expr_self.rs")
    print("both paths compiled expr.rt")

    compare.HERE = BUILD
    compare.main()


if __name__ == "__main__":
    sys.exit(main())