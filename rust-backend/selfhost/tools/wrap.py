"""Wrap a program emitted by the self-hosting compiler and build it.

The compiler emits the program on its own. The shim that gives the system
calls a body, and the wrapper that turns rattle_main's return value into an
exit code, are added here -- the same split the real pipeline uses.
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
MAIN_RS = ROOT / "rust-backend/rattlec/src/main.rs"
RUSTC = "C:/Users/iamse/.rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe"


def shim() -> str:
    text = MAIN_RS.read_text(encoding="utf-8")
    start = text.index('const SHIM: &str = r#"') + len('const SHIM: &str = r#"')
    end = text.index('"#;', start)
    body = text[start:end]
    # `ui_text` names the `&str` type through a placeholder that the real
    # pipeline fills with the front end's own type name, and its body reads a
    # field of it. Nothing here draws a window, so the whole function goes.
    start_ui = body.index("unsafe fn ui_text(")
    end_ui = body.index("\n}\n", start_ui) + 3
    return body[:start_ui] + body[end_ui:]


def build(program: str, out: pathlib.Path) -> None:
    source = (
        "use std::mem::MaybeUninit;\nuse std::io::Write as _;\n"
        + shim()
        + "\n"
        + program
        + "\nfn main() { std::process::exit(rattle_main() as i32); }\n"
    )
    out.write_text(source, encoding="utf-8", newline="\n")
    result = subprocess.run([RUSTC, "-O", str(out), "-o", str(out.with_suffix(".exe"))],
                            capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        print(result.stderr[:2000])
        raise SystemExit("rustc failed")


if __name__ == "__main__":
    program = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
    build(program, pathlib.Path(sys.argv[2]))
    print("built", sys.argv[2])