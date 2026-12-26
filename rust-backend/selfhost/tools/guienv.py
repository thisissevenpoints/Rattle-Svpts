"""What the workbench draws, without opening a window.

    python guienv.py

The shell reads the control stream that `view` pushes, so counting the kinds in
it is what the window will show. `wrap.tally` does the counting; this says what
the workbench should push in each state.

Two states are checked, because they are different: with nothing selected there
is no run button and no detail, and with one selected both appear. A program
that drew the same thing either way would pass a single-state check.
"""
import pathlib
import subprocess
import sys

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
BUILD = HERE / "build"
SOURCE = ROOT / "TestDemos/guienv/guienv.rt"


def run(cmd):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


RUN = """
fn main() {
    // Entry 4 is the MIR corpus: run it and check that something came back.
    let mut s = [0u32; 16];
    s = on_click(s, 4u32);
    s = on_click(s, 100u32);
    let n = unsafe { rattle_run_lines() };
    println!("lines={}", n);
    if n < 2usize {
        println!("FAILED: the command produced too little");
    }
}
"""


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    compiler = HERE / "build/compiler.exe"
    if not compiler.exists():
        raise SystemExit("no compiler.exe -- run bootstrap.py first")
    done = run([compiler, SOURCE.read_text(encoding="utf-8")])
    if done.returncode != 0:
        raise SystemExit(f"the compiler refused it: {done.stdout.strip()[:200]}")

    empty = wrap.tally(done.stdout, BUILD / "guienv_empty.rs")
    print(f"  guienv unselected  {show(empty)}")
    # heading "workbench", the instruction, nine entry buttons, the "pick one" line
    expect(empty, text=2, heading=1, button=9)

    # Running a command: entry 4 is the MIR corpus, and its output must come back.
    #  is the selected entry, one-based, and 100 is the run button.
    run_program = done.stdout
    for name in ("on_click", "command", "runnable"):
        run_program = run_program.replace(f"fn {name} (", f"pub fn {name} (")
    wrap.build(run_program, BUILD / "guienv_run.rs", main=RUN)
    ran = run([BUILD / "guienv_run.exe"])
    print(f"  guienv run         {ran.stdout.strip().splitlines()[0]}")
    if "FAILED" in ran.stdout:
        raise SystemExit(ran.stdout.strip())

    # state[0] is the selected entry, one-based; 4 is the MIR corpus
    picked = wrap.tally(done.stdout, BUILD / "guienv_picked.rs",
                        state="[4u32, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]")
    print(f"  guienv selected    {show(picked)}")
    # the nine entries, plus the run button; the heading and detail replace the
    # instruction, so there are two headings and two texts
    expect(picked, text=2, heading=2, button=10)


def show(counts: dict) -> str:
    return " ".join(f"{k}={counts[k]}" for k in ("text", "heading", "button", "value"))


def expect(counts: dict, **want: int) -> None:
    for key, value in want.items():
        if counts[key] != value:
            raise SystemExit(f"{key} is {counts[key]}, expected {value}")


if __name__ == "__main__":
    sys.exit(main())