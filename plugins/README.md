# 插件（plugins）

这个目录放**可选插件**。程序启动时会自动扫描这里：凡是子目录里带 `plugin.json` 清单的，就按清单加载它的入口模块并调用 `install()`。不放插件、删掉插件都不影响主程序。

## 自带插件

| 插件目录 | 名称 | 说明 |
|---|---|---|
| [`zh-CN/`](zh-CN/README.md) | 简体中文界面 | PC 端五个页面、弹窗、提示 + 手机拍照页面全部中文化 |

## 插件长什么样

每个插件一个独立文件夹，至少两个文件：

```
plugins/
└── zh-CN/
    ├── plugin.json   ← 清单
    ├── plugin.py     ← 入口，提供 install()
    ├── ...           ← 插件自己的其它文件（词条表、页面等）
    └── README.md     ← 中文介绍
```

`plugin.json` 字段：

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 唯一标识，如 `zh-CN` |
| `name` | 是 | 显示用的名字 |
| `version` | 否 | 版本号 |
| `description` | 否 | 一句话介绍 |
| `author` | 否 | 作者 |
| `lang` | 否 | 语言代码（语言类插件用，如 `zh-CN`） |
| `entry` | 否 | 入口文件，默认 `plugin.py` |

`plugin.py` 里只要写一个 `install()` 函数就行。它会在主窗口创建之前被调用，可以在这里给程序挂钩子，例如：

- 翻译界面文字（参考 `zh-CN/plugin.py`：给 Tk 控件包一层替换）
- 替换手机拍照页面（改 `calibrator.camera.server.PAGE` / `BUSY_PAGE`）
- 其它想得到的扩展

插件出错时只会在终端打印一行提示，不会让主程序崩溃。

## 启用 / 停用

不用改任何文件，设环境变量即可：

| 环境变量 | 效果 |
|---|---|
| （不设） | 加载 `plugins/` 下全部插件 |
| `MC_LANG=en` | 语言类插件退回英文原文（`zh-CN` 插件不生效） |
| `MC_PLUGINS=zh-CN` | 只加载列出的插件（英文逗号分隔） |
| `MC_PLUGINS=`（空值） | 不加载任何插件 |
| `MC_NO_PLUGINS=1` | 不加载任何插件 |

例如想用英文界面启动：

```bat
set MC_LANG=en
Calibrate.bat
```

## 想加新语言？

复制一份 `zh-CN/` 改个名字（比如 `ja-JP/`），把 `plugin.json` 的 `id`、`name`、`lang` 改掉，再把 `zh_text.py` 里的词条换成目标语言、`page.html` 换成翻译好的页面即可。