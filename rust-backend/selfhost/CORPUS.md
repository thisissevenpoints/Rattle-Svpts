# 语料说明了什么

`tools/corpus.py` 把仓库里每个 Rattle 文件过一遍编译器，再把结果交给 `rustc`。
`tools/classify.py` 做同样的事，但**按第一处错误归类** —— 这样才能决定下一步修什么，
而不是看前十二条然后猜。

## 现在的位置

| | 文件数 |
|---|---|
| 带 `#![dialect(` 头的 Rattle 文件 | 720 |
| 编译器接受、且 rustc 接受结果 | **433（60%）** |
| 编译器自己的检查拒绝 | 33 |
| rustc 拒绝输出 | 254 |

开始量化时是 **19%（138 个）**。把数字抬上去的**全部是 tokenizer 或 `emit` 的错误，
没有一个是类型或名字**。

## 数字的口径

`classify.py` 会读每个文件开头的 `#![targets("...")]`，并拿 `rustc -vV` 的 host 去比。
**声明了别的目标就跳过** —— 一个 Linux 程序在 Windows 上编不过，不是编译器的失败。

| 口径 | 数字 |
|---|---|
| 全部 720 个文件 | **433（60.1%）** |
| 只算本机的 648 个 | **377（58.2%）** |

**第二个才是有意义的。** 第一个把 56 个「声明了 Linux 目标、但碰巧不用平台专属 API、
所以能编过」的文件当成了 Windows 上的成绩。

（ borrowck 那 12+ 个同理：Rattle 自己也拒绝它们，语料却在算编译器的失败。）

**这个口径没有解释掉 `std::os::unix`** —— 修完还有 **14 个**文件报 `cannot find unix in os`，
它们**用了 Unix 专有 API 却没声明目标**。那是真实的跨平台问题，不是测量问题。

## 剩下什么，各自需要什么

**没有一个是 token 问题。** 每一类都是不同的工作。

### 1. 跨文件（20）

`mod steps;` 指向一个编译器从不读的文件，而它一次只编一个文件。`E0583` 就是整桶。

需要：模块加载器，以及把多个文件编进一个 crate 的办法。

### 跨文件：试过两次，两次都是净亏损（已回滚）

这一桶是 20 个文件，看起来最该先修。做了两次，两次都量了，两次都比不做好。

| 版本 | 语料接受 |
|---|---|
| 不读模块 | **433** |
| 读模块（`mod NAME;` 内联，路径前缀保留） | 379 |
| 读模块 + 去掉已加载模块的 `NAME::` 前缀 | 381 |

第二次的输出已经是对的 —— `mod lib;` + `lib::twice(21u8)` 变成
`twice ( 21u8 )` 加内联的 `twice` 函数体，声明和前缀都没了。而语料仍然少 52 个。

**为什么**：读进来之后，模块自己的内容也得编过。以前这个文件停在「找不到模块」，
本来就没算进接受数；现在它带着整个模块往下走，而模块里往往有 `sys::`、跨 crate、
`#[partial]` 这些过不去的东西。

**结论**：这一桶不能靠「把文件拼进来」解决。要么前端能区分模块命名空间（现在
`is_defined` 是扁平匹配），要么得先让模块里的东西能编 —— 后者是第 4、5、6 节的内容。

相关代码**都还在**（声明、shim 的 `rattle_loaded_module`、`Lang.antt` 里那个名字），
只是 `compiler.rt` 不调用。要重做的话，先写一个能覆盖这一桶的测量，再改代码。

### 2. 平台相关的代码（14）：需要语义判断，不是机械活

41 个文件用了 `std::os::unix` / `std::os::linux` / `std::os::fd` 却没声明目标，
其中 **8 个有真实的 Unix 专属方法调用**（`.mode(`、`.read_at(`、`.as_raw_fd(`、`.chown(` 等）。

**丢掉 import 没用**：方法调用还在。而 `.read_at(...)` 不是能随便剥掉的东西 ——
剥掉之后程序的行为就变了。

