# Adding a control

Chinese original: [`adding-a-control.md`](adding-a-control.md).

A control touches **six places**. Miss one and the symptom is always the same:
**a piece is missing from the window and nothing reports an error.**

The protocol itself is [`control-stream.md`](control-stream.md). This is about
doing it.

## 1. Where the six are

`input` (kind 16) is used as the example; adding it took a whole round.

| # | File | What changes |
|---|---|---|
| 1 | `rust-backend/rattlec/template.antt` | `pub fn input(...)` in the `ui` crate |
| 2 | `SHIM` in `rust-backend/rattlec/src/main.rs` | `ctl_input`, so the self-hosting compiler can emit it |
| 3 | the `Control` enum in the same file | one variant |
| 4 | `parse` in the same file | a branch for kind 16 |
| 5 | `draw` in the same file | the drawing |
| 6 | `rust-backend/selfhost/tools/wrap.py` | one entry in `KINDS`, one skip shape in `COUNTER`; `render.py` gets a parse and a drawing |

## 2. Step one: the `ui` crate in `template.antt`

The `ui` crate is one `text "..."`, with functions separated by `\\n` (**two
backslashes**, because `render()` rewrites `\\n` to `\n`).

```antt
pub fn input(s: &str, id: u32, v: u32) { push(16u8); unsafe { sys::ui_text(s) }; word(id); word(v); }
```

`push` pushes one kind byte, `word` one little-endian `u32`, `sys::ui_text` a text
with its length first.

**Three things that go wrong** (all stepped on):

1. **The separator needs two backslashes.** A single `\n` is read as a real
   newline, and antt says `this text has no closing quote on its line`.
2. **Elements of `files` need a comma between them**: `[ text "ui", text "basic" ]`.
3. **`[` needs a space after it**: `[ text "ui" ]`. Without it antt reads `[text`
   as one name.

**Rebuild rattlec after this.** `TEMPLATE` is `include_str!("../template.antt")`,
embedded at compile time. Skip the rebuild and the old template is what runs, so
the change appears not to work.

## 3. Step two: `ctl_X` in `SHIM`

`SHIM` is the system-call implementation, carried along by the self-hosting
compiler as a string.

```rust
fn ctl_input(s: &str, id: u32, v: u32) { unsafe { ui_push(16u8); } ctl_str(s); ctl_word(id); ctl_word(v); }
```

`ctl_str` writes the length then the bytes, `ctl_word` one `u32` — **byte for byte
what `ui::input` pushes**.

Then run `python gen_shim.py`; it turns `SHIM` into `SHIM_TEXT` in `compiler.rt`.
**Skip it and the self-hosting compiler cannot emit the new control.**

## 4. Steps three to five: `main.rs`

### The `Control` enum

```rust
/// A number box: its label, its id, and the value it shows. Changing it
/// reports through the same channel as a slider (`on_value`).
Input(String, u32, u32),
```

**Say in the comment which callback it reports through**, because there are only
two kinds and picking the wrong one is a silent failure.

### `parse`

```rust
16 => {
    let t = text(bytes, &mut at);
    let i = word(bytes, &mut at);
    let v = word(bytes, &mut at);
    out.push(Control::Input(t, i, v));
}
```

**The order of the arguments must match the order they are pushed in
`template.antt`.** This is the trap `mark` fell into: `mark(x, y, text, rgb)` was
written in `COUNTER` as "skip the text, then eight bytes", so `fill`, `line` and
`mark` all counted while `canvas_end` was 0 — the walk went wrong midway, every
later count shifted, and the numbers still looked almost right.

### `draw`

```rust
Control::Input(t, id, v) => {
    let mut val = v;
    let mut changed = false;
    ui.horizontal(|ui| {
        ui.label(t);
        changed = ui.add(egui::DragValue::new(&mut val)).changed();
    });
    if changed {
        *moved = Some((id, val));
    }
}
```

`moved` is `&mut Option<(u32, u32)>` — sliders and `input` travel this way, and
`update` calls `on_value`. **`draw` is a free function, so there is no `self`** and
it cannot change the state itself.

### Container kinds need one more thing

`grid`, `select`, `table` and `canvas` skip a whole run at the **top of the loop**,
so `match` **also needs an empty arm**:

```rust
// collected above, around the rows it wraps
Control::Table(_) => {}
```

**Miss this and Rust reports a non-exhaustive match.** It was missed twice
(`Select` and `Table`).

## 5. Step six: `wrap.py` and `render.py`

### `wrap.py`

```python
KINDS = (..., "input")

# in COUNTER, skip by argument shape:
15 | 16 => { skip_text(b, &mut at); at += 8; }   # text + two u32s
```

**`COUNTER` decides whether the Python side counts right.** Wrong, and the symptom
is the same as in `parse`: the numbers look nearly right, with the last few at 0.

### `render.py`

```python
elif kind == 16:                                  # input
    f = font(13)
    page.label(c[1])
    x = page.left + 150
    page.box(x, page.y, x + 170, page.y + 24, fill=(18, 18, 18), outline=LINE)
    page.d.text((x + 8, page.y + 5), str(c[3]), font=f, fill=(230, 230, 230))
    page.y += 30
```

The renderer is an **approximation** (real bytes, approximate layout) — enough to
see the structure.

## 6. The trap of two files

`SHIM` is in `program.rs`; `SHELL` (the window) is in `main.rs` — **two files**.

So anything `SHIM` provides to the shell must be `pub`, reached as `program::…`:

```rust
pub static mut INPUT: String = String::new();        // text input
pub unsafe fn pick_file() -> Option<String> { ... }  // the file picker
```

**Without `pub` you get `cannot find value` / `cannot find function`.** Twice now.

## 7. Verifying

With all six done, in this order:

```powershell
cd rust-backend\rattlec; cargo build --release --offline
cd ..\selfhost\tools
python gen_shim.py
python gallery.py           # did the new kind get counted? (add it to gallery.rt first)
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png
```

Then open the window:

```powershell
$env:RATTLE_WINDOW_LOG = "1"
cd TestDemos\gallery; python build.py --gui
```

The window prints `window controls: [...]`, and **the numbers must agree with
`wrap.tally` digit for digit**. That agreement is what proves Python and Rust are
reading the same bytes against the same table of kinds.

## 8. Adding it to the gallery

`gallery.rt` is the control gallery: one of each. A new control has to appear there
once, or `gallery.py` will not count it (and `WANT` will not mention it).

```powershell
# 1. add one line in gallery.rt's view
# 2. add the expected number to gallery.py's WANT
python gallery.py
```

A wrong `WANT` reports `X is N, expected M` outright, so there is nothing to guess.

## 9. A checklist

- [ ] `template.antt` uses `\\n` (two backslashes)
- [ ] `files` has commas between elements and a space after `[` (if you split files)
- [ ] `rattlec` rebuilt (`include_str!`)
- [ ] the `ctl_X` argument order matches `ui::x`
- [ ] `gen_shim.py` run
- [ ] the `Control` variant added
- [ ] the `parse` branch pushes in the same order
- [ ] `draw` draws it
- [ ] container kinds: an empty arm in `match`
- [ ] `KINDS` and `COUNTER` in `wrap.py`
- [ ] `parse` and the drawing in `render.py`
- [ ] `gallery.rt` and `WANT` in `gallery.py`
- [ ] the window's numbers agree with `wrap.tally` digit for digit
