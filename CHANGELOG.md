# Rattle-Svpts 相对上游的全部改动

中文原文。英文版本见 [`CHANGELOG.en.md`](CHANGELOG.en.md)。

上游：`anthropics/rattle` @ `3237c1496bb7566637d2bacf51c67d8c984d4e56`（main，2026-12-18）。
三个仓库的初始提交都记录了这个 SHA。本文件是**这台机器上做的每一处改动的权威清单**，
包括改了什么、为什么、以及取舍。

改动分三类：

1. **AnTT 的 Windows 移植** —— 让证明助手在本机跑起来。上游只支持 unix。
2. **修 bug** —— 有的是上游 issue 里报的，有的是在跑通管线时撞出来的真 bug。
3. **新增的转译器** —— `rust-backend/`，上游没有的东西。

---

## 1. AnTT：Windows 移植（`AnTT/`）

| 提交 | 主题 |
|---|---|
| `ff7b45ca` | Port AnTT to Windows |
| `c8583646` | Windows: a real build id, and process memory from the Win32 API |
| `e8fd6a3e` | Silence the ELF build id reader on Windows |

### `ff7b45ca` —— 平台抽象

所有平台调用收拢到新的 `antt-platform` crate：unix 用 `libc`，Windows 用 Win32。其余代码
照旧写 `antt_platform::mmap` 等等。

新增的 `antt-platform` 覆盖：`mmap`/`munmap`/`mprotect`/`madvise`、`getrlimit`/`sysconf`、
`_exit`、`signal`/`raise`、`write`、`kill`、`getpgrp`/`tcgetpgrp`、`prctl`、`FileExt`、
`file_number`。

**一处非等价实现，是故意的**：Windows 对每个已提交页收 commit 费，所以一个 ≥16 MiB 的映射
整体保留、用 vectored exception handler 每次提交 4 MiB；`PROT_NONE` 的映射在 `mprotect` 里
提交。这样 `antt-appendvec` 的保留语义不变。

同时 `antt-facade` 也改用 `antt_platform::FileExt`（提交 `45333e67` 一并做的），否则它
在 Windows 上编译不过。

结果：`antt check` 在 `x86_64-pc-windows-msvc` 上接受标准库和 Rattle 的 logic 库。
见 `AnTT/WINDOWS.md`。

### `c8583646` —— 缓存需要稳定的构建 id

缓存要给正在运行的可执行文件一个稳定 id。Windows 没有 GNU build id note 可读，
所以 id 改成**可执行文件自身的 SHA-256**（`antt_bytes::hash::Sha256`），每进程算一次。

`antt-meter` 读 `/proc` 拿 resident、空闲内存和机器内存，Windows 上全返回 `None`，
于是什么都没监控。`antt-platform` 改用 `GetProcessMemoryInfo` 和 `GlobalMemoryStatusEx`
回答这些；`antt-cli` 的 peak RSS 改用峰值工作集，而不是 0。

效果：同一文件第二次 `antt check` 会说 `from the cache ON TRUST`。

### `e8fd6a3e`

Windows 上 ELF 的 build id 读取器会抱怨，静音它（id 已经是文件哈希，不需要它）。

---

## 2. AnTT：两个上游 issue（`AnTT/`）

| 提交 | 主题 |
|---|---|
| `edb2918e` | Two reported bugs: antt fmt's replacement, and control characters in project names |

### #167 `antt fmt` 的替换

原来 `antt fmt` 把新文本写到临时文件再改名覆盖原文件，于是文件丢了 owner/group，
硬链接被拆开；名字接近长度上限时直接失败。

现在：文件有别的名字时**原地写**（别的名字也能看到新文本）；临时名做短；
连短临时名都太长时回退到原地写。unix 上临时文件会 chown 回原 owner/group。

### #223 项目名里的控制字符

`antt check` 直接引用项目文件的名字，于是 `"name"` 或 mounts 键里的控制字符
被原样送到终端。`check_module_segment` 和 `check_segment` 现在像别的项目文件报错一样
把名字**写出来**。

---

## 3. Rattle 参考前端：四个修复（`Rattle/`）

| 提交 | 主题 |
|---|---|
| `bde79816` | reference: resolve a trait method call to the impl's own function |
| `f8e333ec` | reference: build a closure's body function on every pass |
| `45333e67` | antt-facade: three reported bugs |
| `4d2211cc` | reference: look for a type parameter in the types namespace |

### `bde79816` ——  trait 方法调用解析不到函数

`LangItems.own_method` 恒为 `λ _ _. none`。通过已知 impl 调用方法时，降级到
`Mir.method`，而 `Mir.method` 不命名任何函数，调用就一直是「未解析」。

按真编译器实现：impl 的 trait → trait 的第 index 个方法 → impl 里同名的成员。
`reference/src/Encoding/Lang.antt`。

### `f8e333ec` —— 闭包体从没被建出来

`closure_value` 只在 builder 有 draft 时建闭包体。而一个函数的第一遍没有 draft，
于是 `Bodies.closures` 是空的，`lower_closure` 没东西可降级。

真编译器把闭包体放在 drafting 之后的独立阶段建（`compiler/elaborate/src/lib.rt` 的
`add_closures`）。参考前端现在**每一遍都建**。`reference/src/Elaboration/Closures.antt`。

### `45333e67` —— 两个上游 issue + facade 的 Windows

- **#187** `public_functions` 把 `pub` block 里的私有函数也列成 public。block 里的声明
  由自己的标记决定 public，不由 block 决定：`Decl::Mutual` 和 `Decl::Module` 现在传
  `false` 下去，而不是 block 的 `is_public`。
- **#193** `binds_elsewhere` 给每个 λ 的 binder 从 0 编号，于是「一个 λ 是另一个的整个
  体」时内层不接着外层的位置走。antt 把 `λ a. λ b. t` 读成 `λ a b. t`，所以内层的位置
  现在接着外层的。
- `interface.rs` 也改用 `antt_platform::FileExt`。

### `4d2211cc` —— 类型参数问错了命名空间

`as_parameter` 用 `values` 命名空间查，那里只有 const 参数，于是写 `[T; N]` 时 `T`
丢失了。改成问 `types`。`reference/src/Names/WrittenTypes.antt`。

这个修复是 `vec` 用例能不能过前端的关键。

---

## 4. 新增：`rust-backend/` —— MIR → Rust 转译器

上游没有的东西。详见 `rust-backend/README.md`。这里记**与上游的设计差异和取舍**。

### 路线选择：转译，而不是后端

上游的 `compiler/` 有 83 万行，后端定理是关于 x86 后端的。这里**复用 AnTT 前端**
（`Rattle/reference/`，用 AnTT 写的），把它的 MIR 打印成 Rust，交给 `rustc`。

- **得到**：不碰 `compiler/`；任何能跑 `rustc` 的平台都能出原生二进制。
- **失去**：后端定理不覆盖这条路。安全论证变成 TypeScript 那种——源码查过，
  产物仍要过 `rustc` 的借用检查，转译器本身成了新的可信基座。
- **证明被擦掉**，这是 `--unproved` 形态：产出一个没有定理在背后的原生二进制。

### 前端修复与转译器修复的分工

有些 bug 在前端（第 3 节），有些在打印器。判断依据是：**前端拒绝，就是前端的 bug；
前端接受但 Rust 编译不过，就是打印器的 bug。**

打印器（`rust-backend/src/Rust.antt`）修的六处：

| 问题 | 修法 |
|---|---|
| 调用点不打类型实参，`Box::new` 打成 `fn new<G0>(…) -> Box<Box<u8>>` | `Mir.function` 带 `List GenericArg`；`funcref` 打 `::<…>`；`type_arg_name` 区分「函数自己的参数」和「表里的项」。 |
| `[T; 3]` 打成 `[(); 0]` | term index 是**全局编号**：`< parameter_count` 是参数，`≥` 是表项。`ty`、`type_arg_name`、`const_text`、`term_name_at` 全部减 `parameter_count`。 |
| 裸指针的 `load` 移动了非 `Copy` 值，Rust 拒绝 | `deref` 打 `::core::ptr::read(::core::ptr::addr_of!(…))`。 |
| 普通 place 也走 `ptr::read` 时，`closure`/`for_loop` 报 `cannot take address of a temporary` | 只有 `deref` 走 `ptr::read`，普通 place 保持 `unsafe { place }`。 |
| `[value; n]` 打成 `[value; 0]` —— repeat 的长度在类型里 | `Mir.intrinsic (Mir.repeat (Mir.array _ n))` 从类型里取 `n`。 |
| 一切 intrinsic 打成 `0` | `Mir.intrinsic (Mir.system_call name) args` 打 `unsafe { name(args) }`，unsafe 计数也计它。 |

### 三个 crate

`real.py` 给程序三个 crate：`core`（marker traits、`Fn`/`FnMut`/`FnOnce`、`Deref`/`Index`/`From`、
`Option`/`Iterator`/`IntoIterator`/`Range`）、`alloc`（`Box`）、`mystd`（`Vec`）。
名字不叫 `std` 是因为项目已挂载 `std`（→ `AnTT/lib`），重名会被拒。

`alloc` 里另有一个 `sys` 模块放系统调用声明（`#[system_call]` 只在 crate 名为
`alloc`/`os`/`std` 时被接受）。

### `real.py` 里两处硬编码上界

`functions_rust`、`all_type_ids_from`、`all_called_from`、`called_rust`、`unsafe_program_from`
原来都写死 `64`（「前 64 个是核心库」）。加入 `mystd` 后 `main` 的 id 超过 64：
函数缺失（`cannot find function f64`），unsafe 计数偏少（AnTT 317 vs Rust 37 ——
实际是只数了前 256 个函数）。现在是 256 / 512。

**取舍**：这仍是上界，不是原则性极限。应该改成程序真实的函数数。

### 一处 MIR 的表达限制（不是 bug）

`define_in` 对 `a_data_type`：

```
| a_data_type _ variants ↦
    if is_empty owner.generics.parameters
    then define_plain_type variants      -- 具体类型：字段保留写下的类型
    else pure [ data_type owner.id (repr_of variants)
                  (map (λ variant. length variant.fields) variants) … ]
```

**有泛型参数的类型走 `data_type`**，字段类型一律是 `Mir.generic (字段序号)`，
**字段里写的 `[T; 3]` 在 MIR 层就丢了**。

所以 `struct Vec<T> { data: [T; 3] }` 无法表达（`Vec { data: a }` 的 `data` 期望 `T`）。
可用形态是字段本身就是参数类型：`struct Vec<T> { data: T }` + `from(x: T)` + `Index`。
`matrix` 的 `vec` 用例用的就是这个。

---

## 5. 当前状态与验证

| 套件 | 结果 |
|---|---|
| `rust-backend/run_tests.py`（MIR 语料，16 个手写 MIR 程序） | 16 / 16 |
| `rust-backend/verify.py`（9 个程序 × 5 道门，含 Miri） | 9 / 9 |
| `rust-backend/matrix/run.py`（38 个特性用例） | 38 / 38 |
| `TestDemos/mahjong/checks/crosscheck.py`（23 手、60+ 杠读法） | 23 / 23 |
| `rattlec simple.rt -o simple.exe` | 跑通，返回 42 |
| `antt check reference` | 22 库 / 385 模块 / 7289 声明 / 0 not |

