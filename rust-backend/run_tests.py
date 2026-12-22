"""Emit every test's Rust, compile it, run it, and compare with the expected values."""
import json
import pathlib
import time
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent
TEMP = ROOT.parent / "temp"
ANTT = TEMP / "antt" / "debug" / "antt.exe"
RUSTC = pathlib.Path.home() / ".rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe"

subprocess.run([sys.executable, str(ROOT / "gen_tests.py")], check=True)
subprocess.run([str(ANTT), "check", str(ROOT / "src" / "Tests.antt")], check=True,
               stdout=subprocess.DEVNULL)

tests = json.loads((ROOT / "tests.json").read_text(encoding="utf-8"))


def nf(name):
    out = subprocess.run([str(ANTT), "nf", str(ROOT / "src" / "Tests.antt"), name],
                         capture_output=True, cwd=str(ROOT), encoding="utf-8", errors="replace")
    for line in reversed(out.stdout.splitlines()):
        if line.startswith('"'):
            return json.loads(line)
    raise SystemExit(f"{name}: no string in output\n{out.stdout}\n{out.stderr}")


parts = ["use std::mem::MaybeUninit;", "#[derive(Clone, Copy)]", "pub struct T" + "0"*20 + " { f0000: u64, f0001: u64 }", "#[derive(Clone, Copy)]", "pub struct T" + "0"*19 + "2 { f0000: T" + "0"*20 + ", f0001: u64 }", ""]
calls = []
blob = nf("all_tests_rust")
parts.append(blob)
for i, test in enumerate(tests):
    if test["expected"] is not None:
        args = ", ".join(str(a) for a in test.get("args", []))
        calls.append('    println!("%d %s = {}", f%020d(%s));' % (i, test["name"], i, args))


main = "\nfn main() {\n" + "\n".join(calls) + "\n}\n"
(TEMP / "rust-backend" / "out").mkdir(exist_ok=True)
(TEMP / "rust-backend" / "out" / "tests.rs").write_text("\n".join(parts) + main, encoding="utf-8")

exe = TEMP / "rust-backend" / "out" / "tests.exe"
build = subprocess.run([str(RUSTC), "--edition", "2021", str(TEMP / "rust-backend" / "out" / "tests.rs"),
                        "-o", str(exe)], capture_output=True, text=True)
if build.returncode != 0:
    print(build.stderr)
    raise SystemExit("rustc failed")

run = subprocess.run([str(exe)], capture_output=True, text=True)
lines = dict(line.split(" = ", 1) for line in run.stdout.splitlines() if " = " in line)

failed = 0
for i, test in enumerate(tests):
    if test["expected"] is None:
        continue
    got = lines.get(f"{i} {test['name']}")
    ok = got == str(test["expected"])
    print(f"{'ok  ' if ok else 'FAIL'} {i:2d} {test['name']:<14} expected {test['expected']!s:<6} got {got}")
    failed += not ok
print(f"\n{len([t for t in tests if t['expected'] is not None]) - failed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
