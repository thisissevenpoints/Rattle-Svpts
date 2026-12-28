# TestDemos

Test subprojects. Each directory is a program with **a real purpose**, run through the whole
pipeline (Rattle source → AnTT front end → MIR → Rust → rustc → native exe), rather than the
minimal one-feature-one-case samples in `rust-backend/matrix/`.

That is where the value and the cost both come from: the 38 small functions in `matrix` never
reach the scale at which a recursive program with arrays exposes a fault.

Chinese original: [`README.md`](README.md).

| Directory | What it is |
|---|---|
| `mahjong/` | a riichi shanten detector: **the whole program is Rattle**, the only Rust left is the system-call shim. A kong is named with `--kan`, never inferred from the tiles |
| `games/` | Chinese chess and international chess with a computer opponent: **the whole program is Rattle**. Two boards, 9×10 and 8×8, 90 and 64 cells, one shared minimax |
| `guienv/` | the workbench: **the whole program is Rattle**. Lists the entries, runs the suites, shows the output. The shanten detector is not here |
| `gallery/` | the control gallery: one of each of the **thirty-seven** controls. When a control is added, this is where it is seen to reach the window |
| `showcase/` | a dashboard: layout, canvas, table, rich text and every kind of input together. **The sample to copy when you want to see what it looks like** |
| `calculator/` | a calculator: fifteen keys, with the accumulator, the operator and the number being typed kept in `state` |

Each subproject builds itself, and the products land under `temp/` at the repository root (see the
top-level README):

```powershell
cd TestDemos\mahjong;    python build.py     # the CLI, through real.py
cd TestDemos\games;      python build.py     # with the self-hosting compiler
cd TestDemos\guienv;     python build.py     # with the self-hosting compiler
cd TestDemos\gallery;    python build.py     # with rattlec
cd TestDemos\calculator; python build.py     # with rattlec
cd TestDemos\showcase;   python build.py     # with rattlec; this is the one to look at
```

Every one of them takes `--gui` to open a native window (`mahjong`'s `--gui` builds
`mahjong_gui.rt`, the second front end of the same detector). Only `rattlec` has a
window: it builds the egui shell and opens it. The self-hosting compiler emits a
console program and stops there, so `--gui` always goes through `rattlec` and the
console build through each program's own compiler.

## Seeing it without a window

An egui window's pixels cannot be captured on this machine (a flip-model swapchain,
so both `CopyFromScreen` and `PrintWindow` return the desktop behind it). So the
renderer draws the stream itself:

```powershell
cd rust-backend\selfhost\tools
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png
```

**What is real is the bytes**: the controls the program pushes, read back through the
same shim the window uses, parsed by the same table of kinds as `wrap.tally`. **What is
drawn is an approximation**: the shell's layout, colours and width (820), not a
screenshot. Enough to see what a program looks like.

Which path a program takes is `build.py`'s choice: `games` and `guienv` use the self-hosting
compiler, `mahjong`'s CLI uses `real.py`, `gallery` and `calculator` use `rattlec`. **Both paths
can compile all of them** — `antt nf --whole` switches off the 1 MiB cut, and a 931-line program
goes through. It is habit, not a limit.

`gallery` and `calculator` have an empty `main`: they are interface programs, with the controls
in `view`, and the counting done by `tally` in `rust-backend/selfhost/tools/wrap.py`.

`games` needs the compiler to exist first: `cd rust-backend\selfhost\tools; python bootstrap.py`.

Each subproject should also carry **an independent verification path** — another algorithm
answering the same question, the two compared. `mahjong/checks/` is the example: sets by
enumerating the pair and backtracking four sets, seven pairs by counting pairs, thirteen orphans
by checking terminals; `crosscheck.py` runs **the final exe** and compares hand by hand.

The reason is a lesson: `mahjong` was once declared to have a printer defect, with evidence that
looked solid, and all three claims were wrong (see section 6 of the top-level `CHANGELOG.md`). Only
another algorithmic path can disprove a result.

`gallery` and `calculator` each have one of their own:

- `gallery` has no second algorithm; what it checks is the **stream**. `wrap.tally` walks the bytes
  `view` pushes and counts them by kind, and each of the sixteen controls has to come out as many
  times as the program draws it; a control that was never implemented, or whose kind byte does not
  match, counts as zero. On the window's side, `RATTLE_WINDOW_LOG=1` prints the counts it parsed,
  and they agree with these digit for digit.
- `calculator` checks the **arithmetic**. `checks/keys.py` drives seven key sequences straight into
  `on_click` and reads the accumulator back. That path found a real bug: `=` followed by an operator
  folded `apply(acc, 0, 0)`, which is `0`, and threw the result away.

Neither opens a window. An egui window cannot be captured with GDI (a flip-model swapchain, so both
`CopyFromScreen` and `PrintWindow` return the desktop behind it), so what can be checked is the
stream and the state machine, not a screenshot.