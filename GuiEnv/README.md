# Guienv

这套开发环境的一个原生窗口。

英文版本见 [`README.en.md`](README.en.md)。

```
guienv.exe
```

一个窗口，左边是目录树，右边是选中项的说明和运行入口。当前选中 `mahjong`
时是一个图形化的向听面板：点牌加入手牌，显示向听数。

## 构建

```
cd GuiEnv
cargo build --release --offline
```

纯 Rust、无依赖（egui/eframe 用本机 cargo 缓存）。产物 `target/release/guienv.exe`。

## 面板

| 选中项 | 内容 |
|---|---|
| `Rattle` / `AnTT` / `rust-backend` | 各组件的说明 |
| `run_tests.py` / `verify.py` / `matrix/run.py` | 三个套件，可点「运行」 |
| `mahjong` | 图形化向听面板 + 构建按钮 |
| `rattlec` | 一条命令从源码到 exe |
| `temp/` | 产物集中在此 |

向听面板的算法是**独立实现**（回溯枚举雀头 + 面子），与 `TestDemos/mahjong` 的
Rattle 检测器不共享代码，因此可以互相印证。

## 限制

* 需要本机 cargo 缓存里的 `egui`/`eframe`；`--offline` 构建。
* 「运行」按钮执行的是命令行脚本，输出显示在窗口底部（只留最后几行）。
* 没有打包成单文件；`target/` 不入库。