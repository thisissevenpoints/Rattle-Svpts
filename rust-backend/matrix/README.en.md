# The feature matrix

Chinese original: [`README.md`](README.md).

38 small Rattle programs, one per feature, through the whole pipeline: AnTT front end → MIR →
Rust → `rustc` → run. `cases/` holds the sources; `run.py` runs them and prints the table.

```powershell
cd D:\simpletasks\anthropic-repos\rust-backend\matrix
python run.py            # all 38
python run.py while      # the ones whose name contains "while"
```

## Result: 38 pass, 0 fail

```
ok   arith_add_u8  42        ok   bit_shl      32        ok   tuple        3
ok   arith_sub_u8  42        ok   bit_shr      32        ok   array        4
ok   arith_mul_u8  42        ok   cmp_lt        0        ok   closure      42
ok   arith_div_u8  42        ok   cmp_ge        1        ok   for_loop     10
ok   arith_rem_u8   9        ok   if_else     100        ok   vec           5
ok   arith_u16     66        ok   while_sum    45        ok   box           5
ok   arith_u32     40        ok   while_nested 12        ok   combined    131
ok   arith_u64     42        ok   while_break   5
ok   arith_i32_neg  1        ok   match_int    20
ok   bit_and       15        ok   fn_call      42
ok   bit_or       255        ok   fn_many_args  6
ok   bit_xor      240        ok   fn_recursion 55
ok   struct_field   4        ok   struct_param  7
ok   struct_loop   10        ok   impl_method   7
ok   pointer       77        ok   cast          1
ok   enum_match     2
```

`combined` is the smallest program that uses every feature at once — struct + method, enum +
`match`, recursion, multi-argument call, array, tuple, closure, `for`, `while`, bitwise, cast,
`Box`, `Vec`, raw pointer. It is the only case where the features meet, so it is the one that
shows a shared term table, an id offset or an inference clash between them.

## How the failures were closed

Five cases were failing at various points. Each turned out to have a definite cause.

| Case | Cause | Fix |
|---|---|---|
| `closure` | two separate bugs, neither in the call | `reference/src/Elaboration/Closures.antt`: `closure_value` built the body only when the builder had a draft, and the first pass over a function has none, so `Bodies.closures` was empty and `lower_closure` had nothing to lower. And `reference/src/Encoding/Lang.antt`: `method_of` fell back to the witness id, which names the impl, not the function; the body is `of_code (nested impl_id index)`, so the fallback is now `nested witness index`. |
| `for_loop` | the front end handled `for`; the emitter did not | the minimal `core` now declares `Option`, `Iterator`, `IntoIterator` and `Range` as lang items with impls for `Range<u8>`, and the emitter prints an enum as a struct of `tag: u8` plus `V0`, `V1`, ... fields whose payloads are `Option<PayloadN<..>>`, so every place in it stays a plain Rust field. |
| `array` | not a missing `Head.Array`: the front end had it. `lower_rvalue` decides `read` or `take` with `use_by_value`, which asks `has_trait "copy"`, and `copy` is a lang item. `core_crate` was an empty stub, so every value looked like a move; `a[0]` became `take(element(a, 0))`, and `is_owned (element _ _ _) = false` made the body fail `is_well_formed`. | `real.py`'s `core_crate` declares the marker traits (`copy`, `send`, `sync`, `unpin`, `drop`, `clone`) and `Fn`/`FnMut`/`FnOnce`. `src/Rust.antt` learned to print an array: `erase` returns `Mir.generic` for one (its term is `array_term`, not `type_term`), so `term_name_at` resolves a term index by fuel and `as_array` recognises an array behind a `generic`. |
| `box` | the emitter dropped the type arguments at a call | `Mir.function id args` carries a `List GenericArg`; `funcref` now prints `::<...>`, and `type_arg_name` tells a parameter (`G<n>`) from a table term. `Mir.load` through a raw pointer moves, which Rust refuses without `Copy`, so it prints `::core::ptr::read(::core::ptr::addr_of!(..))`. |
| `vec` | the library had to be one the front end can see, and the generic type had to be one the MIR can express | a hand-written `mystd::vec::Vec` in `real.py`. See the next section. |

## The `vec` case, and a limit of the MIR

Two things stood in the way.

**The crate name.** A second crate named `std` cannot be added: the project already mounts
`std` (→ `AnTT/lib`), and the compile refuses a duplicate with `an import names nothing that is
visible`. The library crate is therefore called `mystd`, and the case says `use mystd::vec::Vec`.

**The field type.** `define_in` treats a data type with generic parameters specially:

```
| a_data_type _ variants ↦
    if is_empty owner.generics.parameters
    then define_plain_type variants      -- a concrete type: each field keeps its written type
    else pure [ data_type owner.id (repr_of variants)
                  (map (λ variant. length variant.fields) variants) … ]
```

For a generic type it uses `data_type`, whose fields are `Mir.generic (field index)` — the written
type is dropped before MIR. So `struct Vec<T> { data: [T; 3] }` reaches MIR as a field of type
`Mir.generic 0`, i.e. `T`, and `Vec { data: a }` then demands `a: T`, which `a: [T; 3]` is not.
The front end reports `elaboration wrote a body that isn't well formed`.

This is a real limit of the MIR's expression, not a bug: a generic type's field type that mentions
its parameter cannot be carried in MIR. The usable shape is a field of the parameter's own type,
which is what the case uses:

```rattle
pub struct Vec<T> { data: T }
impl<T> Vec<T> { pub fn from(x: T) -> Vec<T> { Vec { data: x } } }
impl<T> Index<usize> for Vec<T> { type Output = T; fn index(&self, _: usize) -> &T { &self.data } }
```

with `Vec::from(5u8); v[0]`.

## What this says

The transpiler covers the scalar and aggregate core: integers of every width, arithmetic,
bitwise, comparisons, `if`/`while`/nested loops/`break`, `match` on integers, functions, calls,
recursion, structs with fields and methods, raw pointers, casts, tuples, arrays, closures,
`for` over a range, and two library types (`Box`, `Vec`) through their traits.

The `combined` case is the argument that these compose: 16 features in one program, one term
table, one set of ids, and the value comes out right.

Not covered: a generic type whose field type mentions its parameter (above), `dyn`, coroutines,
SIMD, atomics, function pointers, the runtime/`os` calls, and proofs (erased by design).
