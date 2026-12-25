"""The GUI program, compiled by the self-built compiler.

`TestDemos/mahjong/mahjong_gui.rt` is the largest program here that uses the
most: strings, `&str`, arrays, the `ui::` controls and a `#![total]` attribute.
Both paths compile it, and this checks what it draws.

The window itself is egui, which needs cargo and a display. This checks the part
that does not: the program's `view` pushes a control stream, and the stream must
hold the heading and the buttons the program says it draws. The shell that turns
those bytes into widgets is the same one `rattlec` generates, so a stream that
parses the same way draws the same window.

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
RUSTC = "C:/Users/iamse/.rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe"

# A harness that draws one frame and reports what the program pushed.
CHECK = """
fn main() {
    let _ = view([0u32; 16]);
    let bytes = ui_take();
    let mut kinds = [0usize; 8];
    let mut at = 0usize;
    while at < bytes.len() {
        let kind = bytes[at] as usize;
        if kind < 8 { kinds[kind] += 1; }
        at += 1;
        if kind == 0 || kind == 3 {
            // a text or heading is a length and then that many bytes
            let mut n = 0usize;
            for i in 0..4 { n |= (bytes[at + i] as usize) << (8 * i); }
            at += 4 + n;
        } else if kind == 2 {
            // a value is one number
            at += 4;
        } else {
            // the rest start with a string, then their numbers
            let mut n = 0usize;
            for i in 0..4 { n |= (bytes[at + i] as usize) << (8 * i); }
            at += 4 + n;
            let numbers = if kind == 1 { 1 } else if kind == 4 { 2 } else if kind == 5 { 3 } else { 2 };
            at += numbers * 4;
        }
    }
    println!("text={} heading={} button={} value={} tile={}",
        kinds[0], kinds[3], kinds[1], kinds[2], kinds[6]);
}
"""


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
    program = done.stdout
    for name in ("view", "ui_take", "ui_clear"):
        program = program.replace(f"fn {name} (", f"pub fn {name} (")
    source = "use std::mem::MaybeUninit;\n" + wrap.shim() + "\n" + program + CHECK
    rs = BUILD / "gui.rs"
    rs.write_text(source, encoding="utf-8", newline="\n")
    built = run([RUSTC, "-O", str(rs), "-o", str(BUILD / "gui.exe")])
    if built.returncode != 0:
        first = [line for line in built.stderr.splitlines() if line.startswith("error")]
        raise SystemExit(f"rustc refused it: {first[0][:120] if first else built.stderr[:200]}")
    drawn = run([BUILD / "gui.exe"]).stdout.strip()
    print(f"  gui   {drawn}")
    # 34 tiles, one heading, two texts, one value, two buttons
    if drawn != "text=2 heading=1 button=2 value=1 tile=34":
        raise SystemExit(f"unexpected control stream: {drawn}")


if __name__ == "__main__":
    sys.exit(main())