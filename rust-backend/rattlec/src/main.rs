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
unsafe fn write(fd: u32, buf: *const u8, len: usize) -> isize {
    let bytes = std::slice::from_raw_parts(buf, len);
    let result = match fd {
        1 => std::io::Write::write_all(&mut std::io::stdout(), bytes),
        2 => std::io::Write::write_all(&mut std::io::stderr(), bytes),
        _ => return -1,
    };
    match result { Ok(()) => len as isize, Err(_) => -1 }
}
unsafe fn read(fd: u32, buf: *mut u8, len: usize) -> isize {
    if fd != 0 { return -1; }
    let bytes = std::slice::from_raw_parts_mut(buf, len);
    match std::io::Read::read(&mut std::io::stdin(), bytes) {
        Ok(n) => n as isize,
        Err(_) => -1,
    }
}
unsafe fn rattle_args() -> *mut u8 {
    static ARGS: std::sync::OnceLock<Vec<u8>> = std::sync::OnceLock::new();
    let v = ARGS.get_or_init(|| {
        let mut b = vec![0u8; 4096];
        let mut at = 0usize;
        for a in std::env::args() {
            let bytes = a.as_bytes();
            for &byte in bytes {
                if at == 4096 { break; }
                b[at] = byte;
                at += 1;
            }
            if at < 4096 { b[at] = 0; at += 1; }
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
        if let Err(e) = built {
            eprintln!("rattlec: cannot run cargo: {e}");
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
    fs::write(&project, render(&source))
        .map_err(|e| format!("cannot write {}: {e}", project.display()))?;
    copy_project(&build, &root)?;

    // 2. the front end
    let antt = root.join("temp").join("antt").join("debug").join("antt.exe");
    if !antt.exists() {
        return Err(format!("{} is missing; build AnTT first", antt.display()));
    }
    run(&antt, &["check", project.to_str().unwrap()], &build, &[])?;

    // 3. the Rust
    let emitted = run(
        &antt,
        &["nf", "--step-limit", "400000000", "--memory-limit", "32GiB", project.to_str().unwrap(), "all_rust"],
        &build,
        &[],
    )?;
    let rust = unquote(&emitted)?;
    // the front end answers "refused" through the same channel as the Rust
    if rust.trim() == "refused" {
        let why = run(
            &antt,
            &["nf", "--step-limit", "400000000", "--memory-limit", "32GiB", project.to_str().unwrap(), "refusal"],
            &build,
            &[],
        )?;
        return Err(format!("the front end refused the program: {why}"));
    }
    let main_id: u64 = run(
        &antt,
        &["nf", "--step-limit", "400000000", "--memory-limit", "32GiB", project.to_str().unwrap(), "main_id"],
        &build,
        &[],
    )?
    .trim()
    .trim_matches('"')
    .parse()
    .map_err(|e| format!("cannot read main_id: {e}"))?;

    let shim = if rust.contains("write(") || rust.contains("rattle_args(") {
        format!("{}\n", SHIM)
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

/// A window for a Rattle program: the program's main decides what it shows.
///
/// The Rattle side writes an ordinary `fn main() -> u8`; the printer wraps it
/// in egui. The layout lives here, in Rust, because a UI library is a large
/// thing to port and the program's part — what it computes — is what Rattle
/// is for.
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

    // the Rattle side declares the controls by name: `label` is a line of text
    // (a u32 of up to four characters), and `on_run` is the button.
    let names = emit_names(input)?;
    // `antt nf` prints the Text with quotes and escaped newlines; the shell
    // wants the bare lines.
    let names = names
        .trim()
        .trim_matches('"')
        .replace("\\n", "\n");
    let label_id = find_function(&names, "label");
    let on_run_id = find_function(&names, "on_run");
    // The label is optional: without a `label` we show the heading alone.
    let label = match label_id {
        Some(at) => format!("            ui.label(unsafe {{ decode(program::f{:020}()) }});
", at),
        None => String::new(),
    };
    let on_run = on_run_id.unwrap_or(id);

    // concat!, not a format string: the pieces carry their own braces
    let mut pieces: Vec<String> = vec![
        "use std::mem::MaybeUninit;
".into(),
        "mod program;
".into(),
        "fn decode(v: u32) -> String {
".into(),
        "    let b = [(v >> 24) as u8, (v >> 16) as u8, (v >> 8) as u8, v as u8];
".into(),
        "    b.iter().take_while(|&&c| c != 0).map(|&c| c as char).collect()
".into(),
        "}
".into(),
        "struct Shell { value: i32 }
".into(),
        "impl eframe::App for Shell {
".into(),
        "    fn update(&mut self, ctx: &egui::Context, _f: &mut eframe::Frame) {
".into(),
        "        egui::CentralPanel::default().show(ctx, |ui| {
".into(),
        "            ui.heading(\"Rattle window\");
".into(),
    ];
    pieces.push(label);
    pieces.push("
            if ui.button(\"run\").clicked() {
".into());
    pieces.push(format!(
        "                self.value = unsafe {{ program::f{:020}() as i32 }};
",
        on_run
    ));
    pieces.push("            }
".into());
    pieces.push("            ui.label(format!(\"{}\", self.value));
".into());
    pieces.push("        });
".into());
    pieces.push("    }
".into());
    pieces.push("}
".into());
    pieces.push("fn main() -> eframe::Result<()> {
".into());
    pieces.push("    eframe::run_native(\"Rattle\", eframe::NativeOptions::default(),
".into());
    pieces.push("        Box::new(|_| Ok(Box::new(Shell { value: 0 }))))
".into());
    pieces.push("}
".into());
    let shell = pieces.concat();
    fs::write(src.join("main.rs"), shell).map_err(|e| format!("cannot write main.rs: {e}"))?;
    fs::write(
        build.join("Cargo.toml"),
        "[package]\nname = \"rattle-window\"\nversion = \"0.1.0\"\nedition = \"2021\"\n\n[dependencies]\neframe = \"0.29\"\negui = \"0.29\"\n",
    )
    .map_err(|e| format!("cannot write Cargo.toml: {e}"))?;
    Ok(build.to_string_lossy().into_owned())
}

/// The id of the program's own main, which the window calls.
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
    fs::write(&project, render(&source))
        .map_err(|e| format!("cannot write {}: {e}", project.display()))?;
    copy_project(&build, &root)?;
    let antt = root.join("temp").join("antt").join("debug").join("antt.exe");
    if !antt.exists() {
        return Err(format!("{} is missing; build AnTT first", antt.display()));
    }
    let out = std::process::Command::new(&antt)
        .args(["nf", "--step-limit", "400000000", "--memory-limit", "32GiB"])
        .arg(project.to_str().unwrap())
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
fn copy_project(build: &Path, root: &Path) -> Result<(), String> {
    // JSON needs forward slashes; a Windows path's backslashes would be escapes.
    let r = root.to_string_lossy().replace('\\', "/");
    let mounts = format!(
        "{{\n  \"name\": \"RustBackend\",\n  \"mounts\": {{\n    \"RattleLanguage\": \"{r}/Rattle/logic/semantics/language\",\n    \"RattleIeee\": \"{r}/Rattle/logic/semantics/ieee\",\n    \"RattleIntegers\": \"{r}/Rattle/logic/semantics/integers\",\n    \"RattleDenotation\": \"{r}/Rattle/logic/semantics/denotation\",\n    \"RattleReference\": \"{r}/Rattle/reference\",\n    \"std\": \"{r}/AnTT/lib\",\n    \"native\": \"{r}/AnTT/lib/native\",\n    \"RattleTrees\": \"{r}/Rattle/logic/semantics/trees\"\n  }},\n  \"native-extensions\": [\"nat\", \"char\", \"string\"]\n}}\n",
        r = r
    );
    fs::write(build.join("antt-project.json"), mounts)
        .map_err(|e| format!("cannot write antt-project.json: {e}"))?;

    // the emitter's own modules, which the template refers to by name; antt
    // wants them beside Lib.antt, under src/.
    let src = build.join("src");
    for module in ["Rust.antt", "Compile.antt", "Core.antt", "Example.antt"] {
        let from = root.join("rust-backend").join("src").join(module);
        if from.exists() {
            fs::copy(&from, src.join(module))
                .map_err(|e| format!("cannot copy {}: {e}", from.display()))?;
        }
    }
    fs::write(
        build.join("src").join("Lib.antt"),
        "pub mod Compile\npub mod Core\npub mod Example\npub mod Rust\npub mod Real\n",
    )
    .map_err(|e| format!("cannot write Lib.antt: {e}"))
}

/// Run a command, returning its stdout as text, or an error carrying stderr.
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
        let stderr = String::from_utf8_lossy(&out.stderr);
        return Err(format!("{} failed:\n{}", program.display(), stderr));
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
    fs::write(&project, render(&source))
        .map_err(|e| format!("cannot write {}: {e}", project.display()))?;
    copy_project(&build, &root)?;
    let antt = root.join("temp").join("antt").join("debug").join("antt.exe");
    run(&antt, &["check", project.to_str().unwrap()], &build, &[])?;
    run(
        &antt,
        &[
            "nf",
            "--step-limit",
            "400000000",
            "--memory-limit",
            "32GiB",
            project.to_str().unwrap(),
            "names_rust",
        ],
        &build,
        &[],
    )
}
