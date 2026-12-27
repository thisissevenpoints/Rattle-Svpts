# 加一种控件

英文版本见 [`adding-a-control.en.md`](adding-a-control.en.md)。

控件要过**六处**。缺一处，症状都一样：**窗口少一块，程序不报错**。

协议本身见 [`control-stream.md`](control-stream.md)。这篇讲的是**动手**。

## 一、六处在哪

以 `input`（kind 16）为例，它加的时候是一整轮。

| # | 文件 | 改什么 |
|---|---|---|
| 1 | `rust-backend/rattlec/template.antt` | `ui` crate 里加 `pub fn input(...)` |
| 2 | `rust-backend/rattlec/src/main.rs` 的 `SHIM` | `ctl_input`，让自举编译器也发得出来 |
| 3 | 同一个文件的 `Control` enum | 一个变体 |
| 4 | 同一个文件的 `parse` | kind 16 的分支 |
| 5 | 同一个文件的 `draw` | 画出来 |
| 6 | `rust-backend/selfhost/tools/wrap.py` | `KINDS` 加一项、`COUNTER` 加一种跳过法；`render.py` 加解析与绘制 |

## 二、第一步：`template.antt` 的 `ui` crate

`ui` crate 是一个 `text "..."`，里面用 `\\n` 分隔函数（**两个反斜杠**，因为
`render()` 会把 `\\n` 改写成 `\n`）。

```antt
pub fn input(s: &str, id: u32, v: u32) { push(16u8); unsafe { sys::ui_text(s) }; word(id); word(v); }
```

`push` 推进一个 kind 字节，`word` 推进一个 `u32`（小端），`sys::ui_text` 推一段
文本（长度在前）。

**三个容易错的**（都踩过）：

1. **分隔符要双反斜杠**。写单个 `\n`，`antt` 会当成真换行，报
   `this text has no closing quote on its line`。
2. **`files` 里的元素之间要逗号**：`[ text "ui", text "basic" ]`。
3. **`[` 后要有空格**：`[ text "ui" ]`。没有空格，`antt` 把 `[text` 读成一个名字。

**改完必须重编 `rattlec`** —— `TEMPLATE` 是 `include_str!("../template.antt")`，
编译时嵌进去的。不重编，跑的还是旧模板，症状是「改了但没生效」。

## 三、第二步：`SHIM` 里的 `ctl_X`

`SHIM` 是系统调用的实现，自举编译器把它当字符串带着走。

```rust
fn ctl_input(s: &str, id: u32, v: u32) { unsafe { ui_push(16u8); } ctl_str(s); ctl_word(id); ctl_word(v); }
```

`ctl_str` 先写长度再写字节，`ctl_word` 写一个 `u32` —— **和 `template.antt` 里的
`ui::input` 逐字节相同**。

改完跑 `python gen_shim.py`，它从 `SHIM` 生成 `compiler.rt` 的 `SHIM_TEXT`。
**不跑，自举编译器就发不出新控件。**

## 四、第三步到第五步：`main.rs`

### `Control` enum

```rust
/// A number box: its label, its id, and the value it shows. Changing it
/// reports through the same channel as a slider (`on_value`).
Input(String, u32, u32),
```

**注释要写清楚它通过哪个回调报告**，因为回调只有两类，挑错了一个就白写。

### `parse`

```rust
16 => {
    let t = text(bytes, &mut at);
    let i = word(bytes, &mut at);
    let v = word(bytes, &mut at);
    out.push(Control::Input(t, i, v));
}
```

**参数的顺序必须和 `template.antt` 里推的顺序一致**。这是 `mark` 踩过的坑：
`mark(x, y, text, rgb)` 在 `COUNTER` 里写成了先跳 text，结果 `fill`/`line`/`mark`
都数到了、只有 `canvas_end` 是 0 —— 解析在中途走错，后面全错位，而数字看起来
「差不多对」。

### `draw`

```rust
Control::Input(t, id, v) => {
    let mut val = v;
    let mut changed = false;
    ui.horizontal(|ui| {
        ui.label(t);
        changed = ui.add(egui::DragValue::new(&mut val)).changed();
    });
    if changed {
        *moved = Some((id, val));
    }
}
```

