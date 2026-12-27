# The workbench — a GuiEnv written in Rattle

The whole program is Rattle, about 120 lines. One `main`, one `view`, one
`on_click`, and three system calls.

It does the core of `GuiEnv/` (the Rust one): list the entries, select one, press
run, read the output. **The shanten panel is not here** — that belongs to
`TestDemos/mahjong`.

```powershell
cd TestDemos\guienv; python build.py        # product: temp/guienv/guienv.exe
cd TestDemos\guienv; python build.py --gui  # opens a native window
```

Only `rattlec` has a window, so `--gui` goes through it. `guienv.rt` has a `view` and an
`on_click`: the window lists the entries, selects one, presses run, and the run really executes
`run_tests.py` and reads the output back — the output pane is live.

Chinese original: [`README.md`](README.md).

## Why the self-hosting compiler by default

`build.py` uses the self-hosting compiler by default: it is this project's own compiler.
`rattlec` can compile this program too (`--whole` switches off `antt nf`'s 1 MiB cut; the
product measures 126976 bytes), so both paths work, and `--gui` can only go through `rattlec`
because only it has a window.

That is the same as `games` — both real programs now compile either way, so the self-hosting
compiler is the main path rather than the only tool that can build them.

## The entries

Nine, the first three being component descriptions (not runnable), the rest
suites that run:

| # | Entry | Command |
|---|---|---|
| 1 | Rattle — the language itself | *(none)* |
| 2 | AnTT — front end and proof assistant | *(none)* |
| 3 | rust-backend — the MIR → Rust transpiler | *(none)* |
| 4 | the MIR corpus | `cd rust-backend && python run_tests.py` |
| 5 | the five gates | `cd rust-backend && python verify.py` |
| 6 | the feature matrix | `cd rust-backend/matrix && python run.py` |
| 7 | the self-hosting compiler | `cd rust-backend/selfhost/tools && python bootstrap.py` |
| 8 | mahjong | `cd TestDemos/mahjong && python build.py && python checks/crosscheck.py` |
| 9 | chess and international chess | `cd TestDemos/games && python build.py` |

## The state

`state` is `[u32; 16]`, but only two words are used:

| Index | What |
|---|---|
| 0 | the selected entry (0 means none, 1..9 are the entries) |
| 1 | which one was run (0 means none) |

Simpler than `games`, because there is no board.

## Three new system calls

The workbench has to run commands, which Rattle had no way to do. Three were added:

| Name | What it does |
|---|---|
| `rattle_run(cmd: &str)` | run a command, keep its output as lines |
| `rattle_run_lines() -> usize` | how many lines were kept |
| `rattle_run_push(i)` | push line `i` **straight into the control stream** |

The third is the important one. A Rattle program **cannot build a string** — a
`&str` can only come from a literal; it cannot be concatenated or sliced. So
"read a line and hand it to `ui::text`" was not a road that existed.

Instead the shim pushes the line into the control stream itself (`kind 0`, a
length, then the bytes), and the Rattle side only says "push line `i`".

`rattle_run` runs from **the repository root**: it walks up from the executable
until `CHANGELOG.md` or `.git` appears, and runs there. So it works no matter
which directory it was started from.

## The layout gives way

The Rust one is **a tree on the left and a panel on the right**. The `ui::`
control stream is purely linear and has no columns, so this one is stacked:

```
workbench
pick one, then press run.
[entry 1] [entry 2] ... [entry 9]
(after selecting)
  the entry's title
  its description
  [run]
(after running)
  output
  line 1
  line 2
  ...
```

Functionally the same, visually plain. Keeping the columns would mean adding a
`columns` control to the protocol.

## Only the last 14 lines

`view` does `if n > 14 { n - 14 }`, so only the last 14 lines show. Otherwise a
run of `bootstrap.py`, which prints dozens, would fill the window.

## Verification

`rust-backend/selfhost/tools/guienv.py` compiles it and checks three things:

```
guienv unselected  text=2 heading=1 button=9 value=0
guienv run         lines=21
guienv selected    text=2 heading=2 button=10 value=0
```

- **Unselected**: one heading, one instruction, nine entry buttons, one "pick one"
  line
- **Run**: entry 4 is the MIR corpus, and running it returns 21 lines — the
  command **really executed**
- **Selected**: nine entries plus a run button, a heading and a description

`lines=21` is the hardest evidence in the chain: it proves `rattle_run` ran `sh`,
`sh` ran `python`, `python` ran `run_tests.py`, the output came back, and it was
pushed into the control stream.

## Not done

- no columns (above)
- the output does not scroll; only the last 14 lines show
- no "clear"
- the entries are hard-coded, not read from the filesystem

## Related

- `GuiEnv/` — the Rust one, with columns and the graphical shanten panel
- `TestDemos/mahjong/` — the detector itself
- `rust-backend/selfhost/` — the self-hosting compiler