所以这一桶只有两条路，都不是机械的：

1. **认平台**：编译器知道自己在给 Windows 产出，把 Unix 专属的调用消掉。
   这是「决定程序是什么意思」，而且会**改变语义** —— 对「能不能编过」是正向的，
   但可能掩盖真实问题。
2. **把 Rattle 的 `std` 一起输出**：Rattle 的 `os` 模块是跨平台的抽象，
   程序该走它而不是 Rust 的 `std::os`。那是第 4 节的内容。

（顺带一个实测：Rattle 的 `std/src/os/unix/` 里**只有 `net`，没有 `fs`**，
而 15 个文件导的是 `std::os::unix::fs::*`。所以那些 import 在 Rattle 的 std 里也不存在。）

### 3. nightly 特性（13）

`use core::simd::Simd;` 和 `portable_simd`。输出是对的，是工具链拒绝。

需要：nightly 工具链，或者重写。

### 4. Rattle 自己的标准库（10 + 5 + 更多）

`use std::lang::...`、`use std::os::fd::...`、`std::marker::Model`、`std::sync::Suits`。
Rattle 的 `std` 不是 Rust 的：它有 Rust 没有的东西，也缺 Rust 有的东西。

`use core::simd::Simd` **必须留**，`use std::sync::Suits` **必须丢**，而**在不知道这个路径
指的是哪个 crate 之前，两者长得一模一样**。这就是编译器没有的**名字解析**。

需要：把 Rattle 的库一起输出，或者一张「哪些路径是 Rattle 的」的表。

### 5. Rattle 的 derive（8）

`#[derive(Drop)]` 是 Rattle 的**承诺**（这个类型可以被 drop），不是「生成一个实现」的请求。
没有东西可输出，但也没有东西能让 rustc 忽略它。

### 6. 借用检查（7 + 5 + 若干单个）

`lifetime may not live long enough`、`temporary value dropped while borrowed`。这些文件
**Rattle 自己也拒绝** —— 它们在 `tests/borrowck/` 和 `errors/` 下面 —— **输出被拒绝正是
正确答案**。语料把它们算成失败，因为它分不清「本该失败的文件」和「本该通过的文件」。

### 7. 剩下的零散项

trait 解析（`method not compatible with trait`）、老 edition 的 let 链、Rattle 的记号
（`⊥`、`≡`、`λ`）、Rattle 展开的宏。

## 为什么 386 是上限

上面每一桶最后都指向同一件事：**这个编译器不输出它依赖的库。**

一个 Rattle 程序写的 `HashMap`、`BTreeMap`、`thread::spawn`、`sleep`，来自 Rattle 的 `std`。
而 `emit` 只输出程序自己的 token —— **库不在里面**。所以程序里凡是引用 Rattle 库的名字，
输出的 Rust 里就没有定义，rustc 报 `cannot find`。

这不是 bug，是**模型的上限**：编译器把「程序」和「库」当成同一个东西输出，而它们不是。

### 一个实测的例子

`Rattle/library/std/tests/collections/loose_collections/src/main.rt`：

```rattle
use std::lang::rust::native as lawful;
let converted: lawful::HashMap<u32, u32> = table.into_native();
```

`lawful` 是 Rattle 自己那套集合类型的别名。丢掉 import，`lawful::` 就没人定义了 ——
**它需要的是库，不是另一个 import。**

### 打破它需要先打破一个环

| 要什么 | 缺什么 |
|---|---|
| 输出 Rattle 的 std | 模块加载器（std 是几百个文件） |
| 模块加载器 | 被内联的模块**自己**要能编 |
| Rattle 的 std 能编 | 它到处是 `sys::` 调用和跨 crate 导入 —— 正是本编译器解析不了的 |

这就是为什么模块加载器量过两次都是净亏损（379 / 381 对 433）：
**它把模块内联进来，于是模块的内容也得编过，而它们编不过。**

### 哪些是真的修不了

