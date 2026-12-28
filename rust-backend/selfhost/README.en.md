# Self-hosting: a compiler written in Rattle

English. The Chinese original is [`README.md`](README.md).

`compiler.rt` is a Rattle compiler written in Rattle. It emits a **native binary**:

```
compiler file.rt -o out.rs "rustc -O out.rs -o out.exe"
```

It writes the complete `.rs` itself (shim, program, wrapper) and runs rustc. No
Python in between.

`rattlec` compiles it into a native binary, that binary compiles `compiler.rt`
again, and every generation after that produces the same Rust, byte for byte.

That is the whole claim, and it is checked rather than asserted. `tools/bootstrap.py`
runs everything below in one command.

## Every step runs

`bootstrap.py` runs everything in one command: stage 0 (rattlec compiling compiler.rt),
stage 1 (the self-built compiler compiling itself), **stage 2 must be a fixed point**
(both turn compiler.rt into the same Rust byte for byte), then expr.rt, lex.rt and tok.rt
against reference answers, then every program under TestDemos/.

**What used to fail was `gen 0`**: `antt nf` segfaulted in the allocation-failure path
(`0xC0000005`). Neither cause was in the compiler:

- `antt-platform`'s `mprotect` committed the whole span of a demand mapping, and
  `antt-appendvec` widens its writable frontier in 64 MB steps -- so every appendvec that
  outgrew its frontier charged for 64 MB of pages and wrote none of them. A few hundred
  of those is 8.3 GB, which is the ~9 GB peak. With that fixed, compiler.rt needs 8 GiB
  where it needed over 12. See section 32 of `CHANGELOG.md`.
- When the commit is refused, `antt` now says so and exits 3 rather than segfaulting.

