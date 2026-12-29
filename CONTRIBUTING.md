# 贡献指南

英文版本见 [`CONTRIBUTING.en.md`](CONTRIBUTING.en.md)。

这个仓库不是一条命令能跑起来的项目：它把 **Rattle**（一门语言）、**AnTT**
（那门语言的参考前端）、一个 **MIR → Rust 转译器**、一个**用 Rattle 写的编译器**、
和一套**原生图形界面**接在一起。接手前请先读 [`README.md`](README.md) 的
「上游实况」，知道哪些是上游的、哪些是本地的。

## 一、环境

四样东西，缺一样就在某一步停住：

| 需要什么 | 版本 | 缺了会怎样 |
|---|---|---|
| Rust 工具链 | stable（`x86_64-pc-windows-msvc`） | `rustc` 不存在，转译器出不了产物 |
| `antt.exe` | 由 `AnTT/` 编出，在 `temp/antt/debug/` | 所有 Rattle 源码都过不了前端 |
| Python | 3.10（`python` 在 PATH 上） | 所有 `*.py` 驱动脚本都跑不了 |
| `cargo` 的离线缓存 | 含 `eframe`、`egui` | `--gui` 编窗口时 `--offline` 失败 |
| **内存** | **16 GB**（`rattlec --gui` 峰值约 9 GB） | 更低时 `antt nf` 报 `out of committed memory`（不再是段错误） |

`antt.exe` 的构建：

```powershell
cd AnTT
cargo build -p antt
```

它在 `temp/antt/debug/antt.exe`（`AnTT/.cargo/config.toml` 把 `target-dir` 指到了
仓库根的 `temp/`）。

**网络**：`git` 走 `http://127.0.0.1:7897` 代理（见 `~/.gitconfig`）。`cargo`
用 `--offline`，所以第一次之后不需要网。

## 二、目录

```
anthropic-repos/
├── Rattle/          上游：语言定义与参考实现（子树）
├── AnTT/            上游：Rattle 的参考前端，已移植 Windows（子树）
├── rust-backend/    本地：MIR → Rust 转译器
│   ├── src/Rust.antt        打印器，用 AnTT 写
│   ├── real.py              一个程序跑完全流程
│   ├── rattlec/             同一条链路做成一条命令
│   └── selfhost/            用 Rattle 写的 Rattle 编译器
├── TestDemos/       测试子项目（每个一个有真实目的的程序）
├── GuiEnv/          用 Rust 写的那个窗口
├── temp/            所有构建产物（不入库）
└── CHANGELOG.md     本地相对上游的全部改动
```

**哪些不是本仓库的**：`Rattle/`、`AnTT/` 是上游子树（Apache-2.0）。改它们要单独
提交，并在 `CHANGELOG.md` 里记一笔 —— 那里有一张表列着对前端的每一处修复。

## 三、构建与验证

**前端与转译器**：

```powershell
cd AnTT; cargo build -p antt
cd ..\rust-backend
python run_tests.py        # MIR 语料：16 个手写程序，每个都要打印出期望值
python verify.py           # 9 个程序过五道门，含 Miri
cd matrix; python run.py   # 38 个特性用例
```

**自举编译器**：

```powershell
cd ..\selfhost\tools
python bootstrap.py        # 一条命令跑完全部检查
```

它会打印每一阶段的结果。**现在全绿**（`gen 0` 曾停在 `antt nf` 段错误 ——
根因是提交粒度，见 `CHANGELOG.md` 第 25 节，已修）。

**单独跑某一项**：

```powershell
python generations.py 5     # 跨代稳定性
python corpus.py            # 720 个 Rattle 文件的覆盖率
python gui.py               # 麻将 GUI 的控件流
python gallery.py           # 控件陈列室：39 种控件
python calculator.py        # 计算器：控件流 + 7 条按键序列
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png
```

**测试子项目**：

```powershell
cd TestDemos\mahjong;    python build.py; python checks\crosscheck.py
cd TestDemos\games;      python build.py
cd TestDemos\gallery;    python build.py --gui
```

