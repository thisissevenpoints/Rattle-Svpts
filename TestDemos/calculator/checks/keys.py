"""What the calculator computes, without a window.

    python checks/keys.py

A window cannot be driven by a test, so the state machine is driven directly:
each key is an `on_click` with the id the keypad gave it, and the accumulator is
read back. This is the check that found a real bug — after `=`, pressing an
operator folded `apply(acc, 0, 0)`, which is `0`, and threw the result away.

The ids are the ones `view` puts on the keypad cells: 10..19 are the digits,
20 is `+`, 21 is `-`, 22 is `*`, 23 is `=`, 24 is `C`.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TOOLS = ROOT / 'rust-backend/selfhost/tools'
BUILD = HERE / 'build'
SOURCE = ROOT / 'TestDemos/calculator/calculator.rt'

sys.path.insert(0, str(TOOLS))
import wrap  # noqa: E402

# Each case is a key sequence and the accumulator it must leave.
CASES = [
    ("7 * 8 =", [17, 22, 18, 23], 56),
    ("12 + 30 =", [24, 11, 12, 20, 13, 10, 23], 42),
    ("9 - 4 =", [24, 19, 21, 14, 23], 5),
    ("6 * 7 = then * 6 =", [24, 16, 22, 17, 23, 22, 16, 23], 252),
    ("= with nothing typed keeps 0", [23], 0),
    ("C after a result", [24, 17, 22, 18, 23, 24], 0),
    ("12 + 3 =", [24, 11, 12, 20, 13, 23], 15),
]

HARNESS = """
fn main() {
    let mut s = [0u32; 64];
    %s
    println!("{} {}", s[0], s[2]);
}
"""


def keys(ids):
    return "\n    ".join(f"s = on_click(s, {i}u32);" for i in ids)


def main() -> int:
    BUILD.mkdir(exist_ok=True)
    compiler = TOOLS / 'build/compiler.exe'
    if not compiler.exists():
        raise SystemExit("no compiler.exe -- run bootstrap.py first")

    source = SOURCE.read_text(encoding='utf-8')
    done = subprocess.run([str(compiler), source], capture_output=True, text=True,
                          encoding='utf-8', errors='replace')
    if done.returncode != 0:
        raise SystemExit(f"the compiler refused it: {done.stderr.strip()[:200]}")

    program = done.stdout
    for name in ("on_click", "apply", "shown", "put2", "put4"):
        program = program.replace(f"fn {name} (", f"pub fn {name} (")

    failed = 0
    for name, ids, want in CASES:
        out = BUILD / "keys.rs"
        wrap.build(program, out, main=HARNESS % keys(ids))
        ran = subprocess.run([str(out.with_suffix(".exe"))], capture_output=True, text=True,
                             encoding='utf-8', errors='replace')
        acc = int(ran.stdout.split()[0])
        mark = "ok  " if acc == want else "FAIL"
        if acc != want:
            failed += 1
        print(f"  {mark} {name:32s} {acc:>10d}  (expected {want})")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())