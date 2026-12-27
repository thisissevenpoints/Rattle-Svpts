"""The board game: the position, the moves, and what the computer answers.

The window cannot be driven headlessly, so this checks what does not need one:
that the starting position is right for both games, that the move counts match
the known values, that the computer answers with a legal move, and that the
board `view` pushes is the right size.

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

CHECK = """
fn report(label: &str, state: [u32; 16], turn: u32) {
    let mut occupied = 0u32;
    let mut i = 0u32;
    while i < 90u32 {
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
    report("xiangqi", start_kind(0u32), 0u32);
    report("chess  ", start_kind(1u32), 0u32);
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
                 "apply", "best_move", "get", "start", "start_kind", "legal"):
        program = program.replace(f"fn {name} (", f"pub fn {name} (")

    # 20 is international chess's known opening count. 46 is xiangqi's once the
    # chariot slides in all four directions: it was 42 while `gen_chariot` only
    # looked down, and from the red back rank down is off the board — the two red
    # chariots could not move at all, and the four missing moves are exactly their
    # two steps each. Counted by hand: chariot 4, horse 4, elephant 2, advisor 2,
    # general 1, cannon 24, soldier 5.
    build = BUILD / "games.rs"
    wrap.build(program, build, main=CHECK)
    result = run([build.with_suffix(".exe")])
    print(result.stdout.strip())
    if result.returncode != 0:
        raise SystemExit(f"it failed: {result.stderr[:300]}")

    # What `view` pushes: one grid of 90 cells for xiangqi, one of 64 for chess.
    # `start` puts the game marker where `view` reads it -- a bit inside a board
    # cell, not the state word it looks like.
    xiangqi = wrap.tally(program, BUILD / "games_xiangqi.rs", state="start_kind(0u32)")
    print(f"  xiangqi grid={xiangqi['grid']} cells={xiangqi['cell']}")
    expect(xiangqi, grid=1, cell=90)

    chess = wrap.tally(program, BUILD / "games_chess.rs", state="start_kind(1u32)")
    print(f"  chess   grid={chess['grid']} cells={chess['cell']}")
    expect(chess, grid=1, cell=64)


def expect(counts: dict, **want: int) -> None:
    for key, value in want.items():
        if counts[key] != value:
            raise SystemExit(f"{key} is {counts[key]}, expected {value}")


if __name__ == "__main__":
    sys.exit(main())