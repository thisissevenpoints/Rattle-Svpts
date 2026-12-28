"""Put the shim inside the compiler as a string literal.

The compiler has to hand rustc a complete file, which means the shim has to
travel with it. It is a Rattle string literal, so it is one token and costs
almost nothing in the token table; the cost is in the source, which is fine.

The literal is generated from the real shim in rattlec/src/main.rs, so the two
cannot drift apart.
"""
import pathlib

# Relative to this file, so the repository can live anywhere.
ROOT = pathlib.Path(__file__).resolve().parents[3]
MAIN = ROOT / "rust-backend/rattlec/src/main.rs"
COMPILER = ROOT / "rust-backend/selfhost/compiler.rt"

text = MAIN.read_text(encoding='utf-8')
start = text.index('const SHIM: &str = r#"') + len('const SHIM: &str = r#"')
end = text.index('"#;', start)
shim = text[start:end]

# `__REF_STR__` and `__RUN_TEXT__` are the two placeholders; the compiler's
# output is a plain Rust file for rustc, so they become the types it uses.
shim = shim.replace('__REF_STR__', "&'static str").replace(
    '__RUN_TEXT__', '{ s.as_bytes() }')

# The imports the shim needs. wrap.py puts them ahead of the shim it hands to
# rustc; a file the compiler writes itself has to carry them, because rustc sees
# nothing else.
imports = "use std::mem::MaybeUninit;\nuse std::io::Write as _;\n"
shim = imports + shim

escaped = shim.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')

block = (
    '// The shim, as a string. The compiler writes it out ahead of the program, so\n'
    '// that whoever runs rustc gets a complete file. It is generated from the real\n'
    '// shim in rattlec/src/main.rs; tools/gen_shim.py does it, so the two cannot\n'
    '// drift apart.\n'
    'const SHIM_TEXT: &str = "' + escaped + '";\n\n'
)

t = COMPILER.read_text(encoding='utf-8')
if 'const SHIM_TEXT' in t:
    a = t.index('const SHIM_TEXT')
    b = t.index('\n\n', t.index('";', a)) + 2
    t = t[:a] + block + t[b:]
else:
    anchor = 'fn put(b: u8) {'
    t = t.replace(anchor, block + anchor, 1)
COMPILER.write_text(t, encoding='utf-8', newline='')
print(f'SHIM_TEXT written, {len(shim)} bytes of shim')