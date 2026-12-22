"""Generate src/Tests.antt: a corpus of hand-written MIR functions, one per test."""
import json
import pathlib

import mir as m

U64 = m.U64
BOOL = m.BOOL

tests = []  # (name, antt_function, expected)


def test(name, body, expected, variables=(U64,), args=()):
    tests.append((name, m.fn([], U64, list(variables), body), expected, args))


def add(a, b):
    return m.binary("(Mir.add Mir.wrapping)", U64, a, b)


def sub(a, b):
    return m.binary("(Mir.sub Mir.wrapping)", U64, a, b)


def mul(a, b):
    return m.binary("(Mir.mul Mir.wrapping)", U64, a, b)


def c(n):
    return m.const(U64, n)


def call_named(dest, name, args=()):
    return f"(Mir.call {dest} (Mir.function @@{name}@@ []) {m.list_str(list(args))})"


# 1. arithmetic
test("add", m.seq(m.assign(0, add(c(20), c(22))), m.ret(m.copy(0))), 42)
test("sub", m.seq(m.assign(0, sub(c(100), c(58))), m.ret(m.copy(0))), 42)
test("mul", m.seq(m.assign(0, mul(c(6), c(7))), m.ret(m.copy(0))), 42)

div = m.assign(0, m.binary("(Mir.div Mir.wrapping)", U64, c(90), c(2)))
rem = m.assign(1, m.binary("(Mir.rem Mir.wrapping)", U64, c(90), c(7)))
total = m.assign(2, add(m.copy(0), m.copy(1)))
test("div_rem", m.seq(div, rem, total, m.ret(m.copy(2))), 45 + 6, variables=(U64, U64, U64))

shl = m.assign(0, m.binary("(Mir.shl Mir.wrapping)", U64, c(1), c(5)))
test("shl", m.seq(shl, m.ret(m.copy(0))), 32)

and_ = m.assign(0, m.binary("Mir.bit_and", U64, c(255), c(15)))
test("bit_and", m.seq(and_, m.ret(m.copy(0))), 15)

# 2. if
gt = m.assign(0, m.binary("Mir.gt", U64, c(5), c(3)))
test("if_then",
     m.seq(gt, m.cond(m.copy(0),
                      m.seq(m.assign_const(1, 100), m.ret(m.copy(1))),
                      m.seq(m.assign_const(1, 200), m.ret(m.copy(1))))),
     100, variables=(BOOL, U64))

# 3. loop: sum 1..10
lt = m.assign(2, m.binary("Mir.lt", U64, m.copy(1), c(11)))
body = m.seq(
    lt,
    m.cond(m.copy(2),
           m.seq(m.assign(0, add(m.copy(0), m.copy(1))),
                 m.assign(1, add(m.copy(1), c(1)))),
           m.seq(m.exit(0))))
test("loop_sum",
     m.seq(m.assign_const(0, 0), m.assign_const(1, 1), m.loop(body), m.ret(m.copy(0))),
     55, variables=(U64, U64, BOOL))

# 4. nested loop, exit depth 1
is_five = m.assign(2, m.binary("Mir.eq", U64, m.copy(0), c(5)))
inner_cond = m.cond(m.copy(2), m.seq(m.exit(1)), m.seq())
inc_j = m.assign(1, add(m.copy(1), c(1)))
j_done = m.assign(2, m.binary("Mir.ge", U64, m.copy(1), c(3)))
inner_break = m.cond(m.copy(2), m.seq(m.exit(0)), m.seq())
inner = m.seq(is_five, inner_cond, inc_j, j_done, inner_break)
outer = m.seq(m.assign_const(1, 0), m.loop(inner),
              m.assign(0, add(m.copy(0), c(1))))
test("nested_exit",
     m.seq(m.assign_const(0, 0), m.loop(outer), m.ret(m.copy(0))),
     5, variables=(U64, U64, BOOL))

# 5. switch
arm0 = m.seq(m.assign_const(1, 10))
arm1 = m.seq(m.assign_const(1, 20))
arm_other = m.seq(m.assign_const(1, 30))
arms = m.arm([0], arm0, m.arm([1], arm1, m.otherwise(arm_other)))
test("switch",
     m.seq(m.assign_const(0, 2), m.switch(m.copy(0), arms), m.ret(m.copy(1))),
     30, variables=(U64, U64))


# 8. cast: (u64 -> u32 -> u64) truncates
U32 = "(Mir.int Mir.u32)"
test("cast",
     m.seq(m.assign(1, f"(Mir.cast {U64} {U32} (Mir.constant {U64} 4294967297))"),
           m.assign(0, f"(Mir.cast {U32} {U64} (Mir.copy 1))"),
           m.ret(m.copy(0))),
     1, variables=(U64, U32))

