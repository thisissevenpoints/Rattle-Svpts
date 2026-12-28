# Rattle-Svpts

中文原文。英文版本见 [`README.en.md`](README.en.md)。

[`anthropics/rattle`](https://github.com/anthropics/rattle) 的 fork（上游
`3237c1496bb7566637d2bacf51c67d8c984d4e56`）。fork 只是标明来源；本库的内容按**本地工作副本的形式**
组织，不看上游的 monorepo 布局。

本地相对上游的全部改动（AnTT 的 Windows 移植、8 个修复、新增的 `rust-backend/`、
`rattlec` 与自举编译器 `selfhost/`）逐条记在
[`CHANGELOG.md`](CHANGELOG.md)。四个项目各自的提交历史都保留在本库中。

## 文档

按**要做什么**查：

| 文档 | 什么时候读 |
|---|---|
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | **要改代码**：环境、构建、验证、提交规矩、已知会挡住你的事 |
| [`docs/architecture.md`](docs/architecture.md) | **想理解整体**：五个组件、三条管线、验证结构 |
| [`docs/control-stream.md`](docs/control-stream.md) | **要加控件或调界面**：39 种控件的协议、容器规则、事件 |
| [`docs/adding-a-control.md`](docs/adding-a-control.md) | **真要加控件**：六处改动的教程 + 自查表 |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | **卡住了**：症状 → 原因 → 解法 |
| [`ROADMAP.md`](ROADMAP.md) | **想知道方向**：哪里不完整、哪些值得做、哪些不值得 |
| [`CHANGELOG.md`](CHANGELOG.md) | 本地相对上游改了什么（逐条，23 节） |
| [`rust-backend/README.md`](rust-backend/README.md) | 转译器的实现：发射器、验证链、与上游的差别 |
| [`rust-backend/selfhost/README.md`](rust-backend/selfhost/README.md) | 自举编译器的实现：分词、改写、系统调用 |
| [`TestDemos/README.md`](TestDemos/README.md) | 测试子项目：每个有真实目的的程序 |

```
Rattle-Svpts/
├── Rattle/         rattle/ 的内容      （上游子树 + 本地修复）
├── AnTT/           antt/ 的内容        （上游子树 + Windows 移植 + 本地修复）
├── rust-backend/   新增：MIR → Rust 转译器，以及用 Rattle 写的自举编译器 selfhost/
├── GuiEnv/         新增：原生窗口（egui），这套环境的图形界面
├── TestDemos/      测试子项目（每个一个目录，与组件平级）
│   ├── mahjong/        日麻向听检测器（整个程序都是 Rattle）
│   ├── games/          中国象棋与国际象棋，带电脑对手
│   ├── guienv/         工作台
│   ├── gallery/        控件陈列室（39 种控件各一份）
│   └── calculator/     计算器
├── DevTools/       工具脚本（上游解包、同步）
├── skills/         上游 skills/
├── temp/           编译结果与中间产物（不入库，.gitignore 忽略）
├── Legacy/         上游遗产：根 README / AGENTS / NOTICE，以及 x86-model/
│   └── x86-model/      x86-model/ 的内容（上游子树，Lean + AnTT 的 x86 与 Linux 模型）
├── CHANGELOG.md    本地相对上游的全部改动
└── LICENSE         上游 Apache-2.0 许可
```

`DevTools/` 与 `TestDemos/` 是这次整理的产物：工具脚本不再散落在各组件根
（`sync.ps1` 从顶层移入 `DevTools/`，一次性诊断脚本用完即删，不入库），
测试子项目不再塞进 `rust-backend/`（`mahjong/` 移到 `TestDemos/`，与四个组件平级）。

## temp/ —— 编译结果与中间产物

所有构建产物都集中在库根的 `temp/`，源码树里不留：

| 位置 | 内容 |
|---|---|
| `temp/antt/` | AnTT 的 cargo 产物（`antt.exe` 在 `temp/antt/debug/`）。由 `AnTT/.cargo/config.toml` 的 `target-dir` 指定 |
| `temp/rattle/` | Rattle 的 x86 构建树（尚未构建过，空） |
| `temp/mahjong/` | `TestDemos/mahjong` 的产物（`mahjong.exe`、`main.rs`） |
| `temp/gallery/` | `TestDemos/gallery` 的产物 |
| `temp/calculator/` | `TestDemos/calculator` 的产物 |
| `temp/rattle-window/` | `--gui` 编出来的窗口项目（`cargo build` 的产物） |
| `temp/rust-backend/out/` | `real.py` / `verify.py` / `run_tests.py` / `matrix/run.py` 生成的 `.rs` 与 `.exe` |
| `temp/rust-backend/miri/` | Miri 的构建产物。`rust-backend/miri/target` 是指向这里的 junction，因为 cargo-miri 的 runner 把依赖写死在 `<workspace>/target` |

`temp/` 整目录被 `.gitignore` 忽略。

## 快速开始

从零到第一个原生窗口。第一步最慢（`antt` 要编），其余都是秒级。

```powershell
# 1. 前端（只需一次）
cd AnTT; cargo build -p antt

# 2. 转译器（只需一次）
cd ..\rust-backend\rattlec; cargo build --release --offline

# 3. 一个原生窗口
cd ..\..\TestDemos\gallery; python build.py --gui
```

**窗口里能看到 39 种控件，就说明整条链是通的**：Rattle 源码 → AnTT 前端 → MIR →
Rust → rustc → exe，以及控件流 → egui 壳。

只要一张图（不开窗口）：

```powershell
cd rust-backend\selfhost\tools
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png
```

只要命令行程序：

```powershell
cd TestDemos\games; python build.py     # 中国象棋与国际象棋
cd TestDemos\mahjong; python build.py; python checks\crosscheck.py   # 日麻向听
```

## 跑 rust-backend

```powershell
cd rust-backend
python run_tests.py       # 16/16   MIR 语料
python verify.py          # 9/9     五道门，含 Miri
cd matrix; python run.py  # 38/38   每个特性一个程序
```

或者用 `rattlec`，一条命令从源码到 exe：

```powershell
cd rust-backend/rattlec; cargo build --offline
cd ..\selfhost\tools; python bootstrap.py
rattlec.exe input.rt -o output.exe
```

`bootstrap.py` 现在全绿，包括 stage 2 的不动点检查（见 `CHANGELOG.md` 第 32 节，
和 `rust-backend/selfhost/CORPUS.md`）。`rattlec input.rt -o output.exe` 也不受影响。

它需要 `antt.exe`（从 `AnTT` 构建）和 `rustc`。中间文件写在输出旁边的 `build/`
（AnTT 项目、生成的 Rust），挂载路径用绝对路径写在 `build/src/antt-project.json`。

## 自举编译器

`rust-backend/selfhost/` 里是 `compiler.rt`：一个用 Rattle 写的 Rattle 编译器。它直接产出
原生二进制（自己写完整的 `.rs`、自己调 rustc，不经过 Python），能编译自己，而且第一代之后
每一代产出的 Rust 都逐字节相同。文档在
[`rust-backend/selfhost/README.md`](rust-backend/selfhost/README.md)
（[英文](rust-backend/selfhost/README.en.md)）。

```powershell
cd rust-backend/selfhost/tools; python bootstrap.py
```

## 跑 TestDemos

两个真实程序，各自构建：

```powershell
cd TestDemos\mahjong;    python build.py; python checks\crosscheck.py   # 23/23
cd TestDemos\games;      python build.py                                 # 中国象棋 + 国际象棋
cd TestDemos\gallery;    python build.py --gui                            # 控件陈列室
cd TestDemos\calculator; python build.py --gui                            # 计算器
```

`mahjong` 是日麻向听检测器，`games` 是中国象棋与国际象棋（带电脑对手，走法生成
和极小化极大都在 Rattle 里），`gallery` 是控件陈列室，`calculator` 是计算器。
见 [`TestDemos/README.md`](TestDemos/README.md)。

## 图形界面

`GuiEnv` 是一个原生窗口（egui/eframe），把这套环境放进一个界面：

```powershell
cd GuiEnv; cargo build --release --offline
.\target\release\guienv.exe
```

左边目录树，右边选中项的说明和运行入口。选中 `mahjong` 时是图形化向听面板
（点牌加入手牌，显示向听），其算法是**独立实现**，与 Rattle 检测器互相印证。

任何一个 `TestDemos/` 下的程序都能直接开窗口，不用进 `GuiEnv`：

```powershell
cd TestDemos\mahjong;    python build.py --gui     # 向听面板（mahjong_gui.rt）
cd TestDemos\games;      python build.py --gui     # 棋盘
cd TestDemos\guienv;     python build.py --gui     # 工作台
cd TestDemos\gallery;    python build.py --gui     # 39 种控件
cd TestDemos\calculator; python build.py --gui     # 键盘与显示
```

`--gui` 会把程序翻成 Rust，在 `temp/rattle-window/` 编一个 egui 壳并打开它。
控件的字节流是 `ui::` 函数推的，shell 按 kind 字节解析；`RATTLE_WINDOW_LOG=1`
会让窗口打印它解析出的控件数目，与 `wrap.tally` 在 Python 侧数的逐位相同。

### 不开窗口看效果：渲染器

egui 窗口的像素在这台机器上抓不到：它走翻转链的交换链，GDI 的 `CopyFromScreen`
和 `PrintWindow(PW_RENDERFULLCONTENT)` 都只拿到后面的桌面。所以要「看效果」
而不开窗口，用渲染器：

```powershell
cd rust-backend\selfhost\tools
python render.py ..\..\TestDemos\games\games.rt games.png
```

它用自举编译器编程序、跑一个把 `ui_take()` 写到文件的 harness，用和 `wrap.tally`
同一张 kind 表解析，再按 shell 的宽度（820）、shell 的颜色、shell 的布局画成
PNG。**真的是字节，画的是近似** —— 够看清一个程序长什么样，而且确定、可重复。

实测五个样例（PIL 统计像素）：

| 程序 | 尺寸 | 内容 |
|---|---|---|
| `gallery` | 820×2474 | 39 种控件 |
| `games` | 820×490 | 90 格棋盘：浅 55125 + 深 55125 = 45 格 × 35×35 各一 |
| `calculator` | 820×542 | 16 格键盘 |
| `guienv` | 820×448 | 9 个按钮 |
| `mahjong_gui` | 820×286 | 34 张牌 |

## 上游实况（背景）

上游并不是三个独立仓库，而是同一个 monorepo 的三个顶层目录：

```
https://github.com/anthropics/rattle
├── rattle/       Rattle 语言：编译器、程序逻辑、标准库、示例
├── antt/         AnTT：依赖类型理论与证明助手
├── x86-model/    x86 处理器与 Linux 进程的形式化模型（Lean + AnTT）
└── skills/       配套 agent skills
```

本库把三个项目按“各一个文件夹”的方式分开存放（目录名沿用本地工作副本的大写形式），
并叠上本地改动。四个项目的提交历史都在，最底下的三个提交是上游子树导入。
