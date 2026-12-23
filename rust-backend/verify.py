"""AnTT as the oracle: run the MIR through the denotational semantics, then compare with the
Rust binary that the transpiler produced.

    python verify.py

For each program: `antt nf run_main` gives the value the semantics says `main` returns; the
transpiled binary must print the same number.
"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent
TEMP = ROOT.parent / "temp"
ANTT = TEMP / "antt" / "debug" / "antt.exe"
RUSTC = pathlib.Path.home() / ".rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe"
NIGHTLY = pathlib.Path.home() / ".rustup/toolchains/nightly-2026-08-15-x86_64-pc-windows-msvc/bin"

# A system call names a C entry point whose signature differs per platform, and
# `libc` does not carry the Windows CRT's `_write`. The shim gives the emitted
# code one name to call, over the standard library.
SHIM = """
unsafe fn write(fd: u32, buf: *const u8, len: usize) -> isize {
    let bytes = std::slice::from_raw_parts(buf, len);
    let result = match fd {
        1 => std::io::Write::write_all(&mut std::io::stdout(), bytes),
        2 => std::io::Write::write_all(&mut std::io::stderr(), bytes),
        _ => return -1,
    };
    match result { Ok(()) => len as isize, Err(_) => -1 }
}
unsafe fn read(fd: u32, buf: *mut u8, len: usize) -> isize {
    if fd != 0 {
        return -1;
    }
    let bytes = std::slice::from_raw_parts_mut(buf, len);
    match std::io::Read::read(&mut std::io::stdin(), bytes) {
        Ok(n) => n as isize,
        Err(_) => -1,
    }
}
unsafe fn rattle_arg_byte(i: usize) -> u8 {
    static ARGS: std::sync::OnceLock<Vec<u8>> = std::sync::OnceLock::new();
    let v = ARGS.get_or_init(|| {
        let mut b = Vec::new();
        for a in std::env::args() {
            b.extend_from_slice(a.as_bytes());
            b.push(0);
        }
        b
    });
    if i < v.len() { v[i] } else { 0 }
}
fn parse_one(text: &str) -> usize {
    let b = text.as_bytes();
    let mut i = 0usize;
    while i + 1 < b.len() {
        if (b'1'..=b'9').contains(&b[i]) {
            let base = match b[i + 1] {
                b'm' => 0usize,
                b'p' => 9,
                b's' => 18,
                b'z' => 27,
                _ => {
                    i += 2;
                    continue;
                }
            };
            return base + (b[i] - b'0') as usize - 1;
        }
        i += 2;
    }
    34
}

