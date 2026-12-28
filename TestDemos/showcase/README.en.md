# showcase

Chinese original: [`README.md`](README.md).

A dashboard: a navigation column on the left, a content area on the right (canvas,
metrics table, a set of inputs).

**This is a sample of what it looks like, not a test.** `gallery` has one of each
control and exists to confirm a control reaches the window; `showcase` arranges them
into something that looks like an interface, to show what they look like **together**.

## What it shows

| Capability | Where |
|---|---|
| **Nested layout** | the left and right columns are two levels of `hbox` |
| **Canvas drawing** | the five bars in the waveform, drawn with `fill` (height from the counter) |
| **Table** | the metrics area, three columns with widths |
| **Rich text** | the title (bold + colour), the grey note at the bottom |
| **Input** | a number box, a slider, a text input |
| **Selectable rows** | the four in the navigation |
| **Progress bar** | the bottom |

## It is alive

Clicking any button advances the frame counter, and **the bars grow and shrink with
it** (the height is `(i * 37 + tick * 13) % 72`). Dragging "阈值" changes the number,
dragging "灵敏度" advances the progress.

## Running it

```powershell
cd TestDemos\showcase
python build.py --gui
```

Opens a 900×720 native window. **The left and right columns really are side by side** —
the rendered picture has a vertical page and can only show nesting by indenting, so it
cannot show the real side-by-side.

## Copying it

`view` is a pure function: take `state`, push the control stream once, hand `state`
back. Every interaction goes through `on_click` / `on_value` / `on_key` / `on_move` /
`on_drag`, which change `state`, and then the shell redraws.

```rattle
fn view(state: [u32; 64]) -> [u32; 64] {
  let tick = state[0];

  ui::rich("标题", 1u32, 6737151u32);      // bold + colour
  ui::hbox();                              // left column
    ui::heading2("导航");
    ui::selectable("总览", 1u32, 1u32);     // text, id, selected
  ui::end();
  ui::hbox();                              // right column
    ui::canvas(272u32, 88u32);
      ui::fill(x, y, w, h, 4886745u32);    // a filled rectangle
    ui::canvas_end();
  ui::end();
  state
}
```

## Notes

- **`state` is 64 `u32`s** (256 bytes). Enough for a program whose state fits on one
  screen; a state as large as a document still does not, and then the answer is for the
  program to allocate and keep a handle in `state`.
- **There are no "components".** To reuse a piece of interface, write a function that
  takes `state` and returns `state`.
- The rendered picture (`render.py`) is an **approximation**: a vertical page cannot lay
  out sideways, so an hbox's contents are indented. For pixel-level effects, open the
  window.
