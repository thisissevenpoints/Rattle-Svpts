# TestDemos

Test subprojects. Each directory is a program with **a real purpose**, run through the whole
pipeline (Rattle source → AnTT front end → MIR → Rust → rustc → native exe), rather than the
minimal one-feature-one-case samples in `rust-backend/matrix/`.

That is where the value and the cost both come from: the 38 small functions in `matrix` never
reach the scale at which a recursive program with arrays exposes a fault.

Chinese original: [`README.md`](README.md).

| Directory | What it is |
|---|---|
| `mahjong/` | a riichi shanten detector: **the whole program is Rattle**, the only Rust left is the system-call shim. A kong is named with `--kan`, never inferred from the tiles |
| `games/` | Chinese chess and international chess with a computer opponent: **the whole program is Rattle**. Two boards, 9×10 and 8×8, 90 and 64 cells, one shared minimax |

Each subproject builds itself, and the products land under `temp/` at the repository root (see the
top-level README):

```powershell
cd TestDemos\mahjong; python build.py     # with rattlec
cd TestDemos\games;   python build.py     # with the self-hosting compiler
cd TestDemos\guienv;  python build.py     # with the self-hosting compiler
```

`mahjong` goes through `rattlec` (148 lines, which fits under `antt nf`'s 1 MiB ceiling). `games`
goes through the self-hosting compiler, because it is 931 lines and 8777 tokens, past that
ceiling — so the program is itself an argument for having the self-hosting compiler.

`games` needs the compiler to exist first: `cd rust-backend\selfhost\tools; python bootstrap.py`.

Each subproject should also carry **an independent verification path** — another algorithm
answering the same question, the two compared. `mahjong/checks/` is the example: sets by
enumerating the pair and backtracking four sets, seven pairs by counting pairs, thirteen orphans
by checking terminals; `crosscheck.py` runs **the final exe** and compares hand by hand.

The reason is a lesson: `mahjong` was once declared to have a printer defect, with evidence that
looked solid, and all three claims were wrong (see section 6 of the top-level `CHANGELOG.md`). Only
another algorithmic path can disprove a result.