# Rattle → Rust → native

English. The Chinese original is [`README.md`](README.md).

A transpiler route: take Rattle source through the reference front end (AnTT) to MIR, print that
MIR as Rust, and let `rustc` produce a native binary for whatever host.

```
Rattle source → (reference front end, AnTT) → MIR → (this: MIR → Rust, AnTT) → .rs → rustc → exe
```

The front end is the existing one (`Rattle/reference/`), written in AnTT and running on Windows
since the AnTT port. This folder adds the missing piece: `src/Rust.antt`, a MIR-to-Rust printer
written in AnTT.

This is a **transpiler, not a backend**. It reuses the front end and touches none of the 830k
lines of `compiler/`. The price is the verification: the backend theorem is about the x86 backend,
not this one. The safety argument is the one TypeScript makes — the source was checked, the output
still has to pass `rustc`'s borrow checker, and the transpiler is the new trusted base.

## Running it needs the two upstream trees beside it

`antt-project.json` mounts the front end and the standard library by relative path:

| Mount | Path |
|---|---|
| `RattleReference` | `../Rattle/reference` |
| `RattleLanguage` | `../Rattle/logic/semantics/language` |
| `RattleDenotation` | `../Rattle/logic/semantics/denotation` |
| `RattleTrees` | `../Rattle/logic/semantics/trees` |
| `std`, `native` | `../AnTT/lib`, `../AnTT/lib/native` |

So this folder is cloned **next to** `Rattle/` and `AnTT/`:

```
anthropic-repos/
├── Rattle/         anthropics/rattle  (subtree: rattle/)
├── AnTT/           anthropics/rattle  (subtree: antt/)
└── rust-backend/   this repository
```

It also needs `antt.exe` built from `AnTT` (`AnTT\target\debug\antt.exe`) and
`rustc`. The upstream trees are Apache-2.0 and are not part of this repository.

## What runs

```powershell
cd D:\simpletasks\anthropic-repos\rust-backend

python run_tests.py       # the MIR corpus: 16 hand-written programs
python verify.py          # 9 programs through five gates, Miri included
cd matrix; python run.py  # 38 small programs, one per feature
python real.py 'fn main() -> u8 { 42 }'   # any one program, end to end
```

Current state: **MIR 16/16, verify 9/9, matrix 38/38.**

`rattlec/` holds the same pipeline as a program:

```powershell
cd rattlec; cargo build --offline
rattlec.exe input.rt -o output.exe
```

It writes its intermediate files under `build/` beside the output.

## `selfhost/`: a compiler written in Rattle

`selfhost/compiler.rt` is a Rattle compiler written in Rattle. It **emits a native
binary**:

```
compiler file.rt -o out.rs "rustc -O out.rs -o out.exe"
```

It writes the complete `.rs` itself (shim, program, wrapper) and runs rustc. `rattlec`
compiles it, it compiles itself, and every generation after the first produces the
same Rust byte for byte. `tools/bootstrap.py` checks all of it in one command. **It used to stop at
`gen 0`** (antt segfaulted; fixed): `antt nf` segfaulted on `compiler.rt` (`0xC0000005`; see section 25 of
`CHANGELOG.md`). The other steps still pass against the older `compiler.exe`.

```powershell
cd selfhost/tools; python bootstrap.py
```

See [`selfhost/README.md`](selfhost/README.md) for what it covers, what it checks, and
what it cannot do. In short: it copies the token stream and rewrites the handful of
places where Rattle differs from Rust, so it needs no type checker to be right about
the subset it handles. It also points at every Rattle file in the repository and
reports how far that reaches -- 138 of 720 end to end, which is the honest number and
not the one that sounds good.

`real.py` writes `src/Real.antt` (a project that calls `RattleReference.Program.Crates.compile`),
runs `antt nf` to get the Rust, writes `out/real.rs`, builds it with `rustc`, and runs it. It
takes the program as one argument:

```powershell
python real.py 'use mystd::vec::Vec; fn main() -> u8 { let v = Vec::from(5u8); v[0] }'
```

## Files

| File | What it is |
|---|---|
| `src/Rust.antt` | the MIR → Rust printer, written in AnTT. The core of this folder. |
| `real.py` | one program end to end: build the `core`/`alloc`/`mystd`/`prog` crates, compile, emit, rustc, run. Also exposes the diagnostics (`verdict`, `refusal`, `all_rust`, `unsafe_main`, `main_id`). |
| `run_tests.py` + `mir.py` + `gen_tests.py` | the MIR corpus: 16 hand-written MIR functions, generated into `src/Tests.antt`, emitted in one `antt nf`, compiled, run, compared. |
| `verify.py` | nine programs through five gates, Miri included. |
| `matrix/` | 38 small Rattle programs, one per feature. See `matrix/README.md`. |
| `miri/` | a Cargo crate the generated Rust is dropped into, so `cargo miri run` can check it. |
| `rattlec/` | the same pipeline as a program: `rattlec input.rt -o output.exe`. No dependencies. |
| `antt-project.json` | the project: mounts `RattleReference`, `RattleLanguage`, `RattleDenotation`, `RattleTrees`, `std`, `native`. |

