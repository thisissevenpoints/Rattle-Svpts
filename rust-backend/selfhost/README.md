# 自举：一个用 Rattle 写的编译器

`compiler.rt` 是一个用 Rattle 写的 Rattle 编译器。它**直接产出原生二进制**：

```
compiler file.rt -o out.rs "rustc -O out.rs -o out.exe"
```

它自己写完整的 `.rs`（shim + 程序 + wrapper），自己调 rustc。不经过 Python。

`rattlec` 把它编成原生程序，那个程序再编 `compiler.rt`，之后每一代产出的 Rust
都**逐字节相同**。

这个结论是检查出来的，不是声称的。`tools/bootstrap.py` 一条命令跑完全部内容。

英文版本见 [`README.en.md`](README.en.md)。

## 每一步都能跑

`bootstrap.py` 一条命令跑完全部：stage 0（`rattlec` 编 `compiler.rt`）、stage 1（自举编译器
编自己）、**stage 2 必须是不动点**（两者对 `compiler.rt` 的输出逐字节相同），再检查
`expr.rt` / `lex.rt` / `tok.rt`，最后跑 `TestDemos/` 下的每个程序。

**曾经失败的是 `gen 0`**：`antt nf` 在分配失败的路径上段错误（`0xC0000005`）。两处根因
都不在编译器本身：

- `antt-platform` 的 `mprotect` 对一个 demand 映射**提交了整个范围**，而 `antt-appendvec`
  以 64 MB 为单位推进可写边界 —— 每个 appendvec 越过边界就给 64 MB 页面记账，写了 0 字节。
  约 130 个 appendvec 就是 8.3 GB，正好对上 ~9 GB 的峰值。修好后 `compiler.rt` 的需求从
  **超过 12 GiB 降到 8 GiB**。见 `CHANGELOG.md` 第 32 节。
- 提交不够时 `antt` 现在说人话并 `_exit(3)`，不再段错误。

**内存**：`compiler.rt` 需要 8 GiB（`nf_memory()` 的默认值，`RATTLE_MEMORY` 可覆盖）。
那是个**天花板不是预留** —— 需要更少的程序从不取更多。

语料那边的情况见 [`CORPUS.md`](CORPUS.md)。

## 检查了什么

```
stage 0  rattlec        -> compiler.exe
stage 1  compiler.exe   -> self.exe
stage 2  self.exe       -> identical output (fixed point)
both paths compiled expr.rt
10 agree, 0 differ
  warning  a call to an undefined name is named, and a program is still written
  refusal  a call with the wrong arity is rejected and named
the self-built compiler, on every program here:
  expr  carries 2+3*4 into the output
  lex   counts match grep on its own source
  tok   finds 634 tokens in expr.rt, as the reference does
  feature enum       2
  feature impl       12
  feature struct     78
  feature 3 pass, 0 fail
  harness plain      needs the dialect machinery
  harness protocol   copied, and rustc accepts it as a library
  harness with_io    needs the dialect machinery
  harness 1 reached, 2 beyond copying
  gen 0  rattlec              811008 bytes
  gen 1  compiled by gen 0    163840 bytes  output identical
  gen 2  compiled by gen 1    163840 bytes  output identical
  gen 3  compiled by gen 2    163840 bytes  output identical
  3 generations, every one byte-identical to the first
  guienv unselected  text=2 heading=1 button=9 value=0
  guienv run         lines=21
  guienv selected    text=2 heading=2 button=10 value=0
  xiangqi occupied=32 legal=42 reply_legal=1
  chess   occupied=33 legal=20 reply_legal=1
  xiangqi grid=1 cells=90
  chess   grid=1 cells=64
  gui   text=2 heading=1 button=2 value=1 tile=34
  gallery 16 kinds, all as drawn
  calculator heading=3 value=5 grid=1 cell=16, 7 key sequences agree
  mahjong 23 agree, 0 differ
```

其中三行是承重的。

