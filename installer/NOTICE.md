# BioDesk 1.1.2 ｜ 内部测试与第三方组件

此套件用于项目方确认已获准的内部测试范围。请保留原始许可、署名及相应源码。向其他团队提供之前，应重新核对适用的许可及分发范围。无公用账号、API 密钥、模型权重或私人研究数据随包提供。

## 随包程序

- **UCSF ChimeraX 1.13**。assets 内是未经修改的官方发行介质。保留项目方持有的书面分发授权，限定在其许可的接收者和用途内。适用条件请读 [随包非商业许可](docs/ChimeraX-License.html) 及 [UCSF 官方页面](https://www.rbvi.ucsf.edu/chimerax/download.html)。启动安装表示你已确认适用条款。没有相应权限时请勿使用或转发该介质。请勿公开发布本 ZIP。
- **开源版 PyMOL 3.1.0**。附带 [PyMOL Open Source](https://github.com/schrodinger/pymol-open-source/blob/master/LICENSE) 发行物。没有附带商业版或激活信息。三维网页由 3Dmol.js 提供，许可见 [3Dmol-LICENSE](docs/3Dmol-LICENSE.txt) 及应用目录中的许可文件。
- **[Open Babel](https://openbabel.org/docs/Introduction/faq.html) 3.2.1、[GROMACS](https://www.gromacs.org/about.html) 和 [OpenMM](https://github.com/openmm/openmm) 8.6.1**。Windows 的 GROMACS 为 MSYS2 UCRT 2026.4，macOS 与 Ubuntu 为 conda-forge 2026.3。CPU 运行，无须预装 CUDA。
- **[NCBI BLAST+](https://ftp.ncbi.nlm.nih.gov/blast/executables/blast+/2.17.0/) 2.17.0**。提供 blastp 和 blastdbcmd 两个程序及所需运行文件，另含 [pdbaa](https://ftp.ncbi.nlm.nih.gov/blast/db/) 2026-12-08 快照和分类数据。安装后可查 db/pdbaa.pjs 与 runtime/ncbi 的原始说明。
- **Python 3.12、NumPy、Qt、PyQt5、FFTW 和依赖库**。具体构建号、许可标识、上游地址和包校验值见 [平台清单](docs/packages.json)。Ubuntu 的补充图形库附有 CX-runtime/usr/share/doc 下的各包版权说明。

## 源码与许可

本机运行时由官方 wheel、conda-forge 包、MSYS2 包及上游发行文件选取运行所需内容组装。保留的许可证、构建配方和补丁位于 runtime/notices、runtime/gmx/share/licenses 和各组件目录。适用的 GPL、LGPL、MIT 等条款分别随对应组件提供。私有目录内的动态库可由使用者按各自许可替换。安装器不向系统全局注册 Python 环境。相关工具通过独立进程或其公开 Python 接口调用。

内测文件夹另提供 BioDesk 源码与第三方源码归档，供审阅、重构建和履行第三方许可义务。分发负责人应为收到程序的同一批使用者保留相应源码及获取途径。无需下载源码即可安装。UCSF ChimeraX 的适用条款独立于这些组件。

## 只提供检测入口的程序

以下组件需使用者持有自己的合法安装。请从各自的发布单位获取，确保相应的可执行文件可被当前用户发现。可在配置后通过「软件中心 → 刷新检测」检查。

- [VMD](https://www.ks.uiuc.edu/Research/vmd/) 可以通过 BIODESK_VMD 指定，实际支持范围见应用说明。
- [NAMD](https://www.ks.uiuc.edu/Research/namd/) 检测 namd3 或 namd2。
- [CHARMM](https://academiccharmm.org/news/free-charmm) 检测 charmm。

VS Code、浏览器、操作系统、模型推理服务以及注册或激活信息由目标设备提供。
