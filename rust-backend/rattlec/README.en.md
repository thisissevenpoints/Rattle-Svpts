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

opens a native window instead of an exe. The Rattle side declares the
controls by name: a function called `label` returns a `u32` of up to four
characters (big-endian, NUL-padded) that the window shows, and a function
called `on_run` is what the button calls. So

    fn label() -> u32 { 1919510880u32 }   -- "run"
    fn on_run() -> u32 { 42u32 }
    fn main() -> u8 { 0u8 }

shows the line `run` above a button that displays `42`. Without a `label`
the window shows just the heading, and without `on_run` the button calls
`main`.

The names come from `Program.function_names`, which the linker fills from
the item each function was written as. `--names` prints the same table:

    rattlec input.rt --names

## Limits it inherits

* The program must pass the front end's checks.
* `antt nf` caps its output at 1 MiB, and `all_rust` (the whole program) often
  exceeds it. So `--whole` is added when querying `all_rust` and nowhere else —
  adding it changes the output format, and the `main_id` lookups would fail.
* A pointer cannot be walked (`Mir.further`'s bound is undischargeable for a
  variable index), so arguments are read by index.
* The real library does not fit: the front end runs out of commit memory, and
  `read_type` has no case for a macro-written type.
