# Rattle-Svpts 相对上游的全部改动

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

## 11. DevTools/Guienv：一个原生窗口

`DevTools/GuiEnv` 是这套环境的一个图形界面，egui/eframe，本机 cargo 缓存离线构建：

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

## 12. 还没解决的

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

---

## 附：怎么重新验证

```powershell
cd D:\simpletasks\anthropic-repos\AnTT; cargo build -p antt
cd ..\rust-backend; python run_tests.py; python verify.py
cd matrix; python run.py
cd ..\rattlec; cargo build --offline
cd ..\TestDemos\mahjong; python build.py; python checks/crosscheck.py
```
