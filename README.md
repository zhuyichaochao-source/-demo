# 科研前端demo

BioDesk 是一个在浏览器中操作分子结构的工作台。可以点击原子、残基和链来选择、染色和测距，也可以用中文指令控制视图和调用本机科研工具。

## 快速试用

1. 下载仓库并解压，用支持 WebGL 的浏览器打开 `index.html`。离线模式不需要安装 Python 或填写密钥。
2. 在左上角选择「原子」，按住 Shift 点击多个原子，再用左下角色板染色。用 ⌘Z 或 Ctrl+Z 撤销。
3. 选择「双链示例」，输入「测量首个 Cα 距离」，示例结果为 5.00 Å。

## 连接 Agent 和本机工具

使用 Python 3.10 或以上版本，在仓库目录执行 `python3 server.py`。macOS 也可双击「启动.command」，Windows 可运行 `Start-Windows.cmd`。服务仅监听 [127.0.0.1:18762](http://127.0.0.1:18762/)。

默认使用本地规则。切换到本地模型后，填写 OpenAI 兼容服务的端口。云端模式从环境变量 `BIODESK_BASE_URL` 和 `BIODESK_API_KEY` 读取配置。模型可以从列表选择，也能手动填写 ID。

| 工作区 | 已支持的操作 |
| --- | --- |
| PyMOL、VMD | 分子渲染、读取原子数、打开桌面视图与预览轨迹 |
| Open Babel、GROMACS、OpenMM | 转换 SDF、导出 GRO、查看拓扑与曲线 |
| NAMD、CHARMM | 启动检查、读取版本与查看日志 |
| BLAST+ | 查看 pdbaa 数据库信息与导入已有的 TSV 结果 |

外部引擎、数据库和密钥需自行配置。当前版本不提交模拟或序列搜索任务。Windows 版尚未在 Windows 实机验证。

[使用说明](使用说明.md) · [Windows 配置](Windows.md) · [3Dmol.js 许可](3Dmol-LICENSE.txt)
