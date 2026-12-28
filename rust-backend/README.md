# Rattle → Rust → 原生程序

一条转译路线：Rattle 源码经参考前端（AnTT）到 MIR，把 MIR 打印成 Rust，再由 `rustc`
为任意宿主产出原生二进制。

```
Rattle 源码 → (参考前端, AnTT) → MIR → (这里: MIR → Rust, AnTT) → .rs → rustc → exe
```

前端是已有的那个（`Rattle/reference/`），用 AnTT 写，AnTT 移植之后能跑在 Windows 上。
这个目录补的是缺的那块：`src/Rust.antt`，一个用 AnTT 写的 MIR → Rust 打印器。

这是**转译器，不是后端**。它复用前端，完全不碰 `compiler/` 那 83 万行。代价在验证：后端
定理是关于 x86 后端的，不是这个。安全性论证和 TypeScript 那条一样 —— 源码被检查过，产物
仍然要过 `rustc` 的借用检查，而转译器成了新的可信基。

英文版本见 [`README.en.md`](README.en.md)。

## 运行需要两棵上游树在旁边

`antt-project.json` 按相对路径挂载前端和标准库：

| 挂载 | 路径 |
|---|---|
| `RattleReference` | `../Rattle/reference` |
| `RattleLanguage` | `../Rattle/logic/semantics/language` |
| `RattleDenotation` | `../Rattle/logic/semantics/denotation` |
| `RattleTrees` | `../Rattle/logic/semantics/trees` |
| `std`, `native` | `../AnTT/lib`, `../AnTT/lib/native` |

所以这个目录要克隆在 `Rattle/` 和 `AnTT/` **旁边**：

```
anthropic-repos/
├── Rattle/         anthropics/rattle  (子树: rattle/)
├── AnTT/           anthropics/rattle  (子树: antt/)
└── rust-backend/   本仓库
```

还需要从 `AnTT` 构建出的 `antt.exe`（`AnTT\target\debug\antt.exe`）和 `rustc`。上游两棵树是
Apache-2.0，不属于本仓库。

## 能跑什么

```powershell
cd D:\simpletasks\anthropic-repos\rust-backend

python run_tests.py       # MIR 语料：16 个手写程序
python verify.py          # 9 个程序过五道门，含 Miri
cd matrix; python run.py  # 38 个小程序，一个特性一个
python real.py 'fn main() -> u8 { 42 }'   # 任意一个程序，端到端
```

当前状态：**MIR 16/16，verify 9/9，matrix 38/38。**

`rattlec/` 把同一条链路做成了一个程序：

```powershell
cd rattlec; cargo build --offline
rattlec.exe input.rt -o output.exe
```

中间文件写在输出旁边的 `build/` 下。

## `selfhost/`：一个用 Rattle 写的编译器

`selfhost/compiler.rt` 是一个用 Rattle 写的 Rattle 编译器。它**直接产出原生二进制**：

```
compiler file.rt -o out.rs "rustc -O out.rs -o out.exe"
```

自己写完整的 `.rs`（shim + 程序 + wrapper），自己调 rustc。`rattlec` 编译它，它编译它
自己，之后每一代产出的 Rust 都逐字节相同。`tools/bootstrap.py` 一条命令检查全部。**它曾经停在 `gen 0`**（`antt nf` 段错误，已修）：`antt nf` 对
`compiler.rt` 段错误（`0xC0000005`，见 `CHANGELOG.md` 第 23 节）；其余各步
用旧的 `compiler.exe` 仍能过。

```powershell
cd selfhost/tools; python bootstrap.py
```

能覆盖什么、检查什么、做不到什么，见 [`selfhost/README.md`](selfhost/README.md)。简而言之：
它复制 token 流，只改写 Rattle 与 Rust 不同的那几处，所以对它处理的子集来说，不需要类型
检查器就能正确。它也把编译器指向仓库里每个 Rattle 文件并报告能走多远 —— 端到端 138/720，
这是诚实的数字，不是好听的数字。

