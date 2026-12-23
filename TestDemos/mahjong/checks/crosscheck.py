"""Cross-check the finished CLI against independent implementations.

    python build.py
    python checks/crosscheck.py

The CLI is the thing under test. For every hand in `checks/cases.txt` this runs
it and compares the value it prints with three implementations that share no
formula with it:

  sets              enumerate a pair, backtrack 4 - k sets
  seven pairs       seven tile kinds with two or more copies
  thirteen orphans  the thirteen terminals and honours, one of them twice

A kong is an action, so a hand may have several readings; the CLI prints the
best of them, and the independent side computes the same best. A `--kan` line
puts the CLI in exact mode, where the kongs are named and their tiles are not
in the hand.

The point is independence, not coverage: a disagreement is a real bug in one
side, not a shared mistake. That is what retracted an earlier claim of a
printer defect (LOCAL-CHANGES.md section 6).
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/mahjong/checks
DEMO = HERE.parent                            # TestDemos/mahjong
ROOT = DEMO.parent.parent                     # the repository root
EXE = ROOT / "temp" / "mahjong" / "mahjong.exe"
CASES = HERE / "cases.txt"

YAOCHU = [0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33]


def parse(text):
    counts = [0] * 34
    i = 0
    while i + 1 < len(text):
        if not ("1" <= text[i] <= "9"):
            i += 1
            continue
        base = {"m": 0, "p": 9, "s": 18, "z": 27}.get(text[i + 1])
        if base is None:
            i += 2
            continue
        counts[base + int(text[i]) - 1] += 1
        i += 2
    return counts


def name(tile):
    if tile < 27:
        return f"{tile % 9 + 1}{'mps'[tile // 9]}"
    return f"{tile - 26}z"


def sets_win(counts, kongs=0):
    """`4 - kongs` sets and a pair, sharing nothing with the shanten formula."""
    def sets(c, need):
        if need == 0:
            return all(v == 0 for v in c)
        i = 0
        while i < 34 and c[i] == 0:
            i += 1
        if i == 34:
            return False
        if c[i] >= 3:
            c[i] -= 3
            if sets(c, need - 1):
                c[i] += 3
                return True
            c[i] += 3
        if i < 27 and i % 9 <= 6 and c[i + 1] >= 1 and c[i + 2] >= 1:
            c[i] -= 1
            c[i + 1] -= 1
            c[i + 2] -= 1
            if sets(c, need - 1):
                c[i] += 1
                c[i + 1] += 1
                c[i + 2] += 1
                return True
            c[i] += 1
            c[i + 1] += 1
            c[i + 2] += 1
        return False

    for p in range(34):
        if counts[p] >= 2:
            counts[p] -= 2
            if sets(counts, 4 - kongs):
                counts[p] += 2
                return True
            counts[p] += 2
    return False


def chiitoi_shanten(counts):
    p = sum(1 for c in counts if c >= 2)
    return -1 if p >= 7 else 6 - p


def kokushi_shanten(counts):
    present = sum(1 for i in YAOCHU if counts[i] > 0)
    paired = any(counts[i] >= 2 for i in YAOCHU)
    if present == 13 and paired:
        return -1
    if present == 13:
        return 0
    return 12 - present


def independent(counts, kongs):
    """The value the independent paths can settle, or None."""
    if sets_win(counts[:], kongs):
        return -1
    if kongs == 0:
        if chiitoi_shanten(counts) < 0 or kokushi_shanten(counts) < 0:
            return -1
    if any(sets_win([*counts[:t], counts[t] + 1, *counts[t + 1:]], kongs)
           for t in range(34) if counts[t] < 4):
        return 0
    if kongs == 0 and (chiitoi_shanten(counts) == 0 or kokushi_shanten(counts) == 0):
        return 0
    return None


def main():
    if not EXE.exists():
        raise SystemExit(f"no {EXE} — run build.py first")
    hands = failures = 0
    for line in CASES.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        counts = parse(parts[0])
        kongs = 0
        if len(parts) > 1 and parts[1] == "--kan":
            # only a kong the hand can actually hold counts: three tiles of it
            for i in range(2, len(parts)):
                t = parse(parts[i])
                for tile in range(34):
                    if t[tile] > 0 and counts[tile] >= 3:
                        counts[tile] -= 3
                        kongs += 1
        out = subprocess.run([str(EXE)] + parts, capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout.strip()
        if not out:
            failures += 1
            print(f"FAIL {line:<32} no output")
            continue
        try:
            got = int(out.split()[0])
        except ValueError:
            failures += 1
            print(f"FAIL {line:<32} unreadable output: {out!r}")
            continue
        hands += 1
        want = independent(counts, kongs)
        if want is None:
            print(f"ok   {line:<32} shanten {got}  (not settled independently)")
        elif got != want:
            failures += 1
            print(f"FAIL {line:<32} cli {got}, independent {want}")
        else:
            print(f"ok   {line:<32} shanten {got}")

    print(f"\n{hands} hand(s) checked, {failures} failure(s)")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()