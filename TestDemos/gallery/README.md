# gallery — 控件陈列室

英文版本见 [`README.en.md`](README.en.md)。

39 种控件各画一份，一个窗口里全看得到。它的用处很具体：**加一个新控件，先看它
能不能在这里出现**。控件要过三道关，缺一道就画不出来 ——

1. `ui::` 函数把 kind 字节和参数推进流里（`rattlec/template.antt`）；
2. `rattlec` 的 `parse` 认这个 kind 字节，变成 `Control`（`rattlec/src/main.rs`）；
3. `draw` 把它变成 egui 控件。

三道关各自都可能忘，而忘了的表现都一样：窗口里少一块，程序不报错。所以这个
样例的价值不在于好看，在于它能**数**。

## 怎么构建

```powershell
cd TestDemos\gallery
python build.py             # 出 temp/gallery/gallery.exe
python build.py --gui       # 编一个窗口并打开它
```

走 `rattlec`：只有它有窗口，`--gui` 就是它。104 行，`antt nf --whole` 毫无压力。

## 39 种控件

流是 kind 字节加定长参数，`text` 是 u32 长度加字节。

| kind | `ui::` | 参数 |
|---|---|---|
| 0 | `text` | 文本 |
| 1 | `button` | 文本, id |
| 2 | `value` | 数 |
| 3 | `heading` | 文本 |
| 4 | `check` | 文本, id, 选中 |
| 5 | `slider` | 文本, id, 现在, 上限 |
| 6 | `tile` | 文本, id, 张数 |
| 7 | `grid` | 列数 |
| 8 | `cell` | 文本, id, 底色 |
| 9 | `separator` | — |
| 10 | `progress` | 现在, 上限 |
| 11 | `scroll` | — |
| 12 | `scroll_end` | — |
| 13 | `link` | 文本, id |
| 14 | `spacer` | 点数 |
| 15 | `selectable` | 文本, id, 选中 |
| 16 | `input` | 文本, id, 值 |
| 17 | `text_input` | 文本, id |
| 18 | `select` | 标题, id, 当前, 风格 |
| 19 | `select_end` | — |
| 20 | `heading2` | 文本 |
| 21 | `heading3` | 文本 |
| 22 | `table` | 列数 |
| 23 | `row` | — |
| 24 | `tcell` | 文本 |
| 25 | `table_end` | — |
| 26 | `tree` | 文本, id, 深度, 展开 |
| 27 | `canvas` | 宽, 高 |
| 28 | `fill` | x, y, 宽, 高, 颜色 |
| 29 | `line` | x0, y0, x1, y1, 颜色 |
| 30 | `mark` | x, y, 文本, 颜色 |
| 31 | `canvas_end` | — |
| 32 | `tcol` | 宽 |
| 33 | `file_pick` | 文本, id |
| 34 | `hbox` | — |
| 35 | `end` | — |
| 36 | `rich` | 文本, 样式, 颜色 |
| 37 | `spacing` | x, y |

**容器**：`hbox`/`end` 是唯一能嵌套的一对（水平排列，可以套 `hbox`）；
`grid` 吃掉后面连续的 `cell`，`select` 吃掉连续的 `selectable` 直到 `select_end`，
`table` 吃掉 `tcol`/`row`/`tcell` 直到 `table_end`，`canvas` 吃掉 `fill`/`line`/`mark`
直到 `canvas_end`；`scroll`/`scroll_end` 之间是一层滚动区。

`cell` 的底色是 0 浅、1 深、2 选中、3 可走目标 —— 棋盘用的就是这四种。

## 怎么验

不开窗口就能验，验的是**流**：

```powershell
cd rust-backend\selfhost\tools
python gallery.py
```

`wrap.tally` 把 `view` 推的字节按 kind 数一遍，16 个数都要等于程序里画的数目
（`selectable` 是 2，因为陈列室把选中与未选中并排画）。哪种控件没实现、或者
kind 字节对不上，都会数成 0。

窗口侧的数目可以自己打出来对：

```powershell
$env:RATTLE_WINDOW_LOG = "1"
python build.py --gui
```

它打印 `window controls: [...]`，16 个数要和 `gallery.py` 的逐位相同。这两个
数一致，说明 Python 和 Rust 读的是同一份字节、认的是同一套 kind。

## 已知限制

窗口的像素抓不到。egui 用翻转链的交换链，GDI 的 `CopyFromScreen` 和
`PrintWindow(PW_RENDERFULLCONTENT)` 都只拿得到后面的桌面 —— 本机桌面是一片纯蓝，
于是两次抓取都返回同一片蓝。这是 API 的限制，不是渲染的问题；能查的是流和
状态机，不是截图。要人眼看，直接 `python build.py --gui`。
