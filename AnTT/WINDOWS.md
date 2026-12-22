# AnTT on Windows

AnTT builds and runs on `x86_64-pc-windows-msvc`. This file says what was changed, what works,
and what still assumes Linux.

## Build

```powershell
rustup toolchain install nightly-2026-08-15 --profile minimal
cd D:\simpletasks\anthropic-repos\AnTT
cargo build --release -p antt -p antt-core
```

`build-windows.ps1` does the same and finds the toolchain by hand, without touching `PATH`.
A C compiler is needed for `mimalloc` (Visual Studio 2022's `link.exe` and `cl.exe` are enough).

## What changed

Everything antt asks of the platform now goes through one crate, `crates/antt-platform`.
On unix it is `libc` re-exported; on Windows it is the Win32 equivalent of the same calls.
The rest of the tree keeps writing `antt_platform::mmap`, `antt_platform::munmap` and so on.

| File | Change |
|---|---|
| `crates/antt-platform/` | new: `mmap`/`munmap`/`mprotect`/`madvise`, `getrlimit`, `sysconf`, `_exit`, `signal`, `raise`, `write`, `kill`, `getpgrp`, `tcgetpgrp`, `prctl`, `FileExt` (`read_at`/`read_exact_at`), `file_number` |
| `crates/antt-appendvec/src/reserve.rs` | `libc::` → `antt_platform::` (18 sites) |
| `crates/antt-values/src/raw.rs` | `libc::` → `antt_platform::` (24 sites) |
| `kernels/judge/src/raw.rs` | `libc::` → `antt_platform::` (25 sites) |
| `crates/antt-process-sys/src/lib.rs` | `libc::` → `antt_platform::` (27 sites) |
| `kernels/proved/store/src/raw.rs` | its own `extern "C" { mmap; munmap; madvise }` → `antt_platform` |
| `crates/antt-elab/src/interface.rs` | `std::os::unix::fs::FileExt` → `antt_platform::FileExt` |
| `crates/antt-elab/src/session/below.rs` | `MetadataExt::{dev,ino}` → `antt_platform::file_number` |
| `crates/antt-meter/src/lib.rs` | `std::os::unix::fs::FileExt::read_at` → `antt_platform::FileExt::read_at` |
| `Cargo.toml` + 7 crate manifests | `libc` dependency → `antt-platform` |

Nothing else in the tree changed.

### The one part that is not a translation

Windows charges commit for every committed page; Linux's `MAP_NORESERVE` does not. antt asks for
several GiB at once (a session's term arena, the globals table), so a plain `VirtualAlloc` of the
whole mapping dies at startup on a machine whose commit limit is small — this one has no pagefile
at all.

So a mapping of 16 MiB or more is reserved whole (`MEM_RESERVE`) and committed 4 MiB at a time,
by a vectored exception handler that catches the first touch and commits the chunk. A `PROT_NONE`
mapping is never committed by a touch — its whole point is that touching it faults until `mprotect`
says otherwise — so it is committed in `mprotect` instead. That keeps `antt-appendvec`'s
reservation semantics: the writer advances the frontier, and a read past it still faults.

`madvise(DONTNEED/FREE)` zeroes the pages, which is what "pages that read as zero once they are
given back" asks of them. `MADV_POPULATE_WRITE` is a no-op: Windows commits on first touch anyway.

## What works

Measured on this machine (20 cores, 96 GiB, no pagefile), debug build, `--no-cache`:

| Check | Result |
|---|---|
| `antt check lib` (the AnTT standard library) | 85 modules, 2178 declarations, 0 rejected, 3.0 s |
| `antt check logic/contracts` (Rattle) | 909 modules, 17377 declarations, 0 rejected, 9.9 s |
| `antt check logic/typing` | 1239 modules, 22647 declarations, 0 rejected |
| `antt check logic/sep` | 776 modules, 15270 declarations, 0 rejected |
| `antt check logic/glue` | 1268 modules, 23002 declarations, 0 rejected |
| `antt check logic/checker` | 1496 modules, 27591 declarations, 0 rejected |
| `antt check logic/guarantees` | 238 modules, 5232 declarations, 0 rejected |
| `antt check logic/semantics/denotation` | 198 modules, 4753 declarations, 0 rejected |
| `antt check logic/assembly` | 165 modules, 4876 declarations, 0 rejected |
| `antt check logic/assertions` | 442 modules, 9929 declarations, 0 rejected |
| `antt check logic/descriptions` | 648 modules, 12335 declarations, 0 rejected |
| `antt check logic/floats --allow-native-ext nat,char,string` | 902 modules, 17352 declarations, 0 rejected |
| `antt check compiler/lemmas` | 1023 modules, 18449 declarations, 0 rejected |
| `antt check compiler/backend/refinement/threads` | 409 modules, 8241 declarations, 0 rejected |

`antt fmt --check`, `antt nf`, `antt print`, `antt info` and `antt-core --help` all run.

## What still assumes Linux

- **The cache.** antt identifies its own build by the linker's build id, read from
  `/proc/self/exe`. On Windows that read fails, antt says so once, and runs without a cache.
  Verdicts are unaffected; only the speed of repeated runs.
- **`/proc` memory reporting.** `--memory-limit` advice and `antt report`'s memory figures read
  `/proc/self/status`; they report 0 here. Limits are still enforced by the allocator.
- **The `proved` kernel.** `antt-core --kernel proved` is Linux-only by construction
  (`crates/antt-core/src/lib.rs` refuses it elsewhere). `--kernel new` is the fast one and works.
- **`compiler/backend/passes/common/theory`** needs `RattleCallTable`, which the bootstrap
  generates into `build/call-table/`. It is missing from a plain checkout on any platform, not
  just Windows.
- **Rattle itself.** The Rattle compiler is written in Rattle and compiled by AnTT to x86-64
  Linux ELF; its backend emits ELF and raw Linux syscalls. Porting AnTT does not port Rattle.
  Use WSL2 for that.

## What was deliberately not done

- No `windows-sys` dependency: the ~20 Win32 calls are declared directly, so the crate graph is
  unchanged apart from `antt-platform`.
- No change to the tests. Several use `sh`, `/proc` or `std::os::unix`; they are `#[cfg]`'d to
  Linux where that matters, and the rest are not run here.
- No change to `bootstrap.sh`, Bazel, or the Rattle tree.
