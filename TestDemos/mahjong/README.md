# mahjong —— 日麻向听检测器

一个真实用途的 CLI：

```
mahjong 1m1m1m2m3m4m5m6m7m8m9m9m9m
shanten 0
waits: 3m 6m
```

牌面写成 `1m2p3s4z`：数字 1-9 加花色 `m`/`p`/`s`（数牌）或 `z`（字牌 1-7）。
计数编码是 0..33：0-8 = 1m-9m，9-17 = 1p-9p，18-26 = 1s-9s，27-33 = 1z-7z。

向听数的约定：`-1` = 和牌，`0` = 听牌，`1` = 一向听，依此类推。听牌时
（且手牌 13 张）列出所有能使其和牌的牌。

## 构建

```
cd TestDemos/mahjong
python build.py
```

`build.py` 用 `rust-backend` 那套前端与打印器（`real.py` 的机制）把
`mahjong.rt` 转成 Rust，再和 `main.rs` 一起编译。产物在 `../../temp/mahjong/`。

## 分工

* **`mahjong.rt`** —— 检测器本体，Rattle。DFS 枚举 34 门牌计数的一切分解
  （4 面子 + 1 雀头），取 `8 - 2×面子 - 搭子 - 雀头` 的最小值。
* **`main.rs`** —— 外壳，Rust。解析参数、打印。之所以是 Rust：转译器的
  runtime 还没有 I/O，`Intrinsic::system_call` 仍然打印为 0。

## 现状：它还不给正确答案，原因在打印器

`mahjong.rt` 的 DFS 读 `c[i]`、写 `c2[i]`，但打印器在生成的 Rust 里
**把数组索引丢了**：dfs 函数体内 `)[` 出现 0 次，而同一文件其它地方有 390 次。
DFS 因此读不到任何计数。

`mahjong_int.rt` 是同一个算法，把计数打包进两个 `u64` 以绕开数组索引
（`get`/`sub` 用位移和位运算）。它算对了一部分（13 张听牌 = 0），
但 14 张非和牌仍判成和牌，所以那条路也还没走通。

这个子项目现在的价值就是它抓到的缺陷：见顶层 `LOCAL-CHANGES.md`。
