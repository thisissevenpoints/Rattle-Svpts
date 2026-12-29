# Contributing

Chinese original: [`CONTRIBUTING.md`](CONTRIBUTING.md).

This is not a project you can run with one command. It joins **Rattle** (a
language), **AnTT** (that language's reference front end), a **MIR → Rust
transpiler**, a **compiler written in Rattle**, and a **native GUI**. Before you
start, read "Upstream reality" in [`README.md`](README.md) so you know which parts
are upstream and which are local.

## 1. Environment

Four things. Miss one and you stop at some step:

| What | Version | What happens without it |
|---|---|---|
| Rust toolchain | stable (`x86_64-pc-windows-msvc`) | no `rustc`; the transpiler cannot produce anything |
| `antt.exe` | built from `AnTT/`, lands in `temp/antt/debug/` | no Rattle source passes the front end |
| Python | 3.10 (`python` on PATH) | every `*.py` driver script fails |
| cargo's offline cache | including `eframe` and `egui` | `--gui` fails on `--offline` |
| **memory** | **16 GB** (`rattlec --gui` peaks near 9 GB) | below that `antt nf` reports `out of committed memory` (not a segfault any more) |

Build `antt.exe`:

```powershell
cd AnTT
cargo build -p antt
```

It lands in `temp/antt/debug/antt.exe` (`AnTT/.cargo/config.toml` points
`target-dir` at the repository's `temp/`).

**Network**: `git` goes through the `http://127.0.0.1:7897` proxy. `cargo` uses
`--offline`, so after the first fetch no network is needed.

## 2. Layout

```
anthropic-repos/
├── Rattle/          upstream: the language and its reference implementation (subtree)
├── AnTT/            upstream: the reference front end, ported to Windows (subtree)
├── rust-backend/    local: the MIR → Rust transpiler
│   ├── src/Rust.antt        the printer, written in AnTT
│   ├── real.py              one program through the whole pipeline
│   ├── rattlec/             the same pipeline as one command
│   └── selfhost/            a Rattle compiler written in Rattle
├── TestDemos/       test subprojects (each a program with a real purpose)
├── GuiEnv/          the window written in Rust
├── temp/            every build product (not committed)
└── CHANGELOG.md     every local change relative to upstream
```

**What is not yours**: `Rattle/` and `AnTT/` are upstream subtrees
(Apache-2.0). Change them in their own commits and record it in
`CHANGELOG.md`, which keeps a table of every fix made to the front end.

## 3. Building and checking

**Front end and transpiler**:

```powershell
cd AnTT; cargo build -p antt
cd ..\rust-backend
python run_tests.py        # MIR corpus: 16 handwritten programs
python verify.py           # nine programs through five gates, including Miri
cd matrix; python run.py   # 38 one-feature programs
```

**The self-hosting compiler**:

```powershell
cd ..\selfhost\tools
python bootstrap.py        # everything, in one command
```

It prints each stage. **It is all green now** (`gen 0` used to stop on an antt
segfault — the cause was the size of a committed chunk; fixed, section 25 of
`CHANGELOG.md`).

**One check alone**:

```powershell
python generations.py 5     # stability across generations
python corpus.py            # coverage over 720 Rattle files
python gui.py               # the mahjong GUI's control stream
python gallery.py           # the gallery: 39 controls
python calculator.py        # the calculator: stream and seven key sequences
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png
```

**Test subprojects**:

```powershell
cd TestDemos\mahjong;    python build.py; python checks\crosscheck.py
cd TestDemos\games;      python build.py
cd TestDemos\gallery;    python build.py --gui
```

## 4. What to rebuild after a change

Three mechanisms here share a property: **the source changed and the product did not
follow.** One step out of place looks like "I changed it and nothing happened", or worse --
a broken product gets written back to disk quietly.

At least two of us have been bitten: editing `rattlec/template.antt` without rebuilding
`rattlec`, and assuming the generator ran when it did not.

| You changed | You must | Because |
|---|---|---|
| `rattlec/template.antt` | rebuild `rattlec` (**debug and release**) | `include_str!` bakes the template into the binary. Without a rebuild the old one still runs and writes itself into `src/Real.antt` |
| the `SHIM` in `rattlec/src/main.rs` | run `tools/gen_shim.py`, then rebuild `compiler.exe` | `SHIM_TEXT` is generated from `SHIM` into `compiler.rt`; `gen_shim.py` is what keeps them in step |
| the `TEMPLATE` in `real.py` | run `python real.py 'fn main() -> u8 { 42 }'` | `src/Real.antt` is a **generated file** (in `.gitignore`): that template plus one source program |
| `selfhost/compiler.rt` | rebuild `compiler.exe` with `rattlec` | the self-hosted compiler's source changed |

### Order matters too

Changing `SHIM` and changing `template.antt` **cascade**: a new `SHIM` means `gen_shim.py`,
a new `compiler.rt`, a new `compiler.exe`. Rebuild one step and the rest stays old.

### How to tell whether a change took effect

Do not trust the exit code alone:

```bash
grep -c 'the name you added' rust-backend/rattlec/template.antt
grep -c 'the name you added' rust-backend/temp/rattlec/program.rs   # what it generated
ls -l --time-style=+%H:%M:%S rust-backend/src/Real.antt            # newer than the template?
grep -c 'rattle_the_name_you_added' rust-backend/selfhost/compiler.rt
```


### A new `sys::` primitive takes three changes

A `sys::` primitive (`write`, `arg_byte`, `loaded_byte`, ...) is not one function. It is
three copies of the same name:

| Where | What | Rebuild? |
|---|---|---|
| the `sys` entry in `rattlec/template.antt` | the declaration: `#[system_call = "rattle_x"] pub unsafe fn x(..);` | **yes**, `include_str!`, debug and release |
| the list in `Rattle/reference/src/Encoding/Lang.antt` | the names the reference front end accepts (about 34) | **no**, read at run time |
| the `SHIM` in `rattlec/src/main.rs` | the implementation, `rattle_x` itself | `gen_shim.py`, then rebuild `compiler.exe` |

**Miss any one and the symptom is identical**: `error[E0425]: cannot find function
f000000000000000000NN`. The error does not say which one is missing, so work down the
table.

Where that came from: `rattle_loaded_module` was missing the **second** entry. `intrinsic_of`
could not find it, and Lowering.antt's `none` arm emitted a plain call to function 75. That
took four rounds to find, because the signature, the return type, the position and the
backend's `routine_id` were all checked and none of them is the gate. **Only the name is.**

Note that `Rattle/compiler/resolve/src/headers/function.rt` is **not** on this path: that is
the Rust compiler's front end, and `rattlec` runs `Rattle/reference`. Both contain the word
`system_call`; only the latter holds the list.
### One rule of thumb

**The generated files are in `.gitignore`** (`src/Real.antt` is one). If one breaks,
`git checkout` cannot bring it back; only the generator can. So before editing a template,
check the generator runs:

```bash
cd rust-backend && python real.py 'fn main() -> u8 { 42 }'
# should print main = 42
```

When it does not -- a missing `import os` did, for months -- nothing you change in a
template takes effect, and the symptom is "a definition cannot be found".

## 5. One rule about changes

**Every change needs a second path that can check it.**

This is not style; it was bought with a mistake. `mahjong` was once declared to
have a printer defect with evidence that looked solid, and all three claims were
wrong (section 6 of `CHANGELOG.md`). Only another algorithmic path can disprove a
result.

In practice:

| What you changed | The second path |
|---|---|
| a MIR → Rust mapping | `verify.py`'s Miri gate plus the unsafe count |
| the self-hosting compiler's lexing/rewriting | `wrap.tally` (Python) against `RATTLE_WINDOW_LOG` (Rust) |
| a control | `wrap.tally` counts the stream, the renderer draws it, the window prints what it parsed |
| move generation or shanten | another algorithm (`checks/crosscheck.py`, `checks/keys.py`) |

**Write down what you could not check** rather than implying you did. The
"Unresolved" section of `CHANGELOG.md` lists nine items, including the current
`antt nf` segfault.

## 6. Adding a control

Six places, and missing one means a piece is missing from the window with no error
reported.

The walkthrough is [`docs/adding-a-control.md`](docs/adding-a-control.md); the
protocol itself is [`docs/control-stream.md`](docs/control-stream.md).

### After moving the repository

`rust-backend/miri/target` is a **junction** pointing at `temp/rust-backend/miri`,
because `cargo miri`'s runner hard-codes `<workspace>/target`.

**A junction stores an absolute path** — `mklink /J` resolves a relative one to
absolute first, and there is no relative form to store. So moving the repository
breaks it and `cargo miri` writes somewhere that does not exist.

After moving, run once:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File dev/repair-links.ps1
```

It recomputes the target from where the repository is now, removes the old link
and recreates it. Running it twice is safe.

## 7. Style

- **Rust**: `cargo fmt` defaults. Comments say **why**; the code says what.
- **Rattle** (`.rt`): `//` comments. **Say what each function computes**, especially
  for algorithms (`gen_all` in `games.rt`, the shanten search in `mahjong.rt`).
- **AnTT** (`.antt`): `--` comments.
- **Python**: drivers are `main()` plus `if __name__ == "__main__"`, and errors are
  `raise SystemExit("a sentence a person can read")`.
- **Docs**: both languages; English goes in `.en.md`. Chinese is the original,
  English is a translation, not a summary.

## 8. Commits

- **One commit, one thing.** Every commit in `CHANGELOG.md` has a reason on its own.
- **Messages** start lowercase and say **why**. For example:

  ```
  gui: a canvas, table column widths, and a file picker
  ```

- **Docs travel with the code**: a behaviour change means updating
  `CHANGELOG.md`, the relevant `README`, and `docs/`. The three disagreeing is the
  biggest risk in this project today.
- **Never commit `temp/`** (`.gitignore` covers it).

## 9. Things that will block you

1. **Memory**: a full elaboration of `bootstrap.py` needs ~9 GB of commit. This
   machine has no page file, so available commit is close to the ceiling.
   **`antt nf` has enough now** (after the 1 MB chunk), but a bigger program will
   report `out of committed memory` — a clean exit, not a segfault. Details in
   section 25 of `CHANGELOG.md`.
2. **The real standard library does not fit** (`antt nf` over all of `core` runs
   out of commit memory). That is why `rattlec`'s template mounts four small
   crates instead.
3. **The self-hosting compiler has no types or name resolution.** 558 files in the
   corpus do not compile, and every one of them needs one of those three — it is
   not a lexing problem.

None of these disappear because of your change, unless you set out to fix one.
