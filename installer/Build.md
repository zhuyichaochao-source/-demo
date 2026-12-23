# BioDesk 1.1.2 构建和验收

本文件面向维护者。使用者只要解压相应系统的一体包，按根目录 README.md 或 SKILL.md 安装。

## 从项目源码重建网页、插件和插件安装技能

以 BioDesk-Source 为当前目录。打包器使用 Python 标准库。一体包构建器要求 Python 3.11 或更高版本。插件与共享服务的单元测试还会运行 Node.js。以下目录和端口均应使用独立的测试环境。不要在内测人员的实际账户中运行安装测试。

```sh
python3 -B vscode/scripts/build.py build/core
python3 -B -m unittest discover -s vscode/tests -v
python3 -B -m unittest discover -s installer/tests -v
node --test tests/test_*.js
```

- `BioDesk-Web-1.1.2.zip` 含工作台、Python 模块、应用说明和测试。
- `BioDesk-1.1.2.vsix` 中的 `extension/runtime/` 与网站的 70 份应用文件逐字节一致。新增前端资源或 Python 入口时要更新打包器及对应测试。
- `install-biodesk-vscode.zip` 是构建一体包时要用的中间产物。测试人员应从一体包根目录的 `install-biodesk/SKILL.md` 开始。插件安装辅助文件只负责 VSIX 和扩展自检。

此三项在交付前从项目源码归档独立重建，并逐字节对照。网站完整 Python 回归另需已部署的科学工具和原测试数据。个人工作区、外部数据集、模型、账号和授权凭据均不进入源码包。

## 复查已生成的三个发行包

在同一个目录放好三个平台 ZIP，直接运行下面的命令。检查需逐个读取大文件。

```sh
python3 -B installer/audit.py release
```

它校验包内文件清单和 SHA-256，核对启动器引用的校验值、内嵌 VSIX 清单、应用文件一致性、共享数据库与技术手册。外层 ZIP 的来源及完整性另用可信渠道提供的总校验文件复核。内置摘要不能代替发行者签名。

## 从私有离线缓存重新组装

组装基于经过校验的上游原件，源码包本身只提供项目代码、安装脚本、构建配方索引与依赖清单。厂商安装介质和分发凭据由获授权的构建者保管。使用前请核对 NOTICE.md 和相应许可。

1. 准备不可与用户环境混用的构建根目录，下称 `CACHE`。复制项目 `manifests/` 到其中。按各平台计划的 `actions.LINK` 下载并校验 conda-forge 的包，原样保留在 `downloads/<subdir>/<fn>`。OpenMM 的 CPython 3.12 wheel 放到 `downloads/openmm/`，Windows 的 UCRT 包放到 `downloads/msys2/`。构建 Python 环境需预装 zstandard。
2. 为 Ubuntu 准备官方 NCBI Linux 发行目录，另两个系统的官方压缩文件保存于 `downloads/ncbi/`。将核对过的 2026-12-08 pdbaa 快照放在 `stage/shared/pdbaa.tar.gz`。构建器会核对预期摘要。
3. 在 `CACHE/stage/core` 生成前述核心产物，解压 `install-biodesk-vscode.zip` 到同一目录。各平台执行 `installer/build_runtime.py`，然后将 `runtime.tar.gz` 解压到对应 `stage/<platform>/check/`，供构建器提取清单。Ubuntu 还需要已校验的私有图形依赖归档 `stage/linux-64/cx-libs.tar.gz`，供安装器解到 CX-runtime 目录。现有发行包中可按其摘要核对这份补充材料。
4. 按 `manifests/cx-production.json` 核对原始厂商文件名和 SHA-256。Windows 和 Mac 的介质分别来自 `CACHE/downloads/chimerax/windows/` 与 `mac_arm64/`。Ubuntu 的原件来自 `SUPPORT/structbio-tools/chimerax/downloads/`。将获授权的适用许可网页放到 `CACHE/manifests/cx-windows-terms.html`。只使用许可内容，禁止放入注册回执或私有下载链接。
5. 将核对过的讲解文件复制到 `CACHE/stage/core/BioDesk-Tech.html`。如要重新生成，用 `installer/briefing.py` 嵌入 5 张经检查的内置样例实测图。此步骤避免带入测试账号、工作区文件名和会话片段。

示例命令中的 CACHE、SUPPORT、NCBI_LINUX 分别指独立缓存、依赖根目录和已解压的官方程序目录。执行前请按上文准备各平台原件。

```sh
python3 -B vscode/scripts/build.py "$CACHE/stage/core"
python3 -B -m zipfile -e "$CACHE/stage/core/install-biodesk-vscode.zip" "$CACHE/stage/core"
for platform in win-64 osx-arm64 linux-64
do
    python3 -B installer/build_runtime.py "$platform" "$CACHE" "$NCBI_LINUX"
    mkdir -p "$CACHE/stage/$platform/check"
    tar -xzf "$CACHE/stage/$platform/runtime.tar.gz" -C "$CACHE/stage/$platform/check"
    python3 -B installer/package.py "$platform" "$CACHE" "$SUPPORT" release
done
python3 -B installer/audit.py release
```

## 人工验收

先用全新、未安装 BioDesk 的用户目录运行对应平台的安装器并加 `--full --no-open`，核查工具报告、插件版本和扩展列表。分别按网页优先、插件优先打开同一个活动项目，检查双向选区、视图和操作回执。使用两个无业务数据的窗口验证冲突处理。再次运行相同安装器应保留同一版本的插件和用户数据。请在各目标系统上重复这些步骤，单独记录兼容层测试和架构检查。
