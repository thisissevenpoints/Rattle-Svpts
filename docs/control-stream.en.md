# The control stream protocol

Chinese original: [`control-stream.md`](control-stream.md).

A Rattle program cannot call Win32, so the interface is **a byte stream**: the
program pushes controls into it and the shell parses and draws them. `rattlec` and
the self-hosting compiler produce **the same bytes** (the first through `ui::`, the
second by rewriting `ui::X` to `ctl_X`), so both paths open the same window.

## 1. Encoding

Each control is **one kind byte** followed by fixed-width arguments:

| Argument | Encoding |
|---|---|
| `text` | `u32` length (little-endian) then that many UTF-8 bytes |
| `id` / `number` / `width` | `u32`, little-endian |
| `colour` | `u32`, `0xRRGGBB` |
| `—` | no arguments |

**No nesting markers.** `grid`/`select`/`table`/`canvas` express containment by
"consuming the run of such-and-such that follows". The only paired markers are
`scroll`/`scroll_end`, and there is one level only.

## 2. The thirty-nine

| kind | `ui::` | arguments | what the shell draws |
|---|---|---|---|
| 0 | `text` | text | a line of plain text |
| 1 | `button` | text, id | a button |
| 2 | `value` | number | a line holding a number |
| 3 | `heading` | text | a first-level heading |
| 4 | `check` | text, id, checked | a checkbox |
| 5 | `slider` | text, id, now, top | a slider |
| 6 | `tile` | text, id, count | a tile; transparent when the count is 0 |
| 7 | `grid` | columns | begins a grid, takes the `cell`s that follow |
| 8 | `cell` | text, id, shade | one grid cell |
| 9 | `separator` | — | a rule |
| 10 | `progress` | now, top | a progress bar with a percentage |
| 11 | `scroll` | — | begins a scroll area (to `scroll_end`) |
| 12 | `scroll_end` | — | ends it |
| 13 | `link` | text, id | a transparent row |
| 14 | `spacer` | points | vertical blank space |
| 15 | `selectable` | text, id, selected | a row, highlighted when selected |
| 16 | `input` | text, id, value | a number box (drag to change) |
| 17 | `text_input` | text, id | a text box, Enter submits |
| 18 | `select` | title, id, current, style | a group of choices, takes the `selectable`s |
| 19 | `select_end` | — | ends a group |
| 20 | `heading2` | text | a second-level heading (18pt) |
| 21 | `heading3` | text | a third-level heading (15pt) |
| 22 | `table` | columns | begins a table, takes `tcol`/`row`/`tcell` |
| 23 | `row` | — | one table row |
| 24 | `tcell` | text | one table cell |
| 25 | `table_end` | — | ends the table |
| 26 | `tree` | text, id, depth, open | one line of a tree |
| 27 | `canvas` | width, height | begins a canvas, takes `fill`/`line`/`mark` |
| 28 | `fill` | x, y, w, h, colour | a filled rectangle |
| 29 | `line` | x0, y0, x1, y1, colour | a line |
| 30 | `mark` | x, y, text, colour | text at a point |
| 31 | `canvas_end` | — | ends the canvas |
| 32 | `tcol` | width | one table column's width |
| 33 | `file_pick` | text, id | a button that opens a file dialog |
| 34 | `hbox` | — | a horizontal container begins (may nest) |
| 35 | `end` | — | the container ends |
| 36 | `rich` | text, style, colour | text with emphasis and a colour |
| 37 | `spacing` | x, y | the spacing after this, in points |
| 38 | `theme` | background, accent | the panel and accent colours after this |

## 3. Container rules

| Container | What it takes | How it ends |
|---|---|---|
| `grid` (7) | the **contiguous** `cell`s (8) that follow | at the first thing that is not a `cell` |
| `select` (18) | the `selectable`s (15) that follow | at `select_end` (19) or a non-`selectable` |
| `table` (22) | `tcol` (32, first), then `row` (23) and `tcell` (24) | at `table_end` (25) |
| `canvas` (27) | `fill` (28), `line` (29), `mark` (30) | at `canvas_end` (31) |
| `scroll` (11) | up to its matching `scroll_end` (12) | one level only, no nesting |
| a run of `tile` (6) | tiles laid out side by side | at the first non-tile |

