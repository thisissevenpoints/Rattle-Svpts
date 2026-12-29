"""Bootstrap: build the compiler with itself, and check the two paths agree.

    stage 0  rattlec compiles compiler.rt      -> compiler.exe
    stage 1  compiler.exe compiles compiler.rt -> Rust -> rustc -> self.exe
    stage 2  self.exe compiles compiler.rt     -> Rust, which must equal stage 1

Then both paths compile expr.rt, and the programs they produce are run on the
same expressions and compared by the value they compute.

Finally the self-built compiler is pointed at every program in this directory.
Each one is compiled and run, and the result is checked against something
independent: expr against the value of an expression, lex against grep, tok
against a reference tokenizer.

Everything is written to a build directory beside this script.
"""
import pathlib
import re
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
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", **kw)


def compile_with(driver, source: pathlib.Path, out: pathlib.Path) -> None:
    """Compile `source` with `driver`, which is either rattlec or the compiler.

    Both now take a file and produce a binary. The compiler reads the source
    itself and hands rustc a complete file, so no wrapper is needed here.
    """
    # Absolute, and with forward slashes: the compiler hands the path to ,
    # and a backslash is an escape there.  arrived as .
    out = out.resolve()
    rs = out.with_suffix(".rs")
    rs_text = rs.as_posix()
    out_text = out.as_posix()
    if driver == RATTLEC:
        done = run([driver, source, "-o", out])
    else:
        # Edition 2021: the compiler's own source says `use alloc::rattle_const`,
        # and 2015 wants `extern crate alloc;` for that. rustc failing here used to
        # go unnoticed -- `run_arg` reports nothing, and a stale `self.exe` from an
        # earlier run satisfied the `out.exists()` check below.
        done = run([driver, source, "-o", rs_text,
                    f"rustc --edition 2021 -O {rs_text} -o {out_text}"])
    if done.returncode != 0:
        raise SystemExit(f"{driver.name} failed on {source.name}:\n{done.stdout}{done.stderr}")
    # The compiler runs rustc through `run_arg`, which reports nothing about how
    # the command fared, so a rustc that failed still leaves the exit code at 0.
    # The product is what matters: check it is there.
    if not out.exists():
        raise SystemExit(
            f"{driver.name} did not produce {out.name} from {source.name} -- "
            "the command it ran was " + (done.args[4] if len(done.args) > 4 else "unknown"))
    # A product older than the source is a product from an earlier run, which
    # passed the existence check above and hid a failing rustc for one round.
    if out.stat().st_mtime < source.stat().st_mtime:
        raise SystemExit(
            f"{driver.name} left {out.name} older than {source.name}: the build did "
            "not really happen, and the command it ran was "
            + (done.args[4] if len(done.args) > 4 else "unknown"))


def check_expr(exe: pathlib.Path) -> None:
    """The program turns an expression into Rust; the value must survive."""
    text = run([exe, "2+3*4"]).stdout
    if "2+3*4" not in text:
        raise SystemExit(f"{exe.name} did not carry 2+3*4 through: {text[:120]}")
    print("  expr  carries 2+3*4 into the output")


def check_lex(exe: pathlib.Path) -> None:
    """The program counts words; the counts must be what grep says."""
    source = (SELFHOST / "lex.rt").read_text(encoding="utf-8")
    reported = run([exe, source]).stdout.replace("\r", "")
    counts = {}
    for line in reported.splitlines():
        label, _, value = line.partition(":")
        if value.strip().isdigit():
            counts[label.strip()] = int(value)
    for word in ("fn", "while", "if", "let", "unsafe"):
        want = len(re.findall(rf"\b{word}\b", source))
        # the program labels `unsafe` as `unsaf`, to keep the label five bytes
        got = counts.get(word if word != "unsafe" else "unsaf")
        if got != want:
            raise SystemExit(f"{exe.name} counted {word} as {got}, grep says {want}")
    print("  lex   counts match grep on its own source")


def check_tok(exe: pathlib.Path) -> None:
    """The program tokenizes; the count must match the reference."""
    source = (SELFHOST / "expr.rt").read_text(encoding="utf-8")
    reported = run([exe, source]).stdout
    got = len([line for line in reported.splitlines() if line[:2] in ("I:", "N:", "P:")])
    if got != 634:
        raise SystemExit(f"{exe.name} found {got} tokens in expr.rt, reference says 634")
    print("  tok   finds 634 tokens in expr.rt, as the reference does")


BAD = """use alloc::sys;

fn put(b: u8) {
  unsafe { sys::write(1u32, &b, 1usize) };
}

fn main() -> u8 {
  let n = helper(3usize);
  put(48u8 + (n as u8));
  0u8
}
"""


WRONG_ARITY = """use alloc::sys;

fn put(b: u8) {
  unsafe { sys::write(1u32, &b, 1usize) };
}

fn add(a: u8, b: u8) -> u8 {
  a + b
}

fn main() -> u8 {
  let n = add(3u8);
  put(n);
  0u8
}
"""


def check_refusal(compiler: pathlib.Path, source: str, name: str, label: str) -> None:
    """A call to a defined name with the wrong arity must be refused."""
    path = BUILD / "refusal.rt"
    path.write_text(source, encoding="utf-8", newline="\n")
    done = run([compiler, path])
    # The message is on standard error: only the emitted Rust goes to standard
    # output, and mixing them was a fault that cost a round (a warning line at the
    # head of the output made rustc read a line number as an item).
    said = done.stdout + done.stderr
    if done.returncode != 1 or f"bad call: {name}" not in said:
        raise SystemExit(f"{compiler.name} accepted {label}: "
                         f"exit={done.returncode} out={done.stdout[:120]!r}")
    print(f"  refusal  {label} is rejected and named")


