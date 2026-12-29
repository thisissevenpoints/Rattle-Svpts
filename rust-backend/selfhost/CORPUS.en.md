# What the corpus says

`tools/corpus.py` runs every Rattle file in the repository through the compiler and hands the
result to `rustc`. `tools/classify.py` does the same and buckets the failures by their first
error, which is what makes it possible to choose what to fix next rather than read the first
twelve and guess.

## Where it stands

| | files |
|---|---|
| Rattle files with a `#![dialect(` header | 720 |
| the compiler accepts, and rustc accepts the result | **433 (60%)** |
| the compiler refuses by its own check | 33 |
| rustc refuses the output | 254 |

The rate was 19% (138 files) when this measurement began. Everything that raised it was a
tokenizer or `emit` fault, not a type or a name.


## How the count is scoped

`classify.py` reads the `targets` attribute at the top of each file and compares it with the
host triple from `rustc -vV`. **A file that names another target is skipped** — a Linux
program not compiling on Windows is not the compiler's failure.

| Scope | Number |
|---|---|
| all 720 files | **433 (60.1%)** |
| the 648 that are for this machine | **377 (58.2%)** |

**The second is the meaningful one.** The first counted 56 files as Windows successes that
declare a Linux target and merely happened not to use anything Linux-only.

(The 12 or so borrowck files are the same kind of fault: Rattle refuses them itself, and the
corpus was counting that against the compiler.)

**This scoping does NOT explain `std::os::unix`.** After the fix, **14** files still fail with
`cannot find unix in os`, and they use Unix-only APIs WITHOUT declaring a target. That is a
real cross-platform fault, not a measurement one.
## What is left, and what each part needs

None of these is a token. Each is a different kind of work.

### 1. A program split across files (20)

`mod steps;` names a file the compiler never reads, and it compiles one file at a time.
`E0583` is the whole bucket.

Needs: a module loader, and a way to compile several files into one crate.

### Cross-file modules: attempted twice, a loss both times (reverted)

This bucket is 20 files and looked like the obvious first thing. It was done twice,
measured both times, and both times it was worse than not doing it.

| Version | Corpus accepted |
|---|---|
| does not read modules | **433** |
| reads modules (inline `mod NAME;`, path prefixes kept) | 379 |
| reads modules + drops a loaded module's `NAME::` prefix | 381 |

The second version produced the right thing: `mod lib;` with `lib::twice(21u8)` became
`twice ( 21u8 )` plus the inlined body of `twice`, with the declaration and the prefix
both gone. The corpus was still 52 files below where it started.

**Why**: once a module is read, the module's own contents have to compile too. Before,
the file stopped at a missing module and was never counted either way; now it carries
the whole module along, and modules are full of `sys::` calls, cross-crate imports and
`#[partial]`. See the items above for those.

**Conclusion**: this bucket is not solved by pasting files together. Either the front
end has to distinguish module namespaces (it does not: `is_defined` matches names flat),
or the module's contents have to compile first -- which is the work in the items above.

The code is **still there**: the declaration, the shim's `rattle_loaded_module`, and the
name in `Lang.antt`. Only `compiler.rt` does not call it. Measure the bucket before
changing the code again.
### 2. Platform-specific code (14): a semantic judgement, not a mechanical one

