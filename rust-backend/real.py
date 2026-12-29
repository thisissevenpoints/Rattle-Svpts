"""Compile a real Rattle source through the reference front end, emit Rust, build and run it.

    python real.py 'fn main() -> u8 { 42 }'
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent
TEMP = ROOT.parent / "temp"
ANTT = TEMP / "antt" / "debug" / "antt.exe"
RUSTC = pathlib.Path.home() / ".rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe"

# The C entry points a system call names differ per platform, and `libc` does
# not carry the Windows CRT's `_write`. These shims give the emitted code one
# name to call, over the standard library, so no C library is needed.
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
        let mut b = Vec::new();
        for a in std::env::args() {
            b.extend_from_slice(a.as_bytes());
            b.push(0);
        }
        b
    });
    v.as_ptr() as *mut u8
}
// The window's control stream, for a program that drives a window: `ui_push`
// appends one byte, and `ui_take` hands the shell what has been built.
static mut UI: Vec<u8> = Vec::new();
unsafe fn ui_push(byte: u8) {
    UI.push(byte);
}
pub fn ui_take() -> Vec<u8> {
    unsafe { UI.clone() }
}
unsafe fn ui_text(s: *mut u8) {
    let mut n = 0usize;
    while *s.add(n) != 0 { n += 1; }
    UI.extend_from_slice(&(n as u32).to_le_bytes());
    UI.extend_from_slice(std::slice::from_raw_parts(s, n));
}
"""

