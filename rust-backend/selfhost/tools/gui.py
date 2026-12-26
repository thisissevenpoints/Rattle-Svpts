"""The GUI program, compiled by the self-built compiler.

`TestDemos/mahjong/mahjong_gui.rt` is the largest program here that uses the
most: strings, `&str`, arrays, the `ui::` controls and a `#![total]` attribute.
Both paths compile it, and this checks what it draws.

The window itself is egui, which needs cargo and a display. This checks the part
that does not: the program's `view` pushes a control stream, and the stream must
hold the heading, the tiles and the buttons the program says it draws. The shell
that turns those bytes into widgets is the same one `rattlec` generates, so a
stream that parses the same way draws the same window.

    python gui.py
"""
import pathlib
import subprocess
import sys

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
BUILD = HERE / "build"
SOURCE = ROOT / "TestDemos/mahjong/mahjong_gui.rt"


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
        raise SystemExit(f"the compiler refused the gui: {done.stdout.strip()[:120]}")

    counts = wrap.tally(done.stdout, BUILD / "gui.rs")
    print(f"  gui   {show(counts)}")
    # 34 tiles, one heading, two texts, one value, two buttons
    expect(counts, text=2, heading=1, button=2, value=1, tile=34)


def show(counts: dict) -> str:
    return " ".join(f"{k}={counts[k]}" for k in ("text", "heading", "button", "value", "tile"))


def expect(counts: dict, **want: int) -> None:
    for key, value in want.items():
        if counts[key] != value:
            raise SystemExit(f"{key} is {counts[key]}, expected {value}")


if __name__ == "__main__":
    sys.exit(main())