**`10 agree, 0 differ`** —— 两条路径各编一遍 `expr.rt`，产物在十个表达式上运行，
每个算出来的值都一致。这是全仓库唯一一处拿两个**独立产出**的程序比「它们做了什么」
的地方。

**`3 generations, every one byte-identical`** —— 两代检查只是一步的不动点。一个会
漂移的编译器（比如每趟都给它引入的名字改个名），能过这一步，过不了第三代。
`tools/generations.py` 可以跑任意代，每一代都用上一代的产物编译；`bootstrap.py` 跑
三代，单独跑过五代，结果相同。

**`gui text=2 heading=1 button=2 value=1 tile=34`** —— `mahjong_gui.rt` 有 197 行，
用了字符串、`&str`、数组、三十四张牌和 `ui::` 控件。自编译出来的编译器能编它，而它
画的东西是从控件流里读回来的：两个文本、一个标题、两个按钮、一个数值、三十四张牌，
正是程序声称要画的。

还有 `mahjong 23 agree, 0 differ` —— `mahjong_cli.rt` 是 148 行真程序，为另一个编译器
写的，两条路径的产物在 `checks/cases.txt` 全部 23 个用例上答案完全一致。

## 为什么难在这里

`rattlec` 已经能把 Rattle 变成 Rust，但它靠整个 AnTT 前端。一个能编译自己的编译器必须
自带前端，而前端是用 Rattle 写的，所以它接受的子集必须包含编译器自己用到的一切。

## 编译器做什么

子集最初就是 `compiler.rt` 自己用到的那部分。它的表层语法和 Rust 足够接近，所以发射器
沿着 token 走，只改写不同的地方：

| 源码 | 产出 | 为什么 |
|---|---|---|
| `use ...;` | *丢掉* | 产物用不到 |
| `#![total]` | *丢掉* | Rattle 自己的属性，Rust 没有对应写法 |
| `sys::write(...)` | `write(...)` | shim 里就叫 `write` |
| `sys::arg_byte(...)` | `rattle_arg_byte(...)` | shim 里叫 `rattle_arg_byte` |
| `ui::heading(...)` | `ctl_heading(...)` | shim 里每个控件叫 `ctl_` |
| `&str` | `&'static str` | Rust 要生命周期，Rattle 的给不出 |
| `fn main` | `fn rattle_main` | 包装器调它 |

其余原样复制，每个 token 后加一个空格。Rust 不在乎空白，够解析即可。

编译器自己写完整的文件：shim、程序、把 `rattle_main` 的返回值变成退出码的包装器，
然后自己调 `rustc`。所以它产出的是**原生二进制**，不是 Rust 文本：

```
compiler file.rt -o out.rs "rustc -O out.rs -o out.exe"
```

`-o` 后面是 `.rs` 的路径，第三个参数是要跑的命令。没有 `-o` 就写 stdout —— 测试
脚本读的就是这个。

`tools/wrap.py` 现在只服务测试：它给一段 Rust 补上 shim 和包装器再编译，好让
`games.py`、`gui.py`、`guienv.py` 能拿一段程序去跑。正式路径不经过它。

## 系统调用

程序能用的就这些。名字在 shim 里（`rattlec/src/main.rs` 的 `SHIM`），
在 `Rattle/reference/src/Encoding/Lang.antt` 的白名单里登记。

**参数**

| 名字 | 作用 |
|---|---|
| `rattle_args()` | 参数块的地址 |
| `rattle_arg_byte(i)` | 参数块的第 i 字节（`argv[0]`、NUL、`argv[1]`……） |

**文件**

| 名字 | 作用 |
|---|---|
| `rattle_open_file(name, create)` | 开文件，返回 fd（3 以上） |
| `rattle_close_file(fd)` | 关文件 |
| `rattle_write_str(fd, s)` | 写整个字符串 |
| `rattle_redirect_stdout(name)` | 把 stdout 指向一个文件 |
| `rattle_redirect_arg(n)` | 把 fd 1 指向 `argv[n]` |
| `write(fd, buf, len)` | 裸写 |
| `read(fd, buf, len)` | 裸读 |

**命令**

