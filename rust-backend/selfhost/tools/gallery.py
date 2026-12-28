"""The control gallery, compiled by the self-built compiler.

`TestDemos/gallery/gallery.rt` puts one of each of the sixteen controls on
screen, and `wrap.tally` walks the stream `view` pushes, counting by kind. Every
control therefore has to come out the number of times the program draws it: one
that was never implemented, or whose kind byte does not match the shell's table,
shows up as a zero.

The window itself is egui, which needs cargo and a display. This checks the part
that does not need either, and the same bytes are what the shell parses -- the
window prints the counts it parsed with `RATTLE_WINDOW_LOG=1`, and they have to
agree with these.

    python gallery.py
"""
import pathlib
import subprocess
import sys

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
BUILD = HERE / "build"
SOURCE = ROOT / "TestDemos/gallery/gallery.rt"

# One of each control, as the program draws them. `selectable` is two because
# the gallery shows the unselected and the selected form side by side.
WANT = {
    "text": 37, "button": 8, "value": 23, "heading": 20, "check": 1,
    "slider": 1, "tile": 5, "grid": 1, "cell": 8, "separator": 21,
    "progress": 1, "scroll": 1, "scroll_end": 1, "link": 1, "spacer": 1,
    "selectable": 11, "input": 1, "text_input": 1, "select": 3,
    "select_end": 3, "heading2": 1, "heading3": 1, "table": 2,
    "row": 5, "tcell": 15, "table_end": 2, "tree": 3, "canvas": 1,
    "fill": 2, "line": 1, "mark": 1, "canvas_end": 1, "tcol": 3,
    "file_pick": 1, "hbox": 3, "end": 3, "rich": 5, "spacing": 2, "theme": 1,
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
        raise SystemExit(f"the compiler refused the gallery: {done.stdout.strip()[:120]}")

    counts = wrap.tally(done.stdout, BUILD / "gallery.rs")
    missing = [k for k in WANT if counts.get(k, 0) == 0]
    if missing:
        raise SystemExit(f"no {', '.join(missing)} in the stream at all")
    for key, want in WANT.items():
        if counts[key] != want:
            raise SystemExit(f"{key} is {counts[key]}, expected {want}")
    print(f"  gallery {len(WANT)} kinds, all as drawn")


if __name__ == "__main__":
    sys.exit(main())