"""Run the feature matrix: one small Rattle program per feature, through the whole pipeline.

    python run.py

Each case is written to cases/<name>.rt, then goes through the same steps as real.py:
AnTT front end -> MIR -> Rust -> rustc -> run. The table says what passed and, for the rest,
which gate refused it.
"""
import json
import pathlib
import subprocess
import sys

from cases import CASES

ROOT = pathlib.Path(__file__).parent
BACKEND = ROOT.parent
TEMP = BACKEND.parent / "temp"
ANTT = TEMP / "antt" / "debug" / "antt.exe"
RUSTC = pathlib.Path.home() / ".rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe"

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

import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from real import TEMPLATE


def run_nf(name):
    return subprocess.run([str(ANTT), "nf", "--step-limit", "400000000", "--memory-limit", "32GiB", str(ROOT / "src" / "Real.antt"), name],
                          capture_output=True, cwd=str(ROOT), encoding="utf-8", errors="replace", timeout=120)


def nf(name):
    out = run_nf(name)
    for line in reversed(out.stdout.splitlines()):
        if line.startswith('"'):
            return json.loads(line)
    return None


def nf_raw(name):
    out = run_nf(name)
    for line in reversed(out.stdout.splitlines()):
        line = line.strip()
        if line and not line.startswith("antt:") and not line.startswith("src/"):
            return line
    return None


def check(name, source):
    (ROOT / "src").mkdir(exist_ok=True)
    (ROOT / "src" / "Lib.antt").write_bytes(b"pub mod Real\n")
    escaped = source.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    (ROOT / "src" / "Real.antt").write_bytes(TEMPLATE.replace("__SOURCE__", escaped).encode("utf-8"))
    (ROOT / "cases" / (name + ".rt")).write_bytes(source.encode("utf-8"))

    built = subprocess.run([str(ANTT), "check", str(ROOT / "src" / "Real.antt")],
                           capture_output=True, text=True, timeout=180)
    if built.returncode != 0:
        return "front end", None


    rust = nf("all_rust")
    fid = nf_raw("main_id")
    if not rust or rust in ("none", "refused") or fid is None:
        return "emit", None

    wrapper = ("\n" + SHIM if any(n in rust for n in ("write(", "read(", "rattle_args(", "rattle_arg_byte(", "rattle_count(", "rattle_kongs(")) else "\n") + "use std::mem::MaybeUninit;\nfn main() { println!(\"{}\", f%020d()); }\n" % int(fid)
    (TEMP / "rust-backend" / "out").mkdir(exist_ok=True)
    (TEMP / "rust-backend" / "out" / "case.rs").write_bytes((rust + wrapper).encode("utf-8"))
    built = subprocess.run([str(RUSTC), "--edition", "2021", str(TEMP / "rust-backend" / "out" / "case.rs"),
                            "-o", str(TEMP / "rust-backend" / "out" / "case.exe")], capture_output=True, text=True, timeout=180)
    if built.returncode != 0:
        first = next((l for l in built.stderr.splitlines() if l.startswith("error")), "rustc")
        return "rustc", first[:70]

    run = subprocess.run([str(TEMP / "rust-backend" / "out" / "case.exe")], capture_output=True, text=True, timeout=30)
    return None, run.stdout.strip()


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    passed = failed = 0
    rows = []
    for name, source, expected in CASES:
        if only and only not in name:
            continue
        gate, got = check(name, source)
        if gate is None and got == str(expected):
            passed += 1
            rows.append((name, "ok", str(expected)))
        else:
            failed += 1
            rows.append((name, gate or "value", f"{got} != {expected}" if gate is None else got))

    width = max(len(r[0]) for r in rows) + 2
    for name, gate, detail in rows:
        mark = "ok  " if gate == "ok" else "FAIL"
        print(f"{mark} {name:<{width}} {detail if gate != 'ok' else detail}" + (f"   [{gate}]" if gate else ""))
    print(f"\n{passed} passed, {failed} failed, {len(rows)} cases")


if __name__ == "__main__":
    main()