`real.py` 写 `src/Real.antt`（一个调用 `RattleReference.Program.Crates.compile` 的项目），
跑 `antt nf` 取回 Rust，写 `out/real.rs`，用 `rustc` 构建，再运行。程序作为单个参数传入：

```powershell
python real.py 'use mystd::vec::Vec; fn main() -> u8 { let v = Vec::from(5u8); v[0] }'
```

## 文件

| 文件 | 是什么 |
|---|---|
| `src/Rust.antt` | MIR → Rust 打印器，用 AnTT 写。本目录的核心。 |
| `real.py` | 一个程序端到端：建 `core`/`alloc`/`mystd`/`prog` 四个 crate，编译、发射、rustc、运行。也暴露诊断量（`verdict`、`refusal`、`all_rust`、`unsafe_main`、`main_id`）。 |
| `run_tests.py` + `mir.py` + `gen_tests.py` | MIR 语料：16 个手写 MIR 函数，生成进 `src/Tests.antt`，一次 `antt nf` 发射，编译、运行、比对。 |
| `verify.py` | 九个程序过五道门，含 Miri。 |
| `matrix/` | 38 个 Rattle 小程序，一个特性一个。见 `matrix/README.md`。 |
| `miri/` | 生成的 Rust 放进去的 Cargo crate，好让 `cargo miri run` 检查。 |
| `rattlec/` | 同一条链路做成程序：`rattlec input.rt -o output.exe`。无依赖。 |
| `antt-project.json` | 项目：挂载 `RattleReference`、`RattleLanguage`、`RattleDenotation`、`RattleTrees`、`std`、`native`。 |

## `selfhost/tools/` 的工具

`bootstrap.py` 把它们串起来一条命令跑完。单独跑某一个用这张索引；每个脚本各自查什么、
怎么读结果，见 [`selfhost/README.md`](selfhost/README.md)。

| 脚本 | 查什么 / 做什么 |
|---|---|
| `render.py` | **把控件流画成 PNG**。egui 窗口的像素抓不到（翻转链的交换链），所以它自己画：真的字节，近似的布局。`python render.py ../../TestDemos/gallery/gallery.rt gallery.png` |
| `gallery.py` | 控件陈列室：39 种控件各自的数目。哪种没实现、或者 kind 字节对不上，都会数成 0 |
| `calculator.py` | 计算器的控件流，加 7 条按键序列 |
| `gui.py` | 麻将 GUI 的控件流（34 张牌） |
| `guienv.py` | 工作台的控件流（未选中与选中），以及 `run` 能不能真的执行并读回输出 |
| `games.py` | 象棋/国际象棋的合法走法数（42 与 20）与棋盘网格（90 与 64 格） |
| `mahjong.py` | 23 个向听用例，两条路径的产物对拍 |
| `wrap.py` | 补 shim、调 rustc、`tally`（按 kind 数）、`publicize`（把入口改成 `pub`） |
| `gen_shim.py` | 从 `racattlec/src/main.rs` 的 `SHIM` 生成 `compiler.rt` 的 `SHIM_TEXT` |
| `generations.py` | 用上一代的产物编下一代，要求逐字节相同 |
| `corpus.py` | 把编译器指向仓库里每个 Rattle 文件，报能走多远 |
| `features.py`、`harness.py` | `selfhost/tests/` 里的程序、官方示例 |
| `compare.py`、`equivalent.py` | 两条路径各编一遍，比产物 |

## 一个程序编译时依赖的三个 crate

`real.py` 建一个最小库，因为真的那个放不下（见下）。

* **`core`** —— `marker`（`copy`、`send`、`sync`、`unpin`、`drop`、`clone`、`Sized`）、
  `ops`（`Fn`/`FnMut`/`FnOnce`）、`ops2`（`Deref`/`Index`/`From`，各带 `#[lang = …]`），
  和 `prelude`（`Option`、`Iterator`、`IntoIterator`、`Range`，含 `Range<u8>` 的 impl）。
  这些 lang item 是承重的：`copy` 决定 `read` 还是 `take`，`index` 是 `v[0]` 降级走的
  东西，`iterator`/`into_iterator`/`range` 是 `for` 需要的。
