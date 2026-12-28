# Chinese chess and international chess, with a computer opponent

The whole program is Rattle, 931 lines. One `main`, one `view`, one `on_click`, plus two move
generators and one shared minimax.

```powershell
cd TestDemos\games; python build.py
```

`build.py` uses the **self-hosting compiler** (`rust-backend/selfhost/tools/build/compiler.exe`) —
it is this project's own compiler, and using it on its own samples is the argument.

`rattlec` can compile it too: `--whole` switches off `antt nf`'s 1 MiB cut, and a 931-line
program goes through. Only `rattlec` has a window, so `--gui` goes through it:

    cd TestDemos\games; python build.py --gui

`--gui` runs `antt nf` twice and then `cargo build`; about ten minutes for this program. It
opens a window, but it is not a development loop.

Chinese original: [`README.md`](README.md).

The first run needs the compiler to exist:

```powershell
cd rust-backend\selfhost\tools; python bootstrap.py
```

## The interface

`view` draws one screen:

| Part | Control |
|---|---|
| title | `ui::heading`: "中国象棋" or "国际象棋" |
| hint | `ui::text`: "点棋子选中，再点目标格走子。电脑执黑。" |
| board | `ui::grid(9)` or `ui::grid(8)`, 90 or 64 `ui::cell`s |
| state | `ui::text`: "轮到红方"/"红方胜", or "轮到白方"/"白方胜" |

A cell's shade is `cell`'s third argument: `(column + row) % 2` picks light (0) or
dark (1), and the selected cell is 2. A piece is drawn as the cell's text
(`name(p)` / `cname(p)`).

`state[91]` chooses the game, `state[92]` is "finished", and the selected cell lives in
`s[12]`.

**Legal targets are marked.** Selecting a piece runs `targets` (`gen_all` plus `legal`) and
paints every square it may reach with shade 3, pale blue.

That is what exposed a real bug: `gen_chariot` called `slide(..., 0, 1)` once — **one
direction only**. Red sits on row 9, so down is off the board at once: neither red chariot
could move at all, and that is where `count_legal`'s 42 came from. With all four directions
it is 46, and the four are exactly the two steps of each red chariot. Counted by hand:
chariot 4, horse 4, elephant 2, advisor 2, general 1, cannon 24, soldier 5.

## Where the state lives

`state` is `[u32; 64]`, 2048 bits. The board uses the first 90 cells at 4 bits each:

```
cell i = bits (i % 8) * 4 of state[i / 8]
```

`get`/`put` are those two lines. 90 cells × 4 bits = 360 bits, which fits.

**The metadata goes after the board**, not on it:

| Cell | What |
|---|---|
| 0..89 | the board |
| 90 | the selected square (0 means none) |
| 91 | which game (0 xiangqi, 1 chess) |
| 92 | whether it is over |
| 93 | the move count |

The first version put the metadata in cells 13/14/15, which are **real board squares** (row 1,
columns 4/5/6). A piece moving there overwrote it. It is fixed by moving them to 90.

## Piece codes

0 is empty. Red/white are 1..7, black is 8..14, the k-th piece of a side differing by 7.

Xiangqi: `1 general 2 advisor 3 elephant 4 horse 5 chariot 6 cannon 7 soldier`
Chess: `1 king 2 queen 3 rook 4 bishop 5 knight 6 pawn`

## Moves

A move is one `u32`, `(from << 8) | to`, in an array of 256.

The seven xiangqi pieces:

| Piece | Rule | Function |
|---|---|---|
| general | one orthogonal step in the palace | `gen_general` / `in_palace` |
| advisor | one diagonal step in the palace | `gen_advisor` |
| elephant | two diagonal, blocked at the midpoint, never across the river | `gen_elephant` / `crossed` |
| horse | one orthogonal then one diagonal, blocked at the leg | `gen_horse` / `shift` |
| chariot | slides, stops at a piece | `slide` |
| cannon | slides to move, jumps exactly one piece to capture | `jump` |
| soldier | forward, and sideways once across the river | `gen_soldier` |

The six of chess:

| Piece | Rule |
|---|---|
| king | one step any direction |
| queen | slides eight ways |
| rook | four directions |
| bishop | four diagonal |
| knight | eight |
| pawn | one forward, two from the start, captures diagonally |

**Not done:** castling, en passant, and promotion (a pawn always promotes to a queen). Those do
not affect move generation itself, but they mean this is not a complete implementation of chess.

## Check

**Xiangqi** also needs the **generals may not face each other** rule: the same file with nothing
between them. That is not "a move can capture the general", it is a position that may not exist, so
`facing` checks it separately.

**Chess**: any opposing move whose target is the king.

`in_check` dispatches on `state[91]`. `legal` is "after this move I am not in check".

## The computer

Minimax with alpha-beta, depth 2, material only:

| Piece | Xiangqi | Chess |
|---|---|---|
| general/king | 10000 | 10000 |
| chariot | 900 | 500 |
| horse | 450 | 320 |
| cannon | 450 | — |
| elephant | 200 | 330 |
| advisor | 200 | — |
| queen | — | 900 |
| soldier/pawn | 100 | 100 |

Depth 2 is "I move, you see one reply" — enough not to hang pieces, a long way from playing. Deeper
is exponential: xiangqi opens with 42 moves, so depth 3 is 42 × 42 × 42 evaluations.

## Verification

`rust-backend/selfhost/tools/games.py` compiles the program, drives its functions from a Rust
harness, and checks three things:

```
xiangqi occupied=32 legal=42 reply_legal=1
chess   occupied=33 legal=20 reply_legal=1
xiangqi grids=1 cells=90
chess   grids=1 cells=64
```

- `occupied` is the piece count. Xiangqi 32, correct. Chess 33, because the count scans 128 cells
  and includes `state[91]`, the game marker; the board holds 32.
- `legal` is the number of legal moves in the starting position. **42 for xiangqi, 20 for chess**,
  both known values. Those are the hardest evidence in the chain: they cannot be guessed, and any
  fault in move generation changes them.
- `grids`/`cells` are the control stream `view` pushes: one grid, 90 cells and 64. That is what the
  shell draws.

## Not done

- no "check" notice, only whose turn it is
- no undo
- no difficulty setting
- chess uses letters (`K Q R B N P` white, `k q r b n p` black) rather than the Unicode pieces:
  `simhei.ttf`'s cmap has none of U+2654..U+265F, and they would draw as boxes. The letters are the
  standard notation and the font has them.