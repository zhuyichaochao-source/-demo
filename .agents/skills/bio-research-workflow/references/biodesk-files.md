# BioDesk 文件与回放

适用于 BioDesk 2.1.0 网页与编辑器。此说明仅供咨询，不能作为操作授权或任务成功的证据。

## 自备输入

在「工具」的「软件中心」中，选择「运行模拟」和「我的文件」，选择引擎后一起选齐同一体系的文件。确认显示的参数、原子数与顺序。单独的 PDB 不能确定力场。导入失败时不要自行切换示例。

- NAMD 使用 PSF、单帧 PDB 和 PRM 或 PAR 参数文件。可另附一份 .namd 或 .conf 配置。
- CHARMM 的常规输入是 PSF、PDB 或 CRD 坐标及 PRM 或 PAR 参数文件。PSF 采用数字原子类型时需要对应的 RTF。可附单段 .inp 配置。
- OpenMM 使用序列化的 System XML 和匹配的单帧 PDB，可选运行参数 JSON。State XML 或 Python 脚本不能替代 System XML。
- GROMACS 可单独选择一个已编译的 TPR。另一种方式是同时选择 MDP、TOP、GRO 或 PDB 坐标和所引用的 ITP。用到 NDX 索引时也要一起选择。

## 内置示例

在「软件中心」的「运行模拟」中选择内置氩原子示例，无需自备文件。核对引擎、时长和目标温度。导出的 .bdrun 是输入包，文件清单随引擎变化。

- NAMD 包含 argon.namd、argon.pdb、argon.psf、argon.prm。
- CHARMM 包含 argon.inp、argon.prm、argon.pdb。
- OpenMM 包含 argon-openmm.json、argon.pdb。
- GROMACS 包含 argon.mdp、argon.pdb、argon.top。

## 轨迹导入

已有轨迹可在「软件中心」的「轨迹回放」中点「上传文件」，无需重新提交模拟。支持单个 .bdsim 或 BioDesk 结果 ZIP，也支持多帧 PDB、XYZ。坐标 DCD 可单独回放，转到主视图或桌面 VMD 时请提供匹配的 PDB。本机安装 MDAnalysis 后可按段读取 DCD 或 XTC，主视图和桌面联动需要匹配的 PDB，联动和导出取当前分段。网页分块上传限 4 GiB，每段最多 120 帧及 25 万个原子坐标。仅有轨迹不能推定温度和能量，需有对应记录。

## 结果包

对于内置氩示例，网页回放可直接打开 BioDesk 结果 ZIP 或包内的 trajectory.bdsim。温度和能量在 energy.csv，表中能量单位为 kcal/mol。桌面 VMD 可先载入 argon.pdb，再为同一体系添加 argon.dcd。也可用配套的 argon.psf 作为拓扑。以压缩包内实际存在的文件为准。自备体系使用不同的结构和轨迹文件名，不能套用 argon 文件名。

## 来源

- md_inputs.py 的 namd、charmm、openmm 和 gromacs 校验自备输入。
- md_engines.py 的 INPUTS 和 input_package 定义内置示例的输入包。
- md_files.js 的 load、fromArchive 和 toPDB 处理回放与结构传递。
- md_results.py 的 archive 和 convert_custom 区分两种结果包。
- index.html 的 mdOpen、mdCustom、mdReplayTab 提供入口。