# 9. recursion: fib
FIB = "Mir.function 0 []"
lt2 = m.assign(1, m.binary("Mir.lt", U64, m.copy(0), c(2)))
base = m.cond(m.copy(1), m.seq(m.ret(m.copy(0))), m.seq())
n1 = m.assign(2, sub(m.copy(0), c(1)))
call1 = call_named(3, 'fib', [m.copy(2)])
n2 = m.assign(2, sub(m.copy(0), c(2)))
call2 = call_named(4, 'fib', [m.copy(2)])
sum_ = m.assign(5, add(m.copy(3), m.copy(4)))
tests.append(("fib", m.fn([U64], U64, [BOOL, U64, U64, U64, U64],
                          m.seq(lt2, base, n1, call1, n2, call2, sum_, m.ret(m.copy(5)))), 55, (10,)))

# 10. pointer: with_storage, store and load through a deref
ptr_ty = "Mir.raw_pointer"
store = m.store(m.deref(m.copy(0), U64), c(77))
load_ = m.assign(1, m.load(m.deref(m.copy(0), U64)))
body = m.seq(store, load_)
tests.append(("pointer", m.fn([], U64, [ptr_ty, U64],
                              m.seq(f"(Mir.with_storage 0 {U64} {body})", m.ret(m.copy(1)))), 77, ()))


# 11. nested struct: T2 { f0: T0, f1: u64 }
INNER = "(Mir.named 0)"
OUTER = "(Mir.named 2)"
inner_make = m.fn([], INNER, [INNER, U64],
                  m.seq(m.assign_const(1, 2),
                        m.assign(0, m.construct(INNER, 0, [c(1), m.copy(1)])),
                        m.ret(m.copy(0))))
tests.append(("inner_make", inner_make, None, ()))

outer_make = m.fn([], OUTER, [OUTER, INNER],
                  m.seq(call_named(1, "inner_make", []),
                        m.assign(0, m.construct(OUTER, 0, [m.copy(1), c(9)])),
                        m.ret(m.copy(0))))
tests.append(("outer_make", outer_make, None, ()))

get_nested = m.fn([], U64, [OUTER, INNER, U64],
                  m.seq(call_named(0, "outer_make", []),
                        m.assign(1, m.extract(m.copy(0), 0, 0)),
                        m.assign(2, m.extract(m.copy(1), 0, 1)),
                        m.ret(m.copy(2))))
tests.append(("nested_get", get_nested, 2, ()))

# 6. call: f1(x) = x * 2; f2() = f1(21)
tests.append(("call_target",
              m.fn([U64], U64, [U64],
                   m.seq(m.assign(1, mul(m.copy(0), c(2))), m.ret(m.copy(1)))), None, ()))
tests.append(("call_site",
              m.fn([], U64, [U64], m.seq(call_named(0, 'call_target', [c(21)]), m.ret(m.copy(0)))), 42, ()))

# 7. struct: T0 { f0: u64, f1: u64 }; make() -> T0; get() = make().f1
PAIR = "(Mir.named 0)"
tests.append(("struct_make",
              m.fn([], PAIR, [PAIR],
                   m.seq(m.assign(0, m.construct(PAIR, 0, [c(1), c(2)])),
                         m.ret(m.copy(0)))), None, ()))
tests.append(("struct_get",
              m.fn([], U64, [PAIR, U64],
                   m.seq(call_named(0, 'struct_make', []),
                         m.assign(1, m.extract(m.copy(0), 0, 1)),
                         m.ret(m.copy(1)))), 2, ()))

header = """from Prim.Native.Nat use zero
from Prim.Native.String use String
from Prim.Native.String use String, ◌++◌
from std.List use [], ◌∷◌
from std.Option use none
use RattleLanguage.Syntax as Mir
use RustBackend.Rust as R

"""

names = {name: i for i, (name, _, _, _) in enumerate(tests)}


def resolve(text):
    for name, i in names.items():
        text = text.replace(f"@@{name}@@", str(i))
    return text


lines = [header]
for i, (name, term, _, _) in enumerate(tests):
    term = resolve(term)
    lines.append(f"-- {name}\nabbrev pub test_{i} : Mir.Function\ntest_{i} = {term}\n")
    lines.append(f"abbrev pub rust_{i} : String\nrust_{i} = R.function none {i} test_{i}\n")
lines.append("abbrev pub all_tests_rust : String\nall_tests_rust = " + " ++ ".join(f"rust_{i}" for i in range(len(tests))) + "\n")

path = pathlib.Path(__file__).parent / "src" / "Tests.antt"
path.write_bytes("\n".join(lines).encode("utf-8"))
print(f"{path}: {len(tests)} tests")

(pathlib.Path(__file__).parent / "tests.json").write_bytes(
    json.dumps([{"name": n, "expected": e, "args": list(a)} for n, _, e, a in tests], indent=2).encode("utf-8"))