`moved` 是 `&mut Option<(u32, u32)>` —— 滑块和 `input` 走这条，由 `update` 去调
`on_value`。**`draw` 是自由函数，`self` 不存在**，所以不能自己改 state。

### 容器型控件多一步

`grid`、`select`、`table`、`canvas` 在 `draw` 的**循环开头**按类型跳过整段，
所以 `match` 里**还要一个空分支**：

```rust
// collected above, around the rows it wraps
Control::Table(_) => {}
```

**忘了这一条，Rust 报 non-exhaustive**。这条踩过两次（`Select` 和 `Table`）。

## 五、第六步：`wrap.py` 与 `render.py`

### `wrap.py`

```python
KINDS = (..., "input")

# COUNTER 里，按参数形状跳过：
15 | 16 => { skip_text(b, &mut at); at += 8; }   # 文本 + 两个 u32
```

**`COUNTER` 决定 Python 侧数得对不对**。写错的表现和 `parse` 一样：数字看着
差不多，末尾几个是 0。

### `render.py`

```python
elif kind == 16:                                  # input
    f = font(13)
    page.label(c[1])
    x = page.left + 150
    page.box(x, page.y, x + 170, page.y + 24, fill=(18, 18, 18), outline=LINE)
    page.d.text((x + 8, page.y + 5), str(c[3]), font=f, fill=(230, 230, 230))
    page.y += 30
```

渲染器是**近似**（真的字节、近似的布局），够看清结构。

## 六、跨文件的坑

`SHIM` 在 `program.rs`，`SHELL`（窗口壳）在 `main.rs` —— **两个文件**。

所以 `SHIM` 里给壳用的东西要 `pub`，壳那边从 `program::` 访问：

```rust
pub static mut INPUT: String = String::new();   // 文本输入
pub unsafe fn pick_file() -> Option<String> { ... }  // 文件选择器
```

**不 `pub` 就报 `cannot find value` / `cannot find function`**。这条踩过两次。

## 七、验证

六处都改完，按这个顺序验：

```powershell
cd rust-backend\rattlec; cargo build --release --offline
cd ..\selfhost\tools
python gen_shim.py
python gallery.py           # 新的 kind 数到了吗（要先把例子加进 gallery.rt）
python render.py ..\..\TestDemos\gallery\gallery.rt gallery.png
```

然后开窗口：

```powershell
$env:RATTLE_WINDOW_LOG = "1"
cd TestDemos\gallery; python build.py --gui
```

窗口会打印 `window controls: [...]`，**要和 `wrap.tally` 的数逐位相同**。这就是
「Python 和 Rust 读的是同一份字节、认的是同一套 kind」的证据。

## 八、例子的加法

`gallery.rt` 是控件陈列室：每种控件各一份。新控件要在这里露一次，否则
`gallery.py` 数不到它（`WANT` 里也没有它）。

```powershell
# 1. 在 gallery.rt 的 view 里加一行
# 2. 在 gallery.py 的 WANT 里加预期的数目
python gallery.py
```

`WANT` 的数目错了会直接报 `X is N, expected M`，所以不用猜。

## 九、一张自查表

- [ ] `template.antt` 里用的是 `\\n`（双反斜杠）
- [ ] `files` 的元素之间有逗号，`[` 后有空格（如果拆了文件）
- [ ] `rattlec` 重编过（`include_str!`）
- [ ] `SHIM` 里的 `ctl_X` 参数顺序和 `ui::x` 一致
- [ ] `gen_shim.py` 跑过
- [ ] `Control` 变体加了
- [ ] `parse` 分支的参数顺序和推的一致
- [ ] `draw` 画了
- [ ] 容器型：`match` 里有空分支
- [ ] `wrap.py` 的 `KINDS` 与 `COUNTER`
- [ ] `render.py` 的 `parse` 与绘制
- [ ] `gallery.rt` 与 `gallery.py` 的 `WANT`
- [ ] 窗口打印的数和 `wrap.tally` 逐位相同