unsafe fn rattle_count(tile: usize) -> u8 {
    static COUNTS: std::sync::OnceLock<[u8; 34]> = std::sync::OnceLock::new();
    let c = COUNTS.get_or_init(|| {
        let mut c = [0u8; 34];
        let args: Vec<String> = std::env::args().collect();
        let text = args.get(1).map(|s| s.as_str()).unwrap_or("");
        let b = text.as_bytes();
        let mut i = 0usize;
        while i + 1 < b.len() {
            if (b'1'..=b'9').contains(&b[i]) {
                let base = match b[i + 1] {
                    b'm' => 0usize,
                    b'p' => 9,
                    b's' => 18,
                    b'z' => 27,
                    _ => {
                        i += 2;
                        continue;
                    }
                };
                c[base + (b[i] - b'0') as usize - 1] += 1;
            }
            i += 2;
        }
        // A declared kong's tiles are not in the hand: three leave per kong.
        let mut j = 2usize;
        while j + 1 < args.len() {
            if args[j] == "--kan" {
                let k = parse_one(&args[j + 1]);
                if k < 34 && c[k] >= 3 {
                    c[k] -= 3;
                }
            }
            j += 1;
        }
        c
    });
    if tile < 34 { c[tile] } else { 0 }
}
unsafe fn rattle_kongs() -> u8 {
    let mut n = 0u8;
    for a in std::env::args() {
        if a == "--kan" { n += 1; }
    }
    n
}
unsafe fn rattle_args() -> *mut u8 {
    static ARGS: std::sync::OnceLock<Vec<u8>> = std::sync::OnceLock::new();
    let v = ARGS.get_or_init(|| {
        let mut b = vec![0u8; 4096];
        let mut at = 0usize;
        for a in std::env::args() {
            let bytes = a.as_bytes();
            for &byte in bytes {
                if at == 4096 { break; }
                b[at] = byte;
                at += 1;
            }
            if at < 4096 { b[at] = 0; at += 1; }
        }
        b
    });
    v.as_ptr() as *mut u8
}
"""

TEMPLATE = '''from Prim.Native.Nat use ℕ, ◌+◌, zero
from Prim.Native.String use String, ◌++◌
from std.List use List, [], ◌∷◌
from std.Option use Option, none, some
from RattleLanguage.Limits use CompilationConfig
from RattleReference.Names.Crates use Crate
from RattleReference.Names.Items use EffortConfig
from RattleReference.Prelude use Result, accepted, none, refused, some, suc, text, zero
use RattleLanguage.Syntax as Mir
use RattleReference.Program.Crates as Crates
from RustBackend.Rust use generics_type_ids, nub_ids, types_for_ids, unsafe_ops_function
use RustBackend.Rust as R
from RattleDenotation.Denotation use run_function
from RattleLanguage.Value use Value
from RattleTrees.Node use choose, fault, op, ret
from RattleTrees.Tree use root

abbrev pub core_crate : Crate
core_crate = record { name = text "core"; dependencies = []; files = [ ([], text "#![total]") ] }

abbrev pub prog_crate : Crate
prog_crate =
  record { name = text "prog"; dependencies = []; files = [ ([], text "__SOURCE__") ] }

abbrev pub config : CompilationConfig
config = record { max_type_depth = 128 }

abbrev pub effort : EffortConfig
effort = record { search_depth = 128; max_macro_depth = 128 }

abbrev pub compiled : Result (RattleDenotation.Program.Program × Mir.FunctionId)
compiled = Crates.compile config effort (λ _. none) [ core_crate, prog_crate ]

abbrev pub verdict : String
verdict = elim (compiled tt) [ | accepted _ ↦ "accepted" | refused _ ↦ "refused" ]

abbrev pub run_main : Option Value
run_main =
  elim (compiled tt)
    [ | accepted ((program, id), _) ↦
        elim (program.functions id)
          [ | some f ↦
              let tree = run_function
                (record { declarations = program.declarations; environment = [] }) f [] in
              elim (root tree)
                [ | ret v ↦ some v
                | fault ↦ none
                | choose _ _ ↦ none
                | op _ _ ↦ none ]
          | none ↦ none ]
    | refused _ ↦ none ]

abbrev pub unsafe_program_from : RattleDenotation.Program.Program → ℕ → ℕ
unsafe_program_from _ zero = 0
unsafe_program_from program (suc n) =
  unsafe_program_from program n
    + (elim (program.functions n) [ | some f ↦ unsafe_ops_function f | none ↦ 0 ])

abbrev pub unsafe_main : ℕ
unsafe_main = elim (compiled tt) [ | accepted ((p, _), _) ↦ unsafe_program_from p 64 | refused _ ↦ 0 ]

abbrev pub main_id : Mir.FunctionId
main_id = elim (compiled tt) [ | accepted ((_, id), _) ↦ id | refused _ ↦ 0 ]

abbrev pub functions_rust :
    RattleDenotation.Program.Program → Mir.FunctionId → String
functions_rust _ zero = ""
functions_rust program (suc n) =
  functions_rust program n
    ++ (elim (program.functions n) [ | some f ↦ R.function none n f | none ↦ "" ])

abbrev pub append_ids : List ℕ → List ℕ → List ℕ
append_ids [] ys = ys
append_ids (x ∷ xs) ys = x ∷ append_ids xs ys

abbrev pub all_type_ids_from : RattleDenotation.Program.Program → ℕ → List ℕ
all_type_ids_from _ zero = []
all_type_ids_from program (suc n) =
  append_ids (all_type_ids_from program n)
    (elim (program.functions n) [ | some f ↦ generics_type_ids f.generics | none ↦ [] ])

abbrev pub all_rust : String
all_rust =
  elim (compiled tt)
    [ | accepted ((program, _), _) ↦
        types_for_ids program.declarations (nub_ids (all_type_ids_from program 64))
          ++ functions_rust program 64
    | refused _ ↦ "refused" ]
'''

PROGRAMS = [
    ("constant", "fn main() -> u8 { 42 }", 42),
    ("arithmetic", "fn main() -> u8 { 20 + 22 }", 42),
    ("if_else", "fn main() -> u8 { let x: u8 = 5; if x > 3 { 100 } else { 200 } }", 100),
    ("while_sum", "fn main() -> u8 { let mut sum: u8 = 0; let mut i: u8 = 0;"
                  " while i < 10u8 { sum = sum + i; i = i + 1; } sum }", 45),
    ("nested_while", "fn main() -> u8 { let mut t: u8 = 0; let mut i: u8 = 0;"
                     " while i < 3u8 { let mut j: u8 = 0;"
                     " while j < 4u8 { t = t + 1; j = j + 1; } i = i + 1; } t }", 12),
    ("call", "fn double(x: u8) -> u8 { x * 2 } fn main() -> u8 { double(21) }", 42),
    ("recursion", "fn fib(n: u8) -> u8 { if n < 2u8 { n } else { fib(n - 1u8) + fib(n - 2u8) } }"
                  " fn main() -> u8 { fib(10) }", 55),
    ("match", "fn main() -> u8 { let x: u8 = 2; match x { 1 => 10, 2 => 20, _ => 30 } }", 20),
    ("struct", "struct Pair { a: u8, b: u8 } fn main() -> u8 {"
               " let mut p = Pair { a: 0, b: 0 }; let mut i: u8 = 0;"
               " while i < 5u8 { p = Pair { a: p.a + i, b: p.b + 1 }; i = i + 1; } p.a }", 10),
]


def run_nf(name):
    return subprocess.run([str(ANTT), "nf", str(ROOT / "src" / "Real.antt"), name],
                          capture_output=True, cwd=str(ROOT), encoding="utf-8", errors="replace")


def nf(name):
    out = run_nf(name)
    for line in reversed(out.stdout.splitlines()):
        if line.startswith('"'):
            return json.loads(line)
    raise SystemExit(name + ": no string\n" + out.stdout + out.stderr)


def nf_raw(name):
    out = run_nf(name)
    for line in reversed(out.stdout.splitlines()):
        line = line.strip()
        if line and not line.startswith("antt:") and not line.startswith("src/"):
            return line
    raise SystemExit(name + ": no value\n" + out.stdout + out.stderr)


def main():
    failed = 0
    for name, source, expected in PROGRAMS:
        escaped = source.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        (ROOT / "src" / "Real.antt").write_bytes(TEMPLATE.replace("__SOURCE__", escaped).encode("utf-8"))
        check = subprocess.run([str(ANTT), "check", str(ROOT / "src" / "Real.antt")],
                               capture_output=True, text=True)
        if check.returncode != 0:
            print(f"FAIL {name:<14} antt check refused")
            failed += 1
            continue
        gate = nf("verdict")
        if gate != "accepted":
            print(f"FAIL {name:<14} antt verdict {gate}")
            failed += 1
            continue

        rust = nf("all_rust")
        fid = int(nf_raw("main_id"))
        wrapper = ("\n" + SHIM if any(n in rust for n in ("write(", "read(", "rattle_args(", "rattle_arg_byte(", "rattle_count(", "rattle_kongs(")) else "\n") + "use std::mem::MaybeUninit;\nfn main() { println!(\"{}\", f%020d()); }\n" % fid
        (TEMP / "rust-backend" / "out").mkdir(exist_ok=True)
        (TEMP / "rust-backend" / "out" / "verify.rs").write_bytes((rust + wrapper).encode("utf-8"))
        build = subprocess.run([str(RUSTC), "--edition", "2021", str(TEMP / "rust-backend" / "out" / "verify.rs"),
                                "-o", str(TEMP / "rust-backend" / "out" / "verify.exe")], capture_output=True, text=True)
        if build.returncode != 0:
            print(f"FAIL {name:<14} rustc refused")
            failed += 1
            continue
        run = subprocess.run([str(TEMP / "rust-backend" / "out" / "verify.exe")], capture_output=True, text=True)
        got = run.stdout.strip()

        # Miri: the same Rust must run with no undefined behavior.
        (ROOT / "miri" / "src" / "main.rs").write_bytes((rust + wrapper).encode("utf-8"))
        miri = subprocess.run(["cargo", "miri", "run"], cwd=str(ROOT / "miri"),
                              capture_output=True, text=True,
                              env={**__import__("os").environ, "PATH": str(NIGHTLY) + ";" + __import__("os").environ["PATH"]})
        miri_out = miri.stdout.strip().splitlines()
        miri_ok = miri.returncode == 0 and "error" not in miri.stderr.lower()

        # The unsafe invariant: one `unsafe {` per load/store/address_of, and nothing else.
        miri_unsafe = int(nf_raw("unsafe_main"))
        rust_unsafe = (rust + wrapper).count("unsafe {")

        sem = nf_raw("run_main")
        match = re.search(r"(pos|negsuc) (\d+)", sem)
        if match:
            antt_value = int(match.group(2)) * (-1 if match.group(1) == "negsuc" else 1)
            ok = got == str(antt_value) == str(expected) and miri_ok and miri_unsafe == rust_unsafe
            print(f"{'ok  ' if ok else 'FAIL'} {name:<14} antt={antt_value:<5} rust={got:<5} miri={'ok' if miri_ok else 'UB'} unsafe={rust_unsafe}/{miri_unsafe} expected={expected}")
        else:
            ok = got == str(expected) and miri_ok and miri_unsafe == rust_unsafe
            print(f"{'ok  ' if ok else 'FAIL'} {name:<14} antt=(ops) rust={got:<5} miri={'ok' if miri_ok else 'UB'} unsafe={rust_unsafe}/{miri_unsafe} expected={expected}")
        failed += not ok
    print(f"\n{len(PROGRAMS) - failed} passed, {failed} failed")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