| 名字 | 作用 |
|---|---|
| `rattle_run(cmd)` | 跑一条命令，输出进控件流 |
| `rattle_run_arg(n)` | 把 `argv[n]` 当命令跑 |
| `rattle_run_lines()` | 输出有多少行 |
| `rattle_run_push(i)` | 把第 i 行推进控件流 |

**从文件读源码**

| 名字 | 作用 |
|---|---|
| `rattle_load_arg(n)` | 把 `argv[n]` 当文件读进来 |
| `rattle_loaded_len()` | 加载了多少字节 |
| `rattle_loaded_byte(i)` | 第 i 字节 |

**界面**

| 名字 | 作用 |
|---|---|
| `ui_push(byte)` | 往控件流推一个字节 |
| `ui_text(s)` | 推一段文本 |

**麻将**

| 名字 | 作用 |
|---|---|
| `rattle_count(tile)` | 数某种牌有几张 |
| `rattle_kongs()` | 杠数 |

`rattle_write_str` 收整个字符串而不是缓冲区和长度，因为 **Rattle 程序不能遍历
`&str`** —— 它只知道 `RefStr { bytes: *const u8 }`，走不了下标。所以 `emit` 把整段
文本一次交给 shim。

`load_arg` / `loaded_len` / `loaded_byte` 是**自举的前提**：`compiler.rt` 的源码超过
Windows 命令行 32767 字符上限，传不进来，只能从文件读。

## 两条管线的命名

`sys::x` 在两条管线里映射成不同的名字，这是历史遗留：

| | `sys::write` | `sys::open_file` |
|---|---|---|
| `rattlec` | `write`（特例） | 属性里写什么就是什么 |
| 自举编译器 | `write`（特例） | `rattle_open_file`（统一加前缀） |

新加的调用**两边都叫 `rattle_x`**，`rattlec` 的属性也这么写。这是跟
`rattle_arg_byte` 学的 —— 它一开始就这么叫，所以从来没出过问题。

## 分词器

「复制 token」只有在 token 对的时候才成立，而这部分占了工作量的大头。下面这些现在都是
一个 token，而它们先前都会被切开、加空格，变成 Rust 拒收的东西：

| | 是什么 | 切开之后 |
|---|---|---|
| `"a\nb"` | 字符串字面量 | `" a \ n b "`，未知转义 |
| `'\u{10061}'` | 字符字面量 | `' \ u { 10061 } '`，两个码点 |
| `'a` | 生命周期 | `' a`，未闭合的字符字面量 |
| `1.5f64` | 带小数的数字 | `1 . 5f64`，指数没有数字 |
| `⊤` | 一个字符，三字节 | 三个 token，编码被打断 |

`.` 只在后面跟数字时才算小数的一部分，所以 `1.foo()` 仍然是「对数字调方法」而不是
「小数」。`'` 除非后面能闭合一个字符字面量，否则是生命周期，所以 `'a'` 是字符而 `'a`
不是。

同样是一个 token 的：`->` `=>` `==` `!=` `<=` `>=` `&&` `||` `::` `..` `+=` `-=` `*=`
`/=` `<<`。`>>` 故意留成两个，因为 `Vec<Vec<u8>>` 需要两个。

## 检查

发射之前，编译器收集每个 `fn` 的名字和元数，再走一遍 token 找调用点：一个标识符后面
跟 `(`，前面不是 `fn`、`::`、`[`、`$`、`.`，也不是关键字或 prelude 名字。

```
$ compiler bad.rt
8:11: warning: undefined name: helper

$ compiler wrong_arity.rt
12:11: bad call: add
$ echo $?
1
```

位置是名字的行列，从 1 开始，从词法器已经记下的字节偏移数出来。没有位置的错误在真文件
里没法用，第一版就是只有 `bad call: helper`。

两种错误的可信度不同，编译器用不同的处理方式说明了这一点。

**元数不对 → 拒绝。** 定义就在本文件里，元数已知，不可能是误报。`count_args` 走括号
列表，只在顶层数逗号，所以 `f(a, g(b, c))` 是两个参数，`f([1, 2, 3])` 是一个。