## The tools in `selfhost/tools/`

`bootstrap.py` runs them all in one command. To run one alone, this is the index; what each
checks, and how to read the result, is in [`selfhost/README.md`](selfhost/README.md).

| Script | What it checks / does |
|---|---|
| `render.py` | **draws the control stream to a PNG**. An egui window's pixels cannot be captured (a flip-model swapchain), so it draws it itself: the real bytes, an approximate layout. `python render.py ../../TestDemos/gallery/gallery.rt gallery.png` |
| `gallery.py` | the control gallery: a count for each of the thirty-seven kinds. One that was never implemented, or whose kind byte does not match, counts as zero |
| `calculator.py` | the calculator's stream, plus seven key sequences |
| `gui.py` | the mahjong GUI's stream (34 tiles) |
| `guienv.py` | the workbench's stream (unselected and selected), and whether `run` really executes and reads the output back |
| `games.py` | legal opening moves for both games (42 and 20) and the board grids (90 and 64 cells) |
| `mahjong.py` | 23 shanten cases, the products of both paths compared |
| `wrap.py` | adds the shim, calls rustc, `tally` (counts by kind), `publicize` (makes the entry points `pub`) |
| `gen_shim.py` | turns `SHIM` in `rattlec/src/main.rs` into `SHIM_TEXT` in `compiler.rt` |
| `generations.py` | compiles `compiler.rt` with the previous generation's product, and requires byte-identical output |
| `corpus.py` | points the compiler at every Rattle file in the repository and reports how far each gets |
| `features.py`, `harness.py` | the programs in `selfhost/tests/`, and the upstream examples |
| `compare.py`, `equivalent.py` | compile the same program on both paths and compare the products |

## The three crates a program is compiled against

`real.py` builds a minimal library, because the real one does not fit (see below).

* **`core`** — `marker` (`copy`, `send`, `sync`, `unpin`, `drop`, `clone`, `Sized`), `ops`
  (`Fn`/`FnMut`/`FnOnce`), `ops2` (`Deref`/`Index`/`From`, each with its `#[lang = …]`), and
  `prelude` (`Option`, `Iterator`, `IntoIterator`, `Range`, with impls for `Range<u8>`).
  These lang items are load-bearing: `copy` decides `read` vs `take`, `index` is what `v[0]`
  lowers through, `iterator`/`into_iterator`/`range` are what `for` needs.
* **`alloc`** — `boxed::Box<T>` (`new` + `Deref`).
* **`mystd`** — `vec::Vec<T>` (`data: T`, `from`, `Index<usize>`).

The name `mystd` is deliberate: the project already mounts `std` (→ `AnTT/lib`), and a second
crate of that name is refused with `an import names nothing that is visible`.

## What the emitter does

| MIR | Rust |
|---|---|
| `assign l (binary (add wrapping) t a b)` | `l = a.wrapping_add(b);` |
| `cond c t f` | `if c { … } else { … }` |
| `loop b` / `exit 0` | `'b0: loop { … break 'b0; }` |
| `block b` | `'b0: { … }` (labeled block) |
| `switch o (arm keys body rest)` | `match o { 0 \| 1 => { … } _ => { … } }` |
| `call d (function id args) a` | `d = f<id>::<…>(a);` |
| `construct t 0 fields` | `T { f0: a, f1: b }`, or `[a, b, c]` for an array |
| `extract o _ i` | `(o).f<i>` |
| `load p` | `unsafe { p }`, or `unsafe { ::core::ptr::read(::core::ptr::addr_of!(p)) }` behind a raw pointer |
| `store p o` | `unsafe { p = o; }` |
| `address_of p` | `unsafe { &raw mut (p) } as *mut _` |
| `with_storage p t body` | `MaybeUninit::<T>::uninit()` + `as_mut_ptr()` |
| `return o` | `return o;` |
| `abort _` | `panic!("abort");` |

Types: `generic i` is `G<i>` below `parameter_count`, otherwise the term it names. Type
definitions are emitted once per program, deduplicated across functions, with
`#[derive(Clone, Copy)]`.

Constants print as `(N as T)` with a 20-digit decimal conversion, so full `u64` literals survive.
Ids print as 20 digits too, because `FunctionId`/`TypeId` are hashes.

## AnTT review

