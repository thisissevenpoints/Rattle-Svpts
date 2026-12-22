// The command-line shell for the riichi shanten detector.
//
// `mahjong.rt` holds the detector; the transpiler turns it into `shanten.rs`,
// which this file is compiled with. This shell only parses the argument and
// prints, because the transpiler's runtime has no I/O yet.

mod shanten;

use std::env;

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
        let number = (digit - b'0') as usize;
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
        counts[base + number - 1] += 1;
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

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        println!("usage: mahjong <tiles>   e.g.  mahjong 1m2p3s4z");
        return;
    }
    let counts = parse(&args[1]);
    let total: usize = counts.iter().map(|&c| c as usize).sum();

    let value = shanten::shanten_entry(counts);
    if value < 0 {
        println!("-1   complete");
        return;
    }
    println!("shanten {}", value);

    if value == 0 {
        // Ready: the tiles that would complete it. Only meaningful for a
        // 13-tile hand, which is what a shanten counter is fed.
        let mut waits: Vec<String> = Vec::new();
        for tile in 0..34 {
            if counts[tile] >= 4 {
                continue;
            }
            let mut with = counts;
            with[tile] += 1;
            if shanten::shanten_entry(with) == -1 {
                waits.push(tile_name(tile));
            }
        }
        if total == 13 && !waits.is_empty() {
            println!("waits: {}", waits.join(" "));
        } else {
            println!("ready ({} tiles; a wait list is for a 13-tile hand)", total);
        }
    }
}
