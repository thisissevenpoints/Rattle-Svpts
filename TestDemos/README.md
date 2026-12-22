# TestDemos

测试子项目。每个目录是一个**有真实目的**的程序，用来跑通整条管线
（Rattle 源码 → AnTT 前端 → MIR → Rust → rustc → 原生 exe），而不是
`rust-backend/matrix/` 那种一个特性一个用例的最小样本。

两者的区别就是价值和代价的来源：matrix 的 38 个小函数永远碰不到递归 + 数组
这种规模的程序才会暴露的缺陷。

| 目录 | 是什么 |
|---|---|
| `mahjong/` | 日麻向听检测器：算法用 Rattle 写，CLI 外壳用 Rust（转译器的 runtime 还没有 I/O） |

每个子项目自己构建，产物落在库根的 `temp/` 下（见顶层 README）。