Before the transpiler runs, the program has to pass AnTT's front end. `real.py` and `verify.py`
both call `antt nf verdict`; anything other than `accepted` stops the run.

That verdict comes from `RattleReference.Program.Crates.compile`, which runs the eight check
modules under `reference/src/Checks/`:

| Module | What it refuses |
|---|---|
| `Names` | imports that fail, names that clash, cycles of supertraits |
| `Placement` | declarations and modifiers that may not stand where they are |
| `Impls` | impls and headers that are not allowed |
| `Operands` | literals and built-in operations that need a type they do not have |
| `Exhaustiveness` | a `match` that does not cover every value |
| `Constants` | a constant that cannot be evaluated |
| `Layouts` | a function whose variables do not fit in memory |
| `Boxes` | moving out of a box while leaving something behind to drop |

So the review is the front end's checks, not a proof of the contracts. The `requires`/`ensures`
obligations are discharged by `compiler/proving/`, which is Rattle code and is not part of this
pipeline.

## The verification chain

`verify.py` runs nine programs through five gates:

| Gate | What it catches |
|---|---|
| AnTT front end (`verdict == accepted`) | names, placement, impls, operands, exhaustiveness, constants, layouts, boxes |
| `rustc` | the emitted Rust does not type-check |
| Miri | undefined behavior: uninitialised reads, dangling pointers, data races |
| unsafe count | the MIR's `load`/`store`/`address_of` count must equal the Rust's `unsafe {` count |
| expected value | the binary prints what the program should |

```
ok   constant       antt=42    rust=42    miri=ok unsafe=0/0   expected=42
ok   arithmetic     antt=(ops) rust=42    miri=ok unsafe=2/2   expected=42
ok   if_else        antt=(ops) rust=100   miri=ok unsafe=6/6   expected=100
ok   while_sum      antt=(ops) rust=45    miri=ok unsafe=26/26 expected=45
ok   nested_while   antt=(ops) rust=12    miri=ok unsafe=39/39 expected=12
ok   call           antt=(ops) rust=42    miri=ok unsafe=6/6   expected=42
ok   recursion      antt=(ops) rust=55    miri=ok unsafe=19/19 expected=55
ok   match          antt=(ops) rust=20    miri=ok unsafe=7/7   expected=20
ok   struct         antt=(ops) rust=10    miri=ok unsafe=37/37 expected=10
```

`antt=(ops)` means the denotational semantics produced a tree with memory operations rather than
a `pure` value, so it could not be read off directly. Only `constant` reduces to a `pure` value;
the rest need a driver that answers the tree's operations, which the semantics does not include
(the `compiler/interpreter` is Rattle code and needs the x86 backend).

The unsafe count is `unsafe_ops` in `src/Rust.antt`: it walks the MIR and counts `load`, `store`
and `address_of`. The emitter emits exactly one `unsafe {` for each, so the two numbers must
match. A transpiler that invented an `unsafe` block, or dropped one, fails here.

Build products go to the repository's `temp/`, not into the source tree:
`../temp/antt` for AnTT (set in `AnTT/.cargo/config.toml`), `../temp/rust-backend/out`
for these scripts, and `../temp/rust-backend/miri` for Miri (`miri/target` is a junction
to it, because cargo-miri's runner writes to `<workspace>/target` regardless of
`CARGO_TARGET_DIR`).

Miri needs `rust-src` and the `miri` component of the pinned nightly:

```powershell
rustup component add rust-src miri --toolchain nightly-2026-08-15-x86_64-pc-windows-msvc
cd miri && cargo miri setup
```

The `combined` matrix case goes through the same five gates by hand: AnTT 131, rustc 131,
Miri clean, unsafe 37/37, expected 131.

## Differences from upstream Rattle

This folder is new; the fixes to the front end are in `Rattle/`. Together they are the whole
departure from upstream. The authoritative list of commits is `CHANGELOG.md` at the root of
`anthropic-repos/`.

### Fixes to the reference front end (`Rattle/`)

| Commit | Bug | Fix |
|---|---|---|
| `bde79816` | `LangItems.own_method` was `λ _ _. none`, so lowering a call through a known impl fell back to `Mir.method`, which names no function — the call stayed unresolved. | implement it as the compiler does: the impl's trait, the trait's index-th method, and the impl's member of that name. |
| `f8e333ec` | `closure_value` built the closure's body only when the builder had a draft. The first pass over a function has none, so `Bodies.closures` was empty and `lower_closure` had nothing to lower. | build the body on every pass, as `compiler/elaborate/src/lib.rt` (`add_closures`) does. |
| `45333e67` | #187 `public_functions` listed a `pub` block's private functions; #193 `binds_elsewhere` numbered each λ's binders from 0, so a λ that is another's whole body did not continue its positions. | a declaration is public by its own mark, not the block's; inner λ positions continue the outer's, because antt reads `λ a. λ b. t` as `λ a b. t`. |
| `4d2211cc` | `as_parameter` asked the `values` namespace, where only const parameters live, so a written `[T; N]` lost its `T`. | ask `types`. |

