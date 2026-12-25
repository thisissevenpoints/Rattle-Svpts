# Self-hosting: a compiler written in Rattle

`compiler.rt` is a Rattle compiler written in Rattle. `rattlec` compiles it into
a native binary, that binary compiles `compiler.rt` again, and the second
generation compiles it a third time and produces the same Rust. That is the
fixed point, and it is what `tools/bootstrap.py` checks.

```
stage 0  rattlec        -> compiler.exe
stage 1  compiler.exe   -> self.exe
stage 2  self.exe       -> identical output (fixed point)
both paths compiled expr.rt
10 agree, 0 differ
the self-built compiler, on every program here:
  expr  carries 2+3*4 into the output
  lex   counts match grep on its own source
  tok   finds 634 tokens in expr.rt, as the reference does
  feature enum 2
  feature impl 12
  feature struct 78
  harness plain      needs the dialect machinery
  harness protocol   copied, and rustc accepts it as a library
  harness with_io    needs the dialect machinery
  mahjong 23 agree, 0 differ
  refusal  a call to an undefined name is rejected and named
  refusal  a call with the wrong arity is rejected and named
```

The mahjong line is the one that says something about reach. `mahjong_cli.rt`
is 148 lines of real program — recursion, array copies, three system calls, a
hand parser — and it is not written for this compiler. Both paths compile it,
and the two binaries answer all 23 cases in `checks/cases.txt` identically.

The last three lines matter as much as the fixed point. They say the compiler
is not only stable on its own source but able to compile the other programs in
this directory, and that what it produces does the same work as what `rattlec`
produces from the same source.

## Why this is the hard part

`rattlec` already turns Rattle into Rust, but it leans on the whole AnTT front
end. A compiler that can compile itself has to carry its own front end, and the
front end is written in Rattle, so the subset it accepts must include everything
the compiler itself uses.

## What the compiler covers

The subset is the part of Rattle that `compiler.rt` itself uses: items, `let`,
`while`, `if` and `else`, calls, the operators, and the `unsafe` blocks that
reach the system calls. Its surface syntax is close enough to Rust that the
emitter can walk the tokens and rewrite only what differs:

| source | emitted | why |
|---|---|---|
| `use alloc::sys;` | *(dropped)* | names nothing the output needs |
| `sys::write(...)` | `write(...)` | the shim calls it `write` |
| `sys::arg_byte(...)` | `rattle_arg_byte(...)` | the shim calls it `rattle_arg_byte` |
| `fn main` | `fn rattle_main` | the wrapper calls it |

Everything else is copied one token at a time with a space after each. Rust does
not care about the spacing, so that is enough to make it parse.

The compiler emits the program on its own. The shim that gives the system calls
a body, and the wrapper that turns `rattle_main`'s return value into an exit
code, are added by whoever drives it — `tools/wrap.py` — which is also what
makes the two paths comparable.

## The checks it makes

Before emitting, the compiler collects every `fn` name and its arity, then walks
the tokens for calls: an identifier followed by `(`, not preceded by `fn` or
`::`, and not a keyword. A call that does not match a definition is refused, and
the name is printed:

```
$ compiler bad.rt
8:11: warning: undefined name: helper

$ compiler wrong_arity.rt
12:11: bad call: add
$ echo $?
1
```

The position is the line and column of the name, one-based. An error without one
cannot be used on a real file, which is what the first version of this check
gave: `bad call: helper`, and nothing else.

Two things are wrong with a call that this catches: the name is not defined, or
the definition takes a different number of arguments. The second is the one
that needs `count_args`, which walks the parenthesized list and counts commas
only at the top level, so a nested call is one argument rather than several.

This is the first thing here that is a check rather than a copy. It is also the
first thing that can be wrong in a way the fixed point cannot see: a compiler
that only copies tokens passes every other test in this directory, because
copying is correct for this subset. Refusing a program is the one behaviour
that has no correct-by-construction answer.

