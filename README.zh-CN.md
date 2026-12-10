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
- 修改后即时生效，无需刷新。
- 字体的回退顺序：西文字体 → 中文字体 → Notion 原有字体（随 Notion 的语言而定）。

## 首次安装

需要 Windows、Python 3.12（`py -3`）。

1. 获取代码：`git clone https://github.com/blurSong/notion-font-helper.git`，或在仓库页面选择 Code → Download ZIP 后解压。
2. 从任务栏托盘图标**完全退出** Notion（仅关闭窗口是不够的）。
3. 在本仓库目录运行：

   ```
   py -3 tools\nfh.py install --debug-menu
   ```

4. 打开 Notion，按 `Alt` 调出菜单栏，选择 `Debug` → 勾选 `Extensions Enabled`。
5. 完全退出并重新启动 Notion。
6. （可选）退出 Notion 后运行 `py -3 tools\nfh.py debug-menu off` 隐藏 Debug 菜单。扩展开关已保存，不受影响。

## 打开设置

`Alt` → `视图` → `Extensions` → `Notion Font Helper`，会弹出设置窗口。设置窗口的语言跟随 Notion：Notion 设为中文时显示中文，其他语言显示英文。

窗口左上角整行是总开关「启用 Notion Font Helper」；关闭后下面的所有设置都不可修改。左侧选择要配置的项目（默认 / 衬线 / 等宽 / 代码），右侧编辑：预览、西文字体、中文字体和字号；字号框默认以灰色显示 Notion 的默认值，点 + / − 或按 ↑ / ↓ 即可从该值开始调整。左下角的「刷新字体列表」重新检测本机字体，「关于」显示版本和 GitHub 地址。

「代码」页的「行内代码」一行用来修改行内代码的颜色，不影响代码块：上面一排选文字颜色（「默认」保持 Notion 的红色，「跟随正文」与所在文字同色），下面一排选背景（「默认」保持 Notion 的浅灰，「无」去掉背景）。颜色取自 Notion 自己的调色板，深色模式下自动适配。你在 Notion 里手动上过色的行内代码保持原色；手动设为红色的除外，它和默认样式看起来完全一样，会跟随设置。

左侧的「设置」页有「混合排版」两项，只对设置了中文字体的项生效（鼠标移到名称上可看到说明）：

- **引号等标点显示为全角**（默认关闭）：“ ” ‘ ’ — … · 这七个字符改用中文字体显示为全角（需要同时设置西文字体才有区别），与 Vim 的 `ambiwidth=double` 相同。注意 Notion 会把英文输入的 `"` `'` `--` `...` 自动替换成这些字符，所以开启后英文里的引号、破折号和省略号也会变成全角。
- **自动选择字重**（默认开启）：中文字体缺少某个字重时，使用细一档的字重；粗体（600 及以上）不会低于 500，仍然比正文粗。

「样式」一节有一项：

- **行内代码使用等宽字体**（默认关闭）：行内代码改用「等宽」页的字体（「等宽」页留空时使用 Notion 等宽体的字体），代码块仍使用「代码」页的字体。例如「默认」设 Geist、「等宽」设 Geist Mono、「代码」设 JetBrains Mono。注意「等宽」页的字体同时也作用于样式为「等宽」的页面。

字体下拉列表来自本机已安装字体。首次使用时，在任意 Notion 页面中点击一下即可完成字体检测。

## 字号

默认、衬线、等宽三个槽位可设置「字号」（正文字号，单位 px，10–40，支持 0.5 步进）；留空保持 Notion 默认（默认 16px、衬线 17px、等宽 15px）。

- 影响范围：正文和各级标题按 Notion 自身的比例一起缩放；行内代码和代码块也随之缩放。开启「小字号」的页面使用设置值的 0.875 倍并四舍五入为整数 px（例如设为 18px，小字号页面为 16px）。
- 不受影响：页面标题、数据库单元格等固定字号的部分，以及所有界面元素。
- 代码槽位的字号是相对周围文字的百分比（50–150%），Notion 默认为 85%。
- 字号可以只设置而不设置字体。「重置此项」会同时清除这一项的字体和字号。
- 字号很大时，悬停出现的拖动手柄（⋮⋮ 和 +）位置可能略有偏差，仅影响外观。

## 字体小提示

- 只设置「中文字体」时，西文字符会使用该字体自带的西文字形。
- 只设置「西文字体」时，中文仍使用 Notion 原有的中文字体。
- 想要中西文混排：西文字体选西文字体，中文字体选中文字体。
- 字体名需与系统中的字体族名一致；未找到时会显示提示，但仍会保存。

## 更新

退出 Notion 后再次运行 `py -3 tools\nfh.py install`，会覆盖安装最新版本。查看状态：

```
py -3 tools\nfh.py status
```

Notion 自身更新后通常不需要重新安装：扩展、扩展开关和你的设置都保存在 Notion 的数据目录（`%APPDATA%\Notion`）里，Notion 更新不会清除它们。如果 Notion 更新后扩展出了问题，请看[故障排查](#故障排查)。

开发时可用 `install --dev-link` 创建指向仓库 `extension\` 的目录联接，修改代码后重启 Notion 即可。

## 卸载

退出 Notion 后运行：

```
py -3 tools\nfh.py uninstall
```

只会删除本扩展；若 `extensions` 目录因此变空，会同时清除扩展开关。每次修改 `state.json` 前都会备份到 Notion 目录下的 `nfh-backups\`（保留最近 10 份）。

## 故障排查

- **「视图」菜单里没有 Extensions**（比如 Notion 更新后）：Notion 只在两个扩展开关都打开时才加载扩展。运行 `py -3 tools\nfh.py status` 检查；下面的命令都要先完全退出 Notion。
  - `isChromeExtensionsEnabled` 不是 `True`，或者显示 `Extension: not installed`：重新运行 `install`。
  - `Debug -> Extensions Enabled` 显示 `off`：运行 `debug-menu on`，打开 Notion，按 `Alt` 后勾选 `Debug` → `Extensions Enabled`，再完全退出并重启 Notion。之后可以用 `debug-menu off` 重新隐藏 Debug 菜单。
  - 显示 `cannot tell`：这个开关由 Notion 加密保存在 `state.blob` 里，`status` 读不出来。如果其他检查都正常，菜单里仍然没有 Extensions，就按上一条重新勾选一次。
- **字体没有变化**：确认设置中「启用」已打开、槽位里填了字体，且该页面的样式与槽位对应。如果设置窗口还能打开，字体却突然不变了，多半是 Notion 改了页面结构，需要更新扩展的选择器，重新安装解决不了。Notion 会在后台自行更新页面代码，和桌面版的版本无关。请[提交 Issue](https://github.com/blurSong/notion-font-helper/issues)，并附上 `status` 的输出。
- **字体下拉列表为空**：在 Notion 页面中点击一下，再回到设置点「刷新字体列表」。
- **安装时提示 `Notion is running. Fully quit it from the tray icon first.`**：从托盘图标完全退出后重试。

## 限制

- 依赖 Notion 内部的隐藏功能和页面结构，Notion 更新后可能失效。
- 导出的文件（PDF、HTML 等）不受影响。
- 在 Notion 里手动设为红色的行内代码与默认样式无法区分，会跟随「行内代码」的文字颜色设置。
- 暂不支持行高设置。

## 许可

本项目以 [Apache License 2.0](LICENSE) 发布。

## 致谢

标志中的字形：Source Han Serif（SIL OFL 1.1）。

本项目为非官方工具，与 Notion Labs, Inc. 无关；Notion 是其商标。
