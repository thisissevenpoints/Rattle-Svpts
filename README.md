# anthropic-repos

Rattle / AnTT / x86-model 的本地开发环境（Windows 工作副本）。

## 上游实况

这三个项目**上游并不是三个独立仓库**，而是同一个 monorepo 的三个顶层目录：

```
https://github.com/anthropics/rattle
├── rattle/       Rattle 语言：编译器、程序逻辑、标准库、示例
├── antt/         AnTT：依赖类型理论与证明助手
├── x86-model/    x86 处理器与 Linux 进程的形式化模型（Lean + AnTT）
└── skills/       配套 agent skills
```

本目录按“三个项目各一个文件夹”的方式拆开存放，每个文件夹都是**独立的 git 仓库**（`upstream` 指向 anthropics/rattle），便于单独用编辑器/工具打开。

```
anthropic-repos/
├── Rattle/         rattle/ 的内容      git repo, 33 725 files
├── AnTT/           antt/ 的内容        git repo, 24 028 files
├── x86-model/      x86-model/ 的内容   git repo,  1 384 files
├── rust-backend/   新增：MIR → Rust 转译器   git repo
├── skills/         上游 skills/（未纳入 git）
├── tools/extract_tarball.py   解包脚本（处理 Windows 非法文件名/符号链接）
├── sync.ps1                   重新拉取上游并覆盖三个项目
├── UPSTREAM-README.md         上游 monorepo 根 README（项目总览）
├── UPSTREAM-AGENTS.md         上游 AGENTS.md
├── LOCAL-CHANGES.md           本地相对上游的全部改动（修复、取舍、未解决）
├── LICENSE / NOTICE           上游 Apache-2.0 许可
└── README.md                  本文件
```

上游提交：`3237c1496bb7566637d2bacf51c67d8c984d4e56`（main，2026-12-18）。
每个仓库的初始提交信息里都记录了这个 SHA。

## 重要：三个项目并不完全独立

`Rattle/antt/lib` 和 `Rattle/antt/port` 是指向 `../AnTT/lib`、`../AnTT/port` 的 **NTFS junction**（上游用符号链接）。
所以 **Rattle 依赖同级的 AnTT 文件夹**，不要单独搬走 AnTT。

另外两个 junction 在 AnTT 内部：

```
AnTT/mathlib/src                  -> AnTT/mathlib/third_party/mathlib/src
AnTT/mathlib/tools/port/base/ov   -> AnTT/mathlib/third_party/mathlib/overrides
```

这三个路径已写进各自的 `.git/info/exclude`（本地忽略，不改动上游文件），
否则 git 会把 junction 里的内容重复纳入索引。

## Windows 上的两处必要改动

上游仓库里有 Windows 无法直接创建的文件名，解包时已处理：

