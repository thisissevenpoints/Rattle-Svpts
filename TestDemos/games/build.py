"""Build the two board games.

    python build.py

`games.rt` holds the whole thing: both move generators, the search, and the
drawing. This drives the self-hosting compiler -- `rattlec` cannot take it,
because its `antt nf all_rust` output stops at 1 MiB and this program is past
that -- and compiles what it prints, with only the system-call shim left in Rust.

Products go to the repository's temp/games/.
"""
import pathlib
import os
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/games
BACKEND = HERE.parent.parent / "rust-backend"
ROOT = BACKEND.parent
COMPILER = BACKEND / "selfhost/tools/build/compiler.exe"
RATTLEC = BACKEND / "rattlec/target/release/rattlec.exe"
# $RUSTC wins; otherwise whatever rustc is on PATH. A toolchain path is a
# machine, and the repository should not name one.
RUSTC = os.environ.get("RUSTC") or shutil.which("rustc") or "rustc"

sys.path.insert(0, str(BACKEND / "selfhost/tools"))
import wrap  # noqa: E402

OUT = ROOT / "temp/games"


def main() -> None:
    if "--gui" in sys.argv[1:]:
        # Only rattlec has a window: it builds the egui shell and opens it. The
        # self-hosting compiler emits a console program and stops there.
        done = subprocess.run([str(RATTLEC), str(HERE / "games.rt"), "--gui"],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        if done.returncode != 0:
            raise SystemExit(done.stdout.strip()[:2000] or done.stderr.strip()[:2000])
        print("the window is open")
        return
    if not COMPILER.exists():
        raise SystemExit(
            f"no {COMPILER} -- run `python bootstrap.py` in rust-backend/selfhost/tools first"
        )
    source = (HERE / "games.rt").read_text(encoding="utf-8")
    done = subprocess.run([str(COMPILER), source], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise SystemExit(f"the compiler refused it: {done.stdout.strip()[:300]}")
    if "too many" in done.stdout:
        raise SystemExit(done.stdout.strip())
    OUT.mkdir(parents=True, exist_ok=True)
    wrap.build(done.stdout, OUT / "games.rs")
    print("built", OUT / "games.exe")


if __name__ == "__main__":
    sys.exit(main())