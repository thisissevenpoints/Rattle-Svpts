# Every change this repository makes against upstream

Upstream: `anthropics/rattle` @ `3237c1496bb7566637d2bacf51c67d8c984d4e56` (main, 2026-12-18).
The initial commit of each of the three repositories records that SHA. This file is **the
authoritative list of every change made on this machine** — what changed, why, and the trade-offs.

Chinese original: [`CHANGELOG.md`](CHANGELOG.md).

Changes fall into three groups:

1. **The AnTT Windows port** — to get the proof assistant running on this machine. Upstream
   supports unix only.
2. **Bug fixes** — some reported in upstream issues, some real bugs found while getting the
   pipeline to run.
3. **A new transpiler** — `rust-backend/`, which upstream does not have.

---

## 1. AnTT: the Windows port (`AnTT/`)

| Commit | Subject |
|---|---|
| `ff7b45ca` | Port AnTT to Windows |
| `c8583646` | Windows: a real build id, and process memory from the Win32 API |
| `e8fd6a3e` | Silence the ELF build id reader on Windows |

### `ff7b45ca` — platform abstraction

Every platform call is routed through a new `antt-platform` crate: `libc` on unix, Win32 on
Windows. The rest of the code keeps writing `antt_platform::mmap` and so on.

The new `antt-platform` covers `mmap`/`munmap`/`mprotect`/`madvise`, `getrlimit`/`sysconf`,
`_exit`, `signal`/`raise`, `write`, `kill`, `getpgrp`/`tcgetpgrp`, `prctl`, `FileExt` and
`file_number`.

**One non-equivalent implementation, on purpose:** Windows charges a commit fee per committed
page, so a mapping of 16 MiB or more is reserved whole and committed 4 MiB at a time with a
vectored exception handler; a `PROT_NONE` mapping is committed in `mprotect`. That keeps the
reservation semantics of `antt-appendvec` unchanged.

`antt-facade` also switched to `antt_platform::FileExt` (done together in commit `45333e67`),
without which it does not compile on Windows.

Result: `antt check` accepts the standard library and Rattle's logic libraries on
`x86_64-pc-windows-msvc`. See `AnTT/WINDOWS.md`.

### `c8583646` — the cache needs a stable build id

The cache needs a stable id for the executable that is running. Windows has no GNU build id note
to read, so the id became **the SHA-256 of the executable itself**
(`antt_bytes::hash::Sha256`), computed once per process.

`antt-meter` reads `/proc` for resident set, free memory and machine memory; on Windows all of
that returned `None`, so nothing was being monitored. `antt-platform` now answers these from
`GetProcessMemoryInfo` and `GlobalMemoryStatusEx`, and `antt-cli`'s peak RSS uses the peak working
set rather than 0.

Effect: a second `antt check` of the same file says `from the cache ON TRUST`.

### `e8fd6a3e`

The ELF build id reader complained on Windows; it is silenced (the id is already the file hash,
so it is not needed).

---

## 2. AnTT: two upstream issues (`AnTT/`)

| Commit | Subject |
|---|---|
| `edb2918e` | Two reported bugs: antt fmt's replacement, and control characters in project names |

### #167 `antt fmt`'s replacement

`antt fmt` used to write the new text to a temporary file and rename it over the original, so the
file lost its owner and group, hard links were split, and it failed outright when the name was
near the length limit.

Now: it **writes in place** when the file has another name (so the new text is visible under that
name too); the temporary name is made short; and when even a short temporary name is too long it
falls back to writing in place. On unix the temporary file is chowned back to the original
owner and group.

### #223 control characters in project names

`antt check` quoted the name of a project file directly, so control characters in a `"name"` or a
mounts key were sent to the terminal as-is. `check_module_segment` and `check_segment` now
**write the name out**, as the other project-file errors do.

---

## 3. The Rattle reference front end: four fixes (`Rattle/`)

| Commit | Subject |
|---|---|
| `bde79816` | reference: resolve a trait method call to the impl's own function |
| `f8e333ec` | reference: build a closure's body function on every pass |
| `45333e67` | antt-facade: three reported bugs |
| `4d2211cc` | reference: look for a type parameter in the types namespace |

### `bde79816` — a trait method call resolved to no function

`LangItems.own_method` was always `λ _ _. none`. Calling a method through a known impl lowered to
`Mir.method`, and `Mir.method` names no function, so the call stayed unresolved.

Implemented as the real compiler does: the impl's trait, then the trait's index-th method, then
the impl's member of that name. `reference/src/Encoding/Lang.antt`.

### `f8e333ec` — a closure's body was never built

`closure_value` built the closure's body only when the builder had a draft. The first pass over a
function has none, so `Bodies.closures` was empty and `lower_closure` had nothing to lower.

The real compiler builds closure bodies in a separate phase after drafting
(`compiler/elaborate/src/lib.rt`, `add_closures`). The reference front end now builds them on
**every** pass. `reference/src/Elaboration/Closures.antt`.

### `45333e67` — two upstream issues, plus Windows for the facade

- **#187** `public_functions` listed a `pub` block's private functions as public. A declaration
  inside a block is public by its own mark, not the block's: `Decl::Mutual` and `Decl::Module`
  now pass `false` down rather than the block's `is_public`.
- **#193** `binds_elsewhere` numbered each λ's binders from 0, so when one λ was another's whole
  body the inner one did not continue the outer's positions. antt reads `λ a. λ b. t` as
  `λ a b. t`, so the inner positions now continue the outer's.
- `interface.rs` also switched to `antt_platform::FileExt`.

### `4d2211cc` — a type parameter looked for in the wrong namespace

`as_parameter` asked the `values` namespace, where only const parameters live, so writing `[T; N]`
lost its `T`. It now asks `types`. `reference/src/Names/WrittenTypes.antt`.

This fix is what decides whether the `vec` case gets through the front end at all.

---

## 4. New: `rust-backend/` — a MIR → Rust transpiler

Something upstream does not have. Details in `rust-backend/README.md`
([English](rust-backend/README.en.md)). Here is what is recorded: **the design differences from
upstream and the trade-offs.**

### The route: transpile, not a backend

Upstream's `compiler/` is 830k lines, and the backend theorem is about the x86 backend. This
route **reuses the AnTT front end** (`Rattle/reference/`, written in AnTT), prints its MIR as
Rust, and hands it to `rustc`.

- **Gained:** `compiler/` is untouched; any platform that can run `rustc` gets a native binary.
- **Lost:** the backend theorem does not cover this route. The safety argument becomes
  TypeScript's — the source was checked, the output still has to pass `rustc`'s borrow checker,
  and the transpiler itself becomes the new trusted base.
- **Proofs are erased**, which is the `--unproved` shape: a native binary with no theorem behind
  it.

### Where a fix belongs: front end or transpiler

Some bugs are in the front end (section 3), some in the printer. The test is: **if the front end
refuses, it is the front end's bug; if the front end accepts but Rust will not compile it, it is
the printer's.**

Six fixes in the printer (`rust-backend/src/Rust.antt`):

| Problem | Fix |
|---|---|
| a call printed no type arguments, so `Box::new` came out as `fn new<G0>(…) -> Box<Box<u8>>` | `Mir.function` carries a `List GenericArg`; `funcref` prints `::<…>`; `type_arg_name` tells a parameter from a table term. |
| `[T; 3]` printed as `[(); 0]` | a term index is a **global** number: below `parameter_count` it is a parameter, at or above it a table term. `ty`, `type_arg_name`, `const_text` and `term_name_at` all subtract `parameter_count`. |
| a raw-pointer `load` moved a non-`Copy` value, which Rust refuses | a `deref` prints `::core::ptr::read(::core::ptr::addr_of!(…))`. |
| when every place went through `ptr::read`, `closure`/`for_loop` reported `cannot take address of a temporary` | only a `deref` goes through `ptr::read`; every other place keeps `unsafe { place }`. |
| `[value; n]` printed as `[value; 0]` — the repeat's length lives in the type | `Mir.intrinsic (Mir.repeat (Mir.array _ n))` reads `n` out of the type. |
| every intrinsic printed as `0` | `Mir.intrinsic (Mir.system_call name) args` prints `unsafe { name(args) }`, and the unsafe count counts it. |

### The three crates

`real.py` gives a program three crates: `core` (marker traits, `Fn`/`FnMut`/`FnOnce`,
`Deref`/`Index`/`From`, `Option`/`Iterator`/`IntoIterator`/`Range`), `alloc` (`Box`) and `mystd`
(`Vec`). It is not called `std` because the project already mounts `std` (→ `AnTT/lib`), and a
second crate of that name is refused.

`alloc` also holds a `sys` module with the system-call declarations (`#[system_call]` is only
accepted when the crate is named `alloc`/`os`/`std`).

### Two hard-coded bounds in `real.py`

`functions_rust`, `all_type_ids_from`, `all_called_from`, `called_rust` and
`unsafe_program_from` all carried a hard `64` ("the first 64 are the core library"). Adding
`mystd` pushed `main`'s id past 64: functions went missing (`cannot find function f64`) and the
unsafe count came up short (AnTT 317 against Rust 37 — in fact only the first 256 functions were
counted). They are now 256 / 512.

**Trade-off:** this is still a bound, not a principled limit. It should become the program's real
function count.

### One MIR expressiveness limit (not a bug)

`define_in` for `a_data_type`:

```
| a_data_type _ variants ↦
    if is_empty owner.generics.parameters
    then define_plain_type variants      -- a concrete type keeps the written field types
    else pure [ data_type owner.id (repr_of variants)
                  (map (λ variant. length variant.fields) variants) … ]
```

**A type with generic parameters goes through `data_type`**, so every field's type is
`Mir.generic (field index)` and **a `[T; 3]` written in a field is lost at the MIR level**.

