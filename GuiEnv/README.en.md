# Guienv

A native window onto this development environment.

```
guienv.exe
```

One window: a directory tree on the left, a description and a run entry for the selected item on
the right. Selecting `mahjong` gives a graphical shanten panel: click tiles to add them, the
shanten count shows.

Chinese original: [`README.md`](README.md).

## Building

```
cd GuiEnv
cargo build --release --offline
```

Plain Rust, no dependencies (egui/eframe come from this machine's cargo cache). The product is
`target/release/guienv.exe`.

## The panels

| Selection | Contents |
|---|---|
| `Rattle` / `AnTT` / `rust-backend` | a description of each component |
| `run_tests.py` / `verify.py` / `matrix/run.py` | the three suites, with a Run button |
| `mahjong` | a graphical shanten panel plus a build button |
| `rattlec` | one command from source to exe |
| `temp/` | where the products are collected |

The shanten panel's algorithm is an **independent implementation** (backtracking over the pair
plus sets), sharing no code with the Rattle detector in `TestDemos/mahjong`, so the two cross-check
each other.

## Limits

* Needs `egui`/`eframe` from this machine's cargo cache; builds with `--offline`.
* The Run button executes a command-line script; its output shows at the bottom of the window (the
  last few lines only).
* Not packaged as a single file; `target/` is not committed.