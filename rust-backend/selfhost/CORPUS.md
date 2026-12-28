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

## 剩下什么，各自需要什么

**没有一个是 token 问题。** 每一类都是不同的工作。

### 1. 跨文件（20）

`mod steps;` 指向一个编译器从不读的文件，而它一次只编一个文件。`E0583` 就是整桶。

需要：模块加载器，以及把多个文件编进一个 crate 的办法。

### 2. 平台相关的代码（20）

`use std::os::unix::fs::OpenOptionsExt;` 然后 `.mode(0o777)`。Rattle 自己的 `os` 模块
带平台分裂；输出不带，而 `.mode` 在 Windows 上不存在。

丢掉 import 没用 —— 那个方法调用还在。编译器得**认出平台专属调用并剥掉**，那是关于
「程序是什么意思」的决定，不是解析。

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
