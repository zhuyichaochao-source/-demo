# BioDesk for Windows

内测一体包请在外层目录运行 `Install.cmd`。安装后从开始菜单的 BioDesk 或 VS Code 的「在浏览器中打开同一项目」启动。以下配置针对单独下载的网页源码。

先将 ZIP 完整解压，并保留 `.agents` 目录。不要直接在压缩包里打开文件。

- **离线体验**　用 Edge 或 Chrome 打开 index.html。浏览器需启用 WebGL。可使用示例、载入本地分子、选择和染色、测距、导出 PNG，以及本地规则。无需 Python。
- **科研工作流**　安装 Python 3.10 或以上版本，双击 Start-Windows.cmd。浏览器会自动进入当前活动项目。首次启动默认使用本地规则。可点击右侧的「双链染色与测距」或「最高温度时的密度」试用。
- **本地模型**　切换到「本地模型」，输入本机 OpenAI 兼容服务端口。支持读取 /v1/models 或手动输入 ID，推理使用 /v1/chat/completions。
- **云端模型**　点击「接口设置」，填写服务商的 HTTPS 根地址和密钥，点击「测试连接并获取模型」，从列表中筛选模型 ID 后点「保存并使用」。服务退出后手动输入的密钥会释放。仍可使用启动时的环境变量。
- **外部程序**　浏览器功能与原生软件分开安装。按需在启动脚本使用的 Python 环境中提供 pymol2、openmm。将 obabel.exe、gmx.exe、vmd.exe、blastdbcmd.exe、blastp.exe、namd3.exe、charmm.exe 所在目录加入 PATH，需各程序有兼容的 Windows 版本。只安装在 WSL 内的程序不在此检测范围。BLAST+ 数据库可放入 db 子目录，或用 BIODESK_PDBAA 指向数据库绝对路径前缀（如 D:\Data\pdbaa，不加 .pin）。工作区中的「刷新检测」可查看状态。

- **ChimeraX**　从 [UCSF 官网](https://www.rbvi.ucsf.edu/chimerax/download.html) 获取 Windows 版本并安装。若未检测到，可将 `BIODESK_CHIMERAX` 指向 `ChimeraX.exe` 的完整路径，再从该终端启动 BioDesk。点「打开 ChimeraX」启动带有 AI 面板的独立窗口。详见 [接入说明](ChimeraX.md)。

桌面窗口默认独立。点击顶部「打开 PyMOL」或「打开 VMD」，也可以在「示例中心」一键打开三个窗口。同色项目编号仅表示属于同一个项目，定位窗口不会同步画面。点「视图同步 · 关」，勾选两至四个已打开的视图，选择 ChimeraX 时请同时选择网页，点「开始同步」。要退出联动，点「停止同步」。Ctrl+K 可搜索指令，回车只填入输入框。

通过 BIODESK_PYMOL_PYTHON 指定已安装 PyMOL、Qt 和 NumPy 的 python.exe，或使用工作台所在的 Python 环境。载入单帧 PDB 后点网页顶部的「打开 PyMOL」，即可单独启动 PyMOL。无需模型或轨迹。VMD 可用 BIODESK_VMD 指定 vmd.exe，独立 Agent 面板依赖 Tk。原生面板默认跟随网页模型，有推荐时按空格补全、回车发送，Shift + 空格输入普通空格。可在网页输入框下切换补全键。

此包不含 Mac 环境、第三方引擎、pdbaa 或注册信息。Windows 启动脚本和原生工具尚未在 Windows 实机上测试。
