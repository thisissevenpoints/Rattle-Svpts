//! rattlec: compile a Rattle source file to a native binary.
//!
//! The pipeline is the one `real.py` has used: the program goes through the
//! AnTT reference front end (which also runs the name, placement, impl,
//! operand, exhaustiveness, constant, layout and box checks), its MIR is
//! printed as Rust by `src/Rust.antt`, and `rustc` produces the binary.
//!
//!   rattlec input.rt -o out.exe
//!
//! The generated intermediate files live beside the output, in `build/`.

use std::ffi::OsStr;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};

/// The project that hands the program to the front end, with `__SOURCE__`
/// where the program goes.
const TEMPLATE: &str = include_str!("../template.antt");

/// The C entry points a system call names differ per platform, and `libc` does
/// not carry the Windows CRT's `_write`. The emitted code calls one name, and
/// this shim gives it to them over the standard library.
const SHIM: &str = r#"
// Descriptors 0, 1 and 2 are stdin, stdout and stderr. Anything above them is a
// file the program opened, kept here. A program that is going to write a file
// needs them: the compiler writes the Rust it emits and then hands it to rustc.
static mut FILES: Vec<Option<std::fs::File>> = Vec::new();

unsafe fn rattle_open_file(name: __REF_STR__, create: u32) -> u32 {
    while FILES.len() < 3 { FILES.push(None); }
    let text = std::str::from_utf8(run_bytes(name)).unwrap_or("");
    let opened = if create == 1 {
        std::fs::File::create(text)
    } else {
        std::fs::File::open(text)
    };
    match opened {
        Ok(f) => { FILES.push(Some(f)); (FILES.len() - 1) as u32 }
        Err(_) => 0,
    }
}

unsafe fn rattle_close_file(fd: u32) {
    let i = fd as usize;
    if i < FILES.len() { FILES[i] = None; }
}

// When this is set, descriptor 1 goes here instead of the terminal. A program
// that is going to hand a file to rustc writes it the same way it would print,
// which is what lets the compiler emit without a separate code path.
static mut REDIRECT: Option<std::fs::File> = None;

// Where argument n begins. Argument 0 is the program's own name.
unsafe fn arg_at(n: usize) -> *const u8 {
    let v = rattle_args();
    let mut i = 0usize;
    let mut k = 0usize;
    while i < n {
        while *v.add(k) != 0 { k += 1; }
        k += 1;
        i += 1;
    }
    v.add(k)
}

unsafe fn rattle_redirect_arg(n: usize) -> u32 {
    let p = arg_at(n);
    let mut len = 0usize;
    while *p.add(len) != 0 { len += 1; }
    let text = std::str::from_utf8(std::slice::from_raw_parts(p, len)).unwrap_or("");
    match std::fs::File::create(text) {
        Ok(f) => { REDIRECT = Some(f); 1 }
        Err(_) => 0,
    }
}

unsafe fn rattle_run_arg(n: usize) {
    let p = arg_at(n);
    let mut len = 0usize;
    while *p.add(len) != 0 { len += 1; }
    let text = std::str::from_utf8(std::slice::from_raw_parts(p, len)).unwrap_or("");
    let out = std::process::Command::new("sh")
        .current_dir(repo_root())
        .args(["-c", text])
        .output();
    RUN_LINES.clear();
    match out {
        Ok(o) => {
            let mut s = String::from_utf8_lossy(&o.stdout).into_owned();
            s.push_str(&String::from_utf8_lossy(&o.stderr));
            for line in s.lines() {
                RUN_LINES.push(Box::leak(line.to_string().into_boxed_str()));
            }
        }
        Err(e) => RUN_LINES.push(Box::leak(format!("cannot run {text}: {e}").into_boxed_str())),
    }
    if RUN_LINES.is_empty() {
        RUN_LINES.push(Box::leak(String::new().into_boxed_str()));
    }
}

unsafe fn rattle_redirect_stdout(name: __REF_STR__) -> u32 {
    let text = std::str::from_utf8(run_bytes(name)).unwrap_or("");
    match std::fs::File::create(text) {
        Ok(f) => { REDIRECT = Some(f); 1 }
        Err(_) => 0,
    }
}

unsafe fn write(fd: u32, buf: *const u8, len: usize) -> isize {
    let bytes = std::slice::from_raw_parts(buf, len);
    if fd == 1 {
        if let Some(f) = &mut REDIRECT {
            return match f.write_all(bytes) { Ok(()) => len as isize, Err(_) => -1 };
        }
    }
    if fd >= 3 {
        let i = fd as usize;
        if i < FILES.len() {
            if let Some(f) = &mut FILES[i] {
                return match f.write_all(bytes) { Ok(()) => len as isize, Err(_) => -1 };
            }
        }
        return -1;
    }
    let result = match fd {
        1 => std::io::Write::write_all(&mut std::io::stdout(), bytes),
        2 => std::io::Write::write_all(&mut std::io::stderr(), bytes),
        _ => return -1,
    };
    match result { Ok(()) => len as isize, Err(_) => -1 }
}

// Writes a whole string to a descriptor. A Rattle program cannot walk a &str,
// so a program that wants to write a literal has to hand it over whole.
unsafe fn rattle_write_str(fd: u32, s: __REF_STR__) {
    let b = run_bytes(s);
    write(fd, b.as_ptr(), b.len());
}
unsafe fn read(fd: u32, buf: *mut u8, len: usize) -> isize {
    if fd != 0 { return -1; }
    let bytes = std::slice::from_raw_parts_mut(buf, len);
    match std::io::Read::read(&mut std::io::stdin(), bytes) {
        Ok(n) => n as isize,
        Err(_) => -1,
    }
}
// A whole file, read into memory. A program that is going to compile a file has
// to be able to read one: a compiler's own source is far too long to pass as a
// command-line argument, and Windows caps an argument list at 32767 characters.
static mut LOADED: Option<Vec<u8>> = None;

unsafe fn rattle_load_arg(n: usize) -> usize {
    let p = arg_at(n);
    let mut len = 0usize;
    while *p.add(len) != 0 { len += 1; }
    let name = std::str::from_utf8(std::slice::from_raw_parts(p, len)).unwrap_or("");
    match std::fs::read(name) {
        Ok(bytes) => { let size = bytes.len(); LOADED = Some(bytes); size }
        Err(_) => { LOADED = None; 0 }
    }
}

unsafe fn rattle_loaded_len() -> usize {
    match &LOADED { Some(b) => b.len(), None => 0 }
}

unsafe fn rattle_loaded_byte(i: usize) -> u8 {
    match &LOADED { Some(b) => if i < b.len() { b[i] } else { 0 }, None => 0 }
}

// Read a module of the file named by argument 1 and append it to the loaded
// bytes, so that loaded_byte sees it and every token offset stays relative to
// one buffer. at and len are the module's name inside those bytes.
//
// Rattle's mod steps; names a sibling file, steps.rt (or steps/mod.rt), and the
// directory is the one the program was loaded from -- the argument, not the
// working directory this compiler happens to be in.
//
// Appending rather than keeping a second buffer is what makes a module cheap: no
// second set of offsets, and no change to how a byte is found. A newline goes in
// front so the two files cannot join into one token.
//
// Returns 1 when a file was added and 0 when it was not found.
unsafe fn rattle_loaded_module(at: u32, len: u32) -> u32 {
    let (name, main) = {
        let bytes = match &LOADED { Some(b) => b, None => return 0 };
        let from = at as usize;
        let to = from + len as usize;
        if to > bytes.len() { return 0; }
        let name = match std::str::from_utf8(&bytes[from..to]) { Ok(s) => s.to_string(), Err(_) => return 0 };
        let p = arg_at(1);
        let mut plen = 0usize;
        while *p.add(plen) != 0 { plen += 1; }
        let main = match std::str::from_utf8(std::slice::from_raw_parts(p, plen)) {
            Ok(s) => s.to_string(),
            Err(_) => return 0,
        };
        (name, main)
    };
    // The last separator, written as byte values so this file stays ASCII: 0x2f is
    // a slash and 0x5c is a backslash.
    let mut cut = 0usize;
    for (at, c) in main.bytes().enumerate() {
        if c == 0x2f || c == 0x5c { cut = at + 1; }
    }
    let dir = &main[..cut];
    let beside = format!("{dir}{name}.rt");
    let nested = format!("{dir}{name}/mod.rt");
    for path in [beside, nested] {
        if let Ok(found) = std::fs::read(&path) {
            if let Some(b) = &mut LOADED {
                b.push(0x0a);
                b.extend_from_slice(&found);
            }
            return 1;
        }
    }
    0
}

unsafe fn rattle_args() -> *mut u8 {
    // Grown to whatever the arguments are, like `rattle_arg_byte` below. It used
    // to be a fixed 4096 bytes, silently cut short past that.
    static ARGS: std::sync::OnceLock<Vec<u8>> = std::sync::OnceLock::new();
    let v = ARGS.get_or_init(|| {
        let mut b = Vec::new();
        for a in std::env::args() {
            b.extend_from_slice(a.as_bytes());
            b.push(0);
        }
        b
    });
    v.as_ptr() as *mut u8
}
unsafe fn rattle_arg_byte(i: usize) -> u8 {
    static ARGS: std::sync::OnceLock<Vec<u8>> = std::sync::OnceLock::new();
    let v = ARGS.get_or_init(|| {
        let mut b = Vec::new();
        for a in std::env::args() {
            b.extend_from_slice(a.as_bytes());
            b.push(0);
        }
        b
    });
    if i < v.len() { v[i] } else { 0 }
}
unsafe fn rattle_count(tile: usize) -> u8 {
    static COUNTS: std::sync::OnceLock<[u8; 34]> = std::sync::OnceLock::new();
    let c = COUNTS.get_or_init(|| {
        let mut c = [0u8; 34];
        let args: Vec<String> = std::env::args().collect();
        let text = args.get(1).map(|s| s.as_str()).unwrap_or("");
        let b = text.as_bytes();
        let mut i = 0usize;
        while i + 1 < b.len() {
            if (b'1'..=b'9').contains(&b[i]) {
                let base = match b[i + 1] {
                    b'm' => 0usize,
                    b'p' => 9,
                    b's' => 18,
                    b'z' => 27,
                    _ => { i += 2; continue; }
                };
                c[base + (b[i] - b'0') as usize - 1] += 1;
            }
            i += 2;
        }
        let mut j = 2usize;
        while j + 1 < args.len() {
            if args[j] == "--kan" {
                let t = parse_one(&args[j + 1]);
                if t < 34 && c[t] >= 3 { c[t] -= 3; }
            }
            j += 1;
        }
        c
    });
    if tile < 34 { c[tile] } else { 0 }
}
fn parse_one(text: &str) -> usize {
    let b = text.as_bytes();
    let mut i = 0usize;
    while i + 1 < b.len() {
        if (b'1'..=b'9').contains(&b[i]) {
            let base = match b[i + 1] {
                b'm' => 0usize,
                b'p' => 9,
                b's' => 18,
                b'z' => 27,
                _ => { i += 2; continue; }
            };
            return base + (b[i] - b'0') as usize - 1;
        }
        i += 2;
    }
    34
}
unsafe fn rattle_kongs() -> u8 {
    let mut n = 0u8;
    for a in std::env::args() { if a == "--kan" { n += 1; } }
    n
}
// The window's control stream: `ui_push` appends one byte, and `ui_take`
// hands the shell what the program has built so far.
static mut UI: Vec<u8> = Vec::new();
unsafe fn ui_push(byte: u8) {
    UI.push(byte);
}
// What the last text box submitted. A program cannot hold a string, so it asks
// for length and then for byte `i`, the same way it reads a loaded file.
pub static mut INPUT: String = String::new();
unsafe fn rattle_input_len() -> usize {
    INPUT.len()
}
unsafe fn rattle_input_byte(i: usize) -> u8 {
    let b = INPUT.as_bytes();
    if i < b.len() { b[i] } else { 0 }
}
pub fn ui_clear() { unsafe { UI.clear() } }
pub fn ui_take() -> Vec<u8> { unsafe { UI.clone() } }
// A text, NUL-terminated in the static the program points at: the length goes
// first, then the bytes, so the shell can read either.
// The bytes of a string. `__RUN_TEXT__` is the body that reads one, filled in
// by whoever emits this file: the front end's `&str` is a pointer with a NUL
// after it, while the self-hosting compiler's is `&'static str` with a length.
unsafe fn run_bytes(s: __REF_STR__) -> &'static [u8] {
    __RUN_TEXT__
}

