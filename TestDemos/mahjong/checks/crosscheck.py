"""Cross-check the finished CLI against independent implementations.

    python build.py
    python checks/crosscheck.py

The CLI is the thing under test: it is compiled from `mahjong.rt` by the
transpiler, then linked with `main.rs`. This script runs it once per hand in
`checks/cases.txt` and compares what it prints with three implementations that
share no formula with it:

  sets           four sets and a pair, by enumerating a pair and backtracking
  seven pairs    seven tile kinds with two or more copies
  thirteen orphans  the thirteen terminals and honours, one of them twice

The point is independence, not coverage: a disagreement is a real bug in one
side, not a shared mistake. It was such a check that retracted an earlier claim
of a printer defect (LOCAL-CHANGES.md section 6).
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


def sets_win(counts, kongs=0):
    """`4 - kongs` sets and a pair, by a route that shares nothing with the formula."""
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


def sets_waits(counts, kongs=0):
    return [t for t in range(34)
            if sets_win([*counts[:t], counts[t] + 1, *counts[t + 1:]], kongs)]


def chiitoi_win(counts):
    return sum(1 for c in counts if c >= 2) == 7


def kokushi_win(counts):
    return all(counts[i] >= 1 for i in YAOCHU) and any(counts[i] >= 2 for i in YAOCHU)


def name(tile):
    if tile < 27:
        return f"{tile % 9 + 1}{'mps'[tile // 9]}"
    return f"{tile - 26}z"


def main():
    if not EXE.exists():
        raise SystemExit(f"no {EXE} — run build.py first")
    checked = failed = 0
    for line in CASES.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # A line may declare kongs after the hand, as the CLI does. A kong is
        # never inferred from the tiles.
        parts = line.split()
        kongs = sum(1 for a in parts[1:] if a == "--kan")
        counts = parse(parts[0])
        total = sum(counts)
        # A kong's tiles are not in the hand, so the hand is three shorter per
        # kong: 13 or 14 tiles with none, 10 or 11 with one, and so on.
        if total not in (13 - 3 * kongs, 14 - 3 * kongs):
            print(f"skip {line:<30} ({total} tiles, {kongs} kong(s))")
            continue

        argv = [str(EXE), parts[0]] + ["--kan", "1m"] * kongs
        out = subprocess.run(argv, capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout
        lines = [l for l in out.splitlines() if l.strip()]
        if lines and lines[0].startswith("-1"):
            got = -1
        elif lines and lines[0].startswith("shanten "):
            got = int(lines[0].split()[1])
        else:
            failed += 1
            print(f"FAIL {line:<30} unexpected output: {out!r}")
            continue

        waits = sets_waits(counts, kongs)
        complete = (sets_win(counts[:], kongs) or chiitoi_win(counts)
                    or kokushi_win(counts))
        ready = bool(waits) or chiitoi_win(counts) or kokushi_win(counts)
        # A complete hand is 4-k sets and a pair; a ready one is one tile short.
        if total == 14 - 3 * kongs:
            want = -1 if complete else None
        else:
            want = 0 if ready else None

        checked += 1
        if want is None:
            if got < 0:
                failed += 1
                print(f"FAIL {line:<30} says complete, but nothing here completes")
            else:
                shapes = []
                if waits:
                    shapes.append("sets")
                if chiitoi_win(counts):
                    shapes.append("seven pairs")
                if kokushi_win(counts):
                    shapes.append("orphans")
                print(f"ok   {line:<30} shanten {got}  (no wait list: {', '.join(shapes) or 'none'})")
        elif got == want:
            print(f"ok   {line:<30} shanten {got}")
        else:
            failed += 1
            detail = f"waits {' '.join(name(t) for t in waits)}" if waits else "no set wait"
            print(f"FAIL {line:<30} cli {got}, independent {want}  ({detail})")

    print(f"\n{checked} checked, {failed} failed")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
