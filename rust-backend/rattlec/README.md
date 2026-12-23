# rattlec

Compiles a Rattle source file to a native binary.

    rattlec input.rt -o output.exe

The pipeline is the one `real.py` drives:

    Rattle source -> AnTT reference front end -> MIR -> Rust printer -> rustc

`rattlec` is the driver. It writes a project next to the output, runs `antt`
on it, reads the Rust back, and hands that to `rustc`. It is plain Rust with
no dependencies, so `cargo build --offline` is enough.

## What it carries

* `template.antt` — the project that hands the program to the front end, with
  `__SOURCE__` where the program goes.
* the shim for the system calls, injected when the program uses `write`,
  `read`, `rattle_args` or `rattle_arg_byte`.
* a `main` that calls the program's own `main`, so the binary's exit code is
  its answer.

## Limits it inherits

* The program must pass the front end's checks.
* A pointer cannot be walked (`Mir.further`'s bound is undischargeable for a
  variable index), so arguments are read by index.
* The real library does not fit: the front end runs out of commit memory, and
  `read_type` has no case for a macro-written type.