unsafe fn ui_text(s: __REF_STR__) {
    let b = run_bytes(s);
    UI.extend_from_slice(&(b.len() as u32).to_le_bytes());
    UI.extend_from_slice(b);
}

// Running a command, so a program can be a front end for the suites rather than
// only a window onto them. The output is kept as lines: a Rattle program cannot
// build a string, so it asks for line `i` and hands the answer to `ui::text`.
static mut RUN_LINES: Vec<&'static str> = Vec::new();

// Where a command is run from. The workbench is built into temp/guienv/ and may
// be started from anywhere, so the repository root is found by walking up from
// the executable until a marker appears, rather than trusting the caller's cwd.
fn repo_root() -> std::path::PathBuf {
    let mut at = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|p| p.to_path_buf()))
        .unwrap_or_else(|| std::path::PathBuf::from("."));
    loop {
        if at.join("CHANGELOG.md").exists() || at.join(".git").exists() {
            return at;
        }
        if !at.pop() {
            return std::path::PathBuf::from(".");
        }
    }
}

unsafe fn rattle_run(cmd: __REF_STR__) {
    let text = std::str::from_utf8(run_bytes(cmd)).unwrap_or("");
    let out = std::process::Command::new("sh")
        .current_dir(repo_root())
        .args(["-c", text])
        .output();
    let text = match out {
        Ok(o) => {
            let mut s = String::from_utf8_lossy(&o.stdout).into_owned();
            s.push_str(&String::from_utf8_lossy(&o.stderr));
            s
        }
        Err(e) => format!("cannot run {text}: {e}"),
    };
    RUN_LINES.clear();
    for line in text.lines() {
        RUN_LINES.push(Box::leak(line.to_string().into_boxed_str()));
    }
    if RUN_LINES.is_empty() {
        RUN_LINES.push(Box::leak(String::new().into_boxed_str()));
    }
}

unsafe fn rattle_run_lines() -> usize {
    RUN_LINES.len()
}

// Pushes one line into the control stream as a text control. A Rattle program
// cannot hold a string, so it asks for line  and the shell draws it -- the
// program never has to build one.
unsafe fn rattle_run_push(i: usize) {
    if let Some(line) = RUN_LINES.get(i) {
        let bytes = line.as_bytes();
        ui_push(0u8);
        UI.extend_from_slice(&(bytes.len() as u32).to_le_bytes());
        UI.extend_from_slice(bytes);
    }
}

// The controls a program draws, one per call, as the `ui` crate writes them:
// a kind byte and then the arguments, each a u32 little-endian. A program that
// uses `ui::heading` is mapped onto these by the self-hosting compiler, so the
// same bytes reach the window whether the program was compiled here or by
// `rattlec`.
fn ctl_word(n: u32) { for b in n.to_le_bytes() { unsafe { ui_push(b); } } }
fn ctl_str(s: &str) {
    // The length goes first, as `sys::ui_text` writes it, or the shell reads
    // the rest of the stream as part of this one string.
    ctl_word(s.len() as u32);
    for b in s.as_bytes() { unsafe { ui_push(*b); } }
}
fn ctl_text(s: &str) { unsafe { ui_push(0u8); } ctl_str(s); }
fn ctl_heading(s: &str) { unsafe { ui_push(3u8); } ctl_str(s); }
fn ctl_button(s: &str, id: u32) { unsafe { ui_push(1u8); } ctl_str(s); ctl_word(id); }
fn ctl_value(n: u32) { unsafe { ui_push(2u8); } ctl_word(n); }
fn ctl_checkbox(s: &str, id: u32, on: u32) { unsafe { ui_push(4u8); } ctl_str(s); ctl_word(id); ctl_word(on); }
fn ctl_slider(s: &str, id: u32, now: u32, top: u32) { unsafe { ui_push(5u8); } ctl_str(s); ctl_word(id); ctl_word(now); ctl_word(top); }
fn ctl_tile(s: &str, id: u32, count: u32) { unsafe { ui_push(6u8); } ctl_str(s); ctl_word(id); ctl_word(count); }
fn ctl_grid(columns: u32) { unsafe { ui_push(7u8); } ctl_word(columns); }
fn ctl_cell(s: &str, id: u32, shade: u32) { unsafe { ui_push(8u8); } ctl_str(s); ctl_word(id); ctl_word(shade); }
// A rule, so a long window can be read in sections instead of one run.
fn ctl_separator() { unsafe { ui_push(9u8); } }
// How far along, and out of what. Both are words, so a program that shows
// "23 of 38" keeps the denominator where it can change.
fn ctl_progress(now: u32, top: u32) { unsafe { ui_push(10u8); } ctl_word(now); ctl_word(top); }
// Everything after this, to the matching `ctl_scroll_end`, is drawn in a
// vertical scroll area. One level only: the shell splits the stream at the
// two markers rather than nesting, and a program that wants two areas emits
// them in sequence.
fn ctl_scroll() { unsafe { ui_push(11u8); } }
fn ctl_scroll_end() { unsafe { ui_push(12u8); } }
// Clickable text with no button chrome, for a list where a row of buttons
// would be too loud.
fn ctl_link(s: &str, id: u32) { unsafe { ui_push(13u8); } ctl_str(s); ctl_word(id); }
// Vertical space, in points. A program cannot ask for "a little room" any
// other way: the panel's own spacing is fixed.
fn ctl_spacer(h: u32) { unsafe { ui_push(14u8); } ctl_word(h); }
// A row that reads as selected or not. The workbench used to put a `"* "` in
// front of the chosen entry, which needed two buttons and a branch.
fn ctl_selectable(s: &str, id: u32, on: u32) { unsafe { ui_push(15u8); } ctl_str(s); ctl_word(id); ctl_word(on); }
// A number box. It reports through `on_value`, the same channel as a slider, so
// a program that wants a typed number does not need a second callback.
fn ctl_input(s: &str, id: u32, v: u32) { unsafe { ui_push(16u8); } ctl_str(s); ctl_word(id); ctl_word(v); }
fn ctl_text_input(s: &str, id: u32) { unsafe { ui_push(17u8); } ctl_str(s); ctl_word(id); }
fn ctl_select(s: &str, id: u32, current: u32, style: u32) { unsafe { ui_push(18u8); } ctl_str(s); ctl_word(id); ctl_word(current); ctl_word(style); }
fn ctl_select_end() { unsafe { ui_push(19u8); } }
fn ctl_heading2(s: &str) { unsafe { ui_push(20u8); } ctl_str(s); }
fn ctl_heading3(s: &str) { unsafe { ui_push(21u8); } ctl_str(s); }
fn ctl_table(n: u32) { unsafe { ui_push(22u8); } ctl_word(n); }
fn ctl_row() { unsafe { ui_push(23u8); } }
fn ctl_tcell(s: &str) { unsafe { ui_push(24u8); } ctl_str(s); }
fn ctl_table_end() { unsafe { ui_push(25u8); } }
fn ctl_tree(s: &str, id: u32, depth: u32, open: u32) { unsafe { ui_push(26u8); } ctl_str(s); ctl_word(id); ctl_word(depth); ctl_word(open); }
fn ctl_canvas(w: u32, h: u32) { unsafe { ui_push(27u8); } ctl_word(w); ctl_word(h); }
fn ctl_fill(x: u32, y: u32, w: u32, h: u32, rgb: u32) { unsafe { ui_push(28u8); } ctl_word(x); ctl_word(y); ctl_word(w); ctl_word(h); ctl_word(rgb); }
fn ctl_line(x0: u32, y0: u32, x1: u32, y1: u32, rgb: u32) { unsafe { ui_push(29u8); } ctl_word(x0); ctl_word(y0); ctl_word(x1); ctl_word(y1); ctl_word(rgb); }
fn ctl_mark(x: u32, y: u32, s: &str, rgb: u32) { unsafe { ui_push(30u8); } ctl_word(x); ctl_word(y); ctl_str(s); ctl_word(rgb); }
fn ctl_canvas_end() { unsafe { ui_push(31u8); } }
fn ctl_tcol(w: u32) { unsafe { ui_push(32u8); } ctl_word(w); }
fn ctl_file_pick(s: &str, id: u32) { unsafe { ui_push(33u8); } ctl_str(s); ctl_word(id); }
fn ctl_hbox() { unsafe { ui_push(34u8); } }
fn ctl_end() { unsafe { ui_push(35u8); } }
// Style is a set of bits: 1 bold, 2 italic, 4 underlined. Colour 0 leaves it to the theme.
fn ctl_rich(s: &str, style: u32, rgb: u32) { unsafe { ui_push(36u8); } ctl_str(s); ctl_word(style); ctl_word(rgb); }
fn ctl_spacing(x: u32, y: u32) { unsafe { ui_push(37u8); } ctl_word(x); ctl_word(y); }
fn ctl_theme(bg: u32, accent: u32) { unsafe { ui_push(38u8); } ctl_word(bg); ctl_word(accent); }

