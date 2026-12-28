# 控件流协议

英文版本见 [`control-stream.en.md`](control-stream.en.md)。

Rattle 程序不能调 Win32，所以界面靠**一条字节流**：程序把控件推进去，壳解析并画。
`rattlec` 和自举编译器产出**同样的字节**（前者经 `ui::`，后者把 `ui::X` 改写成
`ctl_X`），所以两条管线开的是同一个窗口。

## 一、编码

每个控件是**一个 kind 字节**，后面跟定长参数：

| 参数类型 | 编码 |
|---|---|
| `文本` | `u32` 长度（小端）+ 那么多 UTF-8 字节 |
| `id` / `数` / `宽` | `u32`，小端 |
| `颜色` | `u32`，`0xRRGGBB` |
| `—` | 无参数 |

**没有嵌套标记**（`grid`/`select`/`table`/`canvas` 靠「吃掉后面连续的某几种」表达），
唯一成对的是 `scroll`/`scroll_end`，只有一层。

## 二、34 种

| kind | `ui::` | 参数 | 壳怎么画 |
|---|---|---|---|
| 0 | `text` | 文本 | 一行普通文本 |
| 1 | `button` | 文本, id | 按钮 |
| 2 | `value` | 数 | 一行数字 |
| 3 | `heading` | 文本 | 一级标题 |
| 4 | `check` | 文本, id, 选中 | 复选框 |
| 5 | `slider` | 文本, id, 现在, 上限 | 滑块 |
| 6 | `tile` | 文本, id, 张数 | 一块牌；张数为 0 时不填充 |
| 7 | `grid` | 列数 | 网格开始，吃掉后面连续的 `cell` |
| 8 | `cell` | 文本, id, 底色 | 网格一格 |
| 9 | `separator` | — | 一条横线 |
| 10 | `progress` | 现在, 上限 | 进度条，带百分数 |
| 11 | `scroll` | — | 滚动区开始（到 `scroll_end`） |
| 12 | `scroll_end` | — | 滚动区结束 |
| 13 | `link` | 文本, id | 透明底的一行 |
| 14 | `spacer` | 点数 | 一段纵向空白 |
| 15 | `selectable` | 文本, id, 选中 | 一行，选中时高亮 |
| 16 | `input` | 文本, id, 值 | 数字框（拖动改） |
| 17 | `text_input` | 文本, id | 文本框，回车提交 |
| 18 | `select` | 标题, id, 当前, 风格 | 一组选择，吃掉后面的 `selectable` |
| 19 | `select_end` | — | 一组选择结束 |
| 20 | `heading2` | 文本 | 二级标题（18 号） |
| 21 | `heading3` | 文本 | 三级标题（15 号） |
| 22 | `table` | 列数 | 表格开始，吃掉 `tcol`/`row`/`tcell` |
| 23 | `row` | — | 表格一行 |
| 24 | `tcell` | 文本 | 表格一格 |
| 25 | `table_end` | — | 表格结束 |
| 26 | `tree` | 文本, id, 深度, 展开 | 树的一行 |
| 27 | `canvas` | 宽, 高 | 画布开始，吃掉 `fill`/`line`/`mark` |
| 28 | `fill` | x, y, 宽, 高, 颜色 | 填充矩形 |
| 29 | `line` | x0, y0, x1, y1, 颜色 | 一条线 |
| 30 | `mark` | x, y, 文本, 颜色 | 一点文字 |
| 31 | `canvas_end` | — | 画布结束 |
| 32 | `tcol` | 宽 | 表格一列的宽度 |
| 33 | `file_pick` | 文本, id | 一个打开文件选择框的按钮 |

## 三、容器的规则

| 容器 | 吃掉什么 | 什么时候结束 |
|---|---|---|
| `grid`（7） | 后面**连续的** `cell`（8） | 遇到第一个不是 `cell` 的 |
| `select`（18） | 后面连续的 `selectable`（15） | 遇到 `select_end`（19）或不是 `selectable` 的 |
| `table`（22） | `tcol`（32，必须在最前）、然后 `row`（23）与 `tcell`（24） | 遇到 `table_end`（25） |
| `canvas`（27） | `fill`（28）、`line`（29）、`mark`（30） | 遇到 `canvas_end`（31） |
| `scroll`（11） | 到配对的 `scroll_end`（12） | 只有一层，不嵌套 |
| 连续的 `tile`（6） | 一段并排的牌 | 遇到不是 `tile` 的 |