### The AnTT Windows port (`AnTT/`)

| Commit | Gap closed |
|---|---|
| `ff7b45ca` | every platform call routed through a new `antt-platform` crate: `libc` on unix, the Win32 equivalent on Windows. |
| `c8583646` | a real build id on Windows (the SHA-256 of the executable) and process memory from `GetProcessMemoryInfo`/`GlobalMemoryStatusEx`, so the cache and the meters work. |
| `edb2918e` | #167 `antt fmt` wrote a temporary file and renamed it, losing the owner/group and splitting hard links; #223 a control character in a project file's name went to the terminal. |
| `e8fd6a3e` | silence the ELF build-id reader on Windows. |

### Fixes in the emitter (`rust-backend/src/Rust.antt`)

| Problem | Fix |
|---|---|
| a call printed no type arguments, so `Box::new` came out as `fn new<G0>(…) -> Box<Box<u8>>` | `Mir.function` carries a `List GenericArg`; `funcref` prints `::<…>`, and `type_arg_name` tells a parameter from a table term. |
| `[T; 3]` printed as `[(); 0]` | a term index is global: below `parameter_count` it names a parameter, at or above it a table term. `ty`, `type_arg_name`, `const_text` and `term_name_at` all subtract `parameter_count`. |
| a raw-pointer `load` moved a non-`Copy` value, which Rust refuses | print `::core::ptr::read(::core::ptr::addr_of!(…))` for a `deref`, and a plain `unsafe { … }` otherwise (the plain form is required: `&raw mut` of a temporary is rejected, which is what broke `closure` and `for_loop`). |
| `Fn::from` / `Fn::call` methods printed by their trait | print the `Fn`/`FnMut`/`FnOnce` call form. |
| `[value; n]` printed as `[value; 0]` — the repeat's length lives in the type | `Mir.intrinsic (Mir.repeat (Mir.array _ n))` now reads `n` out of the type. |
| a system call printed as `0` | `Mir.intrinsic (Mir.system_call name) args` prints `unsafe { name(args) }`, over a shim on `std::io`; the unsafe count counts it. |

### The function bound

`functions_rust`, `all_type_ids_from`, `all_called_from`, `called_rust` and `unsafe_program_from`
each carried a hard upper bound of `64` — "the first 64 functions are the core library". Adding a
library crate pushed `main` past it, so functions went missing and the unsafe count came up short.

They are `abbrev pub function_ceiling : ℕ` now (one in `template.antt`, one in `real.py`, value
256), and `rattlec` **checks `main_id`** against it, refusing with a message rather than printing a
program with functions missing.

The bound cannot be removed: `Program` does not say how many functions there are
(`functions : FunctionId → Option Function`), so any walk has to choose where to stop. It is also a
**recursion depth** as much as a count — `functions_rust` is not tail recursive — so raising it
costs stack, which the comment says.

## What is not here

1. **The real library.** `antt nf` over the full `core` aborts in the `antt-terms` thread because
   the process runs out of **commit** memory — 34 reservations totalling 135 GB against a 98 GB
   commit limit, with no page file on this machine. With commit memory free, the same run gets
   past the crash and then needs ~2 G steps, so the limit is resources, not a bug. The front end
   then refuses the real `core` with `invalid "a slice or a dyn needs a pointer"`:
   `Names/WrittenTypes.antt` has no case for `macro_type`, so any macro-written type in the
   library falls through. Both are open.
2. **A generic type whose field mentions its parameter.** `define_in` uses `data_type` for a
   generic type, whose fields are `Mir.generic (field index)`; the written type is dropped before
   MIR. `struct Vec<T> { data: [T; 3] }` therefore cannot be expressed. See `matrix/README.md`.
3. **The runtime.** `Intrinsic::system_call`, `map_pages`, `spawn`, `wait`, `wake` and the
   `library/os` calls still print as `0`. These need `std::fs`, `std::thread`, `std::sync`,
   `std::alloc`.
4. **`dyn`, coroutines, SIMD, atomics and function pointers** are placeholders.
5. **Proofs are erased**, by design. This is the `--unproved` shape: a native binary with no
   theorem behind it.

## Why this route

It reuses the AnTT front end and needs no work on the 830k lines of `compiler/`. The cost is the
verification: the backend theorem is about the x86 backend, not this one. The safety argument is
the one TypeScript makes — the source was checked, the output still has to pass `rustc`'s borrow
checker, and the transpiler is the new trusted base.