**名字未定义 → 只警告。** 没有「这个文件导入了什么」的表，一个本文件没定义的名字可能
是库函数、trait bound、别的文件的枚举变体、或者一个函数类型的参数。这些都和「调用了
没写的函数」长得一模一样。在语料上，这个区分是拒绝 413 个文件和拒绝 24 个文件的差别。

它故意做得很窄。它不知道作用域，所以局部变量和函数同名它看不见；它也不检查类型。

## I/O 模型

一个 Rattle 程序的参数是一整块字节数组：

- `sys::arg_byte(i)` —— `argv[0]` 的第 `i` 字节，然后一个 NUL，然后 `argv[1]`……
- `sys::write(1, &b, 1)` —— 一字节到 stdout

没有 argv 长度，也没有 stdin 绑定，所以程序要找 `argv[1]` 的起点，只能扫到结束
`argv[0]` 的那个 NUL。这个扫描就是每个程序里的 `scan()`。

关于这个扫描有两件事值得知道，因为两件都花时间才找到：

- 循环计数器和结果必须是两个变量。拿循环上界当「没找到」的值，会让「提前退出」和
  「跑到上界」无法区分，看起来极像编译器的 bug，而它不是。
- 源内的索引是相对 base 的。把 `base` 传在循环起点该在的位置，会加两次 base，于是
 悄悄跳过文件开头。

## 有哪些文件

`compiler.rt` —— 编译器。分词器，然后一遍 token 走，改写上面那些差异。

`expr.rt` —— 一个表达式语言的编译器。从参数读 `2+3*4`，打印等价的 Rust。两条路径都
编它，产物按算出来的值对比。

`lex.rt` —— 对真实 Rattle 源码的词法器。它数的是整词，所以它验证的是字节级机制能扛住
1.5 KB 的程序，而不是玩具字符串。数自己的源码得到 14 个 `fn`、7 个 `while`、9 个 `if`、
19 个 `let`、5 个 `unsafe`，与 `grep` 一致。

`tok.rt` —— 单独的分词器，一行一个 token。在往上盖任何东西之前，是它确立了 token 流
是对的。数 `expr.rt` 得到 634 个 token，与 Python 参考实现一致。

`lex_rec.rt` —— 同一个词法器，把扫描写成递归而不是循环。在栈放得下的输入上它与循环版
一致，而那并不远：emitter 生成的栈帧很胖，1.5 KB 源码就溢出了。

`tests/` —— `struct`、`enum`、`impl` 各一个程序，第一行写着它必须打印的答案。

`tools/bootstrap.py` —— 上面全部内容，一条命令。

`tools/wrap.py` —— 补 shim 和包装器，然后调 `rustc` 构建。

`tools/compare.py` —— 两条路径各编一遍，在十个表达式上运行产物，比退出码。

`tools/mahjong.py` —— 把 `TestDemos/mahjong/checks/cases.txt` 的每个用例跑过两个二进制，
比答案。

`tools/features.py` —— 编译 `tests/` 里每个程序，构建运行，与文件里的 `// expects` 行核对。

`tools/generations.py` —— 用 rattlec 建第 0 代，然后逐代编译 `compiler.rt`，要求全部一致。

`tools/gui.py` —— 编译麻将 GUI 程序，画一帧，数它推的控件。

`tools/gallery.py` —— 编译控件陈列室，数 39 种控件各自的数目。哪种控件没实现、
或者 kind 字节对不上，都会数成 0。

`tools/calculator.py` —— 编译计算器，数控件流（`heading` 3、`value` 5、`grid` 1、
`cell` 16、`separator` 2），再跑 `TestDemos/calculator/checks/keys.py` 的 7 条按键序列。

`tools/render.py` —— 把控件流画成 PNG。egui 窗口的像素抓不到（翻转链的交换链），
所以它自己画：真的字节（同 shim、同 kind 表），近似的布局。用法
`python render.py ../../TestDemos/gallery/gallery.rt gallery.png`。