* **`alloc`** —— `boxed::Box<T>`（`new` + `Deref`）。
* **`mystd`** —— `vec::Vec<T>`（`data: T`、`from`、`Index<usize>`）。

叫 `mystd` 是故意的：项目已经挂载了 `std`（→ `AnTT/lib`），第二个同名 crate 会被
`an import names nothing that is visible` 拒掉。

## 发射器做什么

| MIR | Rust |
|---|---|
| `assign l (binary (add wrapping) t a b)` | `l = a.wrapping_add(b);` |
| `cond c t f` | `if c { … } else { … }` |
| `loop b` / `exit 0` | `'b0: loop { … break 'b0; }` |
| `block b` | `'b0: { … }`（带标签的块） |
| `switch o (arm keys body rest)` | `match o { 0 \| 1 => { … } _ => { … } }` |
| `call d (function id args) a` | `d = f<id>::<…>(a);` |
| `construct t 0 fields` | `T { f0: a, f1: b }`，数组则是 `[a, b, c]` |
| `extract o _ i` | `(o).f<i>` |
| `load p` | `unsafe { p }`，裸指针后则是 `unsafe { ::core::ptr::read(::core::ptr::addr_of!(p)) }` |
| `store p o` | `unsafe { p = o; }` |
| `address_of p` | `unsafe { &raw mut (p) } as *mut _` |
| `with_storage p t body` | `MaybeUninit::<T>::uninit()` + `as_mut_ptr()` |
| `return o` | `return o;` |
| `abort _` | `panic!("abort");` |

类型：`generic i` 在 `parameter_count` 以下是 `G<i>`，否则是它指名的那个项。类型定义每个
程序发射一次，跨函数去重，带 `#[derive(Clone, Copy)]`。

常量打成 `(N as T)`，用 20 位十进制转换，所以完整的 `u64` 字面量能活下来。id 也打 20 位，
因为 `FunctionId`/`TypeId` 是哈希。

## AnTT 审查

转译器跑之前，程序必须过 AnTT 前端。`real.py` 和 `verify.py` 都调 `antt nf verdict`；
只要不是 `accepted` 就停下。

那个 verdict 来自 `RattleReference.Program.Crates.compile`，它跑
`reference/src/Checks/` 下的八个检查模块：

| 模块 | 拒什么 |
|---|---|
| `Names` | 失败的导入、冲突的名字、父 trait 的环 |
| `Placement` | 不允许站在所在位置的声明和修饰符 |
| `Impls` | 不允许的 impl 和头部 |
| `Operands` | 需要自己没有的类型的字面量和内建运算 |
| `Exhaustiveness` | 没有覆盖所有值的 `match` |
| `Constants` | 无法求值的常量 |
| `Layouts` | 变量放不进内存的函数 |
| `Boxes` | 从 box 里搬走却留下要 drop 的东西 |

所以这个审查是**前端的检查**，不是契约的证明。`requires`/`ensures` 的义务由
`compiler/proving/` 解除，那是 Rattle 代码，不在这条链路里。

## 验证链

`verify.py` 让九个程序过五道门：

| 门 | 抓什么 |
|---|---|
| AnTT 前端（`verdict == accepted`） | 名字、位置、impl、操作数、穷尽性、常量、布局、box |
| `rustc` | 发射出的 Rust 类型检查不过 |
| Miri | 未定义行为：读未初始化、悬垂指针、数据竞争 |
| unsafe 计数 | MIR 的 `load`/`store`/`address_of` 数必须等于 Rust 的 `unsafe {` 数 |
| 期望值 | 二进制打印出程序该打印的 |

```
ok   constant       antt=42    rust=42    miri=ok unsafe=0/0   expected=42
ok   arithmetic     antt=(ops) rust=42    miri=ok unsafe=2/2   expected=42
ok   if_else        antt=(ops) rust=100   miri=ok unsafe=6/6   expected=100
ok   while_sum      antt=(ops) rust=45    miri=ok unsafe=26/26 expected=45
ok   nested_while   antt=(ops) rust=12    miri=ok unsafe=39/39 expected=12
ok   call           antt=(ops) rust=42    miri=ok unsafe=6/6   expected=42
ok   recursion      antt=(ops) rust=55    miri=ok unsafe=19/19 expected=55
ok   match          antt=(ops) rust=20    miri=ok unsafe=7/7   expected=20
ok   struct         antt=(ops) rust=10    miri=ok unsafe=37/37 expected=10
```

