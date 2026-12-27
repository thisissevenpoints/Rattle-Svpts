# 工作台 —— 一个用 Rattle 写的 GuiEnv

整个程序是 Rattle，约 120 行。

英文版本见 [`README.en.md`](README.en.md)。一个 `main`，一个 `view`，一个 `on_click`，加
三个系统调用。

它做的是 `GuiEnv/`（Rust 那版）的核心：列出条目、选中、按运行、看输出。
**向听器不在这里** —— 那是 `TestDemos/mahjong` 的事。

```powershell
cd TestDemos\guienv; python build.py        # 产物 temp/guienv/guienv.exe
cd TestDemos\guienv; python build.py --gui  # 开一个原生窗口
```

窗口只有 `rattlec` 有，所以 `--gui` 走它。`guienv.rt` 有 `view` 与 `on_click`：
窗口里列出条目、选中、按运行，而运行会真的执行 `run_tests.py` 并把输出读回来 ——
“输出”面板是活的。

## 为什么默认用自举编译器

`build.py` 默认用自举编译器：它是这个项目自己的编译器。`rattlec` 也能编这个程序
（`--whole` 关掉了 `antt nf` 的 1 MiB 截断，实测产物 126976 字节），两条路都通；
`--gui` 只能走 `rattlec`，因为只有它有窗口。

这和 `games` 一样 —— 两个真程序现在两条路都能编，自举编译器不再是“唯一能编它们
的工具”，而是主力路径。

## 条目

九项，前三项是组件说明（不可运行），后六项是可运行的套件：

| # | 条目 | 命令 |
|---|---|---|
| 1 | Rattle —— 语言本身 | *(无)* |
| 2 | AnTT —— 前端与证明助手 | *(无)* |
| 3 | rust-backend —— MIR 到 Rust 的转译器 | *(无)* |
| 4 | MIR 语料 | `cd rust-backend && python run_tests.py` |
| 5 | 五道门 | `cd rust-backend && python verify.py` |
| 6 | 特性矩阵 | `cd rust-backend/matrix && python run.py` |
| 7 | 自举编译器 | `cd rust-backend/selfhost/tools && python bootstrap.py` |
| 8 | 麻将 | `cd TestDemos/mahjong && python build.py && python checks/crosscheck.py` |
| 9 | 象棋与国际象棋 | `cd TestDemos/games && python build.py` |

## 状态

`state` 是 `[u32; 16]`，但这里只用两个：

| 下标 | 是什么 |
|---|---|
| 0 | 选中的条目（0 表示没选，1..9 是条目） |
| 1 | 运行过哪个（0 表示没运行过） |

比 `games` 简单，因为不需要棋盘。

## 三个新系统调用

GuiEnv 需要执行命令，而 Rattle 原来没有这个能力。加了三个：

| 名字 | 做什么 |
|---|---|
| `rattle_run(cmd: &str)` | 执行一条命令，把输出按行存起来 |
| `rattle_run_lines() -> usize` | 存了多少行 |
| `rattle_run_push(i)` | 把第 `i` 行**直接推进控件流** |

第三个是关键。Rattle 程序**不能构造字符串** —— `&str` 只能从字面量来，不能拼接、
不能切片。所以「读一行、交给 `ui::text`」这条路走不通。

改成让 shim 自己把行推入控件流（`kind 0` + 长度 + 字节），Rattle 侧只需要说
「推第 `i` 行」。

`rattle_run` 从**仓库根**执行命令：它从可执行文件往上找 `CHANGELOG.md` 或
`.git`，找到就 `cd` 过去。这样无论从哪个目录启动都对。

## 布局的退化

Rust 那版是**左树右面板**。`ui::` 的控件流是纯线性的，没有分栏，所以这版是
上下排列：

```
工作台
选一项，按运行。
[条目 1] [条目 2] ... [条目 9]
（选中后）
  条目标题
  说明
  [运行]
（运行后）
  输出
  第 1 行
  第 2 行
  ...
```

功能等价，布局朴素。要保住分栏，得给协议加一个 `columns` 控件。

## 输出只留最后 14 行

`view` 里 `if n > 14 { n - 14 }`，只显示最后 14 行。否则 `bootstrap.py` 那种
几十行的输出会把窗口刷满。

## 验证

`rust-backend/selfhost/tools/guienv.py` 编译它，检查三件事：

```
guienv unselected  text=2 heading=1 button=9 value=0
guienv run         lines=21
guienv selected    text=2 heading=2 button=10 value=0
```

- **未选**：一个标题、一行说明、九个条目按钮、一行「选一项」
- **运行**：条目 4 是 MIR 语料，跑完 `run_tests.py` 返回 21 行 —— 命令**真的执行了**
- **选中**：九个条目 + 一个运行按钮，标题和说明各一个

`lines=21` 是这条链上最硬的证据：它证明 `rattle_run` 执行了 `sh`，`sh` 跑了
`python`，`python` 跑了 `run_tests.py`，输出被读回来，再被推进控件流。

## 没做的

- 没有分栏（上面说了）
- 输出不滚动，只看得到最后 14 行
- 没有「清屏」
- 条目是硬编码的，不读文件系统

## 相关

- `GuiEnv/` —— Rust 那版，有分栏和图形化向听面板
- `TestDemos/mahjong/` —— 向听器本身
- `rust-backend/selfhost/` —— 自举编译器
