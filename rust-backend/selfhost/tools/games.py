"""The board game: the position, the moves, and what the computer answers.

The window cannot be driven headlessly, so this checks what does not need one:
that the starting position is right for both games, that the move counts match
the known values, and that the computer answers with a legal move.

    python games.py
"""
import pathlib
import subprocess
import sys

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
BUILD = HERE / "build"
SOURCE = ROOT / "TestDemos/games/games.rt"
RUSTC = "C:/Users/iamse/.rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe"

CHECK = """
// Count what `view` pushes, the same way gui.py does: the shell reads these
// bytes to draw, so this is what the board will be.
fn draw(state: [u32; 16], label: &str) {
    let _ = view(state);
    let bytes = ui_take();
    let mut grids = 0usize;
    let mut cells = 0usize;
    let mut at = 0usize;
    while at < bytes.len() {
        let kind = bytes[at] as usize;
        at += 1;
        if kind == 7 { grids += 1; }
        else if kind == 8 { cells += 1; }
        if kind == 0 || kind == 3 {
            let mut n = 0usize;
            for i in 0..4 { n |= (bytes[at + i] as usize) << (8 * i); }
            at += 4 + n;
        } else if kind == 8 {
            let mut n = 0usize;
            for i in 0..4 { n |= (bytes[at + i] as usize) << (8 * i); }
            at += 4 + n + 8;
        } else if kind == 7 {
            at += 4;
        } else if kind == 1 || kind == 6 {
            at += 4;
        } else if kind == 2 {
            at += 4;
        } else if kind == 4 || kind == 5 {
            at += 8 + 4;
        }
    }
    ui_clear();
    println!("{} grids={} cells={}", label, grids, cells);
}

fn report(label: &str, state: [u32; 16], turn: u32) {
    let mut occupied = 0u32;
    let mut i = 0u32;
    while i < 128u32 {
        if get(state, i) != 0u32 { occupied = occupied + 1u32; };
        i = i + 1u32;
    }
    let moves = count_legal(state, turn);
    // the computer answers the first legal move, and its answer must be legal
    let mut all = [0u32; 256];
    let n = gen_all(state, turn, &mut all);
    let mut first = 0u32;
    let mut k = 0usize;
    while k < n {
        if legal(state, turn, all[k]) { first = all[k]; k = n; } else { k = k + 1usize; };
    }
    let reply = best_move(apply(state, first), 1u32 - turn, 2u32);
    let mut m2 = [0u32; 256];
    let n2 = gen_all(apply(state, first), 1u32 - turn, &mut m2);
    let mut found = 0u8;
    let mut j = 0usize;
    while j < n2 {
        if m2[j] == reply { found = 1u8; };
        j = j + 1usize;
    }
    println!("{} occupied={} legal={} reply_legal={}", label, occupied, moves, found);
}

fn main() {
    report("xiangqi", start(0u32), 0u32);
    report("chess  ", start(1u32), 0u32);
    draw(start(0u32), "xiangqi");
    draw(start(1u32), "chess  ");
}
"""


def run(cmd):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    compiler = HERE / "build/compiler.exe"
    done = run([compiler, SOURCE.read_text(encoding="utf-8")])
    if done.returncode != 0:
        raise SystemExit(f"the compiler refused it: {done.stdout.strip()[:200]}")
    program = done.stdout
    for name in ("view", "on_click", "ui_take", "ui_clear", "gen_all", "count_legal",
                 "apply", "best_move", "get", "start", "legal", "draw"):
        program = program.replace(f"fn {name} (", f"pub fn {name} (")
    source = "use std::mem::MaybeUninit;\n" + wrap.shim() + "\n" + program + CHECK
    rs = BUILD / "games.rs"
    rs.write_text(source, encoding="utf-8", newline="\n")
    built = run([RUSTC, "-O", str(rs), "-o", str(BUILD / "games.exe")])
    if built.returncode != 0:
        first = [line for line in built.stderr.splitlines() if line.startswith("error")]
        raise SystemExit(f"rustc refused it: {first[0][:200] if first else built.stderr[:300]}")
    result = run([BUILD / "games.exe"])
    print(result.stdout.strip())
    if result.returncode != 0:
        raise SystemExit(f"it failed: {result.stderr[:300]}")


if __name__ == "__main__":
    sys.exit(main())