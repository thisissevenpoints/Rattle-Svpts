// The command-line shell for the riichi shanten detector.
//
// `mahjong.rt` holds the detector; the transpiler turns it into `shanten.rs`,
// which this file is compiled with. This shell parses the argument and prints,
// because the transpiler's runtime has no I/O yet.
//
// A kong is NOT inferred from the tiles. `11123333444555` is a perfectly good
// non-kong winning hand, so four of a kind in the hand means nothing on its
// own: a kong has to be declared with `--kan`, and its tiles are not part of
// the hand. Each `--kan <tile>` is one completed set.

mod shanten;

use std::env;

const YAOCHU: [usize; 13] = [0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33];

/// "1m2p3s4z..." into the 34 counts: 0-8 = 1m-9m, 9-17 = 1p-9p,
/// 18-26 = 1s-9s, 27-33 = 1z-7z.
fn parse(text: &str) -> [u8; 34] {
    let bytes = text.as_bytes();
    let mut counts = [0u8; 34];
    let mut i = 0;
    while i + 1 < bytes.len() {
        let digit = bytes[i];
        if !(b'1'..=b'9').contains(&digit) {
            i += 1;
            continue;
        }
        let base = match bytes[i + 1] {
            b'm' => 0,
            b'p' => 9,
            b's' => 18,
            b'z' => 27,
            _ => {
                i += 2;
                continue;
            }
        };
        counts[base + (digit - b'0') as usize - 1] += 1;
        i += 2;
    }
    counts
}

fn tile_name(index: usize) -> String {
    if index < 27 {
        let suit = ["m", "p", "s"][index / 9];
        format!("{}{}", index % 9 + 1, suit)
    } else {
        format!("{}z", index - 27 + 1)
    }
}

/// Seven pairs: the number of tile kinds with at least two copies.
fn pairs(counts: &[u8; 34]) -> u32 {
    counts.iter().filter(|&&c| c >= 2).count() as u32
}

/// Chiitoitsu is a separate path from the set-based shanten: a hand can be
/// close in both, and the better one counts.
fn chiitoi_shanten(counts: &[u8; 34]) -> i32 {
    let p = pairs(counts);
    if p >= 7 {
        -1
    } else {
        (6 - p) as i32
    }
}

fn chiitoi_waits(counts: &[u8; 34]) -> Vec<usize> {
    let mut out = Vec::new();
    for tile in 0..34 {
        let mut c = *counts;
        c[tile] += 1;
        if pairs(&c) >= 7 {
            out.push(tile);
        }
    }
    out
}

/// Thirteen orphans: how many of the thirteen terminal and honour kinds are
/// present, and whether any of them is paired.
fn kokushi_shanten(counts: &[u8; 34]) -> i32 {
    let present = YAOCHU.iter().filter(|&&i| counts[i] > 0).count() as i32;
    let paired = YAOCHU.iter().any(|&i| counts[i] >= 2);
    if present == 13 && paired {
        -1
    } else if present == 13 {
        0
    } else {
        (12 - present) as i32
    }
}

fn kokushi_waits(counts: &[u8; 34]) -> Vec<usize> {
    let mut out = Vec::new();
    for &tile in YAOCHU.iter() {
        let mut c = *counts;
        c[tile] += 1;
        if kokushi_shanten(&c) < kokushi_shanten(counts) {
            out.push(tile);
        }
    }
    out
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        println!("usage: mahjong <tiles> [--kan <tile> ...]");
        println!("   e.g. mahjong 1m2p3s4z");
        println!("        mahjong 1m1m1m2m3m4m5m6m7m8m9m9m9m --kan 3m");
        return;
    }

    let counts = parse(&args[1]);
    let mut kongs = 0u8;
    let mut i = 2;
    while i < args.len() {
        if args[i] == "--kan" && i + 1 < args.len() {
            let k = parse(&args[i + 1]);
            if let Some(_) = (0..34).find(|&t| k[t] > 0) {
                kongs += 1;
            } else {
                println!("--kan needs a tile, got {:?}", args[i + 1]);
            }
            i += 2;
        } else {
            println!("ignoring {:?} (only --kan <tile> is understood)", args[i]);
            i += 1;
        }
    }
    let k = kongs;
    let total: u32 = counts.iter().map(|&c| c as u32).sum();

    // A kong's tiles are not in the hand: the hand is three shorter per kong.
    let standard = shanten::shanten_entry(counts, k);
    let chiitoi = if k == 0 { chiitoi_shanten(&counts) } else { 99 };
    let kokushi = if k == 0 { kokushi_shanten(&counts) } else { 99 };

    let best = standard.min(chiitoi).min(kokushi);
    if best < 0 {
        println!("-1   complete");
        return;
    }
    println!("shanten {}", best);

    if best == 0 {
        // A hand may be ready in more than one shape. Each shape that is ready
        // contributes its own waits, labelled, because they differ: seven pairs
        // waits for the seventh pair, the set form for a set.
        let mut lines: Vec<String> = Vec::new();
        if standard == 0 {
            let mut w = Vec::new();
            for tile in 0..34 {
                if counts[tile] >= 4 {
                    continue;
                }
                let mut with = counts;
                with[tile] += 1;
                if shanten::shanten_entry(with, k) == -1 {
                    w.push(tile_name(tile));
                }
            }
            if !w.is_empty() {
                lines.push(format!("sets:        {}", w.join(" ")));
            }
        }
        if chiitoi == 0 {
            let w: Vec<String> = chiitoi_waits(&counts).iter().map(|&t| tile_name(t)).collect();
            if !w.is_empty() {
                lines.push(format!("seven pairs: {}", w.join(" ")));
            }
        }
        if kokushi == 0 {
            let w: Vec<String> = kokushi_waits(&counts).iter().map(|&t| tile_name(t)).collect();
            if !w.is_empty() {
                lines.push(format!("orphans:     {}", w.join(" ")));
            }
        }
        if lines.is_empty() {
            println!("ready ({} tiles in hand, {} kong(s)); a wait list is for a 13-tile hand",
                     total, k);
        } else {
            for l in lines {
                println!("waits {}", l);
            }
        }
    }
}
