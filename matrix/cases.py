"""The feature matrix: one small Rattle program per feature, with the value it should print."""

CASES = [
    # ---- scalars and arithmetic
    ("arith_add_u8", "fn main() -> u8 { 20 + 22 }", 42),
    ("arith_sub_u8", "fn main() -> u8 { 100 - 58 }", 42),
    ("arith_mul_u8", "fn main() -> u8 { 6 * 7 }", 42),
    ("arith_div_u8", "fn main() -> u8 { 84 / 2 }", 42),
    ("arith_rem_u8", "fn main() -> u8 { 86 % 11 }", 9),
    ("arith_u16", "fn main() -> u8 { let x: u16 = 300; let y: u16 = 22; (x + y) as u8 }", 66),
    ("arith_u32", "fn main() -> u8 { let x: u32 = 4000000000; (x / 100000000) as u8 }", 40),
    ("arith_u64", "fn main() -> u8 { let x: u64 = 4294967296; (x / 100000000) as u8 }", 42),
    ("arith_i32_neg", "fn main() -> u8 { let x: i32 = -5; if x < 0 { 1 } else { 0 } }", 1),

    # ---- bitwise
    ("bit_and", "fn main() -> u8 { 255 & 15 }", 15),
    ("bit_or", "fn main() -> u8 { 240 | 15 }", 255),
    ("bit_xor", "fn main() -> u8 { 255 ^ 15 }", 240),
    ("bit_shl", "fn main() -> u8 { 1 << 5 }", 32),
    ("bit_shr", "fn main() -> u8 { 128 >> 2 }", 32),

    # ---- control flow
    ("cmp_lt", "fn main() -> u8 { if 5 < 3 { 1 } else { 0 } }", 0),
    ("cmp_ge", "fn main() -> u8 { if 5 >= 3 { 1 } else { 0 } }", 1),
    ("if_else", "fn main() -> u8 { let x: u8 = 5; if x > 3 { 100 } else { 200 } }", 100),
    ("while_sum", "fn main() -> u8 { let mut s: u8 = 0; let mut i: u8 = 0;"
                  " while i < 10u8 { s = s + i; i = i + 1; } s }", 45),
    ("while_nested", "fn main() -> u8 { let mut t: u8 = 0; let mut i: u8 = 0;"
                     " while i < 3u8 { let mut j: u8 = 0;"
                     " while j < 4u8 { t = t + 1; j = j + 1; } i = i + 1; } t }", 12),
    ("while_break", "fn main() -> u8 { let mut i: u8 = 0;"
                    " while i < 10u8 { if i == 5u8 { return i; } i = i + 1; } 99 }", 5),
    ("match_int", "fn main() -> u8 { let x: u8 = 2; match x { 1 => 10, 2 => 20, _ => 30 } }", 20),

    # ---- functions
    ("fn_call", "fn double(x: u8) -> u8 { x * 2 } fn main() -> u8 { double(21) }", 42),
    ("fn_many_args", "fn add3(a: u8, b: u8, c: u8) -> u8 { a + b + c }"
                     " fn main() -> u8 { add3(1, 2, 3) }", 6),
    ("fn_recursion", "fn fib(n: u8) -> u8 { if n < 2u8 { n } else { fib(n - 1u8) + fib(n - 2u8) } }"
                     " fn main() -> u8 { fib(10) }", 55),

    # ---- structs
    ("struct_field", "struct P { a: u8, b: u8 } fn make() -> P { P { a: 3, b: 4 } }"
                     " fn main() -> u8 { make().b }", 4),
    ("struct_param", "struct P { a: u8, b: u8 } fn sum(p: P) -> u8 { p.a + p.b }"
                     " fn main() -> u8 { sum(P { a: 3, b: 4 }) }", 7),
    ("struct_loop", "struct P { a: u8, b: u8 } fn main() -> u8 {"
                    " let mut p = P { a: 0, b: 0 }; let mut i: u8 = 0;"
                    " while i < 5u8 { p = P { a: p.a + i, b: p.b + 1 }; i = i + 1; } p.a }", 10),
    ("impl_method", "struct P { a: u8 } impl P { fn get(self) -> u8 { self.a } }"
                    " fn main() -> u8 { P { a: 7 }.get() }", 7),

    # ---- memory
    ("pointer", "fn main() -> u8 { let mut x: u8 = 0; let p = &mut x;"
                " *p = 77; x }", 77),
    ("cast", "fn main() -> u8 { let x: u64 = 4294967297; (x as u32) as u8 }", 1),

    # ---- compound types
    ("enum_match", "enum K { A, B } fn main() -> u8 { let k = K::B;"
                   " match k { K::A => 1, K::B => 2 } }", 2),
    ("tuple", "fn main() -> u8 { let t = (1u8, 2u8); t.0 + t.1 }", 3),
    ("array", "fn main() -> u8 { let a = [1u8, 2u8, 3u8]; a[0] + a[2] }", 4),
    ("closure", "fn main() -> u8 { let f = |x: u8| x + 1; f(41) }", 42),
    ("for_loop", "fn main() -> u8 { let mut s: u8 = 0; for i in 0u8..5u8 { s = s + i; } s }", 10),

    # ---- library
    ("vec", "use mystd::vec::Vec; fn main() -> u8 { let v = Vec::from(5u8); v[0] }", 5),
    ("box", "use alloc::boxed::Box; fn main() -> u8 { *Box::new(5) }", 5),
    # The smallest program that uses every feature at once: it is the only case
    # where they meet, so it is the one that shows a shared table, id offset or
    # inference clash between them.
    ("combined", "use mystd::vec::Vec; use alloc::boxed::Box; struct P { a: u8, b: u8 } "
                 "impl P { fn sum(self) -> u8 { self.a + self.b } } enum K { A, B } "
                 "fn fib(n: u8) -> u8 { if n < 2u8 { n } else { fib(n - 1u8) + fib(n - 2u8) } } "
                 "fn add3(a: u8, b: u8, c: u8) -> u8 { a + b + c } "
                 "fn main() -> u8 { let p = P { a: 3, b: 4 }; let mut s: u8 = p.sum(); "
                 "let k = K::B; let mv = match k { K::A => 1, K::B => 2 }; s = s + mv; "
                 "s = s + fib(5); s = s + add3(1, 2, 3); "
                 "let arr = [1u8, 2u8, 3u8]; s = s + arr[0] + arr[2]; "
                 "let t = (1u8, 2u8); s = s + t.0 + t.1; "
                 "let f = |x: u8| x + 1; s = s + f(10); "
                 "for i in 0u8..3u8 { s = s + i; } "
                 "let mut i: u8 = 0; while i < 5u8 { s = s + i; i = i + 1; } "
                 "s = s + (255 & 15); let x: u16 = 300; s = s + (x as u8); "
                 "s = s + *Box::new(7u8); let v = Vec::from(9u8); s = s + v[0]; "
                 "let mut y: u8 = 0; let q = &mut y; *q = 5; s = s + y; s }", 131),
]
