# calculator

Chinese original: [`README.md`](README.md).

Addition, subtraction and multiplication, all in u32. The reason this program exists is that **a
control can really drive state**: the mahjong and board programs only read, the workbench writes a
selected entry, and here every press changes four cells — so whether the callback actually hands
`state` back is visible at once.

## State

`state` is `[u32; 64]`, and only the first four cells are used.

| Cell | What it holds |
|---|---|
| `state[0]` | the accumulator |
| `state[1]` | the pending operator (0 none, 1 add, 2 subtract, 3 multiply) |
| `state[2]` | the number being typed |
| `state[3]` | whether that number has any digits yet (0 none, 1 yes) |

`shown` decides what is displayed: the entry while `state[3]` is 1, otherwise the accumulator.

## Keys

The keypad is a `grid` of four columns with 16 `cell`s: fifteen keys and one blank.

| id | key |
|---|---|
| 10..19 | digits 0..9 (the id minus 10 is the digit) |
| 20 | `+` |
| 21 | `-` |
| 22 | `*` |
| 23 | `=` |
| 24 | `C` |

An operator or `=` only folds the previous one when a number was really typed (`state[3] == 1`);
otherwise the accumulator is left alone. That rule is required, and the reason is below.

## Building

```powershell
cd TestDemos\calculator
python build.py             # temp/calculator/calculator.exe
python build.py --gui       # builds a window and opens it
```

Through `rattlec`: only it has a window, and `--gui` is it. 118 lines — `antt nf --whole`
has no trouble with it.

## Checking it

A window cannot be pressed by a test, so the arithmetic is driven straight into the state machine:

```powershell
python checks\keys.py
```

`checks/keys.py` hands seven key sequences to `on_click` one key at a time (using the table of ids
above) and reads the accumulator back. All seven pass:

```
ok   7 * 8 =                              56  (expected 56)
ok   12 + 30 =                            42  (expected 42)
ok   9 - 4 =                               5  (expected 5)
ok   6 * 7 = then * 6 =                  252  (expected 252)
ok   = with nothing typed keeps 0          0  (expected 0)
ok   C after a result                      0  (expected 0)
ok   12 + 3 =                             15  (expected 15)
```

That path found a **real bug**: after `=`, the entry is empty, and the old code still called
`apply(acc, 0, 0)`, which is `0`, and threw the result away. The fix is to fold only when
`state[3] == 1`, in both the operator and the `=` branch. That is the value of checking by another
path: the window looked right, because nobody presses `=` and then `*`.

`rust-backend/selfhost/tools/calculator.py` also counts the control stream — `heading` 3, `value` 5,
`grid` 1, `cell` 16, `separator` 2 — and runs those same seven sequences.

## A known limit

Subtraction wraps on u32: `3 - 5` is 4294967294. That is recorded, not a bug — signed results would
need i32, and `state` is `[u32; 64]`.

The window's pixels cannot be captured either, for the same reason as `gallery` (a flip-model
swapchain, which GDI cannot read).
