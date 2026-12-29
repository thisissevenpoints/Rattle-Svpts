"""Bucket the corpus failures by cause, instead of reading the first twelve.

    python classify.py

`corpus.py` prints the first dozen faults, which is enough to see that something
is wrong and not enough to choose what to fix next. This runs the same two steps
and counts by the shape of the error, so the next fix is the biggest bucket rather
than whichever file sorts first.

A file is classified at the first stage that refuses it:
  refused          the compiler's own check, by its message
  rustc:<kind>     rustc's error, by code when it has one and by message otherwise
  accepted         rustc is satisfied
"""
import collections
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
BUILD = HERE / "build"
COMPILER = BUILD / "compiler.exe"

# Rustc's codes say what the failure is, so `E0433` counts as one bucket however
# many files hit it. Messages without a code are bucketed by their first words,
# with the file names and numbers taken out so the same fault lands together.
PATTERNS = [
    (re.compile(r"unresolved import `(\w+)`"), lambda m: f"unresolved import `{m.group(1)}`"),
    (re.compile(r"cannot find (?:type|value|function|macro|derive macro|attribute) `(\w+)`"),
     lambda m: f"cannot find {m.group(0).split()[2]} `{m.group(1)}`"),
    (re.compile(r"use of unstable library feature `(\w+)`"), lambda m: f"unstable `{m.group(1)}`"),
    (re.compile(r"unknown start of token: (\S+)"), lambda m: f"unknown token {m.group(1)}"),
    (re.compile(r"expected (.+?), found (.+)"), lambda m: f"expected {m.group(1)}"),
    (re.compile(r"file not found for module `(\w+)`"), lambda m: "cross-file module"),
    (re.compile(r"trait bound .*`Drop` is not satisfied"), lambda m: "Drop bound"),
    (re.compile(r"unclosed delimiter"), lambda m: "unclosed delimiter"),
    (re.compile(r"macro expansion ends with an incomplete expression"), lambda m: "macro expansion"),
]


# Some Rattle programs use a library feature that only nightly has (portable_simd). The
# emitted Rust is correct; stable refuses it for being unstable. So prefer a pinned nightly
# when one is installed, which measures the compiler rather than the toolchain.
def _rustc() -> list:
    for candidate in (["rustc", "+nightly-2026-08-15"], ["rustc"]):
        probe = subprocess.run(candidate + ["-vV"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
        if probe.returncode == 0:
            return candidate
    return ["rustc"]


RUSTC = _rustc()


def host_target() -> str:
    '''The host triple rustc reports, or empty when it cannot be asked.'''
    found = subprocess.run(['rustc', '-vV'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    for line in found.stdout.splitlines():
        if line.startswith('host: '):
            return line[6:].strip()
    return ''


def declared_target(text: str) -> str:
    '''The triple a file names in a targets attribute, or empty.'''
    marker = '#![targets('
    at = text.find(marker)
    if at < 0:
        return ''
    end = text.find(')', at)
    if end < 0:
        return ''
    return text[at + len(marker):end].strip().strip(chr(34))


def bucket(stderr: str) -> str:
    for line in stderr.splitlines():
        if not line.startswith("error"):
            continue
        code = re.search(r"error\[(E\d+)\]", line)
        body = line.split(": ", 1)[1] if ": " in line else line
        key = body
        for pattern, describe in PATTERNS:
            found = pattern.search(body)
            if found:
                key = describe(found)
                break
        else:
            # No pattern matched: keep the message's first five words, which is
            # usually enough to tell one fault from another.
            key = " ".join(body.split()[:5])
        return f"{code.group(1)} {key}" if code else key
    return "no error line"


def floor() -> int:
    '''The accepted count the last change measured, or -1 when there is no floor file.

    A floor turns a measurement into a gate: `classify.py --floor` fails when the count is
    below it, so a change that quietly loses files is caught rather than noticed later.
    '''
    at = BUILD.parent.parent / "corpus_floor.txt"
    if not at.exists():
        return -1
    try:
        return int(at.read_text(encoding="utf-8").strip())
    except ValueError:
        return -1


def main() -> None:
    if not COMPILER.exists():
        raise SystemExit(f"no {COMPILER} - run bootstrap.py first")
    sources = sorted(p for p in ROOT.rglob("*.rt")
                     if "temp" not in p.parts and "target" not in p.parts
                     and "#![dialect(" in p.read_text(encoding="utf-8", errors="replace"))
    counts = collections.Counter()
    # A file that names a target is not for this machine. Counting it as a failure is a
    # measurement fault: the compiler is being asked to compile a Linux program on Windows
    # and blamed for not doing it.
    host = host_target()
    other_target = 0
    samples = {}
    for source in sources:
        target = declared_target(source.read_text(encoding='utf-8', errors='replace'))
        if target and host and target != host:
            other_target += 1
            continue
        done = subprocess.run([str(COMPILER), str(source)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        if done.returncode != 0:
            key = "refused: " + " ".join(done.stderr.split()[:6])
            counts[key] += 1
            samples.setdefault(key, source)
            continue
        out = BUILD / "classify.rs"
        text = done.stdout
        if "simd" in text:
            # A program using core::simd needs the feature gate that a real Rust file using
            # it would carry, and which the compiler does not add.
            text = "#![feature(portable_simd)]\n" + text
        out.write_text(text, encoding="utf-8", newline="\n")
        built = subprocess.run(RUSTC + ["--crate-type", "lib", "--emit=metadata", "-O",
                                "--edition", "2024", str(out),
                                "-o", str(BUILD / "classify.rmeta")],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
        if built.returncode == 0:
            counts["accepted"] += 1
        else:
            key = bucket(built.stderr)
            counts[key] += 1
            samples.setdefault(key, source)
    print(f"{len(sources)} Rattle files\n")
    if other_target:
        print(f"{other_target} declare another target, so they are not for this machine (host {host})")
        print()
    for key, n in counts.most_common():
        where = samples.get(key)
        at = f"  [{where.relative_to(ROOT)}]" if where else ""
        print(f"{n:5}  {key}{at}")
    if "--floor" in sys.argv:
        want = floor()
        if want < 0:
            print("no corpus_floor.txt, so there is nothing to hold the count to")
        elif counts["accepted"] < want:
            raise SystemExit(f"accepted {counts['accepted']} is below the floor of {want}")
        else:
            print(f"floor held: {counts['accepted']} accepted, floor {want}")


if __name__ == "__main__":
    main()