// A file picker. `GetOpenFileNameW` wants an OPENFILENAMEW, whose fields are in
// an order that matters; getting one wrong yields a dialog that does not open,
// with no error. The size goes in first, because that is how the API knows
// which version of the struct it was handed.
#[cfg(windows)]
mod picker {
    #[repr(C)]
    pub struct OpenFileNameW {
        pub l_struct_size: u32,
        pub hwnd_owner: usize,
        pub h_instance: usize,
        pub lpstr_filter: *const u16,
        pub lpstr_custom_filter: *mut u16,
        pub n_max_cust_filter: u32,
        pub n_filter_index: u32,
        pub lpstr_file: *mut u16,
        pub n_max_file: u32,
        pub lpstr_file_title: *mut u16,
        pub n_max_file_title: u32,
        pub lpstr_initial_dir: *const u16,
        pub lpstr_title: *const u16,
        pub flags: u32,
        pub n_file_offset: u16,
        pub n_file_extension: u16,
        pub lpstr_def_ext: *const u16,
        pub l_cust_data: isize,
        pub lpfn_hook: usize,
        pub lp_template_name: *const u16,
        pub pv_reserved: *mut u8,
        pub dw_reserved: u32,
        pub flags_ex: u32,
    }
    extern "system" {
        pub fn GetOpenFileNameW(ofn: *mut OpenFileNameW) -> i32;
    }
}

#[cfg(windows)]
pub unsafe fn pick_file() -> Option<String> {
    use picker::{GetOpenFileNameW, OpenFileNameW};
    let filter: Vec<u16> = "所有文件\0*.*\0\0".encode_utf16().collect();
    let title: Vec<u16> = "选择一个文件\0".encode_utf16().collect();
    let mut buf = [0u16; 1024];
    let mut ofn = OpenFileNameW {
        l_struct_size: std::mem::size_of::<OpenFileNameW>() as u32,
        hwnd_owner: 0,
        h_instance: 0,
        lpstr_filter: filter.as_ptr(),
        lpstr_custom_filter: std::ptr::null_mut(),
        n_max_cust_filter: 0,
        n_filter_index: 1,
        lpstr_file: buf.as_mut_ptr(),
        n_max_file: buf.len() as u32,
        lpstr_file_title: std::ptr::null_mut(),
        n_max_file_title: 0,
        lpstr_initial_dir: std::ptr::null(),
        lpstr_title: title.as_ptr(),
        flags: 0x1808,
        n_file_offset: 0,
        n_file_extension: 0,
        lpstr_def_ext: std::ptr::null(),
        l_cust_data: 0,
        lpfn_hook: 0,
        lp_template_name: std::ptr::null(),
        pv_reserved: std::ptr::null_mut(),
        dw_reserved: 0,
        flags_ex: 0,
    };
    if GetOpenFileNameW(&mut ofn) == 0 {
        return None;
    }
    let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
    Some(String::from_utf16_lossy(&buf[..end]))
}

#[cfg(not(windows))]
pub unsafe fn pick_file() -> Option<String> {
    None
}
"#;

fn main() -> ExitCode {
    let args: Vec<String> = env::args().skip(1).collect();
    if args.is_empty() || args.iter().any(|a| a == "-h" || a == "--help") {
        eprintln!("usage: rattlec <input.rt> [-o <output.exe>] [--gui]");
        return ExitCode::from(2);
    }
    let gui = args.iter().any(|a| a == "--gui");
    let names = args.iter().any(|a| a == "--names");
    let input = match args.iter().find(|a| !a.starts_with('-')) {
        Some(name) => PathBuf::from(name),
        None => {
            eprintln!("usage: rattlec <input.rt> [-o <output.exe>] [--gui]");
            return ExitCode::from(2);
        }
    };
    let output = args
        .iter()
        .position(|a| a == "-o")
        .and_then(|i| args.get(i + 1))
        .map(PathBuf::from)
        .unwrap_or_else(|| input.with_extension("exe"));
    if names {
        match emit_names(&input) {
            Ok(text) => println!("{text}"),
            Err(message) => eprintln!("rattlec: {message}"),
        }
        return ExitCode::SUCCESS;
    }

    // `--gui` builds a native window for the program instead of an exe that
    // prints and exits: the program's own main decides what the window shows.
    if gui {
        let dir = match window(&input) {
            Ok(dir) => dir,
            Err(message) => {
                eprintln!("rattlec: {message}");
                return ExitCode::FAILURE;
            }
        };
        let built = std::process::Command::new("cargo")
            .args(["build", "--release", "--offline"])
            .current_dir(&dir)
            .output();
        let built = match built {
            Ok(done) => done,
            Err(e) => {
                eprintln!("rattlec: cannot run cargo: {e}");
                return ExitCode::FAILURE;
            }
        };
        // A failed build leaves the previous `rattle-window.exe` where it was,
        // and spawning that opens a window from an older program: the window
        // then shows whatever was built last, and nothing says so. The status
        // has to be checked, and cargo's own words shown with it.
        if !built.status.success() {
            eprintln!("rattlec: the window did not build:");
            eprint!("{}", String::from_utf8_lossy(&built.stderr));
            return ExitCode::FAILURE;
        }
        let exe = PathBuf::from(dir)
            .join("target")
            .join("release")
            .join("rattle-window.exe");
        if let Err(e) = std::process::Command::new(exe).spawn() {
            eprintln!("rattlec: cannot open the window: {e}");
            return ExitCode::FAILURE;
        }
        return ExitCode::SUCCESS;
    }

    match compile(&input, &output) {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            eprintln!("rattlec: {message}");
            ExitCode::FAILURE
        }
    }
}
fn compile(input: &Path, output: &Path) -> Result<(), String> {
    let rust = emit(input)?;
    let root = repo_root();
    let build = root.join("temp").join("rattlec");
    fs::create_dir_all(&build).map_err(|e| format!("cannot create {}: {e}", build.display()))?;
    let build = fs::canonicalize(&build).unwrap_or(build);
    let rs = build.join("program.rs");
    fs::write(&rs, &rust).map_err(|e| format!("cannot write {}: {e}", rs.display()))?;
    let output = if output.is_absolute() {
        output.to_path_buf()
    } else {
        fs::canonicalize(".")
            .unwrap_or_else(|_| PathBuf::from("."))
            .join(output)
    };
    let rustc = rustc_path();
    run(
        &rustc,
        &["--edition", "2021", rs.to_str().unwrap(), "-o", output.to_str().unwrap()],
        Path::new("."),
        &[],
    )?;
    Ok(())
}

/// The pipeline up to Rust: the front end, then the printer.
fn emit(input: &Path) -> Result<String, String> {
    let source = fs::read_to_string(input)
        .map_err(|e| format!("cannot read {}: {e}", input.display()))?;
    let root = repo_root();
    let build = root.join("temp").join("rattlec");
    fs::create_dir_all(&build).map_err(|e| format!("cannot create {}: {e}", build.display()))?;
    let build = fs::canonicalize(&build).unwrap_or(build);

    // 1. the project the front end compiles; antt wants it under the library's
    // src/, which is where a crate's own modules live.
    let src = build.join("src");
    fs::create_dir_all(&src).map_err(|e| format!("cannot create {}: {e}", src.display()))?;
    let project = fs::canonicalize(&src)
        .unwrap_or(src.clone())
        .join("Real.antt");
    write_if_changed(&project, &render(&source))
        .map_err(|e| format!("cannot write {}: {e}", project.display()))?;
    copy_project(&build, &root)?;

    // 2. the front end
    let antt = root.join("temp").join("antt").join("debug").join("antt.exe");
    // `antt nf`'s limits; see `nf_jobs`.
    let jobs = nf_jobs();
    let memory = nf_memory();
    if !antt.exists() {
        return Err(format!("{} is missing; build AnTT first", antt.display()));
    }
    // No separate `antt check`: `nf` checks the file itself, and running both
    // means elaborating the whole project twice in one go. Measured on
    // compiler.rt: check then nf needs 4 GiB per task; nf alone succeeds at 4.

    // 3. the Rust
    let emitted = run(
        &antt,
        // `--whole` prints all of it. Without it a program over 1 MiB is cut
        // short and the front end says so, which reads as a refusal.
        &["nf", "-j", &jobs, "--whole", "--step-limit", "400000000", "--memory-limit", &memory, REAL, "all_rust"],
        &build,
        &[],
    )?;
    let rust = unquote(&emitted)?;
    // the front end answers "refused" through the same channel as the Rust
    if rust.trim() == "refused" {
        let why = run(
            &antt,
            &["nf", "-j", &jobs, "--step-limit", "400000000", "--memory-limit", &memory, REAL, "refusal"],
            &build,
            &[],
        )?;
        return Err(format!("the front end refused the program: {why}"));
    }
    let main_id: u64 = run(
        &antt,
        &["nf", "-j", &jobs, "--step-limit", "400000000", "--memory-limit", &memory, REAL, "main_id"],
        &build,
        &[],
    )?
    .trim()
    .trim_matches('"')
    .parse()
    .map_err(|e| format!("cannot read main_id: {e}"))?;

    // The walks that print the program stop at `function_ceiling`, because
    // nothing in `Program` says how many functions there are. A program whose
    // main is past it would be printed with functions missing, which compiles
    // into something that fails to link rather than something that says so.
    // This is the same number as `function_ceiling` in template.antt.
    const FUNCTION_CEILING: u64 = 256;
    if main_id >= FUNCTION_CEILING {
        return Err(format!(
            "the program has {main_id} functions, past the {} this template can              print; raise `function_ceiling` in template.antt (it is also a              recursion bound, so raising it costs stack)",
            FUNCTION_CEILING
        ));
    }

    // `&str` is a one-field wrapper around a pointer; its type id has to be
    // found by shape, because the front end hands back a Program, not the
    // item table the name lives in.
    let ref_str: u64 = run(
        &antt,
        &["nf", "-j", &jobs, "--step-limit", "400000000", "--memory-limit", &memory, REAL, "ref_str_id"],
        &build,
        &[],
    )?
    .trim()
    .trim_matches('"')
    .parse()
    .map_err(|e| format!("cannot read ref_str_id: {e}"))?;
    let shim_text = SHIM
        .replace("__REF_STR__", &format!("T{ref_str:020}"))
        .replace(
            "__RUN_TEXT__",
            "{ let p = s.f0000 as *const u8; let mut n = 0usize; while *p.add(n) != 0 { n += 1; } \
             &*std::slice::from_raw_parts(p, n) }",
        );

    let shim = if rust.contains("write(") || rust.contains("rattle_args(") || rust.contains("ui_push(")
        || rust.contains("rattle_run(") {
        format!("{shim_text}\n")
    } else {
        String::new()
    };
    // The shell around the program: it calls the program's own main, so the
    // exit code is its answer.
    Ok(format!(
        "use std::mem::MaybeUninit;\nuse std::io::Write as _;\n{}{}\nfn main() {{ std::process::exit(f{:020}() as i32); }}\n",
        shim, rust, main_id
    ))
}