**Memory**: compiler.rt needs 8 GiB (`nf_memory()`'s default, `RATTLE_MEMORY` overrides).
That is a ceiling and not a reservation -- a program that needs less never takes more.

For the corpus, see [`CORPUS.md`](CORPUS.md).
## What is checked

```
stage 0  rattlec        -> compiler.exe
stage 1  compiler.exe   -> self.exe
stage 2  self.exe       -> identical output (fixed point)
both paths compiled expr.rt
10 agree, 0 differ
  warning  a call to an undefined name is named, and a program is still written
  refusal  a call with the wrong arity is rejected and named
the self-built compiler, on every program here:
  expr  carries 2+3*4 into the output
  lex   counts match grep on its own source
  tok   finds 634 tokens in expr.rt, as the reference does
  feature enum       2
  feature impl       12
  feature struct     78
  feature 3 pass, 0 fail
  harness plain      needs the dialect machinery
  harness protocol   copied, and rustc accepts it as a library
  harness with_io    needs the dialect machinery
  harness 1 reached, 2 beyond copying
  gen 0  rattlec              811008 bytes
  gen 1  compiled by gen 0    163840 bytes  output identical
  gen 2  compiled by gen 1    163840 bytes  output identical
  gen 3  compiled by gen 2    163840 bytes  output identical
  3 generations, every one byte-identical to the first
  guienv unselected  text=2 heading=1 button=9 value=0
  guienv run         lines=21
  guienv selected    text=2 heading=2 button=10 value=0
  xiangqi occupied=32 legal=42 reply_legal=1
  chess   occupied=33 legal=20 reply_legal=1
  xiangqi grid=1 cells=90
  chess   grid=1 cells=64
  gui   text=2 heading=1 button=2 value=1 tile=34
  gallery 16 kinds, all as drawn
  calculator heading=3 value=5 grid=1 cell=16, 7 key sequences agree
  mahjong 23 agree, 0 differ
```

Three of these lines carry the weight.

**`10 agree, 0 differ`** — both paths compile `expr.rt`, and the two programs they
produce are run on ten expressions and agree on the value each computes. This is
the only place where two independently produced programs are compared by what they
*do*.

**`3 generations, every one byte-identical`** — a two-generation check is a fixed
point of one step. A compiler that drifted, by renaming a name it introduces on
each pass, would pass it and fail the third generation. `tools/generations.py` runs
as many as asked, each compiled from the previous one's output; `bootstrap.py` asks
for three, and five were run by hand with the same result.

**`gui text=2 heading=1 button=2 value=1 tile=34`** — `mahjong_gui.rt` is 197 lines
and uses strings, `&str`, arrays, thirty-four tiles and the `ui::` controls. The
self-built compiler compiles it, and what it draws is read back from the control
stream: two texts, a heading, two buttons, a value and thirty-four tiles, which is
what the program says it draws.

And `mahjong 23 agree, 0 differ` — `mahjong_cli.rt` is 148 lines of real program
written for a different compiler, and the two paths' binaries answer all 23 cases
in `checks/cases.txt` identically.

## Why this is the hard part

`rattlec` already turns Rattle into Rust, but it leans on the whole AnTT front end.
A compiler that can compile itself has to carry its own front end, and the front
end is written in Rattle, so the subset it accepts must include everything the
compiler itself uses.

## What the compiler does

The subset began as the part of Rattle that `compiler.rt` itself uses. Its surface
syntax is close enough to Rust that the emitter walks the tokens and rewrites only
what differs:

| source | emitted | why |
|---|---|---|
| `use ...;` | *(dropped)* | names nothing the output needs |
| `#![total]` | *(dropped)* | Rattle's own attribute, no Rust spelling |
| `sys::write(...)` | `write(...)` | the shim calls it `write` |
| `sys::arg_byte(...)` | `rattle_arg_byte(...)` | the shim calls it `rattle_arg_byte` |
| `ui::heading(...)` | `ctl_heading(...)` | the shim names each control `ctl_` |
| `&str` | `&'static str` | Rust needs a lifetime, Rattle's has none to give |
| `fn main` | `fn rattle_main` | the wrapper calls it |

Everything else is copied one token at a time with a space after each. Rust does
not care about the spacing, so that is enough to make it parse.

The compiler writes the whole file itself: the shim, the program, and the wrapper
that turns `rattle_main`'s return value into an exit code. Then it runs `rustc`.
So it emits a **native binary**, not Rust text:

```
compiler file.rt -o out.rs "rustc -O out.rs -o out.exe"
```

`-o` takes the path of the `.rs`; the third argument is the command to run.
Without `-o` the program goes to standard output, which is what the test
harnesses read.

`tools/wrap.py` now serves only the tests: it adds the shim and the wrapper to a
piece of Rust and builds it, so `games.py`, `gui.py` and `guienv.py` can run a
program. The real path does not go through it.

## System calls

These are all a program has. The names live in the shim (`SHIM` in
`rattlec/src/main.rs`) and are registered in the whitelist in
`Rattle/reference/src/Encoding/Lang.antt`.

**Arguments**

| Name | What it does |
|---|---|
| `rattle_args()` | address of the argument blob |
| `rattle_arg_byte(i)` | byte `i` of it (`argv[0]`, NUL, `argv[1]`, ...) |

**Files**

| Name | What it does |
|---|---|
| `rattle_open_file(name, create)` | open a file, returns a descriptor (3 and up) |
| `rattle_close_file(fd)` | close it |
| `rattle_write_str(fd, s)` | write a whole string |
| `rattle_redirect_stdout(name)` | point stdout at a file |
| `rattle_redirect_arg(n)` | point fd 1 at `argv[n]` |
| `write(fd, buf, len)` | plain write |
| `read(fd, buf, len)` | plain read |

**Commands**

| Name | What it does |
|---|---|
| `rattle_run(cmd)` | run a command, its output into the control stream |
| `rattle_run_arg(n)` | run `argv[n]` as a command |
| `rattle_run_lines()` | how many lines came back |
| `rattle_run_push(i)` | push line `i` into the control stream |

**Reading source from a file**

| Name | What it does |
|---|---|
| `rattle_load_arg(n)` | read `argv[n]` as a file |
| `rattle_loaded_len()` | how many bytes were loaded |
| `rattle_loaded_byte(i)` | byte `i` |

**Interface**

| Name | What it does |
|---|---|
| `ui_push(byte)` | push one byte into the control stream |
| `ui_text(s)` | push a run of text |

**Mahjong**

| Name | What it does |
|---|---|
| `rattle_count(tile)` | count how many of a tile |
| `rattle_kongs()` | the number of kongs |

`rattle_write_str` takes a whole string rather than a buffer and a length, because
**a Rattle program cannot walk a `&str`** — it only knows
`RefStr { bytes: *const u8 }` and has no indexing. So `emit` hands the shim the
whole text at once.

`load_arg` / `loaded_len` / `loaded_byte` are **what makes self-compilation
possible**: `compiler.rt`'s own source is past the 32767 characters a Windows
command line holds, so it cannot be passed as an argument and has to be read from
a file.

## How the two pipelines name things

`sys::x` maps to a different name in each pipeline, and that is historical:

| | `sys::write` | `sys::open_file` |
|---|---|---|
| `rattlec` | `write` (a special case) | whatever the attribute says |
| the self-hosting compiler | `write` (a special case) | `rattle_open_file` (a prefix, always) |

Every new call is **`rattle_x` in both**, and `rattlec`'s attribute says so. That
is what `rattle_arg_byte` always did, which is why it never had a problem.

## The tokenizer

Copying tokens is only correct if the tokens are right, and that turned out to be
most of the work. These are all one token now, where each was once split and
spaced apart into something Rust refuses:

| | what it is | what splitting it did |
|---|---|---|
| `"a\nb"` | a string literal | `" a \ n b "`, an unknown escape |
| `'\u{10061}'` | a character literal | `' \ u { 10061 } '`, two codepoints |
| `'a` | a lifetime | `' a`, an unterminated character literal |
| `1.5f64` | a number with a fraction | `1 . 5f64`, an exponent with no digits |
| `⊤` | one character, three bytes | three tokens, breaking the encoding |

A `.` only joins a number when a digit follows it, so `1.foo()` is still a method
call on a number and not a fraction. A `'` is a lifetime unless the byte after it
closes a character literal, so `'a'` is a character and `'a` is not.

Also one token: `->`, `=>`, `==`, `!=`, `<=`, `>=`, `&&`, `||`, `::`, `..`, `+=`,
`-=`, `*=`, `/=`, `<<`. A `>>` is deliberately left as two tokens, because
`Vec<Vec<u8>>` needs both.

## The checks it makes

Before emitting, the compiler collects every `fn` name and its arity, then walks
the tokens for calls: an identifier followed by `(`, not preceded by `fn`, `::`,
`[`, `$` or `.`, and not a keyword or a prelude name.

```
$ compiler bad.rt
8:11: warning: undefined name: helper

$ compiler wrong_arity.rt
12:11: bad call: add
$ echo $?
1
```

The position is the line and column of the name, one-based, counted from the byte
offset the tokenizer already records. An error without one cannot be used on a
real file, which is what the first version gave: `bad call: helper`, and nothing
else.

The two faults are not equally trustworthy, and the compiler says so by treating
them differently.

**A wrong arity is refused.** The definition is in the file and its arity is
known, so this cannot be a false alarm. `count_args` walks the parenthesized list
and counts commas only at the top level, so `f(a, g(b, c))` is two arguments and
`f([1, 2, 3])` is one.

**An undefined name is only warned about.** Without a table of what a file
imports, a name that is not defined here may be a library function, a trait bound,
an enum variant from another file, or a parameter of function type being called.
All of those look exactly like a call to a function that was never written. On the
corpus that distinction is the difference between refusing 413 files and refusing
24.

It is deliberately narrow. It does not know about scopes, so a local shadowing a
function name is not a problem it can see, and it does not check types.

## The I/O model

A Rattle program gets its arguments as one flat byte array:

- `sys::arg_byte(i)` — byte `i` of `argv[0]`, then a NUL, then `argv[1]`, ...
- `sys::write(1, &b, 1)` — one byte to stdout

There is no `argv` length and no `stdin` binding, so a program finds the start of
`argv[1]` by scanning for the NUL that ends `argv[0]`. That scan is `scan()` in
every program here.

Two things about that scan are worth knowing, because both cost time to find:

- The loop counter and the result must be separate variables. Using the loop bound
  as the "not found" value makes "stopped early" and "ran to the bound"
  indistinguishable, which reads exactly like a compiler bug and is not one.
- The source index is relative to the base. Passing `base` where the loop start
  belongs adds the base twice and silently skips the head of the file.

## The pieces

`compiler.rt` — the compiler. Tokenizer, then a token walk that rewrites the
differences above.

`expr.rt` — a compiler for a small expression language. It reads `2+3*4` from the
argument and prints Rust that means the same thing. Both paths compile it, and the
programs they produce are compared by the value they compute.

`lex.rt` — a lexer over real Rattle source. It counts whole words, so it is a check
that the byte-level machinery survives a 1.5 KB program rather than a toy string.
Counting its own source gives 14 `fn`, 7 `while`, 9 `if`, 19 `let`, 5 `unsafe`,
which is what `grep` says.

`tok.rt` — the tokenizer on its own, printing one token per line. It was what
established that the token stream is right before anything was built on it.
Counting `expr.rt` gives 634 tokens, which is what the reference tokenizer in
Python says.

`lex_rec.rt` — the same lexer with the scan written as recursion instead of a loop.
It agrees with the loop version on any input short enough to fit the stack, which
is not very far: the emitted stack frames are fat, and 1.5 KB of source overflows
it.

`tests/` — one program each for `struct`, `enum` and `impl`, with the answer each
must print on its first line.

`tools/bootstrap.py` — everything above, in one command.

`tools/wrap.py` — adds the shim and the wrapper to a piece of Rust and builds it.
Only the tests use it now; the compiler writes its own file.

`tools/gen_shim.py` — writes the shim into `compiler.rt` as a string literal, so the
compiler carries it.

`tools/compare.py` — builds and runs both paths' programs over ten expressions and
compares the exit codes.

`tools/mahjong.py` — runs every case in `TestDemos/mahjong/checks/cases.txt`
through both binaries and compares the answers.

`tools/features.py` — compiles each program in `tests/`, builds it and runs it, and
checks the answer against the `// expects` line.

`tools/generations.py` — builds generation 0 with rattlec, then compiles
`compiler.rt` with each generation in turn, and requires every one to agree.

`tools/gui.py` — compiles the mahjong GUI program, draws one frame, and counts the
controls it pushed.

`tools/gallery.py` — compiles the control gallery and counts each of the thirty-seven kinds. A
control that was never implemented, or whose kind byte does not match, counts as zero.

`tools/calculator.py` — compiles the calculator, counts its stream (`heading` 3, `value` 5,
`grid` 1, `cell` 16, `separator` 2), then runs the seven key sequences in
`TestDemos/calculator/checks/keys.py`.

`tools/render.py` — draws the control stream to a PNG. An egui window's pixels cannot be
captured (a flip-model swapchain), so this draws it itself: the real bytes (the same shim,
the same table of kinds), an approximate layout. `python render.py
../../TestDemos/gallery/gallery.rt gallery.png`.

`tools/guienv.py` — compiles the workbench, checks the stream in both the unselected and
the selected state, and checks that `run` really executes a command and reads the output
back.

`tools/gen_shim.py` — turns `SHIM` in `rattlec/src/main.rs` into `SHIM_TEXT` in
`compiler.rt`, so the two cannot drift apart. Changing only `SHELL` (the window) does not
need a rerun.

`tools/harness.py` — feeds the upstream examples to the compiler and sees how far each gets.

`tools/games.py` — compiles Chinese chess and international chess, checks the number of
legal opening moves (42 and 20, both known), and checks that the control stream `view`
pushes is a 90-cell grid and a 64-cell grid.

`tools/corpus.py` — points the compiler at every Rattle file in the repository.

`tools/equivalent.py` — builds the same program with both paths and compares the
two binaries. Limited, as the section below says.

## What pointing it at other programs found

The compiler began as a copier for the subset it needed, and the subset was decided
by reading its own source. Every program pointed at it after that was a test of how
far that description reached, and each one below was found by a program the
compiler was not written for.

**Things that look like calls and are not.** These are false positives in the name
check, and all four came from the official examples:

| source | what it is | how it is excluded |
|---|---|---|
| `#[dialect(Rust)]` | an attribute | the token before is `[` |
| `Some($id)` | an enum variant | a prelude name, or a variant collected from an `enum` |
| `$test()` | a macro variable standing for a path | the token before is `$` |
| `args().nth(1)` | a method on a value the file does not define | the token before is `.` |

**A call whose arity is not what it looks like.** Two of these:

- A method call has one fewer argument at the call site than the definition
  declares, because the receiver is the first parameter. `c.bump()` on a method
  taking `&mut self` was refused until the `.` adjusted the expectation.
- A comma inside a closure's parameter list is not an argument separator.
  `nested(|_, _| {})` was read as two arguments. A `|` after `(`, `,`, `=`, `{`,
  `;` or `=>` now opens a closure, and the commas inside it are left alone.

**A list that was not flat.** Four of these, all in `count_args`:

- An argument starting with `[` or `(` was counted as no argument at all, because
  the depth went up before anything was seen.
- A comma inside `List<'a, T>` was counted as a separator.
- A comma inside `[1, 2, 3]` was counted as a separator.
- A `<` that was a comparison left the angle depth open and swallowed the rest of
  the list. `self.push(if digit < 10 { ... })` counted as no arguments.

**A token that was not a token.** Six of these, all in the tokenizer:

- `=>` split into `=` and `>`, so a match arm did not parse.
- `<<` split into two `<`, each opening an angle bracket that never closed.
- A character beyond ASCII was taken one byte at a time.
- A string literal, a character literal, a lifetime and a number with a fraction
  were all split and spaced apart. See the tokenizer section above.

**One limit found by growth.** `compiler.rt` reached 4996 tokens, past the 4096 the
token table held, so compiling itself produced a truncated file with seven unclosed
braces. The table is `const TOKENS` now, 16384, and **overflow is reported rather than
truncated**: `tokenize` notices the source outrunning the table and `main` prints
`too many tokens`. The name table is the same (`const NAMES`, 1024, `too many names`).

**One fault in a program, not the compiler.** `lex.rt` padded its labels to five
bytes with zeros and printed the padding, so the output carried NUL bytes. It went
unnoticed because a NUL in a terminal is invisible, and the check that caught it
was the only one reading the output as text rather than as a picture.

## The whole corpus

`tools/corpus.py` points the compiler at every Rattle file in the repository — 720
of them, the test fixtures and library sources the Rattle authors wrote.

```
720 Rattle files
  696 copied
  138 copied, and rustc accepts the result
  558 copied, but rustc refuses (Rattle's own syntax)
  24 refused by the check
```

Only the middle number means what it says. A file that is *copied* has produced a
token stream the compiler did not reject; it is not a claim that the result is
Rust. 138 files are both copied and accepted by rustc, which is the real figure:
nineteen per cent of the repository compiles end to end.

The 558 are copied and then refused by rustc, because they carry Rattle's own
syntax that has no Rust spelling: `#[derive(Drop)]` names a marker Rattle provides,
`ensures { ... }` is an assertion clause, a bare `21` where an item is expected is
part of a macro the front end would have expanded, and `≡` is Rattle's own
equality in a specification.

**A measurement that was wrong for several rounds.** An earlier version built with
`rustc --emit=metadata`, which still requires a `main` for a binary, so every file
was reported as refused by rustc: `688 copied, 688 refused`. The numerator equalled
the denominator, which should have been the first thing noticed. With
`--crate-type lib` the figure is 138. An even earlier version of this section
reported 685 of 720 by counting every file the compiler did not reject — a measure
of how rarely it refuses, not of what it produces.

## Why the two paths cannot be compared at scale

There is one check here that compares behaviour rather than text: `tools/equivalent.py`
builds the same program with both paths, runs both binaries, and compares the exit
code and the output. On the corpus it tests almost nothing.

`rattlec` compiles through the AnTT front end with the crates `template.antt` mounts
— `core`, `alloc`, `mystd` and `ui`. A real Rattle program uses `Vec`, `Result`,
`String` and the rest of the library, which are not mounted, so it is refused: `no
such macro` for a program whose first call is `split_whitespace`.

Of the first forty self-contained programs with a `main`, `rattlec` accepts two.
The self-hosting compiler copies all forty, because copying does not need the
library to exist.

That is not a win. One path is deep and narrow: it knows the types and the library,
and it refuses what it cannot check. The other is shallow and wide: it copies what
it cannot check. They fail in opposite directions, which is why the comparison has
to be made per program and cannot be made at scale.

## The official examples

`Rattle/bazel/harness/` holds three programs written by the people who wrote
Rattle, for Rattle, and they are the first here that were not written for this
compiler at all. They are twenty to forty lines each and use macros, traits,
`Option`, `?`, a `builtin #` macro and a dialect directive.

`protocol.rt` is a library — constants, a macro, a trait, two impls — and the
compiler copies it and rustc accepts the result as a Rust library. That is a real
program, written by someone else, compiled by a compiler written in the language it
compiles.

`plain.rt` and `with_io.rt` cannot be copied, because they carry Rattle's own
machinery: `#![dialect(Rust)]` says which dialect the file is written in, and
`builtin # with_tests` names a macro the front end supplies. Neither has a Rust
spelling, so rustc refuses them. The compiler passes them through and lets rustc
say so, which is honest but not useful; teaching it a dialect it does not implement
would be worse.

## What `rattlec`'s emitter gets wrong

Two faults found while working on the GUI, both in `rust-backend/src/Rust.antt`:

- `[0u8; 512]` printed as `[l0001; 0]`. `Mir.repeat` carries the erased type, an
  array arrives as a generic index into the table, and the length was never read
  back out. `array_length_ty` now does that, and `[0u8; 8]` and `[0u8; 64]` both
  work.
- `.rt` takes `//` comments. `--` is the `.antt` comment and is not one here, so a
  `.rt` file written with `--` is refused as "a syntax error". Quotes, `/* */` and
  `--` inside a `//` comment are all fine.

## What is still missing

The arity check is the only one that refuses. There is no notion of types or
scopes, and the emitter still walks a flat token stream rather than a tree. Growing
it means:

- a real parser, so the emitter walks a tree and can report where a thing is
- scopes, so a local and a function with the same name are told apart
- types, so the emitted Rust is not just parseable but right

The remaining 558 corpus failures all need one of those, or need Rattle's macro and
specification languages. They are not tokenizer problems.

The fixed point does not need any of it, because the subset is close enough to Rust
that copying is correct. The open question is how much checking is worth adding
before the compiler is worth calling one.
