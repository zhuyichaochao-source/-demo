---
name: install-biodesk-vscode
description: 安装或检查随本技能提供的 BioDesk 分子工作台 VS Code 插件。适用于用户要求在本机或指定的 Remote-SSH 主机安装 BioDesk 的情况。
---

# 安装 BioDesk

以本文件所在目录为基准。安装包在 `assets/`，无需下载其他同名扩展，也无需另行部署网页。直接读取本文件即可安装。如果用户只要求安装 BioDesk，无需将技能写入全局技能目录。

1. 确定要安装到哪个 VS Code。默认使用当前电脑的标准 VS Code。用户指定了 Insiders、配置文件或远程主机时，选择对应客户端和扩展宿主。使用 Remote-SSH 时，先确认终端连着目标主机，别把本地安装当作远端已安装。
2. 需要 VS Code 1.85 或更新版本和 Python 3.10 或更新版本。在本文件所在目录运行 `python3 scripts/install.py --install`，Windows 可用 `py -3 scripts/install.py --install`。如果默认 Python 过旧，查找可用的新版解释器并用它的绝对路径执行。仅做离线自检时改用 `--check`。脚本核对随包文件、启动并关闭一次测试后端，再检查 VS Code 已安装的扩展。已有相同版本会直接验证。若已装版本更高，保留它并报告。校验失败时请停止，勿绕过校验或自行更新摘要。
3. 没有找到命令时，用 `--code "完整的 VS Code CLI 路径"`，也可指定 `--profile "配置文件名"`。macOS 通常可用 `/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code`，Windows 可查 `Microsoft VS Code\bin\code.cmd`。找不到客户端时说明缺少的前提。不要为此更改全局 PATH、权限或安装其他科研软件。
4. 回报实际安装位置、扩展标识和版本、后端自检结果。能操作界面时在受信任的工作区运行 **BioDesk: 打开工作台**，试用本地规则的「双链染色与测距」，核对 5.00 Å。没有图形环境时，说明界面未核验。界面找不到命令时，可重新加载窗口。可用 **BioDesk: 检查运行环境** 查看可用工具。

两端共用本机活动项目。运行 **BioDesk: 在浏览器中打开同一项目**，核对「项目已互通」。插件自动查找一体包的私有 Python，其次查找系统解释器。若使用一体包，请将 `biodesk.pythonPath` 留空。若使用独立 VSIX 且未能自动找到解释器，可在对应主机上设置通过自检的解释器绝对路径，再重新加载窗口。请勿把密钥放入聊天、项目文件或日志。