/// A window for a Rattle program.
///
/// The Rattle side names its controls. `view` builds the window's controls as
/// a byte stream — see the `ui` crate — and `on_click` updates the state, so
/// the whole description of what the window shows is Rattle. Without a `view`
/// we fall back to the older `label`/`on_run` pair.
pub fn window(input: &Path) -> Result<String, String> {
    let root = repo_root();
    let build = root.join("temp").join("rattle-window");
    let src = build.join("src");
    fs::create_dir_all(&src).map_err(|e| format!("cannot create {}: {e}", src.display()))?;

    // the transpiler emits the program; its own main is what the window runs
    let program = emit(input)?;
    let id = main_id_of(input)?;
    fs::write(src.join("program.rs"), program)
        .map_err(|e| format!("cannot write program.rs: {e}"))?;

    // `antt nf` prints the Text with quotes and escaped newlines; the shell
    // wants the bare lines.
    let names = emit_names(input)?;
    let names = names.trim().trim_matches('"').replace("\\n", "\n");
    let view_id = find_function(&names, "view");
    let click_id = find_function(&names, "on_click");
    let key_id = find_function(&names, "on_key");
    let label_id = find_function(&names, "label");
    let on_run_id = find_function(&names, "on_run");

    let view = view_id.unwrap_or(0);
    let click = match (view_id, click_id) {
        (Some(_), Some(at)) => format!("self.state = unsafe {{ program::f{:020}(self.state, id) }}; self.built = false;", at),
        _ => "let _ = id;".to_string(),
    };
    // A slider carries a number, so it gets its own callback when the program
    // has one; otherwise it falls back to the button's. `draw` is a free
    // function, so the value it read comes back through `moved` and the state
    // is changed by the caller: `self` does not exist inside `draw`.
    let value = find_function(&names, "on_value");
    let move_id = find_function(&names, "on_move");
    let drag_id = find_function(&names, "on_drag");
    let slide = match (view_id, value) {
        (Some(_), Some(_)) => "*moved = Some((id, v as u32));".to_string(),
        _ => "let _ = (id, v);".to_string(),
    };
    let slide_apply = match (view_id, value) {
        (Some(_), Some(at)) => format!(
            "self.state = unsafe {{ program::f{:020}(self.state, id, v) }}; self.built = false;",
            at
        ),
        _ => "let _ = (id, v);".to_string(),
    };
    // The older pair, `label` and `on_run`, is generated only when there is no
    // `view`. That code sits in a branch such a program never runs, but rustc
    // compiles all of it just the same, and a `label` that takes an argument,
    // or a `decode` that does not exist, is an error there as much as anywhere.
    let label = match (view_id, label_id) {
        (None, Some(at)) => {
            format!("                ui.label(unsafe {{ decode(program::f{at:020}()) }});")
        }
        _ => String::new(),
    };
    let run = match view_id {
        // A program with a view is driven by its control stream; a button that
        // called `on_run` would be a second, half-built interface.
        Some(_) => String::new(),
        None => {
            let at = on_run_id.unwrap_or(id);
            let body = format!("self.value = unsafe {{ program::f{at:020}() as i32 }};");
            format!("                if ui.button(\"run\").clicked() {{ {body} }}")
        }
    };

    // A program that can set up its own starting position says so with a
    // `start()` of no arguments. Without one the window starts from zeros,
    // which for a board game is an empty board — it compiles, it opens, and
    // there is nothing on it to click.
    let start_id = find_function(&names, "start");
    let init = match start_id {
        Some(at) => format!("unsafe {{ program::f{at:020}() }}"),
        None => "[0; __WORDS__]".to_string(),
    };

    // The window's title is the program's name. `rattlec games.rt --gui` opens
    // a window called `games`, which is worth more than a fixed "Rattle" when
    // several are open at once.
    let title = input
        .file_stem()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_else(|| "Rattle".to_string())
        .replace('\\', "\\\\")
        .replace('"', "\\\"");

    // `on_move` and `on_drag` take a place rather than an id, so they are generated
    // separately. Both are absent unless the program names them.
    let on_move = move_id.is_some();
    let moved_apply = match (view_id, move_id) {
        (Some(_), Some(at)) => format!(
            "        if let Some((x, y)) = pointed {{
            self.state = unsafe {{ program::f{at:020}(self.state, x, y) }}; self.built = false;
        }}"
        ),
        _ => String::new(),
    };
    let drag_apply = match (view_id, drag_id) {
        (Some(_), Some(at)) => format!(
            "        if let Some((x, y)) = dragged {{
            self.state = unsafe {{ program::f{at:020}(self.state, x, y) }}; self.built = false;
        }}"
        ),
        _ => String::new(),
    };

    // Keys are optional like the other callbacks: without `on_key` the shell does
    // not even look at the event queue, so a program that never reads them pays
    // nothing.
    let on_key = key_id.is_some();
    let keyed = match (view_id, key_id) {
        (Some(_), Some(at)) => format!(
            "        if let Some(k) = keyed {{
            self.state = unsafe {{ program::f{at:020}(self.state, k) }}; self.built = false;
        }}"
        ),
        _ => String::new(),
    };

    let shell = SHELL
        .replace("__VIEW__", &format!("{view:020}"))
        .replace("__CLICK__", &click)
        .replace("__SLIDE__", &slide)
        .replace("__SLIDE_APPLY__", &slide_apply)
        .replace("__LABEL__", &label)
        .replace("__RUN__", &run)
        .replace("__INIT__", &init)
        .replace("if on_key {", &format!("if {} {{", on_key))
        .replace("if on_move {", &format!("if {} {{", on_move))
        .replace("__MOVED_APPLY__", &moved_apply)
        .replace("__DRAG_APPLY__", &drag_apply)
        .replace("__KEYED__", &keyed)
        .replace("__TITLE__", &title)
        .replace("__WORDS__", "64");

    fs::write(src.join("main.rs"), shell).map_err(|e| format!("cannot write main.rs: {e}"))?;
    fs::write(
        build.join("Cargo.toml"),
        "[package]\nname = \"rattle-window\"\nversion = \"0.1.0\"\nedition = \"2021\"\n\n[dependencies]\neframe = \"0.29\"\negui = \"0.29\"\n",
    )
    .map_err(|e| format!("cannot write Cargo.toml: {e}"))?;
    Ok(build.to_string_lossy().into_owned())
}

const SHELL: &str = r##"use std::mem::MaybeUninit;
mod program;

/// A word of up to four characters, big-endian and NUL-padded, as `label`
/// returns it. Only the older window path, the one without a `view`, uses this.
#[allow(dead_code)]
fn decode(word: u32) -> String {
    let bytes = word.to_be_bytes();
    let end = bytes.iter().position(|&b| b == 0).unwrap_or(4);
    String::from_utf8_lossy(&bytes[..end]).into_owned()
}

/// The number a key is reported as, and what `on_key` receives.
///
/// Printable keys are their ASCII, so a program can compare against `b'q' as u32`.
/// The rest start at 0x100 in the order listed here; anything this build has no
/// name for is not reported at all.
#[allow(dead_code)]
fn key_code(k: egui::Key) -> Option<u32> {
    use egui::Key::*;
    Some(match k {
        A => b'a' as u32,
        B => b'b' as u32,
        C => b'c' as u32,
        D => b'd' as u32,
        E => b'e' as u32,
        F => b'f' as u32,
        G => b'g' as u32,
        H => b'h' as u32,
        I => b'i' as u32,
        J => b'j' as u32,
        K => b'k' as u32,
        L => b'l' as u32,
        M => b'm' as u32,
        N => b'n' as u32,
        O => b'o' as u32,
        P => b'p' as u32,
        Q => b'q' as u32,
        R => b'r' as u32,
        S => b's' as u32,
        T => b't' as u32,
        U => b'u' as u32,
        V => b'v' as u32,
        W => b'w' as u32,
        X => b'x' as u32,
        Y => b'y' as u32,
        Z => b'z' as u32,
        Num0 => b'0' as u32,
        Num1 => b'1' as u32,
        Num2 => b'2' as u32,
        Num3 => b'3' as u32,
        Num4 => b'4' as u32,
        Num5 => b'5' as u32,
        Num6 => b'6' as u32,
        Num7 => b'7' as u32,
        Num8 => b'8' as u32,
        Num9 => b'9' as u32,
        Space => b' ' as u32,
        Enter => 0x100,
        Escape => 0x101,
        Tab => 0x102,
        Backspace => 0x103,
        ArrowLeft => 0x104,
        ArrowRight => 0x105,
        ArrowUp => 0x106,
        ArrowDown => 0x107,
        Delete => 0x108,
        Home => 0x109,
        End => 0x10a,
        PageUp => 0x10b,
        PageDown => 0x10c,
        _ => return None,
    })
}

#[derive(Clone)]
enum Control {
    Text(String),
    Heading(String),
    Value(u32),
    Button(String, u32),
    Check(String, u32, bool),
    Slider(String, u32, u32, u32),
    Tile(String, u32, u32),
    /// A grid begins: `0` is the number of columns. Every `Cell` after it, until
    /// anything else, is a cell in it. A board has no other way to be drawn:
    /// `horizontal_wrapped` wraps by width, which is not eight.
    Grid(u32),
    /// One cell of the current grid: its label, its id, and a shade for the
    /// background (`0` is the board's light square).
    Cell(String, u32, u32),
    /// A horizontal rule. No arguments.
    Separator,
    /// A progress bar: how far along, and out of what.
    Progress(u32, u32),
    /// A scroll area begins (`true`) or ends (`false`). Everything between is
    /// drawn in a vertical scroll area, so a long output does not stretch the
    /// window: the workbench used to keep only the last 14 lines because of
    /// this.
    Scroll(bool),
    /// Clickable text with no button chrome.
    Link(String, u32),
    /// Vertical space, in points.
    Space(u32),
    /// A row that reads as selected or not, for a list.
    Selectable(String, u32, bool),
    /// A number box: its label, its id, and the value it shows. Changing it
    /// reports through the same channel as a slider (`on_value`).
    Input(String, u32, u32),
    /// A text box: its label and id. Enter submits it through `on_click`, and
    /// the program reads what was typed with `sys::input_len`/`input_byte`.
    TextInput(String, u32),
    /// A group of choices: its title, its id, the current one, and how to draw
    /// it (`0` a drop-down, `1` a menu button, `2` tabs). The `Selectable`s
    /// that follow, up to `SelectEnd`, are its entries.
    Select(String, u32, u32, u32),
    SelectEnd,
    /// The same heading, smaller.
    Heading2(String),
    Heading3(String),
    /// A table begins: how many columns. `Row` starts a line and `CellText`
    /// fills it, until `TableEnd`.
    Table(u32),
    Row,
    CellText(String),
    TableEnd,
    /// One line of a tree: its label, id, how deep it sits, and whether it is
    /// open. The shell only draws the indent and the arrow; opening is state.
    Tree(String, u32, u32, u32),
    /// A canvas begins: its logical width and height.
    Canvas(u32, u32),
    /// One filled rectangle, in canvas coordinates.
    Fill(u32, u32, u32, u32, u32),
    /// One line, in canvas coordinates.
    Stroke(u32, u32, u32, u32, u32),
    /// Text at a point.
    Mark(u32, u32, String, u32),
    CanvasEnd,
    /// One table column's width, declared between `Table` and its first `Row`.
    TCol(u32),
    /// A button that opens a file picker; the chosen path goes where a text
    /// box's contents go.
    FilePick(String, u32),
    /// A horizontal container begins (`HBox`) or ends (`End`). Nesting is real:
    /// the shell keeps a stack of them, so a column can hold a row of groups.
    HBox,
    End,
    /// Text with emphasis and a colour. `style` is a set of bits: 1 bold,
    /// 2 italic, 4 underlined. `rgb` of 0 means the theme's own colour.
    Rich(String, u32, u32),
    /// The spacing between controls from here on, in points. One pair for the
    /// whole panel: a tighter list and a roomier page are both this.
    Spacing(u32, u32),
    /// The panel colour and the accent, from here on. Zero leaves that one
    /// alone, so a program can change only the background.
    Theme(u32, u32),
}

