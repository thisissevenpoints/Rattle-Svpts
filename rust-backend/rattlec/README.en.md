# rattlec

Compiles a Rattle source file to a native binary.

Chinese original: [`README.md`](README.md).

    rattlec input.rt -o output.exe

The pipeline is the one `real.py` drives:

    Rattle source -> AnTT reference front end -> MIR -> Rust printer -> rustc

`rattlec` is the driver. It writes a project next to the output, runs `antt`
on it, reads the Rust back, and hands that to `rustc`. It is plain Rust with
no dependencies, so `cargo build --offline` is enough.

## What it carries

* `template.antt` — the project that hands the program to the front end, with
  `__SOURCE__` where the program goes.
* the shim for the system calls. It is injected when `write(`, `rattle_args(` or
  `ui_push(` appears in the generated Rust — the check is a substring search over
  the output, not a parse of the calls.

  The shim holds: `write`/`read` (plain I/O), `rattle_args`/`rattle_arg_byte`
  (arguments), `ui_push`/`ui_text` (control stream), `rattle_count`/`rattle_kongs`
  (mahjong), `rattle_open_file`/`rattle_close_file`/`rattle_write_str`/
  `rattle_redirect_stdout`/`rattle_redirect_arg` (files), `rattle_run`/
  `rattle_run_arg`/`rattle_run_lines`/`rattle_run_push` (running commands),
  `rattle_load_arg`/`rattle_loaded_len`/`rattle_loaded_byte` (reading a file).
* a `main` that calls the program's own `main`, so the binary's exit code is
  its answer.

## The window

    rattlec input.rt --gui

opens a native window instead of an exe. There are two ways to do it.

**The control stream** (the main one now). The program writes
`view(state: [u32; 16]) -> [u32; 16]`, pushes controls into the stream with the `ui::` functions,
and the window parses them by kind byte and draws them. `on_click(state, id)` receives a click and
`on_value(state, id, v)` a slider's value; both are optional. `state` is always 16 `u32`s.

    use ui::ui;

    fn view(state: [u32; 16]) -> [u32; 16] {
      ui::heading("hello");
      ui::button("press", 1u32);
      state
    }

Without a `view` it falls back to the older pair: a function called `label` returns a `u32` of up
to four characters (big-endian, NUL-padded) that the window shows, and a function called `on_run`
is what the button calls. So

    fn label() -> u32 { 1919510880u32 }   -- "run"
    fn on_run() -> u32 { 42u32 }
    fn main() -> u8 { 0u8 }

shows the line `run` above a button that displays `42`. Without a `label` the window shows just
the heading, and without `on_run` the button calls `main`.

`--gui` creates `temp/rattle-window/`, runs `cargo build --release --offline`, then opens
`target/release/rattle-window.exe`. **A failed build prints cargo's stderr and returns a failure
code**: earlier this looked only at `output()`'s `Err` (whether cargo could be started), not the
exit status, so on failure it still spawned the stale exe left by the previous round — the window
opened, but not for the current program.

The window's pixels cannot be captured (a flip-model swapchain, which GDI cannot read).
`RATTLE_WINDOW_LOG=1` makes the window print the counts it parsed, which are compared with
`wrap.tally`.

There are thirty-four controls, kind 0 to 33, from `text` to `file_pick`; the full table of kinds and
arguments is in [`TestDemos/gallery/README.md`](../../TestDemos/gallery/README.md).

The names come from `Program.function_names`, which the linker fills from
the item each function was written as. `--names` prints the same table:

    rattlec input.rt --names

## Limits it inherits

* The program must pass the front end's checks.
* `antt nf` cuts its output at 1 MiB by default. Querying `all_rust` (the whole
  program) therefore **must** add `--whole`, or a program over the limit is cut
  short and the front end says so, which reads as a refusal. No other query adds
  it — it changes the output format, and the `main_id` lookups would fail. With it,
  a 931-line program (`TestDemos/games/games.rt`) compiles, so 1 MiB is no longer
  the line between "rattlec can take this" and "it cannot".
* A pointer cannot be walked (`Mir.further`'s bound is undischargeable for a
  variable index), so arguments are read by index.
* The real library does not fit: the front end runs out of commit memory, and
  `read_type` has no case for a macro-written type.
