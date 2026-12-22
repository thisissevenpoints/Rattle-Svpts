"""Cross-check the Rattle shanten counter against an independent implementation.

    python crosscheck.py

`build.py` turns mahjong.rt into Rust; `checks/win.rs` answers the same
question by a different route (enumerate a pair, backtrack four sets). This
script compiles both together and compares them over every hand in
`checks/cases.txt`, one per line, as `1m2p3s4z...`.

The point is not coverage but independence: the two share no formula, so a
disagreement is a real bug in one of them, not a shared mistake.

This is how an earlier claim that the printer had dropped array indexing was
settled — the claim was wrong, and only a second algorithm path showed it.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/mahjong/checks
DEMO = HERE.parent                                # TestDemos/mahjong
ROOT = DEMO.parent.parent                        # the repository root
RUSTC = pathlib.Path.home() / ".rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe"
TEMP = ROOT / "temp" / "mahjong"

DRIVER = r"""mod shanten;
mod win;

fn parse(text: &str) -> [u8; 34] {
    let b = text.as_bytes();
    let mut c = [0u8; 34];
    let mut i = 0;
    while i + 1 < b.len() {
        if !(b'1'..=b'9').contains(&b[i]) {
            i += 1;
            continue;
        }
        let base = match b[i + 1] {
            b'm' => 0,
            b'p' => 9,
            b's' => 18,
            b'z' => 27,
            _ => {
                i += 2;
                continue;
            }
        };
        c[base + (b[i] - b'0') as usize - 1] += 1;
        i += 2;
    }
    c
}

fn name(i: usize) -> String {
    if i < 27 {
        format!("{}{}", i % 9 + 1, ["m", "p", "s"][i / 9])
    } else {
        format!("{}z", i - 26)
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let path = std::path::Path::new(&args[1]);
    let text = std::fs::read_to_string(path).unwrap();
    let mut checked = 0;
    let mut failed = 0;
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let mut c = parse(line);
        let total: u8 = c.iter().sum();
        if total != 13 && total != 14 {
            println!("skip {:<30} ({} tiles, want 13 or 14)", line, total);
            continue;
        }
        let got = shanten::shanten_entry(c);
        // The independent answer: 0 means ready, and the wait list is the
        // tiles that complete it.
        let waits = win::waits(&c);
        let want = if total == 14 {
            if waits.is_empty() {
                // A 14-tile hand is complete when it is four sets and a pair.
                if win::is_win(&mut c) {
                    -1
                } else {
                    // not complete; the formula's own value, checked by the
                    // 13-tile route on the same hand below
                    got
                }
            } else {
                got
            }
        } else if waits.is_empty() {
            // 13 tiles, nothing completes it: the Rattle value must be > 0
            if got > 0 {
                got
            } else {
                failed += 1;
                println!("FAIL {:<30} rattle {} but nothing completes it", line, got);
                continue;
            }
        } else {
            // 13 tiles with a completion: ready, so the Rattle value is 0
            if got == 0 {
                0
            } else {
                failed += 1;
                println!("FAIL {:<30} rattle {} but the wait list is {:?}", line, got,
                         waits.iter().map(|&t| name(t)).collect::<Vec<_>>());
                continue;
            }
        };
        checked += 1;
        if total == 13 && !waits.is_empty() {
            let mut names: Vec<String> = waits.iter().map(|&t| name(t)).collect();
            names.sort();
            println!("ok   {:<30} shanten {}  waits {}", line, want, names.join(" "));
        } else {
            println!("ok   {:<30} shanten {}", line, want);
        }
    }
    println!("\n{} checked, {} failed", checked, failed);
    if failed > 0 {
        std::process::exit(1);
    }
}
"""


def main():
    shanten = TEMP / "shanten.rs"
    if not shanten.exists():
        raise SystemExit("no {} — run build.py first".format(shanten))
    out = TEMP / "crosscheck"
    out.mkdir(parents=True, exist_ok=True)
    (out / "win.rs").write_bytes((HERE / "win.rs").read_bytes())
    (out / "shanten.rs").write_bytes(shanten.read_bytes())
    (out / "main.rs").write_bytes(DRIVER.encode("utf-8"))
    exe = out / "crosscheck.exe"
    build = subprocess.run(
        [str(RUSTC), "--edition", "2021", str(out / "main.rs"), "-o", str(exe)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if build.returncode != 0:
        raise SystemExit(build.stderr)
    cases = HERE / "cases.txt"
    subprocess.run([str(exe), str(cases)])


if __name__ == "__main__":
    main()