fn word(bytes: &[u8], at: &mut usize) -> u32 {
    let mut b = [0u8; 4];
    for i in 0..4 {
        b[i] = if *at < bytes.len() { bytes[*at] } else { 0 };
        *at += 1;
    }
    u32::from_le_bytes(b)
}

fn text(bytes: &[u8], at: &mut usize) -> String {
    let n = word(bytes, at) as usize;
    let end = (*at + n).min(bytes.len());
    let s = String::from_utf8_lossy(&bytes[*at..end]).into_owned();
    *at = end;
    s
}

fn parse(bytes: &[u8]) -> Vec<Control> {
    let mut out = Vec::new();
    let mut at = 0usize;
    while at < bytes.len() {
        let kind = bytes[at];
        at += 1;
        match kind {
            0 => out.push(Control::Text(text(bytes, &mut at))),
            3 => out.push(Control::Heading(text(bytes, &mut at))),
            2 => out.push(Control::Value(word(bytes, &mut at))),
            1 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                out.push(Control::Button(t, i));
            }
            4 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                let on = word(bytes, &mut at);
                out.push(Control::Check(t, i, on != 0));
            }
            5 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                let now = word(bytes, &mut at);
                let top = word(bytes, &mut at);
                out.push(Control::Slider(t, i, now, top));
            }
            6 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                let n = word(bytes, &mut at);
                out.push(Control::Tile(t, i, n));
            }
            7 => out.push(Control::Grid(word(bytes, &mut at))),
            8 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                let s = word(bytes, &mut at);
                out.push(Control::Cell(t, i, s));
            }
            9 => out.push(Control::Separator),
            10 => {
                let now = word(bytes, &mut at);
                let top = word(bytes, &mut at);
                out.push(Control::Progress(now, top));
            }
            11 => out.push(Control::Scroll(true)),
            12 => out.push(Control::Scroll(false)),
            13 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                out.push(Control::Link(t, i));
            }
            14 => out.push(Control::Space(word(bytes, &mut at))),
            15 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                let on = word(bytes, &mut at);
                out.push(Control::Selectable(t, i, on != 0));
            }
            16 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                let v = word(bytes, &mut at);
                out.push(Control::Input(t, i, v));
            }
            17 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                out.push(Control::TextInput(t, i));
            }
            18 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                let c = word(bytes, &mut at);
                let s = word(bytes, &mut at);
                out.push(Control::Select(t, i, c, s));
            }
            19 => out.push(Control::SelectEnd),
            20 => out.push(Control::Heading2(text(bytes, &mut at))),
            21 => out.push(Control::Heading3(text(bytes, &mut at))),
            22 => out.push(Control::Table(word(bytes, &mut at))),
            23 => out.push(Control::Row),
            24 => out.push(Control::CellText(text(bytes, &mut at))),
            25 => out.push(Control::TableEnd),
            26 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                let d = word(bytes, &mut at);
                let o = word(bytes, &mut at);
                out.push(Control::Tree(t, i, d, o));
            }
            27 => {
                let w = word(bytes, &mut at);
                let h = word(bytes, &mut at);
                out.push(Control::Canvas(w, h));
            }
            28 => {
                let x = word(bytes, &mut at);
                let y = word(bytes, &mut at);
                let w = word(bytes, &mut at);
                let h = word(bytes, &mut at);
                let c = word(bytes, &mut at);
                out.push(Control::Fill(x, y, w, h, c));
            }
            29 => {
                let x0 = word(bytes, &mut at);
                let y0 = word(bytes, &mut at);
                let x1 = word(bytes, &mut at);
                let y1 = word(bytes, &mut at);
                let c = word(bytes, &mut at);
                out.push(Control::Stroke(x0, y0, x1, y1, c));
            }
            30 => {
                let x = word(bytes, &mut at);
                let y = word(bytes, &mut at);
                let t = text(bytes, &mut at);
                let c = word(bytes, &mut at);
                out.push(Control::Mark(x, y, t, c));
            }
            31 => out.push(Control::CanvasEnd),
            32 => out.push(Control::TCol(word(bytes, &mut at))),
            33 => {
                let t = text(bytes, &mut at);
                let i = word(bytes, &mut at);
                out.push(Control::FilePick(t, i));
            }
            34 => out.push(Control::HBox),
            35 => out.push(Control::End),
            36 => {
                let t = text(bytes, &mut at);
                let s = word(bytes, &mut at);
                let c = word(bytes, &mut at);
                out.push(Control::Rich(t, s, c));
            }
            37 => {
                let x = word(bytes, &mut at);
                let y = word(bytes, &mut at);
                out.push(Control::Spacing(x, y));
            }
            38 => {
                let b = word(bytes, &mut at);
                let a = word(bytes, &mut at);
                out.push(Control::Theme(b, a));
            }
            _ => break,
        }
    }
    out
}

// A font collection starts with `ttcf`, and the shaper here reads one font at
// a time, so a collection is skipped rather than handed over to be rejected
// later and silently fall back to the built-ins.
fn is_single_font(bytes: &[u8]) -> bool {
    bytes.len() > 4 && &bytes[0..4] != b"ttcf"
}

// egui's built-in fonts carry no CJK glyphs, so a label in Chinese or Japanese
// would come out as boxes. The first single system font that exists is added to
// the proportional family, where it is tried before the built-ins.
fn add_cjk_font(ctx: &egui::Context) {
    let candidates = [
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/NotoSansSC-VF.ttf",
        "C:/Windows/Fonts/msyh.ttc",
    ];
    for path in candidates {
        if let Ok(bytes) = std::fs::read(path) {
            if !is_single_font(&bytes) {
                eprintln!("cjk font: {} is a collection, skipped", path);
                continue;
            }
            let mut fonts = egui::FontDefinitions::default();
            fonts
                .font_data
                .insert("cjk".to_owned(), egui::FontData::from_owned(bytes));
            if let Some(family) = fonts.families.get_mut(&egui::FontFamily::Proportional) {
                family.insert(0, "cjk".to_owned());
            }
            if let Some(family) = fonts.families.get_mut(&egui::FontFamily::Monospace) {
                family.insert(0, "cjk".to_owned());
            }
            ctx.set_fonts(fonts);
            eprintln!("cjk font: {}", path);
            return;
        }
    }
    eprintln!("cjk font: none of the candidates could be read");
}

struct Shell {
    state: [u32; __WORDS__],
    controls: Vec<Control>,
    built: bool,
    fonts: bool,
    value: i32,
    /// Where the pointer was last reported, so `on_move` fires only on a change.
    last_point: Option<(u32, u32)>,
}

