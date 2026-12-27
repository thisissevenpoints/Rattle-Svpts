# mahjong —— 日麻向听检测器

一个真实用途的 CLI，**整个程序都是 Rattle**。

英文版本见 [`README.en.md`](README.en.md)。

```
mahjong 1m1m1m2m3m4m5m6m7m8m9m9m9m
  no kong          shanten 0    waits sets: 1m 2m 3m 4m 5m 6m 7m 8m 9m
  kong 1m          shanten 0
  kongs 1m, 9m     shanten 0
  (4 readings; a kong is an action, not a property of the tiles)
```

牌面写成 `1m2p3s4z`：数字 1-9 加花色 `m`/`p`/`s`（数牌）或 `z`（字牌 1-7）。

## 构建

```
cd TestDemos/mahjong
python build.py          # 转译 + 编译，产物在 ../../temp/mahjong/
python checks/crosscheck.py
python build.py --gui    # 图形版（mahjong_gui.rt），开一个原生窗口
```

`build.py` 用 `rust-backend` 的前端与打印器把 `mahjong_cli.rt` 转成 Rust，再编译。
**唯一的 Rust 是系统调用 shim**（`write`/`read`/`rattle_args`/`rattle_arg_byte`/
`rattle_count`/`rattle_kongs`）—— C 签名跨平台不同，且 `libc` 在 Windows 上没有 `_write`。

`--gui` 走 `rattlec`（只有它有窗口），编的是 `mahjong_gui.rt` —— 同一个检测器的第二个
前端：一个 `view`、一个 `on_click`，34 张牌用 `ui::tile` 画，点牌加入手牌，显示向听。
CLI 与 GUI 是两个程序，共用算法的另一份实现。

## 图形界面

`python build.py --gui` 开的是 `mahjong_gui.rt`，同一个检测器的第二个前端：

| 部分 | 控件 |
|---|---|
| 标题 | `ui::heading` |
| 提示 | `ui::text` |
| 手牌 | 34 个 `ui::tile`，第三个参数是张数（0 到 4） |
| 向听 | `ui::value`；无解时是一句 `ui::text` |
| 按钮 | 两个：清空、切语言 |

点一张牌，它的张数加一（`% 5`，所以点五次归零）；「清空」把 34 张都归零；
「切语言」在三种语言之间转（`state[34]`）。`on_click` 只有这三个分支。

`state` 的前 34 格是 34 种牌的张数，第 34 格是语言。**杠不在界面里** —— 界面只
表达手牌，杠是 CLI 的 `--kan`。

## 三种牌型，三条路径

| 牌型 | 做法 |
|---|---|
| 4 面子 + 1 雀头 | DFS 枚举一切分解，取 `8 - 2×面子 - 搭子 - 雀头` 的最小值 |
| 七对子 | 数 ≥2 张的牌种数 |
| 国士无双 | 13 种幺九是否齐、是否有对 |

三条取最小值。

## 杠

**杠不从牌面推断。** `11123333444555` 是一个完全合理的**非杠**和牌
（111 刻 + 234 顺 + 333 刻 + 444 刻 + 55 雀头），看到四张 3m 不代表那是杠。

默认模式把一手牌的**每一种读法都列出来**（无杠、单杠、多杠），逐种给出向听，
按杠数排序；只列规则允许的状态（剩余手牌 + 每杠 3 张 = 13 听或 14 和）。

**精确模式** `--kan <tile>` 指定杠，此时杠的牌**不在手牌里**，不做推断。

## 输入怎么进来

参数按字节读（`rattle_arg_byte(i)`），计数直接问（`rattle_count(tile)`）。
**指针不能走**：`Mir.further` 带边界契约，参考前端无法为变量下标证明它，
所以 `p + i` 会被拒（`a bound doesn't hold`）。

## 验证

`checks/crosscheck.py` 运行**最终 exe**，与三条独立路径对拍：

| 独立路径 | 做法 |
|---|---|
| 面子手 | 枚举雀头 + 回溯 4 面子 |
| 七对 | 数 ≥2 张的牌种数 |
| 国士 | 13 种幺九是否齐、是否有对 |

用例 23 手，覆盖 60+ 个杠读法，全过；每个读法单独比对。

## 相关文档

- 顶层 `CHANGELOG.md` 第 7 节：这个 demo 的来龙去脉
- `rust-backend/rattlec/`：把同一条链路做成一条命令的编译器
