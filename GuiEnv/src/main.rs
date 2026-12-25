//! Guienv: a native window onto this working copy.
//!
//! The repository is four upstream trees plus a transpiler and a demo, and the
//! commands that tie them together are scattered across Python scripts. This
//! is one window that shows what is here and runs the suites.
//!
//! It is deliberately plain egui: a tree on the left, a panel on the right,
//! and a status bar with the last run. Nothing is downloaded; the crates are
//! already in the local cargo cache.

use std::env;

use eframe::egui;
use egui::{Color32, RichText};

/// One thing in the tree.
struct Entry {
    name: &'static str,
    kind: Kind,
    /// What to run, if it is a command.
    run: Option<&'static str>,
    detail: &'static str,
}

#[derive(PartialEq)]
enum Kind {
    Component,
    Suite,
    Tool,
    Demo,
    Directory,
}

const ENTRIES: &[Entry] = &[
    Entry {
        name: "Rattle",
        kind: Kind::Component,
        run: None,
        detail: "上游子树 rattle/，叠上四个修复提交（第 3 节）。",
    },
    Entry {
        name: "AnTT",
        kind: Kind::Component,
        run: None,
        detail: "上游子树 antt/，叠上 Windows 移植与两个上游 issue 修复。",
    },
    Entry {
        name: "x86-model",
        kind: Kind::Component,
        run: None,
        detail: "上游子树 x86-model/，未改动。",
    },
    Entry {
        name: "rust-backend",
        kind: Kind::Component,
        run: None,
        detail: "新增：MIR → Rust 打印器，加三个测试套件。",
    },
    Entry {
        name: "run_tests.py",
        kind: Kind::Suite,
        run: Some("python run_tests.py"),
        detail: "16 个手写 MIR 程序，转译、编译、运行、比对。",
    },
    Entry {
        name: "verify.py",
        kind: Kind::Suite,
        run: Some("python verify.py"),
        detail: "9 个程序过五道门，含 Miri。",
    },
    Entry {
        name: "matrix/run.py",
        kind: Kind::Suite,
        run: Some("cd matrix && python run.py"),
        detail: "38 个特性用例，每个一个程序。",
    },
    Entry {
        name: "mahjong",
        kind: Kind::Demo,
        run: Some("cd ../TestDemos/mahjong && python build.py"),
        detail: "日麻向听检测器，整个程序都是 Rattle。",
    },
    Entry {
        name: "rattlec",
        kind: Kind::Tool,
        run: Some("cd rattlec && cargo build --offline"),
        detail: "一条命令从 Rattle 源码编译到原生 exe。",
    },
    Entry {
        name: "temp/",
        kind: Kind::Directory,
        run: None,
        detail: "所有构建产物集中在此，源码树里不留。",
    },
];

struct App {
    selected: usize,
    /// The last command and its tail of output.
    last: Option<(String, String)>,
    /// The tiles in the hand, as indices 0..33.
    tiles: Vec<usize>,
    /// What the last hand said.
    verdict: Option<String>,
}

impl Default for App {
    fn default() -> Self {
        Self {
            selected: 0,
            last: None,
            tiles: Vec::new(),
            verdict: None,
        }
    }
}

impl App {
    fn new(selected: usize, tiles: Vec<usize>) -> Self {
        let mut this = Self::default();
        this.selected = selected;
        this.tiles = tiles;
        if !this.tiles.is_empty() {
            this.verdict = Some(shanten(&this.tiles));
        }
        this
    }

    /// The mahjong panel: a tile picker, the hand, and what it is worth.
    fn mahjong_panel(&mut self, ui: &mut egui::Ui) {
        ui.heading("日麻向听");
        ui.separator();
        ui.label("点一张牌加入手牌；再点一次从手牌去掉。");
        ui.add_space(8.0);

        // the picker: thirteen kinds, grouped by suit
        for (suit, label, base) in [("m", "万", 0usize), ("p", "筒", 9), ("s", "条", 18), ("z", "字", 27)] {
            ui.horizontal(|ui| {
                ui.label(RichText::new(label).strong());
                for n in 1..=9usize {
                    let index = base + n - 1;
                    if suit == "z" && n > 7 {
                        continue;
                    }
                    let name = tile_name(index);
                    let count = self.tiles.iter().filter(|&&t| t == index).count();
                    let text = if count > 0 { format!("{name}×{count}") } else { name };
                    if ui.button(text).clicked() {
                        if let Some(at) = self.tiles.iter().position(|&t| t == index) {
                            self.tiles.remove(at);
                        } else {
                            self.tiles.push(index);
                        }
                        self.verdict = None;
                    }
                }
            });
        }

        ui.add_space(12.0);
        ui.horizontal(|ui| {
            ui.label(format!("手牌 {} 张", self.tiles.len()));
            if ui.button("清空").clicked() {
                self.tiles.clear();
                self.verdict = None;
            }
            if ui.button("求向听").clicked() {
                self.verdict = Some(shanten(&self.tiles));
            }
        });

        ui.add_space(12.0);
        if let Some(text) = &self.verdict {
            ui.label(RichText::new(text.clone()).size(18.0));
        } else {
            ui.label("点「求向听」。");
        }
    }