| 上游路径 | 本地路径 | 原因 |
|---|---|---|
| `antt/crates/antt-refiner/src/con.rs` | 同名（用 `\\?\` 长路径创建） | `CON` 是 DOS 设备名 |
| `antt/mathlib/third_party/mathlib/src/Names/Con.antt` | 同名（同上） | 同上 |
| `antt/.../Cubical.Hits.Pushout.Properties/pushout_iso*.antt` | `pushout_iso_.antt` | `*` 非法字符 |

两个 `con.rs` / `Con.antt` 保留原名，靠 `\\?\` 前缀创建；因此**不要用普通资源管理器/旧工具去删改它们**，
并且各仓库已设 `core.protectNTFS=false`，否则 git 无法 checkout。
`pushout_iso*.antt` 改名后，若 Agda 侧按模块名引用会报找不到——这是唯一一处内容级偏离。

## Windows 移植：AnTT 已经能跑

`AnTT/` 已经移植到 `x86_64-pc-windows-msvc`（见 `AnTT/WINDOWS.md`）：新增 `crates/antt-platform`
把平台调用收在一处，Windows 侧用 Win32 实现，其余代码只把 `libc::` 换成 `antt_platform::`。
`antt check` 在 Windows 上已通过 AnTT 标准库（85 模块 / 2178 声明）和 Rattle 的整个逻辑层
（`logic/contracts` 909 模块 / 17377 声明，0 rejected）。

```powershell
cd D:\simpletasks\anthropic-repos\AnTT
.\build-windows.ps1
.\target\debug\antt.exe check --no-cache lib
```

Rattle 编译器本身仍然只能在 Linux 上构建（后端产出 x86-64 Linux ELF、裸 syscall），那部分走 WSL2。

## Rattle → Rust → 原生二进制

`rust-backend/` 是一条 transpile 路线：Rattle 源码 →（reference 前端，AnTT）→ MIR →（`src/Rust.antt`）→ Rust → rustc → 原生 exe。

```powershell
cd D:\simpletasks\anthropic-repos
ust-backend
python run_tests.py                 # 16 个 MIR 用例
python verify.py                    # 9 个程序 × 5 道门（含 Miri）
cd matrix; python run.py            # 38 个特性用例
python real.py 'fn main() -> u8 { 42 }'
```

**当前状态：MIR 16/16，verify 9/9，matrix 38/38，全绿。** 详见 `rust-backend/README.md`
与 `LOCAL-CHANGES.md`（本地相对上游的全部改动清单）。

已跑通：整数各宽度、算术、位运算、比较、`if`/`while`/嵌套循环/`break`、整数与枚举 `match`、
函数、调用、递归、结构体（字段/参数/方法）、裸指针、cast、元组、数组、闭包、`for` 区间迭代，
以及两个库类型 `Box` 和 `Vec`（走 trait）。`matrix` 的 `combined` 用例把 16 类特性放进一个程序，
端到端通过。

尚未支持：真实标准库（commit 内存 + `macro_type`）、字段提到自身参数的泛型类型、
runtime（syscall 映射到 std）、`dyn`/coroutine/SIMD/atomic、函数指针；证明按设计被擦掉。

## 构建前提（都还没装）

三个项目**都需要 x86-64 Linux**，Windows 上只能读代码，不能真正构建：

| 项目 | 构建系统 | 需要 |
|---|---|---|
| Rattle | Bazel（`.bazelversion` = 9.3.1，需 Bazelisk 命名为 `bazel`） | x86-64 Linux + AVX2、16 GiB 内存、约 10 GB 磁盘、gcc、rustup；从源码 bootstrap 需 4–6 小时 / 32 GiB |
| AnTT | Cargo（`rust-toolchain.toml` = nightly-2026-08-15） | Rust + `x86_64-unknown-linux-musl` target |
| x86-model | Lean / Lake（`lean-toolchain` = leanprover/lean4:v4.33.1，用 elan） | `ANTT_HOME` 指向 AnTT；`x86-run` 需 Linux 6.7+ 与 C 编译器 |

本机（`D:\simpletasks\SwiftWindows` 那套 Swift 环境）与这些无关；要跑起来建议开 WSL2，
把 `anthropic-repos` 放到 Linux 文件系统里（不要放在 `/mnt/d`，junction 和符号链接会出问题）。

## 更新

```powershell
cd D:\simpletasks\anthropic-repos
.\sync.ps1
```

脚本会重新下载上游 tarball（优先走 `gh-proxy.com` 镜像，失败回落到 codeload），
用 `tools\extract_tarball.py` 解包，再用 robocopy 覆盖三个项目（保留各自 `.git`），
最后重建上面那 4 个 junction。

## 备注

- 上游 README 明确写着：research preview，未维护、不接受贡献、未做安全审计。
- 本目录的 git 历史是**单个 squashed 提交**（不是上游完整历史），因为上游是 monorepo，
  无法用浅克隆直接拆出三个独立历史。要完整历史请直接 `git clone https://github.com/anthropics/rattle`。