It is deliberately narrow. It does not know about scopes, so a local shadowing
a function name is not a problem it can see, and it does not check types. What
it does catch is the case that matters most when a program is being assembled
from pieces: a call to something that was never written, or was written with a
different shape.

## The I/O model

A Rattle program gets its arguments as one flat byte array:

- `sys::arg_byte(i)` — byte `i` of `argv[0]`, then a NUL, then `argv[1]`, ...
- `sys::write(1, &b, 1)` — one byte to stdout

There is no `argv` length and no `stdin` binding, so a program finds the start
of `argv[1]` by scanning for the NUL that ends `argv[0]`. That scan is `scan()`
in every program here.

Two things about that scan are worth knowing, because both cost time to find:

- The loop counter and the result must be separate variables. Using the loop
  bound as the "not found" value makes "stopped early" and "ran to the bound"
  indistinguishable, which reads exactly like a compiler bug and is not one.
- The source index is relative to the base. Passing `base` where the loop start
  belongs adds the base twice and silently skips the head of the file.

## The pieces

`compiler.rt` — the compiler. Tokenizer, then a token walk that rewrites the
four differences above.

`expr.rt` — a compiler for a small expression language. It reads `2+3*4` from
the argument and prints Rust that means the same thing. Both paths compile it,
and the programs they produce are compared by the value they compute.

`lex.rt` — a lexer over real Rattle source. It counts whole words, so it is a
check that the byte-level machinery survives a 1.5 KB program rather than a toy
string. Counting its own source gives 14 `fn`, 7 `while`, 9 `if`, 19 `let`,
5 `unsafe`, which is what `grep` says.

`tok.rt` — the tokenizer on its own, printing one token per line. It was what
established that the token stream is right before anything was built on it.
Counting `expr.rt` gives 634 tokens, which is what the reference tokenizer in
Python says.

`lex_rec.rt` — the same lexer with the scan written as recursion instead of a
loop. It agrees with the loop version on any input short enough to fit the
stack, which is not very far: the emitted stack frames are fat, and 1.5 KB of
source overflows it.

`tools/bootstrap.py` — the whole run above, in one command.

`tools/wrap.py` — adds the shim and the wrapper, then builds with `rustc`.

`tools/compare.py` — builds and runs both paths' programs over a list of
expressions and compares the exit codes.

`tools/mahjong.py` — runs every case in `TestDemos/mahjong/checks/cases.txt`
through both binaries and compares the answers.

`tools/features.py` — compiles each program in `tests/`, builds it and runs it,
and checks the answer against the `// expects` line at the top of the file.

`tools/gui.py` — compiles the mahjong GUI program, draws one frame, and counts
the controls it pushed.

`tools/equivalent.py` — builds the same program with both paths and compares the
two binaries. Limited, as the section above says.

`tools/corpus.py` — points the compiler at every Rattle file in the repository
and reports how many it copied, how many rustc then refused, and how many the
check refused.

## What it was pointed at after it worked

The compiler began as a copier for the subset it needed, and the subset was
decided by reading its own source. Pointing it at other programs found three
things the subset had missed.

`=>` was not a token. `punct_len` knew `->`, `==`, `!=`, `<=`, `>=`, `&&`, `||`
and `::`, and a match arm was split into `=` and `>`, which Rust reads as two
tokens and refuses. The same list now carries `..`, `+=`, `-=`, `*=` and `/=`.

Methods take a receiver, so `value.method(args)` has one fewer argument at the
call site than the definition declares. The arity check counted them as equal
and refused `c.bump()` on a method that takes `&mut self`. A call whose name is
preceded by `.` now expects one fewer argument.

And `struct`, `enum` and `impl` were never in the subset at all, because the
compiler's own source does not use them. They needed nothing beyond the two
fixes above: Rattle spells them as Rust does, so copying is right. `tests/`
holds one program for each, with the answer it must print.