五道门：AnTT 前端 verdict → `rustc` → Miri → unsafe 计数（MIR 的 `load`/`store`/`address_of`
数 = Rust 的 `unsafe {` 数）→ 期望值。

`matrix` 的 `combined` 是唯一「特性会相遇」的用例：一个程序里同时用结构体+方法、枚举+match、
递归、多参调用、数组、元组、闭包、for、while、位运算、cast、Box、Vec、裸指针，
16 类特性，端到端 131，Miri 干净，unsafe 51/51。

## 6. 一次误判，以及交叉验证的价值

`TestDemos/mahjong/`（日麻向听检测器）一度被认为暴露了打印器缺陷，结论是
错的。记下来，因为错误的"证据"看起来很像对的。

**误判**：看到工具对 `1m1m1m1m2m3m4m5m6m7m8m9m9m9m` 判为和牌、对
`1m1m1m2m3m4m5m6m7m8m9m9m9m` 列出全部 9 张听牌，就断定算法和打印器都错了，
并给出"dfs 函数体内数组索引出现 0 次（同一文件其它地方 390 次）"作为证据。

**三处都错了**：

1. 行号划错段。`)[` 在整个 dfs 里出现 **390 次**，数组索引生成正常，
   `src/Rust.antt` 的 `place` 一直有 `Mir.element_of` 分支。
2. 手算错了。`1m1m1m1m2m3m4m5m6m7m8m9m9m9m` 确实能和：
   `111 刻 + 123 顺 + 456 顺 + 789 顺 + 99 雀头`，14 张刚好用完。
3. 听牌列表也是对的。把 `diag` 打印出的分解路径逐条点清后确认。

**纠正方法**：写一个与向听公式完全无关的独立检查 ——
枚举雀头，再回溯出 4 个面子（`TestDemos/mahjong/checks/win.rs`）——
对拍同一批手牌。独立实现给出相同答案，工具是对的。

教训：验证一个"看起来错"的结果，要用**另一条算法路径**，而不是更快地
下结论。matrix 的 38 个用例全是小函数，这类判断只能靠工具自己。

## 7. TestDemos/mahjong：一个真实工具，现在整个都是 Rattle

`TestDemos/mahjong/` 是一条完整链路跑通一个非测试程序的例子：
Rattle 源码 → 前端 → MIR → Rust → rustc → 原生 exe，读命令行、打印。

**`main.rs`（266 行）已经没有了** —— 检测器、参数解析、杠读法枚举、三种牌型、
数字打印全在 `mahjong_cli.rt` 里，剩下的 Rust 只有系统调用 shim。

三种牌型，三条路径，取最小值：

| 牌型 | 在哪 | 做法 |
|---|---|---|
| 4 面子 + 1 雀头 | `mahjong_cli.rt`（Rattle） | DFS 枚举一切分解，取 `8 - 2×面子 - 搭子 - 雀头` 的最小值 |
| 七对子 | `mahjong_cli.rt` | 数 ≥2 张的牌种数 |
| 国士无双 | `mahjong_cli.rt` | 13 种幺九是否齐、是否有对 |

**杠不从牌面推断。** `11123333444555` 是一个完全合理的非杠和牌
（111 刻 + 234 顺 + 333 刻 + 444 刻 + 55 雀头）—— 看到四张 3m 不代表那是杠。
所以默认模式把一手牌的**每一种读法都列出来**（无杠、单杠、多杠），逐种给出
向听，按杠数排序；只列规则允许的状态（剩余手牌 + 每杠 3 张 = 13 听或 14 和）。
`--kan <tile>` 是精确模式：指定杠，其牌不在手牌里，不做推断。

听牌列表按牌型分段：一手牌可能同时接近常规形和七对，等的牌不同。

验证：`checks/crosscheck.py` 运行**最终 exe**，与三条独立路径对拍
（面子手枚举雀头 + 回溯 4 面子；七对数对子；国士查幺九）。
用例 23 手，覆盖 60+ 个杠读法，全过；每个读法单独比对。

要让这件事成立，一共加了三个系统调用（都进了 `Encoding/Lang.antt` 的白名单）：

| 名字 | 为什么需要 |
|---|---|
| `rattle_args` / `rattle_arg_byte(i)` | 原生 `inputs` intrinsic 需要后端的 `input_bounds_id`，参考前端没有；而指针不能走（见第 9 节） |
| `rattle_count(tile)` | 让 C 侧解析牌面，Rattle 就不必遍历字符串 |
| `rattle_kongs()` | 精确模式要认得 `--kan` |

## 8. 系统调用：Rattle 程序现在能直接 I/O

`src/Rust.antt` 里 `Mir.intrinsic _ _ = "0"` 把一切 intrinsic 打成 0。现在
`system_call` 有了实现：

```
rvalue ... (Mir.intrinsic (Mir.system_call name) args) = "unsafe { " ++ name ++ "(" ++ args_str g args ++ ") }"
```

`unsafe_ops_rvalue` 也把它计入（一个操作一个 unsafe）。

Rust 侧的入口是一个 shim（`real.py`/`verify.py`/`matrix/run.py` 的 wrapper
都会注入）：`write`/`read` 走 `std::io`，因为 `libc` 在 Windows 上没有
`_write`，签名也和 Linux 不同（`count: u32`、返回 `i32`）。

跑通：

```
$ python real.py 'use alloc::sys; fn main() -> u8 { let b=[104u8,105u8]; let p=&b[0]; unsafe { sys::write(1u32,p,2usize) }; 0u8 }'
himain = 0
```

Rattle 源码直接写 stdout，没有手写外壳。

argv 也通：`sys::args()` 给出 `std::env::args()` 的静态缓冲，下列程序把第一个参数
（可执行文件路径）写到 stdout：

```
$ python real.py 'use alloc::sys; fn main() -> u8 { let p = unsafe { sys::args() }; unsafe { sys::write(1u32, p, 4096usize) }; 0u8 }'
D:\...\real.exe\0\0\0...
```

后来又加了两个按索引的入口，因为**指针不能走**：

| 名字 | 作用 | 为什么需要 |
|---|---|---|
| `rattle_arg_byte(i)` | 取参数的一个字节 | `p + i` 被拒（`Mir.further` 的边界契约无法为变量下标证明） |
| `rattle_count(tile)` | 直接给某牌的计数 | 让 C 侧解析牌面，Rattle 就不必遍历字符串 |
| `rattle_kongs()` | 数 `--kan` | 精确模式要认得杠 |

两个查清的事实：

* `#[system_call]` 不是随便哪个 crate 都能用。`Names/Attributes.antt` 的
  `attributes_of in_core` 只在 crate 名为 `alloc`/`os`/`std`（或 crate 0）时把它
  列入白名单；放在 `mystd` 里会被拒（`an unknown attribute`）。
* **argv 走一条自己的路。** `env::args()` 的底层是 `core::operations::inputs()`
  （`#[intrinsic = "inputs"]`），它在 `Encoding/Lang.antt` 里映射到 body 的
  `Intrinsic`，**没有 `of_mir` 映射**，降级在 `compiler/body/specs/Intrinsics.antt`
  且需要后端的 `input_bounds_id`（=2001）—— 参考前端没有。四种返回类型都被拒
  （`not a type`）。

  所以改用 `system_call` 加自定义名字。目前白名单里多了四个：

  | 名字 | shim 做什么 |
  |---|---|
  | `rattle_args` | `std::env::args()` 拼成的 4096 字节静态缓冲，`\0` 分隔 |
  | `rattle_arg_byte(i)` | 取上面那个缓冲的第 `i` 个字节 |
  | `rattle_count(tile)` | 直接给某牌的计数（C 侧解析牌面） |
  | `rattle_kongs()` | 数 `--kan` |

  这四个都是本地对上游的扩展，理由同上：上游对应的机制要么需要后端
  （`inputs`），要么在参考前端不可达（指针遍历）。

## 9. 指针不能走，`[value; n]` 曾经丢掉长度

两条限制，都是实测出来的。

**一、指针不能走。** `Mir.further`（`p + i`）带一个边界契约，参考前端无法为一个
变量下标证明它不越界，所以 `p + i` 被拒（`a bound doesn't hold`）。遍历缓冲
只能用**按索引的访问器**：`rattle_arg_byte(i)`。

**二、`[value; n]` 曾经被打成 `[value; 0]`。** `repeat` 的长度在**类型**里
（`Mir.repeat (Mir.array _ n)`），打印器只读了值。现在它从类型里取 `n`：

```
rvalue ... (Mir.intrinsic (Mir.repeat (Mir.array _ n)) args) =
  "[" ++ args_str g args ++ "; " ++ dec n ++ "]"
```

第 9 节原先记的「递归 + 数组值语义卡住」也是这一类：`mahjong_cli.rt` 之所以
一开始编译不了，真实原因只是**漏了 `use alloc::sys;`**。找到之后，同一个
文件里递归 DFS、`[u8; 34]` 参数与返回、`while` 循环就一起工作了。

## 10. `rust-backend/rattlec`：一条命令编译 Rattle

`rattlec input.rt -o output.exe` —— 同一条链路，现在是一个程序：

    Rattle 源码 → AnTT 前端 → MIR → Rust 打印器 → rustc → 原生 exe

它做的四件事：

1. 把源码渲染进 `template.antt`（`__SOURCE__` 处），写到输出旁边的 `build/`；
2. 跑 `antt check`；
3. 跑 `antt nf all_rust`，把 Rust 拿回来；
4. 写 `program.rs`，调 `rustc`。

`template.antt` 是从 `real.py` 提取的项目。程序生成代码里出现 `write(` 或
`rattle_args(` 时，注入 shim（shim 里含 `write`/`read`/`rattle_args`/`rattle_arg_byte`/
`rattle_count`/`rattle_kongs`）；再补一个 `main` 调程序自己的 `main`，于是退出码
就是它的答案。

纯 Rust、无依赖，`cargo build --offline` 即可。

路上修掉的实现细节（都已提交）：`antt` 要求文件在库的 `src/` 下；项目 JSON 里
Windows 路径的反斜杠要写成正斜杠；`MaybeUninit` 要导入；`rustc` 的 `-o` 要绝对
路径（它的 cwd 是 `build/`）；模板里 Rattle 文本字面量的 `\\n` 要还原成 `\n`。

验证：`rattlec simple.rt -o simple.exe` → 运行返回 42。

## 11. 新增：`rust-backend/selfhost` —— 用 Rattle 写的编译器，能编译自己

`compiler.rt` 是一个用 Rattle 写的 Rattle → Rust 编译器。`rattlec` 把它编成原生
程序，那个程序再编 `compiler.rt`，之后每一代产出的 Rust 都**逐字节相同**。

    rattlec compiler.rt      -> compiler.exe      （第 0 代）
    compiler.exe compiler.rt -> Rust -> rustc     （第 1 代）
    gen1 compiler.rt         -> Rust -> rustc     （第 2 代）
    ...
    每一代与第 1 代逐字节相同

`tools/generations.py` 跑任意代并要求全部一致。引导脚本跑 3 代；单独跑过 5 代，
结果相同。二进制从第 1 代起稳定在 158720 字节（第 0 代 486912，因为那是 rattlec 编的，带完整 shim）。

### 它做什么

子集最初就是 `compiler.rt` 自己用到的那部分。因为语法和 Rust 足够接近，发射器
（emitter）沿着 token 走，只改写不同的地方：

