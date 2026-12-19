<p align="center"><img src="assets/logo.svg" width="96" alt="Notion Font Helper"></p>

# 设置 Notion 字体（Notion Font Helper）

[English](README.md) | 简体中文

为 Notion 桌面版自定义字体及样式的 Chrome 扩展（MV3），支持设置「西文字体」和「中文字体」。它通过 Notion 内置的隐藏扩展功能加载，不修改 Notion 程序本身。

<p align="center"><img src="assets/screenshot-zh.png" width="832" alt="Notion Font Helper 设置窗口"></p>

## 功能

按 Notion 自己的页面样式分为四个字体槽位：

| 槽位 | 作用范围 |
|---|---|
| 默认 | 页面样式为「默认」的页面：正文、标题和页面标题 |
| 衬线 | 页面样式为「衬线」的页面 |
| 等宽 | 页面样式为「等宽」的页面 |
| 代码 | 页面内容里的代码块和行内代码 |

- **界面保持不变**：侧边栏、顶栏、标签栏、菜单、评论、属性面板、搜索、设置等都不会被修改。
- 两个字体都留空的槽位不会被修改；另有总开关。
- **行内代码颜色**：可以用 Notion 自己的调色板修改行内代码默认的红字灰底，深色模式下自动适配；行内代码也可以改用「等宽」的字体。
- **双击选词**：可选在双击选词时不包含词语右侧的空格（覆盖页面正文和输入框，默认关闭）。
- 修改后即时生效，无需刷新。
- 字体的回退顺序：西文字体 → 中文字体 → Notion 原有字体（随 Notion 的语言而定）。

## 首次安装

需要 Windows。不需要管理员权限，也不需要 Python。

