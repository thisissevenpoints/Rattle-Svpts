# Troubleshooting

Chinese original: [`troubleshooting.md`](troubleshooting.md).

Look up by **what you see**. Each entry gives the cause, the fix, and which round
of `CHANGELOG.md` it came from.

## 1. Compiling and the front end

### `rattlec: ...\antt.exe failed:` with nothing after it

**Cause**: the child **crashed**. A crash writes no stderr, and the old `run()`
put only stderr into the message.

**Fix**: the exit code is reported now. `0xC0000005` is a segfault, not a refusal.

**Today**: that is exactly what `antt nf` does on `compiler.rt` (section 23); see
item 2 below.

### `antt.exe failed with code Some(-1073741819)`

**Cause**: `0xC0000005` = ACCESS_VIOLATION. `antt nf` segfaults.

**Known trigger**: `compiler.rt`, at `--memory-limit` of 4 GiB and above; at 3 GiB
and below it cleanly reports `ResourceLimit`. This machine has no page file and
9 GB of commit free, while `antt` reserves a great deal of commit.

**Fix**:
- add a page file (most direct);
- or look at antt's allocation-failure path;
- or reduce compiler.rt's computation (least certain).

### `antt: this text has no closing quote on its line`

**Cause**: the `ui` crate in `template.antt` separates functions with a **single**
`\n`. antt's `text "..."` does not span lines, so the literal ends mid-line.

**Fix**: use `\\n` (two backslashes). `render()` rewrites that to `\n`.

### `Parse: expected ')' here, found ']' (note: '[text' was read as one name)`

**Cause**: how `files` is written. `[text` was read as one name.

**Fix**: `[` needs a space after it — `[ text "ui" ]`; elements need a comma —
`[ text "ui", text "basic" ]`.

### `0 declaration(s) admitted ... stopped before the end of the file`

**Cause**: there is a **more specific** error on the line above.

**Fix**: look up one line for `Parse:` or `NoModule:`.

### `NoModule: ... has no project file`

**Cause**: the file is not inside a project (`antt-project.json` is not in a
folder at or above it).

**Fix**: put it under `temp/rattlec/src/`, or run from inside the project folder.

### `nothing visible has this name`

**Cause**: the front end's refusals **carry no position**. It may be a misspelled
name, an undefined function, or a missing `fn main() -> u8`.

**Fix**: bisect. Delete half, see whether it still complains. That is the only
reliable method.

## 2. The window

### `rattlec: the window did not build:` followed by compile errors

**Cause**: `--gui`'s `cargo build` failed.

**Fix**: read cargo's errors. **Note**: this check was added later — before that,
a failed build went ahead and spawned the previous round's `rattle-window.exe`, so
the window opened but was not the current program (section 16).

### The window is open but shows the old program

**Cause**: the same (failed build plus spawning a stale exe). **Fixed.**

**Fix**: update past the fix; if it persists, delete `temp/rattle-window/target/`
and retry.

### A piece of the window is missing and nothing reports an error

**Cause**: one of the six places was missed when a control was added. **Most
often**: a container kind without an empty arm in `match` (that is a Rust error,
not silent); the truly silent one is a wrong argument order in `wrap.py`'s
`COUNTER`.

**Fix**:
- `python gallery.py` — does it get counted?
- `python render.py ...` — is it drawn?
- `$env:RATTLE_WINDOW_LOG = "1"` and open the window — do the thirty-seven numbers
  match `wrap.tally`?

### Half the interface is missing, with nothing reported

**Cause**: an `hbox` without its `end` (or one `end` too many). The shell pairs them;
with no match it reads to the end of the stream, and every control after it is eaten
into that container and drawn indented in a corner.

**Fix**: the number of `hbox` and `end` must be equal. `gallery.py` counts both and
reports `hbox is N, expected M` when they differ.

### The window's pixels cannot be captured

**Cause**: egui draws through a flip-model swapchain, so GDI's `CopyFromScreen`
and `PrintWindow(PW_RENDERFULLCONTENT)` both return the desktop behind it.

**Fix**:
- for numbers: `RATTLE_WINDOW_LOG=1` makes the window print its parsed counts;
- for a picture: `python render.py ...` (approximate layout);
- for real pixels: DXGI Desktop Duplication (not done).

## 3. `wrap.py` and the renderer

### `gallery.py` says `X is N, expected M`

**Cause**: the count of that control changed in `gallery.rt` and `WANT` did not
follow.

**Fix**: update `WANT`. The number is what `render.py` prints.

### The numbers look almost right, with the last few at 0

**Cause**: an argument order or length in `COUNTER` is wrong, so the walk went
astray midway.

**Example**: `mark(x, y, text, rgb)` written as "skip the text first", so `fill`,
`line` and `mark` all counted while `canvas_end` was 0.

**Fix**: check every arm of `COUNTER` against `parse`.

### `render.py` says `no such file`

**Cause**: the source path does not exist.

**Fix**: use an absolute path, or run from the repository root:

```powershell
cd D:\simpletasks\anthropic-repos
python rust-backend\selfhost\tools\render.py TestDemos\gallery\gallery.rt out.png
```

## 4. Across files

### `cannot find value INPUT in this scope` / `cannot find function pick_file`

**Cause**: `SHIM` is in `program.rs`; `SHELL` (the window) is in `main.rs` — **two
files**.

**Fix**: mark it `pub` in `SHIM`, and write `program::INPUT` / `program::pick_file()`
on the shell side.

## 5. Rust compilation

### `non-exhaustive patterns: Control::Y not covered`

**Cause**: a container kind (`grid`/`select`/`table`/`canvas`) is skipped as a run
at the top of `draw`'s loop, but `match` **also needs an empty arm**.

**Fix**: add `Control::Y(..) => {}`.

### `expected Id, found u32` (egui's `data_mut`)

**Cause**: the `id` in `ui.data_mut(|d| d.get_temp::<String>(id))` is a `u32`.

**Fix**: `egui::Id::new(id)`.

## 6. Performance and resources

### `--gui` takes ten minutes

**Cause**: every `--gui` runs `antt nf` twice (`emit` plus `emit_names`) and then
`cargo build`. `games.rt` (931 lines) measured about ten minutes.

**Fix**: none. It is **correct but not a development loop**. Use `render.py` to see
the interface quickly.

### `bootstrap.py` used to stop at `gen 0`

**Cause**: see item 2 above (`antt nf` segfaults).

**Fix**: the other steps are unaffected — with the older `compiler.exe`,
`gallery.py`, `games.py` and the rest still pass. For the real fix, see section 23
of `CHANGELOG.md`.

### `antt nf` reports `ResourceLimit`

**Cause**: `--memory-limit` is too small.

**Fix**: raise it; but at 4 GiB and above this machine segfaults (item 2). That is
the deadlock, and why it does not run now.
