# gallery — the control gallery

Chinese original: [`README.md`](README.md).

One of each of the thirty-eight controls, all visible in one window. Its use is concrete: **when a
control is added, this is where it is seen to appear**. A control has to pass three gates, and
missing any one of them means it does not draw —

1. the `ui::` function pushes a kind byte and its arguments into the stream
   (`rattlec/template.antt`);
2. `rattlec`'s `parse` recognises that kind byte and turns it into a `Control`
   (`rattlec/src/main.rs`);
3. `draw` turns it into an egui widget.

Any of the three can be forgotten, and the symptom is the same every time: a piece is missing from
the window and nothing reports an error. So the point of this sample is not that it looks good, but
that it can be **counted**.

## Building

```powershell
cd TestDemos\gallery
python build.py             # temp/gallery/gallery.exe
python build.py --gui       # builds a window and opens it
```

Through `rattlec`: only it has a window, and `--gui` is it. 104 lines — `antt nf --whole`
has no trouble with it.

## The thirty-eight controls

The stream is a kind byte followed by fixed-width arguments; `text` is a u32 length and then the
bytes.

| kind | `ui::` | arguments |
|---|---|---|
| 0 | `text` | text |
| 1 | `button` | text, id |
| 2 | `value` | number |
| 3 | `heading` | text |
| 4 | `check` | text, id, checked |
| 5 | `slider` | text, id, now, top |
| 6 | `tile` | text, id, count |
| 7 | `grid` | columns |
| 8 | `cell` | text, id, shade |
| 9 | `separator` | — |
| 10 | `progress` | now, top |
| 11 | `scroll` | — |
| 12 | `scroll_end` | — |
| 13 | `link` | text, id |
| 14 | `spacer` | points |
| 15 | `selectable` | text, id, selected |
| 16 | `input` | text, id, value |
| 17 | `text_input` | text, id |
| 18 | `select` | title, id, current, style |
| 19 | `select_end` | — |
| 20 | `heading2` | text |
| 21 | `heading3` | text |
| 22 | `table` | columns |
| 23 | `row` | — |
| 24 | `tcell` | text |
| 25 | `table_end` | — |
| 26 | `tree` | text, id, depth, open |
| 27 | `canvas` | width, height |
| 28 | `fill` | x, y, w, h, colour |
| 29 | `line` | x0, y0, x1, y1, colour |
| 30 | `mark` | x, y, text, colour |
| 31 | `canvas_end` | — |
| 32 | `tcol` | width |
| 33 | `file_pick` | text, id |
| 34 | `hbox` | — |
| 35 | `end` | — |
| 36 | `rich` | text, style, colour |
| 37 | `spacing` | x, y |

**Containers**: `hbox`/`end` is the only pair that may nest (a horizontal run, and
an hbox may hold an hbox). `grid` consumes the `cell`s that follow, `select` the
`selectable`s up to `select_end`, `table` the `tcol`/`row`/`tcell`s up to
`table_end`, and `canvas` the `fill`/`line`/`mark`s up to `canvas_end`;
`scroll`/`scroll_end` wrap one scroll area with no nesting.

A `cell`'s shade is 0 light, 1 dark, 2 selected, 3 a legal target — the four a board needs.

## Checking it

It can be checked without a window, and what is checked is the **stream**:

```powershell
cd rust-backend\selfhost\tools
python gallery.py
```

`wrap.tally` walks the bytes `view` pushes and counts them by kind, and all thirty-seven numbers have to
equal what the program draws (`selectable` is 2, because the gallery shows the selected and
unselected forms side by side). A control that was never implemented, or whose kind byte does not
match, counts as zero.

The window's own numbers can be printed and compared:

```powershell
$env:RATTLE_WINDOW_LOG = "1"
python build.py --gui
```

It prints `window controls: [...]`, and the thirty-seven numbers have to agree with `gallery.py` digit
for digit. That agreement is what shows Python and Rust are reading the same bytes against the same
table of kinds.

## A known limit

The window's pixels cannot be captured. egui uses a flip-model swapchain, and both GDI's
`CopyFromScreen` and `PrintWindow(PW_RENDERFULLCONTENT)` return the desktop behind it — this
machine's desktop is a flat blue, so both captures came back as that same blue. That is a limit of
the API, not of the rendering; what can be checked is the stream and the state machine, not a
screenshot. To see it with your own eyes, `python build.py --gui`.