1. 从[最新发布页](https://github.com/blurSong/notion-font-helper/releases/latest)下载 `NotionFontHelper-Setup-<版本号>.exe`。
2. 从任务栏托盘图标**完全退出** Notion（仅关闭窗口是不够的），然后运行安装程序。安装程序没有代码签名，Windows 可能提示「Windows 已保护你的电脑」：点「更多信息」→「仍要运行」。
3. 保持勾选「显示 Notion 的 Debug 菜单」。安装完成后打开 Notion，按 `Alt` 调出菜单栏，选择 `Debug` → 勾选 `Extensions Enabled`，再完全退出并重新打开 Notion。
4. （可选）再次运行安装程序并取消该选项，即可隐藏 Debug 菜单。扩展开关已保存，不受影响。

### 从源码安装

需要 Python 3.12（`py -3`）。

1. 获取代码：`git clone https://github.com/blurSong/notion-font-helper.git`，或在仓库页面选择 Code → Download ZIP 后解压。
2. 完全退出 Notion，在本仓库目录运行：`py -3 tools\nfh.py install --debug-menu`
3. 打开 Notion，按 `Alt` 调出菜单栏，选择 `Debug` → 勾选 `Extensions Enabled`，再完全退出并重新启动 Notion。
4. （可选）退出 Notion 后运行 `py -3 tools\nfh.py debug-menu off` 隐藏 Debug 菜单。

## 打开设置

`Alt` → `视图` → `Extensions` → `Notion Font Helper`。界面语言跟随 Notion（中文或英文）。首次使用时，先在任意 Notion 页面里点一下，扩展才能读取本机字体。

- **默认 / 衬线 / 等宽 / 代码**：分别设置西文字体、中文字体和字号。
- **行内代码**（「代码」页）：用 Notion 调色板修改文字颜色和背景，深色模式自动适配，不影响代码块。手动上过色的行内代码保持原色（红色除外）。
- **设置**：
  - 引号等标点显示为全角（默认关闭）：“ ” ‘ ’ — … · 改用中文字体显示，同 Vim 的 `ambiwidth=double`。Notion 会把英文输入的 `"` `'` 等自动替换成这些字符，所以英文里的也会变成全角。
  - 自动选择字重（默认开启）：中文字体缺少某个字重时，使用细一档的字重。
  - 行内代码使用等宽字体（默认关闭）：行内代码改用「等宽」页的字体，代码块仍用「代码」页的字体。
  - 双击选词不包含右侧空格（默认关闭）：双击或双击拖选时去掉 Windows 默认多选出的右侧水平空格，覆盖页面和输入框，无闪动。

  前两项只对设置了中文字体的项生效。

## 字号

- 默认 / 衬线 / 等宽：正文字号（px），标题和代码按 Notion 的比例一起缩放，「小字号」页面为 0.875 倍。留空保持 Notion 默认（16 / 17 / 15px）。
- 代码：相对周围文字的百分比，Notion 默认为 85%。
- 页面标题、数据库单元格和界面不受影响。

## 字体小提示

- 只设中文字体时，西文使用该字体自带的西文字形；只设西文字体时，中文仍使用 Notion 原有字体。
- 字体名需与系统中的字体族名一致。

## 更新

运行新版安装程序即可，设置会保留。从源码安装的，退出 Notion 后再次运行 `py -3 tools\nfh.py install` 覆盖安装。从源码安装的可以这样查看状态：

```
py -3 tools\nfh.py status
```

Notion 自身更新后通常不需要重新安装：扩展、扩展开关和你的设置都保存在 Notion 的数据目录（`%APPDATA%\Notion`）里，Notion 更新不会清除它们。如果 Notion 更新后扩展出了问题，请看[故障排查](#故障排查)。

开发时可用 `install --dev-link` 创建指向仓库 `extension\` 的目录联接，修改代码后重启 Notion 即可。

## 卸载

退出 Notion 后，打开 Windows 设置 → 应用 → 已安装的应用 → Notion Font Helper → 卸载。从源码安装的运行 `py -3 tools\nfh.py uninstall`。

只会删除本扩展；若 `extensions` 目录因此变空，会同时清除扩展开关。每次修改 `state.json` 前都会备份到 Notion 目录下的 `nfh-backups\`（保留最近 10 份）。

## 故障排查

- **「视图」菜单里没有 Extensions**（比如 Notion 更新后）：Notion 只在两个扩展开关都打开时才加载扩展。请重新运行安装程序并勾选「显示 Notion 的 Debug 菜单」（源码安装：`py -3 tools\nfh.py install --debug-menu`），打开 Notion，按 `Alt` 后勾选 `Debug` → `Extensions Enabled`，再完全退出并重启 Notion。源码安装可运行 `py -3 tools\nfh.py status` 检查两个开关；下面的命令都要先完全退出 Notion：
  - `isChromeExtensionsEnabled` 不是 `True`，或者显示 `Extension: not installed`：重新运行 `install`。
  - `Debug -> Extensions Enabled` 显示 `off`：运行 `debug-menu on`，打开 Notion，按 `Alt` 后勾选 `Debug` → `Extensions Enabled`，再完全退出并重启 Notion。之后可以用 `debug-menu off` 重新隐藏 Debug 菜单。
  - 显示 `cannot tell`：这个开关由 Notion 加密保存在 `state.blob` 里，`status` 读不出来。如果其他检查都正常，菜单里仍然没有 Extensions，就按上一条重新勾选一次。
- **字体没有变化**：确认设置中「启用」已打开、槽位里填了字体，且该页面的样式与槽位对应。如果设置窗口还能打开，字体却突然不变了，多半是 Notion 改了页面结构，需要更新扩展的选择器，重新安装解决不了。Notion 会在后台自行更新页面代码，和桌面版的版本无关。请[提交 Issue](https://github.com/blurSong/notion-font-helper/issues)，并附上 Notion 版本、扩展版本（设置窗口左下角的「关于」）；源码安装请附上 `status` 的输出。
- **字体下拉列表为空**：在 Notion 页面中点击一下，再回到设置点「刷新字体列表」。
- **提示「Notion 正在运行」**（安装程序），或 `Notion is running. Fully quit it from the tray icon first.`（命令行）：从托盘图标完全退出后重试。

## 限制

- 依赖 Notion 内部的隐藏功能和页面结构，Notion 更新后可能失效。
- 导出的文件（PDF、HTML 等）不受影响。
- 在 Notion 里手动设为红色的行内代码与默认样式无法区分，会跟随「行内代码」的文字颜色设置。
- 暂不支持行高设置。
- 字号很大时，悬停出现的拖动手柄（⋮⋮ 和 +）位置可能略有偏差，仅影响外观。

## 许可

本项目以 [Apache License 2.0](LICENSE) 发布。

## 致谢

标志中的字形：Source Han Serif（SIL OFL 1.1）。

本项目为非官方工具，与 Notion Labs, Inc. 无关；Notion 是其商标。
