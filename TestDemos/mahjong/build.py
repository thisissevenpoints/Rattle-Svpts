"""Build the riichi shanten CLI.

    python build.py

`mahjong_cli.rt` holds the whole tool: the detector, the argument reader, and
the printing. This drives the transpiler and compiles what it prints, with only
the system-call shim left in Rust.

Products go to the repository's temp/mahjong/.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent          # TestDemos/mahjong
BACKEND = HERE.parent.parent / "rust-backend"
ROOT = BACKEND.parent
RATTLEC = BACKEND / "rattlec/target/release/rattlec.exe"
sys.path.insert(0, str(BACKEND))
import real  # noqa: E402

OUT = ROOT / "temp" / "mahjong"


def main():
    if "--gui" in sys.argv[1:]:
        # `mahjong_gui.rt` is the window version of the same detector; the CLI
        # and the GUI are separate programs, and this builds the second one.
        done = subprocess.run([str(RATTLEC), str(HERE / "mahjong_gui.rt"), "--gui"],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        if done.returncode != 0:
            raise SystemExit(done.stdout.strip()[:2000] or done.stderr.strip()[:2000])
        print("the window is open")
        return
    source = (HERE / "mahjong_cli.rt").read_text(encoding="utf-8")
    escaped = source.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    (BACKEND / "src" / "Real.antt").write_bytes(
        real.TEMPLATE.replace("__SOURCE__", escaped).encode("utf-8"))
    subprocess.run([str(real.ANTT), "check", str(BACKEND / "src" / "Real.antt")],
                   check=True, stdout=subprocess.DEVNULL)

    rust = real.nf("all_rust")
    if rust in ("none", "refused"):
        raise SystemExit("front end: " + str(real.nf_raw("refusal")))

    OUT.mkdir(parents=True, exist_ok=True)
    fid = int(real.nf_raw("main_id"))
    wrapper = "\nfn main() { std::process::exit(f%020d() as i32); }\n" % fid
    (OUT / "main.rs").write_bytes(
        (real.SHIM + "\nuse std::mem::MaybeUninit;\n" + rust + wrapper).encode("utf-8"))
    exe = OUT / "mahjong.exe"
    build = subprocess.run([str(real.RUSTC), "--edition", "2021", str(OUT / "main.rs"),
                            "-o", str(exe)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    if build.returncode != 0:
        raise SystemExit(build.stderr)
    print("built", exe)


if __name__ == "__main__":
    main()