| 源码 | 产出 | 为什么 |
|---|---|---|
| `use ...;` | 丢掉 | 产物用不到 |
| `#![total]` | 丢掉 | Rattle 自己的属性，Rust 没有对应写法 |
| `sys::write(...)` | `write(...)` | shim 里就叫这个 |
| `sys::arg_byte(...)` | `rattle_arg_byte(...)` | shim 里叫这个 |
| `ui::heading(...)` | `ctl_heading(...)` | shim 里每个控件叫 `ctl_` |
| `&str` | `&'static str` | Rust 要生命周期，Rattle 的给不出 |
| `fn main` | `fn rattle_main` | 包装器调它 |

其余原样复制，每个 token 后加空格——Rust 不在乎空白，够解析即可。

产物只有程序本身。shim（给系统调用一个函数体）和包装器（把 `rattle_main` 的返回值
变成退出码）由驱动方补，也就是 `tools/wrap.py`。这个分工也正是两条路径可以对比的
原因。

### 分词器

「复制 token」只有在 token 对的时候才成立，而这部分占了工作量的大头。下面这些现在
都是一个 token，而它们先前都会被切开、加空格，变成 Rust 拒收的东西：

| | 是什么 | 切开之后 |
|---|---|---|
| `"a\nb"` | 字符串字面量 | `" a \ n b "`，未知转义 |
| `'\u{10061}'` | 字符字面量 | `' \ u { 10061 } '`，两个码点 |
| `'a` | 生命周期 | `' a`，未闭合的字符字面量 |
| `1.5f64` | 带小数的数字 | `1 . 5f64`，指数没有数字 |
| `⊤` | 一个字符，三字节 | 三个 token，编码被打断 |

`.` 只在后面跟数字时才算小数的一部分，所以 `1.foo()` 仍然是「对数字调方法」。
`'` 除非后面能闭合一个字符字面量，否则是生命周期，所以 `'a'` 是字符而 `'a` 不是。

同样是一个 token 的：`->` `=>` `==` `!=` `<=` `>=` `&&` `||` `::` `..` `+=` `-=` `*=`
`/=` `<<`。`>>` 故意留成两个，因为 `Vec<Vec<u8>>` 需要两个。

### 检查

发射之前，编译器收集每个 `fn` 的名字和元数，再走一遍 token 找调用点：一个标识符
后面跟 `(`，前面不是 `fn`、`::`、`[`、`$`、`.`，也不是关键字或 prelude 名字。

两种错误的处理方式不同，而且是有意的：

- **元数不对 → 拒绝。** 定义就在本文件里，元数已知，不可能是误报。`count_args` 走
  括号列表，只在顶层数逗号，所以 `f(a, g(b, c))` 是两个参数，`f([1, 2, 3])` 是一个。
- **名字未定义 → 只警告。** 没有「这个文件导入了什么」的表，一个本文件没定义的
  名字可能是库函数、trait bound、别的文件的枚举变体、或者一个函数类型的参数。这些
  都和「调用了没写的函数」长得一模一样。在语料上，这个区分是拒绝 413 个文件和拒绝
  24 个文件的差别。

报错带行列号，从词法器已经记下的字节偏移数出来。没有位置的错误在真文件里没法用，
第一版就是只有 `bad call: helper`。

### 拿别人的程序去撞

编译器最初只是为它需要的子集做复制，子集是读自己的源码定下来的。之后拿它去编
**不是为它写的**程序，每一类发现如下。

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
- 闭包参数表里的逗号不是参数分隔符。`nested(|_, _| {})` 被读成两个参数。`|` 前面
  是 `(` `,` `=` `{` `;` `=>` 时现在会开一个闭包，里面的逗号不算。

**列表不是平的。** 四个，全在 `count_args`：

- 以 `[` 或 `(` 开头的参数被算成零个参数，因为深度在见到任何东西之前就上去了。
- `List<'a, T>` 里的逗号被算成分隔符。
- `[1, 2, 3]` 里的逗号被算成分隔符。
- 一个作为比较的 `<` 让尖括号深度一直开着，吞掉整个列表。
  `self.push(if digit < 10 { ... })` 被算成零个参数。

**不是 token 的。** 六个，全在分词器：`=>` 被拆成 `=` 和 `>`；`<<` 被拆成两个
`<`，各开一个永不闭合的尖括号；非 ASCII 字符按字节取；字符串、字符、生命周期、
带小数的数字全被拆开加空格。

**一个只有长大后才出现的限制。** `compiler.rt` 到了 4996 个 token，超过表容量的
4096，编译自己时产出被截断、少了 7 个 `}` 的文件。表现在 8192。

**一个程序里的缺陷，不是编译器的。** `lex.rt` 把标签补到 5 字节用零填，然后把零
打进了输出，于是流里带着 NUL 字节。没被发现是因为终端里 NUL 不可见，而抓到它的
那个检查是唯一一个把输出当文本读、而不是当图片看的。

### 语料：720 个文件

```
720 Rattle files
  696 copied
  138 copied, and rustc accepts the result
  558 copied, but rustc refuses (Rattle's own syntax)
  24 refused by the check
```

只有中间那个数字有意义。「copied」只说明编译器没拒；它不声称产物是 Rust。138 个
文件既被复制又被 rustc 接受——**19%**，这才是真实覆盖率。

剩下 558 个带着 Rattle 独有的语法，没有 Rust 写法：`#[derive(Drop)]` 是 Rattle 的
标记，`ensures { ... }` 是断言子句，项的位置上光秃秃的 `21` 是宏展开的残骸，`≡`
是 Rattle 规格语言里的等号。

**一个错了好几轮的度量。** 早先那版用 `rustc --emit=metadata` 构建，而这个选项对
二进制仍然要求 `main`，所以每个文件都被报成 rustc 拒绝：`688 copied, 688 refused`。
分子等于分母，这本该是第一个被注意到的。换成 `--crate-type lib` 之后是 138。更早
那版报「685 of 720」，数的是编译器没拒的文件——衡量的是它多不拒绝，不是它产出
什么。

### 两条路径不能在语料上对比

`tools/equivalent.py` 用两条路径各编同一个程序，跑起来比退出码和输出。这是这里
唯一比对**行为**而不是**文本**的检查，但在语料上几乎测不了。

`rattlec` 走 AnTT 前端，只挂了 `template.antt` 里的 `core`/`alloc`/`mystd`/`ui`。
真程序用 `Vec`、`Result`、`String`，都没挂，于是被拒：一个开头就调
`split_whitespace` 的程序报 `no such macro`。

前 40 个带 `main` 的自包含程序，`rattlec` 只认 2 个。自举编译器 40 个全收，因为
复制不需要库存在。

这不是优点。一条路**深而窄**：懂类型和库，不认识的拒。另一条**浅而宽**：不懂，
所以照抄。它们朝相反方向失败，所以只能在单个程序上比，没法在语料上比。

### 官方示例

`Rattle/bazel/harness/` 三个程序是写 Rattle 的人写的，也是这里第一批**完全不是
为这台编译器写的**程序。每个二三十行，用了宏、trait、`Option`、`?`、`builtin #`
和方言指令。

`protocol.rt` 是个库——常量、宏、trait、两个 impl——编译器复制它，rustc 接受为
Rust 库。这是这台编译器走到最远的地方：别人写的真程序，被一个用该语言自身写的
编译器编译。

`plain.rt` 和 `with_io.rt` 复制不了，因为它们带着 Rattle 自己的机制：
`#![dialect(Rust)]` 声明文件用什么方言写，`builtin # with_tests` 指向前端提供的
宏。两者都没有 Rust 写法，rustc 拒绝。编译器原样传过去让 rustc 说，这诚实但没用；
教它一门它没实现的方言会更糟。

## 12. GuiEnv：一个原生窗口

`GuiEnv` 是这套环境的一个图形界面，egui/eframe，本机 cargo 缓存离线构建：

```
guienv.exe
```

左边目录树（四个组件、三个套件、mahjong、rattlec、temp），右边选中项的说明
和运行入口。选中 `mahjong` 时是图形化向听面板：点牌加入手牌，显示向听数。

面板里的向听算法是**独立实现**（回溯枚举雀头 + 面子），与 `TestDemos/mahjong` 的
Rattle 检测器不共享代码，可以互相印证。单测 5 条（听牌、和牌、七对、两个距离）。

`--select mahjong --hand 1m1m1m2m3m4m5m6m7m8m9m9m9m` 直接打开面板并填好手牌，
`--hand ...` 单独用则只打印向听后退出 —— 这样验证不需要鼠标。

### 从 Rattle 到原生窗口，还差什么

**A 已经做了**：`rattlec --gui hello.rt` 打开一个原生窗口，窗口里显示 Rattle 程序的
返回值，一个 run 按钮重新计算。Rattle 写 `fn main() -> u8`，窗口就出来了。

**B（声明控件）还差**：让 Rattle 写 `label("...")` / `button("...")`，而不只是返回一个数。
障碍是**名字**：Rattle 的 `Function` 没有名字，`Declarations` 里也没有函数表
（函数在 `Program.functions : FunctionId → Option Function`），所以打印器只能输出 `f<id>`。
Rattle 侧要声明控件，就得先让打印器把名字带出来。

**C（完整 UI 库）还差**：声明式控件 + 事件回调 + 可变状态。那需要给 Rattle 写一个 UI 库
（现在 `library/` 里只有 core/alloc/std/os），以及让前端支持事件与闭包捕获。
* 要真正交互，得先给 Rattle 写一个 UI 库（声明控件 + 事件回调），那是独立的一轮。

## 13. TestDemos/games：中国象棋与国际象棋，带电脑对手

`TestDemos/games/games.rt`，931 行，整个程序是 Rattle。两套走法生成，一套共用的
极小化极大。

### 状态怎么放

`state` 是 `[u32; 16]`，512 位。棋盘用前 90 格，每格 4 位（第 i 格在
`state[i / 8]` 的第 `(i % 8) * 4` 位）。90 × 4 = 360 位，装得下。

**元数据放在棋盘之后**，不占棋盘格：第 90 格是选中的格子，91 是哪种棋，92 是
结束标志，93 是手数。

第一版把元数据放在第 13/14/15 格，而那是**真实的棋盘格**（第 1 行第 4/5/6 列）。
棋子一旦走到那里，元数据就被覆盖。这个 bug 是因为「状态有 128 格容量、棋盘只用
90 格」这个事实本来就在手边，却没去用。

### 走法生成

一个走法编成 `(from << 8) | to` 的一个 `u32`，装进 256 项的数组。

象棋七种棋子各有规则：将（九宫内一步直走）、士（九宫内一步斜走）、象（田字，
塞象眼，不过河）、马（日字，别马腿）、车（直走遇子停）、炮（不吃同车，吃隔一
个）、兵（向前，过河后可横走）。

国际象棋六种：王（八方向一步）、后（八方向滑行）、车（四方向）、象（四斜向）、
马（八个日字）、兵（向前一步，起点两步，斜吃）。

**没做**：王车易位、吃过路兵、兵的升变（升变一律变后）。

### 将军

象棋要额外检查**将帅照面**：同一列中间无子。这不是「某个走法能吃将」，而是局
面本身不合法，所以 `facing` 单独查。

### 电脑

极小化极大 + alpha-beta，深度 2，评估只有子力。深度 2 是「我走一步你看一步」，
够它不白送子，离会下棋还远。加深是指数代价：象棋开局 42 步，深度 3 就是
42 × 42 × 42 次求值。