impl eframe::App for Shell {
    fn update(&mut self, ctx: &egui::Context, _f: &mut eframe::Frame) {
        if !self.fonts {
            self.fonts = true;
            // The dark theme, so the window looks like what `render.py` draws.
            ctx.set_visuals(egui::Visuals::dark());
            add_cjk_font(ctx);
        }
        // The first key pressed this frame that has a number, when the program wants
        // keys. One per frame: a program that wants two asks for them in two frames.
        let mut keyed: Option<u32> = None;
        if on_key {
            ctx.input(|i| {
                for e in &i.events {
                    if let egui::Event::Key { key: k, pressed: true, .. } = e {
                        if let Some(code) = key_code(*k) {
                            keyed = Some(code);
                            break;
                        }
                    }
                }
            });
        }
        // Where the pointer is, when it moved and the program wants to know. The
        // place is in panel coordinates; the program decides what it means.
        let mut pointed: Option<(u32, u32)> = None;
        if on_move {
            if let Some(at) = ctx.pointer_hover_pos() {
                let now = (at.x.max(0.0) as u32, at.y.max(0.0) as u32);
                if self.last_point != Some(now) {
                    self.last_point = Some(now);
                    pointed = Some(now);
                }
            }
        }
        if __VIEW__ == 0 {
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("Rattle window");
__LABEL__
__RUN__
                ui.label(format!("{}", self.value));
            });
            return;
        }
        if !self.built {
            program::ui_clear();
            unsafe { program::f__VIEW__(self.state) };
            self.controls = parse(&program::ui_take());
            // Set RATTLE_WINDOW_LOG=1 to print what the program pushed. The
            // window's pixels cannot be captured with GDI (a flip-model
            // swapchain, so both CopyFromScreen and PrintWindow return the
            // desktop behind it), and this is how the shell's own side gets
            // checked: the counts have to agree with `wrap.tally`, which walks
            // the same bytes in Python.
            if std::env::var("RATTLE_WINDOW_LOG").is_ok() {
                let mut kinds = [0usize; 39];
                for c in &self.controls {
                    let k = match c {
                        Control::Text(..) => 0usize,
                        Control::Button(..) => 1,
                        Control::Value(..) => 2,
                        Control::Heading(..) => 3,
                        Control::Check(..) => 4,
                        Control::Slider(..) => 5,
                        Control::Tile(..) => 6,
                        Control::Grid(..) => 7,
                        Control::Cell(..) => 8,
                        Control::Separator => 9,
                        Control::Progress(..) => 10,
                        Control::Scroll(true) => 11,
                        Control::Scroll(false) => 12,
                        Control::Link(..) => 13,
                        Control::Space(..) => 14,
                        Control::Selectable(..) => 15,
                        Control::Input(..) => 16,
                        Control::TextInput(..) => 17,
                        Control::Select(..) => 18,
                        Control::SelectEnd => 19,
                        Control::Heading2(..) => 20,
                        Control::Heading3(..) => 21,
                        Control::Table(..) => 22,
                        Control::Row => 23,
                        Control::CellText(..) => 24,
                        Control::TableEnd => 25,
                        Control::Tree(..) => 26,
                        Control::Canvas(..) => 27,
                        Control::Fill(..) => 28,
                        Control::Stroke(..) => 29,
                        Control::Mark(..) => 30,
                        Control::CanvasEnd => 31,
                        Control::TCol(_) => 32,
                        Control::FilePick(..) => 33,
                        Control::HBox => 34,
                        Control::End => 35,
                        Control::Rich(..) => 36,
                        Control::Spacing(..) => 37,
                        Control::Theme(..) => 38,
                    };
                    kinds[k] += 1;
                }
                eprintln!("window controls: {:?}", kinds);
            }
            self.built = true;
        }
        let controls = self.controls.clone();
        let mut clicked: Option<u32> = None;
        // A slider hands back a number rather than an id, so it travels
        // separately and is applied after the frame.
        let mut moved: Option<(u32, u32)> = None;
        // A drag reports where the pointer is; the same channel shape as `moved`.
        let mut dragged: Option<(u32, u32)> = None;
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("Rattle window");
            // The panel scrolls as a whole: a program that pushes more than
            // fits was simply unreachable below the fold. A `scroll` block
            // inside it still gets its own area, and nests.
            egui::ScrollArea::vertical().show(ui, |ui| {
            // A scroll area runs from `Scroll(true)` to the next
            // `Scroll(false)`. One level only, so splitting the list at the two
            // markers is enough -- there is no nesting to keep track of.
            let begin = controls.iter().position(|c| matches!(c, Control::Scroll(true)));
            match begin {
                Some(a) => {
                    draw(ui, &controls[..a], &mut clicked, &mut moved, &mut dragged);
                    let end = controls[a + 1..]
                        .iter()
                        .position(|c| matches!(c, Control::Scroll(false)))
                        .map(|i| a + 1 + i)
                        .unwrap_or(controls.len());
                    egui::ScrollArea::vertical()
                        .max_height(360.0)
                        .show(ui, |ui| {
                            draw(ui, &controls[a + 1..end], &mut clicked, &mut moved, &mut dragged);
                        });
                    let rest = if end < controls.len() { end + 1 } else { end };
                    draw(ui, &controls[rest..], &mut clicked, &mut moved, &mut dragged);
                }
                None => draw(ui, &controls, &mut clicked, &mut moved, &mut dragged),
            }
            });
        });
        if let Some(id) = clicked {
            __CLICK__
        }
        if let Some((id, v)) = moved {
            __SLIDE_APPLY__
        }
__KEYED__
__MOVED_APPLY__
__DRAG_APPLY__
    }
}

/// One table row: cells at the given widths, or the panel's own flow.
fn row_of(ui: &mut egui::Ui, row: &[Control], widths: &[f32], header: bool) {
    ui.horizontal(|ui| {
        for (i, c) in row.iter().enumerate() {
            if let Control::CellText(t) = c {
                let w = widths.get(i).copied().unwrap_or(110.0);
                ui.allocate_ui_with_layout(
                    egui::vec2(w, 22.0),
                    egui::Layout::left_to_right(egui::Align::Center),
                    |ui| {
                        if header {
                            ui.label(egui::RichText::new(t).strong());
                        } else {
                            ui.label(t);
                        }
                    },
                );
            }
        }
    });
}