    fn run(&mut self, command: &str) {
        // The scripts live in rust-backend/; the rest are run from the root.
        let output = if command.starts_with("python ") || command.starts_with("cd matrix") {
            std::process::Command::new("sh")
                .arg("-c")
                .arg(format!("cd rust-backend && {command} 2>&1"))
                .output()
        } else {
            std::process::Command::new("sh")
                .arg("-c")
                .arg(format!("{command} 2>&1"))
                .output()
        };
        let text = match output {
            Ok(out) => {
                let mut text = String::from_utf8_lossy(&out.stdout).into_owned();
                text.push_str(&String::from_utf8_lossy(&out.stderr));
                text
            }
            Err(e) => format!("cannot run {command}: {e}"),
        };
        let tail: String = text.lines().rev().take(8).collect::<Vec<_>>().join("\n");
        self.last = Some((command.to_string(), tail.lines().rev().collect::<Vec<_>>().join("\n")));
    }
}

impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        egui::SidePanel::left("tree")
            .default_width(220.0)
            .show(ctx, |ui| {
                ui.heading("Rattle-Svpts");
                ui.small("上游 3237c149，叠上本地改动");
                ui.separator();
                for (i, entry) in ENTRIES.iter().enumerate() {
                    let label = match entry.kind {
                        Kind::Suite => RichText::new(entry.name).color(Color32::from_rgb(90, 140, 220)),
                        Kind::Demo => RichText::new(entry.name).color(Color32::from_rgb(120, 190, 120)),
                        Kind::Tool => RichText::new(entry.name).color(Color32::from_rgb(210, 170, 80)),
                        _ => RichText::new(entry.name),
                    };
                    if ui.selectable_label(self.selected == i, label).clicked() {
                        self.selected = i;
                    }
                }
                ui.separator();
                ui.small("工作副本：本地工作区");
            });

        egui::CentralPanel::default().show(ctx, |ui| {
            if ENTRIES[self.selected].kind == Kind::Demo && ENTRIES[self.selected].name == "mahjong" {
                self.mahjong_panel(ui);
                return;
            }
            let entry = &ENTRIES[self.selected];
            ui.heading(entry.name);
            ui.separator();
            ui.label(entry.detail);
            ui.add_space(8.0);
            if let Some(command) = entry.run {
                if ui.button(format!("运行 {command}")).clicked() {
                    self.run(command);
                }
            }
            ui.add_space(16.0);
            if let Some((command, tail)) = &self.last {
                ui.label(RichText::new("最近一次运行").strong());
                ui.monospace(command.as_str());
                ui.separator();
                ui.monospace(tail.as_str());
            } else {
                ui.label("还没有运行过。");
            }
        });
    }
}

/// The name of one of the 34 tile kinds.
fn tile_name(index: usize) -> String {
    if index < 27 {
        let suit = ["m", "p", "s"][index / 9];
        format!("{}{}", index % 9 + 1, suit)
    } else {
        format!("{}z", index - 26)
    }
}

