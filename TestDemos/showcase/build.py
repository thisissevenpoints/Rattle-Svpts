"""Build the dashboard.

    python build.py            # builds the program; `main` is empty, it is UI
    python build.py --gui      # a window with the dashboard drawn

`showcase.rt` arranges the controls into a real interface — a navigation column
beside a content area, with a canvas, a table and every kind of input. It is the
sample to copy when starting something new.

This drives `rattlec` directly: the program is small enough for the transpiler's
own output, and the binary it writes is what gets run.

Products go to the repository's temp/showcase/.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/showcase
BACKEND = HERE.parent.parent / "rust-backend"
ROOT = BACKEND.parent
RATTLEC = BACKEND / "rattlec/target/release/rattlec.exe"

OUT = ROOT / "temp/showcase"


def main() -> None:
    if not RATTLEC.exists():
        raise SystemExit(
            f"no {RATTLEC} -- run `cargo build --release --offline` in "
            "rust-backend/rattlec first"
        )
    gui = "--gui" in sys.argv[1:]
    OUT.mkdir(parents=True, exist_ok=True)
    command = [str(RATTLEC), str(HERE / "showcase.rt")]
    if gui:
        command.append("--gui")
    else:
        command += ["-o", str(OUT / "showcase.exe")]
    done = subprocess.run(command, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise SystemExit(done.stdout.strip()[:2000] or done.stderr.strip()[:2000])
    if gui:
        print("the window is open")
    else:
        print("built", OUT / "showcase.exe")


if __name__ == "__main__":
    sys.exit(main())