"""How many generations the compiler stays the same.

The bootstrap checks two: rattlec builds the compiler, the compiler builds
itself, and the second generation gives the same text. That is a fixed point of
one step. A compiler that drifted -- say, by renaming a name it introduces on
each pass -- would still pass two generations and fail the third.

This runs as many generations as asked and requires every one to be byte-identical
to the first. Each generation is compiled from the previous generation's output,
so generation N is a program that was produced by generation N-1, which was
produced by N-2, and so on back to rattlec.

    python generations.py [count]
"""
import pathlib
import subprocess
import sys

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
SELFHOST = HERE.parent
BUILD = HERE / "build" / "generations"
RATTLEC = ROOT / "rust-backend/rattlec/target/debug/rattlec.exe"


def run(cmd):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    BUILD.mkdir(parents=True, exist_ok=True)
    source = (SELFHOST / "compiler.rt").read_text(encoding="utf-8")

    # generation 0 is built by rattlec
    first = BUILD / "gen0.exe"
    done = run([RATTLEC, SELFHOST / "compiler.rt", "-o", first])
    if done.returncode != 0:
        raise SystemExit(f"rattlec failed: {done.stdout}{done.stderr}")
    print(f"gen 0  rattlec            {first.stat().st_size:>8} bytes")

    # each generation compiles compiler.rt and the output becomes the next
    text = run([first, source]).stdout
    baseline = text
    for generation in range(1, count + 1):
        out = BUILD / f"gen{generation}.rs"
        out.write_text(text, encoding="utf-8", newline="\n")
        wrap.build(text, BUILD / f"gen{generation}.rs")
        exe = BUILD / f"gen{generation}.exe"
        if not exe.exists():
            raise SystemExit(f"generation {generation} did not build")
        again = run([exe, source]).stdout
        same = "identical" if again == baseline else "DIFFERS"
        print(f"gen {generation}  compiled by gen {generation - 1}  {exe.stat().st_size:>8} bytes  output {same}")
        if again != baseline:
            raise SystemExit(f"generation {generation} drifted from generation 1")
        text = again
    print(f"{count} generations, every one byte-identical to the first")


if __name__ == "__main__":
    sys.exit(main())