That is the shape of the gap. The subset is not a description of Rattle; it is
a description of what the compiler happened to need. Every program pointed at
it is a chance to find out how far that description reaches.

## The whole corpus

`tools/corpus.py` points the compiler at every Rattle file in the repository —
720 of them, the test fixtures and library sources the Rattle authors wrote.

```
720 Rattle files
  685 copied
  35 refused by the check
```

"Copied" means the compiler accepted it and rustc parsed the result. Many of the
683 are refused by rustc afterwards, because they carry Rattle attributes such as
`#![targets("x86_64-linux")]` that have no Rust spelling; that is a limit of
copying, not of the check.

The 35 are calls to a name that is defined in the file with a different number
of arguments. Most are in places the check was never meant to read: a
specification clause such as `ensures { arms_size(...) }` is Rattle's own
assertion language and not Rust, and a method whose receiver is a library type
is counted as though its arguments were the definition's.

Two of them were real faults in the check, and both are fixed. A line number past
99 printed as two digits and turned line 130 into `=4`. And `nested(|_, _| {})`
counted the commas inside a closure's parameter list as argument separators, so
one argument was read as two; `|` after `(`, a comma, `=`, `{` or `;` now opens a
closure and the commas inside it are left alone.

What is left is not papered over. The check refuses rather than warns, and a
refusal it cannot stand behind is worse than no check.

## The window

`TestDemos/mahjong/mahjong_gui.rt` is 197 lines and uses the most of anything
here: strings, `&str`, arrays, thirty-four tiles, and the `ui::` controls. The
self-built compiler compiles it, and what it draws is checked without opening a
window: `tools/gui.py` calls `view`, reads the control stream, and counts the
kinds.

```
gui   text=2 heading=1 button=2 value=1 tile=34
```

Two things had to be added for it to compile at all. `#![total]` is Rattle's own
attribute and has no Rust spelling, so `#![...]` is dropped rather than handed
to rustc. And `&str` in Rust needs a lifetime, where Rattle's is a pointer with
none to give, so it is spelled `&'static str`.

The controls are mapped onto `ctl_` functions in the shim, which write the same
bytes the `ui` crate writes: a kind byte and then the arguments, each a u32
little-endian. A text or heading writes its length before its bytes.

That length is worth its own sentence, because getting it wrong was the whole
bug. The first version wrote the bytes and no length, and the shell read the
rest of the stream as part of one string: forty controls came out as one
heading holding every tile. The protocol is not hard, but it is exact, and
remembering it is not the same as copying it.

## The two paths cannot be compared on the corpus

There is one check here that compares behaviour rather than text: `tools/equivalent.py`
builds the same program with both paths, runs both binaries, and compares the exit
code and the output. On the corpus it tests almost nothing.

`rattlec` compiles through the AnTT front end with the crates `template.antt`
mounts — `core`, `alloc`, `mystd` and `ui`. A real Rattle program uses `Vec`,
`Result`, `String` and the rest of the library, which are not mounted, so it is
refused: `no such macro` for a program whose first call is `split_whitespace`.

Of the first forty self-contained programs with a `main`, `rattlec` accepts two.
The self-hosting compiler copies all forty, because copying does not need the
library to exist.

That is not a win. One path is deep and narrow: it knows the types and the
library, and it refuses what it cannot check. The other is shallow and wide: it
copies what it cannot check. They fail in opposite directions, which is why the
comparison has to be made per program and cannot be made at scale.

## What the corpus found

Pointing at 720 programs found seven faults that nothing else did. All seven are
in the counting of arguments, or in the tokenizer, and all seven were found by a
program the compiler was not written for.

| fault | what went wrong |
|---|---|
| `=>` was not a token | a match arm was split into `=` and `>` |
| `<<` was not a token | two `<` opened two angle brackets that never closed |
| an argument starting with `[` or `(` | counted as no argument at all |
| a comma inside `List<'a, T>` | counted as a separator |
| a comma inside `[1, 2, 3]` | counted as a separator |
| a `<` that was a comparison | left the angle depth open, swallowing the list |
| a character beyond ASCII | tokenized one byte at a time, splitting it |