### 验证

`rust-backend/selfhost/tools/games.py` 编译它，用一段 Rust 外壳调它的函数：

```
xiangqi occupied=32 legal=42 reply_legal=1
chess   occupied=33 legal=20 reply_legal=1
xiangqi grids=1 cells=90
chess   grids=1 cells=64
```

- `legal` 是初始局面的合法走法数。**象棋 42，国际象棋 20**，两个都是已知值。
  这两个数字是整条链上最硬的证据：不可能靠猜对，任何走法生成的错误都会改变它们。
- `grids`/`cells` 是 `view` 推的控件流：一个网格，90 格和 64 格。这证明壳会画出
  正确的棋盘。
- `occupied=33`（国际象棋）是因为统计扫了 128 格，把 `state[91]` 的游戏标记也算
  进去了；真实是 32。

### 顺带修的两处

**空字符串字面量**。`""` 在 MIR 里是零个常量，`static_value` 打出 `[, 0]`，
Rust 拒收。现在空串打 `[0]`（一个 NUL，因为类型是 `[u8; 1]`）。Rattle 的 `elim`
不允许在分支里引用被匹配的值，所以空/非空要分成两个 case。

**token 表上限**。`games.rt` 有 8777 个 token，超过当时的 8192，编译器静默截断，
产出少了 3 个 `}` 的文件。上限提到 16384，并且**溢出时明确报错**而不是截断：
`tokenize` 现在会看「源码没完而表满了」，`main` 打印 `too many tokens` 并退出。

### 一处没做成

`rattlec --gui` 走 `antt nf all_rust`，那个命令的输出有 1 MiB 上限，超过就截断
并说「只有开头被打印」。加 `--whole` 能解决，但 `unquote` 是按「最后一行带引号
的字符串」解析的，`--whole` 的输出格式不同，会把正常路径也弄坏。所以没改。

窗口里的棋盘因此是用 `games.py` 读控件流验证的，不是用窗口看的。

## 14. 写死的常量：清点与处理

这一节记的是**同一类问题的第四次出现**，所以值得写下来。

### 四处

| 在哪 | 写死的是什么 | 怎么坏的 |
|---|---|---|
| `.gitignore` | `GuiEnv/target/`、`rust-backend/rattlec/target/` | 目录一移动就失效，`git add -A` 暂存了 3972 个构建文件 |
| `compiler.rt` | token 表 16384、名字表 1024 | 程序更大时静默截断 |
| `rattlec/template.antt`、`real.py` | `functions_rust program 256`、`unsafe_program_from p 512` | 加一个库就可能漏函数 |
| `rattle_args` 的 argv 缓冲 | 4096 字节 | 参数更长时截断 |

### 怎么处理的

**路径**：`.gitignore` 改成 `**/target/`。路径写死的规则在目录移动时不会跟着动，
`target/` 到处都有，所以按名字匹配而不是按位置。

**token 表**：提成 `const TOKENS: usize = 16384usize;` 和 `const NAMES: usize = 1024usize;`。
溢出**报错**而不是截断：`tokenize` 看「源码没完而表满了」，`collect_names` 和
`collect_variants` 看「表满了」，`main` 打印 `too many tokens` / `too many names`。

**函数上界**：提成 `abbrev pub function_ceiling : ℕ`，`rattlec` 检查 `main_id`，
超了报明确的错。它不能完全消除——`Program` 不提供函数总数，任何遍历都得选一个
停下的地方。它是个**递归深度**而不只是计数（`functions_rust` 不是尾递归），所以
调大要付栈的代价，这一点写在注释里了。

**argv 缓冲**：改成动态 `Vec`，和旁边的 `rattle_arg_byte` 一致。原来那个用
`vec![0u8; 4096]` 但**没有 truncate**，返回的是整个 4096 字节，后面全是 0。

### 没处理的

**领域值不该处理**：90（象棋盘）、64（国际象棋盘）、34（麻将牌）、8×8 的棋盘格数。
这些是问题本身的形状，不是「够不够大」的问题。

### 修的时候发现的一个真 bug

`collect_variants` 的溢出判断写成了 `if m < n`，而 `m` 是**内层循环**的索引——
enum 后面还有代码时 `m < n` 成立，于是**每个带 enum 的程序都报 `too many names`**。
`features.py` 的 `enum` 用例立刻抓到了（`enum refused: too many names`）。

判断应该写在「表满了」那个分支里，而不是「循环正常结束」的地方。

### 一句

四次里有三次是**静默截断**：不报错，只是少给你一点。这类问题只能靠
「输出比预期短」或者「数量对不上」发现。现在四处都会明确说。

## 15. 编译器直接产出二进制

**之前**：编译器把 Rust 打到 stdout，`tools/wrap.py` 读它、补 shim 和包装器、再调
`rustc`。整条链有一个 Python 环节。

**现在**：

```
compiler file.rt -o out.rs "rustc -O out.rs -o out.exe"
```

编译器自己写完整的 `.rs`（shim + 程序 + 把 `rattle_main` 的返回值变成退出码的
包装器），自己调 `rustc`，产出**原生二进制**。

实测：`compiler.exe expr.rt -o /tmp/k1.rs "rustc -O /tmp/k1.rs -o /tmp/k1.exe"` 得到
137216 字节的 exe，运行 `2+3*4` 输出
`fn main(){std::process::exit((2+3*4) as i32)}`。自编译产物 `compiler.exe
compiler.rt` 得到 294912 字节。

### 为此加的七个系统调用

| 名字 | 作用 |
|---|---|
| `rattle_open_file(name, create)` | 开文件，返回 fd |
| `rattle_close_file(fd)` | 关文件 |
| `rattle_write_str(fd, s)` | 写整个字符串 |
| `rattle_redirect_arg(n)` | 把 fd 1 指向 `argv[n]` |
| `rattle_run_arg(n)` | 执行 `argv[n]` |
| `rattle_load_arg(n)` | 把 `argv[n]` 当文件读进来 |
| `rattle_loaded_len()` / `rattle_loaded_byte(i)` | 读刚加载的文件 |

`write_str` 收整个字符串而不是缓冲区和长度，因为 **Rattle 程序不能遍历 `&str`** ——
它只知道 `RefStr { bytes: *const u8 }`，走不了下标。所以 `emit` 把整段文本一次交给
shim。

`load_arg` / `loaded_len` / `loaded_byte` 是**自举的前提**：`compiler.rt` 的源码超过
Windows 命令行 32767 字符上限，传不进来，只能从文件读。

### 命名统一

两条管线对 `sys::x` 的映射本来不一样：

| | `sys::write` | `sys::open_file` |
|---|---|---|
| `rattlec` | `write`（特例） | 属性里写什么就是什么 |
| 自举编译器 | `write`（特例） | `rattle_open_file`（统一加前缀） |

新加的调用**两边都叫 `rattle_x`**，`rattlec` 的属性也这么写。这是跟
`rattle_arg_byte` 学的 —— 它一开始就这么叫，所以从来没出过问题。

### 两个真 bug

**`arg_start` 读错地方。** 它用 `src()` 扫参数块，而 `src()` 在 `load_arg` 之后读的是
**已加载的文件**，不是参数块。所以 `-o` 完全看不见，一切输出到 stdout。改成
`arg_byte` 直接扫。