**In the implementation** `draw` skips a whole run at the top of its loop, so
`match` needs an empty arm for every container kind — or Rust reports a
non-exhaustive match.

## 4. Conventions

### A cell's shade

| Value | Meaning |
|---|---|
| 0 | light square (a board) |
| 1 | dark square |
| 2 | the selected square |
| 3 | a legal target |

`games.rt` draws a board with these four. `shade 3` came later: `view` originally
used only 0/1/2, so selecting did not show where a piece could go.

### A select's style

| Value | Drawn as |
|---|---|
| 0 | a drop-down (`ComboBox`); `current` is what shows while closed |
| 1 | a menu button (`menu_button`); `title` is the label on the button |
| 2 | a row of tabs (`selectable_label`); `current` decides which is lit |

### Canvas coordinates

**Logical coordinates.** The program draws in a space it chose (`canvas(260, 120)`
is 260×120) and the shell scales it to the width the panel gives. The same program
therefore works on a wide panel and a narrow one.

### A tree's depth

Fourteen points of indent a level. The arrow is ASCII `>` (closed) or `v` (open) —
egui's default font has no box-drawing glyphs, so `▸`/`▾` would draw as boxes.

**Opening and closing is state**, and the shell does not hold it. A click yields
`on_click(id)`; the program decides.

## 5. Events

| Channel | When | Arguments |
|---|---|---|
| `on_click(state, id)` | buttons, cells, links, selectable rows, a tree line, `file_pick`, a text box's Enter | `id` |
| `on_value(state, id, v)` | a slider, `input` | `id` and `v` |
| `on_key(state, key)` | a key press (listened to only when the program has one) | the key's number |
| `on_move(state, x, y)` | the pointer moved (listened to only when the program has one) | panel coordinates |
| `on_drag(state, x, y)` | a drag on a canvas | panel coordinates |
| none | everything else | — |

### Key numbers

**A printable key is its ASCII** (`b'q' as u32`), so a program can compare it against a
character it can see. The rest start at `0x100`:

| Value | Key | Value | Key |
|---|---|---|---|
| `0x100` | Enter | `0x106` | up |
| `0x101` | Escape | `0x107` | down |
| `0x102` | Tab | `0x108` | Delete |
| `0x103` | Backspace | `0x109` | Home |
| `0x104` | left | `0x10a` | End |
| `0x105` | right | `0x10b` / `0x10c` | PageUp / PageDown |

**One key a frame** (the first pressed). Two keys means two frames, which keeps the
shell's contract the same as every other callback.

`calculator.rt` types on the keyboard and folds every key back into `on_click`:

```rattle
fn on_key(state: [u32; 64], key: u32) -> [u32; 64] {
  if key >= 48u32 && key <= 57u32 { return on_click(state, key - 38u32); };
  ...
}
```

### Text input and the file picker share one channel

Neither is "a number", so neither goes through `on_value`:

1. on Enter (or when a file is chosen), the shell writes the contents into `INPUT`
   (a `pub static mut` in `program.rs`);
2. then calls `on_click(state, id)`;
3. the program reads with `sys::input_len()` and `sys::input_byte(i)`.

**Why not a string**: a Rattle `&str` is `RefStr { bytes: *const u8 }`, with **no
length**.

## 6. `state`

Always `[u32; 64]` — 256 bytes.

- **All** of the program's state lives there; `view` takes it and returns it, and
  the shell passes it back next frame.
- **The initial value**: a program may provide `fn start() -> [u32; 64]`, which the
  shell calls before the first `view`. Without one it starts from zeros (for a
  board, that is an empty board).
- `gallery.rt` keeps a point count in `state[0]` and a slider in `state[1]`;
  `calculator.rt` uses four cells for accumulator, operator, entry and digits;
  `games.rt` packs the board into the first 90 cells at 4 bits each.

## 7. Adding a kind

The walkthrough is [`adding-a-control.md`](adding-a-control.md). It touches **six
places**, and missing one means a piece is missing from the window with no error:

1. the `ui` crate in `template.antt` (pushes the stream)
2. `ctl_X` in `SHIM` (so the self-hosting compiler can emit it too)
3. a variant in the `Control` enum
4. a branch in `parse`
5. the drawing in `draw`
6. `KINDS` and `COUNTER` in `wrap.py` (and `render.py`)
