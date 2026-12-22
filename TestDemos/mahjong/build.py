"""Build the riichi shanten CLI.

    python build.py

The detector is `mahjong.rt`: a Rattle function `shanten` over a 34-entry tile
count, plus the number of kongs. This script drives the transpiler (the same
front end and printer that `real.py` uses) to turn it into Rust, then compiles
that Rust together with `main.rs`, which does the command-line work.

The CLI is Rust because this transpiler's runtime has no I/O yet: an
`Intrinsic::system_call` prints as 0. The algorithm, the part with content, is
Rattle; the shell around it is a few dozen lines of Rust.

Products go to the repository's temp/mahjong/.
"""
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/mahjong
BACKEND = HERE.parent.parent / "rust-backend"
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))
import real  # noqa: E402

OUT = ROOT / "temp" / "mahjong"

ENTRY = "\npub fn shanten_entry(c: [u8; 34], k: u8) -> i32 { "
HEAD = "use std::mem::MaybeUninit;\n\n"


def main():
    source = (HERE / "mahjong.rt").read_text(encoding="utf-8")
    escaped = source.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    (BACKEND / "src" / "Real.antt").write_bytes(
        real.TEMPLATE.replace("__SOURCE__", escaped).encode("utf-8"))
    subprocess.run([str(real.ANTT), "check", str(BACKEND / "src" / "Real.antt")],
                   check=True, stdout=subprocess.DEVNULL)

    rust = real.nf("all_rust")
    if rust in ("none", "refused"):
        raise SystemExit("front end: " + str(real.nf_raw("refusal")))

    # The printer emits one function per Rattle function; find the one that is
    # `shanten`, and give it a stable name for the shell to call.
    m = re.search(r"pub fn (f[0-9]+)\(l[0-9]+: \[u8; 34\], l[0-9]+: u8\) -> i32", rust)
    if not m:
        raise SystemExit("the emitted Rust has no `fn([u8; 34], u8) -> i32`; "
                         "has the Rattle source changed?")
    shanten_fn = m.group(1)

    OUT.mkdir(parents=True, exist_ok=True)
    text = HEAD + rust + ENTRY + shanten_fn + "(c, k) }\n"
    (OUT / "shanten.rs").write_bytes(text.encode("utf-8"))

    shutil.copyfile(HERE / "main.rs", OUT / "main.rs")
    exe = OUT / "mahjong.exe"
    build = subprocess.run([str(real.RUSTC), "--edition", "2021", str(OUT / "main.rs"),
                            "-o", str(exe)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    if build.returncode != 0:
        raise SystemExit(build.stderr)
    print("built", exe)


if __name__ == "__main__":
    main()