**路径里的反斜杠。** `run_arg` 把命令交给 `sh`，而 `sh` 把 `\` 当转义：
`D:\simpletasks\...` 到了那里成了 `D:simpletasks...`。驱动脚本改用
`Path.as_posix()`。

### 一个副作用：控件流解析器统一

`wrap.py`、`games.py`、`gui.py` 各自有一份解析控件流的代码，**其中两份对 button 和
tile 的解析是错的**。麻将和棋盘没有 button，所以从没暴露。现在统一成 `wrap.tally`，
三处都走它。

### bootstrap 也改了

`bootstrap.py` 现在让编译器直接产出二进制，不再经过 `wrap.py`。`gen 1/2/3` 依然逐字节
相同 —— 定点没有变，只是到达它的路径短了一环。

`guienv`（工作台）也进了 bootstrap：`guienv run lines=21` 证明它真的执行了
`run_tests.py` 并读回输出。

## 16. 七个控件，与两个新样例

这一轮加的是**控件**，不是机制：流还是 kind 字节加定长参数，但多了 7 种。

### 新增的控件

| kind | `ui::` | 参数 | 画成 |
|---|---|---|---|
| 9 | `separator` | — | 一条横线 |
| 10 | `progress` | 现在, 上限 | 进度条，带百分数 |
| 11 / 12 | `scroll` / `scroll_end` | — | 之间是一层纵向滚动区 |
| 13 | `link` | 文本, id | 透明底的一行，点了给 id |
| 14 | `spacer` | 点数 | 一段空白 |
| 15 | `selectable` | 文本, id, 选中 | 选中项，像列表里的当前行 |

`scroll` 只有一层，没有嵌套。所以 shell 不需要维护栈：按两个标记把控件列表切成
三段，中间那段进 `ScrollArea::vertical().max_height(360.0)`。

### `draw` 从 `update` 里抽出来

滚动区要把同一段控件列表渲染两次（`scroll` 之前、之中、之后），所以那段 `match`
不能再留在 `update` 的闭包里 —— 抽出成 `fn draw(ui, controls, clicked, moved)`。

抽的时候踩了三个坑，都是「能编译但不对」那类：

1. **`self` 在自由函数里不存在**。滑块要调 `on_value`，原来那行是
   `self.state = ...`，抽出来就编译不过。改成 `draw` 把 `(id, v)` 交回 `moved`，
   由 `update` 去改 state。
2. **`min_size([34.0, 34.0])`**：`egui` 要 `Vec2`，不是数组。
3. **`match` 各臂类型不一致**：`ui.separator()` 返回 `Response`，别的臂返回 `()`。

### 一个把失败当成功的检查

`--gui` 编窗口项目时只看了 `Command::output()` 的 `Err`，也就是「cargo 能不能启动」，
**没看退出码**。于是 `cargo build` 失败时，它照样去 spawn 上一轮留下的
`target/release/rattle-window.exe`。

结果是：`--gui` 打开的窗口是**三天前**那个程序的（`ls` 显示 exe 的时间戳是
12-25 19:45），而 `rattlec` 退出码 0、一句报错都没有。上面那三个编译错误就是这么
藏起来的 —— 窗口一直「能开」，只是开的不是当前程序。

现在失败会打印 cargo 自己的 stderr 并返回失败码。

顺带说明：窗口的像素抓不到。egui 用翻转链的交换链，GDI 的 `CopyFromScreen` 和
`PrintWindow(PW_RENDERFULLCONTENT)` 都只拿得到后面的桌面（本机桌面是一片纯蓝，
两次抓取都返回同一片蓝）。所以控件流是**两边各数一遍对拍**：`wrap.tally` 在
Python 侧按 kind 数，`RATTLE_WINDOW_LOG=1` 让窗口打印它解析出的数目，16 个数逐位
相同。

### 两个新样例

`TestDemos/gallery/`（104 行）：16 种控件各一份，是「加一个控件，先看它能不能到
窗口」的最短路径。16 个 kind 全在流里，数目与程序画的一致。

`TestDemos/calculator/`（118 行）：加减乘，`state` 四格。它证明控件能**写**状态，
不只是读。`checks/keys.py` 7 条按键序列全过。

两个都走 `rattlec`，因为 104 与 118 行都在 `antt nf` 的 1 MiB 上限之内 —— 于是这条
路也被跑到了。两个都进了 `bootstrap.py`，并且**加了退出码检查**：它们的脚本失败时
是 `SystemExit`，返回码 1、没有输出，原来的写法会当成通过。

## 17. 渲染器，与让每个样例都能开窗口

### 为什么要有渲染器

第 16 节说了：egui 窗口的像素抓不到。当时用「两边各数一遍」验证控件流，但那
只给出数字，看不出布局。所以渲染器自己画。

### `render.py`

`rust-backend/selfhost/tools/render.py`：

    cd rust-backend\selfhost\tools
    python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png

**真的是字节**：它用自举编译器编程序，用一个把 `ui_take()` 写到文件的 harness
跑出控件流，再用和 `wrap.tally` 同一张 kind 表解析。

**画的是近似**：按 shell 的布局（垂直流、grid 按列、scroll 画成带框的区域）、
shell 的颜色（暗色主题、cell 的四种底色）、shell 的宽度（820）画。不是截图。
够看清一个程序长什么样，而且完全确定、可重复。

实测（PIL 统计像素）：

| 程序 | 尺寸 | 内容 |
|---|---|---|
| `gallery` | 820×1436 | 16 种控件，1150 种颜色 |
| `games` | 820×490 | 90 格棋盘：浅 55125 像素、深 55125 —— 各 45 格 × 35×35 |
| `calculator` | 820×542 | 16 格键盘 |
| `guienv` | 820×448 | 9 个按钮 |
| `mahjong_gui` | 820×286 | 34 张牌 |

games 那两个 55125 是硬证据：`55125 = 45 × 1225`，`1225 = 35 × 35`，正好是
45 个浅格和 45 个深格。90 格的棋盘画对了。

### 每个样例都能 `--gui`

`mahjong`、`games`、`guienv` 的 `build.py` 原来只产控制台 exe。现在都能加
`--gui`：

    cd TestDemos\games; python build.py --gui

只有 `rattlec` 有窗口（它建 egui 壳并打开），自举编译器只产出控制台程序，
所以 `--gui` 一律走 `rattlec`。`mahjong` 的 `--gui` 编的是 `mahjong_gui.rt`
—— CLI 与 GUI 是同一个检测器的两个前端。

实测（`window controls` 那 16 个数，按 kind 0 到 15）：

    guienv        [2, 9, 0, 1, 0, 0, 0,  0,  0, ...]   选中后 [3, 9, 0, 2, ...]
    games         [2, 0, 0, 1, 0, 0, 0,  1, 90, ...]
    mahjong_gui   [2, 2, 1, 1, 0, 0, 34, 0,  0, ...]

三份都与各自的 `wrap.tally` 逐位相同（`games` 是 90 格，`mahjong` 是 34 张牌）。

代价：`--gui` 每次都跑两遍 `antt nf` 再跑一遍 `cargo build`，`games`（931 行）
实测约 10 分钟。能开窗口，但不适合当开发循环。

### `--gui` 的旧式回退路径一直是坏的

`guienv --gui` 第一次构建失败，两个错误：

    error[E0425]: cannot find function `decode` in this scope
    error[E0061]: this function takes 1 argument but 0 arguments were supplied

`decode` 是给旧式 `label` 用的（把 4 字符的 `u32` 解成字符串），**从来没定义过**。
而 `guienv.rt` 里有个 `label` 函数带参数。

关键在于：程序有 `view` 时，`__VIEW__ == 0` 那个分支**永远不执行**，但 rustc
照样编译它。所以一段死代码里的错误，会让整个窗口构建失败。

修法是**有 `view` 时不生成那段代码**（`label` 与 `run` 都填空串），并补上
`decode`（没有 `view` 的程序还要用它）。

这也解释了这个 bug 为什么一直没被发现：所有样例都有 `view`，那条路从没被
真正走过 —— 而它一旦被编译就过不去。

顺带：`render.py` 需要一个 `pub fn view`，`wrap.py` 里那段「把入口改成 pub」
的替换提成了 `wrap.publicize()`，`tally` 与 `render` 共用。

## 18. 标出可走的位置，以及顺手挖出来的四个 bug

### 要补的那件事

第 17 节结束时记了一句：`cell` 有第四种底色（3，浅蓝），但 `view` 只用 0/1/2，
所以选中棋子之后不标能走到哪。

现在标了。`view` 里加一个 `targets(state, sel)`：跑一遍 `gen_all`，对每个走法
`legal`，把目标格标成 1；`shade2` 优先选中（2）、其次目标（3）、最后按
`(列 + 行) % 2` 的浅色（0）或深色（1）。

### 一、`gen_chariot` 只走一个方向

补上之后 `target` 还是 0。调试发现 `gen_all` 返回 42 个走法，**没有一个 from=81**
—— 而 81 是红车。

`gen_chariot` 是：

    fn gen_chariot(...) -> usize {
      slide(out, n, s, i, 0u32, 1u32)     // 只有向下
    }

`slide` 走一个方向。车要四个。红方在底部（第 9 行），向下立刻出界 —— **红车
完全不能动**。

修成四个方向（`0,1` / `0,8` / `1,0` / `8,0`，其中 8 表示 -1）。`count_legal`
从 42 变成 46，差的 4 正是两只红车各两步。

手工数过（车贡献 0 的那版）：车 4、马 4、相 2、仕 2、帅 1、炮 24、兵 5 = 42，
与修之前一致，所以 46 是修好之后的值。

这个 bug 一直在，只是没人走车 —— 电脑用 `best_move`，红车动不了它就从不选车。

### 二、`state[90]` 装不下 90 格

`get`/`put` 一位只有 4 位（0..15）。`on_click` 把 `cell + 1` 存进第 90 格，
点第 81 格就是 `82 % 16 = 2` —— **选中的其实是第 1 格**。

`put` 不 mask，`get` mask，所以存进去的是 82、读出来是 2。只看 `get` 的调试
会以为是别的问题。

修法：选中格存在 `s[12]`（整个 u32）。棋盘只到 89，第 12 个 u32 整格空着。

### 三、窗口打开是空棋盘

`games.py` 用 `start(0u32)` 摆初始局面，但 shell 初始化的是 `state: [0; 16]`。
于是窗口里是空棋盘 —— 能开，能点，什么都没有。

修法：shell 找 `start()`（无参数，返回初始 state），有就调。`games.rt` 的
`start(game)` 拆成 `start()`（默认中国象棋）与 `start_kind(game)`（`games.py` 用）。

### 四、`games.py` 把元数据也算成棋子

`occupied` 数 0..128，而 90..95 是元数据。国际象棋的 `state[91] = 1` 被算成
一个棋子，所以一直报 `chess occupied=33`。改成数 0..90，现在是 32。

### 验证

    xiangqi occupied=32 legal=46 reply_legal=1
    chess   occupied=32 legal=20 reply_legal=1

渲染图（点红车，id 82）：底色统计 `target = 2450 px = 2.0 cells` ——
正好两个目标格，各 35×35。

## 19. 窗口更像一个窗口，以及第十七种控件

### 窗口的五处

上一轮的壳能用，但不像一个窗口：

1. **内容超出就看不到**。`CentralPanel` 直接放控件，`gallery` 渲染出来 1466 高，
   窗口只有几百 —— 下面一半根本点不到。现在整个面板套一层 `ScrollArea`，
   程序自己用 `scroll` 划出的那块照旧（嵌套）。
2. **窗口太小**。`NativeOptions::default()` 给多少是多少。现在 900×720，最小
   600×400。
3. **标题永远是 "Rattle"**。开两个窗口分不出谁是谁。现在标题是程序名 ——
   `rattlec games.rt --gui` 开的是 `games`。
4. **主题跟系统**。渲染器按暗色画，窗口可能是亮色，两边对不上。现在明确
   `Visuals::dark()`。
5. **每次打开都回到默认大小**。现在 `persist_window: true`，拖过的大小会记住。

### 第十七种控件：`input`

kind 16，参数是 文本 / id / 当前值，画成一个 `DragValue`（拖动改数字）。
改变时走 `on_value(state, id, new_value)` —— 和滑块同一个通道，所以程序不用
多一个回调。

它补的是「程序要一个数字」这个最常见的缺口：`calculator` 现在只能按键输入，
有了 `input` 可以直接拖。

`gallery.rt` 加了一个（`ui::input("拖动改这个数", 30u32, n)`），所以
`gallery 17 kinds` 现在是 17 个数。

### 改动落在六个地方

加一个控件要过六处，缺一处就是「窗口少一块，程序不报错」：

| 地方 | 改了什么 |
|---|---|
| `rattlec/template.antt` | `ui::input` 推进流（kind 16 + 文本 + id + 值） |
| `rattlec/src/main.rs` 的 `SHIM` | `ctl_input`，让自举编译器也发得出来 |
| `rattlec/src/main.rs` | `Control::Input`、`parse` 的 kind 16、`draw` 的 `DragValue` |
| `selfhost/compiler.rt` | `SHIM_TEXT` 重生成（13888 字节） |
| `selfhost/tools/wrap.py` | `KINDS` 17 项、`tally` 的数组 17、kind 16 的参数 |
| `selfhost/tools/render.py` | `parse` 认 16、画一个输入框 |

`gallery.py` 的期望也加了 `input: 1`。

### 验证

    gallery 17 kinds, all as drawn

渲染 `gallery`：820×1466，`input=1`，其余 16 种不变。

## 20. 文本输入、下拉/菜单/标签页、标题分级

### 五种新控件，22 种

| kind | `ui::` | 参数 | 画成 |
|---|---|---|---|
| 17 | `text_input` | 文本, id | 输入框；回车提交 |
| 18 | `select` | 标题, id, 当前, 风格 | 一组选择 |
| 19 | `select_end` | — | 一组选择的结尾 |
| 20 | `heading2` | 文本 | 二级标题（18 号） |
| 21 | `heading3` | 文本 | 三级标题（15 号） |

`select` 的**风格**：`0` 下拉（`ComboBox`）、`1` 菜单按钮（`menu_button`）、
`2` 标签页（一行 `selectable_label`）。三种共用一个机制，所以只有两个 kind。

选项是 `select` 之后、`select_end` 之前的 `selectable` —— 和 `grid` 收 `cell`
同一套路。

### 文本输入怎么把内容交给程序

这是唯一需要新系统调用的一个。Rattle 的 `&str` 是 `RefStr { bytes: *const u8 }`，
没有长度，所以程序不能直接拿一个字符串。

做法和「读文件」一样：输入框回车时，壳把内容写进 `program` 的 `INPUT` 静态，
然后 `on_click(state, id)` 通知程序；程序用 `sys::input_len()` 和
`sys::input_byte(i)` 逐字节读。

两个新系统调用：`rattle_input_len`、`rattle_input_byte`。

### 踩到的坑

1. **`&str` 在模板里提前闭合字符串**。`template.antt` 的 `ui` crate 是一个
   `text "..."`，里面写 `&str` 时那个引号会结束字符串。原来就有的函数也这样，
   所以 `antt` 显然不在那里结束 —— 但**换行**会。
2. **`render()` 把 `\\n` 改写成 `\n`**。模板里要写**两个**反斜杠，生成的
   `Real.antt` 才是 `\n`。我写了单个，`render()` 不动它，`antt` 就当成了真换行。
3. **`TEMPLATE` 是 `include_str!`**。改 `template.antt` 必须重编 `rattlec`，
   否则跑的还是旧模板。
4. **`INPUT` 在 `program.rs`，`draw` 在 `main.rs`**。两个文件，所以要
   `pub static mut` 加 `program::INPUT`。
5. **`ui.data_mut` 要 `egui::Id`**，不是 `u32`。
6. **`Control::Select` 在循环开头处理，但 `match` 里也要有分支**，否则 Rust
   报 non-exhaustive。

### 验证

    gallery 22 kinds, all as drawn

渲染 `gallery`：820×1778，`input=1`、`text_input=1`、`select=3`、
`select_end=3`、`heading2=1`、`heading3=1`，其余 16 种不变。

## 21. 表格与树

### 五种新控件，27 种

| kind | `ui::` | 参数 | 画成 |
|---|---|---|---|
| 22 | `table` | 列数 | 表格开始 |
| 23 | `row` | — | 一行 |
| 24 | `tcell` | 文本 | 一个单元格 |
| 25 | `table_end` | — | 表格结束 |
| 26 | `tree` | 文本, id, 深度, 展开 | 树的一行 |

表格是 `table` 之后、`table_end` 之前的 `row` 与 `tcell`，第一行是表头（加粗）。
和 `grid` 收 `cell` 一样，只是单元格没有底色 —— 表格不需要棋盘那四种。

树只画**缩进 + 箭头 + 文字**：`深度` 决定缩进（每级 14 点），`展开` 决定箭头是
`>` 还是 `v`。展开与折叠是**状态**，壳不管；点一行给 `on_click(id)`，程序自己改。

箭头用 ASCII（`>`/`v`），因为 egui 的默认字体没有制表符（`▸`/`▾` 会画成方块）。

### 文件选择器为什么没做

`GetOpenFileNameW` 要一个 `OPENFILENAMEW` 结构，二十多个字段，顺序不能错；
`comdlg32.dll` 得自己 `extern "system"` 声明。一次写对的概率不高，而写错了
只会得到一个不弹的对话框 —— 不报错。留给下一轮。

### 验证

    gallery 27 kinds, all as drawn

渲染 `gallery`：820×1968，`table=1`、`row=3`、`tcell=9`、`table_end=1`、`tree=3`。

## 22. 画布、列宽、文件选择器

### 七种新控件，34 种

| kind | `ui::` | 参数 | 画成 |
|---|---|---|---|
| 27 | `canvas` | 宽, 高 | 一块画布开始 |
| 28 | `fill` | x, y, 宽, 高, 颜色 | 一个填充矩形 |
| 29 | `line` | x0, y0, x1, y1, 颜色 | 一条线 |
| 30 | `mark` | x, y, 文本, 颜色 | 一点文字 |
| 31 | `canvas_end` | — | 画布结束 |
| 32 | `tcol` | 宽 | 表格一列的宽度 |
| 33 | `file_pick` | 文本, id | 一个打开文件选择框的按钮 |

颜色是 `0xRRGGBB`，一个 u32。

**画布用逻辑坐标**：程序在它自己定的空间里画，壳按面板给的宽度缩放。
`canvas(260, 120)` 在一块 800 宽的面板里会被放大，在窄面板里缩小。

**表格的列宽**由 `table` 之后、第一个 `row` 之前的 `tcol` 声明。表头留在滚动区
**外面**，内容在里面 —— 那就是「可滚动表头」。

**文件选择器**用 `GetOpenFileNameW`，`OPENFILENAMEW` 手写在 `#[cfg(windows)]` 里，
选中的路径走 `INPUT`（和文本输入同一个通道），再 `on_click(id)`。

