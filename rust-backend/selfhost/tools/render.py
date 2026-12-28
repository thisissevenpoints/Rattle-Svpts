"""Render a program's control stream to a PNG, without a window.

    python render.py TestDemos/gallery/gallery.rt out.png
    python render.py TestDemos/calculator/calculator.rt out.png --state "[0u32; 16]"

An egui window's pixels cannot be captured on this machine: it draws through a
flip-model swapchain, and both `CopyFromScreen` and
`PrintWindow(PW_RENDERFULLCONTENT)` return the desktop behind it. So this draws
the stream itself.

What is real is the bytes. They are what the program pushes, read back through
the same shim the window uses, and parsed by the same table of kinds as
`wrap.tally`. What is drawn is a close approximation of the shell's layout, in
the shell's colours, at the shell's width: close enough to see what a program
looks like, and not a screenshot.

The drawing is deliberately plain -- a vertical flow, a grid of cells, a scroll
area as a bordered box. It is meant to be read, not to be pixel exact.

    python render.py TestDemos/mahjong/mahjong_gui.rt mahjong.png
"""
import argparse
import pathlib
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

import wrap

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(__file__).resolve().parents[3]
BUILD = HERE / "build"
COMPILER = BUILD / "compiler.exe"
FONT_PATH = "C:/Windows/Fonts/simhei.ttf"

# The shell's dark theme, as rattlec/src/main.rs uses it.
BG = (30, 30, 30)
FG = (220, 220, 220)
MUTED = (150, 150, 150)
FILL = (45, 45, 45)
ACCENT = (74, 144, 217)
LINE = (58, 58, 58)

# A cell's four shades, the same literals the shell passes to `Color32`.
SHADES = {0: (238, 238, 210), 1: (118, 150, 86),
          2: (205, 210, 105), 3: (170, 200, 240)}

WIDTH = 820
PAD = 24
TILE_FILL = (90, 140, 220)

FONTS: dict[int, ImageFont.FreeTypeFont] = {}


def font(size: int) -> ImageFont.FreeTypeFont:
    if size not in FONTS:
        FONTS[size] = ImageFont.truetype(FONT_PATH, size)
    return FONTS[size]


def u32(data: bytes, at: int) -> tuple[int, int]:
    return int.from_bytes(data[at:at + 4], "little"), at + 4


def text(data: bytes, at: int) -> tuple[str, int]:
    n, at = u32(data, at)
    return data[at:at + n].decode("utf-8", "replace"), at + n


def parse(data: bytes) -> list[tuple]:
    """Walks the stream the way the shell does: a kind byte, then its arguments."""
    out: list[tuple] = []
    at = 0
    while at < len(data):
        kind = data[at]
        at += 1
        if kind in (0, 3, 20, 21, 24):
            t, at = text(data, at)
            out.append((kind, t))
        elif kind == 1:
            t, at = text(data, at)
            w, at = u32(data, at)
            out.append((1, t, w))
        elif kind == 2:
            v, at = u32(data, at)
            out.append((2, v))
        elif kind == 17:
            t, at = text(data, at)
            w, at = u32(data, at)
            out.append((17, t, w))
        elif kind == 18:
            t, at = text(data, at)
            a, at = u32(data, at)
            b, at = u32(data, at)
            c, at = u32(data, at)
            out.append((18, t, a, b, c))
        elif kind in (4, 6, 8, 15, 16):
            t, at = text(data, at)
            a, at = u32(data, at)
            b, at = u32(data, at)
            out.append((kind, t, a, b))
        elif kind == 5:
            t, at = text(data, at)
            a, at = u32(data, at)
            b, at = u32(data, at)
            c, at = u32(data, at)
            out.append((5, t, a, b, c))
        elif kind == 27:
            a, at = u32(data, at)
            b, at = u32(data, at)
            out.append((27, a, b))
        elif kind in (28, 29):
            vals = []
            for _ in range(5):
                v, at = u32(data, at)
                vals.append(v)
            out.append((kind,) + tuple(vals))
        elif kind == 30:
            a, at = u32(data, at)
            b, at = u32(data, at)
            t, at = text(data, at)
            c, at = u32(data, at)
            out.append((30, a, b, t, c))
        elif kind in (22, 32, 7, 14):
            v, at = u32(data, at)
            out.append((kind, v))
        elif kind == 26:
            t, at = text(data, at)
            a, at = u32(data, at)
            b, at = u32(data, at)
            c, at = u32(data, at)
            out.append((26, t, a, b, c))
        elif kind == 33:
            t, at = text(data, at)
            w, at = u32(data, at)
            out.append((33, t, w))
        elif kind in (7, 14):
            v, at = u32(data, at)
            out.append((kind, v))
        elif kind == 10:
            a, at = u32(data, at)
            b, at = u32(data, at)
            out.append((10, a, b))
        elif kind == 13:
            t, at = text(data, at)
            w, at = u32(data, at)
            out.append((13, t, w))
        elif kind == 38:
            b, at = u32(data, at)
            a, at = u32(data, at)
            out.append((38, b, a))
        elif kind == 37:
            x, at = u32(data, at)
            y, at = u32(data, at)
            out.append((37, x, y))
        elif kind == 36:
            s, at = text(data, at)
            style, at = u32(data, at)
            rgb, at = u32(data, at)
            out.append((36, s, style, rgb))
        elif kind in (9, 11, 12, 19, 23, 25, 31, 34, 35):
            out.append((kind,))
        else:
            raise SystemExit(f"kind {kind} at byte {at - 1} is not in the table")
    return out


