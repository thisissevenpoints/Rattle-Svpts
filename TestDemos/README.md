# TestDemos

英文版本见 [`README.en.md`](README.en.md)。

测试子项目。每个目录是一个**有真实目的**的程序，用来跑通整条管线
（Rattle 源码 → AnTT 前端 → MIR → Rust → rustc → 原生 exe），而不是
`rust-backend/matrix/` 那种一个特性一个用例的最小样本。

两者的区别就是价值和代价的来源：matrix 的 38 个小函数永远碰不到递归 + 数组
这种规模的程序才会暴露的缺陷。

| 目录 | 是什么 |
|---|---|
| `mahjong/` | 日麻向听检测器：**整个程序都是 Rattle**，剩下的 Rust 只有系统调用 shim。杠显式 `--kan`，不从牌面推断 |
| `games/` | 中国象棋与国际象棋，带电脑对手：**整个程序都是 Rattle**。9×10 与 8×8 两种棋盘，各 90 与 64 格，共用一套极小化极大 |
| `guienv/` | 工作台：**整个程序都是 Rattle**。列出条目、运行套件、看输出。向听器不在这里 |

每个子项目自己构建，产物落在库根的 `temp/` 下（见顶层 README）：

```powershell
cd TestDemos\mahjong; python build.py     # 用 rattlec
cd TestDemos\games;   python build.py     # 用自举编译器
cd TestDemos\guienv;  python build.py     # 用自举编译器
```

`mahjong` 走 `rattlec`（148 行，`antt nf` 的 1 MiB 上限装得下）。`games` 走自举
编译器，因为它有 931 行、8777 个 token，超了那个上限 —— 于是这个程序本身就成了
自举编译器的一条用途证明。

`games` 还需要先有编译器：`cd rust-backend\selfhost\tools; python bootstrap.py`。

每个子项目还应带一条**独立的验证路径**，也就是换一种算法回答同一个问题，
两边对拍。`mahjong/checks/` 是例子：面子手枚举雀头 + 回溯 4 面子，七对数
对子，国士查 13 种幺九；`crosscheck.py` 运行**最终 exe** 逐手比对。

理由是实战教训：`mahjong` 一度被断定有打印器缺陷，证据看着很硬，其实三处都错
（见顶层 `CHANGELOG.md` 第 6 节）。只有另一条算法路径能证伪。
