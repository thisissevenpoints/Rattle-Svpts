"""The calculator, compiled by the self-built compiler.

Two things are checked. The stream `view` pushes has to hold the keypad -- sixteen
cells, the display, and the two separators around it -- and the arithmetic has to
hold for seven key sequences, driven straight into `on_click` because a window
cannot be pressed by a test.

The sequences live in `TestDemos/calculator/checks/keys.py`, which is run rather
than copied: it is the check that found the real bug, where `=` followed by an
operator folded `apply(acc, 0, 0)`, which is `0`, and threw the result away.

    python calculator.py
"""
import pathlib
import subprocess
import sys

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
BUILD = HERE / "build"
SOURCE = ROOT / "TestDemos/calculator/calculator.rt"
KEYS = ROOT / "TestDemos/calculator/checks/keys.py"

# The display, the heading, the keypad and its two separators. There is no
# `button` control: the keys are grid cells, so they are `cell` and not
# `button`, and the count is the fifteen keys plus the display cell.
WANT = {
    "heading": 3, "text": 5, "value": 5, "grid": 1, "cell": 16, "separator": 2,
}


def run(cmd):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def main() -> None:
    compiler = BUILD / "compiler.exe"
    if not compiler.exists():
        raise SystemExit(f"no {compiler} - run bootstrap.py first")
    if not SOURCE.exists():
        raise SystemExit(f"no {SOURCE}")
    done = run([compiler, SOURCE.read_text(encoding="utf-8")])
    if done.returncode != 0:
        raise SystemExit(f"the compiler refused the calculator: {done.stdout.strip()[:120]}")

    counts = wrap.tally(done.stdout, BUILD / "calculator.rs")
    for key, want in WANT.items():
        if counts[key] != want:
            raise SystemExit(f"{key} is {counts[key]}, expected {want}")

    if not KEYS.exists():
        raise SystemExit(f"no {KEYS}")
    done = run([sys.executable, str(KEYS)])
    if done.returncode != 0:
        raise SystemExit("the key sequences failed:\n" + done.stdout.strip()[:400])
    agreed = len([line for line in done.stdout.splitlines() if line.strip().startswith("ok")])
    print(f"  calculator {show(counts)}, {agreed} key sequences agree")


def show(counts: dict) -> str:
    return " ".join(f"{k}={counts[k]}" for k in ("heading", "value", "grid", "cell"))


if __name__ == "__main__":
    sys.exit(main())