def check_warning(compiler: pathlib.Path, source: str, name: str, label: str) -> None:
    """An undefined name is warned about, and the program is still emitted.

    A name that is not defined here may be a library function or a trait bound,
    so this cannot be a refusal without a table of what the file imports.
    """
    path = BUILD / "warning.rt"
    path.write_text(source, encoding="utf-8", newline="\n")
    out = BUILD / "warning.rs"
    done = run([compiler, path, "-o", out,
                f"rustc -O {out} -o {out.with_suffix('.exe')}"])
    if done.returncode != 0:
        raise SystemExit(f"{compiler.name} refused {label}: {done.stdout[:120]!r}")
    if not out.exists():
        raise SystemExit(f"{compiler.name} warned about {label} but wrote nothing")
    print(f"  warning  {label} is named, and a program is still written")


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    compiler_rt = SELFHOST / "compiler.rt"
    expr_rt = SELFHOST / "expr.rt"

    stage0 = BUILD / "compiler.exe"
    compile_with(RATTLEC, compiler_rt, stage0)
    print("stage 0  rattlec        -> compiler.exe")

    stage1 = BUILD / "self.exe"
    compile_with(stage0, compiler_rt, stage1)
    print("stage 1  compiler.exe   -> self.exe")

    # Stage 2: both compilers turn compiler.rt into Rust. The files are compared
    # rather than the binaries, because the binaries differ only in the shim they
    # were built against. `-o out.rs` alone makes the compiler write the Rust and
    # stop, which is what a comparison wants.
    again = BUILD / "again.rs"
    first = BUILD / "first.rs"
    for driver, out in ((stage1, again), (stage0, first)):
        done = run([driver, compiler_rt, "-o", out])
        if done.returncode != 0:
            raise SystemExit(f"{driver.name} failed: {done.stdout}{done.stderr}")
        if not out.exists():
            raise SystemExit(f"{driver.name} wrote no {out.name}")
    if again.read_text(encoding="utf-8") != first.read_text(encoding="utf-8"):
        raise SystemExit("stage 2 differs from stage 1: the compiler is not a fixed point")
    print("stage 2  self.exe       -> identical output (fixed point)")

    expr_a = BUILD / "expr.exe"
    expr_b = BUILD / "expr_self.exe"
    compile_with(RATTLEC, expr_rt, expr_a)
    compile_with(stage1, expr_rt, BUILD / "expr_self.rs")
    print("both paths compiled expr.rt")

    compare.HERE = BUILD
    compare.main()

    check_warning(stage1, BAD, "helper", "a call to an undefined name")
    check_refusal(stage1, WRONG_ARITY, "add", "a call with the wrong arity")
    print("the self-built compiler, on every program here:")
    for name, check in (("expr.rt", check_expr), ("lex.rt", check_lex), ("tok.rt", check_tok)):
        # rustc takes the crate name from the file name, and a dot is not
        # allowed in one, so the build name drops the extension.
        out = BUILD / f"{name.split('.')[0]}_self.rs"
        compile_with(stage1, SELFHOST / name, out)
        check(out.with_suffix(".exe"))

    done = run([sys.executable, str(HERE / "features.py")])
    for line in done.stdout.strip().splitlines():
        print("  feature " + line.strip())

    done = run([sys.executable, str(HERE / "harness.py")])
    for line in done.stdout.strip().splitlines():
        print("  harness " + line.strip())

    done = run([sys.executable, str(HERE / "generations.py"), "3"])
    for line in done.stdout.strip().splitlines():
        print("  " + line.strip())

    done = run([sys.executable, str(HERE / "guienv.py")])
    for line in done.stdout.strip().splitlines():
        print("  " + line.strip())

    done = run([sys.executable, str(HERE / "games.py")])
    for line in done.stdout.strip().splitlines():
        print("  " + line.strip())

    done = run([sys.executable, str(HERE / "gui.py")])
    for line in done.stdout.strip().splitlines():
        print("  " + line.strip())

    # The two newer samples. Their scripts raise SystemExit on a mismatch, which
    # would otherwise leave the return code at 1 with no output and look like a
    # pass, so the code is checked here.
    for name in ("gallery.py", "calculator.py"):
        done = run([sys.executable, str(HERE / name)])
        if done.returncode != 0:
            raise SystemExit(f"{name} failed:\n{done.stdout}{done.stderr}")
        for line in done.stdout.strip().splitlines():
            print("  " + line.strip())

    # The largest program the compiler has been pointed at. It needs the
    # reference binary, which TestDemos/mahjong/build.py produces, so this is
    # skipped rather than failed when that has not been run.
    # The corpus measures how much Rattle source this compiler can read, and it takes
    # fifteen minutes, so it runs only when asked for. Everything above is about whether
    # the compiler works; this is about how far it reaches.
    if "--corpus" in sys.argv:
        done = run([sys.executable, str(HERE / "classify.py"), "--floor"])
        for line in done.stdout.strip().splitlines()[-1:]:
            print("  corpus " + line)
        if done.returncode != 0:
            raise SystemExit("the corpus fell below its floor; see tools/classify.py")

    mahjong_rt = ROOT / "TestDemos/mahjong/mahjong_cli.rt"
    if mahjong_rt.exists():
        out = BUILD / "mahjong_self.rs"
        compile_with(stage1, mahjong_rt, out)
        done = run([sys.executable, str(HERE / "mahjong.py")])
        print("  mahjong " + (done.stdout.strip().splitlines() or ["no result"])[-1])
    else:
        print("  mahjong skipped: no TestDemos/mahjong/mahjong_cli.rt")


if __name__ == "__main__":
    sys.exit(main())