## 四、改了之后要重建什么

这个仓库里有三个「**改了源文件，但产物不会自己变**」的机制叠在一起。任何一处改动走错一步，
症状都是「明明改了却不生效」，或者更糟 —— 一份坏掉的产物被悄悄写回磁盘。

至少踩过两次：一次是改了 `rattlec/template.antt` 没有重编 `rattlec`，一次是以为生成器能跑。

| 你改了 | 必须做 | 为什么 |
|---|---|---|
| `rattlec/template.antt` | 重编 `rattlec`（**debug 和 release 都要**） | `include_str!` 把模板烘进二进制。改了源文件不重编，跑的还是旧模板，而且它会把它写进 `src/Real.antt` |
| `rattlec/src/main.rs` 的 `SHIM` | 跑 `tools/gen_shim.py`，再重建 `compiler.exe` | `SHIM_TEXT` 是从 `SHIM` 生成到 `compiler.rt` 里的字符串，两边靠 `gen_shim.py` 同步 |
| `real.py` 的 `TEMPLATE` | 跑 `python real.py 'fn main() -> u8 { 42 }'` | `src/Real.antt` 是**生成物**（`.gitignore` 里），由这份模板加上一个源程序写成。模板改了不重新生成，驱动文件就是旧的 |
| `selfhost/compiler.rt` | 用 `rattlec` 重建 `compiler.exe` | 自举编译器的源码变了，产物要跟着变 |

### 顺序也有关系

改 `SHIM` 和改 `template.antt` 会**级联**：`SHIM` 变了要 `gen_shim.py` → `compiler.rt` 变了要重建
`compiler.exe`。反过来说，**只重建其中一步，剩下的还是旧的**。

### 怎么确认改动了真的生效

不要只看命令的退出码：

```bash
# 模板真的进了二进制吗
grep -c '你新加的名字' rust-backend/rattlec/template.antt
grep -c '你新加的名字' rust-backend/temp/rattlec/program.rs   # 生成出来的

# 驱动文件被重写过吗（它的时间戳应该比模板新）
ls -l --time-style=+%H:%M:%S rust-backend/src/Real.antt

# 生成的系统调用原语在 shim 里吗
grep -c 'rattle_你新加的名字' rust-backend/selfhost/compiler.rt
```

### 加一个新的 `sys::` 原语要动三处

`sys::` 的原语（`write`、`arg_byte`、`loaded_byte`…）不是一个函数，是**三份拷贝**：

| 改哪里 | 是什么 | 要不要重编 |
|---|---|---|
| `rattlec/template.antt` 的 `sys` 条目 | 声明：`#[system_call = "rattle_x"] pub unsafe fn x(..);` | **要**，`include_str!`，debug + release |
| `Rattle/reference/src/Encoding/Lang.antt` 的名单 | 参考前端接受的调用名（约 34 个） | **不用**，运行时读 |
| `rattlec/src/main.rs` 的 `SHIM` | 实现：`rattle_x` 本身 | `gen_shim.py` + 重建 `compiler.exe` |

**三处少任何一处，症状完全一样**：`error[E0425]: cannot find function f000000000000000000NN`。
报错不告诉你缺的是哪一处，所以照这张表逐项确认。

这条的来历：`rattle_loaded_module` 少了**第二处**（`Lang.antt` 的名单），于是 `intrinsic_of`
查不到它，`Lowering.antt` 的 `none` 分支发出一个普通函数调用。为此排查了四轮 ——
签名、返回类型、位置、后端 `routine_id` 全都不是门，因为**只有名字是门**。

注意 `Rattle/compiler/resolve/src/headers/function.rt` **不是**这条路：那是 Rust 编译器的
前端，`rattlec` 跑的是 `Rattle/reference`。两边都有 `system_call` 这个词，只有后者有名单。

### 一条经验

**生成物在 `.gitignore` 里**（`src/Real.antt` 就是）。它坏了 `git checkout` 救不回来，
只能靠生成器重新生成。所以在改模板之前，先确认生成器能跑：

