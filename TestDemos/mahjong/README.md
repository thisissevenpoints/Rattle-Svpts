# mahjong —— 日麻向听检测器

一个真实用途的 CLI：

```
mahjong 1m1m1m2m3m4m5m6m7m8m9m9m9m
shanten 0
waits sets:        1m 2m 3m 4m 5m 6m 7m 8m 9m

mahjong 1m1m1m2m3m4m4m4m5m5m --kan 3m
shanten 0
waits sets:        1m 4m 5m
```

牌面写成 `1m2p3s4z`：数字 1-9 加花色 `m`/`p`/`s`（数牌）或 `z`（字牌 1-7）。
计数编码 0..33：0-8 = 1m-9m，9-17 = 1p-9p，18-26 = 1s-9s，27-33 = 1z-7z。

向听：`-1` 和牌，`0` 听牌，`1` 一向听。听牌时按**牌型**分段列出听牌。

## 构建

```
cd TestDemos/mahjong
python build.py            # 转译 + 编译，产物在 ../../temp/mahjong/
python checks/crosscheck.py
```

`build.py` 用 `rust-backend` 的前端与打印器（`real.py` 那套）把 `mahjong.rt`
转成 Rust，再和 `main.rs` 一起编译。外壳是 Rust，因为转译器的 runtime 还没有
I/O（`Intrinsic::system_call` 仍打印为 0）。

## 三种牌型，三条路径

| 牌型 | 判定 | 在哪 |
|---|---|---|
| 4 面子 + 1 雀头 | DFS 枚举一切分解，取 `8 - 2×面子 - 搭子 - 雀头` 的最小值 | **Rattle**（`mahjong.rt`） |
| 七对子 | 7 个对子 | 外壳（`main.rs`） |
| 国士无双 | 13 种幺九各一，其一成对 | 外壳（`main.rs`） |

三条取最小值。一手牌可能同时接近两种牌型（`1m1m2m2m…6m6m7m` 既是常规听牌也是
七对听牌），此时听牌列表分段标出来源，因为两者等的牌不同。

## 杠

**杠不从牌面推断。** `11123333444555` 是一个完全合理的**非杠**和牌
（111 刻 + 234 顺 + 333 刻 + 444 刻 + 55 雀头），看到四张 3m 不代表那是杠。

所以默认模式下，工具把这手牌的**每一种读法都列出来**（无杠、单杠、多杠，
逐种给出向听），由你选：

```
$ mahjong 1m1m1m2m3m3m3m3m4m4m4m5m5m5m
  no kong        shanten -1
  kong 1m        shanten -1
  kong 3m        shanten -1
  kongs 1m, 3m   shanten -1
  ...            (16 readings; a kong is an action, not a property of the tiles)
```

一个杠 = 一个已完成面子，从手牌取出三张（明杠与暗杠在向中国听上相同，故只记
牌种）。读法按杠数排序，无杠在前。只列规则允许的状态：剩余手牌 + 每杠 3 张
等于 13（听）或 14（和）。

**精确模式**：`--kan <tile>` 指定杠，此时杠的牌**不在手牌里**，不做任何推断：

```
$ mahjong 1m1m1m2m3m4m4m4m5m5m5m --kan 3m
  kong 3m   shanten -1
```

## 验证

`checks/crosscheck.py` 运行**最终 exe**，与三条独立路径对拍：

| 独立路径 | 做法 |
|---|---|
| 面子手 | 枚举雀头 + 回溯 4 个面子（与向听公式无共享） |
| 七对 | 数 ≥2 张的牌种数 |
| 国士 | 13 种幺九是否齐、是否有对 |

用例在 `checks/cases.txt`（含杠），当前 23 手全过。对拍的是可执行文件本身。

## 一次误判

这个子项目一度被用来"证明"打印器丢了数组索引，结论是错的，记在顶层
`LOCAL-CHANGES.md` 第 6 节。三处都错了：行号划错段（`)[` 在 dfs 里其实有
390 处）、手算错了（`11112345678999m` 确实能和）、听牌列表也是对的。

推翻它的是独立检查 —— 换一条算法路径，而不是更快下结论。
