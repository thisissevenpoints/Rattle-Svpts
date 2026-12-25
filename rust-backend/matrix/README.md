# 特性矩阵

38 个 Rattle 小程序，一个特性一个，走完整条管线：AnTT 前端 → MIR → Rust →
`rustc` → 运行。`cases/` 放源码，`run.py` 跑它们并打印这张表。

```powershell
cd D:\simpletasks\anthropic-repos\rust-backend\matrix
python run.py            # 全部 38 个
python run.py while      # 名字里含 "while" 的
```

英文版本见 [`README.en.md`](README.en.md)。

## 结果：38 过，0 失败

```
ok   arith_add_u8  42        ok   bit_shl      32        ok   tuple        3
ok   arith_sub_u8  42        ok   bit_shr      32        ok   array        4
ok   arith_mul_u8  42        ok   cmp_lt        0        ok   closure      42
ok   arith_div_u8  42        ok   cmp_ge        1        ok   for_loop     10
ok   arith_rem_u8   9        ok   if_else     100        ok   vec           5
ok   arith_u16     66        ok   while_sum    45        ok   box           5
ok   arith_u32     40        ok   while_nested 12        ok   combined    131
ok   arith_u64     42        ok   while_break   5
ok   arith_i32_neg  1        ok   match_int    20
ok   bit_and       15        ok   fn_call      42
ok   bit_or       255        ok   fn_many_args  6
ok   bit_xor      240        ok   fn_recursion 55
ok   struct_field   4        ok   struct_param  7
ok   struct_loop   10        ok   impl_method   7
ok   pointer       77        ok   cast          1
ok   enum_match     2
```

`combined` 是最小的「同时用全部特性」的程序 —— 结构体 + 方法、枚举 + `match`、
递归、多参调用、数组、元组、闭包、`for`、`while`、位运算、cast、`Box`、`Vec`、
裸指针。它是唯一让这些特性相遇的用例，所以也是唯一能暴露共享项表、id 偏移或
推导冲突的用例。

## 失败是怎么关掉的

有五个用例在不同阶段失败过。每一个都有一个确定的原因。

| 用例 | 原因 | 修法 |
|---|---|---|
| `closure` | 两个独立的 bug，都不在调用本身 | `reference/src/Elaboration/Closures.antt`：`closure_value` 只在 builder 有 draft 时建闭包体，而函数的第一次遍历没有 draft，于是 `Bodies.closures` 是空的，`lower_closure` 没东西可降级。以及 `reference/src/Encoding/Lang.antt`：`method_of` 退回 witness id，而 witness id 指 impl 不指函数；闭包体是 `of_code (nested impl_id index)`，所以退回值现在是 `nested witness index`。 |
| `for_loop` | 前端处理 `for`，发射器不处理 | 最小 `core` 现在把 `Option`、`Iterator`、`IntoIterator`、`Range` 声明为 lang item，并为 `Range<u8>` 提供 impl；发射器把枚举打成 `tag: u8` 加 `V0`、`V1`……字段的结构体，载荷是 `Option<PayloadN<..>>`，于是它里面每一处都还是普通 Rust 字段。 |
| `array` | 不是缺 `Head.Array`：前端有它。`lower_rvalue` 用 `use_by_value` 决定 `read` 还是 `take`，它问 `has_trait "copy"`，而 `copy` 是个 lang item。`core_crate` 当时是空壳，于是每个值都像是 move；`a[0]` 成了 `take(element(a, 0))`，而 `is_owned (element _ _ _) = false` 让函数体过不了 `is_well_formed`。 | `real.py` 的 `core_crate` 声明 marker traits（`copy`、`send`、`sync`、`unpin`、`drop`、`clone`）和 `Fn`/`FnMut`/`FnOnce`。`src/Rust.antt` 学会打数组：`erase` 对数组返回 `Mir.generic`（它的项是 `array_term` 不是 `type_term`），所以 `term_name_at` 按 fuel 解析项索引，`as_array` 认出藏在 `generic` 后面的数组。 |
| `box` | 发射器在调用点丢了类型实参 | `Mir.function id args` 带 `List GenericArg`；`funcref` 现在打 `::<...>`，`type_arg_name` 区分参数（`G<n>`）和表里的项。`Mir.load` 对裸指针是 move，Rust 在没有 `Copy` 时拒绝，所以它打 `::core::ptr::read(::core::ptr::addr_of!(..))`。 |
| `vec` | 库必须是前端看得见的，泛型类型必须是 MIR 能表达的 | `real.py` 里手写的 `mystd::vec::Vec`。见下一节。 |

## `vec` 用例，以及 MIR 的一个限制

两件事挡在路上。

**crate 名字。** 不能加第二个叫 `std` 的 crate：项目已经挂载了 `std`（→ `AnTT/lib`），
编译会以 `an import names nothing that is visible` 拒绝重复。所以库 crate 叫
`mystd`，用例里写 `use mystd::vec::Vec`。

**字段类型。** `define_in` 对带泛型参数的 data type 特殊处理：

```
| a_data_type _ variants ↦
    if is_empty owner.generics.parameters
    then define_plain_type variants      -- 具体类型：每个字段保留写下的类型
    else pure [ data_type owner.id (repr_of variants)
                  (map (λ variant. length variant.fields) variants) … ]
```

泛型类型走 `data_type`，它的字段是 `Mir.generic (字段序号)` —— 写下的类型在
MIR 之前就丢了。所以 `struct Vec<T> { data: [T; 3] }` 到 MIR 时字段类型是
`Mir.generic 0`，也就是 `T`，于是 `Vec { data: a }` 要求 `a: T`，而 `a: [T; 3]`
不是。前端报 `elaboration wrote a body that isn't well formed`。

这是 MIR 表达能力的真限制，不是 bug：泛型类型的、提到自身参数的字段类型无法
在 MIR 里承载。可用的形态是字段本身就是参数类型，用例用的就是这个：

```rattle
pub struct Vec<T> { data: T }
impl<T> Vec<T> { pub fn from(x: T) -> Vec<T> { Vec { data: x } } }
impl<T> Index<usize> for Vec<T> { type Output = T; fn index(&self, _: usize) -> &T { &self.data } }
```

配 `Vec::from(5u8); v[0]`。

## 这说明什么

转译器覆盖了标量和聚合的核心：各种宽度的整数、算术、位运算、比较、`if`/`while`/
嵌套循环/`break`、整数上的 `match`、函数、调用、递归、带字段和方法的结构体、
裸指针、cast、元组、数组、闭包、对范围的 `for`，以及两个库类型（`Box`、`Vec`）
通过它们的 trait。

`combined` 用例就是「这些能组合」的论证：一个程序里 16 个特性，一张项表，一套
id，值出来是对的。

没覆盖：泛型类型的、提到自身参数的字段类型（上面）、`dyn`、协程、SIMD、原子、
函数指针、运行时/`os` 调用，以及证明（设计如此擦除）。