41 files use std::os::unix, std::os::linux or std::os::fd without naming a target, and **8 of
them call Unix-only methods** (.mode(, .read_at(, .as_raw_fd(, .chown( and so on).

**Dropping the import does not help** -- the method call is still there, and .read_at(...) is not
something to elide without changing what the program does.

So this bucket has two ways out, and neither is mechanical:

1. **Know the platform.** The compiler knows it is emitting for Windows and removes the
   Unix-only calls. That is a decision about what a program means, and it **changes semantics** --
   good for whether the output compiles, and capable of hiding real problems.
2. **Emit Rattle own std.** Rattle os module is the portable abstraction; a program should
   go through it rather than Rust std::os. That is the work in item 4.

(Measured: Rattle std/src/os/unix holds **only net, no fs**, while 15 files import
std::os::unix::fs::*. So those imports do not exist in Rattle std either.)

`use std::os::unix::fs::OpenOptionsExt;` and then `.mode(0o777)`. Rattle's own `os` module
carries the platform split; the output does not, and `.mode` does not exist on Windows.

Dropping the import does not help -- the method call is still there. The compiler would have
to recognise a platform-specific call and elide it, which is a decision about what a program
means, not a parse.

### 3. Nightly features (13)

`use core::simd::Simd;` and `portable_simd`. The output is correct; the toolchain refuses it.

Needs: a nightly compiler, or a rewrite.

### 4. Rattle's own standard library (10 + 5 + others)

`use std::lang::...`, `use std::os::fd::...`, `std::marker::Model`, `std::sync::Suits`.
Rattle's `std` is not Rust's: it has items Rust does not and lacks items Rust has.

`use core::simd::Simd` must be kept and `use std::sync::Suits` must be dropped, and both look
identical until you know which crate the path names. This is the name resolution the compiler
does not have.

Needs: Rattle's library emitted into the output, or a table of which paths are Rattle's.

### 5. Rattle's derives (8)

`#[derive(Drop)]` is a Rattle promise that a type may be dropped, not a request to generate an
implementation. There is nothing to emit, but there is also nothing to tell rustc to ignore.

### 6. Borrow checking (7 + 5 + several singles)

`lifetime may not live long enough`, `temporary value dropped while borrowed`. These files are
*rejected* by Rattle too -- they sit under `tests/borrowck/` and `errors/` -- and the output
being refused is the right answer. The corpus counts them as failures because it cannot tell a
file that should fail from one that should not.

### 7. Everything else, in ones and twos

Trait resolution (`method not compatible with trait`), `let` chains in older editions, Rattle
notation (`⊥`, `≡`, `λ`), macros that Rattle expands.


## Why 386 is the ceiling

Every bucket above lands in the same place: **this compiler does not emit the library it
depends on.**

A Rattle program writes `HashMap`, `BTreeMap`, `thread::spawn`, `sleep` -- all of them from
Rattle's own `std`. `emit` writes only the program's tokens. **The library is not in there.**
So every name in the program that comes from the library has no definition in the output,
and rustc says `cannot find`.

That is not a bug, it is the **ceiling of the model**: the compiler treats a program and its
library as one thing to emit, and they are two things.

### One measured example

`Rattle/library/std/tests/collections/loose_collections/src/main.rt`:

```rattle
use std::lang::rust::native as lawful;
let converted: lawful::HashMap<u32, u32> = table.into_native();
```

`lawful` is an alias for Rattle's own mirror of the standard collections. Drop the import and
nothing defines `lawful::` any more -- **what the file needs is the library, not another
import.**

### Breaking it means breaking a cycle first

| You need | Which needs |
|---|---|
| Rattle's std in the output | a module loader (std is hundreds of files) |
| a module loader | the inlined module to compile on its own |
| Rattle's std to compile | it is full of `sys::` calls and cross-crate imports, which this compiler cannot resolve |

That is why the module loader measured as a loss twice (379 and 381 against 433): it inlines
a module, so the module's own contents have to compile, and they do not.

### What is genuinely unfixable

| Bucket | Count | Why |
|---|---|---|
| `portable_simd` | 13 | needs a nightly toolchain; the output is correct |
| lifetime / borrowck | 12+ | Rattle refuses these files itself, so a failure is the right answer |

**Neither should count against the compiler.** Only the first can be shown from the file
itself (a `targets` attribute and the like). The borrowck files' "should fail" lives in the
harness's expectations, not in the file, so guessing by path would not be sound and they are
not skipped.


### Why that road does not exist (measured, and it overturns what I wrote above)

What I wrote here before -- "the way forward is to emit Rattle's std" -- **is wrong, and I
withdraw it.**

Measured:

| | |
|---|---|
| Rattle's std | **336 files, 67,736 lines** |
| closure of `std::lang::rust::native` | **766 of 812 files (94%)** |
| closure of any top-level std module | **748-767 of 812** |

**So emitting Rattle's std means emitting almost the whole library: 748 files, 60,000 lines.**

Which the architecture cannot do. This compiler needs 16 GiB of commit to elaborate
**1,400 lines** of its own source. It will never elaborate 60,000. **That is not a large
project; the architecture does not admit it.**

### And one factual claim of mine was simply wrong

I said Rattle's std is full of `sys::` calls. **It has zero.** Across all of
`Rattle/library/` there are **no occurrences of `sys::`**. `sys::` is the *shim's*
namespace, not the library's.

And every cross-crate import in the std names a Rattle crate (`crate`, `core`, `os`,
`alloc`, `access`, `heap`) -- **no Rust crate at all**. Rattle's std is self-contained in
Rattle's own ecosystem. It is not a layer over Rust's std; it is a complete parallel
implementation.

### So what the remaining buckets need

With the library out of reach, what is left divides into measurement and semantics:

| Bucket | Count | What it needs |
|---|---|---|
| `E0583 cross-file` | 14 | a module loader -- measured twice as a loss (379 / 381), reverted |
| `std::os::unix` | 14 | platform judgement (section above) |
| lifetime / borrowck | 11 | **Rattle refuses these itself** -- a failure is the right answer |
| `E0433 module or crate` | 8 | Rattle's library (aliases like `lawful`), not reachable |
| the rest | misc | Rattle's library |

**Conclusion: after 386 -> 393, this compiler is at its ceiling for a compiler that does
not emit a library.** Of the remaining 255 files, most need Rattle's library and that is
architecturally unreachable; a few (14 cross-file, 14 platform) need other machinery.

**So the next step is not to push this number further. It is to accept what it means:**
this compiler's job is "turn a self-contained Rattle program into Rust", not "compile
Rattle's own standard library". 393 of 648 measures that job, and it is the right number
for it.
## How to read a bucket

```
python tools/classify.py
```

The count is the number of files whose *first* error is that one. A file with several faults
appears once, under whichever rustc reports first, so fixing a bucket moves files to the next
bucket rather than to accepted. That is why the accepted count moves in jumps.

Every entry names one file that hits it, so a bucket can be reproduced with:

```
build/compiler.exe path/to/file.rt > out.rs
rustc --crate-type lib --emit=metadata --edition 2024 out.rs
```

## The checks that matter more

A corpus count says how much of Rattle's source this compiler can read. It does not say the
compiler is right. `bootstrap.py` says that: it checks the compiler against itself (stage 2
must be a fixed point), checks `expr.rt`, `lex.rt` and `tok.rt` against reference answers, and
runs every test program under `TestDemos/`.

Run both. `bootstrap.py` for whether the compiler works, `corpus.py` for how far it reaches.
