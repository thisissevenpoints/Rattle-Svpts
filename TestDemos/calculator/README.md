# calculator — 计算器

英文版本见 [`README.en.md`](README.en.md)。

加、减、乘，都是 u32。这个程序存在的理由是**控件能真的驱动状态**：麻将和棋类
只读不写，工作台写的是选中的条目，而这里每一击都要改四个格子，所以回调有没有
真的把 `state` 传回来，一看就知道。

## 状态

`state` 是 `[u32; 64]`，只用到前四格。

| 格子 | 是什么 |
|---|---|
| `state[0]` | 累加器 |
| `state[1]` | 待算的运算符（0 没有，1 加，2 减，3 乘） |
| `state[2]` | 正在输入的数 |
| `state[3]` | 正在输入的数有没有位数（0 没有，1 有） |

`shown` 决定显示什么：`state[3]` 为 1 时显示输入，否则显示累加器。

## 键

键盘是 4 列的 `grid`，16 个 `cell`：15 个键加一个空格。

| id | 键 |
|---|---|
| 10..19 | 数字 0..9（id 减 10 就是数字） |
| 20 | `+` |
| 21 | `-` |
| 22 | `*` |
| 23 | `=` |
| 24 | `C` |

运算符与等号**只在真的输了数时才把上一条算完**（`state[3] == 1`），否则累加器
原样留着。这一条是必须的，原因见下。

## 怎么构建

```powershell
cd TestDemos\calculator
python build.py             # 出 temp/calculator/calculator.exe
python build.py --gui       # 编一个窗口并打开它
```

走 `rattlec`：只有它有窗口，`--gui` 就是它。118 行，`antt nf --whole` 毫无压力。

## 怎么验

窗口没法被测试点，所以算术是直接灌进状态机验的：

```powershell
python checks\keys.py
```

`checks/keys.py` 把 7 条按键序列逐键交给 `on_click`（用上面那张 id 表），再把累加
器读回来比。7 条全过：

```
ok   7 * 8 =                              56  (expected 56)
ok   12 + 30 =                            42  (expected 42)
ok   9 - 4 =                               5  (expected 5)
ok   6 * 7 = then * 6 =                  252  (expected 252)
ok   = with nothing typed keeps 0          0  (expected 0)
ok   C after a result                      0  (expected 0)
ok   12 + 3 =                             15  (expected 15)
```

这条路径抓到过一个**真 bug**：`=` 之后接着按运算符时，输入是空的，旧代码照样调
`apply(acc, 0, 0)`，也就是 0，刚得出的结果被清掉。修法是只在 `state[3] == 1` 时才
折损，运算符与等号两处都改。这就是「换一条路径验」的价值：窗口里看着对，是因为
没人会连着按 `=` 和 `*`。

`rust-backend\selfhost\tools\calculator.py` 另外数一遍控件流：`heading` 3、`value` 5、
`grid` 1、`cell` 16、`separator` 2，并跑上面这 7 条。

## 已知限制

减法在 u32 上会绕回：`3 - 5` 是 4294967294。这是记录，不是 bug —— 要带符号得换
i32，而 `state` 是 `[u32; 64]`。

窗口的像素同样抓不到，原因和 `gallery` 一样（翻转链的交换链，GDI 拿不到）。
