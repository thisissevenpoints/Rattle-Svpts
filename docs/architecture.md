# 架构

英文版本见 [`architecture.en.md`](architecture.en.md)。

## 一、全局

```
        Rattle 源码 (.rt)
              │
              │  ┌────────────────────────────────────────────────┐
              ├─▶│ rattlec          走真前端                        │
              │  │   AnTT 前端  ──▶ MIR ──▶ Rust 打印器 ──▶ rustc │
              │  │   (AnTT/)         │        (src/Rust.antt)      │
              │  └───────────────────┼─────────────────────────────┘
              │                      │
              │  ┌───────────────────┼─────────────────────────────┐
              └─▶│ compiler.rt       │  自举：用 Rattle 写的编译器 │
                 │   分词 + 逐 token 改写 ────────────────▶ rustc │
                 └────────────────────────────────────────────────┘

        view(state) ──推──▶ 控件流（字节）──▶ egui 壳 ──▶ 原生窗口
        on_click(state, id) ◀── 一个 id
        on_value(state, id, v) ◀── 一个数
        on_key(state, key) ◀── 键的编号
        on_move(state, x, y) ◀── 指针位置
        on_drag(state, x, y) ◀── 画布上的拖动
```

**两条编译管线**（都产出原生二进制），**一条界面管线**（产出窗口）。

## 二、组件

| 组件 | 在哪 | 写在哪 | 做什么 |
|---|---|---|---|
| Rattle | `Rattle/` | 上游 | 语言定义、语义、参考实现 |
| AnTT | `AnTT/` | 上游，本地移植 Windows | 前端：解析、八项检查、MIR |
| 打印器 | `rust-backend/src/Rust.antt` | 本地 | MIR → Rust |
| `rattlec` | `rust-backend/rattlec/` | 本地 | 把上面三步做成一条命令 |
| 自举编译器 | `rust-backend/selfhost/compiler.rt` | 本地 | 用 Rattle 写 Rattle 编译器 |
| 窗口壳 | `rust-backend/rattlec/src/main.rs` 的 `SHELL` | 本地 | 控件流 → egui 窗口 |
| 渲染器 | `rust-backend/selfhost/tools/render.py` | 本地 | 控件流 → PNG（近似布局） |
| 测试程序 | `TestDemos/` | 本地 | 每个一个有真实目的的程序 |

**上游两棵是子树**（Apache-2.0），改动要单独提交并在 `CHANGELOG.md` 记。

## 三、三条管线

### 1. `rattlec input.rt -o out.exe`

```
rattlec ─▶ 写 temp/rattlec/src/Real.antt（程序挂进四个 crate）
        ─▶ antt check        （八项检查）
        ─▶ antt nf --whole all_rust
        ─▶ rustc
        ─▶ out.exe
```

- **输入**：一个 `.rt` 文件。
- **前端**：真的那个（`AnTT/`），所以类型、名字、穷尽性都由它检查。
- **上限**：`antt nf` 默认把输出截断在 1 MiB，所以查 `all_rust` 必须加 `--whole`。
- **模板**：只挂 `core`、`alloc`、`mystd`、`ui` 四个小 crate。真 Rattle 程序用
  `Vec`/`Result`/`String`，这里没有。

### 2. `compiler.exe input.rt -o out.exe "rustc -O out.rs -o out.exe"`

```
compiler.rt ─▶ 读文件
             ─▶ 分词
             ─▶ 逐 token 改写（丢 use、丢 #![...]、sys::x → rattle_x、
                                ui::X → ctl_X、&str → &'static str、fn main → rattle_main）
             ─▶ 写出 shim + 程序 + wrapper
             ─▶ 调那条 rustc 命令
```

- **没有类型检查**。它只查调用点的名字在不在本文件、元数对不对。
- **能编译自己**：`rattlec` 编它，它编它自己，每一代产出的 Rust 逐字节相同。
- **产出比 `rattlec` 大**（它带着整个 shim）。