TEMPLATE = '''from Prim.Native.Nat use ℕ, ◌+◌, zero
from Prim.Native.String use String, ◌++◌
from native.Bool use ltb
from std.Bool use true, false
from std.List use List, [], ◌∷◌
from std.Option use Option, none
from RattleLanguage.Limits use CompilationConfig
from RattleReference.Names.Crates use Crate
from RattleReference.Names.Items use EffortConfig
from RattleReference.Prelude use Result, accepted, none, refused, some, suc, text, zero
from RattleReference.Prelude.Failures use Failure, internal_error, invalid, no_fuel, undecided
use RattleLanguage.Syntax as Mir
use RattleReference.Program.Crates as Crates
from RustBackend.Rust use called_function, generics_type_ids, nub_ids, types_for_ids, unsafe_ops_function
use RustBackend.Rust as R
from RattleDenotation.Denotation use run_function
from RattleLanguage.Value use Value
from RattleTrees.Node use choose, fault, op, ret
from RattleTrees.Tree use root
abbrev pub core_crate : Crate
core_crate = record { name = text "core"; dependencies = []; files = [
    ([], text "#![total]\\n\\npub mod marker;\\npub mod ops;\\npub mod prelude;\\npub mod ops2;\\n"),
    ([ text "marker" ], text "#[lang = \\"copy\\"] pub trait Copy {}\\n#[lang = \\"send\\"] pub unsafe trait Send {}\\n#[lang = \\"sync\\"] pub unsafe trait Sync {}\\n#[lang = \\"unpin\\"] pub trait Unpin {}\\n#[lang = \\"drop\\"] pub trait Drop { fn drop(&mut self); }\\n#[lang = \\"clone\\"] pub trait Clone { fn clone(&self) -> Self; }\\npub trait Sized {}\\n"),
    ([ text "ops" ], text "#[lang = \\"fn_once\\"]\\npub trait FnOnce<Arguments> {\\n    type Output;\\n    fn call_once(self, arguments: Arguments) -> Self::Output;\\n}\\n\\n#[lang = \\"fn_mut\\"]\\npub trait FnMut<Arguments> {\\n    type Output;\\n    fn call_mut(&mut self, arguments: Arguments) -> Self::Output;\\n}\\n\\n#[lang = \\"fn\\"]\\npub trait Fn<Arguments> {\\n    type Output;\\n    fn call(&self, arguments: Arguments) -> Self::Output;\\n}\\n"),
    ([ text "ops2" ], text "#[lang = \\"deref\\"]\\npub trait Deref {\\n    type Target;\\n    fn deref(&self) -> &Self::Target;\\n}\\n\\n#[lang = \\"index\\"]\\npub trait Index<I> {\\n    type Output;\\n    fn index(&self, index: I) -> &Self::Output;\\n}\\n\\n#[lang = \\"from\\"]\\npub trait From<T> {\\n    fn from(value: T) -> Self;\\n}\\n"),
    ([ text "prelude" ], text "#[lang = \\"option\\"]\\npub enum Option<T> {\\n    None,\\n    Some(T),\\n}\\n\\n#[lang = \\"iterator\\"]\\npub trait Iterator {\\n    type Item;\\n    fn next(&mut self) -> Option<Self::Item>;\\n}\\n\\n#[lang = \\"into_iterator\\"]\\npub trait IntoIterator {\\n    type IntoIter: Iterator;\\n    fn into_iter(self) -> Self::IntoIter;\\n}\\n\\n#[lang = \\"range\\"]\\npub struct Range<T> {\\n    pub start: T,\\n    pub end: T,\\n}\\n\\nimpl IntoIterator for Range<u8> {\\n    type IntoIter = Range<u8>;\\n    fn into_iter(self) -> Range<u8> { self }\\n}\\n\\nimpl Iterator for Range<u8> {\\n    type Item = u8;\\n    fn next(&mut self) -> Option<u8> {\\n        if self.start < self.end {\\n            let value = self.start;\\n            self.start = self.start + 1;\\n            Option::Some(value)\\n        } else {\\n            Option::None\\n        }\\n    }\\n}\\n"),
  ] }


abbrev pub alloc_crate : Crate
alloc_crate = record { name = text "alloc"; dependencies = [ text "core" ]; files = [
    ([], text "#![total]\\n\\npub mod boxed;\\npub mod sys;\\n"),
    ([ text "sys" ], text "#[system_call = \\"write\\"]\\npub unsafe fn write(file: u32, bytes: *const u8, size: usize) -> isize;\\n#[system_call = \\"rattle_args\\"]\\npub unsafe fn args() -> *const u8;\\n#[system_call = \\"rattle_arg_byte\\"]\\npub unsafe fn arg_byte(i: usize) -> u8;\\n#[system_call = \\"rattle_count\\"]\\npub unsafe fn count(tile: usize) -> u8;\\n#[system_call = \\"rattle_kongs\\"]\\npub unsafe fn kongs() -> u8;\\n#[system_call = \\"ui_push\\"]\\npub unsafe fn ui_push(byte: u8) -> ();\\n"),
    ([ text "boxed" ], text "use core::ops2::Deref;\\n\\npub struct Box<T> { value: T }\\n\\nimpl<T> Box<T> {\\n    pub fn new(value: T) -> Box<T> { Box { value } }\\n}\\n\\nimpl<T> Deref for Box<T> {\\n    type Target = T;\\n    fn deref(&self) -> &T { &self.value }\\n}\\n")
  ] }

abbrev pub mystd_crate : Crate
mystd_crate = record { name = text "mystd"; dependencies = [ text "core" ]; files = [
    ([], text "#![total]\\n\\npub mod vec;\\n"),
    ([ text "vec" ], text "use core::ops2::Index;\\npub struct Vec<T> { data: T }\\nimpl<T> Vec<T> { pub fn from(x: T) -> Vec<T> { Vec { data: x } } }\\nimpl<T> Index<usize> for Vec<T> { type Output = T; fn index(&self, i: usize) -> &T { &self.data } }")
  ] }

abbrev pub prog_crate : Crate
prog_crate =
  record { name = text "prog"; dependencies = [ text "alloc", text "mystd" ]; files = [ ([], text "__SOURCE__") ] }

abbrev pub config : CompilationConfig
config = record { max_type_depth = 128 }

abbrev pub effort : EffortConfig
effort = record { search_depth = 128; max_macro_depth = 128 }

abbrev pub compiled : Result (RattleDenotation.Program.Program × Mir.FunctionId)
compiled = Crates.compile config effort (λ _. none) [ core_crate, alloc_crate, mystd_crate, prog_crate ]

abbrev pub type_at : Option Mir.TypeDefinition
type_at = elim (compiled tt) [ | accepted ((p, _), _) ↦ p.declarations.types 4294967296 | refused _ ↦ none ]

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

abbrev pub main_function : Option Mir.Function
main_function = elim (compiled tt) [ | accepted ((p, i), _) ↦ p.functions i | refused _ ↦ none ]

-- How far the walks below are willing to go. Not a limit on how many functions a
-- program may have: nothing in `Program` says how many there are, so the walks
-- stop somewhere, and this is where. It is a recursion bound as much as a count,
-- because `functions_rust` is not tail recursive. `rattlec` checks `main_id`
-- against it and refuses rather than printing a program with functions missing.
abbrev pub function_ceiling : ℕ
function_ceiling = 256

abbrev pub unsafe_program_from : RattleDenotation.Program.Program → ℕ → ℕ
unsafe_program_from _ zero = 0
unsafe_program_from program (suc n) =
  unsafe_program_from program n
    + (elim (program.functions n) [ | some f ↦ unsafe_ops_function f | none ↦ 0 ])

abbrev pub unsafe_main : ℕ
unsafe_main = elim (compiled tt) [ | accepted ((p, _), _) ↦ unsafe_program_from p function_ceiling | refused _ ↦ 0 ]

abbrev pub failure_text : Failure → String
failure_text (invalid reason) = reason
failure_text (undecided reason) = reason
failure_text no_fuel = "no fuel"
failure_text (internal_error reason) = reason

abbrev pub refusal : String
refusal = elim (compiled tt) [ | accepted _ ↦ "accepted" | refused f ↦ failure_text f ]

abbrev pub fn_at : Mir.FunctionId → Option Mir.Function
fn_at i = elim (compiled tt) [ | accepted ((p, _), _) ↦ p.functions i | refused _ ↦ none ]

abbrev pub fn0 : Option Mir.Function
fn0 = fn_at 0
abbrev pub fn1 : Option Mir.Function
fn1 = fn_at 1
abbrev pub fn3 : Option Mir.Function
fn3 = fn_at 3
abbrev pub fn4 : Option Mir.Function
fn4 = fn_at 4

abbrev pub fn_nested : Option Mir.Function
fn_nested = fn_at 4294967296

abbrev pub fn_big : Option Mir.Function
fn_big = fn_at 18446744078004518912

abbrev pub main_id : Mir.FunctionId
main_id = elim (compiled tt) [ | accepted ((_, id), _) ↦ id | refused _ ↦ 0 ]

abbrev pub main_rust : String
main_rust =
  elim (compiled tt)
    [ | accepted ((program, id), _) ↦
        elim (program.functions id)
          [ | some f ↦ R.function (some program.declarations) id f
          | none ↦ "none" ]
    | refused _ ↦ "refused" ]

abbrev pub append_ids : List ℕ → List ℕ → List ℕ
append_ids [] ys = ys
append_ids (x ∷ xs) ys = x ∷ append_ids xs ys

abbrev pub functions_rust :
    RattleDenotation.Program.Program → Mir.FunctionId → String
functions_rust _ zero = ""
functions_rust program (suc n) =
  functions_rust program n
    ++ (elim (program.functions n) [ | some f ↦ R.function (some program.declarations) n f | none ↦ "" ])

-- The two arms are matched by label, so this reads exactly as it is written: an id
-- below the ceiling yields nothing here, and an id at or above it is emitted.
--
-- That is not a filter, it is a division of labour. `all_rust` appends this to
-- `functions_rust program function_ceiling`, which already emitted every function
-- below the ceiling. This part covers the ones something calls that the walk
-- reached from above it: without it, a function whose id is at or above the
-- ceiling is called and never defined. `function_ceiling` is the shared number.

abbrev pub called_rust : RattleDenotation.Program.Program → List ℕ → String
called_rust _ [] = ""
called_rust program (id ∷ rest) =
  (elim (ltb id 256) [ | true ↦ "" | false ↦
      (elim (program.functions id) [ | some f ↦ R.function (some program.declarations) id f | none ↦ "" ]) ])
    ++ called_rust program rest

abbrev pub all_called_from : RattleDenotation.Program.Program → ℕ → List ℕ
all_called_from _ zero = []
all_called_from program (suc n) =
  append_ids (all_called_from program n)
    (elim (program.functions n) [ | some f ↦ called_function f | none ↦ [] ])

abbrev pub all_type_ids_from : RattleDenotation.Program.Program → ℕ → List ℕ
all_type_ids_from _ zero = []
all_type_ids_from program (suc n) =
  append_ids (all_type_ids_from program n)
    (elim (program.functions n) [ | some f ↦ generics_type_ids f.generics | none ↦ [] ])

abbrev pub all_rust : String
all_rust =
  elim (compiled tt)
    [ | accepted ((program, _), _) ↦
        types_for_ids program.declarations (nub_ids (all_type_ids_from program function_ceiling))
          ++ functions_rust program function_ceiling
          ++ called_rust program (nub_ids (all_called_from program function_ceiling))
    | refused _ ↦ "refused" ]
'''


