"""Build the control gallery.

    python build.py            # builds the program; `main` is empty, it is UI
    python build.py --gui      # a window, with every control drawn

`gallery.rt` puts one of each of the sixteen controls on screen, so it is the
shortest way to see whether a new control reaches the window. This drives
`rattlec` directly: the program is small enough for the transpiler's own output,
and the binary it writes is what gets run.

The program itself prints nothing, because `main` is empty and the controls live
in `view`; the counts come from `wrap.tally`, which walks the same bytes in
Python, and `RATTLE_WINDOW_LOG=1` makes the window print the counts it parsed.

Products go to the repository's temp/gallery/.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/gallery
BACKEND = HERE.parent.parent / "rust-backend"
ROOT = BACKEND.parent
RATTLEC = BACKEND / "rattlec/target/release/rattlec.exe"

OUT = ROOT / "temp/gallery"


def main() -> None:
    if not RATTLEC.exists():
        raise SystemExit(
            f"no {RATTLEC} -- run `cargo build --release --offline` in "
            "rust-backend/rattlec first"
        )
    gui = "--gui" in sys.argv[1:]
    OUT.mkdir(parents=True, exist_ok=True)
    command = [str(RATTLEC), str(HERE / "gallery.rt")]
    if gui:
        # `--gui` builds a window project under temp/rattle-window/ and opens it.
        # The build status is checked now, so a window from an older program can
        # no longer be mistaken for this one.
        command.append("--gui")
    else:
        command += ["-o", str(OUT / "gallery.exe")]
    done = subprocess.run(command, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise SystemExit(done.stdout.strip()[:2000] or done.stderr.strip()[:2000])
    if gui:
        print("the window is open")
    else:
        print("built", OUT / "gallery.exe")


if __name__ == "__main__":
    sys.exit(main())