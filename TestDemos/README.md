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
| `gallery/` | 控件陈列室：**37 种**控件各一份。加一个新控件，先在这里看它能不能到窗口 |
| `showcase/` | 仪表盘：把布局、画布、表格、富文本、各种输入摆在一起，**是「长什么样」的样板** |
| `calculator/` | 计算器：15 个键，`state` 里存累加器、运算符和正在输入的数 |

每个子项目自己构建，产物落在库根的 `temp/` 下（见顶层 README）：

```powershell
cd TestDemos\mahjong;    python build.py     # CLI，走 real.py
cd TestDemos\games;      python build.py     # 用自举编译器
cd TestDemos\guienv;     python build.py     # 用自举编译器
cd TestDemos\gallery;    python build.py     # 用 rattlec
cd TestDemos\calculator; python build.py     # 用 rattlec
cd TestDemos\showcase;   python build.py     # 用 rattlec，看整体效果用这个
```

每个都能加 `--gui` 开一个原生窗口（`mahjong` 的 `--gui` 编的是 `mahjong_gui.rt`，
和 CLI 是同一个检测器的两个前端）。只有 `rattlec` 有窗口 —— 它建 egui 壳并打开；
自举编译器只产出控制台程序。所以 `--gui` 一律走 `rattlec`，控制台版走各自的编译器。

## 不看窗口看效果

egui 窗口的像素在这台机器上抓不到（翻转链的交换链，`CopyFromScreen` 和
`PrintWindow` 都只拿到后面的桌面）。所以渲染器自己画：

```powershell
cd rust-backend\selfhost\tools
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png
```

**真的是字节**：程序推的控件流，通过窗口用的同一个 shim 读回来，用和 `wrap.tally`
同一张 kind 表解析。**画的是近似**：按 shell 的布局、shell 的颜色、shell 的宽度
（820）画，不是截图。够看清一个程序长什么样。

程序走哪条路由 `build.py` 决定：`games` 与 `guienv` 用自举编译器，`mahjong` 的 CLI
用 `real.py`，`gallery` 与 `calculator` 用 `rattlec`。**两条路都能编它们** ——
`antt nf --whole` 关掉了 1 MiB 截断，931 行的 `games` 也过。选哪条是习惯，不是限制。

`gallery` 和 calculator 的 `main` 是空的：它们是纯界面程序，控件在 `view` 里。
计数由 `rust-backend\selfhost\tools\wrap.py` 的 `tally` 做（见下）。

`mahjong` 走 `rattlec`（148 行，`antt nf` 的 1 MiB 上限装得下）。`games` 走自举
编译器，因为它有 931 行、8777 个 token，超了那个上限 —— 于是这个程序本身就成了
自举编译器的一条用途证明。

`games` 还需要先有编译器：`cd rust-backend\selfhost\tools; python bootstrap.py`。

每个子项目还应带一条**独立的验证路径**，也就是换一种算法回答同一个问题，
两边对拍。`mahjong/checks/` 是例子：面子手枚举雀头 + 回溯 4 面子，七对数
对子，国士查 13 种幺九；`crosscheck.py` 运行**最终 exe** 逐手比对。

理由是实战教训：`mahjong` 一度被断定有打印器缺陷，证据看着很硬，其实三处都错
（见顶层 `CHANGELOG.md` 第 6 节）。只有另一条算法路径能证伪。

`gallery` 和 `calculator` 各有自己的一条：

- `gallery` 没有第二条算法，它验的是**流**。`wrap.tally` 把 `view` 推的字节按
  kind 数一遍，16 种控件各自的数目都要和程序里画的一致；哪种控件没实现、
  kind 字节对不上，都会数成 0。窗口侧用 `RATTLE_WINDOW_LOG=1` 打印它自己解析出
  的数目，两边逐位相同。
- `calculator` 验的是**算术**。`checks/keys.py` 把 7 条按键序列直接灌进
  `on_click`，读回累加器。这条路径抓到过一个真 bug：`=` 之后再按运算符会
  `apply(acc, 0, 0)`，也就是 0，结果被清掉。

两条都不开窗口。egui 的窗口用 GDI 抓不到像素（翻转链的交换链，`CopyFromScreen`
和 `PrintWindow` 都只拿到后面的桌面），所以能查的是流与状态机，不是截图。