### 一个参数顺序的坑

`mark(x, y, text, rgb)` 在 `wrap.py` 的 `COUNTER` 里写成了「先跳 text 再跳 8 字节」，
而流里是 **x, y 在前，text 在后，rgb 最后**。

表现很具欺骗性：`fill`/`line`/`mark` 都数到了，**`canvas_end` 是 0** —— 解析在
`mark` 之后走错位置，后面全部错位。数字看起来「差不多对」，只有末尾几个是 0。

### 验证

    gallery 34 kinds, all as drawn

渲染 `gallery`：820×2362，`canvas=1`、`fill=2`、`line=1`、`mark=1`、
`canvas_end=1`、`tcol=3`、`file_pick=1`。

## 23. `antt nf` 崩溃的调查

### 现象

`rattlec compiler.rt -o compiler.exe` 报：

    rattlec: ...\antt.exe failed:

冒号后面**什么都没有**。

### 第一步：让消息说实话

`run()` 只把 stderr 拼进消息，而**崩溃不写 stderr** —— 所以消息是空的。
改成报退出码、stdout/stderr 的字节数、以及 stdout 前 400 字符。

然后看到了：

    code Some(-1073741819)   =   0xC0000005   =   ACCESS_VIOLATION

**是段错误**，不是「构建失败」。

### 排除掉的

| 怀疑 | 怎么验的 | 结果 |
|---|---|---|
| 提交内存不足 | 杀掉占 5.4 GB 的残留 `antt`（提交 4.7→9.3 GB）；limit 降到 8/4 GiB | 都崩 |
| 新的 `SHIM_TEXT`（13627→18406 字节） | 用 `git HEAD` 的旧 `compiler.rt` | 也崩 |
| ui crate 变大（16→34 个函数） | 截断回 16 个函数 | 也崩 |
| `antt.exe` 本身坏了 | `cargo build -p antt` | 1.98s，无需重编 |
| `SHIM_TEXT` 太大（再压到 14257） | 去掉注释重编 | 也崩，已回退 |

### 缩小到临界点

| `--memory-limit` | 结果 |
|---|---|
| 1 / 2 / 3 GiB | `ResourceLimit`（正常报「内存不够」） |
| **4 / 8 / 32 GiB** | **段错误** |

**内存不够时它优雅报错，内存「够」时它崩** —— 崩在分配失败的路径上。

### 根因

这台机器的**提交**状况：物理 97.9 GB（空闲 38 GB），**提交空闲 9 GB**，**无页面文件**。

`antt` 会**预留**大量提交（FACT 里记过「34 个保留共 135 GB」）。4 GiB 的 limit 下
它分配失败，而失败路径上访问了不该访问的地址。

**这是 `antt` 的 bug**：分配失败应该返回错误，不是访问冲突。

### 做了的修法

**拆分 `ui` crate**（`template.antt`）：从一个 2263 字节的 `text` 拆成 7 个条目
（根 + `ui` + basic 13 / board 7 / pick 4 / table 6 / draw 6 个函数）。

**没修好崩溃，但修了语法**：之前 `antt` 报 `expected ')' here, found ']'`，
拆完能解析了，然后在处理时崩。

顺带记下 `files` 的三个写法细节（手写的，容易错）：元素之间要逗号
（`[ text "ui", text "basic" ]`）、`[` 后要有空格（否则 `antt` 把 `[text` 读成
一个名字）、路径是**名字列表**不是元组。

### 当前影响

- **`bootstrap.py` 的 `gen 0` 失败**（`rattlec` 编 `compiler.rt` 崩）—— 这是回归
- **`--gui` 与渲染器不受影响**（它们走 gallery 那条路，34 个数逐位一致）
- `compiler.exe` 还是 19:21 的旧版，`gallery.py` 能过

### 三个选项

1. **加页面文件**（比如 16 GB）。最直接有效：提交上限从 98 GB 到 114 GB。
   但这是改系统设置，没动。
2. **查 `antt` 的分配失败路径**（`AnTT` 仓库），让它返回错误而不是崩。
   上游修复，影响面大但一劳永逸。
3. **减少 `compiler.rt` 的计算量**（不是大小）。最不确定。

## 24. `antt nf` 的内存：从 640 GiB 到 16 GiB

### 根因：`--memory-limit` 是**每个 task** 的

`antt nf` 的两个参数：

- `--memory-limit SIZE` —— **每个 task** 的 values 最多用多少
- `-j N` —— 最多 N 个线程；**默认等于 CPU 的逻辑核数**

这台机器 **20 核**，而 `rattlec`、`real.py`、`matrix/run.py` 里写死的是
`--memory-limit 32GiB`：

```
32 GiB（每 task） × 20 核 = 640 GiB 保留
```

一台 16 GB 的机器当然必死。**不是 `antt` 算 `compiler.rt` 需要 640 GiB，是它被要求
预留那么多。**

### 实测

| 配置 | 结果 | 峰值 |
|---|---|---|
| 20 核 × 32 GiB（旧） | 段错误 | — |
| `-j 1 --memory-limit 8GiB` | exit 0，1.36 MB 输出 | — |
| `-j 2 --memory-limit 8GiB` | exit 0，1.36 MB 输出 | **9215 MB** |
| `--no-cache -j 1 --memory-limit 12GiB` | 段错误 | — |
| `--no-cache -j 1 --memory-limit 16GiB` | 段错误 | — |

**带缓存的路径峰值 9.2 GB，16 GB 的机器带得动。全量重编要更多。**

### 改了什么

`rattlec`、`real.py`、`matrix/run.py` 三处的字面量换成：

```rust
fn nf_jobs() -> String  { env RATTLE_JOBS,   默认 "2"    }
fn nf_memory() -> String { env RATTLE_MEMORY, 默认 "8GiB" }
```

**保留量从 640 GiB 降到 16 GiB 上限，实际峰值 9.2 GB。**

### 还差一步：全量重编

`--no-cache` 在 12 GiB 和 16 GiB 都段错误。**这就是 `bootstrap.py` 的 `gen 0` 为什么
还失败** —— `rattlec` 每次重写 `Real.antt`（`--gui` 要换 source），缓存于是失效。

**所以对 16 GB 的机器**：

| 场景 | 行不行 |
|---|---|
| `rattlec --gui` | 行（峰值约 9 GB） |
| `rattlec -o out.exe`（缓存热） | 行 |
| `rattlec -o out.exe`（缓存冷） | **不行**，要更多 |
| `bootstrap.py` | **不行**，停在 `gen 0` |

### 又一层：`rattlec` 做了两次 elaboration

`rattlec` 先跑 `antt check`，再跑 `antt nf` —— 但 `nf` **自己就会 check**。

于是一个程序要 elaboration **两次**，两次的中间结构一起占内存。去掉那次多余的
`check` 之后，**带缓存的 `compiler.rt` 在 4 GiB 下成功**。

### 全量的精确数字

`--no-cache`（没有缓存可借，也就是 `bootstrap` 的 `gen 0` 面对的情况）：

| `--memory-limit` | 结果 |
|---|---|
| 3 GiB | `ResourceLimit` |
| 4 GiB | `ResourceLimit` |
| 5 GiB | `ResourceLimit` |
| 6 GiB | `ResourceLimit` |
| **8 GiB** | **段错误** |
| 12 GiB | 段错误 |
| 16 GiB | 段错误 |

**内存够的时候崩，不够的时候报错** —— 和最初 3 GiB / 4 GiB 的分裂是同一个形状，
只是阈值挪了。**这是 `antt` 的 bug，调 limit 绕不过去。**

### 一个额外的发现：`antt` 对绝对路径段错误

同样的参数：

