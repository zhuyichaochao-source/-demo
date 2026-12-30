# 从 BioDesk 使用 ChimeraX

点 BioDesk 顶部的 **软件联动**，在 ChimeraX 一行点 **打开**。有图形桌面时会打开 UCSF ChimeraX 和内嵌的「BioDesk · 科研 Agent」面板。无桌面的 Linux 服务器可以用本机程序离屏渲染，在网页里查看快照、操作结构和使用 AI。

## 第一次使用

1. 按自己的使用场景从 [UCSF 官网](https://www.rbvi.ucsf.edu/chimerax/download.html) 获取并安装 ChimeraX。BioDesk 源码包不含第三方程序。
2. 用 Python 3.10 或以上版本在完整解压的目录运行 `python3 server.py`，访问 [本机工作台](http://127.0.0.1:18762/)。直接双击 HTML 文件无法连接本机程序。服务与 ChimeraX 在同一台主机运行。
3. 载入内置双链示例。在网页的「科研工作流」输入 **打开 ChimeraX，选中 2 和 10 号原子并测距**。结果应为 **5.000 Å**。此时网页仍保留自己的选区。
4. 在网页输入 **在 ChimeraX 测量 1 号和 2 号原子的距离**。结果应为 **1.200 Å**。这条指令只读取指定序号，当前选区仍是 2 和 10。使用原生 AI 面板时可以省略软件名。

插件随 BioDesk 启动的会话加载。单独启动 ChimeraX 或打开已有会话不会自动安装插件。选区传递只涉及 BioDesk 打开的对应模型。导出 PNG 会渲染当前视口，请先检查其中的可见内容。

## 从网页或原生面板操作

| 目的 | 网页指令示例 |
| --- | --- |
| 查看结构 | 查看 ChimeraX 的结构和选区 |
| 从网页传一次选区 | 把网页选区发送到 ChimeraX，测量这两个原子的距离 |
| 把选区取回网页 | 把 ChimeraX 选区取回网页 |
| 选原子、染色并聚焦 | 在 ChimeraX 选中 2 和 10 号原子，染成蓝色并聚焦 |
| 只读取指定的两个原子 | 在 ChimeraX 测量 1 号原子和 2 号原子的距离 |
| 仅选区球棍 | 在 ChimeraX 把当前选区换成球棍，再把选区染成蓝色 |
| 全局显示方式 | 在 ChimeraX 显示分子表面并导出 PNG |
| 查看另一帧 | 在 ChimeraX 切换到第 7 帧并渲染图片 |
| 恢复全景 | 在 ChimeraX 重置视角 |

- 选中原子后点「仅选区显示球棍」。模型可先调用 `cx_show_as("selected", "球棍")`，再调用 `cx_color("selected", "蓝")`。空选区时按钮禁用，接口拒绝执行。回执核对已显示为球棍的选中原子数，整体样式由 `cx_style` 单独控制。已有的不透明表面可能遮住内部原子。
- 在桌面面板中可以先说「把选区染蓝，等我确认」，收到追问后直接答复或改色。请在同一窗口回复。改变帧或选区后，原确认失效，需要重新指定操作。

- 网页的「发送网页选区」和「取回选区」各执行一次。原生面板可输入“把网页选区发送到 ChimeraX”，只会向当前项目的活动页面请求一次最新选区。页面未响应、选区为空或存在未导出的网页坐标预览时，原选区会保留。返回网页的方向请在网页发起。
- 网页和各桌面窗口独立操作。传递选区后，继续点选、染色、换帧或调整镜头只改变当前窗口。点「软件联动 → 查看面板」可返回已连接的 ChimeraX 面板。
- 在网页预览坐标变换后，如需把新坐标交给 ChimeraX，请导出 PDB 副本再重新载入。若要继续使用原数据，可先恢复网页坐标。
- 图像是本机程序生成的 960 × 720 PNG。可在网页点「下载 PNG」或在原生面板点「另存图片」。桌面手动旋转后，请点「刷新快照」。关闭网页面板仍保持连接。「断开连接」会结束离屏进程，桌面模式会保留独立窗口并停止插件连接。
- 原生面板默认「跟随网页」，也可独立选「本地模型」或「云端 API」。使用本地模型时需另行启动兼容 OpenAI 的服务，填写端口和模型 ID。推荐短语只填入输入框，回车或点击「发送给 Agent」才会执行。

## 轨迹与回放

在「模拟与回放」中打开已有轨迹，或运行内置的氩原子示例。等待任务完成，在回放面板暂停于目标位置，点「打开 ChimeraX」。BioDesk 会将预览轨迹载入主视图并定位到对应帧。带初始构型的回放可从索引 0 开始。主视图和 ChimeraX 都从第 1 帧开始计数，回放索引 18 对应第 19 帧。

- 从主视图打开 ChimeraX 需要格式匹配的 PDB。单帧最多 60,000 个原子。轨迹预览最多 120 帧，原子数乘以帧数不超过 100,000。各帧的原子身份和顺序必须相同，PDB 原子序号必须唯一。分子表面最多支持 20,000 个原子。
- 测距使用当前帧的笛卡尔坐标，单位为 Å，不作周期边界最小镜像校正。PDB 中坐标以小数点后三位保存，与原始轨迹可能有轻微舍入差。
- 「示例中心」的 1CRN 有 24 帧合成刚体旋转，可用来分别检查两个窗口的帧号和播放位置。它不含模拟得到的构象变化。

## 配置与排查

BioDesk 优先使用 `BIODESK_CHIMERAX` 指定的绝对路径。未指定时检查工具目录、平台常见安装目录和 PATH。启动前可在终端设定下列变量。

| 变量 | 用途 |
| --- | --- |
| `BIODESK_CHIMERAX` | 程序绝对路径。macOS 也可指向 .app，Windows 指向 ChimeraX.exe |
| `BIODESK_CHIMERAX_MODE` | `auto` 为默认值。Linux 无 DISPLAY 和 WAYLAND_DISPLAY 时自动选 `offscreen`。有桌面时可选 `desktop` |
| `BIODESK_CHIMERAX_WORK` | 本机会话临时目录，默认位于项目 `work/chimerax` 下 |
| `BIODESK_CHIMERAX_LOG` | 可选的本机诊断日志文件路径，需对所在目录有写入权限 |
| `BIODESK_PORT` | BioDesk 监听的本机端口，默认 18762 |

Linux 无图形桌面时可以运行以下命令。请将示例路径换成本机程序位置。如已自动检测到，可省略第一行。

```sh
export BIODESK_CHIMERAX=/path/to/ChimeraX
BIODESK_CHIMERAX_MODE=offscreen python3 server.py --quiet
```

本次实测环境为 Linux x86-64 和 UCSF ChimeraX 1.13。桌面模式需要可用的显示环境，建议在普通用户图形会话中运行。其他平台请按 [UCSF 启动参数说明](https://chimerax.readthedocs.io/en/latest/apps/ChimeraX/ChimeraX.html) 核对程序路径和图形支持。若原生场景被删除或更改了原子序号，请断开后重新从网页打开。

## 接口和验证

- `POST /tool` 的 `{"tool":"status"}` 返回 `chimeraxDesktop` 和 `chimeraxMode`。前者只表示找到程序，真正可用性以载入和渲染回执为准。
- `POST /chimerax` 接受 `open`、`status`、`raise`、`act` 和 `detach`。操作需匹配当前项目和网页。会话创建后还要匹配会话 ID。接口不接受任意脚本、命令或客户端指定的文件路径。
- 网页通过 `/workflow` 调用 `chimerax` 后端。原生面板使用 `POST /ai/chimerax`。可用操作和参数见 [工具定义](chimerax_agent.py)。程序对模型输出做参数校验，并用原生回执确认距离、选区和图像生成情况。
- 模型可以看到指令、用户在文字中写出的序号、当前视图及项目摘要、工具回执，网页按工作流设置也可能传入历史和附件名。ChimeraX 接口不会自动将原始 PDB、坐标序列、PNG、会话密钥或 API 密钥写入提示词。使用云端服务前请检查共享数据范围。
- `python3 -B -m unittest discover -s tests -p test_chimerax.py` 检查输入约束、项目归属、一次性传递和 AI 回执，无需安装第三方程序。
- 配好 Chromium、Python 的 websocket-client 及本机 ChimeraX 后，运行 `CHROME_BIN=/path/to/chromium python3 -B tests/browser_chimerax.py` 做网页实测。添加 `BIODESK_TEST_CHARMM=1` 可用单独的临时队列验证 CHARMM 氩原子示例和第 19 帧的原子间距。`BIODESK_CX_EVIDENCE` 可指定截图目录。
- 已安装三个桌面程序且有图形环境时，可运行 `CHROME_BIN=/path/to/chromium python3 -B tests/browser_chimerax_desktop.py`。该脚本会实际打开三个桌面窗口，检查原生 AI 接口、单次传递选区和各窗口独立换帧，然后关闭本次测试创建的进程。