`antt=(ops)` 表示指称语义产出的是一棵带内存操作的树，而不是 `pure` 值，所以没法直接读
出来。只有 `constant` 规约成 `pure` 值；其余需要一个回答树上操作的驱动，而语义里不含
这个（`compiler/interpreter` 是 Rattle 代码，需要 x86 后端）。

unsafe 计数是 `src/Rust.antt` 里的 `unsafe_ops`：它走 MIR，数 `load`、`store` 和
`address_of`。发射器对每一个恰好发一个 `unsafe {`，所以两个数必须相等。一个凭空造了
`unsafe` 块、或者漏了一个的转译器，会在这里失败。

构建产物进仓库的 `temp/`，不进源码树：AnTT 用 `../temp/antt`（在
`AnTT/.cargo/config.toml` 里设），这些脚本用 `../temp/rust-backend/out`，Miri 用
`../temp/rust-backend/miri`（`miri/target` 是指向它的 junction，因为 cargo-miri 的 runner
不管 `CARGO_TARGET_DIR`，都写 `<workspace>/target`）。

Miri 需要 `rust-src` 和钉住的那个 nightly 的 `miri` 组件：

```powershell
rustup component add rust-src miri --toolchain nightly-2026-08-15-x86_64-pc-windows-msvc
cd miri && cargo miri setup
```

`combined` 这个 matrix 用例手动过同样五道门：AnTT 131、rustc 131、Miri 干净、
unsafe 37/37、期望 131。

## 与上游 Rattle 的差别

本目录是新增的；对前端的修复在 `Rattle/` 里。两者合起来就是相对上游的全部改动。提交的
权威清单是 `anthropic-repos/` 根下的 `CHANGELOG.md`。

### 对参考前端的修复（`Rattle/`）

| 提交 | bug | 修法 |
|---|---|---|
| `bde79816` | `LangItems.own_method` 是 `λ _ _. none`，所以经过已知 impl 的调用降级时退回 `Mir.method`，它不指名任何函数 —— 调用悬空。 | 照编译器实现：impl 的 trait、trait 的第 index 个方法、impl 里那个名字的成员。 |
| `f8e333ec` | `closure_value` 只在 builder 有 draft 时才建闭包体。函数的第一次遍历没有 draft，所以 `Bodies.closures` 是空的，`lower_closure` 无事可做。 | 每趟都建，照 `compiler/elaborate/src/lib.rt`（`add_closures`）那样。 |
| `45333e67` | #187 `public_functions` 把 `pub` 块里的私有函数也列了；#193 `binds_elsewhere` 给每个 λ 的 binder 从 0 编号，所以一个是另一个整体的 λ 不会接着编号。 | 声明按自己的标记算 public，不是按块；内层 λ 的位置接着外层的，因为 antt 把 `λ a. λ b. t` 读作 `λ a b. t`。 |
| `4d2211cc` | `as_parameter` 问 `values` 命名空间，而那里只有常量参数，所以写出来的 `[T; N]` 丢了它的 `T`。 | 问 `types`。 |

### AnTT 的 Windows 移植（`AnTT/`）

| 提交 | 补上的缺口 |
|---|---|
| `ff7b45ca` | 所有平台调用收拢到新的 `antt-platform` crate：unix 用 `libc`，Windows 用对应的 Win32。 |
| `c8583646` | Windows 上真实的 build id（可执行文件的 SHA-256）和来自 `GetProcessMemoryInfo`/`GlobalMemoryStatusEx` 的进程内存，于是缓存和计量能用。 |
| `edb2918e` | #167 `antt fmt` 写临时文件再改名，丢了 owner/group 并拆了硬链接；#223 项目文件名里的控制字符被送进了终端。 |
| `e8fd6a3e` | Windows 上静音 ELF build-id 读取器。 |

