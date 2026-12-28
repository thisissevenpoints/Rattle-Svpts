# Architecture

Chinese original: [`architecture.md`](architecture.md).

## 1. The whole picture

```
        Rattle source (.rt)
              │
              │  ┌────────────────────────────────────────────────┐
              ├─▶│ rattlec          through the real front end      │
              │  │   AnTT front end ─▶ MIR ─▶ Rust printer ─▶ rustc │
              │  │   (AnTT/)          │      (src/Rust.antt)       │
              │  └────────────────────┼────────────────────────────┘
              │                       │
              │  ┌────────────────────┼────────────────────────────┐
              └─▶│ compiler.rt        │  self-hosted: a Rattle    │
                 │   lex, then rewrite token by token ──▶ rustc   │
                 └────────────────────────────────────────────────┘

        view(state) ──pushes──▶ control stream (bytes) ──▶ egui shell ──▶ window
        on_click(state, id) ◀── an id
        on_value(state, id, v) ◀── a number
        on_key(state, key) ◀── a key number
        on_move(state, x, y) ◀── the pointer
        on_drag(state, x, y) ◀── a drag on a canvas
```

**Two compilation paths** (both produce a native binary) and **one interface
path** (which produces a window).

## 2. Components

| Component | Where | Written in | What it does |
|---|---|---|---|
| Rattle | `Rattle/` | upstream | the language, its semantics and reference implementation |
| AnTT | `AnTT/` | upstream, ported to Windows locally | front end: parsing, eight checks, MIR |
| the printer | `rust-backend/src/Rust.antt` | local | MIR → Rust |
| `rattlec` | `rust-backend/rattlec/` | local | those three steps as one command |
| self-hosting compiler | `rust-backend/selfhost/compiler.rt` | local | a Rattle compiler written in Rattle |
| the window shell | `SHELL` in `rust-backend/rattlec/src/main.rs` | local | control stream → egui window |
| the renderer | `rust-backend/selfhost/tools/render.py` | local | control stream → PNG (approximate layout) |
| test programs | `TestDemos/` | local | one real-purpose program each |

**The two upstream trees are subtrees** (Apache-2.0); changes go in their own
commits and are recorded in `CHANGELOG.md`.

## 3. Three paths

### 1. `rattlec input.rt -o out.exe`

```
rattlec ─▶ writes temp/rattlec/src/Real.antt (the program mounted in four crates)
        ─▶ antt check        (eight checks)
        ─▶ antt nf --whole all_rust
        ─▶ rustc
        ─▶ out.exe
```

- **Input**: one `.rt` file.
- **Front end**: the real one (`AnTT/`), so types, names and exhaustiveness are
  checked by it.
- **Ceiling**: `antt nf` cuts its output at 1 MiB by default, so `all_rust` must
  add `--whole`.
- **Template**: mounts only `core`, `alloc`, `mystd` and `ui`. A real Rattle
  program uses `Vec`/`Result`/`String`, which are not here.

### 2. `compiler.exe input.rt -o out.exe "rustc -O out.rs -o out.exe"`

```
compiler.rt ─▶ read the file
             ─▶ lex
             ─▶ rewrite token by token (drop use, drop #![...], sys::x → rattle_x,
                                          ui::X → ctl_X, &str → &'static str,
                                          fn main → rattle_main)
             ─▶ write shim + program + wrapper
             ─▶ run that rustc command
```

- **No type checking.** It checks only whether a called name is in this file and
  whether the arity matches.
- **It compiles itself**: rattlec compiles it, it compiles itself, and every
  generation produces byte-identical Rust.
- **Its product is larger than rattlec's** (it carries the whole shim).

### 3. `rattlec input.rt --gui`

```
rattlec ─▶ emit (as in path 1)
        ─▶ writes temp/rattle-window/: Cargo.toml, src/main.rs (the shell), src/program.rs
        ─▶ cargo build --release --offline
        ─▶ spawns target/release/rattle-window.exe
```

- **Only `rattlec` has a window.** The self-hosting compiler produces a console
  program and stops there.
- **`view(state) -> state`** pushes the control stream; `on_click`, `on_value`,
  `on_key`, `on_move` and `on_drag` receive events.
- **The shell is egui**, using winit for the window and glow/wgpu to draw — no
  WebView, no HTML.
- **`start()`** (optional) supplies the initial state. Without it the window
  starts from zeros.

## 4. The interface path

```
program                    control stream (kind byte and fixed arguments)      shell
──────────────────────────────────────────────────────────────────────────────────
ui::heading("x")   ──▶    03 <len> x                                    ──▶  ui.heading
ui::button("b", 1) ──▶    01 <len> b <u32>                              ──▶  ui.button
ui::grid(9)        ──▶    07 <u32>                                   ─┐
ui::cell("7",1,0)  ──▶    08 <len> 7 <u32> <u32>                       ├▶ Grid
...（every cell after a grid belongs to it）                          ─┘
ui::canvas(260,120)──▶   1b <u32> <u32>                                ─┐
ui::fill(...)      ──▶    1c <5 u32>                                   ├▶ Painter
ui::canvas_end()   ──▶    1f                                            ─┘
```

- **The protocol** is [`control-stream.md`](control-stream.md). There are 39 kinds.
- **`state`** is `[u32; 16]`. All of the program's state lives there.
- **Five callbacks**: `on_click` (an id), `on_value` (an id and a number), `on_key`
  (a key number), `on_move` / `on_drag` (panel coordinates). **All optional** — a
  program that does not provide one is never asked.
- **Text input**: on Enter the shell writes the text into `INPUT` and calls
  `on_click(id)`; the program reads it with `sys::input_len()` / `sys::input_byte(i)`.
- **The file picker** uses the same `INPUT` channel.

**Why a control stream rather than calling the GUI directly**: a Rattle program
runs in a plain Rattle environment with no Win32 to call. The stream is the only
interface that both paths (`rattlec` and the self-hosting compiler) can speak.

## 5. How it is checked

Each component has an **independent** way to check it:

| Component | How |
|---|---|
| the transpiler | `run_tests.py` (16 MIR programs), `verify.py` (five gates including Miri), `matrix/` (38) |
| `rattlec` | it can compile `compiler.rt`, and the product runs |
| the self-hosting compiler | compiles itself byte-identically; `corpus.py` throws 720 files at it |
| the control stream | `wrap.tally` (counts in Python) against `RATTLE_WINDOW_LOG` (counts in Rust) |
| the layout | `render.py` draws the stream to a PNG |
| algorithms | a second algorithm (`crosscheck.py`, `keys.py`) |

**This rule came from a mistake**: `mahjong` was once declared to have a printer
defect, and all three claims were wrong (section 6 of `CHANGELOG.md`).

## 6. Known gaps

1. **Memory, not a crash**: a full elaboration of `compiler.rt` needs ~9 GB of commit. This machine has no
   page file and 9 GB of commit free. **Fixed**: `antt-platform`'s `CHUNK` went
   from 4 MB to 1 MB, and `bootstrap.py` is green. Section 25 of `CHANGELOG.md`.
2. **The real library does not fit**: `antt nf` over all of `core` runs out of
   commit memory.
3. **The self-hosting compiler has no types or name resolution**: 558 corpus
   files do not compile.
4. **`rattlec`'s template has four crates.**
5. **A pointer cannot be walked** (`Mir.further`'s bound), so arguments are read
   by index.
