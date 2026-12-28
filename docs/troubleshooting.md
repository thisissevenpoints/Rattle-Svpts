# 故障排查

英文版本见 [`troubleshooting.en.md`](troubleshooting.en.md)。

按**你看到什么**查。每条都给出原因和解法，以及它出现在哪一轮（`CHANGELOG.md` 的
节号）。

## 一、编译与前端

### `rattlec: ...\antt.exe failed:` 后面什么都没有

**原因**：子进程**崩溃**了。崩溃不写 stderr，而旧版 `run()` 只把 stderr 拼进消息。

**解法**：现在会报退出码。`0xC0000005` 是段错误，不是「拒绝」。

**现状**：`antt nf` 对 `compiler.rt` **曾经**这样。根因是提交粒度（第 25 节），
已修，现在 `bootstrap.py` 全绿。

### `antt.exe failed with code Some(-1073741819)`

**原因**：`0xC0000005` = ACCESS_VIOLATION。`antt nf` 段错误。

**已知的触发**：`compiler.rt`，在 `--memory-limit` ≥ 4 GiB 时；≤ 3 GiB 时它正常报
`ResourceLimit`。这台机器无页面文件、提交空闲 9 GB，而 `antt` 会预留大量提交。

**解法**：
- 加页面文件（最直接）；
- 或者查 `antt` 的分配失败路径；
- 或者减少 `compiler.rt` 的计算量（最不确定）。

### `antt: this text has no closing quote on its line`

**原因**：`template.antt` 的 `ui` crate 里用了**单个** `\n` 分隔函数。`antt` 的
`text "..."` 不跨行，单个 `\n` 被读成真换行，字符串就断在行中。

**解法**：用 `\\n`（两个反斜杠）。`render()` 会把它改写成 `\n`。

### `Parse: expected ')' here, found ']' (note: '[text' was read as one name)`

**原因**：`files` 的写法。`[text` 被读成一个名字。

**解法**：`[` 后要有空格 —— `[ text "ui" ]`；元素之间要有逗号 ——
`[ text "ui", text "basic" ]`。

### `0 declaration(s) admitted ... stopped before the end of the file`

**原因**：上面有一条**更具体**的报错，但它是这条的前一行。

**解法**：往上看一行，找 `Parse:` 或 `NoModule:`。

### `NoModule: ... has no project file`

**原因**：文件不在项目里（`antt-project.json` 在某个上级目录）。

**解法**：把文件放在 `temp/rattlec/src/` 下，或者从项目目录里跑。

### `nothing visible has this name`

**原因**：前端的拒绝**不带位置**。可能是名字拼错、函数没定义、或者少了一个
`fn main() -> u8`。

**解法**：二分。删掉一半，看还报不报。这是唯一可靠的办法。

## 二、窗口

### `rattlec: the window did not build:` 后面跟着编译错误

**原因**：`--gui` 的 `cargo build` 失败。

**解法**：读 cargo 的报错。**注意**：这个检查是后加的 —— 之前构建失败会照样
spawn 上一轮的 `rattle-window.exe`，窗口能开但开的不是当前程序（第 16 节）。

### 窗口开着，但显示的是旧程序

**原因**：同上（构建失败 + spawn 旧 exe）。**已修**。

**解法**：更新到修好之后；如果还在，删 `temp/rattle-window/target/` 重来。

### 窗口里少一块控件，程序不报错

**原因**：加控件时漏了六处之一。**最常见**：容器型控件忘在 `match` 里加空分支
（那是 Rust 报错，不是静默）；真正静默的是 `wrap.py` 的 `COUNTER` 参数顺序错了。

**解法**：
- `python gallery.py` —— 数得到吗？
- `python render.py ...` —— 画出来了吗？
- `$env:RATTLE_WINDOW_LOG = "1"` 开窗口 —— 打印的 37 个数和 `wrap.tally` 一样吗？

### 界面少了一半，什么都不报

**原因**：`hbox` 忘了 `end`（或者多了一个）。壳按 `end` 配对，找不到就一路读到流尾 ——
后面的控件全被吃进那个容器，缩进着画在角落里。

**解法**：`hbox` 和 `end` 的**数量必须相等**。`gallery.py` 数这两个，数目不对就报
`hbox is N, expected M`。

### 抓不到窗口的像素

**原因**：egui 用翻转链的交换链，GDI 的 `CopyFromScreen` 和
`PrintWindow(PW_RENDERFULLCONTENT)` 都只返回**后面的桌面**。

**解法**：
- 要数字：`RATTLE_WINDOW_LOG=1`，窗口打印它解析出的控件数；
- 要图：`python render.py ...`（近似布局）；
- 要真像素：得用 DXGI Desktop Duplication（没做）。

## 三、`wrap.py` 与渲染器

### `gallery.py` 报 `X is N, expected M`

**原因**：`gallery.rt` 里那种控件的数目变了，`WANT` 没跟上。

**解法**：改 `WANT`。数是 `render.py` 打印的那个。

### 数字看着差不多，末尾几个是 0

**原因**：`COUNTER` 的参数顺序或长度错了，解析在中途走错。

**例子**：`mark(x, y, text, rgb)` 写成「先跳 text」，于是 `fill`/`line`/`mark`
都数到了、`canvas_end` 是 0。

**解法**：对着 `parse` 检查 `COUNTER` 的每一支。

### `render.py` 报 `no such file`

**原因**：源文件路径不存在。

**解法**：用绝对路径，或者从仓库根跑：

```powershell
cd D:\simpletasks\anthropic-repos
python rust-backend\selfhost\tools\render.py TestDemos\gallery\gallery.rt out.png
```

## 四、跨文件

### `cannot find value INPUT in this scope` / `cannot find function pick_file`

**原因**：`SHIM` 在 `program.rs`，`SHELL`（窗口）在 `main.rs`，**两个文件**。

**解法**：`SHIM` 里那东西要 `pub`，壳那边写 `program::INPUT` / `program::pick_file()`。

## 五、Rust 编译

### `non-exhaustive patterns: Control::Y not covered`

**原因**：容器型控件（`grid`/`select`/`table`/`canvas`）在 `draw` 的循环开头被
整段跳过，但 `match` 里**也要有一个空分支**。

**解法**：加 `Control::Y(..) => {}`。

### `expected Id, found u32`（egui 的 `data_mut`）

**原因**：`ui.data_mut(|d| d.get_temp::<String>(id))` 里的 `id` 是 `u32`。

**解法**：`egui::Id::new(id)`。

## 六、性能与资源

### `--gui` 要等十分钟

**原因**：每次 `--gui` 跑两遍 `antt nf`（`emit` + `emit_names`）再跑一遍
`cargo build`。`games.rt`（931 行）实测约十分钟。

**解法**：没有。这是**功能正确但不适合当开发循环**。要快速看界面用 `render.py`。

### `bootstrap.py` 曾经停在 `gen 0`

**原因**：见上面第 1 条（`antt nf` 段错误）。

**解法**：不影响其余各步 —— 用旧的 `compiler.exe`，`gallery.py`、`games.py` 等
都能过。要修见 `CHANGELOG.md` 第 23 节。

### `antt nf` 报 `ResourceLimit`

**原因**：`--memory-limit` 不够。

**解法**：调大；但 4 GiB 以上在这台机器上会段错误（见第 1 条）。这是死结，
也是为什么它现在跑不了。
