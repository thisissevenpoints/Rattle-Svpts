# Self-hosting: a compiler written in Rattle

The goal is a Rattle compiler written in Rattle, compiled by `rattlec` into a
native binary, and then used to compile itself.

## Why this is the hard part

`rattlec` already turns Rattle into Rust, but it leans on the whole AnTT front
end. A compiler that can compile itself has to carry its own front end, and the
front end is written in Rattle, so the subset it accepts must include everything
the compiler itself uses.

## The I/O model

A Rattle program gets its arguments as one flat byte array:

- `sys::arg_byte(i)` — byte `i` of `argv[0]`, then a NUL, then `argv[1]`, ...
- `sys::write(1, &b, 1)` — one byte to stdout

There is no `argv` length and no `stdin` binding, so a program finds the start
of `argv[1]` by scanning for the NUL that ends `argv[0]`. That scan is `scan()`
in both programs here.

Two things about that scan are worth knowing, because both cost time to find:

- The loop counter and the result must be separate variables. Using the loop
  bound as the "not found" value makes "stopped early" and "ran to the bound"
  indistinguishable, which reads exactly like a compiler bug and is not one.
- The source index is relative to the base. Passing `base` where the loop start
  belongs adds the base twice and silently skips the head of the file.

## What is here

`expr.rt` — a compiler for a small expression language. It reads `2+3*4` from
the argument and prints Rust that means the same thing:

```
$ expr "2+3*4"
fn main(){std::process::exit((2+3*4) as i32)}
```

The output is real Rust, so the chain is checkable end to end: compile the
compiler with `rattlec`, run it, hand the result to `rustc`, and the exit code
is the value of the expression.

`lex.rt` — a lexer over real Rattle source. It counts whole words, so it is a
check that the byte-level machinery survives a 1.5 KB program rather than a
toy string. Counting its own source gives 12 `fn`, 4 `while`, 6 `if`, 17 `let`,
3 `unsafe`, which is what `grep` says.

## What is missing

`expr.rt` only handles expressions. To compile itself it needs items, `let`,
`while`, `if`/`else`, calls, and the `unsafe` blocks that reach the system
calls. That is a parser and an emitter, and it is the next piece of work.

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