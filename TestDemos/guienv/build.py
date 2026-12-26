"""Build the workbench.

    python build.py

`guienv.rt` holds the whole thing: the entries, the run buttons and the output
pane. This drives the self-hosting compiler -- `rattlec` cannot take it, because
its `antt nf all_rust` output stops at 1 MiB -- and compiles what it prints,
with only the system-call shim left in Rust.

Products go to the repository's temp/guienv/.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/guienv
BACKEND = HERE.parent.parent / "rust-backend"
ROOT = BACKEND.parent
COMPILER = BACKEND / "selfhost/tools/build/compiler.exe"

sys.path.insert(0, str(BACKEND / "selfhost/tools"))
import wrap  # noqa: E402

OUT = ROOT / "temp/guienv"


def main() -> None:
    if not COMPILER.exists():
        raise SystemExit(
            f"no {COMPILER} -- run `python bootstrap.py` in rust-backend/selfhost/tools first"
        )
    source = (HERE / "guienv.rt").read_text(encoding="utf-8")
    done = subprocess.run([str(COMPILER), source], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise SystemExit(f"the compiler refused it: {done.stdout.strip()[:300]}")
    if "too many" in done.stdout:
        raise SystemExit(done.stdout.strip())
    OUT.mkdir(parents=True, exist_ok=True)
    wrap.build(done.stdout, OUT / "guienv.rs")
    print("built", OUT / "guienv.exe")


if __name__ == "__main__":
    sys.exit(main())