# mahjong — a riichi shanten detector

A command-line tool with a real use, **the whole program in Rattle**:

```
mahjong 1m1m1m2m3m4m5m6m7m8m9m9m9m
  no kong          shanten 0    waits sets: 1m 2m 3m 4m 5m 6m 7m 8m 9m
  kong 1m          shanten 0
  kongs 1m, 9m     shanten 0
  (4 readings; a kong is an action, not a property of the tiles)
```

Tiles are written `1m2p3s4z`: a digit 1-9 and a suit `m`/`p`/`s` (the numbered suits) or `z`
(honours, 1-7).

Chinese original: [`README.md`](README.md).

## Building

```
cd TestDemos/mahjong
python build.py          # transpile and compile, products in ../../temp/mahjong/
python checks/crosscheck.py
python build.py --gui    # the graphical front end (mahjong_gui.rt), opens a native window
```

`build.py` drives the front end and printer in `rust-backend` to turn `mahjong_cli.rt` into Rust,
then compiles it. **The only Rust is the system-call shim**
(`write`/`read`/`rattle_args`/`rattle_arg_byte`/`rattle_count`/`rattle_kongs`) — the C signatures
differ per platform, and `libc` has no `_write` on Windows.

`--gui` goes through `rattlec` (only it has a window) and builds `mahjong_gui.rt` — a second
front end of the same detector: a `view`, an `on_click`, 34 tiles drawn with `ui::tile`; click a
tile to add it, and the shanten count shows. The CLI and the GUI are two programs that share
another implementation of the algorithm.

## The graphical front end

`python build.py --gui` opens `mahjong_gui.rt`, a second front end of the same
detector:

| Part | Control |
|---|---|
| title | `ui::heading` |
| hint | `ui::text` |
| hand | 34 `ui::tile`s, the third argument being the count (0 to 4) |
| shanten | `ui::value`, or a line of `ui::text` when there is none |
| buttons | two: clear, and switch language |

Clicking a tile adds one to its count (`% 5`, so five clicks clear it); "clear" zeroes
all 34; "switch language" cycles three languages (`state[34]`). `on_click` has those
three branches and nothing else.

The first 34 cells of `state` are the counts of the 34 tile kinds, and cell 34 is the
language. **A kong is not in the interface** — the interface only expresses the hand;
a kong is the CLI's `--kan`.

## Three hand shapes, three paths

| Shape | How |
|---|---|
| 4 sets + 1 pair | DFS over every decomposition, minimising `8 - 2×sets - waits - pair` |
| Seven pairs | count the tile kinds with ≥2 copies |
| Thirteen orphans | whether all 13 terminals are present and whether there is a pair |

The minimum of the three.

## Kongs

**A kong is not inferred from the tiles.** `11123333444555` is a perfectly good **non-kong**
winning hand (`111 triplet + 234 run + 333 triplet + 444 triplet + 55 pair`), and seeing four 3m
does not mean it is a kong.

The default mode lists **every reading of a hand** (no kong, one kong, several), gives the shanten
for each, and sorts by kong count; only states the rules allow are listed (remaining hand + 3 tiles
per kong = 13 ready or 14 complete).

**Exact mode** `--kan <tile>` names the kong; the kong's tiles are then **not in the hand**, and
nothing is inferred.

## How input arrives

Arguments are read a byte at a time (`rattle_arg_byte(i)`), and a tile's count is asked for
directly (`rattle_count(tile)`). **Pointers cannot be walked**: `Mir.further` carries a bound
contract that the reference front end cannot discharge for a variable index, so `p + i` is
refused (`a bound doesn't hold`).

## Verification

`checks/crosscheck.py` runs **the final exe** against three independent paths:

| Independent path | How |
|---|---|
| Sets | enumerate the pair, backtrack four sets |
| Seven pairs | count the tile kinds with ≥2 copies |
| Thirteen orphans | whether all 13 terminals are present and whether there is a pair |

23 hands covering 60+ kong readings, all passing, each reading compared on its own.

## Related documents

- section 7 of the top-level `CHANGELOG.md`: where this demo came from
- `rust-backend/rattlec/`: the same pipeline as one command