`tools/guienv.py` —— 编译工作台，检查未选中与选中两种状态的控件流，以及 `run`
能不能真的跑一条命令、读回输出。

`tools/gen_shim.py` —— 从 `rattlec/src/main.rs` 的 `SHIM` 生成 `compiler.rt` 的
`SHIM_TEXT`，两边不会走开。只改 `SHELL`（窗口壳）时不用重跑。

`tools/harness.py` —— 把官方示例当输入，看编译器在哪一步停下。

`tools/games.py` —— 编译中国象棋与国际象棋，检查初始局面的合法走法数
（象棋 42、国际象棋 20，都是已知值），以及 `view` 推的控件流是不是
一个 90 格和一个 64 格的网格。

`tools/corpus.py` —— 把编译器指向仓库里每个 Rattle 文件。

`tools/equivalent.py` —— 两条路径各编同一个程序，比两个二进制。有限制，见下面那节。

## 拿别人的程序去撞，发现了什么

编译器最初只是为它需要的子集做复制，子集是读自己的源码定下来的。之后每拿一个程序去撞，
都是对「这个描述能走多远」的一次检验，而下面每一条都是被**不是为它写的**程序找到的。

**看起来像调用但不是。** 四个误报，全部来自官方示例：

| 源码 | 实际是什么 | 怎么排除 |
|---|---|---|
| `#[dialect(Rust)]` | 属性 | 前一个 token 是 `[` |
| `Some($id)` | 枚举变体 | prelude 名字，或从 `enum` 收集的变体 |
| `$test()` | 代表一条路径的宏变量 | 前一个 token 是 `$` |
| `args().nth(1)` | 对本文件未定义的值调方法 | 前一个 token 是 `.` |

**元数和看上去不一样。** 两个：

- 方法调用在调用点比定义少一个参数，因为接收者是第一个参数。`c.bump()` 对一个
  `&mut self` 的方法一度被拒，直到 `.` 把期望减一。
- 闭包参数表里的逗号不是参数分隔符。`nested(|_, _| {})` 被读成两个参数。`|` 前面是
  `(` `,` `=` `{` `;` `=>` 时现在会开一个闭包，里面的逗号不算。

**列表不是平的。** 四个，全在 `count_args`：

- 以 `[` 或 `(` 开头的参数被算成零个参数，因为深度在见到任何东西之前就上去了。
- `List<'a, T>` 里的逗号被算成分隔符。
- `[1, 2, 3]` 里的逗号被算成分隔符。
- 一个作为比较的 `<` 让尖括号深度一直开着，吞掉整个列表。
  `self.push(if digit < 10 { ... })` 被算成零个参数。

**不是 token 的。** 六个，全在分词器：`=>` 被拆成 `=` 和 `>`；`<<` 被拆成两个 `<`，
各开一个永不闭合的尖括号；非 ASCII 字符按字节取；字符串、字符、生命周期、带小数的数字
全被拆开加空格。

**一个只有长大后才出现的限制。** `compiler.rt` 到了 4996 个 token，超过表容量的 4096，
编译自己时产出被截断、少了 7 个 `}` 的文件。现在表是 `const TOKENS`，16384，
而且**溢出会报错**：`tokenize` 看「源码没完而表满了」，`main` 打印 `too many tokens`。
名字表同理（`const NAMES`，1024，报 `too many names`）。

**一个程序里的缺陷，不是编译器的。** `lex.rt` 把标签补到 5 字节用零填，然后把零打进了
输出，于是流里带着 NUL 字节。没被发现是因为终端里 NUL 不可见，而抓到它的那个检查是
唯一一个把输出当文本读、而不是当图片看的。

## 整个语料

`tools/corpus.py` 把编译器指向仓库里每个 Rattle 文件 —— 720 个，Rattle 作者写的测试
样本和库源码。

```
720 Rattle files
  696 copied
  138 copied, and rustc accepts the result
  558 copied, but rustc refuses (Rattle's own syntax)
  24 refused by the check
```

