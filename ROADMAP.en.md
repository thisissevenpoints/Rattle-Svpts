# Roadmap

Chinese original: [`ROADMAP.md`](ROADMAP.md).

This says **what is still incomplete** and which directions are worth taking. What
is done is in [`CHANGELOG.en.md`](CHANGELOG.en.md) (23 sections, item by item).

## 1. What works now

| Capability | Status |
|---|---|
| transpile MIR → Rust → a native exe | works; `run_tests.py` 16/16, `verify.py` 9/9, `matrix/` 38/38 |
| one command compiling Rattle (`rattlec`) | works, checked by the real front end |
| a Rattle compiler written in Rattle | works, compiles itself byte-identically |
| a native window (control stream → egui) | works, 34 controls |
| building without network | works (`cargo --offline`) |

## 2. Known limits, by impact

### 1. `antt nf` segfaults on `compiler.rt`

**Blocks**: `bootstrap.py`'s `gen 0` (rebuilding the self-hosting compiler's
product). **Does not block**: `rattlec --gui`, the renderer, any test subproject.

**Cause**: this machine has no page file and 9 GB of commit free, while `antt`
reserves a great deal; it dies in the allocation-failure path (`0xC0000005`) rather
than reporting. At 3 GiB and below it reports `ResourceLimit`; at 4 GiB and above
it crashes.

**Why not fixed**: all three options cost something. A page file is a system
setting; looking at antt is an upstream fix; reducing the computation is the least
certain. Section 23 of `CHANGELOG.md`.

### 2. The real library does not fit

`antt nf` over all of `core` runs out of **commit** memory (34 reservations
totalling 135 GB against a 98 GB limit). Past the crash point it needs about 2 G
steps.

**Consequence**: `rattlec`'s template can mount only four small crates —
`core`/`alloc`/`mystd`/`ui`. A real Rattle program uses `Vec`/`Result`/`String`,
which `rattlec` refuses.

### 3. The self-hosting compiler has no types or name resolution

It checks only whether a called name is in this file and whether the arity
matches. **No scopes** (a local and a function with the same name cannot be told
apart), **no types**, and the emitter walks a flat token stream rather than a
tree.

**Consequence**: 558 of 720 corpus files do not compile, and every one needs one
of those three.

### 4. A pointer cannot be walked

`Mir.further` carries a bound contract the front end cannot prove for a variable
index, so `p + i` is refused. **Consequence**: arguments are read by index.

### 5. `dyn`, coroutines, SIMD, atomics and function pointers are placeholders

**Consequence**: a program using them does not behave correctly.

### 6. Proofs are erased

By design: this is the shape of `--unproved`. The source is checked, the product
passes `rustc`'s borrow checker, and the transpiler becomes the new trusted base —
but there is **no theorem**.

## 3. Directions worth taking

Ordered by **value / cost**. Only what I think is worth it; rejected directions are
in section 4.

### A. Fix antt's allocation-failure path (high value / medium cost)

Make it return an error instead of an access violation. **Permanent**, and not just
for `compiler.rt` — any large program could hit it.

**Prerequisite**: confirm the crash really is on allocation failure (the evidence
is indirect so far).

### B. Mount the real library in `rattlec` (high value / high cost)

Right now it can only compile programs that bring their own crates. With the real
`core`, those 558 corpus files have a chance. **Prerequisite**: solve item 2
first.

### C. Give the self-hosting compiler name resolution (medium / medium)

Right now it can only compile programs whose names are all in one file. Adding
scopes and types would lift coverage well above 19%. **Prerequisite**: it is
written in Rattle, so it has to bootstrap itself as it goes.

### D. Let a pointer be walked (medium / medium)

Needs `Mir.further`'s bound to be provable. **Affects**: how arguments are passed.

### E. Capture with DXGI (low / medium)

The real pixels of an egui window cannot be captured today (flip-model swapchain).
DXGI Desktop Duplication would get them. **Value**: "what the window looks like"
could join the automated checks. **Substitute**: `render.py` already draws an
approximate picture and `RATTLE_WINDOW_LOG` gives the numbers.

## 4. Not worth doing

### Change GUI framework

egui is **self-drawn**, not system controls. Switching to Win32 controls would
lose cross-platform support and lose "the control stream can be counted" as a way
to verify. **Not worth it.**

### Make `view` declarative

`view` pushes the whole stream every frame. A declarative model (virtual DOM)
would save redraws but make **verification harder** — there would be a layer
between "what was pushed" and "what was drawn".

### Touch the two upstream trees

`Rattle/` and `AnTT/` are subtrees. Changes go in their own commits, are recorded
in `CHANGELOG.md`, and **diverge from upstream**. Change them only when they must
change (there are already four front-end fixes plus the Windows port).

## 5. Proposing a direction

1. Look in "Unresolved" in `CHANGELOG.md` first — it may already be recorded;
2. Write down what the **second verification path** is (`CONTRIBUTING.md`,
   section 4);
3. If it needs an upstream change, say why it has to be upstream.
