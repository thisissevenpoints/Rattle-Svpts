# Rattle-Svpts

A fork of [`anthropics/rattle`](https://github.com/anthropics/rattle) (upstream
`3237c1496bb7566637d2bacf51c67d8c984d4e56`). The fork only records where it came from; the
contents are organised as **a local working copy**, not following the upstream monorepo layout.

Every local change against upstream — the AnTT Windows port, eight fixes, and the new
`rust-backend/`, `rattlec` and the self-hosting compiler `selfhost/` — is listed item by item in
[`CHANGELOG.md`](CHANGELOG.md) ([English](CHANGELOG.en.md)). The commit history of
each of the four projects is preserved in this repository.

## Documentation

Look up by **what you want to do**:

| Document | When to read it |
|---|---|
| [`CONTRIBUTING.en.md`](CONTRIBUTING.en.md) | **changing code**: environment, building, checking, commit rules, what will block you |
| [`docs/architecture.en.md`](docs/architecture.en.md) | **understanding the whole**: five components, three paths, how it is checked |
| [`docs/control-stream.en.md`](docs/control-stream.en.md) | **adding a control or adjusting the interface**: the 36 kinds, container rules, events |
| [`docs/adding-a-control.en.md`](docs/adding-a-control.en.md) | **really adding one**: the six places, with a checklist |
| [`docs/troubleshooting.en.md`](docs/troubleshooting.en.md) | **stuck**: symptom → cause → fix |
| [`ROADMAP.en.md`](ROADMAP.en.md) | **wanting direction**: what is incomplete, what is worth doing, what is not |
| [`CHANGELOG.en.md`](CHANGELOG.en.md) | what changed against upstream (item by item, 23 sections) |
| [`rust-backend/README.en.md`](rust-backend/README.en.md) | the transpiler: the printer, the verification chain, differences from upstream |
| [`rust-backend/selfhost/README.en.md`](rust-backend/selfhost/README.en.md) | the self-hosting compiler: lexing, rewriting, system calls |
| [`TestDemos/README.en.md`](TestDemos/README.en.md) | the test subprojects |

Chinese original: [`README.md`](README.md).

```
Rattle-Svpts/
├── Rattle/         contents of rattle/   (upstream subtree + local fixes)
├── AnTT/           contents of antt/     (upstream subtree + Windows port + local fixes)
├── rust-backend/   new: MIR → Rust transpiler, and the self-hosting compiler selfhost/
├── GuiEnv/         new: a native window (egui), the graphical interface for this environment
├── TestDemos/      test subprojects (one directory each, level with the components)
│   ├── mahjong/        riichi shanten detector (the whole program is Rattle)
│   ├── games/          Chinese chess and international chess, with a computer opponent
│   ├── guienv/         the workbench
│   ├── gallery/        the control gallery (one of each of thirty-eight controls)
│   └── calculator/     a calculator
├── DevTools/       tool scripts (upstream unpacking, syncing)
├── skills/         upstream skills/
├── temp/           build products and intermediates (not committed, ignored by .gitignore)
├── Legacy/         upstream legacy: the root README / AGENTS / NOTICE, and x86-model/
│   └── x86-model/      contents of x86-model/ (upstream subtree, the Lean + AnTT model of x86 and Linux)
├── CHANGELOG.md    every local change against upstream
└── LICENSE         the upstream Apache-2.0 licence
```

`DevTools/` and `TestDemos/` are products of this reorganisation: tool scripts no longer sit
scattered in each component root (`sync.ps1` moved from the top level into `DevTools/`, and
one-off diagnostic scripts were deleted after use rather than committed), and test subprojects
no longer live inside `rust-backend/` (`mahjong/` moved to `TestDemos/`, level with the four
components).

## temp/ — build products and intermediates

All build products are collected under `temp/` at the repository root, so nothing is left in the
source tree:

| Location | Contents |
|---|---|
| `temp/antt/` | AnTT's cargo products (`antt.exe` is in `temp/antt/debug/`). Set by `target-dir` in `AnTT/.cargo/config.toml` |
| `temp/rattle/` | Rattle's x86 build tree (not built yet, empty) |
| `temp/mahjong/` | products of `TestDemos/mahjong` (`mahjong.exe`, `main.rs`) |
| `temp/gallery/` | products of `TestDemos/gallery` |
| `temp/calculator/` | products of `TestDemos/calculator` |
| `temp/rattle-window/` | the window project `--gui` builds (cargo's products) |
| `temp/rust-backend/out/` | `.rs` and `.exe` produced by `real.py` / `verify.py` / `run_tests.py` / `matrix/run.py` |
| `temp/rust-backend/miri/` | Miri's build products. `rust-backend/miri/target` is a junction to it, because cargo-miri's runner hard-codes `<workspace>/target` |

`temp/` is entirely ignored by `.gitignore`.

## Quick start

From nothing to a first native window. The first step is the slow one (`antt` has
to be built); everything after it is seconds.

```powershell
# 1. the front end (once)
cd AnTT; cargo build -p antt

# 2. the transpiler (once)
cd ..\rust-backend\rattlec; cargo build --release --offline

# 3. a native window
cd ..\..\TestDemos\gallery; python build.py --gui
```

**Seeing all 34 controls in the window means the whole chain works**: Rattle
source → AnTT front end → MIR → Rust → rustc → exe, and the control stream → the
egui shell.

Just a picture, no window:

```powershell
cd rust-backend\selfhost\tools
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png
```

Just console programs:

```powershell
cd TestDemos\games; python build.py     # Chinese and international chess
cd TestDemos\mahjong; python build.py; python checks\crosscheck.py   # riichi shanten
```

## Running rust-backend

```powershell
cd rust-backend
python run_tests.py       # 16/16   the MIR corpus
python verify.py          # 9/9     five gates, Miri included
cd matrix; python run.py  # 38/38   one program per feature
```

Or use `rattlec` for one command from source to exe:

```powershell
cd rust-backend/rattlec; cargo build --offline
cd ..\selfhost\tools; python bootstrap.py
rattlec.exe input.rt -o output.exe
```

`bootstrap.py` is all green now (it used to stop at `gen 0` on a segfault; the
cause was the size of a committed chunk, section 25 of `CHANGELOG.md`). `rattlec input.rt -o output.exe` is unaffected.

It needs `antt.exe` (built from `AnTT`) and `rustc`. Intermediate files go under `build/` beside
the output (the AnTT project, the generated Rust), with mount paths written as absolute paths in
`build/src/antt-project.json`.

## The self-hosting compiler

`rust-backend/selfhost/` holds `compiler.rt`, a Rattle compiler written in Rattle. It emits a
native binary directly — it writes the complete `.rs` and runs rustc itself, no Python — and it
compiles itself, every generation after the first producing byte-identical Rust. Its documentation is
[`rust-backend/selfhost/README.md`](rust-backend/selfhost/README.md)
([English](rust-backend/selfhost/README.en.md)).

```powershell
cd rust-backend/selfhost/tools; python bootstrap.py
```

## Running the test programs

Two real programs, each built on its own:

```powershell
cd TestDemos\mahjong;    python build.py; python checks\crosscheck.py   # 23/23
cd TestDemos\games;      python build.py                                 # Chinese and international chess
cd TestDemos\gallery;    python build.py --gui                            # the control gallery
cd TestDemos\calculator; python build.py --gui                            # the calculator
```

`mahjong` is a riichi shanten detector; `games` is Chinese chess and international chess
with a computer opponent, move generation and minimax both in Rattle; `gallery` is the control
gallery; `calculator` is a calculator. See
[`TestDemos/README.md`](TestDemos/README.md).

## The graphical interface

`GuiEnv` is a native window (egui/eframe) that puts this environment in one interface:

```powershell
cd GuiEnv; cargo build --release --offline
.\target\release\guienv.exe
```

A directory tree on the left, a description and a run entry for the selected item on the right.
Selecting `mahjong` gives a graphical shanten panel (click tiles to add them, the shanten count
shows). Its algorithm is an **independent implementation** that cross-checks the Rattle detector.

Any program under `TestDemos/` can also open a window of its own, without going through `GuiEnv`:

```powershell
cd TestDemos\mahjong;    python build.py --gui     # the shanten panel (mahjong_gui.rt)
cd TestDemos\games;      python build.py --gui     # the board
cd TestDemos\guienv;     python build.py --gui     # the workbench
cd TestDemos\gallery;    python build.py --gui     # thirty-eight controls
cd TestDemos\calculator; python build.py --gui     # the keys and the display
```

`--gui` turns the program into Rust, builds an egui shell in `temp/rattle-window/` and opens it.
The bytes of the controls are pushed by the `ui::` functions, and the shell parses them by kind
byte; `RATTLE_WINDOW_LOG=1` makes the window print the counts it parsed, which agree with what
`wrap.tally` counts on the Python side, digit for digit.

### Seeing it without a window: the renderer

An egui window's pixels cannot be captured on this machine: it draws through a flip-model
swapchain, and GDI's `CopyFromScreen` and `PrintWindow(PW_RENDERFULLCONTENT)` both return the
desktop behind it. So to see the effect without a window, use the renderer:

```powershell
cd rust-backend\selfhost\tools
python render.py ..\..\TestDemos\games\games.rt games.png
```

It compiles the program with the self-hosting compiler, runs a harness that writes `ui_take()` to
a file, parses the stream with the same table of kinds as `wrap.tally`, and paints it at the
shell's width (820), in the shell's colours, along the shell's layout. **What is real is the
bytes; what is drawn is an approximation** — enough to see what a program looks like, and
deterministic, which a screenshot of a live window never is.

Measured on the five samples (PIL, counting pixels):

| Program | Size | Contents |
|---|---|---|
| `gallery` | 820×2474 | thirty-eight controls |
| `games` | 820×490 | a 90-cell board: 55125 light + 55125 dark = 45 cells each of 35×35 |
| `calculator` | 820×542 | a 16-cell keypad |
| `guienv` | 820×448 | nine buttons |
| `mahjong_gui` | 820×286 | 34 tiles |

## Upstream reality (background)

Upstream is not three separate repositories but three top-level directories of one monorepo:

```
https://github.com/anthropics/rattle
├── rattle/       the Rattle language: compiler, program logic, standard library, examples
├── antt/         AnTT: dependent type theory and a proof assistant
├── x86-model/    a formal model of the x86 processor and Linux processes (Lean + AnTT)
└── skills/       accompanying agent skills
```

This repository keeps the three projects apart as one folder each (directory names follow the
local working copy's capitalisation) and layers the local changes on top. The commit history of
all four projects is present; the bottom three commits are the upstream subtree imports.
