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

    wrapper = "\nuse std::mem::MaybeUninit;\nfn main() { println!(\"{}\", f%020d()); }\n" % int(fid)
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