| 桶 | 数量 | 为什么
|---|---|---|
| `portable_simd` | 13 | 需要 nightly 工具链，输出是对的 |
| lifetime / borrowck | 12+ | Rattle 自己也拒绝这些文件，失败是正确答案 |

**这两类不该算作编译器的失败**，但只有前者能在文件里看出依据（`#![targets]` 那种声明）。
borrowck 那批的「本该失败」写在 harness 的期望里，不在文件里，所以按路径猜不严谨，没有跳。

### 为什么这条路走不通（实测，已推翻我原来的判断）

我原先写的「根本出路是把 Rattle 的 `std` 一起输出」——**这句是错的，撤回去。**

实测数据：

| | |
|---|---|
| Rattle 的 std | **336 个文件，67,736 行** |
| `std::lang::rust::native` 的依赖闭包 | **766 / 812 个文件（94%）** |
| 任意顶层 std 模块的闭包 | **748-767 / 812** |

**也就是说：输出 Rattle 的 std = 输出几乎整个库（748 个文件，6 万多行）。**

而这在架构上做不到 —— 这个编译器编 **1,400 行**的 `compiler.rt` 就要 16 GiB 提交内存。
它永远编不动 6 万行。**这不是工程量大，是架构不成立。**

### 我原来还有一处事实错误

我说过「Rattle 的 std 到处是 `sys::` 调用」。**实测是 0 处** ——
整个 `Rattle/library/` 里 `sys::` 出现 **0 次**。`sys::` 是 **shim 的命名空间**，不是库的。

而且 std 的跨 crate 导入**全部是 Rattle 自己的 crate**（`crate`、`core`、`os`、`alloc`、`access`、`heap`）——
**零个 Rust crate**。所以 Rattle 的 std 在 Rattle 自己的生态里是自足的，
它不是「依赖 Rust std 的一层壳」，而是一个完整的平行实现。

### 那么剩下的桶该怎么办

既然库不可能输出，剩下的就只能按**测量口径**和**语义**分开处理：

| 桶 | 数量 | 该怎么办 |
|---|---|---|
| `E0583 cross-file` | 14 | 需要模块加载器 —— 实测两次都是净亏损（379 / 381），已回滚 |
| `std::os::unix` | 14 | 平台相关，需要语义判断（见上一节） |
| lifetime / borrowck | 11 | **Rattle 自己也拒绝这些文件** —— 失败是正确答案，不该算 |
| `E0433 module or crate` | 8 | 需要 Rattle 的库（`lawful` 那类别名），不可行 |
| 其余 | 零散 | 需要 Rattle 的库 |

**结论：386 → 393 之后，这个编译器在「不输出库」的前提下已经到顶了。**
剩下的 255 个文件里，**大多数需要 Rattle 的库，而那在架构上做不到**；
少数（14 个跨文件、14 个平台）需要别的机制。

**所以真正该做的下一步不是继续压这个数字，而是承认它的含义：**
这个编译器的定位是「能把一个自包含的 Rattle 程序翻成 Rust」，
而不是「能编 Rattle 自己的标准库」。语料的 393/648 就是这个定位的度量。

## 怎么读一个桶

```
python tools/classify.py
```

数字是**第一处错误**属于该类的文件数。有多个错误的文件只出现一次，归到 rustc 先报的
那个，所以修好一个桶会把文件**挪到下一个桶**，而不是挪到「接受」。这就是为什么接受数
是跳跃式变化的。

每条都带一个命中的文件名，所以一个桶可以这样复现：

```
build/compiler.exe path/to/file.rt > out.rs
rustc --crate-type lib --emit=metadata --edition 2024 out.rs
```

## 更重要的检查

语料数字说的是「这个编译器能读 Rattle 的多少源码」，**不是「它对不对」**。后者由
`bootstrap.py` 回答：它让编译器**自己检查自己**（stage 2 必须是不动点），用参考答案
检查 `expr.rt` / `lex.rt` / `tok.rt`，并跑 `TestDemos/` 下的每个测试程序。

两个都跑。`bootstrap.py` 回答「编译器能不能用」，`corpus.py` 回答「它能走多远」。