def run_nf(name):
    return subprocess.run([str(ANTT), "nf", "-j", NF_JOBS, "--step-limit", "400000000", "--memory-limit", NF_MEMORY, str(ROOT / "src" / "Real.antt"), name],
                          capture_output=True, cwd=str(ROOT), encoding="utf-8", errors="replace")


# `antt nf`'s `-j` and `--memory-limit`. The limit is **per task** and the
# default thread count is the CPU's, so 20 cores times 32 GiB reserved 640 GiB and
# antt segfaulted on a 16 GiB machine. Measured at "-j 2 --memory-limit 3GiB":
# exit 0, peak 9215 MB.
NF_JOBS = os.environ.get("RATTLE_JOBS", "1")
NF_MEMORY = os.environ.get("RATTLE_MEMORY", "7GiB")

def nf(name):
    out = run_nf(name)
    for line in reversed(out.stdout.splitlines()):
        if line.startswith('"'):
            return json.loads(line)
    raise SystemExit(name + ": no string in output\n" + out.stdout + out.stderr)


def nf_raw(name):
    out = run_nf(name)
    for line in reversed(out.stdout.splitlines()):
        line = line.strip()
        if line and not line.startswith("antt:") and not line.startswith("src/"):
            return line
    raise SystemExit(name + ": no value in output\n" + out.stdout + out.stderr)


