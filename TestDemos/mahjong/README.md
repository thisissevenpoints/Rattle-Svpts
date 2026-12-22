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

## 验证

```
python checks/crosscheck.py
```

`checks/win.rs` 是**另一条算法路径**：枚举雀头，再回溯出 4 个面子，
回答"这 14 张是不是和牌"。它不共享 `mahjong.rt` 的向听公式，
`crosscheck.py` 把两者编译在一起，对 `checks/cases.txt` 里的每一手对拍。
当前 14 手全过。

## 一次误判

这个子项目一度被用来"证明"打印器丢了数组索引，结论是错的，记在顶层
`LOCAL-CHANGES.md` 第 6 节。三处都错了：行号划错段（`)[` 在 dfs 里其实有
390 处）、手算错了（`11112345678999m` 确实能和）、听牌列表也是对的。

推翻它的是上面这个独立检查 —— 换一条算法路径，而不是更快下结论。