```
antt nf ... src/Real.antt        → exit 0
antt nf ... D:/.../src/Real.antt → exit 139（段错误）
```

`rattlec` 原来传 `canonicalize` 后的绝对路径，所以每次都走崩溃那条。已改成相对
路径 `src/Real.antt`（cwd 就是 `temp/rattlec`）。**这是 `antt` 的上游 bug。**

## 25. 根因：commit 的粒度

### 之前的判断错了

第 23 节说这是「`antt` 的 bug：内存在够的时候崩，不够的时候报错」。**那个结论是错的**。

真正的机制在 `antt-platform` 的 `demand`：它把大映射 `MEM_RESERVE` 起来（不提交），
每次触碰缺页就提交一块。**块的大小是 `CHUNK`**。

`commit_span` 会**向下对齐到 `CHUNK` 的起点**：

```rust
let from = (at & !(CHUNK - 1)).max(start);
let to = (from + CHUNK).max((at + len).min(end)).min(end);
```

`CHUNK` 原来是 **4 MB**。活动在 `CHUNK` 末尾附近的一次触碰，会把**整块 4 MB** 提交 ——
而这块里只有末尾几个页真的要用。**浪费的是四分之三**。

累加起来：`compiler.rt` 的全量 elaboration 提交了 **2349 块 × 4 MB = 9.4 GB**，
而这台机器只有 **9 GB 提交**（无页面文件）。第 2349 次 `VirtualAlloc` 被拒，
`commit` 返回 false，`CONTINUE_SEARCH`，没人接手 —— **exit 139，零输出**。

**「内存够时崩、不够时报错」的真相**：那是两个**不同**的上限。
`--memory-limit` 管**每个 task 的 values**；`commit` 管**整个进程提交了多少页**。
前者够、后者不够时，就崩。

### 修法

`CHUNK` 从 **4 MB 降到 1 MB**。对齐浪费从 75% 降到 75%/4 的绝对值 —— 同一块里
浪费的绝对量从 3 MB 变成 0.75 MB。

实测（`compiler.rt`，全量 `--no-cache`，`-j 1 --memory-limit 7GiB`）：

| 块大小 | 结果 |
|---|---|
| 4 MB | **exit 139，零输出**（2349 次提交，9.4 GB，被拒） |
| **1 MB** | **exit 0，1.45 MB 输出**（同一资产） |

### 结果

`bootstrap.py` 回来了：`gen 0  rattlec  690176 bytes`，然后一路到 `mahjong`，**exit 0**。
它从 ui crate 变大之后就一直坏着 —— 现在这个结论可以收回了。

`rattlec` 和 `real.py` 的默认改成 `-j 1 --memory-limit 7GiB`（原来是 `-j 2 --memory-limit 4GiB`）：
**耗尽的是提交总量**，一个任务配大 limit 比两个小 limit 好。

### 一个副产品

`antt` 现在**提交被拒时会说话**（第 24 节的 `commit` 失败路径）：

```
antt: out of committed memory: the system refused more pages
(the usual cause is a small commit limit with no page file).
```

而不是静默的 0xC0000005。那个改动让这次的根因**能被看见** —— 在它之前，
所有调查都只有「崩了」这一条信息。

## 26. 从「陈列控件」到「搭界面」

### 布局：`hbox` / `end`

之前壳只有**一个轴** —— 所有东西垂直堆叠，想并排只能用 `grid` 或 `table`。够陈列控件，
**不够搭界面**：左边工具栏、右边画布这种结构做不出来。

`hbox`（kind 34）开始一段水平排列，`end`（kind 35）结束它。**它们能任意嵌套**，
而且嵌套是真递归：`draw_from` 接收起始位置、返回停在哪，`hbox` 里能再放 `hbox`。

其他容器都不嵌套：`grid` 吃掉后面连续的 `cell`，`select` 吃掉 `selectable` 直到
`select_end`，`table` 吃掉 `tcol`/`row`/`tcell` 直到 `table_end`，`canvas` 吃掉
`fill`/`line`/`mark` 直到 `canvas_end`。**`hbox`/`end` 是唯一成对且可套的一对。**

渲染器画不出横向（它的画布是垂直的），所以 `hbox` 的内容**缩进**表示，能看出嵌套和
里面有什么。真正的并排只在窗口里。

### 富文本：`rich`

kind 36，参数是文本、样式位、颜色。样式位是 1 粗体、2 斜体、4 下划线，可以叠。
颜色是 `0xRRGGBB`，`0` 表示用主题的。

之前所有文字都是**同一种样式** —— 想标一句警告、或者把标题和正文分开，做不到。

### 键盘：`on_key`

第三个回调，可选。**可打印键直接用它的 ASCII**（`b'q' as u32`），其余从 `0x100` 起
（回车、Esc、Tab、退格、四个方向键、Delete、Home、End、PageUp、PageDown）。

`calculator.rt` 用上了：数字、三个运算符、回车（`=`）、Esc（`C`），全部折回
`on_click` —— 状态机只有一份定义。

**一帧一个键**（取第一个按下的）。要两个就分两个帧。

### 指针与拖拽：`on_move` / `on_drag`

`on_move(state, x, y)` 在指针位置变化时触发，`on_drag` 在画布被拖动时触发。
坐标是**面板坐标**，不是控件内坐标 —— 程序自己缩放，只有它知道画布的比例。

`on_move` **只在位置变化时触发**：壳记着上次报告的位置，指针没动的那帧什么都不报。
每帧都报会让 `view` 每帧重建，没有 hover 效果的程序不该为这个付钱。

`canvas` 现在**能画也能交互**了。

### 路径：不再有写死的绝对路径

- `gen_shim.py` 里两个 `D:/simpletasks/anthropic-repos/...`：改成从脚本自身位置算。
- 七个脚本里的 `C:/Users/iamse/.rustup/.../rustc.exe`：改成 `$RUSTC` → PATH 上的
  `rustc` → 裸名字。

**junction 做不到相对**：`rust-backend/miri/target` 指向 `temp/rust-backend/miri`
（因为 `cargo miri` 把 `<workspace>/target` 写死了）。`mklink /J` 会把相对路径
解析成绝对再存，`fsutil reparsepoint query` 显示存的就是绝对路径 —— **没有相对形式**。
所以加了 `dev/repair-links.ps1`：按当前仓库位置重算目标、删旧链接、重建，可反复跑。
移动仓库之后跑一次。

## 27. 间距：让一页能紧能松

### 缺的是什么

每个控件之间的间距都是 egui 的默认值，程序改不了。结果：

- 一长串按钮**只能那么松**，几十行就把窗口塞满；
- 一个稀疏的页面**也只能那么紧**，看着挤在一起。

`spacer`（kind 14）能插空白，但那是**一次性的一段**，不是「之后的控件都这样」。

### `spacing`（kind 37）

参数是水平和垂直间距，单位是点。**从它开始，之后的控件都用这个间距** ——
包括后面才打开的 `hbox` 里的内容。

壳用 `ui.spacing_mut()` 设置，egui 会一直保留到面板结束。所以程序在顶部设一次，
或者中途再设一次（想这一段松一点），都可以。

`gallery.rt` 就是这么用的：

```rattle
ui::spacing(2u32, 2u32);       // 收紧
ui::button("紧凑的一行", 110u32);
ui::button("另一行", 111u32);
ui::spacing(8u32, 4u32);       // 放回默认
```

### 为什么没做字号和颜色

字号已经有三档（`heading`/`heading2`/`heading3`），够了。颜色有 `rich`。

真正的空白是**主题**（背景色、强调色），那要改 `draw` 的签名或者把主题塞进流里。
留到下一轮，因为要决定「程序自己选」还是「窗口统一管」。

## 28. 主题：程序自己挑颜色

### 缺的是什么

每个窗口都是 egui 的暗色主题，程序改不了。想要暖色背景、或者换个强调色，做不到。

### `theme`（kind 38）

参数是背景色和强调色。**从它开始，之后的所有控件都用这一对**。

`0` 表示「这个不动」，所以可以只改背景、留下强调色。

壳用 `ctx().set_visuals()` 设置，egui 从下一帧显示。

### 故意不碰的：`cell` 的四色

`cell` 的底色 0/1/2/3 是**浅格、深格、选中、合法目标** —— 它们**带含义**，不是装饰。
换主题不该把它们改掉，否则棋盘就看不懂了。

所以主题只碰 `panel_fill` 和 `selection` 的强调色。

### 为什么不做字号

字号已经有三档（`heading`/`heading2`/`heading3`），够用。

## 29. `state` 从 16 格扩到 64 格

### 为什么

`state` 是 `[u32; 16]` —— 64 字节。一个「能开发的真实软件」的状态放不下：
一个文档、一张表、一个项目，都不止 64 字节。

这是语言层最硬的限制 —— 不是库的问题，是签名的问题。

### 改法

`[u32; 16]` → `[u32; 64]`（256 字节），一共 79 处、6 个演示程序。

**没有重构**。签名还是那个签名，只是数组长了。现有的程序**一个字都不用改**
（它们只用前 16 格，后面 48 格空着）。

### 谁要跟着改

| 地方 | 为什么 |
|---|---|
| `rattlec` 的 `__WORDS__` | 壳里 `state: [u32; N]` 的大小 |
| 所有 `.rt` 的 `[u32; 16]` | 程序自己的签名 |
| `wrap.py` 的默认 state | `[0u32; 64]` |
| `render.py` 的 `--state` | 同上 |
| `guienv.py` 的 state 字面量 | 16 个元素 → 64 个 |

**踩过的坑**：`games.rt` 里是 `[0u32; 16]`（**带 0**），我的 `sed 's/\[u32; 16\]/.../'`
没匹配上 —— 少了 `0` 就匹配不到。扫的时候要按 **`u32; 16`** 扫，别按
`[u32; 16]` 扫。

### 为什么不再往上扩

256 字节对**单屏程序**够用。**一个文档那么大**的状态仍然放不下 ——
那时候该考虑的是另一件事：**程序自己分配，把句柄放进 `state`**。
那是另一个决定（`state` 里放指针，还是放索引？），不是把 64 改成 4096。

### 验证

```
bootstrap.py  exit=0
  gallery 39 kinds, all as drawn
  calculator ... 7 key sequences agree
  xiangqi occupied=32 legal=46 reply_legal=1
  chess   occupied=32 legal=20 reply_legal=1
  gui   text=2 heading=1 button=2 value=1 tile=34
  mahjong 23 agree, 0 differ
```

六个演示程序**一个都没改行为** —— 它们只用前 16 格。

## 30. 自举编译器：六个 token 错误

### 起点

`corpus.py` 把仓库里每个 Rattle 文件都过一遍编译器，再用 rustc 解析结果。
第一次跑出来的数字是：

```
720 Rattle files
  696 copied
  138 copied, and rustc accepts the result
  558 copied, but rustc refuses
```

**558 个里，大部分不是类型或名字的问题，是 tokenizer 少认了几个 token。**

### 修了什么