class Page:
    def __init__(self, width: int) -> None:
        self.width = width
        # Tall enough that nothing is clipped; the result is cropped at the end.
        self.img = Image.new("RGB", (width, 12000), BG)
        self.d = ImageDraw.Draw(self.img)
        self.y = PAD
        self.left = PAD
        self.right = width - PAD

    def label(self, s: str, size: int = 14, fill=FG, x: int | None = None) -> int:
        f = font(size)
        x = self.left if x is None else x
        self.d.text((int(x), int(self.y)), s, font=f, fill=fill)
        return int(self.d.textlength(s, font=f))

    def box(self, x0: int, y0: int, x1: int, y1: int, fill=FILL, outline=None) -> None:
        self.d.rectangle([int(x0), int(y0), int(x1), int(y1)], fill=fill, outline=outline)


def centred(page: Page, s: str, size: int, fill=FG) -> None:
    f = font(size)
    w = int(page.d.textlength(s, font=f))
    page.d.text(((page.width - w) // 2, page.y), s, font=f, fill=fill)


def one(page: Page, c: tuple) -> None:
    kind = c[0]
    if kind == 0:                                     # text
        page.label(c[1])
        page.y += 22
    elif kind == 3:                                   # heading
        page.label(c[1], size=20, fill=(240, 240, 240))
        page.y += 32
    elif kind == 2:                                   # value
        page.label(str(c[1]), fill=(180, 210, 255))
        page.y += 22
    elif kind == 1:                                   # button
        h = 30
        page.box(page.left, page.y, page.right, page.y + h, fill=(60, 60, 60))
        centred(page, c[1], 14)
        page.y += h + 6
    elif kind == 4:                                   # check
        on = c[3]
        page.box(page.left, page.y + 3, page.left + 16, page.y + 19,
                 fill=FILL, outline=LINE)
        if on:
            page.d.line([page.left + 3, page.y + 11, page.left + 7, page.y + 16],
                        fill=ACCENT, width=2)
            page.d.line([page.left + 7, page.y + 16, page.left + 14, page.y + 5],
                        fill=ACCENT, width=2)
        page.label(c[1], x=page.left + 24)
        page.y += 26
    elif kind == 5:                                   # slider
        now, top = c[3], c[4]
        page.label(c[1])
        x0, x1 = page.left + 120, page.right - 8
        mid = page.y + 10
        page.d.line([x0, mid, x1, mid], fill=LINE, width=4)
        at = x0 if top == 0 else x0 + int((x1 - x0) * min(now, top) / top)
        page.d.ellipse([at - 8, mid - 8, at + 8, mid + 8], fill=ACCENT)
        page.y += 30
    elif kind == 9:                                   # separator
        page.d.line([page.left, page.y + 6, page.right, page.y + 6], fill=LINE)
        page.y += 14
    elif kind == 10:                                  # progress
        now, top = c[1], c[2]
        h = 18
        page.box(page.left, page.y, page.right - 90, page.y + h,
                 fill=(20, 20, 20), outline=LINE)
        if top:
            at = page.left + int((page.right - 90 - page.left) * min(now, top) / top)
            page.box(page.left, page.y, at, page.y + h, fill=ACCENT)
        page.label(f"{100 * now // top if top else 0}%", fill=MUTED,
                   x=page.right - 80)
        page.y += h + 8
    elif kind == 13:                                  # link
        f = font(14)
        w = int(page.d.textlength(c[1], font=f))
        page.d.text((page.left, page.y), c[1], font=f, fill=ACCENT)
        page.d.line([page.left, page.y + 19, page.left + w, page.y + 19],
                    fill=ACCENT)
        page.y += 24
    elif kind == 14:                                  # spacer
        page.y += c[1]
    elif kind == 15:                                  # selectable
        if c[3]:
            page.box(page.left - 6, page.y - 3, page.right, page.y + 21,
                     fill=(52, 74, 100))
        page.label(c[1])
        page.y += 26
    elif kind == 16:                                  # input
        f = font(13)
        page.label(c[1])
        x = page.left + 150
        page.box(x, page.y, x + 170, page.y + 24, fill=(18, 18, 18), outline=LINE)
        page.d.text((x + 8, page.y + 5), str(c[3]), font=f, fill=(230, 230, 230))
        page.y += 30
    elif kind == 17:                                  # text_input
        f = font(13)
        page.label(c[1])
        x = page.left + 150
        page.box(x, page.y, x + 190, page.y + 24, fill=(18, 18, 18), outline=LINE)
        page.y += 30
    elif kind == 20:                                  # heading2
        page.label(c[1], size=17, fill=(235, 235, 235))
        page.y += 28
    elif kind == 21:                                  # heading3
        page.label(c[1], size=15, fill=(210, 210, 210))
        page.y += 24
    elif kind == 38:                                  # theme: repaint the page
        if c[1]:
            page.img.paste(((c[1] >> 16) & 255, (c[1] >> 8) & 255, c[1] & 255),
                           [0, 0, page.img.width, page.img.height])
    elif kind == 37:                                  # spacing: the page is fixed
        pass
    elif kind == 36:                                  # rich text
        fill = (220, 220, 220)
        if c[3]:
            fill = ((c[3] >> 16) & 255, (c[3] >> 8) & 255, c[3] & 255)
        page.d.text((page.left, page.y), c[1], font=font(14 if c[2] & 1 == 0 else 15), fill=fill)
        page.y += 22
    elif kind == 33:                                  # file_pick
        page.box(page.left, page.y, page.left + 140, page.y + 24, fill=FILL)
        page.d.text((page.left + 8, page.y + 5), c[1], font=font(13), fill=FG)
        page.y += 30
    elif kind == 26:                                  # tree
        f = font(13)
        x = page.left + c[3] * 14
        page.d.text((x, page.y), ">" if c[4] == 0 else "v", font=f, fill=MUTED)
        page.d.text((x + 14, page.y), c[1], font=f, fill=FG)
        page.y += 22
    else:
        raise SystemExit(f"kind {kind} has no drawing of its own")


def grid(page: Page, columns: int, cells: list[tuple]) -> None:
    columns = columns or 1
    side, gap = 34, 2
    for index, c in enumerate(cells):
        row, col = divmod(index, columns)
        x = page.left + col * (side + gap)
        y = page.y + row * (side + gap)
        page.box(x, y, x + side, y + side, fill=SHADES.get(c[3], SHADES[0]))
        if c[1]:
            f = font(13)
            w = int(page.d.textlength(c[1], font=f))
            page.d.text((x + (side - w) // 2, y + 9), c[1], font=f, fill=(30, 30, 30))
    page.y += ((len(cells) + columns - 1) // columns) * (side + gap) + 6


def tiles(page: Page, run: list[tuple]) -> None:
    x, top = page.left, page.y
    row_h = 0
    for c in run:
        label = c[1] if c[3] == 0 else f"{c[1]} x{c[3]}"
        f = font(13)
        w = int(page.d.textlength(label, font=f)) + 16
        if x + w > page.right:
            x, page.y, row_h = page.left, page.y + row_h + 4, 0
        page.box(x, page.y, x + w, page.y + 28,
                 fill=TILE_FILL if c[3] else (38, 38, 38))
        page.d.text((x + 8, page.y + 6), label, font=f, fill=FG)
        x += w + 4
        row_h = max(row_h, 28)
    page.y += row_h + 8


def scroll_box(page: Page, inner: list[tuple]) -> None:
    """A scroll area: one level, drawn as a bordered box that clips."""
    top = page.y
    inside = Page(page.width)
    inside.y = 8
    flow(inside, inner)
    height = min(inside.y + 8, 360)
    page.box(page.left, top, page.right, top + height,
             fill=(24, 24, 24), outline=LINE)
    region = inside.img.crop((page.left, 0, page.right, height))
    page.img.paste(region, (page.left, top))
    page.y = top + height + 8


def select_box(page: Page, title: str, current: int, style: int,
               entries: list[tuple]) -> None:
    """A drop-down, a menu button, or a row of tabs."""
    f = font(13)
    if style == 0:
        shown = entries[current][1] if current < len(entries) else ""
        page.label(f"{title}: ")
        x = page.left + 150
        page.box(x, page.y, x + 200, page.y + 24, fill=(18, 18, 18), outline=LINE)
        page.d.text((x + 8, page.y + 5), shown, font=f, fill=(230, 230, 230))
        page.y += 30
    elif style == 1:
        page.box(page.left, page.y, page.left + 120, page.y + 24, fill=FILL)
        page.d.text((page.left + 10, page.y + 5), title, font=f, fill=FG)
        page.y += 32
    else:
        x = page.left
        for i, e in enumerate(entries):
            w = int(page.d.textlength(e[1], font=f)) + 16
            fill = (52, 74, 100) if i == current else FILL
            page.box(x, page.y, x + w, page.y + 24, fill=fill)
            page.d.text((x + 8, page.y + 4), e[1], font=f, fill=FG)
            x += w + 4
        page.y += 30


def table_box(page: Page, columns: int, rows: list[list[tuple]]) -> None:
    """A table: the first row is the header, the rest are body rows."""
    f = font(13)
    columns = columns or 1
    width = (page.right - page.left) // columns
    for ri, row in enumerate(rows):
        x = page.left
        for c in row:
            fill = (240, 240, 240) if ri == 0 else FG
            page.d.text((x + 4, page.y), c[1], font=f, fill=fill)
            x += width
        page.y += 24
    page.y += 6


def canvas_box(page: Page, w: int, h: int, ops: list[tuple]) -> None:
    """A canvas: logical coordinates scaled to the page width."""
    scale = min(1.0, (page.right - page.left) / max(w, 1))
    x0, y0 = page.left, page.y
    pw, ph = w * scale, h * scale
    page.box(x0, y0, x0 + pw, y0 + ph, fill=(18, 18, 18), outline=LINE)
    for op in ops:
        rgb = op[-1]
        c = ((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255)
        if op[0] == 28:
            _, x, y, fw, fh = op[:5]
            page.d.rectangle(
                [x0 + x * scale, y0 + y * scale, x0 + (x + fw) * scale, y0 + (y + fh) * scale],
                fill=c)
        elif op[0] == 29:
            _, xa, ya, xb, yb = op[:5]
            page.d.line([x0 + xa * scale, y0 + ya * scale, x0 + xb * scale, y0 + yb * scale],
                        fill=c, width=2)
        else:
            _, x, y, t = op[:4]
            page.d.text((x0 + x * scale + 2, y0 + y * scale + 2), t, font=font(12), fill=c)
    page.y = int(y0 + ph) + 8


def flow(page: Page, controls: list[tuple]) -> None:
    at = 0
    while at < len(controls):
        c = controls[at]
        kind = c[0]
        if kind == 7:                                 # grid, then its cells
            nxt = at + 1
            cells = []
            while nxt < len(controls) and controls[nxt][0] == 8:
                cells.append(controls[nxt])
                nxt += 1
            grid(page, c[1], cells)
            at = nxt
            continue
        if kind == 6:                                 # tiles sit side by side
            nxt = at
            run = []
            while nxt < len(controls) and controls[nxt][0] == 6:
                run.append(controls[nxt])
                nxt += 1
            tiles(page, run)
            at = nxt
            continue
        if kind == 18:                                # select, then its entries
            nxt = at + 1
            entries = []
            while nxt < len(controls):
                if controls[nxt][0] == 15:
                    entries.append(controls[nxt])
                    nxt += 1
                elif controls[nxt][0] == 19:
                    nxt += 1
                    break
                else:
                    break
            select_box(page, c[1], c[2], c[3], entries)
            at = nxt
            continue
        if kind == 34:                                # hbox, to its matching end
            # The page is vertical, so a horizontal run cannot really be laid out.
            # What it does instead: render the contents anyway, indented, so the
            # nesting and every control in it can be seen. The window is the real
            # layout; this is the overview.
            nxt, depth = at + 1, 0
            while nxt < len(controls):
                if controls[nxt][0] == 34:
                    depth += 1
                elif controls[nxt][0] == 35:
                    if depth == 0:
                        break
                    depth -= 1
                nxt += 1
            page.left += 12
            page.right -= 4
            page.d.line([page.left - 8, page.y, page.left - 8, page.y + 16], fill=(70, 90, 120))
            flow(page, controls[at + 1:nxt])
            page.left -= 12
            page.right += 4
            at = nxt + 1
            continue
        if kind == 27:                                # canvas, then its drawing
            nxt = at + 1
            ops = []
            while nxt < len(controls):
                k = controls[nxt][0]
                if k in (28, 29, 30):
                    ops.append(controls[nxt])
                    nxt += 1
                elif k == 31:
                    nxt += 1
                    break
                else:
                    break
            canvas_box(page, c[1], c[2], ops)
            at = nxt
            continue
        if kind == 22:                                # table, then its rows
            nxt = at + 1
            widths = []
            while nxt < len(controls) and controls[nxt][0] == 32:
                widths.append(controls[nxt][1])
                nxt += 1
            rows: list[list[tuple]] = []
            line: list[tuple] = []
            while nxt < len(controls):
                k = controls[nxt][0]
                if k == 23:
                    if line:
                        rows.append(line)
                        line = []
                    nxt += 1
                elif k == 24:
                    line.append(controls[nxt])
                    nxt += 1
                elif k == 25:
                    nxt += 1
                    break
                else:
                    break
            if line:
                rows.append(line)
            table_box(page, c[1], rows)
            at = nxt
            continue
        if kind == 11:                                # scroll, up to its end
            depth, nxt = 0, at + 1
            while nxt < len(controls):
                if controls[nxt][0] == 11:
                    depth += 1
                elif controls[nxt][0] == 12:
                    if depth == 0:
                        break
                    depth -= 1
                nxt += 1
            scroll_box(page, controls[at + 1:nxt])
            at = nxt + 1
            continue
        one(page, c)
        at += 1


def render(controls: list[tuple], width: int = WIDTH) -> Image.Image:
    page = Page(width)
    flow(page, controls)
    return page.img.crop((0, 0, width, min(page.y + PAD, page.img.height)))


def stream(source: pathlib.Path, out: pathlib.Path, state: str) -> bytes:
    """Compiles the program, draws one frame, and reads the bytes back."""
    if not COMPILER.exists():
        raise SystemExit(f"no {COMPILER} -- run bootstrap.py first")
    done = subprocess.run([str(COMPILER), str(source)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise SystemExit(f"the compiler refused it: {done.stdout.strip()[:300]}")
    harness = (
        "\nfn main() {\n"
        f"    let state = {state};\n"
        "    let _ = view(state);\n"
        "    let bytes = ui_take();\n"
        "    std::fs::write(std::env::args().nth(1).unwrap(), &bytes).unwrap();\n"
        "}\n"
    )
    wrap.build(wrap.publicize(done.stdout), out, main=harness)
    raw = out.with_suffix(".bin")
    ran = subprocess.run([str(out.with_suffix(".exe")), str(raw)],
                         capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if ran.returncode != 0:
        raise SystemExit(f"the harness failed: {ran.stderr[:300]}")
    return raw.read_bytes()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--state", default="[0u32; 16]")
    args = parser.parse_args()

    BUILD.mkdir(exist_ok=True)
    # Absolute: the compiler reads its argument as a file when one exists there,
    # and otherwise takes it as the source text, so a relative path that happens
    # to be wrong is silently compiled as a program about dots and slashes.
    source = args.source.resolve()
    if not source.exists():
        raise SystemExit(f"no such file: {source}")
    name = source.stem
    data = stream(source, BUILD / f"{name}_render.rs", args.state)
    controls = parse(data)
    image = render(controls)
    image.save(args.out)
    kinds = ", ".join(f"{wrap.KINDS[k]}={sum(1 for c in controls if c[0] == k)}"
                      for k in range(len(wrap.KINDS))
                      if any(c[0] == k for c in controls))
    print(f"{args.out}  {image.width}x{image.height}  {kinds}")


if __name__ == "__main__":
    sys.exit(main())