/// `0xRRGGBB` as a colour, the way a program writes one.
fn colour(rgb: u32) -> egui::Color32 {
    egui::Color32::from_rgb((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8)
}

/// Draws a run of controls in the panel's own flow.
///
/// A grid and a tile take several controls each, so they are consumed here
/// rather than one at a time. `clicked` collects the id of whatever was
/// pressed, and `moved` the number a slider settled on, so the caller can hand
/// both to the program once the frame is over.
fn draw(
    ui: &mut egui::Ui,
    controls: &[Control],
    clicked: &mut Option<u32>,
    moved: &mut Option<(u32, u32)>,
    dragged: &mut Option<(u32, u32)>,
) {
    draw_from(ui, controls, 0, clicked, moved, dragged);
}

/// Draws `controls` from `at`, and returns where it stopped: just past the `End`
/// that closes the container it was called for, or the end of the slice.
///
/// `HBox` opens a horizontal run and recurses; `End` returns. That is the whole
/// of nesting — one counter, because every container is closed by its own `End`.
fn draw_from(
    ui: &mut egui::Ui,
    controls: &[Control],
    mut at: usize,
    clicked: &mut Option<u32>,
    moved: &mut Option<(u32, u32)>,
    dragged: &mut Option<(u32, u32)>,
) -> usize {
    while at < controls.len() {
        // This container is over; the caller decides what comes next.
        if matches!(controls[at], Control::End) {
            return at + 1;
        }
        if matches!(controls[at], Control::HBox) {
            at += 1;
            ui.horizontal(|ui| {
                at = draw_from(ui, controls, at, clicked, moved, dragged);
            });
            continue;
        }
        // A grid takes every cell that follows it. The cells are
        // consumed here rather than by the loop below, because a grid
        // has to be opened and closed around them.
        if let Control::Grid(columns) = controls[at] {
            at += 1;
            let mut cells: Vec<Control> = Vec::new();
            while at < controls.len() {
                match &controls[at] {
                    Control::Cell(..) => {
                        cells.push(controls[at].clone());
                        at += 1;
                    }
                    _ => break,
                }
            }
            let columns = if columns == 0 { 1 } else { columns as usize };
            egui::Grid::new("board").num_columns(columns).spacing([2.0, 2.0]).show(ui, |ui| {
                for (index, c) in cells.iter().enumerate() {
                    if let Control::Cell(t, id, shade) = c {
                        // 0 is a light square, 1 a dark one, and 2 and 3
                        // mark the selected square and a legal target.
                        let fill = match shade {
                            1 => egui::Color32::from_rgb(118, 150, 86),
                            2 => egui::Color32::from_rgb(205, 210, 105),
                            3 => egui::Color32::from_rgb(170, 200, 240),
                            _ => egui::Color32::from_rgb(238, 238, 210),
                        };
                        if ui
                            .add(
                                egui::Button::new(t.as_str())
                                    .fill(fill)
                                    .min_size(egui::Vec2::new(34.0, 34.0)),
                            )
                            .on_hover_text(format!("cell {id}"))
                            .clicked()
                        {
                            *clicked = Some(*id);
                        }
                    }
                    if (index + 1) % columns == 0 {
                        ui.end_row();
                    }
                }
            });
            continue;
        }
        // Tiles are laid out side by side, wrapping; everything else
        // keeps the panel's own vertical flow.
        // A `select` takes every `selectable` that follows it, up to its
        // `select_end`, the way a grid takes its cells.
        if let Control::Select(title, id, current, style) = &controls[at] {
            at += 1;
            let mut entries: Vec<Control> = Vec::new();
            while at < controls.len() {
                match &controls[at] {
                    Control::Selectable(..) => {
                        entries.push(controls[at].clone());
                        at += 1;
                    }
                    Control::SelectEnd => {
                        at += 1;
                        break;
                    }
                    _ => break,
                }
            }
            draw_select(ui, title, *id, *current, *style, &entries, clicked);
            continue;
        }
        if let Control::Table(columns) = &controls[at] {
            let columns = *columns;
            at += 1;
            let mut rows: Vec<Vec<Control>> = Vec::new();
            let mut line: Vec<Control> = Vec::new();
            while at < controls.len() {
                match &controls[at] {
                    Control::Row => {
                        if !line.is_empty() {
                            rows.push(std::mem::take(&mut line));
                        }
                        at += 1;
                    }
                    Control::CellText(..) => {
                        line.push(controls[at].clone());
                        at += 1;
                    }
                    Control::TableEnd => {
                        at += 1;
                        break;
                    }
                    _ => break,
                }
            }
            if !line.is_empty() {
                rows.push(line);
            }
            let columns = if columns == 0 { 1 } else { columns as usize };
            // The first row is the header: it is the one a program writes first.
            egui::Grid::new(("table", at))
                .num_columns(columns)
                .show(ui, |ui| {
                    for (ri, row) in rows.iter().enumerate() {
                        for c in row {
                            if let Control::CellText(t) = c {
                                if ri == 0 {
                                    ui.label(egui::RichText::new(t).strong());
                                } else {
                                    ui.label(t);
                                }
                            }
                        }
                        ui.end_row();
                    }
                });
            continue;
        }
        if let Control::Canvas(w, h) = &controls[at] {
            let (w, h) = (*w, *h);
            at += 1;
            let mut ops: Vec<Control> = Vec::new();
            while at < controls.len() {
                match &controls[at] {
                    Control::Fill(..) | Control::Stroke(..) | Control::Mark(..) => {
                        ops.push(controls[at].clone());
                        at += 1;
                    }
                    Control::CanvasEnd => {
                        at += 1;
                        break;
                    }
                    _ => break,
                }
            }
            // Logical coordinates are scaled to whatever the panel gives us, so
            // a program can draw in a space it chose.
            let size = egui::vec2(w.max(1) as f32, h.max(1) as f32);
            let (rect, response) = ui.allocate_exact_size(size, egui::Sense::click_and_drag());
            // A drag reports the pointer's place in the panel; the program turns it
            // into canvas coordinates itself, since only it knows the scale.
            if response.dragged() {
                if let Some(at) = response.interact_pointer_pos() {
                    *dragged = Some((at.x as u32, at.y as u32));
                }
            }
            let painter = ui.painter_at(rect);
            let sx = rect.width() / w.max(1) as f32;
            let sy = rect.height() / h.max(1) as f32;
            for op in ops {
                match op {
                    Control::Fill(x, y, fw, fh, rgb) => {
                        let r = egui::Rect::from_min_size(
                            rect.min + egui::vec2(x as f32 * sx, y as f32 * sy),
                            egui::vec2(fw as f32 * sx, fh as f32 * sy),
                        );
                        painter.rect_filled(r, 0.0, colour(rgb));
                    }
                    Control::Stroke(x0, y0, x1, y1, rgb) => {
                        painter.line_segment(
                            [
                                rect.min + egui::vec2(x0 as f32 * sx, y0 as f32 * sy),
                                rect.min + egui::vec2(x1 as f32 * sx, y1 as f32 * sy),
                            ],
                            egui::Stroke::new(1.0, colour(rgb)),
                        );
                    }
                    Control::Mark(x, y, t, rgb) => {
                        painter.text(
                            rect.min + egui::vec2(x as f32 * sx + 2.0, y as f32 * sy + 2.0),
                            egui::Align2::LEFT_TOP,
                            t,
                            egui::FontId::proportional(13.0),
                            colour(rgb),
                        );
                    }
                    _ => {}
                }
            }
            continue;
        }
        if let Control::Table(columns) = &controls[at] {
            let columns = *columns;
            at += 1;
            // Widths come first, then the rows.
            let mut widths: Vec<u32> = Vec::new();
            while at < controls.len() {
                if let Control::TCol(w) = &controls[at] {
                    widths.push(*w);
                    at += 1;
                } else {
                    break;
                }
            }
            let mut rows: Vec<Vec<Control>> = Vec::new();
            let mut line: Vec<Control> = Vec::new();
            while at < controls.len() {
                match &controls[at] {
                    Control::Row => {
                        if !line.is_empty() {
                            rows.push(std::mem::take(&mut line));
                        }
                        at += 1;
                    }
                    Control::CellText(..) => {
                        line.push(controls[at].clone());
                        at += 1;
                    }
                    Control::TableEnd => {
                        at += 1;
                        break;
                    }
                    _ => break,
                }
            }
            if !line.is_empty() {
                rows.push(line);
            }
            // The header stays put and the body scrolls, which is what a table
            // with more rows than fit is for.
            let widths_f: Vec<f32> = (0..columns.max(1))
                .map(|i| widths.get(i as usize).copied().unwrap_or(110) as f32)
                .collect();
            if let Some((head, body)) = rows.split_first() {
                row_of(ui, head, &widths_f, true);
                egui::ScrollArea::vertical().max_height(360.0).show(ui, |ui| {
                    for row in body {
                        row_of(ui, row, &widths_f, false);
                    }
                });
            } else {
                egui::ScrollArea::vertical().max_height(360.0).show(ui, |ui| {
                    for row in &rows {
                        row_of(ui, row, &widths_f, false);
                    }
                });
            }
            continue;
        }
        if matches!(controls[at], Control::Tile(..)) {
            let mut run: Vec<Control> = Vec::new();
            while at < controls.len() {
                match &controls[at] {
                    Control::Tile(..) => {
                        run.push(controls[at].clone());
                        at += 1;
                    }
                    _ => break,
                }
            }
            ui.horizontal_wrapped(|ui| {
                for c in run {
                    if let Control::Tile(t, id, n) = c {
                        let label =
                            if n == 0 { t.clone() } else { format!("{} x{}", t, n) };
                        if ui
                            .add(egui::Button::new(label).fill(if n == 0 {
                                egui::Color32::TRANSPARENT
                            } else {
                                egui::Color32::from_rgb(90, 140, 220)
                            }))
                            .clicked()
                        {
                            *clicked = Some(id);
                        }
                    }
                }
            });
            continue;
        }
        let c = controls[at].clone();
        at += 1;
        match c {
            Control::Heading(t) => {
                ui.heading(t);
            }
            Control::Heading2(t) => {
                ui.label(egui::RichText::new(t).size(18.0).strong());
            }
            Control::Heading3(t) => {
                ui.label(egui::RichText::new(t).size(15.0).strong());
            }
            Control::Tree(t, id, depth, open) => {
                ui.horizontal(|ui| {
                    ui.add_space(depth as f32 * 14.0);
                    // ASCII: egui's default font has no box-drawing glyphs.
                    ui.label(if open == 0 { ">" } else { "v" });
                    if ui.selectable_label(false, t).clicked() {
                        *clicked = Some(id);
                    }
                });
            }
            Control::Row | Control::CellText(..) | Control::TableEnd => {}
            // collected above, around the rows it wraps
            Control::Table(_) => {}
            // collected above, around the drawing it wraps
            Control::Canvas(..) | Control::Fill(..) | Control::Stroke(..) | Control::Mark(..) => {}
            Control::CanvasEnd => {}
            Control::TCol(_) => {}
            Control::FilePick(t, id) => {
                if ui.button(t).clicked() {
                    if let Some(path) = unsafe { program::pick_file() } {
                        unsafe { program::INPUT = path; }
                        *clicked = Some(id);
                    }
                }
            }
            Control::Text(t) => {
                ui.label(t);
            }
            Control::Value(n) => {
                ui.label(format!("{}", n));
            }
            Control::Button(t, i) => {
                if ui.button(t).clicked() {
                    *clicked = Some(i);
                }
            }
            Control::Check(t, i, on) => {
                let mut flag = on;
                if ui.checkbox(&mut flag, t).changed() {
                    *clicked = Some(i);
                }
            }
            Control::Slider(t, id, now, top) => {
                let mut v = now;
                if ui.add(egui::Slider::new(&mut v, 0..=top).text(t)).changed() {
                    __SLIDE__
                }
            }
            // tiles and grids are handled above, in their own rows
            Control::Tile(..) => {}
            Control::Grid(..) => {}
            Control::Cell(..) => {}
            Control::Separator => {
                ui.separator();
            }
            Control::Progress(now, top) => {
                let fraction = if top == 0 { 0.0 } else { (now as f32) / (top as f32) };
                ui.add(egui::ProgressBar::new(fraction).show_percentage());
            }
            Control::Link(t, i) => {
                let link = egui::Button::new(t).fill(egui::Color32::TRANSPARENT);
                if ui.add(link).clicked() {
                    *clicked = Some(i);
                }
            }
            Control::Space(h) => ui.add_space(h as f32),
            Control::Selectable(t, i, on) => {
                if ui.selectable_label(on, t).clicked() {
                    *clicked = Some(i);
                }
            }
            Control::Input(t, id, v) => {
                let mut val = v;
                let mut changed = false;
                ui.horizontal(|ui| {
                    ui.label(t);
                    changed = ui.add(egui::DragValue::new(&mut val)).changed();
                });
                if changed {
                    *moved = Some((id, val));
                }
            }
            Control::TextInput(t, id) => {
                // The buffer lives in egui's own memory, keyed by the control's
                // id, so it survives between frames without a field on Shell.
                let key = egui::Id::new(id);
                let mut buf = ui.data_mut(|d| d.get_temp::<String>(key)).unwrap_or_default();
                let response = ui.horizontal(|ui| {
                    ui.label(t);
                    ui.add(egui::TextEdit::singleline(&mut buf).desired_width(180.0))
                }).inner;
                let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
                let done = response.lost_focus() && enter;
                ui.data_mut(|d| d.insert_temp(key, buf.clone()));
                if done {
                    unsafe { program::INPUT = buf; }
                    *clicked = Some(id);
                }
            }
            Control::SelectEnd => {}
            // collected above, around the entries it wraps
            Control::Select(..) => {}
            // handled above, around the slice they wrap
            Control::Scroll(..) => {}
            Control::HBox | Control::End => {}
            Control::Theme(bg, accent) => {
                // The panel colour and the accent. A cell's four shades stay as they
                // are: those mean "light square" and "a legal target", and a theme
                // must not repaint them.
                let mut visuals = ui.ctx().style().visuals.clone();
                if bg != 0 {
                    visuals.panel_fill = colour(bg);
                }
                if accent != 0 {
                    visuals.selection.bg_fill = colour(accent);
                    visuals.widgets.hovered.weak_bg_fill = colour(accent);
                }
                ui.ctx().set_visuals(visuals);
            }
            Control::Spacing(x, y) => {
                // From here on, in this panel. egui keeps it until the panel ends,
                // so a program sets it once at the top or again mid-way.
                ui.spacing_mut().item_spacing = egui::vec2(x as f32, y as f32);
            }
            Control::Rich(t, style, rgb) => {
                let mut text = egui::RichText::new(t);
                if style & 1 != 0 {
                    text = text.strong();
                }
                if style & 2 != 0 {
                    text = text.italics();
                }
                if style & 4 != 0 {
                    text = text.underline();
                }
                if rgb != 0 {
                    text = text.color(colour(rgb));
                }
                ui.label(text);
            }
        }
    }
    at
}

/// Draws a `select` group: a drop-down, a menu button, or a row of tabs.
///
/// The entries are the `Selectable`s between `select` and `select_end`; the
/// caller collects them first, the way it collects a grid's cells.
fn draw_select(
    ui: &mut egui::Ui,
    title: &str,
    id: u32,
    current: u32,
    style: u32,
    entries: &[Control],
    clicked: &mut Option<u32>,
) {
    let label_at = |i: usize| -> String {
        match entries.get(i) {
            Some(Control::Selectable(t, _, _)) => t.clone(),
            _ => String::new(),
        }
    };
    match style {
        // A drop-down: the current entry is what shows when it is closed.
        0 => {
            let shown = label_at(current as usize);
            egui::ComboBox::from_id_source(id)
                .selected_text(shown)
                .show_ui(ui, |ui| {
                    for e in entries {
                        if let Control::Selectable(t, eid, on) = e {
                            if ui.selectable_label(*on, t).clicked() {
                                *clicked = Some(*eid);
                            }
                        }
                    }
                });
        }
        // A menu button: the title is the button, the entries are the menu.
        1 => {
            ui.menu_button(title, |ui| {
                for e in entries {
                    if let Control::Selectable(t, eid, _) = e {
                        if ui.button(t).clicked() {
                            *clicked = Some(*eid);
                            ui.close_menu();
                        }
                    }
                }
            });
        }
        // Tabs: a row of labels, the current one highlighted.
        _ => {
            ui.horizontal_wrapped(|ui| {
                for (i, e) in entries.iter().enumerate() {
                    if let Control::Selectable(t, eid, _) = e {
                        let on = i as u32 == current;
                        if ui.selectable_label(on, t).clicked() {
                            *clicked = Some(*eid);
                        }
                    }
                }
            });
        }
    }
}

fn main() -> eframe::Result<()> {
    eframe::run_native(
        "__TITLE__",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([900.0, 720.0])
                .with_min_inner_size([600.0, 400.0]),
            // Remember the size and position between runs, so a window that was
            // resized for a big program does not come back small next time.
            persist_window: true,
            ..Default::default()
        },
        Box::new(|_| {
            Ok(Box::new(Shell {
                state: __INIT__,
                controls: Vec::new(),
                built: false,
                fonts: false,
                value: 0,
                last_point: None,
            }))
        }),
    )
}"##;