/// Shanten by the set form, independent of the Rattle detector.
///
/// Tries every tile as the pair (or none), then backtracks the sets; what is
/// left counts as waits. The best split wins.
fn shanten(tiles: &[usize]) -> String {
    let mut counts = [0u8; 34];
    for &t in tiles {
        counts[t] += 1;
    }
    fn best_split(c: &mut [u8; 34], sets: u8, waits: u8, best: &mut (u8, u8)) {
        let mut i = 0;
        while i < 34 && c[i] == 0 {
            i += 1;
        }
        if i == 34 {
            let score = (sets, waits);
            if score.0 > best.0 || (score.0 == best.0 && score.1 < best.1) {
                *best = score;
            }
            return;
        }
        // a triplet
        if c[i] >= 3 {
            c[i] -= 3;
            best_split(c, sets + 1, waits, best);
            c[i] += 3;
        }
        // a run
        if i < 27 && i % 9 <= 6 && c[i + 1] >= 1 && c[i + 2] >= 1 {
            c[i] -= 1;
            c[i + 1] -= 1;
            c[i + 2] -= 1;
            best_split(c, sets + 1, waits, best);
            c[i] += 1;
            c[i + 1] += 1;
            c[i + 2] += 1;
        }
        // leave this tile as a wait
        c[i] -= 1;
        best_split(c, sets, waits + 1, best);
        c[i] += 1;
    }

    let mut best_value = 9i32;
    for pair in -1i32..34 {
        let mut c = counts;
        let mut have_pair = 0;
        if pair >= 0 && c[pair as usize] >= 2 {
            c[pair as usize] -= 2;
            have_pair = 1;
        }
        let mut best = (0u8, 0u8);
        best_split(&mut c, 0, 0, &mut best);
        let (sets, waits) = best;
        // each floating tile is a wait, but only up to the sets still missing
        let useful_waits = (waits as i32).min((4 - sets) as i32);
        let value = 8 - 2 * sets as i32 - useful_waits - have_pair;
        best_value = best_value.min(value);
    }
    if best_value < 0 {
        "和牌".to_string()
    } else if best_value == 0 {
        "听牌".to_string()
    } else {
        format!("向听 {}", best_value)
    }
}

/// "1m1m1m2m3m4m5m6m7m8m9m9m9m" into tile indices.
fn parse_hand(text: &str) -> Vec<usize> {
    let b = text.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i + 1 < b.len() {
        if !(b'1'..=b'9').contains(&b[i]) {
            i += 1;
            continue;
        }
        let base = match b[i + 1] {
            b'm' => 0usize,
            b'p' => 9,
            b's' => 18,
            b'z' => 27,
            _ => {
                i += 2;
                continue;
            }
        };
        out.push(base + (b[i] - b'0') as usize - 1);
        i += 2;
    }
    out
}

fn main() -> eframe::Result<()> {
    // A `--hand` argument fills the tiles instead of clicking them: the window
    // is meant to be used, but a check should not need a mouse.
    let args: Vec<String> = env::args().skip(1).collect();
    // `--hand` fills the tiles, `--select` picks a tree entry: a check should
    // not need a mouse.
    let mut start = 0usize;
    let mut tiles_start: Vec<usize> = Vec::new();
    if let Some(at) = args.iter().position(|a| a == "--select") {
        if let Some(name) = args.get(at + 1) {
            start = ENTRIES
                .iter()
                .position(|e| e.name == name)
                .unwrap_or(start);
        }
    }
    let has_select = args.iter().any(|a| a == "--select");
    if let Some(at) = args.iter().position(|a| a == "--hand") {
        let text = args.get(at + 1).cloned().unwrap_or_default();
        if !has_select {
            println!("{}", shanten(&parse_hand(&text)));
            return Ok(());
        }
        tiles_start = parse_hand(&text);
    }
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([820.0, 560.0])
            .with_title("Guienv"),
        ..Default::default()
    };
    eframe::run_native(
        "Guienv",
        options,
        Box::new(|_cc| Ok(Box::new(App::new(start, tiles_start)))),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hand(text: &str) -> Vec<usize> {
        let b = text.as_bytes();
        let mut out = Vec::new();
        let mut i = 0;
        while i + 1 < b.len() {
            let base = match b[i + 1] {
                b'm' => 0usize,
                b'p' => 9,
                b's' => 18,
                b'z' => 27,
                _ => {
                    i += 2;
                    continue;
                }
            };
            out.push(base + (b[i] - b'0') as usize - 1);
            i += 2;
        }
        out
    }

    #[test]
    fn ready_hand() {
        assert_eq!(shanten(&hand("1m1m1m2m3m4m5m6m7m8m9m9m9m")), "听牌");
    }

    #[test]
    fn won_hand() {
        assert_eq!(shanten(&hand("1m1m1m2m3m4m5m6m7m8m9m9m9m1p1p")), "和牌");
    }

    #[test]
    fn seven_pairs() {
        assert_eq!(shanten(&hand("1m1m2m2m3m3m4m4m5m5m6m6m7m7m")), "和牌");
    }

    #[test]
    fn one_away() {
        // three sets, a pair and a floating tile: one tile from ready
        assert_eq!(shanten(&hand("1m1m1m2m3m4m5m6m7m8m9m9m9s")), "听牌");
    }

    #[test]
    fn far_away() {
        // six pairs and a floating tile: one pair from seven pairs
        assert_eq!(shanten(&hand("1m1m2m2m3m3m4m4m5m5m6m6m7m")), "听牌");
    }
}