**实现上**：`draw` 在循环开头**按类型跳过整段**，所以 `match` 里每种容器都要有
一个空分支，否则 Rust 报 non-exhaustive。

## 四、几个约定

### `cell` 的底色

| 值 | 意思 |
|---|---|
| 0 | 浅色格（棋盘） |
| 1 | 深色格 |
| 2 | 选中的格 |
| 3 | 合法目标 |

`games.rt` 用这四个画棋盘。`shade3` 是**后加的**：`view` 原来只用 0/1/2，选中后
不标能走哪里。

### `select` 的风格

| 值 | 画成 |
|---|---|
| 0 | 下拉（`ComboBox`），`当前` 是关闭时显示的项 |
| 1 | 菜单按钮（`menu_button`），`标题` 是按钮上的字 |
| 2 | 标签页（一行 `selectable_label`），`当前` 决定哪个高亮 |

### `canvas` 的坐标

**逻辑坐标**：程序在它自己定的空间里画（`canvas(260, 120)` 就是 260×120），壳按
面板宽度等比缩放。所以同一个程序在宽面板和窄面板里都对。

### `tree` 的深度

每级 14 点缩进。箭头是 ASCII 的 `>`（未展开）和 `v`（已展开）—— egui 的默认字体
没有制表符，`▸`/`▾` 会画成方块。

**展开与折叠是状态**，壳不管。点一行给 `on_click(id)`，程序自己改。

## 五、事件

| 通道 | 什么时候 | 参数 |
|---|---|---|
| `on_click(state, id)` | 按钮、格子、链接、可选中行、树的一行、`file_pick`、文本框回车 | `id` |
| `on_value(state, id, v)` | 滑块、`input` | `id` 和 `v` |
| `on_key(state, key)` | 键盘按下（程序提供时才监听） | 键的编号 |
| 无 | 其他 | — |

### 键盘的编号

**可打印键是它的 ASCII**（`b'q' as u32` 就是 `q`），所以程序可以直接和一个看得见的字符比。
其余的从 `0x100` 起：

| 值 | 键 | 值 | 键 |
|---|---|---|---|
| `0x100` | 回车 | `0x106` | ↑ |
| `0x101` | Esc | `0x107` | ↓ |
| `0x102` | Tab | `0x108` | Delete |
| `0x103` | Backspace | `0x109` | Home |
| `0x104` | ← | `0x10a` | End |
| `0x105` | → | `0x10b` / `0x10c` | PageUp / PageDown |

**一帧一个**（取第一个按下的）。要两个就分两个帧 —— 这让壳的约定和别的回调一样。

`calculator.rt` 用键盘直接打字，全部折回 `on_click`：

```rattle
fn on_key(state: [u32; 16], key: u32) -> [u32; 16] {
  if key >= 48u32 && key <= 57u32 { return on_click(state, key - 38u32); };
  ...
}
```

### 文本输入与文件选择器共用一条通道

两者都不是「一个数」，所以不走 `on_value`：

1. 回车（或选中文件）时，壳把内容写进 `INPUT`（`program.rs` 里的 `pub static mut`）；
2. 然后调 `on_click(state, id)`；
3. 程序用 `sys::input_len()` 和 `sys::input_byte(i)` 逐字节读。

**为什么不用字符串**：Rattle 的 `&str` 是 `RefStr { bytes: *const u8 }`，**没有长度**。

## 六、`state`

固定 `[u32; 16]` —— 64 字节。

- 程序的**所有**状态都在这里；`view` 拿它、返回它，壳只在下一次传回去。
- **初始值**：程序可以提供 `fn start() -> [u32; 16]`，壳在第一次 `view` 前调它。
  没有 `start` 就从全 0 开始（对棋盘来说那是空棋盘）。
- `gallery.rt` 用 `state[0]` 存点数、`state[1]` 存滑块；`calculator.rt` 用前四格
  存累加器、运算符、输入、有位数；`games.rt` 用前 90 格存棋盘（每格 4 位）。

## 七、加一种控件

完整教程见 [`adding-a-control.md`](adding-a-control.md)。要过**六处**，缺一处就是
「窗口少一块，程序不报错」：

1. `template.antt` 的 `ui` crate（推进流）
2. `SHIM` 里的 `ctl_X`（让自举编译器也发得出来）
3. `Control` enum 的变体
4. `parse` 的 kind 分支
5. `draw` 的绘制
6. `wrap.py` 的 `KINDS` 与 `COUNTER`（还有 `render.py`）
