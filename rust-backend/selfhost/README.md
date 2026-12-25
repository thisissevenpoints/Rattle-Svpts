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
  mahjong 23 agree, 0 differ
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
  a `.rt` file written with `--` is refused as "a syntax error" with no line
  number. Quotes, `/* */` and `--` inside a `//` comment are all fine. The
  missing position is the part worth improving.
- `[0u8; 512]` printed as `[l0001; 0]`. `Mir.repeat` carries the erased type, an
  array arrives as a generic index into the table, and the length was never
  read back out. `array_length_ty` now does that, and `[0u8; 8]` and `[0u8; 64]`
  both work, so a buffer of a realistic size can be sized this way.

## What is still missing

The compiler copies tokens; it does not check them. It will happily emit Rust
for a program that does not mean anything, and it has no notion of types, scopes
or names. Growing it means:

- a real parser, so the emitter walks a tree rather than a flat stream
- a name table, so calls can be checked and resolved
- types, so the emitted Rust is not just parseable but right

The fixed point above does not need any of that, because the subset is close
enough to Rust that copying is correct. The next step is deciding how much
checking is worth adding before the compiler is worth calling one.