"""Cross-check the finished CLI against independent implementations.

    python build.py
    python checks/crosscheck.py

The CLI is the thing under test. For every hand in `checks/cases.txt` this runs
it and compares each reading it prints with three implementations that share no
formula with it:

  sets              enumerate a pair, backtrack 4 - k sets
  seven pairs       seven tile kinds with two or more copies
  thirteen orphans  the thirteen terminals and honours, one of them twice

A kong is an action, so the CLI prints several readings of one hand; each is
checked on its own. With `--kan` in the case line the CLI is in exact mode and
prints one reading.

The point is independence: a disagreement is a real bug in one side, not a
shared mistake. That is what retracted an earlier claim of a printer defect
(LOCAL-CHANGES.md section 6).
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


def sets_waits(counts, kongs=0):
    return [t for t in range(34)
            if sets_win([*counts[:t], counts[t] + 1, *counts[t + 1:]], kongs)]


def chiitoi_shanten(counts):
    p = sum(1 for c in counts if c >= 2)
    return -1 if p >= 7 else 6 - p


def chiitoi_win(counts):
    return sum(1 for c in counts if c >= 2) == 7


def kokushi_shanten(counts):
    present = sum(1 for i in YAOCHU if counts[i] > 0)
    paired = any(counts[i] >= 2 for i in YAOCHU)
    if present == 13 and paired:
        return -1
    if present == 13:
        return 0
    return 12 - present


def kokushi_win(counts):
    return (all(counts[i] >= 1 for i in YAOCHU)
            and any(counts[i] >= 2 for i in YAOCHU))


def readings(counts, limit=4):
    """Every kong reading of a hand, as the CLI enumerates them."""
    out = []

    def walk(tile, hand, kongs):
        if tile == 34 or len(kongs) == limit:
            out.append((kongs[:], hand))
            return
        walk(tile + 1, hand, kongs)
        if hand[tile] >= 3:
            c = hand[:]
            c[tile] -= 3
            kongs.append(tile)
            walk(tile + 1, c, kongs)
            kongs.pop()

    walk(0, counts[:], [])
    return out


def label_of(kongs):
    if not kongs:
        return "no kong"
    if len(kongs) == 1:
        return "kong " + name(kongs[0])
    return "kongs " + ", ".join(name(t) for t in kongs)


def parse_output(out):
    """'  kong 3m   shanten 0' into {label: value}."""
    got = {}
    for line in out.splitlines():
        if "shanten " not in line:
            continue
        label, rest = line.split("shanten ", 1)
        got[label.strip()] = int(rest.strip().split()[0])
    return got


def independent(hand, kongs, total):
    """The value the three independent paths give this reading, or None."""
    waits = sets_waits(hand, kongs)
    complete = sets_win(hand[:], kongs)
    if kongs == 0:
        complete = complete or chiitoi_win(hand) or kokushi_win(hand)
        ready = bool(waits) or chiitoi_win(hand) or kokushi_win(hand)
    else:
        ready = bool(waits)
    if total == 14 - 3 * kongs and complete:
        return -1
    if total == 13 - 3 * kongs and ready:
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
        total = sum(counts)
        out = subprocess.run([str(EXE)] + parts, capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout
        got = parse_output(out)
        if not got:
            failures += 1
            print(f"FAIL {line:<32} no readings in the output: {out!r}")
            continue

        if len(parts) > 1 and parts[1] == "--kan":
            kongs = [next(t for t in range(34) if parse(parts[i])[t] > 0)
                     for i in range(2, len(parts))]
            want = independent(counts, len(kongs), total)
            entry = got.get(label_of(kongs))
            hands += 1
            if entry is None:
                failures += 1
                print(f"FAIL {line:<32} no reading {label_of(kongs)!r}")
            elif want is not None and entry != want:
                failures += 1
                print(f"FAIL {line:<32} {label_of(kongs):<22} cli {entry}, independent {want}")
            else:
                print(f"ok   {line:<32} {label_of(kongs)} shanten {entry}")
            continue

        rs = [(ks, h) for ks, h in readings(counts)
              if sum(h) + 3 * len(ks) in (13, 14)]
        if not rs:
            print(f"skip {line:<32} (no legal reading)")
            continue
        bad = 0
        for ks, hand in rs:
            label = label_of(ks)
            if label not in got:
                failures += 1
                bad += 1
                print(f"FAIL {line:<32} no reading {label!r}")
                continue
            want = independent(hand, len(ks), total)
            if want is not None and got[label] != want:
                failures += 1
                bad += 1
                print(f"FAIL {line:<32} {label:<22} cli {got[label]}, independent {want}")
        hands += 1
        if bad == 0:
            print(f"ok   {line:<32} {len(rs)} reading(s)")

    print(f"\n{hands} hand(s) checked, {failures} failure(s)")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
