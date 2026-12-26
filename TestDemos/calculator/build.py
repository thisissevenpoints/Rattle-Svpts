"""Build the calculator.

    python build.py            # builds the program; `main` is empty, it is UI
    python build.py --gui      # a window, with the keys and the display

`calculator.rt` keeps its accumulator, the pending operator and the number being
typed in `state`, and draws a keypad of fifteen buttons. `checks/keys.py` walks
seven key sequences through the same state machine without opening a window,
which is how the arithmetic is checked.

Products go to the repository's temp/calculator/.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/calculator
BACKEND = HERE.parent.parent / "rust-backend"
ROOT = BACKEND.parent
RATTLEC = BACKEND / "rattlec/target/release/rattlec.exe"

OUT = ROOT / "temp/calculator"


def main() -> None:
    if not RATTLEC.exists():
        raise SystemExit(
            f"no {RATTLEC} -- run `cargo build --release --offline` in "
            "rust-backend/rattlec first"
        )
    gui = "--gui" in sys.argv[1:]
    OUT.mkdir(parents=True, exist_ok=True)
    command = [str(RATTLEC), str(HERE / "calculator.rt")]
    if gui:
        command.append("--gui")
    else:
        command += ["-o", str(OUT / "calculator.exe")]
    done = subprocess.run(command, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise SystemExit(done.stdout.strip()[:2000] or done.stderr.strip()[:2000])
    if gui:
        print("the window is open")
    else:
        print("built", OUT / "calculator.exe")


if __name__ == "__main__":
    sys.exit(main())