# Rattle-Svpts

[`anthropics/rattle`](https://github.com/anthropics/rattle) 的 fork（上游
`3237c1496bb7566637d2bacf51c67d8c984d4e56`）。fork 只是标明来源；本库的内容按**本地工作副本的形式**
组织，不看上游的 monorepo 布局。

本地相对上游的全部改动（AnTT 的 Windows 移植、8 个修复、新增的 `rust-backend/`）逐条记在
[`LOCAL-CHANGES.md`](LOCAL-CHANGES.md)。四个项目各自的提交历史都保留在本库中。

```
Rattle-Svpts/
├── Rattle/         rattle/ 的内容      （上游子树 + 本地修复）
├── AnTT/           antt/ 的内容        （上游子树 + Windows 移植 + 本地修复）
├── x86-model/      x86-model/ 的内容   （上游子树）
├── rust-backend/   新增：MIR → Rust 转译器
├── skills/         上游 skills/
├── tools/          解包脚本（处理 Windows 非法文件名/符号链接）
├── sync.ps1        重新拉取上游并覆盖三个项目
├── LOCAL-CHANGES.md   本地相对上游的全部改动
├── UPSTREAM-README.md / UPSTREAM-AGENTS.md   上游文档
└── LICENSE / NOTICE   上游 Apache-2.0 许可
```

## 跑 rust-backend

```powershell
cd rust-backend
python run_tests.py       # 16/16   MIR 语料
python verify.py          # 9/9     五道门，含 Miri
cd matrix; python run.py  # 38/38   每个特性一个程序
```

它需要 `antt.exe`（从 `AnTT` 构建）和 `rustc`。挂载路径见 `rust-backend/antt-project.json`。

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