The last one is worth its own sentence: `⊤` in `with_io.rt` is three bytes, and
the emitter put a space between them. `wide_len` reads the lead byte and takes
the whole character.

And one limit that only showed up when the compiler grew: `compiler.rt` reached
4996 tokens, past the 4096 the token table held, so compiling itself produced a
truncated file with seven unclosed braces. The table is 8192 now.

## The official examples

`Rattle/bazel/harness/` holds three programs written by the people who wrote
Rattle, for Rattle, and they are the first here that were not written for this
compiler at all. They are twenty to forty lines each and use macros, traits,
`Option`, `?`, a `builtin #` macro and a dialect directive.

`protocol.rt` is a library — constants, a macro, a trait, two impls — and the
compiler copies it and rustc accepts the result as a Rust library. That is the
farthest this compiler has reached: a real program, written by someone else,
compiled by a compiler written in the language it compiles.

`plain.rt` and `with_io.rt` cannot be copied, because they carry Rattle's own
machinery: `#![dialect(Rust)]` says which dialect the file is written in, and
`builtin # with_tests` names a macro the front end supplies. Neither has a Rust
spelling, so rustc refuses them. The compiler passes them through and lets rustc
say so, which is honest but not useful; teaching it a dialect it does not
implement would be worse.

Pointing at these found four false positives in the name check, each a thing
that looks like a call and is not:

| source | what it is |
|---|---|
| `#[dialect(Rust)]` | an attribute |
| `Some($id)` | an enum variant |
| `$test()` | a macro variable standing for a path |
| `args().nth(1)` | a method on a value the file does not define |

The first two are excluded by position, the third by the `$`, and the fourth by
giving up on a method whose name the file does not define — a library method's
arity is not knowable from here.

And one real fault: `⊤` in `with_io.rt` is three bytes, and the tokenizer treated
each byte as a token, so the emitter put a space between them and broke the
character. `wide_len` now reads the lead byte and takes the whole character.

## A fault found by the round trip

`lex.rt` printed its labels padded to five bytes with zeros, because `show`
took five arguments whatever the word's length. The padding was meant for the
call site, not for the output, and the zeros went to the terminal as NUL bytes.
`show` now skips a zero rather than printing it.

It went unnoticed for a while because a NUL in a terminal is invisible, and
because the check that caught it was the only one reading the output as text
rather than as a picture.

## What the emitter gets wrong

The repeat form is fixed; the comment is not a fault of the emitter at all.

- `.rt` takes `//` comments. `--` is the `.antt` comment and is not one here, so
  a `.rt` file written with `--` is refused as "a syntax error". Quotes, `/* */`
  and `--` inside a `//` comment are all fine.
- `[0u8; 512]` printed as `[l0001; 0]`. `Mir.repeat` carries the erased type, an
  array arrives as a generic index into the table, and the length was never
  read back out. `array_length_ty` now does that, and `[0u8; 8]` and `[0u8; 64]`
  both work, so a buffer of a realistic size can be sized this way.

## What is still missing

The arity check is the only one that refuses. The undefined-name check warns
instead: without a table of what a file imports, a name that is not defined here
may be a library function, a trait bound, an enum variant from another file, or a
parameter of function type being called. All of those look exactly like a call to
a function that was never written. On the corpus that distinction was the
difference between refusing 413 files and refusing 37.

There is still no notion of types or scopes, and the emitter still walks a flat
token stream rather than a tree. Growing it means:

- a real parser, so the emitter walks a tree and can report where a thing is
- scopes, so a local and a function with the same name are told apart
- types, so the emitted Rust is not just parseable but right

The fixed point above does not need any of that, because the subset is close
enough to Rust that copying is correct. The next step is deciding how much
checking is worth adding before the compiler is worth calling one.