### 发射器里的修复（`rust-backend/src/Rust.antt`）

| 问题 | 修法 |
|---|---|
| 调用不打类型实参，`Box::new` 出来是 `fn new<G0>(…) -> Box<Box<u8>>` | `Mir.function` 带 `List GenericArg`；`funcref` 打 `::<…>`，`type_arg_name` 区分参数和表里的项。 |
| `[T; 3]` 打成 `[(); 0]` | 项索引是全局编号：`parameter_count` 以下指参数，以上指表里的项。`ty`、`type_arg_name`、`const_text`、`term_name_at` 都减 `parameter_count`。 |
| 裸指针上的 `load` 搬了非 `Copy` 的值，Rust 拒绝 | `deref` 打 `::core::ptr::read(::core::ptr::addr_of!(…))`，其余打普通 `unsafe { … }`（普通形式是必需的：对临时值取 `&raw mut` 会被拒，这正是 `closure` 和 `for_loop` 坏掉的原因）。 |
| `Fn::from` / `Fn::call` 方法按 trait 打 | 打 `Fn`/`FnMut`/`FnOnce` 的调用形式。 |
| `[value; n]` 打成 `[value; 0]` —— repeat 的长度在类型里 | `Mir.intrinsic (Mir.repeat (Mir.array _ n))` 现在从类型里读 `n`。 |
| 系统调用打成 `0` | `Mir.intrinsic (Mir.system_call name) args` 打 `unsafe { name(args) }`，下面垫一层 `std::io` 上的 shim；unsafe 计数把它算进去。 |

### 函数上界

`functions_rust`、`all_type_ids_from`、`all_called_from`、`called_rust` 和
`unsafe_program_from` 各带一个写死的 `64` —— 「前 64 个函数是核心库」。加一个库 crate
就把 `main` 推过了它，于是函数缺失、unsafe 计数偏短。

现在是 `abbrev pub function_ceiling : ℕ`（`template.antt` 和 `real.py` 各一份，值 256），
而 `rattlec` **检查 `main_id`**，超了报明确的错，而不是打出一个缺函数的程序。

这个上界**不能消除**：`Program` 不提供函数总数（`functions : FunctionId → Option Function`），
所以任何遍历都得选一个停下的地方。它也是个**递归深度**而不只是计数 —— `functions_rust`
不是尾递归 —— 所以调大要付栈的代价，这一点写在注释里了。

## 这里没有什么

1. **真库**。`antt nf` 跑完整 `core` 会在 `antt-terms` 线程中止，因为进程耗尽了
   **commit** 内存 —— 34 个保留共 135 GB，对 98 GB 的 commit 上限，这台机器没有页面
   文件。commit 内存空闲时，同样的运行能过崩溃点，随后需要约 2 G 步，所以限制是资源
   不是 bug。前端随后以 `invalid "a slice or a dyn needs a pointer"` 拒绝真 `core`：
   `Names/WrittenTypes.antt` 没有 `macro_type` 分支，库里任何宏写的类型都会落到兜底
   分支。两个都还开着。
2. **字段提到自身参数的泛型类型**。`define_in` 对泛型类型用 `data_type`，它的字段是
   `Mir.generic (字段序号)`；写出来的类型在 MIR 之前就丢了。所以
   `struct Vec<T> { data: [T; 3] }` 无法表达。见 `matrix/README.md`。
3. **运行时**。`Intrinsic::system_call`、`map_pages`、`spawn`、`wait`、`wake` 和
   `library/os` 的调用仍打成 `0`。这些需要 `std::fs`、`std::thread`、`std::sync`、
   `std::alloc`。
4. **`dyn`、协程、SIMD、原子、函数指针**是占位。
5. **证明被擦掉**，设计如此。这是 `--unproved` 的形状：一个原生二进制，背后没有定理。

## 为什么走这条路

它复用 AnTT 前端，不需要碰 `compiler/` 那 83 万行。代价在验证：后端定理是关于 x86 后端
的，不是这个。安全性论证和 TypeScript 那条一样 —— 源码被检查过，产物仍然要过 `rustc` 的
借用检查，而转译器成了新的可信基。