fn main_id_of(input: &Path) -> Result<u64, String> {
    let source = fs::read_to_string(input)
        .map_err(|e| format!("cannot read {}: {e}", input.display()))?;
    let root = repo_root();
    let build = root.join("temp").join("rattle-window");
    let src = build.join("src");
    fs::create_dir_all(&src).map_err(|e| format!("cannot create {}: {e}", src.display()))?;
    let project = fs::canonicalize(&src)
        .unwrap_or(src.clone())
        .join("Real.antt");
    write_if_changed(&project, &render(&source))
        .map_err(|e| format!("cannot write {}: {e}", project.display()))?;
    copy_project(&build, &root)?;
    let antt = root.join("temp").join("antt").join("debug").join("antt.exe");
    if !antt.exists() {
        return Err(format!("{} is missing; build AnTT first", antt.display()));
    }
    let out = std::process::Command::new(&antt)
        .args(["nf", "-j", &nf_jobs(), "--step-limit", "400000000", "--memory-limit", &nf_memory()])
        .arg(REAL)
        .arg("main_id")
        .current_dir(&build)
        .output()
        .map_err(|e| format!("cannot run {}: {e}", antt.display()))?;
    if !out.status.success() {
        return Err(format!(
            "the front end refused {}:\n{}",
            input.display(),
            String::from_utf8_lossy(&out.stderr)
        ));
    }
    String::from_utf8_lossy(&out.stdout)
        .trim()
        .trim_matches('"')
        .parse()
        .map_err(|e| format!("cannot read main_id: {e}"))
}

/// The template with the program in place. The program is a text literal in
/// the generated AnTT, so backslashes, quotes and newlines are escaped.
fn render(source: &str) -> String {
    let escaped = source
        .replace('\\', "\\\\")
        .replace('"', "\\\"")
        .replace('\n', "\\n");
    // The template was taken from real.py's source, where a newline in a text
    // literal is written `\\n`; the generated file wants the single `\n`.
    TEMPLATE
        .replace("\\\\n", "\\n")
        .replace("__SOURCE__", &escaped)
}

fn repo_root() -> PathBuf {
    // rattlec lives at <root>/rust-backend/rattlec
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(Path::parent)
        .map(Path::to_path_buf)
        .unwrap_or_else(|| PathBuf::from("."))
}

/// `antt-project.json` names the mount roots, and `Lib.antt` lists the modules
/// the program's project refers to; both are copied next to the program.
/// Writes only when the content differs.
///
/// `antt` trusts its cache of unchanged text (`--no-cache` says so), so rewriting
/// an identical file throws that away and forces a full elaboration. A full
/// elaboration is the path that dies for lack of memory: measured, a cached run
/// peaks at 9.2 GB, while `--no-cache` segfaults at 16 GiB.
fn write_if_changed(path: &Path, text: &str) -> std::io::Result<bool> {
    if let Ok(old) = fs::read_to_string(path) {
        if old == text {
            return Ok(false);
        }
    }
    fs::write(path, text)?;
    Ok(true)
}

fn copy_project(build: &Path, root: &Path) -> Result<(), String> {
    // JSON needs forward slashes; a Windows path's backslashes would be escapes.
    let r = root.to_string_lossy().replace('\\', "/");
    let mounts = format!(
        "{{\n  \"name\": \"RustBackend\",\n  \"mounts\": {{\n    \"RattleLanguage\": \"{r}/Rattle/logic/semantics/language\",\n    \"RattleIeee\": \"{r}/Rattle/logic/semantics/ieee\",\n    \"RattleIntegers\": \"{r}/Rattle/logic/semantics/integers\",\n    \"RattleDenotation\": \"{r}/Rattle/logic/semantics/denotation\",\n    \"RattleReference\": \"{r}/Rattle/reference\",\n    \"std\": \"{r}/AnTT/lib\",\n    \"native\": \"{r}/AnTT/lib/native\",\n    \"RattleTrees\": \"{r}/Rattle/logic/semantics/trees\"\n  }},\n  \"native-extensions\": [\"nat\", \"char\", \"string\"]\n}}\n",
        r = r
    );
    write_if_changed(&build.join("antt-project.json"), &mounts)
        .map_err(|e| format!("cannot write antt-project.json: {e}"))?;

    // the emitter's own modules, which the template refers to by name; antt
    // wants them beside Lib.antt, under src/.
    let src = build.join("src");
    for module in ["Rust.antt", "Compile.antt", "Core.antt", "Example.antt"] {
        let from = root.join("rust-backend").join("src").join(module);
        if from.exists() {
            // Only when the bytes differ, or antt's cache of unchanged text is
            // thrown away and the next nf is a full elaboration.
            let text = fs::read_to_string(&from)
                .map_err(|e| format!("cannot read {}: {e}", from.display()))?;
            write_if_changed(&src.join(module), &text)
                .map_err(|e| format!("cannot copy {}: {e}", from.display()))?;
        }
    }
    write_if_changed(
        &build.join("src").join("Lib.antt"),
        "pub mod Compile\npub mod Core\npub mod Example\npub mod Rust\npub mod Real\n",
    )
    .map(|_| ())
    .map_err(|e| format!("cannot write Lib.antt: {e}"))
}

/// Run a command, returning its stdout as text, or an error carrying stderr.
/// `antt nf`'s `-j` and `--memory-limit`.
///
/// The limit is **per task** and the default thread count is the CPU's, so the
/// defaults (20 cores here, 32 GiB) reserve 640 GiB. That is how this compiler
/// used to die on a 16 GiB machine: antt segfaulted instead of reporting.
/// Measured here: `-j 2 --memory-limit 3GiB` peaks at 9215 MB.
/// Override with `RATTLE_JOBS` / `RATTLE_MEMORY`.
/// `antt`'s FILE argument, relative to the working directory it is given.
///
/// `build` (`temp/rattlec`) is that directory, and a Windows **absolute** path
/// makes `antt nf` segfault: the same arguments with `src/Real.antt` exit 0,
/// with `D:/.../src/Real.antt` exit 139. Nothing about the path's contents
/// differs, so this is a bug in how antt reads it.
const REAL: &str = "src/Real.antt";

fn nf_jobs() -> String {
    std::env::var("RATTLE_JOBS").unwrap_or_else(|_| "1".to_string())
}

fn nf_memory() -> String {
    // The memory is a ceiling on antt's own accounting, not a reservation: a program that
    // needs less never takes more, so the number costs nothing until a program reaches it.
    //
    // It is 16 GiB because that is what this compiler's own source needs now that it
    // also reads a program's modules: at 12 GiB it stops with antt's ResourceLimit. It
    // was 8 GiB, and the number has risen with each round of work on compiler.rt. It is
    // a ceiling and not a reservation, so a program that needs less never takes more.
    // stops with antt's ResourceLimit. The ceiling used to have to be higher
    // than the program needed, because antt-appendvec widened its writable frontier in 64 MB
    // steps and mprotect charged for the whole step: the same compiler.rt needed over 12 GiB
    // on a machine with no page file. That is fixed in antt-platform, and this number comes
    // down with it.
    std::env::var("RATTLE_MEMORY").unwrap_or_else(|_| "16GiB".to_string())
}

fn run(program: &Path, args: &[&str], cwd: &Path, extra: &[&OsStr]) -> Result<String, String> {
    let mut command = Command::new(program);
    command.args(args).current_dir(cwd);
    for e in extra {
        command.arg(e);
    }
    let out = command
        .output()
        .map_err(|e| format!("cannot run {}: {e}", program.display()))?;
    if !out.status.success() {
        // The exit code goes in the message: `antt nf` can fail with an empty
        // stderr, and "failed:" with nothing after it says nothing at all.
        let stderr = String::from_utf8_lossy(&out.stderr);
        let stdout = String::from_utf8_lossy(&out.stdout);
        return Err(format!(
            "{} failed with code {:?} (stdout {} bytes, stderr {} bytes):\n{}\n{}",
            program.display(),
            out.status.code(),
            stdout.len(),
            stderr.len(),
            stderr,
            stdout.chars().take(400).collect::<String>(),
        ));
    }
    Ok(String::from_utf8_lossy(&out.stdout).into_owned())
}

/// The front end answers with one JSON string: the emitted Rust.
fn unquote(text: &str) -> Result<String, String> {
    let line = text
        .lines()
        .rev()
        .find(|l| l.starts_with('"'))
        .ok_or_else(|| format!("no Rust in the front end's answer:\n{text}"))?;
    let inner = line
        .strip_prefix('"')
        .and_then(|s| s.strip_suffix('"'))
        .ok_or_else(|| "the front end's answer is not a quoted string".to_string())?;
    Ok(unescape(inner))
}

fn unescape(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut chars = text.chars();
    while let Some(c) = chars.next() {
        if c != '\\' {
            out.push(c);
            continue;
        }
        match chars.next() {
            Some('n') => out.push('\n'),
            Some('t') => out.push('\t'),
            Some('r') => out.push('\r'),
            Some('"') => out.push('"'),
            Some('\\') => out.push('\\'),
            Some('u') => {
                let hex: String = chars.by_ref().take(4).collect();
                if let Ok(n) = u32::from_str_radix(&hex, 16) {
                    if let Some(c) = char::from_u32(n) {
                        out.push(c);
                    }
                }
            }
            Some(other) => out.push(other),
            None => out.push('\\'),
        }
    }
    out
}

fn rustc_path() -> PathBuf {
    if let Ok(home) = env::var("USERPROFILE") {
        let candidate = PathBuf::from(home)
            .join(".rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe");
        if candidate.exists() {
            return candidate;
        }
    }
    PathBuf::from("rustc")
}

/// The Rust for every function, which carries each function's name.
/// `id=name` for every function, as digits: a name is the decimal codes of its
/// characters, so `view` is `0118010501010119`.
fn find_function(names: &str, wanted: &str) -> Option<u64> {
    // Each character is written as a twenty-digit code, so `label` is
    // `00000000000000000108` for `l`, then `00000000000000000097` for `a`.
    let mut digits = String::new();
    for code in wanted.bytes() {
        digits.push_str(&format!("{code:020}"));
    }
    for line in names.lines() {
        let mut parts = line.splitn(2, '=');
        let at = parts.next()?.trim();
        let name = parts.next().unwrap_or("").trim();
        if name == digits {
            return at.parse().ok();
        }
    }
    None
}

fn emit_names(input: &Path) -> Result<String, String> {
    let source = fs::read_to_string(input)
        .map_err(|e| format!("cannot read {}: {e}", input.display()))?;
    let root = repo_root();
    let build = root.join("temp").join("rattle-window");
    let src = build.join("src");
    fs::create_dir_all(&src).map_err(|e| format!("cannot create {}: {e}", src.display()))?;
    let project = fs::canonicalize(&src)
        .unwrap_or(src.clone())
        .join("Real.antt");
    write_if_changed(&project, &render(&source))
        .map_err(|e| format!("cannot write {}: {e}", project.display()))?;
    copy_project(&build, &root)?;
    let antt = root.join("temp").join("antt").join("debug").join("antt.exe");
    run(&antt, &["check", REAL], &build, &[])?;
    run(
        &antt,
        &[
            "nf",
            "--step-limit",
            "400000000",
            "--memory-limit",
            "32GiB",
            REAL,
            "names_rust",
        ],
        &build,
        &[],
    )
}
