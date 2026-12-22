"""A tiny MIR builder: Python strings that are AnTT terms for RattleLanguage.Syntax.

Every helper returns the AnTT text for one MIR value. The generator in gen_tests.py
turns a list of these into src/Tests.antt.
"""

U64 = "(Mir.int Mir.u64)"
U32 = "(Mir.int Mir.u32)"
BOOL = "Mir.bool"


def list_str(items):
    return "[]" if not items else "[ " + ", ".join(items) + " ]"


def fn(params, result, variables, body):
    lines = [
        "record {",
        "  generics = record { parameter_count = zero; terms = [] };",
        "  parameters = " + list_str(params) + ";",
        "  result = " + result + ";",
        "  variables = " + list_str(variables) + ";",
        "  body = " + body,
        "}",
    ]
    return "\n".join(lines)


def seq(*stmts):
    out = "Mir.skip"
    for s in reversed(stmts):
        out = f"(Mir.seq {s} {out})"
    return out


def assign(local, rvalue):
    return f"(Mir.assign {local} {rvalue})"


def assign_const(local, value, ty=U64):
    return f"(Mir.assign {local} (Mir.operand (Mir.constant {ty} {value})))"


def store(place_, operand_):
    return f"(Mir.store {place_} {operand_})"


def ret(operand):
    return f"(Mir.return {operand})"


def cond(c, on_true, on_false):
    return f"(Mir.cond {c} {on_true} {on_false})"


def loop(body):
    return f"(Mir.loop {body})"


def block(body):
    return f"(Mir.block {body})"


def exit(depth=0):
    return f"(Mir.exit {depth})"


def call(dest, function_id, args=()):
    return f"(Mir.call {dest} (Mir.function {function_id} []) {list_str(list(args))})"


def call_indirect(dest, pointer, args=()):
    return f"(Mir.call {dest} (Mir.indirect {pointer}) {list_str(list(args))})"


def switch(operand, arms):
    return f"(Mir.switch {operand} {arms})"


def arm(keys, body, rest):
    return f"(Mir.arm [ {', '.join(str(k) for k in keys)} ] {body} {rest})"


def otherwise(body):
    return f"(Mir.otherwise {body})"


# ---- operands and rvalues --------------------------------------------------

def copy(local):
    return f"(Mir.copy {local})"


def const(ty, value):
    return f"(Mir.constant {ty} {value})"


def operand(o):
    return f"(Mir.operand {o})"


def unary(op, ty, operand_):
    return f"(Mir.unary {op} {ty} {operand_})"


def binary(op, ty, left, right):
    return f"(Mir.binary {op} {ty} {left} {right})"


def cast(from_ty, to_ty, operand_):
    return f"(Mir.cast {from_ty} {to_ty} {operand_})"


def construct(ty, variant, fields):
    return f"(Mir.construct {ty} {variant} [ {', '.join(fields)} ])"


def extract(operand_, variant, index):
    return f"(Mir.extract {operand_} {variant} {index})"


def load(place_):
    return f"(Mir.load {place_})"


def address_of(place_):
    return f"(Mir.address_of {place_})"


# ---- places ----------------------------------------------------------------

def deref(pointer, ty):
    return f"(Mir.deref {pointer} {ty})"


def field_of(place_, variant, index):
    return f"(Mir.field_of {place_} {variant} {index})"
