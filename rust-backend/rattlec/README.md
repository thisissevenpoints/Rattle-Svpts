# rattlec

把一个 Rattle 源文件编译成原生二进制。

    rattlec input.rt -o output.exe

链路就是 `real.py` 驱动的那条：

    Rattle 源码 → AnTT 参考前端 → MIR → Rust 打印器 → rustc

`rattlec` 是驱动方。它在输出旁边写一个项目，对它跑 `antt`，把 Rust 读回来，交给
`rustc`。纯 Rust、无依赖，`cargo build --offline` 就够。

英文版本见 [`README.en.md`](README.en.md)。

## 它带什么

* `template.antt` —— 把程序交给前端的项目，`__SOURCE__` 处放程序。
* 系统调用的 shim。程序里出现 `write(`、`rattle_args(` 或 `ui_push(` 时注入 ——
  判断方式是**在生成的 Rust 里搜这几个串**，不是解析调用。

  shim 里有这些：`write`/`read`（裸 I/O）、`rattle_args`/`rattle_arg_byte`（参数）、
  `ui_push`/`ui_text`（控件流）、`rattle_count`/`rattle_kongs`（麻将）、
  `rattle_open_file`/`rattle_close_file`/`rattle_write_str`/`rattle_redirect_stdout`/
  `rattle_redirect_arg`（文件）、`rattle_run`/`rattle_run_arg`/`rattle_run_lines`/
  `rattle_run_push`（跑命令）、`rattle_load_arg`/`rattle_loaded_len`/
  `rattle_loaded_byte`（读文件）。
* 一个调程序自己的 `main` 的 `main`，于是二进制的退出码就是它的答案。

## 窗口

    rattlec input.rt --gui

打开原生窗口而不是 exe。Rattle 侧按名字声明控件：一个当前叫 `label` 的函数返回
一个最多四字符的 `u32`（大端，NUL 填充），窗口显示它；一个当前叫 `on_run` 的
函数是按钮调的。所以

    fn label() -> u32 { 1919510880u32 }   -- "run"
    fn on_run() -> u32 { 42u32 }
    fn main() -> u8 { 0u8 }

在按钮上方显示 `run`，按钮显示 `42`。没有 `label` 就只显示标题，没有 `on_run`
按钮就调 `main`。

名字来自 `Program.function_names`，linker 按每个函数写在哪一项填它。`--names` 打印
同一张表：

    rattlec input.rt --names

## 它继承的限制

* 程序必须过前端的检查。
* `antt nf` 的输出有 1 MiB 上限，而 `all_rust`（整个程序）经常超。所以查
  `all_rust` 时加 `--whole`，其余查询不加 —— 加了会改变输出格式，`main_id` 那些
  解析会失败。
* 指针不能走（`Mir.further` 的边界契约无法为变量下标证明），所以参数按索引读。
* 真库放不下：前端耗尽 commit 内存，而且 `read_type` 没有宏写的类型的分支。
