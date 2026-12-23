---
name: install-biodesk
description: 在当前电脑离线安装、更新或检查 BioDesk 内测一体包。为浏览器和 VS Code 接入同一个本机工作台，安装内置的科学工具、数据库与 VSIX，检查版本及连接状态。
---

# 安装 BioDesk 内测一体包

以本文件所在的解压目录为根目录。无需安装本技能到全局目录，也无需下载另一个同名扩展。先阅读同目录的 README.md 和 NOTICE.md。内测包仅供授权组内使用，请勿上传、公开发布或代填任何账号和凭据。

1. 检查系统和 CPU 架构是否匹配 `assets/bundle.json`。解压到普通用户目录，Windows 建议用短路径。用当前用户运行，避免 sudo 或修改系统 PATH。ChimeraX 的 Windows 官方安装器可能要求 UAC 确认，由使用者处理。检查至少有 6 GB 可用。无需系统 Python 或 Node.js。Apple Silicon 完整套件要求 macOS 14 或更新版本。
2. 使用同目录下唯一的 Install 启动器。Windows 在 PowerShell 执行 `.\Install.cmd --no-open --full`，macOS 执行 `sh ./Install.command --no-open --full`，Ubuntu 执行 `sh ./Install.sh --no-open --full`。脚本会校验 SHA-256、准备私有环境、安装网页、注册快捷入口，在检测到 VS Code 后安装并回查 `biodesk-local.biodesk`。校验失败请停止，报告出错文件。只接受可信来源，勿绕过操作系统的安全提示。若使用人不在 ChimeraX 授权范围、尚未同意适用条款或不希望安装它，请加 `--skip-chimerax` 安装其他组件并按实报告。
3. 需要特定编辑器时加 `--code "VS Code CLI 绝对路径"`，可选 `--profile "名称"`。默认使用本机标准版。无 CLI 时查找已装编辑器的 bin 目录，找不到则保留本地 VSIX 并说明未装入编辑器。已安装的较新版本会保留。Remote-SSH 需在相应的扩展宿主上安装匹配架构的套件。
4. 检查用户目录下 `.biodesk/install.json` 的版本与 root。该目录里的 `server.json` 含私有会话凭证，请勿打印或发给用户。若有 `BIODESK_HOME`，用它替代 `.biodesk`。核对本轮控制台和安装目录下的 `tool-check.json`，区分工具检测 tools_detected 与实际运行检查 checks。自检有 FAILED 时逐一报告。无图形界面时仅报告实际完成的命令行验证。
5. 有图形界面时打开 BioDesk，在受信任的工作区中运行「BioDesk: 打开工作台」及「BioDesk: 在浏览器中打开同一项目」。若没有用户正在编辑的内容，可以用内置「双链染色与测距」核对 5.00 Å，两端状态都应为「项目已互通」。已有工作时保留原状。报告实际安装目录、VSIX 版本、工具检测情况、两端是否实测，以及仍需用户处理的系统提示。

首次安装或补装 VS Code 后可重复运行同一启动器。不要上传工作区、改动用户的 API 配置、清除现有项目或删除旧版本。