### 3. `rattlec input.rt --gui`

```
rattlec ─▶ emit（同管线 1）
        ─▶ 写 temp/rattle-window/：Cargo.toml、src/main.rs（壳）、src/program.rs
        ─▶ cargo build --release --offline
        ─▶ spawn target/release/rattle-window.exe
```

- **只有 `rattlec` 有窗口**。自举编译器只产控制台程序。
- **`view(state) -> state`** 推控件流；`on_click`、`on_value`、`on_key`、`on_move`、`on_drag` 收事件。
- **壳是 egui**，用 winit 建窗口、glow/wgpu 画 —— 没有 WebView，没有 HTML。
- **`start()`**（可选）给初始 state。没有它窗口从全 0 开始。

## 四、界面管线

```
程序                      控件流（kind 字节 + 定长参数）          壳
─────────────────────────────────────────────────────────────────────
ui::heading("x")   ──▶   03 <len> x                        ──▶  ui.heading
ui::button("b", 1) ──▶   01 <len> b <u32>                  ──▶  ui.button
ui::grid(9)        ──▶   07 <u32>                          ─┐
ui::cell("7",1,0)  ──▶   08 <len> 7 <u32> <u32>             ├▶ ui::Grid
...（grid 后的连续 cell 都属于它）                        ─┘
ui::canvas(260,120)──▶  1b <u32> <u32>                     ─┐
ui::fill(...)      ──▶  1c <5 u32>                          ├▶ Painter
ui::canvas_end()   ──▶  1f                                                  ─┘
```

- **协议**：见 [`control-stream.md`](control-stream.md)。39 种。
- **`state`**：`[u32; 16]`。程序所有状态都在这里。
- **回调五个**：`on_click`（一个 id）、`on_value`（id 和一个数）、`on_key`（键的编号）、
  `on_move` / `on_drag`（面板坐标）。**都是可选的** —— 程序不提供就不监听。
- **文本输入**：回车时壳把内容写进 `INPUT`，`on_click(id)` 通知；程序用
  `sys::input_len()` / `sys::input_byte(i)` 逐字节读。
- **文件选择器**：同 `INPUT` 通道。

**为什么是控件流而不是直接调 GUI**：Rattle 程序跑在浏览器之外的纯 Rattle 环境里，
它不能调 Win32。控件流是唯一能跨两条管线（`rattlec` 与自举）的接口。

## 五、验证结构

每个组件有一条**独立的**检查路径：

| 组件 | 怎么验 |
|---|---|
| 转译器 | `run_tests.py`（16 个 MIR 程序）、`verify.py`（五道门含 Miri）、`matrix/`（38 个） |
| `rattlec` | `compiler.rt` 能被它编、产出能跑 |
| 自举编译器 | 编译自己，逐字节相同；`corpus.py` 拿 720 个文件撞 |
| 控件流 | `wrap.tally`（Python 数）对 `RATTLE_WINDOW_LOG`（Rust 数） |
| 界面布局 | `render.py` 把流画成 PNG |
| 算法 | 另一套算法对拍（`crosscheck.py`、`keys.py`） |

**这条规则是从错误里来的**：`mahjong` 曾被断定有打印器缺陷，三处都错
（`CHANGELOG.md` 第 6 节）。

## 六、已知缺口

1. **`antt nf` 对 `compiler.rt` 段错误**（`0xC0000005`）。这台机器无页面文件、
   提交空闲 9 GB。**已修**：`antt-platform` 的 `CHUNK` 从 4 MB 降到 1 MB，
   `bootstrap.py` 现在全绿。见 `CHANGELOG.md` 第 25 节。
2. **真库放不下**：`antt nf` 跑完整 `core` 耗尽 commit 内存。
3. **自举编译器没有类型和名字解析**：语料 558 个文件编不过。
4. **`rattlec` 的模板只有四个 crate**。
5. **指针不能走**（`Mir.further` 的边界契约），所以参数按索引读。