So `struct Vec<T> { data: [T; 3] }` cannot be expressed (`Vec { data: a }` expects `T` for
`data`). The usable shape is a field that is the parameter itself: `struct Vec<T> { data: T }` +
`from(x: T)` + `Index`. The `vec` matrix case uses exactly that.

---

## 5. Current state and verification

| Suite | Result |
|---|---|
| `rust-backend/run_tests.py` (the MIR corpus, 16 hand-written MIR programs) | 16 / 16 |
| `rust-backend/verify.py` (9 programs × 5 gates, Miri included) | 9 / 9 |
| `rust-backend/matrix/run.py` (38 feature cases) | 38 / 38 |
| `TestDemos/mahjong/checks/crosscheck.py` (23 hands, 60+ kong readings) | 23 / 23 |
| `rattlec simple.rt -o simple.exe` | runs, returns 42 |
| `antt check reference` | 22 libraries / 385 modules / 7289 declarations / 0 not |

Five gates: AnTT front-end verdict → `rustc` → Miri → unsafe count (the MIR's
`load`/`store`/`address_of` count must equal the Rust's `unsafe {` count) → expected value.

`matrix`'s `combined` is the only case where features meet: one program using structs + methods,
enums + match, recursion, multi-argument calls, arrays, tuples, closures, `for`, `while`, bit
operations, casts, `Box`, `Vec` and raw pointers — 16 kinds of feature, 131 end to end, Miri
clean, unsafe 51/51.

## 6. One misdiagnosis, and the value of cross-checking

`TestDemos/mahjong/` (a riichi shanten detector) was once believed to have exposed a printer
defect. The conclusion was wrong. It is recorded here because wrong "evidence" looks a lot like
right evidence.

**The misdiagnosis:** seeing the tool call `1m1m1m1m2m3m4m5m6m7m8m9m9m9m` a winning hand and
list all nine waits for `1m1m1m2m3m4m5m6m7m8m9m9m9m`, the algorithm and the printer were both
declared wrong, with the evidence that "the array index inside the dfs body appears 0 times
(390 times elsewhere in the same file)".

**All three were wrong:**

1. The line range was wrong. `)[` appears **390 times** inside dfs; array indexing is generated
   normally, and `place` in `src/Rust.antt` has always had a `Mir.element_of` branch.
2. The hand calculation was wrong. `1m1m1m1m2m3m4m5m6m7m8m9m9m9m` is a winning hand:
   `111 triplet + 123 run + 456 run + 789 run + 99 pair`, all 14 tiles used.
3. The wait list was right too. Confirmed by going through each decomposition path `diag`
   printed.

**How it was corrected:** an independent check with nothing to do with the shanten formula —
enumerate the pair, then backtrack four sets (`TestDemos/mahjong/checks/win.rs`) — over the same
hands. The independent implementation gave the same answers, so the tool was right.

The lesson: to verify a result that "looks wrong", use **another algorithmic path**, not a faster
conclusion. All 38 matrix cases are small functions; judgments of this kind can only come from
the tool itself.

## 7. TestDemos/mahjong: a real tool, now entirely Rattle

`TestDemos/mahjong/` is an example of one non-test program running through the whole chain:
Rattle source → front end → MIR → Rust → rustc → native exe, reading the command line and
printing.

**`main.rs` (266 lines) is gone** — the detector, argument parsing, kong-reading enumeration,
the three hand shapes and the number printing are all in `mahjong_cli.rt`. The only Rust left is
the system-call shim.

Three hand shapes, three paths, taking the minimum:

| Shape | Where | How |
|---|---|---|
| 4 sets + 1 pair | `mahjong_cli.rt` (Rattle) | DFS over every decomposition, minimising `8 - 2×sets - waits - pair` |
| Seven pairs | `mahjong_cli.rt` | count the tile kinds with ≥2 copies |
| Thirteen orphans | `mahjong_cli.rt` | whether all 13 terminals are present and whether there is a pair |

**A kong is not inferred from the tiles.** `11123333444555` is a perfectly good non-kong winning
hand (`111 triplet + 234 run + 333 triplet + 444 triplet + 55 pair`) — seeing four 3m does not
mean it is a kong. So the default mode lists **every reading of a hand** (no kong, one kong,
several), gives the shanten for each, and sorts by kong count; only states the rules allow are
listed (remaining hand + 3 tiles per kong = 13 ready or 14 complete). `--kan <tile>` is the exact
mode: name the kong, take its tiles out of the hand, infer nothing.

The wait list is split by hand shape: one hand may be close to both a regular shape and seven
pairs, waiting on different tiles.

Verification: `checks/crosscheck.py` runs **the final exe** against three independent paths (sets
by enumerating the pair and backtracking four sets; seven pairs by counting pairs; thirteen
orphans by checking terminals). 23 hands covering 60+ kong readings, all passing, each reading
compared on its own.

Making this work took three system calls (all added to the whitelist in `Encoding/Lang.antt`):

| Name | Why it is needed |
|---|---|
| `rattle_args` / `rattle_arg_byte(i)` | the native `inputs` intrinsic needs the backend's `input_bounds_id`, which the reference front end does not have; and pointers cannot be walked (section 9) |
| `rattle_count(tile)` | let the C side parse the tiles, so Rattle need not walk the string |
| `rattle_kongs()` | the exact mode has to recognise `--kan` |

## 8. System calls: Rattle programs can do I/O directly

In `src/Rust.antt`, `Mir.intrinsic _ _ = "0"` printed every intrinsic as 0. `system_call` now has
an implementation:

```
rvalue ... (Mir.intrinsic (Mir.system_call name) args) = "unsafe { " ++ name ++ "(" ++ args_str g args ++ ") }"
```

`unsafe_ops_rvalue` counts it too (one operation, one unsafe).

The Rust-side entry point is a shim (injected by the `real.py`/`verify.py`/`matrix/run.py`
wrappers): `write`/`read` go through `std::io`, because `libc` has no `_write` on Windows and the
signature differs from Linux's anyway (`count: u32`, returning `i32`).

It runs:

```
$ python real.py 'use alloc::sys; fn main() -> u8 { let b=[104u8,105u8]; let p=&b[0]; unsafe { sys::write(1u32,p,2usize) }; 0u8 }'
himain = 0
```

Rattle source writes to stdout directly, with no hand-written wrapper.

argv works too: `sys::args()` gives the static buffer of `std::env::args()`, and the following
program writes the first argument (the executable path) to stdout:

```
$ python real.py 'use alloc::sys; fn main() -> u8 { let p = unsafe { sys::args() }; unsafe { sys::write(1u32, p, 4096usize) }; 0u8 }'
D:\...\real.exe\0\0\0...
```

Two index-based entry points were added afterwards, because **pointers cannot be walked**:

| Name | What it does | Why it is needed |
|---|---|---|
| `rattle_arg_byte(i)` | take one byte of an argument | `p + i` is refused (the bound contract of `Mir.further` cannot be proved for a variable index) |
| `rattle_count(tile)` | give the count of one tile directly | let the C side parse the tiles, so Rattle need not walk the string |
| `rattle_kongs()` | count the `--kan`s | the exact mode has to recognise a kong |

Two facts that were established:

* `#[system_call]` is not available to just any crate. `attributes_of in_core` in
  `Names/Attributes.antt` whitelists it only when the crate is named `alloc`/`os`/`std` (or is
  crate 0); putting it in `mystd` is refused (`an unknown attribute`).
* **argv takes its own path.** `env::args()` is built on `core::operations::inputs()`
  (`#[intrinsic = "inputs"]`), which `Encoding/Lang.antt` maps to the body's `Intrinsic` with
  **no `of_mir` mapping**; lowering lives in `compiler/body/specs/Intrinsics.antt` and needs the
  backend's `input_bounds_id` (=2001), which the reference front end does not have. All four
  return types were refused (`not a type`).

  So it uses `system_call` with a custom name. Four are now whitelisted:

  | Name | What the shim does |
  |---|---|
  | `rattle_args` | a 4096-byte static buffer built from `std::env::args()`, separated by `\0` |
  | `rattle_arg_byte(i)` | take byte `i` of that buffer |
  | `rattle_count(tile)` | give the count of one tile directly (the C side parses the tiles) |
  | `rattle_kongs()` | count the `--kan`s |

  All four are local extensions to upstream, for the reasons above: the corresponding upstream
  mechanism either needs the backend (`inputs`) or is unreachable in the reference front end
  (pointer walking).

## 9. Pointers cannot be walked, and `[value; n]` once lost its length

Two limits, both established by measurement.

**One: pointers cannot be walked.** `Mir.further` (`p + i`) carries a bound contract that the
reference front end cannot prove for a variable index, so `p + i` is refused (`a bound doesn't
hold`). Walking a buffer is only possible with **index-based accessors**: `rattle_arg_byte(i)`.

**Two: `[value; n]` used to print as `[value; 0]`.** The length of `repeat` lives in the **type**
(`Mir.repeat (Mir.array _ n)`), and the printer only read the value. It now takes `n` from the
type:

```
rvalue ... (Mir.intrinsic (Mir.repeat (Mir.array _ n)) args) =
  "[" ++ args_str g args ++ "; " ++ dec n ++ "]"
```

The "recursion plus array value semantics is stuck" note that section 9 originally recorded is
also of this kind: the real reason `mahjong_cli.rt` would not compile at first was only a
**missing `use alloc::sys;`**. Once that was found, the recursive DFS, the `[u8; 34]` parameters
and returns, and the `while` loops in the same file all worked together.

## 10. `rust-backend/rattlec`: one command to compile Rattle

`rattlec input.rt -o output.exe` — the same chain, now a program:

    Rattle source → AnTT front end → MIR → Rust printer → rustc → native exe

Four things it does:

1. render the source into `template.antt` (at `__SOURCE__`) and write it beside the output in
   `build/`;
2. run `antt check`;
3. run `antt nf all_rust` and bring the Rust back;
4. write `program.rs` and call `rustc`.

`template.antt` is the project extracted from `real.py`. When `write(` or `rattle_args(` appears
in the generated code, the shim is injected (it contains
`write`/`read`/`rattle_args`/`rattle_arg_byte`/`rattle_count`/`rattle_kongs`); then a `main` is
added that calls the program's own `main`, so the exit code is its answer.

Pure Rust, no dependencies, `cargo build --offline` is enough.

Implementation details fixed along the way (all committed): `antt` requires the file to be under
the library's `src/`; backslashes in Windows paths in the project JSON must be forward slashes;
`MaybeUninit` must be imported; `rustc`'s `-o` needs an absolute path (its cwd is `build/`); `\\n`
in a Rattle text literal in the template must be restored to `\n`.

Verified: `rattlec simple.rt -o simple.exe` → runs and returns 42.

## 11. New: `rust-backend/selfhost` — a compiler written in Rattle that compiles itself

`compiler.rt` is a Rattle compiler written in Rattle. `rattlec` builds it into a native program,
that program compiles `compiler.rt` again, and every generation after that produces
**byte-identical** Rust.

    rattlec compiler.rt      -> compiler.exe      (generation 0)
    compiler.exe compiler.rt -> Rust -> rustc     (generation 1)
    gen1 compiler.rt         -> Rust -> rustc     (generation 2)
    ...
    every generation byte-identical to generation 1

`tools/generations.py` runs any number of generations and requires them all to agree.
`bootstrap.py` runs three; five were run by hand with the same result. The binary settles at
158720 bytes from generation 1 (generation 0 is 486912, because that one is built by `rattlec`
and carries the full shim).

Details, including what it covers, what it checks and what it cannot do, are in
`rust-backend/selfhost/README.md` ([English](rust-backend/selfhost/README.en.md)). In short:

- **What it does:** walks the tokens and rewrites the handful of places where Rattle differs from
  Rust — a dropped `use` and `#![…]`, `sys::write` → `write`, `sys::arg_byte` →
  `rattle_arg_byte`, `ui::heading` → `ctl_heading`, `&str` → `&'static str`, `fn main` →
  `fn rattle_main` — and copies everything else with a space after each token.
- **The tokenizer** is most of the work: a string, a character literal, a lifetime, a number with
  a fraction and a multi-byte character were each being split and spaced apart.
- **The checks:** a call to a defined name with the wrong number of arguments is refused (the
  definition is in the file, so this cannot be a false alarm); a call to a name that is not
  defined is only warned about, because without a table of imports it may be a library function,
  a trait bound, an enum variant from another file, or a parameter of function type being called.
  Both carry a line and column.
- **The corpus:** 720 Rattle files.

```
720 Rattle files
  696 copied
  138 copied, and rustc accepts the result
  558 copied, but rustc refuses (Rattle's own syntax)
  24 refused by the check
```

  Only the middle number means what it says. A file that is *copied* has produced a token stream
  the compiler did not reject; it is not a claim that the result is Rust. 138 files are both
  copied and accepted by rustc — **nineteen per cent**, which is the real coverage.

  The remaining 558 carry Rattle syntax with no Rust spelling: `#[derive(Drop)]` names a marker
  Rattle provides, `ensures { … }` is an assertion clause, a bare `21` where an item is expected
  is part of a macro the front end would have expanded, and `≡` is Rattle's own equality in a
  specification.

**A measurement that was wrong for several rounds.** An earlier version built with
`rustc --emit=metadata`, which still requires a `main` for a binary, so every file was reported
as refused by rustc: `688 copied, 688 refused`. The numerator equalled the denominator, which
should have been the first thing noticed. With `--crate-type lib` the figure is 138. An even
earlier version reported "685 of 720" by counting every file the compiler did not reject — a
measure of how rarely it refuses, not of what it produces.

**Why the two paths cannot be compared at scale.** `tools/equivalent.py` builds a program with
both paths and compares the two binaries. On the corpus it tests almost nothing: `rattlec`
compiles through the AnTT front end with only `core`/`alloc`/`mystd`/`ui` mounted, so a program
whose first call is `split_whitespace` is refused with `no such macro`. Of the first forty
self-contained programs with a `main`, `rattlec` accepts two. The self-hosting compiler copies
all forty, because copying does not need the library to exist. That is not a win: one path is
deep and narrow, the other shallow and wide, and they fail in opposite directions.

**The official examples.** `Rattle/bazel/harness/` holds three programs written by the people who
wrote Rattle. `protocol.rt` is a library, and the compiler copies it and rustc accepts the result
as a Rust library — a real program, written by someone else, compiled by a compiler written in
the language it compiles. `plain.rt` and `with_io.rt` carry `#![dialect(Rust)]` and a
`builtin #` macro, which have no Rust spelling, so rustc refuses them.

## 12. GuiEnv: a native window

`GuiEnv` is a graphical interface for this environment, egui/eframe, built offline
against this machine's cargo cache:

```
guienv.exe
```

A directory tree on the left (four components, three suites, mahjong, rattlec, temp), a
description and a run entry for the selected item on the right. Selecting `mahjong` gives a
graphical shanten panel: click tiles to add them, the shanten count shows.

The shanten algorithm in the panel is an **independent implementation** (backtracking over the
pair plus sets), sharing no code with the Rattle detector in `TestDemos/mahjong`, so the two
cross-check each other. Five unit tests (ready, winning, seven pairs, two distances).

`--select mahjong --hand 1m1m1m2m3m4m5m6m7m8m9m9m9m` opens the panel with the hand filled in;
`--hand ...` on its own prints the shanten and exits, so verification needs no mouse.

### What is still missing between Rattle and a native window

**A is done:** `rattlec --gui hello.rt` opens a native window that shows the Rattle program's
output.

## 13. TestDemos/games: Chinese chess and international chess, with a computer opponent

`TestDemos/games/games.rt`, 931 lines, the whole program in Rattle. Two move
generators and one shared minimax.

### Where the state lives

`state` is `[u32; 16]`, 512 bits. The board uses the first 90 cells at 4 bits each
(cell `i` is bits `(i % 8) * 4` of `state[i / 8]`). 90 × 4 = 360 bits, which fits.

**The metadata goes after the board**, not on it: cell 90 is the selected square,
91 the game, 92 whether it is over, 93 the move count.

The first version put the metadata in cells 13/14/15, which are **real board
squares** (row 1, columns 4/5/6). A piece moving there overwrote it. The bug is
there because "the state holds 128 cells and the board uses 90" was in hand and not
used.

### Move generation

A move is one `u32`, `(from << 8) | to`, in an array of 256.

The seven xiangqi pieces: general (one orthogonal step in the palace), advisor (one
diagonal step in the palace), elephant (two diagonal, blocked at the midpoint, never
across the river), horse (one orthogonal then one diagonal, blocked at the leg),
chariot (slides, stops at a piece), cannon (slides to move, jumps exactly one piece
to capture), soldier (forward, and sideways once across the river).

The six of international chess: king (one step any direction), queen (slides eight
ways), rook (four), bishop (four diagonal), knight (eight), pawn (one forward, two
from the start, captures diagonally).

**Not done:** castling, en passant, and promotion (a pawn always promotes to a
queen).

### Check

Xiangqi needs one thing chess does not: **the generals may not face each other** on
a file with nothing between them. That is not "a move can capture the general", it
is a position that may not exist, so `facing` checks it separately.

### The computer

Minimax with alpha-beta, depth 2, material only. Depth 2 is "I move, you see one
reply" — enough not to hang pieces, a long way from playing. Deeper is exponential:
xiangqi opens with 42 moves, so depth 3 is 42 × 42 × 42 evaluations.

### Verification

`rust-backend/selfhost/tools/games.py` compiles it and drives its functions from a
Rust harness:

```
xiangqi occupied=32 legal=42 reply_legal=1
chess   occupied=33 legal=20 reply_legal=1
xiangqi grids=1 cells=90
chess   grids=1 cells=64
```

- `legal` is the number of legal moves in the starting position. **42 for xiangqi
  and 20 for chess**, both known values. Those two numbers are the hardest evidence
  in the chain: they cannot be guessed, and any fault in move generation changes
  them.
- `grids`/`cells` are the control stream `view` pushes: one grid, 90 cells and 64.
  That is what the shell draws.
- `occupied=33` for chess is because the count scans 128 cells and includes
  `state[91]`, the game marker; the board holds 32.

### Two things fixed on the way

**An empty string literal.** `""` is zero constants in MIR, and `static_value`
printed `[, 0]`, which Rust refuses. An empty string now prints `[0]` — one NUL,
because the type is `[u8; 1]`. Rattle's `elim` will not let a case refer to the
value it matched, so the empty and non-empty cases had to be split.

**The token table limit.** `games.rt` has 8777 tokens, past the 8192 the table
held, so the compiler truncated silently and produced a file with three unclosed
braces. The limit is 16384 now, and **overflow is reported rather than truncated**:
`tokenize` checks whether the source ran out before the table did, and `main`
prints `too many tokens` and exits.

### One thing that did not work

`rattlec --gui` goes through `antt nf all_rust`, which prints at most 1 MiB and says
so. `--whole` would fix it, but `unquote` parses "the last line that starts with a
quote", and `--whole` has a different shape, so it would break the ordinary path.
Left alone.

The board is therefore verified by reading the control stream in `games.py`, not by
looking at a window.

## 14. Hard-coded constants: an inventory, and what was done

This is the fourth time the same kind of problem has appeared, which is why it
gets its own section.

### Four of them

| Where | What was hard-coded | How it broke |
|---|---|---|
| `.gitignore` | `GuiEnv/target/`, `rust-backend/rattlec/target/` | a directory move stopped it matching; `git add -A` staged 3972 build files |
| `compiler.rt` | the token table 16384, the name table 1024 | a larger program was truncated silently |
| `rattlec/template.antt`, `real.py` | `functions_rust program 256`, `unsafe_program_from p 512` | adding a library could drop functions |
| `rattle_args`'s argv buffer | 4096 bytes | longer arguments were cut short |

### What was done

**Paths:** `.gitignore` now says `**/target/`. A rule written as a path does not
follow a directory when it moves, and `target/` appears everywhere, so it matches
by name rather than by place.

**The token table:** named `const TOKENS: usize = 16384usize;` and
`const NAMES: usize = 1024usize;`. Overflow is **reported** rather than
truncated: `tokenize` notices the source outrunning the table, `collect_names`
and `collect_variants` notice the table filling, and `main` prints
`too many tokens` or `too many names`.

**The function bound:** named `abbrev pub function_ceiling : ℕ`, and `rattlec`
checks `main_id` against it, refusing with a message rather than printing a
program with functions missing. It cannot be removed: `Program` does not say how
many functions there are, so any walk has to choose where to stop. It is a
**recursion depth** as much as a count — `functions_rust` is not tail recursive —
so raising it costs stack, which the comment says.

**The argv buffer:** a dynamic `Vec`, like `rattle_arg_byte` beside it. The old
one used `vec![0u8; 4096]` and never truncated, so it returned the whole 4096
bytes with zeros after the real ones.

### What was left alone

**Domain values are not constants to remove:** 90 (the xiangqi board), 64 (the
chess board), 34 (mahjong tiles), the eight columns of a chess rank. Those are
the shape of the problem, not a question of whether something is big enough.

### A real bug found while fixing this

`collect_variants` had its overflow test as `if m < n`, where `m` is the **inner**
loop's index — which is true whenever an enum is followed by more code, so **every
program with an enum reported `too many names`**. `features.py`'s `enum` case
caught it at once (`enum refused: too many names`). The test belongs in the branch
where the table is full, not where the loop ends normally.

### One sentence

Three of the four failed **silently**: no error, just slightly less than asked
for. Those can only be found by output that is shorter than expected, or a count
that does not match. All four now say so.

## 15. The compiler emits a native binary

**Before**: the compiler printed Rust to stdout, and `tools/wrap.py` read it, added
the shim and the wrapper, and ran `rustc`. One Python step in the chain.

**Now**:

```
compiler file.rt -o out.rs "rustc -O out.rs -o out.exe"
```

The compiler writes the complete `.rs` itself (shim, program, and the wrapper that
turns `rattle_main`'s return value into an exit code), runs `rustc`, and produces a
**native binary**.

Checked: `compiler.exe expr.rt -o /tmp/k1.rs "rustc -O /tmp/k1.rs -o /tmp/k1.exe"`
gives a 137216-byte exe that prints `fn main(){std::process::exit((2+3*4) as i32)}`
for `2+3*4`. The self-compiled one, `compiler.exe compiler.rt`, gives 294912 bytes.

### The seven system calls this needed

| Name | What it does |
|---|---|
| `rattle_open_file(name, create)` | open a file, returns a descriptor |
| `rattle_close_file(fd)` | close it |
| `rattle_write_str(fd, s)` | write a whole string |
| `rattle_redirect_arg(n)` | point fd 1 at `argv[n]` |
| `rattle_run_arg(n)` | run `argv[n]` |
| `rattle_load_arg(n)` | read `argv[n]` as a file |
| `rattle_loaded_len()` / `rattle_loaded_byte(i)` | read the file just loaded |

`write_str` takes a whole string rather than a buffer and a length, because **a
Rattle program cannot walk a `&str`** — it only knows `RefStr { bytes: *const u8 }`
and has no indexing. So `emit` hands the shim the whole text at once.

`load_arg` / `loaded_len` / `loaded_byte` are **what makes self-compilation
possible**: `compiler.rt`'s own source is past the 32767 characters a Windows
command line holds, so it cannot be passed as an argument and has to be read from a
file.

### Names, made uniform

The two pipelines mapped `sys::x` differently:

| | `sys::write` | `sys::open_file` |
|---|---|---|
| `rattlec` | `write` (a special case) | whatever the attribute says |
| the self-hosting compiler | `write` (a special case) | `rattle_open_file` (a prefix, always) |

Every new call is **`rattle_x` in both**, and `rattlec`'s attribute says so. That is
what `rattle_arg_byte` always did, which is why it never had a problem.

### Two real bugs

**`arg_start` read the wrong place.** It walked `src()`, and after `load_arg` `src()`
reads the **loaded file**, not the argument blob. So `-o` was invisible and everything
went to stdout. It now walks `arg_byte` directly.

**Backslashes in the path.** `run_arg` hands the command to `sh`, and `sh` treats
`\` as an escape: `D:\simpletasks\...` arrived as `D:simpletasks...`. The driver
scripts now use `Path.as_posix()`.

### One side effect: the control-stream parser, unified

`wrap.py`, `games.py` and `gui.py` each had their own code to parse the control
stream, and **two of the three parsed button and tile wrongly**. Mahjong and the
boards have no button, so it never showed. All three now go through `wrap.tally`.

### bootstrap.py changed too

`bootstrap.py` now has the compiler produce the binary itself and does not go through
`wrap.py`. Generations 1, 2 and 3 are still byte-identical — the fixed point did not
move, the path to it is one step shorter.

`guienv` (the workbench) is in bootstrap now: `guienv run lines=21` shows it really
ran `run_tests.py` and read the output back.

## 16. Seven controls, and two new samples

What this round added is **controls**, not machinery: the stream is still a kind byte and
fixed-width arguments, but there are seven more kinds.

### The new controls

| kind | `ui::` | arguments | drawn as |
|---|---|---|---|
| 9 | `separator` | — | a rule |
| 10 | `progress` | now, top | a progress bar, with the percentage |
| 11 / 12 | `scroll` / `scroll_end` | — | one vertical scroll area between them |
| 13 | `link` | text, id | a transparent row that yields its id |
| 14 | `spacer` | points | blank space |
| 15 | `selectable` | text, id, selected | a selected row, like a list's current item |

`scroll` has one level and does not nest. So the shell needs no stack: it splits the control list
at the two markers into three parts, and the middle one goes into
`ScrollArea::vertical().max_height(360.0)`.

### `draw` taken out of `update`

A scroll area has to render the same run of controls more than once (before, inside and after), so
that `match` could no longer stay in `update`'s closure — it became
`fn draw(ui, controls, clicked, moved)`.

Three things went wrong in the taking out, all of the "compiles but is wrong" kind:

1. **`self` does not exist in a free function.** A slider calls `on_value`, and the line was
   `self.state = ...`, which does not compile once moved. `draw` now hands `(id, v)` back through
   `moved`, and `update` changes the state.
2. **`min_size([34.0, 34.0])`**: egui wants a `Vec2`, not an array.
3. **The `match` arms had incompatible types**: `ui.separator()` returns a `Response`, the others
   return `()`.

### A check that treated failure as success

`--gui` built the window project and looked only at `Command::output()`'s `Err`, that is, whether
cargo could be started — **not the exit status**. So when `cargo build` failed it went ahead and
spawned the `target/release/rattle-window.exe` left by the previous round.

The result: the window `--gui` opened was that of a program from **three days earlier** (`ls`
showed the exe's timestamp as 12-25 19:45), while `rattlec` exited 0 and said nothing. That is how
the three compile errors above stayed hidden — the window always "opened", it just was not the
current program.

A failure now prints cargo's own stderr and returns a failure code.

One thing to record: the window's pixels cannot be captured. egui uses a flip-model swapchain, and
both GDI's `CopyFromScreen` and `PrintWindow(PW_RENDERFULLCONTENT)` return the desktop behind it
(this machine's desktop is a flat blue, so both captures came back as that same blue). So the
control stream is **counted twice and compared**: `wrap.tally` counts by kind on the Python side,
and `RATTLE_WINDOW_LOG=1` makes the window print the counts it parsed, and the sixteen numbers
agree digit for digit.

### Two new samples

`TestDemos/gallery/` (104 lines): one of each of the sixteen controls, the shortest path to "does
this control reach the window". All sixteen kinds are in the stream, in the numbers the program
draws.

`TestDemos/calculator/` (118 lines): addition, subtraction and multiplication, in four cells of
`state`. It shows a control **writing** state, not only reading it. The seven key sequences in
`checks/keys.py` all pass.

Both go through `rattlec`, because 104 and 118 lines fit under `antt nf`'s 1 MiB ceiling — so that
path is exercised too. Both are in `bootstrap.py`, which now **checks their exit codes**: their
scripts fail with `SystemExit`, return code 1 and no output, and the old way of calling them would
have counted that as a pass.

## 17. The renderer, and a window for every sample

### Why a renderer

Section 16 records that an egui window's pixels cannot be captured. Counting the
stream on both sides answers whether the controls are there, but says nothing
about how they are laid out. So the renderer draws them.

### `render.py`

`rust-backend/selfhost/tools/render.py`:

    cd rust-backend\selfhost\tools
    python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png

**What is real is the bytes**: it compiles the program with the self-hosting
compiler, runs a harness that writes `ui_take()` to a file, and parses the stream
with the same table of kinds as `wrap.tally`.

**What is drawn is an approximation**: the shell's layout (a vertical flow, a grid
by column, a scroll area as a bordered box), the shell's colours (the dark theme,
the four cell shades) and the shell's width (820). Not a screenshot. Enough to see
what a program looks like, and entirely deterministic.

Measured (PIL, counting pixels):

| Program | Size | Contents |
|---|---|---|
| `gallery` | 820×1436 | sixteen controls, 1150 distinct colours |
| `games` | 820×490 | a 90-cell board: 55125 light, 55125 dark — 45 cells each of 35×35 |
| `calculator` | 820×542 | a 16-cell keypad |
| `guienv` | 820×448 | nine buttons |
| `mahjong_gui` | 820×286 | 34 tiles |

Those two 55125s in `games` are the hard evidence: `55125 = 45 × 1225` and
`1225 = 35 × 35`, which is exactly 45 light cells and 45 dark ones. The 90-cell
board is drawn right.

### Every sample takes `--gui`

`mahjong`, `games` and `guienv` only produced a console exe. They now all take
`--gui`:

    cd TestDemos\games; python build.py --gui

Only `rattlec` has a window — it builds the egui shell and opens it — while the
self-hosting compiler emits a console program and stops there, so `--gui` always
goes through `rattlec`. `mahjong`'s `--gui` builds `mahjong_gui.rt`: the CLI and
the GUI are two front ends of the same detector.

Measured (the sixteen numbers `window controls` prints, kinds 0 to 15):

    guienv        [2, 9, 0, 1, 0, 0, 0,  0,  0, ...]   then [3, 9, 0, 2, ...] once selected
    games         [2, 0, 0, 1, 0, 0, 0,  1, 90, ...]
    mahjong_gui   [2, 2, 1, 1, 0, 0, 34, 0,  0, ...]

All three agree digit for digit with their own `wrap.tally` (90 cells for `games`,
34 tiles for `mahjong`).

The cost: `--gui` runs `antt nf` twice and then `cargo build`, and `games` (931
lines) took about ten minutes. It opens a window, but it is not a development loop.

### The older window path was broken all along

`guienv --gui` failed its first build with two errors:

    error[E0425]: cannot find function `decode` in this scope
    error[E0061]: this function takes 1 argument but 0 arguments were supplied

`decode` served the older `label` (turning a four-character `u32` into a string)
and **was never defined**. And `guienv.rt` has a `label` function that takes an
argument.

The point is that when a program has a `view`, the `__VIEW__ == 0` branch is
never executed — but rustc compiles it all the same. An error in dead code fails
the whole window build.

The fix is to generate neither `label` nor `run` when there is a `view`, and to
supply `decode` for the programs that have no `view`.

That is also why the bug was never seen: every sample has a `view`, so that path
was never really walked — and it cannot compile when it is.

Incidentally, `render.py` needs a `pub fn view`; the replacement that adds it in
`wrap.py` became `wrap.publicize()`, shared by `tally` and `render`.

## 18. Marking legal targets, and four bugs found on the way

### The thing to add

Section 17 ended with a note: `cell` has a fourth shade (3, pale blue), but `view`
only used 0/1/2, so selecting a piece did not show where it could go.

Now it does. `view` gains `targets(state, sel)`: run `gen_all`, `legal` each move,
mark the destination; `shade2` prefers selected (2), then target (3), then light (0)
or dark (1) by `(column + row) % 2`.

### 1. `gen_chariot` only moved one way

After adding it, `target` was still 0. Debugging showed `gen_all` returning 42 moves
with **none from 81** — and 81 is the red chariot.

`gen_chariot` was:

    fn gen_chariot(...) -> usize {
      slide(out, n, s, i, 0u32, 1u32)     // down, only
    }

`slide` goes one way. A chariot needs four. Red sits on row 9, so down is off the
board immediately — **neither red chariot could move at all**.

Fixed to four directions (`0,1` / `0,8` / `1,0` / `8,0`, where 8 means -1).
`count_legal` went from 42 to 46, and the four are exactly the two steps of each red
chariot.

Counted by hand (with the chariot contributing 0): chariot 4, horse 4, elephant 2,
advisor 2, general 1, cannon 24, soldier 5 = 42, which matches the pre-fix number, so
46 is the post-fix one.

The bug was always there; nobody moved a chariot — the computer uses `best_move`, and
a chariot that cannot move is never chosen.

### 2. `state[90]` cannot hold 90 squares

`get`/`put` give each cell 4 bits (0..15). `on_click` stored `cell + 1` in cell 90,
so clicking square 81 stored `82 % 16 = 2` — **square 1 was the one selected**.

`put` does not mask, `get` does, so 82 went in and 2 came out. Debugging that only
reads through `get` will blame something else.

Fixed by keeping the selection in `s[12]`, a whole u32. The board stops at 89, so the
twelfth u32 is entirely spare.

### 3. The window opened on an empty board

`games.py` lays out the opening with `start(0u32)`, but the shell initialised
`state: [0; 16]`. So the window was an empty board — it opened, it accepted clicks,
there was nothing on it.

Fixed: the shell looks for a `start()` of no arguments returning the initial state and
calls it. `games.rt`'s `start(game)` split into `start()` (xiangqi by default) and
`start_kind(game)` (for `games.py`).

### 4. `games.py` counted metadata as pieces

`occupied` counted 0..128, and 90..95 are metadata. International chess sets
`state[91] = 1`, which counted as a piece, so it always reported `chess occupied=33`.
Now it counts 0..90, and reports 32.

### Verification

    xiangqi occupied=32 legal=46 reply_legal=1
    chess   occupied=32 legal=20 reply_legal=1

The rendered frame (clicking the red chariot, id 82) counts `target = 2450 px =
2.0 cells` — exactly two destination squares, 35×35 each.

## 19. A window that behaves like one, and a seventeenth control

### Five things about the window

Last round's shell worked, but it did not behave like a window:

1. **Content past the fold was unreachable.** `CentralPanel` held the controls
directly; `gallery` renders 1466 tall and the window is a few hundred, so half of
it could not be clicked. The whole panel is now inside one `ScrollArea`, and a
`scroll` block inside it still gets its own area — they nest.
2. **The window was small.** `NativeOptions::default()` gives whatever it gives.
Now 900×720, with a 600×400 minimum.
3. **The title was always "Rattle".** Two open windows were indistinguishable.
The title is now the program's name: `rattlec games.rt --gui` opens `games`.
4. **The theme followed the system.** The renderer draws the dark theme, so a
light window disagreed with it. `Visuals::dark()` is now explicit.
5. **Every run started at the default size.** `persist_window: true` now, so a
size you dragged stays.

### The seventeenth control: `input`

Kind 16: text, id, current value, drawn as a `DragValue` — drag to change a
number. A change travels through `on_value(state, id, new_value)`, the same
channel as a slider, so a program needs no second callback.

It fills the most common gap: a program that wants a number. `calculator` can
only be typed on its keypad; with `input` it can also be dragged.

`gallery.rt` gains one (`ui::input("拖动改这个数", 30u32, n)`), so `gallery 17
kinds` is now seventeen numbers.

### Six places a control has to be added

Miss one and the symptom is the same: a piece is missing from the window and
nothing reports an error.

| Place | What changed |
|---|---|
| `rattlec/template.antt` | `ui::input` pushes kind 16, the text, the id and the value |
| `SHIM` in `rattlec/src/main.rs` | `ctl_input`, so the self-hosting compiler can emit it too |
| `rattlec/src/main.rs` | `Control::Input`, kind 16 in `parse`, `DragValue` in `draw` |
| `selfhost/compiler.rt` | `SHIM_TEXT` regenerated (13888 bytes) |
| `selfhost/tools/wrap.py` | `KINDS` to 17, `tally`'s array to 17, kind 16's arguments |
| `selfhost/tools/render.py` | `parse` takes 16, and draws a number box |

`gallery.py`'s expectation gains `input: 1`.

### Verification

    gallery 17 kinds, all as drawn

Rendering `gallery`: 820×1466, `input=1`, the other sixteen unchanged.

## 20. Text input, drop-downs, menus, tabs, and heading levels

### Five new controls, twenty-two in all

| kind | `ui::` | arguments | drawn as |
|---|---|---|---|
| 17 | `text_input` | text, id | a text box; Enter submits |
| 18 | `select` | title, id, current, style | a group of choices |
| 19 | `select_end` | — | ends the group |
| 20 | `heading2` | text | a second-level heading (18pt) |
| 21 | `heading3` | text | a third-level heading (15pt) |

A `select`'s **style**: `0` a drop-down (`ComboBox`), `1` a menu button
(`menu_button`), `2` a row of tabs. Three shapes, one mechanism, so two kinds.

The entries are the `Selectable`s between `select` and `select_end`, the way a
grid takes its cells.

### How a text box hands its contents to the program

This is the one that needed new system calls. A Rattle `&str` is
`RefStr { bytes: *const u8 }` with no length, so a program cannot simply take a
string. It works the way reading a file does: on Enter the shell writes the text
into `program`'s `INPUT` static and calls `on_click(state, id)`; the program then
reads `sys::input_len()` and `sys::input_byte(i)`.

Two new system calls: `rattle_input_len`, `rattle_input_byte`.

### What went wrong

1. **`&str` closes the string early.** The `ui` crate in `template.antt` is one
   `text "..."`, and `&str` inside it contains a quote. The functions that were
   already there do the same, so antt plainly does not end there — but a
   **newline** does.
2. **`render()` rewrites `\\n` to `\n`.** The template needs two backslashes; a
   single one is left alone and antt then reads it as a real newline.
3. **`TEMPLATE` is `include_str!`.** Changing `template.antt` means rebuilding
   `rattlec`, or the old template is what runs.
4. **`INPUT` lives in `program.rs`, `draw` in `main.rs`.** Two files, so it is
   `pub static mut` reached as `program::INPUT`.
5. **`ui.data_mut` wants an `egui::Id`**, not a `u32`.
6. **`Control::Select` is handled at the top of the loop, but the `match` needs
   an arm too**, or Rust reports a non-exhaustive match.

### Verification

    gallery 22 kinds, all as drawn

Rendering `gallery`: 820×1778, with `input=1`, `text_input=1`, `select=3`,
`select_end=3`, `heading2=1`, `heading3=1` and the other sixteen unchanged.
The window prints the same twenty-two numbers, digit for digit.

## 21. Tables and trees

### Five new controls, twenty-seven in all

| kind | `ui::` | arguments | drawn as |
|---|---|---|---|
| 22 | `table` | columns | a table begins |
| 23 | `row` | — | one line |
| 24 | `tcell` | text | one cell |
| 25 | `table_end` | — | the table ends |
| 26 | `tree` | text, id, depth, open | one line of a tree |

A table is the `row`s and `tcell`s between `table` and `table_end`; the first row
is the header, in bold. The same shape as a grid taking its cells, except a cell
has no shade — a table does not need a board's four colours.

A tree draws **indent, arrow, text**: `depth` sets the indent (14 points a
level), `open` picks `>` or `v`. Opening and closing is **state**, and the shell
does not hold it; clicking a line yields `on_click(id)` and the program decides.

The arrows are ASCII (`>`/`v`) because egui's default font has no box-drawing
glyphs — `▸`/`▾` would draw as boxes.

### Why the file picker is not here

`GetOpenFileNameW` wants an `OPENFILENAMEW`, twenty-odd fields in an order that
matters, and `comdlg32.dll` declared by hand with `extern "system"`. The odds of
getting it right first time are not good, and getting it wrong yields a dialog
that simply does not open — without an error. Next round.

### Verification

    gallery 27 kinds, all as drawn

Rendering `gallery`: 820×1968, with `table=1`, `row=3`, `tcell=9`, `table_end=1`,
`tree=3`.

## 22. A canvas, column widths, and a file picker

### Seven new controls, thirty-four in all

| kind | `ui::` | arguments | drawn as |
|---|---|---|---|
| 27 | `canvas` | width, height | a canvas begins |
| 28 | `fill` | x, y, w, h, colour | a filled rectangle |
| 29 | `line` | x0, y0, x1, y1, colour | a line |
| 30 | `mark` | x, y, text, colour | text at a point |
| 31 | `canvas_end` | — | the canvas ends |
| 32 | `tcol` | width | one table column's width |
| 33 | `file_pick` | text, id | a button that opens a file dialog |

A colour is `0xRRGGBB` in one u32.

**A canvas uses logical coordinates**: the program draws in a space it chose, and
the shell scales it to whatever the panel gives. `canvas(260, 120)` grows on a
wide panel and shrinks on a narrow one.

**Table column widths** are declared by `tcol`s between `table` and the first
`row`. The header stays outside the scroll area and the body goes inside, which is
what a scrollable header is.

**The file picker** calls `GetOpenFileNameW`, with `OPENFILENAMEW` written by hand
under `#[cfg(windows)]`. The chosen path travels through `INPUT` — the same channel
as a text box — and then `on_click(id)`.

### One trap about argument order

`mark(x, y, text, rgb)` was written in `wrap.py`'s `COUNTER` as "skip the text,
then eight bytes", but the stream is **x, y first, then the text, then rgb**.

The symptom is deceptive: `fill`, `line` and `mark` all counted, and **`canvas_end`
was 0** — the walk went wrong after `mark`, and everything after it shifted. The
numbers looked almost right, with only the last few at zero.

### Verification

    gallery 34 kinds, all as drawn

Rendering `gallery`: 820×2362, with `canvas=1`, `fill=2`, `line=1`, `mark=1`,
`canvas_end=1`, `tcol=3`, `file_pick=1`.

## 23. The antt nf crash

### The symptom

`rattlec compiler.rt -o compiler.exe` said:

    rattlec: ...\antt.exe failed:

and nothing after the colon.

### First, make the message honest

`run()` put only stderr into the message, and a crash writes no stderr — so the
message was empty. It now reports the exit code, the sizes of stdout and stderr,
and the first 400 characters of stdout.

Then:

    code Some(-1073741819)   =   0xC0000005   =   ACCESS_VIOLATION

A segfault, not a refusal.

### Ruled out

| Suspect | How | Result |
|---|---|---|
| commit memory | killed a leftover antt holding 5.4 GB (commit 4.7→9.3 GB); limits 8 and 4 GiB | still crashes |
| the new `SHIM_TEXT` (13627→18406 bytes) | the committed `compiler.rt` | also crashes |
| the ui crate growing (16→34 functions) | truncated back to 16 | also crashes |
| `antt.exe` itself | `cargo build -p antt` | 1.98s, nothing to rebuild |
| `SHIM_TEXT` too big (down to 14257) | comments removed, rebuilt | also crashes; reverted |

### Narrowed to a threshold

| `--memory-limit` | Result |
|---|---|
| 1 / 2 / 3 GiB | `ResourceLimit` (a clean "out of memory") |
| **4 / 8 / 32 GiB** | **segfault** |

With too little memory it reports cleanly; with enough it crashes — in the
allocation-failure path.

### The cause

This machine's commit: 97.9 GB physical (38 GB free), **9 GB of commit free**,
**no page file**.

`antt` reserves a great deal of commit (FACT records "34 reservations totalling
135 GB"). At a 4 GiB limit it fails to allocate, and the failure path touches an
address it should not.

**That is an antt bug**: a failed allocation should return an error, not an access
violation.

### What was changed

**The `ui` crate was split** (`template.antt`): one 2263-byte `text` became seven
entries (root + `ui` + basic 13 / board 7 / pick 4 / table 6 / draw 6 functions).

It does not fix the crash, but it fixes the syntax: antt used to say
`expected ')' here, found ']'`, and now it parses and then dies while processing.

Three details about `files`, since it is written by hand here: elements need a
comma between them (`[ text "ui", text "basic" ]`), `[` needs a space after it
(or antt reads `[text` as one name), and a path is a list of names, not a tuple.

### What it affects now

- **`bootstrap.py`'s `gen 0` fails** (rattlec crashes compiling compiler.rt) — a
  regression
- **`--gui` and the renderer are unaffected** (they go through gallery, and the
  thirty-four numbers agree digit for digit)
- `compiler.exe` is still the 19:21 one, and `gallery.py` passes against it

### Three options

1. **Add a page file** (16 GB, say). The most direct: the commit limit goes from
   98 GB to 114 GB. But it is a system setting, and it was left alone.
2. **Look at antt's allocation-failure path** (in `AnTT`) and make it return an
   error instead of crashing. An upstream fix, wide in reach, permanent.
3. **Reduce compiler.rt's computation** (not its size). The least certain.

## 24. antt nf's memory: 640 GiB down to 16 GiB

### The cause: `--memory-limit` is **per task**

Two arguments of `antt nf`:

- `--memory-limit SIZE` — the most memory **one task's** values may take
- `-j N` — up to N threads; **defaults to the CPU's thread count**

This machine has **20 cores**, and `rattlec`, `real.py` and `matrix/run.py` all had
`--memory-limit 32GiB` hardcoded:

```
32 GiB (per task) × 20 cores = 640 GiB reserved
```

A 16 GB machine was always going to die. **It was not that antt needs 640 GiB to
elaborate compiler.rt; it was asked to reserve that much.**

### Measured

| Configuration | Result | Peak |
|---|---|---|
| 20 cores × 32 GiB (old) | segfault | — |
| `-j 1 --memory-limit 8GiB` | exit 0, 1.36 MB out | — |
| `-j 2 --memory-limit 8GiB` | exit 0, 1.36 MB out | **9215 MB** |
| `--no-cache -j 1 --memory-limit 12GiB` | segfault | — |
| `--no-cache -j 1 --memory-limit 16GiB` | segfault | — |

**The cached path peaks at 9.2 GB, which a 16 GB machine carries. A full recompile
needs more.**

### What changed

The literals in `rattlec`, `real.py` and `matrix/run.py` became:

```rust
fn nf_jobs() -> String  { env RATTLE_JOBS,    default "2"    }
fn nf_memory() -> String { env RATTLE_MEMORY, default "8GiB" }
```

**The reservation drops from 640 GiB to a 16 GiB ceiling, peaking at 9.2 GB.**

### One step short: a full recompile

`--no-cache` segfaults at both 12 GiB and 16 GiB. **That is why `bootstrap.py`'s
`gen 0` still fails** — rattlec rewrites `Real.antt` on every run (`--gui` swaps
the source), so the cache is always cold.

**So on a 16 GB machine**:

| Scenario | Works |
|---|---|
| `rattlec --gui` | yes (peak ~9 GB) |
| `rattlec -o out.exe` (cache warm) | yes |
| `rattlec -o out.exe` (cache cold) | **no**, needs more |
| `bootstrap.py` | **no**, stops at `gen 0` |

### Another layer: rattlec elaborated twice

rattlec ran `antt check` and then `antt nf` — but `nf` checks the file itself. So
a program was elaborated **twice**, and both intermediate structures held memory
at once. With that redundant check gone, `compiler.rt` succeeds at 4 GiB **once
the cache is warm**.

### Exact numbers for a full elaboration

`--no-cache`, so no cache to lean on — which is what `bootstrap.py`'s `gen 0`
faces:

| `--memory-limit` | Result |
|---|---|
| 3 GiB | `ResourceLimit` |
| 4 GiB | `ResourceLimit` |
| 5 GiB | `ResourceLimit` |
| 6 GiB | `ResourceLimit` |
| **8 GiB** | **segfault** |
| 12 GiB | segfault |
| 16 GiB | segfault |

**It dies when there is enough memory and reports cleanly when there is not** —
the same shape as the original 3/4 GiB split, only moved. That is an antt bug,
and no limit gets around it.

### An extra finding: antt segfaults on an absolute path

Same arguments:

```
antt nf ... src/Real.antt        → exit 0
antt nf ... D:/.../src/Real.antt → exit 139 (segfault)
```

`rattlec` passed the `canonicalized` absolute path, so it always took the crashing
one. It is relative now (`src/Real.antt`; cwd is `temp/rattlec`). **That is an
upstream antt bug.**

## 25. The cause: the size of a committed chunk

### The earlier verdict was wrong

Section 23 called this "an antt bug: it crashes when there is memory and reports
when there is not". **That verdict is wrong.**

The mechanism is `demand` in `antt-platform`: it reserves a large mapping whole
(`MEM_RESERVE`, nothing committed) and commits a chunk whenever a page is touched.
**The chunk is `CHUNK`.**

`commit_span` rounds **down** to the chunk's start:

```rust
let from = (at & !(CHUNK - 1)).max(start);
let to = (from + CHUNK).max((at + len).min(end)).min(end);
```

`CHUNK` was **4 MB**. A touch near the end of a chunk committed the whole 4 MB,
of which only the last pages were wanted — **three quarters thrown away**.

Added up: a full elaboration of `compiler.rt` committed **2349 chunks × 4 MB =
9.4 GB**, against **9 GB of commit** on this machine (no page file). The 2349th
`VirtualAlloc` was refused, `commit` returned false, `CONTINUE_SEARCH`, nothing
else handled it — **exit 139, no output**.

**What "crashes when there is memory, reports when there is not" really meant**:
two **different** ceilings. `--memory-limit` bounds **one task's values**;
`commit` bounds **how many pages the whole process holds**. Enough of the first
and not of the second is exactly the crash.

### The fix

`CHUNK` went from **4 MB to 1 MB**. The waste per rounding drops in absolute terms
from 3 MB to 0.75 MB.

Measured on `compiler.rt`, full elaboration (`--no-cache`), `-j 1 --memory-limit 7GiB`:

| Chunk | Result |
|---|---|
| 4 MB | **exit 139, no output** (2349 commits, 9.4 GB, refused) |
| **1 MB** | **exit 0, 1.45 MB out** (the same input) |

### Result

`bootstrap.py` is back: `gen 0  rattlec  690176 bytes`, then every stage through
`mahjong`, **exit 0**. It had been failing since the ui crate grew, and that
conclusion can be withdrawn.

`rattlec` and `real.py` now default to `-j 1 --memory-limit 7GiB` (was
`-j 2 --memory-limit 4GiB`): what runs out is the **committed total**, and one
task with a big limit beats two with a small one.

### A by-product

`antt` now **says so when a commit is refused** (the failure path from section 24):

```
antt: out of committed memory: the system refused more pages
(the usual cause is a small commit limit with no page file).
```

instead of a silent 0xC0000005. That change is what made this root cause
**visible** — before it, every investigation had exactly one piece of information.

## 26. From showing controls to building interfaces

### Layout: `hbox` / `end`

Until now the shell had **one axis**: everything stacked, and a `grid` or a `table` were
the only ways to put things side by side. Enough to show controls, not enough to build
an interface — a toolbar beside a canvas cannot be expressed.

`hbox` (kind 34) opens a horizontal run and `end` (kind 35) closes it. **They nest, and
the nesting is real recursion**: `draw_from` takes a start index and returns where it
stopped, so an hbox may hold an hbox.

No other container nests: `grid` consumes the `cell`s after it, `select` the `selectable`s
up to `select_end`, `table` the `tcol`/`row`/`tcell`s up to `table_end`, `canvas` the
`fill`/`line`/`mark`s up to `canvas_end`. **hbox/end is the only pair.**

The renderer cannot lay out sideways (its page is vertical), so an hbox's contents are
**indented**. The real side-by-side only exists in the window.

### Rich text: `rich`

Kind 36: text, a style set of bits, a colour. Bits are 1 bold, 2 italic, 4 underlined,
and they stack. Colour is `0xRRGGBB`, with 0 meaning the theme's.

Every piece of text used to have **the same style** — a warning could not look different
from the sentence after it.

### Keyboard: `on_key`

The third callback, optional. **A printable key is its ASCII** (`b'q' as u32`), the rest
start at `0x100` (Enter, Escape, Tab, Backspace, the four arrows, Delete, Home, End,
PageUp, PageDown).

`calculator.rt` uses it: digits, the three operators, Enter for `=`, Escape for `C`,
every one folded back into `on_click` so the state machine has one definition.

**One key a frame** (the first pressed). Two keys means two frames.

### Pointer and drag: `on_move` / `on_drag`

`on_move(state, x, y)` fires when the pointer's place changes, `on_drag` when a canvas
is dragged. Coordinates are **panel** coordinates, not the control's — the program
scales them itself, since only it knows the canvas's scale.

`on_move` fires **only on a change**: the shell remembers the last place it reported and
says nothing about a frame where the pointer did not move. Reporting every frame would
rebuild the view every frame, which a program with no hover effects should not pay for.

A `canvas` is now **drawable and interactive**.

### Paths: no hardcoded absolute paths left

- Two `D:/simpletasks/anthropic-repos/...` in `gen_shim.py`: now derived from the
  script's own location.
- The rustc toolchain under `C:/Users/iamse/.rustup/...` in seven scripts: now `$RUSTC`,
  then whatever `rustc` is on PATH, then the bare name.

**A junction cannot be relative**: `rust-backend/miri/target` points at
`temp/rust-backend/miri` (because `cargo miri` hard-codes `<workspace>/target`).
`mklink /J` resolves a relative path to an absolute one before storing it, and
`fsutil reparsepoint query` shows the absolute path is what is stored — **there is no
relative form**. So `dev/repair-links.ps1` was added: it recomputes the target from where
the repository is now, removes the old link and recreates it, and running it twice is
safe. Run it once after moving the repository.

## 27. Spacing: a page that can be tight or roomy

### What was missing

Every gap between controls was egui's default and a program could not change it. So:

- a long list of buttons could only be that loose, and a few dozen rows filled the
  window;
- a sparse page could only be that tight and looked cramped.

`spacer` (kind 14) inserts blank space, but that is **one stretch**, not "everything
after this".

### `spacing` (kind 37)

Takes a horizontal and a vertical gap in points. **From there on, every control uses
it** — including the contents of an `hbox` opened later.

The shell sets it with `ui.spacing_mut()`, which egui keeps until the panel ends. So a
program sets it once at the top, or again midway where it wants a looser stretch.

`gallery.rt`:

```rattle
ui::spacing(2u32, 2u32);       // tight
ui::button("紧凑的一行", 110u32);
ui::button("另一行", 111u32);
ui::spacing(8u32, 4u32);       // back to the default
```

### Why not font size and colour too

There are already three heading levels, and `rich` covers colour.

The real gap is a **theme** (panel colour, accent). That needs either a change to
`draw`'s signature or a theme in the stream. Left for the next round, because it
means deciding whether a program picks its own or the window does.

## 28. Themes: the program picks its own colours

### What was missing

Every window was egui's dark theme and a program could not change it. A warm
background, or an accent other than the default blue, was not available.

### `theme` (kind 38)

Takes a background and an accent. **From there on, every control uses them.**

0 means "leave this one alone", so a program can change only the background.

Applied with `ctx().set_visuals()`, so egui shows it from the next frame.

### What it deliberately does not touch: the cell's four shades

A cell's 0/1/2/3 shades mean **light square, dark square, selected, a legal
target**. They carry meaning, not decoration, so a theme must not repaint them —
a board would stop being readable.

So the theme touches `panel_fill` and the accent only.

### Why not font size

There are already three heading levels, which is enough.

## 29. `state` from 16 words to 64

### Why

`state` was `[u32; 16]` — 64 bytes. A program whose state is worth calling real
does not fit: a document, a table, a project is more than 64 bytes.

This was the hardest limit at the language level — not the library, the signature.

### What changed

`[u32; 16]` → `[u32; 64]` (256 bytes), 79 places across 6 demo programs.

**No restructuring.** The signature is the same signature, only longer. Existing
programs need **not change a word** — they use the first 16 words and leave the
other 48 alone.

### What had to follow

| Place | Why |
|---|---|
| `rattlec`'s `__WORDS__` | the shell's `state: [u32; N]` |
| every `.rt`'s `[u32; 16]` | the program's own signature |
| `wrap.py`'s default state | `[0u32; 64]` |
| `render.py`'s `--state` | the same |
| `guienv.py`'s state literal | 16 elements → 64 |

**A trap worth writing down**: `games.rt` says `[0u32; 16]` — **with a 0** — and
`sed 's/\[u32; 16\]/.../'` does not match it. Scan for `u32; 16`, not `[u32; 16]`.

### Why not go further

256 bytes covers a program whose state fits on one screen. A state as large as a
document still does not — and then the question is a different one: **allocate in
the program and keep a handle in `state`**. That is another decision (a pointer in
`state`, or an index?), not a change from 64 to 4096.

### Checked

```
bootstrap.py  exit=0
  gallery 39 kinds, all as drawn
  calculator ... 7 key sequences agree
  xiangqi occupied=32 legal=46 reply_legal=1
  chess   occupied=32 legal=20 reply_legal=1
  gui   text=2 heading=1 button=2 value=1 tile=34
  mahjong 23 agree, 0 differ
```

None of the six demos changed behaviour — they use the first 16 words only.

## 30. The self-hosted compiler: six tokenizer faults

### Where it started

`corpus.py` runs every Rattle file in the repository through the compiler and hands
the result to rustc. The first numbers were:

```
720 Rattle files
  696 copied
  138 copied, and rustc accepts the result
  558 copied, but rustc refuses
```

**Most of those 558 were not types or names at all. They were tokens the tokenizer
did not know.**

### What was wrong

| Symptom | Cause | Fix |
|---|---|---|
| rustc read `32:25:` as an item | the `warning:` went to **stdout**, into the source | diagnostics go to **fd 2** now (`eput`/`etext`/`eput_num`/`eplace`) |
| `cannot find type Simd` | `use core::simd::Simd;` was dropped as a Rattle module | only a `use` of something other than `core`/`alloc`/`std` is dropped |
| `expected expression, found =` | `to ^= 9` arrived as `to ^ = 9` | `punct_len` grew `%=` `^=` `&=` `|=` |
| `expected {, found =` | `1..=depth` arrived as `1 .. = depth` | `..=` is **three bytes**, and `punct_len` can now return 3 |
| `expected {, found '0'` | `b'0'` arrived as `b` and `'0'` | the name branch looks for `b'` first |
| `*word > > 1` | `>>` was **deliberately** two tokens, for `Vec<Vec<u8>>` | that comment was wrong: **rustc splits it itself**. `>>` is one token |

### A fault in the test scripts

`corpus.py` and `features.py` passed the **source text** as the argument. Windows
allows 32767 characters on a command line and `compiler.rt` is 40 KB, so the long
files never arrived at all.

They pass the **path** now, which the compiler already knows how to read. rustc
also gained `--edition 2021`: the 2015 default refuses `async fn` and a bare
`use core::`, and the corpus is full of both.

### Result

```
720 Rattle files
  687 copied
  382 copied, and rustc accepts the result      <- was 138
  305 copied, but rustc refuses (Rattle's own syntax)
  33 refused by the check
```

**138 to 382, 2.8 times.** The rate went from 19% to 56%.

`refused` rose from 24 to 33 because with `>>` and `..=` right, more files reach the
arity check, and there Rattle's `inl` (a sum-type injection) counts as two
arguments — a **false alarm**, noted under "Unresolved" below.

### What the remaining 339 are

Nothing in the first dozen is a tokenizer question any more:

- `#[derive(Drop)]` — a Rattle derive with no Rust spelling
- `portable_simd` — a nightly feature
- `use o3_sources::Builder` — a Rattle crate
- `mod steps;` — a cross-file module, which one file cannot contain
- `⊥` — Rattle's own notation
- macro expansion (`macro expansion ends with an incomplete expression`)

These need **semantics**, not another handful of tokens — which is what "no type
or name resolution" actually meant.

## 31. Another layer of the corpus: literals and contract clauses

### Where it started

After section 30 took 138 to 382, the rest needed classifying rather than reading
the first dozen. `tools/classify.py` buckets every file by the first failure.

The three biggest buckets were all literals:

| Count | Symptom | Cause |
|---|---|---|
| 17 | expected at least one digit in exponent | the exponent was only looked for after a decimal point, so 1e-46 became 1e - 46 |
| 11 | character literal may only contain one codepoint | char_len only knew single-byte characters |
| 10 | out of range hex escape | b"ab\xff" split into b and the string, so \xff landed in a plain string |

### What was wrong

| Symptom | Cause | Fix |
|---|---|---|
| 1e-46 | the exponent was only looked for after a fraction | num_end looks for e and a sign after an integer |
| byte <<= small | <<= split into << and = | punct_len grew <<= and >>=, three bytes each |
| a non-ASCII character literal | char_len handled single bytes only | wide_len measures one codepoint |
| b"ab\xff" | b and the string came apart | the b prefix is handled in one place: b'0' b"ab" r"a" r#"a"# br"a" |
| the # of r#"a"# | raw strings were not recognised | raw_len: r, any number of #, a quote, the same # again |

### Contract clauses are dropped whole

Rattle keeps its specifications in the same file as the code:

    requires { depth < N }
    ensures { result.whole ≡ whole }
    ghost Value = { K };
    panics_only_if { AnttMayPanic };

None of it has a Rust spelling. Left in, rustc reports an unknown start of token,
**which looks like a tokenizer fault and is not**: a whole clause should be gone.

So four keywords are recognised, each skipped past its braces to the first {,
and then past the , or ; that closed it where one did.

**A trap**: `tok_is` insists the token be exactly n bytes, and `ensures` is
seven, `requires` eight, `panics_only_if` fourteen. Comparing with n=5 never
matched — `ghost` worked at first and the others did not, because `ghost` is
exactly five. `head_is` was added: it compares the first n bytes and leaves the
length to the caller.

A side effect: the arity false alarms on calls inside `ensures` went away with
them, because the call was inside the clause being dropped.

### Not solved

Of what is left, the first buckets are `portable_simd` (nightly), `mod steps;`
(cross-file), `cannot find type Builder` (a Rattle crate), `#[partial]` (a
Rattle attribute), subscript notation, and `λ` (Rattle's lambda).

## 32. The memory wall: one mprotect committed 64 MB

### Symptom

Once `compiler.rt` reached 1400 lines, `rattlec` would not run at any limit:

```
antt: out of committed memory: the system refused more pages
```

The machine had 10-11 GB of commit free (qemu 5.5 GB, Cherry Studio 2.7 GB, vmmemWSL
2.6 GB, Intel graphics 2 GB held the rest) and it wanted over 12 GiB.

The number was odd: at 1105 lines ~9 GB was enough, at 1400 it needed over 12 -- about
**8.6 MB per line**.

### Root cause: two constants multiplying

`antt-platform`'s `mprotect` committed the whole span, one 4 KB step at a time:

```rust
while at < end {
    if !demand::commit_span(at, 4096, false) { return -1; }
    at = (at & !(4095)) + 4096;
}
```

and `antt-appendvec`'s `ensure_writable` widened its writable frontier in 64 MB steps:

```rust
let want = upto.div_ceil(CHUNK).saturating_mul(CHUNK).min(self.len);   // CHUNK = 64 << 20
mprotect(start + have, want - have, PROT_READ | PROT_WRITE);
```

So every appendvec that outgrew its frontier charged for 64 MB of pages -- committed,
and never written to.

A few hundred of those is about 8.3 GB, which is the ~9 GB peak.

**Linux was unaffected**: mprotect commits nothing there. On Windows a commit is charged
against the commit limit.

### The fix

The `writable: bool` in `demand` was for exactly this, and was only ever set at `mmap` time.

Now `mprotect` only marks a demand range writable and returns 0. A touch faults, `on_fault`
commits one 1 MB chunk, and the instruction is retried -- the path that was already there
(`commit_span(at, 4096, only_writable=true)`) and never reached.

`PROT_NONE` is unchanged: the point of one is that a touch faults.

### Measured

`compiler.rt`, 1400 lines, no page file:

| Limit | Before | After |
|---|---|---|
| 7 GiB | — | antt's own ResourceLimit |
| 8 GiB | — | **exit 0, 811008 bytes** |
| 10 GiB | out of committed memory, exit 3, nothing printed | **exit 0** |
| 12 GiB | out of committed memory | **exit 0** |

**From over 12 GiB to at most 8 GiB**, and `nf_memory`'s default went from 7 GiB to 8.

**The failure changed character too**: it used to be the OS refusing pages, and is now
antt's own limit -- what is reported is the one in force.

### What it unblocked

`bootstrap.py` runs end to end again, including **stage 2's identical output**: `rattlec` and
the self-built compiler turn `compiler.rt` into the same Rust. That was the one check
every change made while the wall stood had been missing.

## 33. Unresolved

1. **The real standard library.** `antt nf` over the full `core` aborts in the `antt-terms`
   thread because the process runs out of **commit** memory (34 reservations totalling 135 GB
   against a 98 GB commit limit, with no page file on this machine). With commit memory free the
   same run gets past the crash and then needs ~2 G steps, so it is a resource limit, not a bug.
   The front end then refuses the real `core` with `invalid "a slice or a dyn needs a pointer"`:
   `Names/WrittenTypes.antt` has no `macro_type` case, so any macro-written type in the library
   falls through.
2. **A generic type whose field mentions its own parameter** (end of section 4).
3. **Everything except `system_call` in the runtime.** `map_pages`, `spawn`, `wait`, `wake` and
   the `library/os` calls still print as `0`. They need `std::fs`/`thread`/`sync`/`alloc`.
   `system_call` works (section 8).
4. **`dyn`, coroutines, SIMD, atomics and function pointers** are placeholders.
5. **Proofs are erased** (by design).
6. **The self-hosting compiler has no types and no name resolution** (section 11). It only
   checks whether a call's name is defined in the file and whether the arity matches; it has no
   scopes (a local and a function of the same name cannot be told apart), no types, and the
   emitter still walks a flat token stream rather than a tree. The 558 corpus files that do not
   compile all need one of those, or Rattle's macro and specification languages — none of them
   are tokenizer problems.
7. **The self-hosting compiler's `&str` is `&'static str`.** Rattle's `&str` is
   `RefStr { bytes: *const u8 }`, which has no lifetime to give, so the output spells it
   `&'static str`. That is enough for programs that only pass strings around, and not enough for
   one that calls `sys::ui_text`.
8. **`rattlec`'s template mounts only four crates** (`core`/`alloc`/`mystd`/`ui`). A real Rattle
   program uses `Vec`/`Result`/`String`, and `rattlec` refuses it outright (`no such macro`).
   That is why the two paths cannot be compared on the corpus in section 11, and it is the other
   face of the "real standard library" item above.
9. **`antt nf` segfaults on `compiler.rt`** (section 23). Exit code `0xC0000005`, empty stderr.
   Below 3 GiB it reports `ResourceLimit`; at 4 GiB and above it crashes — in the
   allocation-failure path. This machine has no page file and 9 GB of commit free.
   `bootstrap.py`'s `gen 0` fails because of it; `--gui` and the renderer are unaffected.

---

## Appendix: how to verify again

```powershell
# front end and transpiler
cd D:\simpletasks\anthropic-repos\AnTT; cargo build -p antt
cd ..\rust-backend; python run_tests.py; python verify.py
cd matrix; python run.py
cd ..\rattlec; cargo build --offline

# a real tool
cd ..\TestDemos\mahjong; python build.py; python checks/crosscheck.py

# the self-hosting compiler (section 11): one command for every check
cd ..\rust-backend\selfhost\tools; python bootstrap.py

# or one at a time
python generations.py 5     # stability across generations
python corpus.py            # coverage over 720 files
python gui.py               # the mahjong GUI's control stream
python gallery.py           # the gallery: sixteen controls
python calculator.py        # the calculator: its stream and seven key sequences
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png   # draw a picture
```

`bootstrap.py` prints the result of each stage. Measured at 4 minutes 27 seconds, because it
compiles `compiler.rt` a dozen times — three of them for the generation check, each of which
compiles it once more to compare.
