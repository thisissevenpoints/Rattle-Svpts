"""Wrap a program emitted by the self-hosting compiler, build it, and read what it draws.

The compiler emits the program on its own. The shim that gives the system
calls a body, and the wrapper that turns rattle_main's return value into an
exit code, are added here -- the same split the real pipeline uses.

`tally` draws one frame and counts the controls, which is what the window will
show. Three scripts need that (gui, games, guienv) and each had its own copy of
the parser; two of the three had it wrong for buttons and tiles. One copy lives
here now.
"""
import pathlib
import os
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
MAIN_RS = ROOT / "rust-backend/rattlec/src/main.rs"
# $RUSTC wins; otherwise whatever rustc is on PATH. A toolchain path is a
# machine, and the repository should not name one.
RUSTC = os.environ.get("RUSTC") or shutil.which("rustc") or "rustc"

DEFAULT_MAIN = "fn main() { std::process::exit(rattle_main() as i32); }"

KINDS = ("text", "button", "value", "heading", "check", "slider", "tile", "grid",
         "cell", "separator", "progress", "scroll", "scroll_end", "link",
         "spacer", "selectable", "input", "text_input", "select",
         "select_end", "heading2", "heading3", "table", "row", "tcell",
         "table_end", "tree", "canvas", "fill", "line", "mark", "canvas_end",
         "tcol", "file_pick", "hbox", "end", "rich", "spacing", "theme")

# Walks the control stream. Each control is a kind byte and then its arguments;
# a text is a u32 length and that many bytes, so the walk has to know each
# shape exactly or it lands in the wrong place and counts nothing.
COUNTER = """
fn skip_text(b: &[u8], at: &mut usize) {
    let mut n = 0usize;
    let mut i = 0usize;
    while i < 4 {
        n |= (b[*at + i] as usize) << (i * 8);
        i += 1;
    }
    *at = *at + 4 + n;
}

fn tally(b: &[u8], kinds: &mut [usize; 39]) {
    let mut i = 0usize;
    while i < 39 { kinds[i] = 0; i += 1; }
    let mut at = 0usize;
    while at < b.len() {
        let k = b[at] as usize;
        kinds[k] += 1;
        at += 1;
        match k {
            0 | 3 => { skip_text(b, &mut at); }
            1 => { skip_text(b, &mut at); at += 4; }
            2 => { at += 4; }
            4 | 8 => { skip_text(b, &mut at); at += 8; }
            5 => { skip_text(b, &mut at); at += 12; }
            6 => { skip_text(b, &mut at); at += 8; }
            7 => { at += 4; }
            9 => {}
            10 => { at += 8; }
            11 => {}
            12 => {}
            13 => { skip_text(b, &mut at); at += 4; }
            14 => { at += 4; }
            15 | 16 => { skip_text(b, &mut at); at += 8; }
            17 => { skip_text(b, &mut at); at += 4; }
            18 => { skip_text(b, &mut at); at += 12; }
            19 => {}
            20 | 21 => { skip_text(b, &mut at); }
            22 => { at += 4; }
            23 => {}
            24 => { skip_text(b, &mut at); }
            25 => {}
            26 => { skip_text(b, &mut at); at += 12; }
            27 => { at += 8; }
            28 | 29 => { at += 20; }
            30 => { at += 8; skip_text(b, &mut at); at += 4; }
            31 => {}
            32 => { at += 4; }
            33 => { skip_text(b, &mut at); at += 4; }
            34 | 35 => {}
            36 => { skip_text(b, &mut at); at += 8; }
            37 => { at += 8; }
            38 => { at += 8; }
            _ => { at = b.len(); }
        }
    }
}
"""


def shim() -> str:
    """The shim, as this pipeline spells it.

    `SHIM` names the `&str` type through `__REF_STR__` and reads its bytes
    through `__RUN_TEXT__`, because the front end and this pipeline represent a
    string differently. `rattlec` fills both in with the front end's version;
    here they are filled in with `&'static str`, which is what the self-hosting
    compiler emits.
    """
    text = MAIN_RS.read_text(encoding="utf-8")
    start = text.index('const SHIM: &str = r#"') + len('const SHIM: &str = r#"')
    end = text.index('"#;', start)
    return (
        text[start:end]
        .replace("__REF_STR__", "&'static str")
        .replace("__RUN_TEXT__", "{ s.as_bytes() }")
    )


def build(program: str, out: pathlib.Path, main: str | None = None) -> None:
    tail = DEFAULT_MAIN if main is None else main
    source = (
        "use std::mem::MaybeUninit;\nuse std::io::Write as _;\n"
        + shim()
        + "\n"
        + program
        + "\n"
        + tail
        + "\n"
    )
    out.write_text(source, encoding="utf-8", newline="\n")
    # Edition 2021, as the window project is: `async fn` and a bare `use core::`
    # are refused by 2015, and the corpus is full of both.
    result = subprocess.run([RUSTC, "--edition", "2021", "-O", str(out),
                             "-o", str(out.with_suffix(".exe"))],
                            capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        print(result.stderr[:2000])
        raise SystemExit("rustc failed")


def publicize(program: str) -> str:
    """Makes the program's entry points callable from a harness.

    A harness is a separate `main` in the same file, so it can call `view` and
    `ui_take` only if they are `pub`. `pub` is added only where it is missing,
    so this can be applied twice without producing `pub pub fn`.
    """
    for name in ("view", "on_click", "ui_take", "ui_clear", "start"):
        program = program.replace(f"fn {name} (", f"pub fn {name} (")
        program = program.replace(f"pub pub fn {name} (", f"pub fn {name} (")
    return program


def tally(program: str, out: pathlib.Path, state: str = "[0u32; 64]") -> dict:
    """Draw one frame from `state` and count the controls it pushes."""
    harness = (
        COUNTER
        + "\nfn main() {\n"
        + f"    let state = {state};\n"
        + "    let _ = view(state);\n"
        + "    let bytes = ui_take();\n"
        + "    let mut kinds = [0usize; 39];\n"
        + "    tally(&bytes, &mut kinds);\n"
        + '    println!("{} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}", kinds[0], kinds[1], kinds[2], kinds[3],'
        + " kinds[4], kinds[5], kinds[6], kinds[7],\n"
        + " kinds[8], kinds[9], kinds[10], kinds[11], kinds[12], kinds[13], kinds[14],\n"
        + " kinds[15], kinds[16], kinds[17], kinds[18], kinds[19], kinds[20],\n"
        + " kinds[21], kinds[22], kinds[23], kinds[24], kinds[25], kinds[26], kinds[27], kinds[28], kinds[29], kinds[30], kinds[31], kinds[32], kinds[33], kinds[34], kinds[35], kinds[36], kinds[37], kinds[38]);\n"
        + "}\n"
    )
    build(publicize(program), out, main=harness)
    done = subprocess.run([str(out.with_suffix(".exe"))], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise SystemExit(f"{out.name} failed: {done.stderr[:300]}")
    numbers = [int(x) for x in done.stdout.split()]
    return dict(zip(KINDS, numbers))


if __name__ == "__main__":
    program = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
    build(program, pathlib.Path(sys.argv[2]))
    print("built", sys.argv[2])