| 症状 | 原因 | 修法 |
|---|---|---|
| rustc 读 `32:25:` 当成 item | `warning:` 打到了 **stdout**，和源码混在一起 | 诊断改走 **fd 2**（加 `eput`/`etext`/`eput_num`/`eplace`） |
| `cannot find type Simd` | `use core::simd::Simd;` 被当成 Rattle 的模块丢掉了 | 只有 **非** `core`/`alloc`/`std` 的 `use` 才丢 |
| `expected expression, found =` | `to ^= 9` 被拆成 `to ^ = 9` | `punct_len` 补 `%=` `^=` `&=` `|=` |
| `expected {, found =` | `1..=depth` 被拆成 `1 .. = depth` | `..=` 是**三个字节**，`punct_len` 现在能返回 3 |
| `expected {, found '0'` | `b'0'` 被拆成 `b` + `'0'` | 名字分支先看 `b'` |
| `*word > > 1` | `>>` 被**故意**拆成两个 token，注释说为了 `Vec<Vec<u8>>` | 那条注释是错的：**rustc 自己会拆**。`>>` 是一个 token |

### 一个测试脚本自己的 bug

`corpus.py` 和 `features.py` 把**源文本**当参数传给编译器。Windows 的命令行上限是
32767 字符，`compiler.rt` 自己有 40 KB —— 长的文件根本传不进去。

改成传**路径**（编译器本来就会读文件）。`rustc` 那边也补了 `--edition 2021`：
默认的 2015 会拒绝 `async fn` 和裸的 `use core::`，而语料里这两样都很多。

### 结果

```
720 Rattle files
  687 copied
  382 copied, and rustc accepts the result      ← 从 138
  305 copied, but rustc refuses (Rattle's own syntax)
  33 refused by the check
```

**接受数 138 → 382，2.8 倍。** 接受率 19% → 56%。

`refused` 从 24 涨到 33，是因为 `>>` 和 `..=` 修好后更多文件走到了 arity 检查，
而那里把 Rattle 的 `inl`（和类型的注入）当成了两个参数 —— **误报**，
记在下面「还没解决的」里。

### 剩下的 339 个是什么

按前几条看，**都不是 tokenizer 的问题了**：

- `#[derive(Drop)]` —— Rattle 的派生宏，Rust 里没有
- `portable_simd` —— nightly 特性
- `use o3_sources::Builder` —— Rattle 自己的 crate
- `mod steps;` —— 跨文件模块，一个文件编不了
- `⊥` —— Rattle 的记号，Rust 里不存在
- 宏展开（`macro expansion ends with an incomplete expression`）

这些要**语义**才判断得了，不是再补几个 token 能解决的 —— 这正是「没有类型和名字解析」
那句话的真正含义。

## 31. 语料再上一层：字面量与契约子句

### 起点

第 30 节把 138 提到 382 之后，剩下的失败需要分类，而不是看前十二条。
新增 `tools/classify.py`：把每个文件的第一处失败按形状归类。

前几类里，**最大的三个都是字面量**：

| 数量 | 症状 | 原因 |
|---|---|---|
| 17 | expected at least one digit in exponent | 指数分支嵌在小数点分支里，1e-46 变成 1e - 46 |
| 11 | character literal may only contain one codepoint | char_len 只认单字节字符，单引号 e 重音 被读成 3 字节 |
| 10 | out of range hex escape | b"abÿ" 拆成 b + "abÿ"，落进普通字符串 |

### 修了什么

| 症状 | 原因 | 修法 |
|---|---|---|
| 1e-46 | 指数只在有小数点时才找 | num_end 先看整数后的 e 和符号 |
| byte <<= small | <<= 被拆成 << 和 = | punct_len 补 <<= 和 >>=（三字节） |
| 非 ASCII 字符字面量 | char_len 只处理单字节 | 用 wide_len 量一个码点的字节数 |
| b"abÿ" | b 和字符串分开 | b 前缀统一处理：b'0' b"ab" r"a" r#"a"# br"a" |
| r#"a"# 里的 # | raw 字符串没认 | 新增 raw_len：r、任意个 #、引号、同样的 # |

### 契约子句整体剥掉

Rattle 把规格写在同一个文件里：

    requires { depth < N }
    ensures { result.whole ≡ whole }
    ghost Value = { K };
    panics_only_if { AnttMayPanic };

这些在 Rust 里都没有拼法。留给 rustc，它报的是 unknown start of token 和
⊥，**看起来像 tokenizer 的问题**，其实不是：是一个子句整块都该消失。

所以认识四个关键字，跳过它到第一个 { 的平衡块，再吃掉后面可选的 , 或 ;。

**一个坑**：`tok_is` 要求 `len[i] == n`，而 `ensures` 是 7 字节、`requires` 8、
`panics_only_if` 14。用 n=5 去比永远不成立 —— 起初 `ghost` 能认、别的不能，
就是因为 `ghost` 正好 5 字节。新增 `head_is`：只比前 n 字节，长度由调用方查。

副作用：`ipv4.rt` 那类「`ensures` 里的调用 arity 不对」的误报一起消失了，
因为那个调用本来就在被剥掉的子句里。

### 还没解决的

剩下 305 个里，前几类是：`portable_simd`（nightly）、`mod steps;`（跨文件）、
`cannot find type Builder`（Rattle 自己的 crate）、`#[partial]`（Rattle 的属性）、
下标记号，以及 `λ`（Rattle 的 lambda）。

## 32. 内存墙：一次 mprotect 提交了 64 MB

### 症状

`compiler.rt` 长到 1400 行之后，`rattlec` 在**任何**限额下都跑不动：

```
antt: out of committed memory: the system refused more pages
```

机器上可用 commit 只剩 10-11 GB（qemu 5.5 GB + Cherry Studio 2.7 GB + vmmemWSL 2.6 GB
+ Intel 显卡软件 2 GB 占着），而它要超过 12 GiB。

数字很奇怪：1105 行时 ~9 GB 就够，1400 行要 >12 GB，约合 **8.6 MB/行**。

### 根因：两个常数相乘

`antt-platform` 的 `mprotect` 逐 4 KB 步长**提交整个范围**：

```rust
while at < end {
    if !demand::commit_span(at, 4096, false) { return -1; }
    at = (at & !(4095)) + 4096;
}
```

而 `antt-appendvec` 的 `ensure_writable` **以 64 MB 为单位**推进可写边界：

```rust
let want = upto.div_ceil(CHUNK).saturating_mul(CHUNK).min(self.len);   // CHUNK = 64 << 20
mprotect(start + have, want - have, PROT_READ | PROT_WRITE);
```

所以**每个 appendvec 每越过一次边界，就给 64 MB 页面记账** —— 提交了，但一个字节都没写过。

约 130 个 appendvec x 64 MB 约 **8.3 GB**。正好对上 ~9 GB 的峰值。

**Linux 上没事**：那边 `mprotect` 不提交任何东西。Windows 上提交要算进 commit limit。

### 修法

`demand` 里那个 `writable: bool` **本来就是为这个准备的** —— 之前只在 `mmap` 时设一次，
`mprotect` 从不更新它。

现在 `mprotect` 对 demand 范围**只标「可写」**，返回 0。缺页时 `on_fault` 提交 1 MB、重试指令 ——
**这条路径本来就在**（`commit_span(at, 4096, only_writable=true)`），只是从来走不到。

`PROT_NONE` 保持原样：它的意义就是「碰了就 fault」。

### 实测

`compiler.rt`，1400 行，无页面文件：

| 限额 | 修前 | 修后 |
|---|---|---|
| 7 GiB | — | antt 自己的 ResourceLimit |
| 8 GiB | — | **exit 0，811008 字节** |
| 10 GiB | out of committed memory，exit 3，零输出 | **exit 0** |
| 12 GiB | out of committed memory | **exit 0** |

**需求从「超过 12 GiB」降到「不超过 8 GiB」**，`nf_memory` 的默认值从 7 GiB 改成 8 GiB。

**失败的性质也变了**：以前报的是 OS 拒绝页面，现在报 antt 自己的限额 —— 报出来的
就是真正在生效的那个。

### 解开了什么

`bootstrap.py` 完整跑通，包括 **stage 2 的「逐字节相同」**：`rattlec` 和自举编译器把
`compiler.rt` 变成同样的 Rust。这是内存墙期间所有改动唯一缺的那块验证。

## 33. 还没解决的

1. **真实标准库**。`antt nf` 跑完整 `core` 会在 `antt-terms` 线程因 **commit 内存**耗尽
   而中止（34 个保留共 135 GB，机器 commit 上限 98 GB，无页面文件）。commit 空闲后能过崩溃点，
   随后需要约 2 G 步——是资源问题，不是 bug。前端随后以 `invalid "a slice or a dyn needs a
   pointer"` 拒绝真 `core`：`Names/WrittenTypes.antt` 没有 `macro_type` 分支，库里任何
   宏写的类型都会落到兜底分支。
2. **泛型类型的字段提到自身参数**（第 4 节末）。
3. **除 `system_call` 之外的 runtime**。`map_pages`、`spawn`、`wait`、`wake` 和
   `library/os` 仍打印为 `0`。需要 `std::fs`/`thread`/`sync`/`alloc`。
   `system_call` 已经能用（第 8 节）。
4. **`dyn`、协程、SIMD、原子、函数指针**是占位。
5. **证明被擦掉**（设计如此）。
6. **自举编译器没有类型和名字解析**（第 11 节）。它只检查调用点的名字在不在本文件
   里、元数对不对；没有作用域（局部变量和函数同名分不清）、没有类型、发射器走的还是
   平铺 token 流而不是树。语料里剩下 558 个文件编不过，全都需要这三样之一，或者需要
   Rattle 的宏与规格语言——都不是分词问题。
7. **自举编译器的 `&str` 是 `&'static str`**。Rattle 的 `&str` 是
   `RefStr { bytes: *const u8 }`，没有生命周期可给，所以产物里按 `&'static str` 拼。
   对只用字符串传值的程序够用，对调用 `sys::ui_text` 的程序不够。
8. **`rattlec` 的模板只挂了四个 crate**（`core`/`alloc`/`mystd`/`ui`）。真 Rattle
   程序用 `Vec`/`Result`/`String`，`rattlec` 直接拒（`no such macro`）。这是第 11 节
   里两条路径不能在语料上对比的原因，也是「真实标准库」那条的另一个面。
9. **`antt nf` 对 `compiler.rt` 段错误**（第 23 节）。退出码 `0xC0000005`，
   stderr 空。3 GiB 以下报 `ResourceLimit`，4 GiB 以上崩 —— 崩在分配失败的路径上。
   这台机器无页面文件，提交空闲 9 GB。`bootstrap.py` 的 `gen 0` 因此失败；
   `--gui` 与渲染器不受影响。

---

## 附：怎么重新验证

```powershell
# 前端与转译器
cd D:\simpletasks\anthropic-repos\AnTT; cargo build -p antt
cd ..\rust-backend; python run_tests.py; python verify.py
cd matrix; python run.py
cd ..\rattlec; cargo build --offline

# 真实工具
cd ..\TestDemos\mahjong; python build.py; python checks/crosscheck.py

# 自举编译器（第 11 节）：一条命令跑完全部检查
cd ..\rust-backend\selfhost\tools; python bootstrap.py

# 只跑其中一项
python generations.py 5     # 跨代稳定性
python corpus.py            # 720 个文件的覆盖率
python gui.py               # 麻将 GUI 的控件流
python gallery.py           # 控件陈列室：16 种控件
python calculator.py        # 计算器：控件流 + 7 条按键序列
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png   # 画一张图
```

`bootstrap.py` 会打印每一阶段的结果。实测跑完 4 分 27 秒，因为要编十几次
`compiler.rt`（其中三次是跨代稳定性，每次都要编译一遍再比）。