def main(source):
    escaped = source.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    (ROOT / "src" / "Real.antt").write_bytes(TEMPLATE.replace("__SOURCE__", escaped).encode("utf-8"))
    subprocess.run([str(ANTT), "check", str(ROOT / "src" / "Real.antt")], check=True,
                   stdout=subprocess.DEVNULL)
    rust = nf("all_rust")
    if rust in ("none", "refused"):
        raise SystemExit("front end: " + rust)
    fid = int(nf_raw("main_id"))
    wrapper = "\nuse std::mem::MaybeUninit;\nfn main() { println!(\"main = {}\", f%020d()); }\n" % fid
    # A system call needs a C entry point, and the C signature differs per
    # platform, so the file carries a shim for the names it uses. The shim uses
    # `libc`, which rustc alone will not find, so the file goes to cargo.
    uses_libc = any(n in rust for n in ("write(", "read(", "rattle_args(", "rattle_arg_byte(", "rattle_count(", "rattle_kongs(", "ui_push(", "ui_text("))
    if uses_libc:
        wrapper = SHIM + wrapper
    (TEMP / "rust-backend" / "out").mkdir(exist_ok=True)
    (TEMP / "rust-backend" / "out" / "real.rs").write_bytes((rust + wrapper).encode("utf-8"))
    build = subprocess.run([str(RUSTC), "--edition", "2021",
                            str(TEMP / "rust-backend" / "out" / "real.rs"),
                            "-o", str(TEMP / "rust-backend" / "out" / "real.exe")],
                           capture_output=True, text=True)
    if build.returncode != 0:
        print(rust)
        raise SystemExit(build.stderr)
    run = subprocess.run([str(TEMP / "rust-backend" / "out" / "real.exe")], capture_output=True, text=True)
    print(run.stdout.strip())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "fn main() -> u8 { 42 }")
