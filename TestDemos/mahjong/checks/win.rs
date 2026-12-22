// An independent check of a 14-tile hand: is it four sets and a pair?
//
// This shares nothing with the shanten formula in mahjong.rt. It enumerates a
// pair, then backtracks four sets, so it is a second algorithm path to check
// the Rattle one against. `crosscheck.py` builds it beside the transpiled
// `shanten.rs` and compares the two over every hand in `cases.txt`.

/// Remove `need` sets. Everything before the first non-zero tile is already
/// settled, so the search starts there.
fn sets(c: &mut [u8; 34], need: u8) -> bool {
    if need == 0 {
        return c.iter().all(|&v| v == 0);
    }
    let mut i = 0;
    while i < 34 && c[i] == 0 {
        i += 1;
    }
    if i == 34 {
        return false;
    }
    if c[i] >= 3 {
        c[i] -= 3;
        if sets(c, need - 1) {
            c[i] += 3;
            return true;
        }
        c[i] += 3;
    }
    if i < 27 && i % 9 <= 6 && c[i + 1] >= 1 && c[i + 2] >= 1 {
        c[i] -= 1;
        c[i + 1] -= 1;
        c[i + 2] -= 1;
        if sets(c, need - 1) {
            c[i] += 1;
            c[i + 1] += 1;
            c[i + 2] += 1;
            return true;
        }
        c[i] += 1;
        c[i + 1] += 1;
        c[i + 2] += 1;
    }
    false
}

/// Four sets and a pair, over exactly these 14 tiles.
pub fn is_win(c: &mut [u8; 34]) -> bool {
    for p in 0..34 {
        if c[p] >= 2 {
            c[p] -= 2;
            if sets(c, 4) {
                c[p] += 2;
                return true;
            }
            c[p] += 2;
        }
    }
    false
}

/// Seven pairs: seven tile kinds with at least two copies.
pub fn is_chiitoi_win(counts: &[u8; 34]) -> bool {
    counts.iter().filter(|&&c| c >= 2).count() == 7
}

/// Thirteen orphans: all thirteen terminal and honour kinds, one of them twice.
pub fn is_kokushi_win(counts: &[u8; 34]) -> bool {
    const YAOCHU: [usize; 13] = [0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33];
    YAOCHU.iter().all(|&i| counts[i] >= 1) && YAOCHU.iter().any(|&i| counts[i] >= 2)
}

/// The tiles that would complete a 13-tile hand, by this independent path.
pub fn waits(counts: &[u8; 34]) -> Vec<usize> {
    let mut out = Vec::new();
    for tile in 0..34 {
        let mut c = *counts;
        c[tile] += 1;
        if is_win(&mut c) {
            out.push(tile);
        }
    }
    out
}
