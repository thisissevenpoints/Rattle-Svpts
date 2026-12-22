// The command-line shell for the riichi shanten detector.
//
// `mahjong.rt` holds the set-form detector; the transpiler turns it into
// `shanten.rs`, which this file is compiled with. This shell parses the
// argument and prints, because the transpiler's runtime has no I/O yet.
//
// A kong is not a property of the tiles: 11123333444555 is a perfectly good
// non-kong winning hand. So the shell does both readings and prints each:
//
//   default        every way to read the hand, with and without kongs
//   --kan <tile>   exact mode: the kongs are named, their tiles are not in
//                  the hand, and nothing is inferred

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

fn pairs(counts: &[u8; 34]) -> u32 {
    counts.iter().filter(|&&c| c >= 2).count() as u32
}

fn chiitoi_shanten(counts: &[u8; 34]) -> i32 {
    let p = pairs(counts);
    if p >= 7 {
        -1
    } else {
        (6 - p) as i32
    }
}

fn chiitoi_waits(counts: &[u8; 34]) -> Vec<usize> {
    (0..34)
        .filter(|&tile| {
            let mut c = *counts;
            c[tile] += 1;
            pairs(&c) >= 7
        })
        .collect()
}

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
    YAOCHU
        .iter()
        .copied()
        .filter(|&tile| {
            let mut c = *counts;
            c[tile] += 1;
            kokushi_shanten(&c) < kokushi_shanten(counts)
        })
        .collect()
}

/// One reading of the hand: a kong list and the hand left after taking the
/// kongs' tiles out of it. The number with each kong is how many tiles it
/// takes: 3 for an exposed kong, 4 for a concealed one.
#[derive(Clone)]
struct Reading {
    kongs: Vec<(usize, u8)>,
    hand: [u8; 34],
}

/// Every way to read the hand as some set of kongs. A tile kind with four or
/// more can be a concealed kong, one with three or more an exposed kong, and
/// every kind can also be left alone. At most four kongs.
fn readings(counts: &[u8; 34]) -> Vec<Reading> {
    fn walk(counts: &[u8; 34], tile: usize, kongs: &mut Vec<(usize, u8)>, out: &mut Vec<Reading>) {
        if tile == 34 || kongs.len() == 4 {
            out.push(Reading { kongs: kongs.clone(), hand: *counts });
            return;
        }
        walk(counts, tile + 1, kongs, out);
        // A kong in this kind: three of the tiles leave the hand. Whether the
        // fourth came from elsewhere (exposed) or out of the hand (concealed)
        // does not change the shanten, so the reading records only the kind.
        if counts[tile] >= 3 {
            let mut c = *counts;
            c[tile] -= 3;
            kongs.push((tile, 3));
            walk(&c, tile + 1, kongs, out);
            kongs.pop();
        }
    }
    let mut out = Vec::new();
    walk(counts, 0, &mut Vec::new(), &mut out);
    out
}

fn describe(kongs: &[(usize, u8)]) -> String {
    if kongs.is_empty() {
        return "no kong".to_string();
    }
    let names: Vec<String> = kongs.iter().map(|&(tile, _)| tile_name(tile)).collect();
    if names.len() == 1 {
        format!("kong {}", names[0])
    } else {
        format!("kongs {}", names.join(", "))
    }
}

/// Print one reading: its shanten, and the waits when it is ready. The set
/// form always applies; seven pairs and orphans only with no kong, since a
/// hand with a kong is neither.
fn report(reading: &Reading) {
    let k = reading.kongs.len() as u8;
    let hand = reading.hand;
    let set_form = shanten::shanten_entry(hand, k);
    let (chiitoi, kokushi) = if k == 0 {
        (chiitoi_shanten(&hand), kokushi_shanten(&hand))
    } else {
        (99, 99)
    };
    let best = set_form.min(chiitoi).min(kokushi);
    let hand_total: u32 = hand.iter().map(|&c| c as u32).sum();
    println!("  {:<34} shanten {}", describe(&reading.kongs), best);
    if best < 0 {
        return;
    }
    let mut lines = Vec::new();
    if set_form == best {
        let mut w = Vec::new();
        for tile in 0..34 {
            if hand[tile] >= 4 {
                continue;
            }
            let mut with = hand;
            with[tile] += 1;
            if shanten::shanten_entry(with, k) == -1 {
                w.push(tile_name(tile));
            }
        }
        if !w.is_empty() {
            lines.push(format!("waits sets:        {}", w.join(" ")));
        }
    }
    if chiitoi == best {
        let w: Vec<String> = chiitoi_waits(&hand).iter().map(|&t| tile_name(t)).collect();
        if !w.is_empty() {
            lines.push(format!("waits seven pairs: {}", w.join(" ")));
        }
    }
    if kokushi == best {
        let w: Vec<String> = kokushi_waits(&hand).iter().map(|&t| tile_name(t)).collect();
        if !w.is_empty() {
            lines.push(format!("waits orphans:     {}", w.join(" ")));
        }
    }
    if hand_total != 13 || lines.is_empty() {
        if hand_total != 13 {
            println!("    ({} tiles in the hand; waits are for 13)", hand_total);
        }
    } else {
        for l in lines {
            println!("    {}", l);
        }
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        println!("usage: mahjong <tiles> [--kan <tile> ...]");
        println!("   e.g. mahjong 1m2p3s4z");
        println!("        mahjong 1m1m1m2m3m3m3m3m4m4m4m5m5m5m");
        println!("        mahjong 1m1m1m2m3m4m4m4m5m5m5m --kan 3m   (exact)");
        return;
    }

    let counts = parse(&args[1]);
    let total: u32 = counts.iter().map(|&c| c as u32).sum();

    let mut exact: Vec<usize> = Vec::new();
    let mut i = 2;
    while i < args.len() {
        if args[i] == "--kan" && i + 1 < args.len() {
            let k = parse(&args[i + 1]);
            match (0..34).find(|&t| k[t] > 0) {
                Some(t) => exact.push(t),
                None => println!("--kan needs a tile, got {:?}", args[i + 1]),
            }
            i += 2;
        } else {
            println!("ignoring {:?} (only --kan <tile> is understood)", args[i]);
            i += 1;
        }
    }

    if exact.is_empty() {
        println!("{}", args[1]);
        let mut all: Vec<Reading> = readings(&counts)
            .into_iter()
            // A reading is a position the rules allow: the hand that is left,
            // plus the three tiles per kong, is 13 tiles (ready) or 14 (won).
            .filter(|r| {
                let hand_total: u32 = r.hand.iter().map(|&c| c as u32).sum();
                let with_kongs = hand_total + 3 * r.kongs.len() as u32;
                with_kongs == 13 || with_kongs == 14
            })
            .collect();
        // fewest kongs first, so the plain reading comes first
        all.sort_by_key(|r| r.kongs.len());
        for reading in &all {
            report(reading);
        }
        if all.len() > 1 {
            println!("  ({} readings; a kong is an action, not a property of the tiles)",
                     all.len());
        }
    } else {
        println!("{}   [exact: {}]", args[1],
                 describe(&exact.iter().map(|&t| (t, 2)).collect::<Vec<_>>()));
        // exact mode: the named kongs' tiles are not in the hand
        let reading = Reading { kongs: exact.iter().map(|&t| (t, 2)).collect(), hand: counts };
        report(&reading);
    }
}