```bash
cd rust-backend && python real.py 'fn main() -> u8 { 42 }'
# 应该打印 main = 42
```

它跑不起来（比如缺 `import os`）的时候，你改的所有模板都不会生效，而且症状是「找不到某个定义」。


## 五、改动一条规则

**每一条改动都要有第二条路径能验证它。**

这不是风格，是这个项目踩出来的。`mahjong` 曾被断定有打印器缺陷，证据看着很硬，
三处都错（`CHANGELOG.md` 第 6 节）。只有另一条算法路径能证伪。

具体做法：

| 改什么 | 第二条路径是什么 |
|---|---|
| MIR → Rust 的映射 | `verify.py` 的 Miri 门 + unsafe 计数 |
| 自举编译器的分词/改写 | `wrap.tally`（Python）与 `RATTLE_WINDOW_LOG`（Rust）对拍 |
| 控件 | `wrap.tally` 数流，渲染器画图，窗口打印它解析出的数 |
| 走法/向听 | 另一套算法（`checks/crosscheck.py`、`checks/keys.py`） |

**验证不了的东西要写在文档里**，不要装作验过。`CHANGELOG.md` 的「还没解决的」
列着九条，包括 `antt nf` 现在会段错误。

## 六、加一个控件

要过六处，缺一处就是「窗口少一块，程序不报错」。

完整教程见 [`docs/adding-a-control.md`](docs/adding-a-control.md)；
协议本身见 [`docs/control-stream.md`](docs/control-stream.md)。

### 移动仓库之后

`rust-backend/miri/target` 是一个 **junction**（指向 `temp/rust-backend/miri`），
因为 `cargo miri` 的 runner 把 `<workspace>/target` 写死了。

**junction 存的是绝对路径** —— `mklink /J` 会把相对路径解析成绝对再存，没有相对形式。
所以**移动仓库会让它断掉**，`cargo miri` 会写到一个不存在的地方。

移动之后跑一次：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File dev/repair-links.ps1
```

它按当前仓库位置重算目标，删掉旧链接再重建。可以反复跑。

## 七、代码风格

- **Rust**：`cargo fmt` 的默认风格。注释用 `//`，**解释为什么**，不解释做了什么。
- **Rattle**（`.rt`）：`//` 注释。**每个函数前面写它在算什么**，特别是算法
  （`games.rt` 的 `gen_all`、`mahjong.rt` 的向听）。
- **AnTT**（`.antt`）：`--` 注释。
- **Python**：驱动脚本都是 `main()` + `if __name__ == "__main__"`，错误用
  `raise SystemExit("人话")`。
- **文档**：中英双语，英文加 `.en.md`。中文为主，英文是译文，不是摘要。

## 八、提交

- **一个提交做一件事**。`CHANGELOG.md` 里每个提交都有独立的理由。
- **提交信息**：小写开头，说**为什么**。例：

  ```
  gui: a canvas, table column widths, and a file picker
  ```

- **文档跟着代码走**：改了行为就改 `CHANGELOG.md`、相关 `README`、和
  `docs/`。三者不一致是这个项目目前最大的风险。
- **不提交 `temp/`**（`.gitignore` 已忽略）。

## 九、已知会挡住你的事

1. **内存**：`bootstrap.py` 的全量 elaboration 要 ~9 GB 提交。这台机器无页面文件，
   可用提交接近上限。**`antt nf` 现在够用**（`CHUNK` 1 MB 之后），但程序更大时
   会报 `out of committed memory`（已修成优雅退出，不再是段错误）。细节见
   `CHANGELOG.md` 第 25 节。
2. **真实标准库放不下**（`antt nf` 跑完整 `core` 会耗尽 commit 内存）。这是
   为什么 `rattlec` 的模板只挂了四个小 crate。
3. **自举编译器没有类型和名字解析**。语料里 558 个文件编不过，原因都在这三样
   之一，不是分词问题。

这三条都不会因为你的改动而消失，除非你专门去修它们。
