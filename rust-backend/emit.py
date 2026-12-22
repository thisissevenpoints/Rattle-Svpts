"""Run antt nf on a term and write the resulting Rust source."""
import json, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).parent
TEMP = ROOT.parent / "temp"
ANTT = TEMP / "antt" / "debug" / "antt.exe"

def emit(module: str, name: str) -> str:
    out = subprocess.run(
        [str(ANTT), "nf", str(ROOT / "src" / (module + ".antt")), name],
        capture_output=True, cwd=str(ROOT), encoding="utf-8", errors="replace",
    )
    for line in reversed(out.stdout.splitlines()):
        if line.startswith('"'):
            return json.loads(line)
    sys.stderr.write(out.stdout + out.stderr)
    raise SystemExit("no string in output")

if __name__ == "__main__":
    module, name, dest = sys.argv[1], sys.argv[2], sys.argv[3]
    text = emit(module, name)
    path = ROOT / dest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"{path}: {len(text.splitlines())} lines")
