# 科研前端demo

BioDesk 是一个在浏览器中操作分子结构的工作台。可以点击原子、残基和链来选择、染色和测距，也可以用中文指令控制视图、读取数据文件和调用本机科研工具。

## 快速试用

1. 安装 Python 3.10 或以上版本，完整解压仓库并保留隐藏目录 `.agents`。macOS 双击「启动.command」，Windows 运行 `Start-Windows.cmd`，或在项目目录运行 `python3 server.py`。访问 [本机工作台](http://127.0.0.1:18762/)。
2. 在右侧「科研工作流」点击「双链染色与测距」。A 链变蓝，B 链变橙，两个 Cα 相距 5.00 Å。展开各步可核对参数和结果。
3. 点击「最高温度时的密度」。内置示例从日志读取峰值所在步，再按时间查密度曲线。两个示例都不需要密钥或外部程序。
4. 在左上角选择「原子」，按住 Shift 点击多个原子，输入「把选中的原子染成绿色」。用 ⌘Z 或 Ctrl+Z 撤销。

只想离线查看结构时，可直接用支持 WebGL 的浏览器打开 `index.html`，使用手动操作和「快捷指令」。

## 科研工作流

项目内置 [bio-research-workflow](https://github.com/zhuyichaochao-source/bio-research-workflow/tree/7bb4fc78920a29f2f93b7f29837ed7e194773174/.agents/skills/bio-research-workflow) 的网页协议与执行循环，保留原始 [SKILL.md](.agents/skills/bio-research-workflow/SKILL.md) 和 [agent_loop.py](.agents/skills/bio-research-workflow/scripts/agent_loop.py)。`workflow.py` 按当前文件、预览轨迹和可用本机程序列出接口并校验调用。`workflow.js` 操作浏览器中的视图、解析附件，将每一步的结果交给下一步。每轮最多 16 次决策。独立的桌面 PyMOL MCP 服务需要另行配置。

可通过「＋ 数据文件」添加已有日志和表格。切换到云端时，模型会收到指令、工作区信息（含附件名和列名）和工具返回的结果。原文件不会自动发给云端。请用本地模式处理敏感数据。

运行 `python3 -m unittest discover -s tests -v` 检查原始 skill 与网页宿主的交互。测试使用模拟模型和网页回执，无需联网。

## 连接 Agent 和本机工具

服务仅监听本机，首次使用默认选择本地规则。切换到本地模型后，填写 OpenAI 兼容服务的端口。云端模式从环境变量 `BIODESK_BASE_URL` 和 `BIODESK_API_KEY` 读取配置。模型可以从列表选择，也能手动填写 ID。

| 工作区 | 已支持的操作 |
| --- | --- |
| PyMOL、VMD | 分子渲染、读取原子数、打开桌面视图与预览轨迹 |
| Open Babel、GROMACS、OpenMM | 转换 SDF、导出 GRO、查看拓扑与曲线 |
| NAMD、CHARMM | 启动检查、读取版本与查看日志 |
| BLAST+ | 查看 pdbaa 数据库信息与导入已有的 TSV 结果 |

外部引擎、数据库和密钥需自行配置。当前版本不提交模拟或序列搜索任务。Windows 版尚未在 Windows 实机验证。

[使用说明](使用说明.md) · [Windows 配置](Windows.md) · [3Dmol.js 许可](3Dmol-LICENSE.txt)