只有中间那个数字有意义。「copied」只说明编译器没拒；它不声称产物是 Rust。138 个文件
既被复制又被 rustc 接受 —— **19%**，这才是真实覆盖率。

剩下 558 个带着 Rattle 独有的语法，没有 Rust 写法：`#[derive(Drop)]` 是 Rattle 的标记，
`ensures { ... }` 是断言子句，项的位置上光秃秃的 `21` 是宏展开的残骸，`≡` 是 Rattle
规格语言里的等号。

**一个错了好几轮的度量。** 早先那版用 `rustc --emit=metadata` 构建，而这个选项对二进制
仍然要求 `main`，所以每个文件都被报成 rustc 拒绝：`688 copied, 688 refused`。分子等于
分母，这本该是第一个被注意到的。换成 `--crate-type lib` 之后是 138。更早那版报
「685 of 720」，数的是编译器没拒的文件 —— 衡量的是它多不拒绝，不是它产出什么。

## 两条路径为什么不能在语料上对比

这里有一个检查比对的是**行为**而不是**文本**：`tools/equivalent.py` 用两条路径各编同一个
程序，跑两个二进制，比退出码和输出。在语料上它几乎测不了什么。

`rattlec` 走 AnTT 前端，只挂了 `template.antt` 里的 `core`/`alloc`/`mystd`/`ui`。真程序
用 `Vec`、`Result`、`String` 和库的其余部分，都没挂，于是被拒：一个开头就调
`split_whitespace` 的程序报 `no such macro`。

前 40 个带 `main` 的自包含程序，`rattlec` 只认 2 个。自举编译器 40 个全收，因为复制不
需要库存在。

这不是优点。一条路**深而窄**：懂类型和库，不认识的拒。另一条**浅而宽**：不懂，所以照抄。
它们朝相反方向失败，所以只能在单个程序上比，没法在语料上比。

## 官方示例

`Rattle/bazel/harness/` 三个程序是写 Rattle 的人写的，也是这里第一批**完全不是为这台
编译器写的**程序。每个二三十行，用了宏、trait、`Option`、`?`、`builtin #` 和方言指令。

`protocol.rt` 是个库 —— 常量、宏、trait、两个 impl —— 编译器复制它，rustc 接受为 Rust
库。这是这台编译器走到最远的地方：别人写的真程序，被一个用该语言自身写的编译器编译。

`plain.rt` 和 `with_io.rt` 复制不了，因为它们带着 Rattle 自己的机制：`#![dialect(Rust)]`
声明文件用什么方言写，`builtin # with_tests` 指向前端提供的宏。两者都没有 Rust 写法，
rustc 拒绝。编译器原样传过去让 rustc 说，这诚实但没用；教它一门它没实现的方言会更糟。

## `rattlec` 的发射器有什么错

在接 GUI 时找到两个，都在 `rust-backend/src/Rust.antt`：

- `[0u8; 512]` 打成了 `[l0001; 0]`。`Mir.repeat` 带的是擦除后的类型，数组经过擦除变成
  表里的一个 generic 下标，长度从没被读回来。`array_length_ty` 现在会读，`[0u8; 8]`
  和 `[0u8; 64]` 都能用。
- `.rt` 用 `//` 注释。`--` 是 `.antt` 的注释，在这里不是，所以用 `--` 写的 `.rt` 会被
  当作 "a syntax error" 拒掉。`//` 注释里的引号、`/* */` 和 `--` 都没问题。

## 还缺什么

元数检查是唯一会拒绝的。它没有类型和作用于的概念，发射器走的还是平铺 token 流而不是树。
要继续长，需要：

- 真解析器，这样发射器走树，也能报出东西在哪
- 作用域，这样局部变量和同名的函数能分开
- 类型，这样产出的 Rust 不只是能解析，而是对的

剩下 558 个语料失败全都需要这三样之一，或者需要 Rattle 的宏与规格语言。它们都不是分词
问题。

不动点不需要以上任何一项，因为这个子集和 Rust 足够接近，复制就是对的。悬着的问题是：
在值得被称为编译器之前，该加多少检查。
