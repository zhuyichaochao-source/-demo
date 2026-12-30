// Local display strings only. Never translate command IDs, input values, model
// data or transcripts. The webview and the standalone page share this bundle.
import panels from './i18n_panels'
import features from './i18n_features'
import molstar from './i18n_molstar'

const labels={
  ...features,...panels,
  '默认':'Default','已切换显示方式。':'Representation updated.','未能应用默认显示方式。':'Could not apply the default representation.','已更新动画。':'Animation updated.','已更新配色。':'Color updated.',
  '切换结构样式':'Change representation','结构动画':'Structure animation','结构配色':'Structure color',
  '全局光照':'Scene lighting','插画':'Illustrative','标准':'Standard','扁平':'Flat','管状':'Tube','变径管':'Putty','骨架':'Backbone',
  '动态效果':'Dynamics','不确定性':'Uncertainty','自转':'Spin','停转':'Stop spin','停止自转':'Stop spin',
  '根据 B 因子或 RMSF 设置振幅。':'Vary amplitude by B-factor or RMSF.','停止目标的振动和自转。':'Stop vibration and spin for the target.',
  '配色':'Color','按结构':'By structure','按链':'By chain',
  '当前配色':'Current color','多种配色':'Mixed colors','蓝色':'Blue','橙色':'Orange','红色':'Red','紫色':'Purple',
  '请先选择顶部打开的文件对应的结构。':'Select the structure opened from the top bar.',
  '无化学键的结构在球棍模式下只显示原子。':'Ball and stick shows atoms only for structures without bonds.',
  '所选结构中有不含聚合物的对象，请选择球棍或空间填充。':'One target has no polymer. Choose ball and stick or spacefill.',
  '不支持的结构配色。':'Unsupported structure color.','请先选择普通分子表示再配色。':'Choose a molecular representation before changing its color.',
  '不支持的结构样式。':'Unsupported representation.','显示参数无效。':'Invalid display parameters.',
  '当前结构没有可用于动画的表示。':'This structure has no representation to animate.',
  '所选结构没有可区分的 B 因子或 RMSF，无法按不确定性振动。':'Uncertainty animation requires varying B-factors or RMSF values.',
  '程序动画已在渲染设置中关闭。':'Procedural animation is disabled in the renderer.',
  '未能核实目标结构的动画状态。':'Could not verify the animation on the target structure.',
  '添加文件':'Add files','添加后自动并排':'Place side by side on import',
  '全部并排':'Side by side','全部回原位':'Reset all positions','全部结构':'All structures',
  '结构名称':'Structure name','重命名结构':'Rename structure','恢复默认名称':'Use default name',
  '请输入 1 至 48 个可见字符。':'Use 1 to 48 visible characters.',
  '这是系统保留名称，请换一个名称。':'This name is reserved. Choose another name.',
  '已有同名结构，请换一个名称。':'A structure already has this name. Choose another name.',
  '作用范围':'Apply to','原位':'Reset position','移动步长':'Move by',
  '位置偏移':'Offset','拖动目标':'Drag target','整体移动，保持相对位置。':'Move together, preserving relative positions.',
  '仅改变显示位置，原文件坐标不变。':'Only the view changes. File coordinates stay intact.',
  '在画布上拖出箭头，松开移动目标。按 Esc 退出。':'Drag in the viewport and release to move the target. Esc exits.',
  '请等待上一次移动结束。':'Wait for the current move to finish.',
  '结构已变化，请重新操作。':'The structures changed. Try again.',
  '已添加并分开显示。':'Added and placed side by side.','已添加结构。':'Structure added.',
  '已移动目标。':'Target moved.','已恢复原位。':'Position reset.','已重新并排。':'Placed side by side.',
  '已显示目标。':'Target shown.','已隐藏目标。':'Target hidden.','已聚焦目标。':'Focused on target.',
  '正在添加结构…':'Adding structure…','没有支持的结构文件。':'No supported structure files.',
  '移动显示位置':'Move structure','调整结构显示':'Adjust structures',
  '局部显示仅支持选中原子的球棍表示。':'Local style is available for ball and stick on selected atoms only.',
  '所选原子被隐藏，请先在 ChimeraX 中检查模型的可见性。':'Selected atoms are hidden. Check model visibility in ChimeraX.',
  'ChimeraX 选区为空。请先选择原子。':'No ChimeraX selection. Select atoms first.',
  '选区球棍':'Ball and stick for selection','仅选区显示球棍':'Ball and stick for selection only',
  '未能核实选区的球棍显示。':'Could not verify the selected ball-and-stick representation.',
  '请先在 ChimeraX 中选择原子。':'Select atoms in ChimeraX first.',
  '已切换文件，请重新选择目标。':'The source file changed. Select the target again.',
  '目标结构已移除或尚未载入。':'The target was removed or has not loaded yet.',
  '请先显示要聚焦的结构。':'Show the structure before focusing it.',
  '请载入至少两个结构后选择全部分开。':'Load at least two structures to place them side by side.',
  '移动需要三个有限数值，单轴位移最多 10000 Å。其他操作不接受位移参数。':'Use three finite values, up to 10,000 Å per axis, for a move only.',
  '导出 PNG':'Export PNG',
  '请先关闭当前对话框。':'Close the current dialog first.',
  '单表分析':'Single table',
  '跨表查询':'Join tables',
  '数据表':'Table',
  '分析列':'Column',
  '来源行':'Source line',
  '记录数':'Rows',
  '最小值':'Minimum',
  '最大值':'Maximum',
  '原始数据':'Source data',
  '导出数据 CSV':'Export data CSV',
  '导出结果 CSV':'Export results CSV',
  '导出全部匹配结果，含未匹配的左表行':'Export all results, including unmatched left rows',
  '添加一张带列名的数值表即可预览数据、查看统计和导出 CSV。':'Add a numeric table with headers to preview data, inspect statistics and export CSV.',
  '支持 CSV、XVG、NAMD 和 CHARMM 日志。':'Supports CSV, XVG, NAMD and CHARMM logs.',
  '添加第二张表后，可按步号、时间或帧号精确匹配。':'Add a second table to match exact steps, times or frame numbers.',
  '文件尚未添加，请等当前操作结束后重试。':'Table not added. Try again after the current operation.',
  '数据导出失败，请重试。':'Export failed. Try again.',
  '左右表需选择不同文件。':'Select different files on the left and right.',
  '关联键有重复值，请先按段拆分或换用唯一列。':'Duplicate join keys. Split the table or choose a unique column.',
  '两表关联列的含义或单位不匹配。仅对明确标注的 fs、ps、ns 换算。':'Key names or units do not match. Only explicit fs, ps and ns values are converted.',
  '按步号、时间或帧号精确对齐，未匹配的行保留在左表。':'Match exact steps, times or frames. Unmatched left rows are retained.',
  '视角与测量':'View and measure',
  '复位':'Reset',
  '旋转':'Spin',
  '添加':'Add',
  '未能打开面板。':'Could not open the panel.',
  '无效的查询起始行。':'Invalid starting row.',
  '跨表翻页':'Next join page',
  '未能打开数据分析。':'Unable to open data analysis.',

  '仅将下方手动输入的序列发送至 api.esmatlas.com。请勿提交保密序列。':'Only the sequence entered below goes to api.esmatlas.com. Do not submit confidential sequences.',
  '氨基酸单字母序列':'Single-letter amino acid sequence','发送并预测':'Send and predict',
  '请输入 1 至 400 个标准氨基酸字母。':'Enter 1 to 400 standard amino acid letters.',
  '正在等待 ESMFold…':'Waiting for ESMFold…',
  '已将 ESMFold 结果添加为新结构。':'Added the ESMFold result as a new structure.',
  'ESMFold 未返回有效结构，请检查外部服务或手动导入 PDB。':'ESMFold did not return a valid structure. Check the external service or import a PDB file.',

  '按 PDB 或 UniProt 编号添加结构':'Add a structure by PDB or UniProt ID',
  '添加结构':'Add structure','已添加结构':'Structures added','添加文件夹':'Add folder',
  '仅作用于 BioDesk 主结构':'Applies to the BioDesk primary structure only',
  '将文件夹内的结构添加至当前场景':'Add structures from a folder to this scene',
  '从 PDB 或 AlphaFold DB 加载结构':'Load a structure from PDB or AlphaFold DB',
  '请输入有效的 PDB 或 UniProt 编号。':'Enter a valid PDB or UniProt ID.',
  '请分批打开，每批最多 80 个文件、100 MiB。':'Open up to 80 files and 100 MiB at a time.',
  '文件夹内没有支持的结构文件。':'No supported structure files in this folder.',
  '未载入结构，请检查文件、编号或网络。':'Could not load a structure. Check the files, ID or connection.',
  '工具':'Tools','保存':'Save','源文件':'Source','打开结构文件':'Open structure file',
  'ChimeraX 表面':'ChimeraX surface','静电势着色':'Electrostatics',
  '用本机 ChimeraX 计算当前文件的分子表面':'Compute the source file surface with local ChimeraX',
  '用本机 ChimeraX 计算库仑静电势，红负蓝正':'Compute Coulombic potential with local ChimeraX. Red is negative and blue is positive.',
  '正在计算静电势…':'Calculating electrostatics…','正在生成 ChimeraX 表面…':'Computing the ChimeraX surface…',
  '当前结构无法转换为 ChimeraX 表面。':'This structure cannot be converted to a ChimeraX surface.',
  '结构超出本机表面计算限制，请载入更小的结构。':'This structure exceeds the local surface limit. Load a smaller structure.',
  '未找到本机 ChimeraX 或所需依赖。':'Local ChimeraX or its dependencies are missing.',
  'ChimeraX 正在计算，请稍后重试。':'ChimeraX is busy. Try again shortly.',
  '本机 ChimeraX 表面计算超时。':'The local ChimeraX calculation timed out.',
  '表面与原子无法可靠对应。':'Surface vertices could not be mapped to atoms.',
  '无法为此结构可靠分配电荷，未显示静电势。':'Charge assignment failed. No electrostatic potential is shown.',
  '未能生成 ChimeraX 表面，请检查结构。':'Could not generate the ChimeraX surface. Check the structure.',
  '当前文件没有可见的表示，请先显示或恢复该结构。':'Show or restore the structure first.',
  '未能打开体数据与分割面板。':'Unable to open the volume and segmentation panel.',
  'ChimeraX 未返回有效的表面网格。':'ChimeraX did not return a valid mesh.',
  '打开或定位桌面软件':'Open or focus a desktop app','桌面软件':'Desktop apps',
  '打开 PyMOL 和 VMD':'Open PyMOL and VMD','软件中心、模拟与回放':'Apps, simulation and playback',
  '查看面板':'View panel','显示窗口':'Show window','1CRN 软件联用示例':'1CRN app examples',
  '保存与快照':'Save & snapshots','场景快照':'Scene snapshots','保存格式':'File format',
  'Mol* 会话 · .molx':'Mol* session · .molx','Mol* 会话 · .molj':'Mol* session · .molj','当前场景 · .mvsx':'Current scene · .mvsx',
  '保存文件':'Save file','仅保存当前结构的一帧。':'Saves one frame of the current structure.',
  '保存当前画面和下方所有快照。每个快照记录一帧。':'Saves the current view and all snapshots below. Each snapshot stores one frame.',
  '快照名称':'Snapshot name','快照名称（可选）':'Snapshot name (optional)','＋ 添加':'＋ Add',
  '添加快照后，点缩略图恢复结构、选区、标注和视角。':'Add a snapshot, then click its thumbnail to restore the structure, selection, labels and camera.',
  '快照已添加。关闭页面前请保存文件。':'Snapshot added. Save the file before closing this tab.',
  '管理快照':'Manage snapshot','恢复快照':'Restore snapshot','更新':'Update','用当前画面替换此快照':'Replace with the current view',
  '快照已更新。':'Snapshot updated.','已恢复快照。':'Snapshot restored.','已移除快照。':'Snapshot removed.',
  '上移快照':'Move snapshot up','下移快照':'Move snapshot down','保存到本机 (⌘/Ctrl S)':'Save to this device (⌘/Ctrl S)',
  '打开 BioDesk 保存的会话或场景':'Open a session or scene saved by BioDesk','已请求下载文件。':'Download requested.',
  '已恢复场景。':'Scene restored.','已恢复结构，部分自定义显示参数未载入。':'Structure restored. Some custom display settings could not be loaded.',
  '部分快照包含不支持的图层，请先逐一恢复并更新这些快照。':'Some snapshots have unsupported layers. Restore and update those snapshots before saving.',
  '请打开由 BioDesk 导出的会话文件。':'Open a session exported by BioDesk.',
  'BioDesk 场景数据无效。':'Invalid BioDesk scene data.','场景文件过大。':'The scene is too large.',
  '场景超过 64 MiB。':'Scene exceeds 64 MiB.','文件超过 64 MiB 或内容为空。':'File is empty or exceeds 64 MiB.',
  '验证引擎':'Check engine','请先在 ChimeraX 中选择原子':'Select atoms in ChimeraX first','运行模拟':'Run simulation',
  '请先等待本轮 Agent 完成。':'Wait for the current Agent task to finish.','请先导出或恢复已变换的坐标。':'Export or reset the edited coordinates first.',
  '计算逐原子波动':'Calculate per-atom fluctuations',
  '聚焦到选区':'Focus on selection','请先选中原子或残基':'Select atoms or residues first',
  '清除选区、标注和测量':'Clear selection, labels and measurements','打开选区菜单':'Open selection menu',
  '取消测距':'Cancel measurement','测量所选两个原子的距离':'Measure the distance between the two selected atoms',
  '依次点选两个原子测距':'Pick two atoms to measure distance','恢复选区原色':'Reset selection colors','恢复全部原色':'Reset all colors',
  '用于显示当前选区':'Current selection','输入指令':'Enter a command','清空对话与操作记录':'Clear conversation and activity',
  '切换语言':'Change language','清除局部样式':'Clear local styles','确认清空状态树':'Confirm clearing the tree',
  '取消清空':'Cancel','确认清空':'Clear tree','删除所有节点？':'Delete all nodes?',
  '正在生成 PNG…':'Creating PNG…','保存失败':'Save failed','选择文件':'Choose file',
  '要保留当前分子表面和插画效果，请使用「导出当前视角 PNG」。':'Use Export current view as PNG to keep this surface or illustration.',
  '当前为手动操作。发送自然语言指令前，请先连接本地模型或云端 API。':'Manual mode is active. Connect a local model or a cloud API for natural-language commands.',
  '已重置视角，保留选区和配色。':'View reset. Selections and colors kept.',
  '已恢复默认配色':'Default colors restored','已放大':'Zoomed in','已缩小':'Zoomed out','已调整缩放':'Zoom updated',
  '操作菜单':'Actions','已配置':'Configured','操作记录':'Activity','当前模型':'Current model','已启用':'Enabled',
  '选定原子':'Visible subset','本地文件':'Local file','应用操作':'Apply Action','按住 Shift 多选':'Shift-click to select more',
  '状态树':'State Tree','收起侧栏':'Close sidebar','示例与帮助':'Examples & help','模型与接口':'Models & API',
  '打开文件':'Open file','清空状态树':'Clear State Tree','恢复当前结构':'Restore structure',
  '清空当前状态树及其显示设置？原始文件和选区会保留。':'Clear the State Tree and its display settings? Your file and selections will be kept.',
  '用当前坐标重建状态树，恢复已删除的节点':'Rebuild the tree from the current coordinates to restore deleted nodes',
  '显示全部':'Show all','链与选区':'Chains & selections','视角书签':'View bookmarks','当前项目':'Current project',
  '＋ 保存当前视角':'+ Save current view','改名':'Rename','删除':'Delete','视角名称':'View name',
  '保存在当前页面，仅恢复相机位置、方向和缩放':'Saved for this page only. Restores the camera position, orientation and zoom.',
  '无法保存视角，请等待结构显示后重试。':'Wait for the structure to load, then try saving the view again.',
  '三维视图':'3D view','选择与染色':'Selecting & coloring','序列':'Sequence','序列链':'Sequence chain','所有链':'All chains',
  '双链示例 · A / B':'Two chains · A / B','双链甘氨酸示例':'Two-chain example','合成测试结构 · two_chains.pdb':'Demo · two_chains.pdb',
  '植物蛋白':'Plant protein','本地 PDB 文件':'Local PDB file','二级结构':'Secondary','区段':'Segments','残基':'Residue',
  '螺旋':'Helix','折叠':'Sheet','线圈':'Coil','其他':'Other','折叠或展开序列':'Toggle sequence',
  '点击选择整段，右键拖动选择范围，Shift 多选，滚轮缩放':'Click a segment to select it. Right-drag for a range, Shift for multiple selections, scroll to zoom.',
  '切换残基列表和可缩放序列':'Toggle residue list and zoomable sequence',
  '左键拖动旋转，滚轮缩放。按住 Ctrl 拖动平移，双击选区聚焦。':'Drag to rotate, scroll to zoom, Ctrl-drag to pan, or double-click a selection to focus.',
  '点击名称编辑参数，展开「应用操作」添加表示。眼睛控制整个分支，删除只影响当前场景。':'Click a name to edit parameters or expand Apply Action to add a representation. The eye toggles a branch. Deletion only affects this scene.',
  '第一行切换结构表示，第二行调整光照与描边。选择双链示例，先点「空间填充」，再点「插画描边」，可查看带黑色轮廓的双色结构。':'Choose a representation in the first row and adjust lighting and outlines in the second. Open the two-chain example, then click Spacefill and Illustrative for a two-tone view with black outlines.',
  '点序列或结构选择残基，按住 Shift 可多选。右键打开操作菜单。':'Click the sequence or structure to select residues. Shift-click to add more. Right-click for actions.',
  '在底部选择模型并输入指令，点对话图标展开执行记录。Ctrl K 打开指令示例。':'Select a model and enter a command below. Open chat for the activity log or press Ctrl K for examples.',
  '重置视角':'Reset view','放大':'Zoom in','缩小':'Zoom out','自动旋转':'Spin','停止旋转':'Stop spinning',
  '只显示结构':'Full screen','恢复面板':'Restore panels','导出当前视角 PNG':'Export current view as PNG',
  '结构工具':'Structure tools','收起结构工具':'Hide structure tools','结构':'Structure','测量':'Measurements',
  '描边粗细':'Outline width',
  '本轮中途更换了云端配置，请重新发送指令。':'Cloud settings changed during this turn. Resend your request.',
  '工具回执与本次调用不匹配。':'The tool result does not match this call.',
  '模型输出不完整，未执行本次工具调用。':'Incomplete model output. This tool was not run.',
  '模型未完成响应，未执行本次工具调用。':'The model did not finish. This tool was not run.',
  '模型未返回完整的工具调用。':'The model returned an incomplete tool call.',
  '快速样式':'Quick Styles','丝带':'Ribbon','球棍':'Ball & stick','空间填充':'Spacefill','线框':'Wireframe','表面':'Surface','分子表面':'Molecular surface',
  '标准光照':'Standard','插画描边':'Illustrative',
  '添加黑色轮廓、平光和接触阴影。ChimeraX 表面或静电势会切回普通表面。':'Add outlines, flat shading and contact shadows. ChimeraX surfaces and electrostatics switch to a molecular surface.',
  '仅移除局部显示方式，保留已染颜色和选区':'Remove local styles and keep colors and selections',
  '丝带显示需要至少 4 个 Cα 原子，当前结构可用球棍或空间填充。':'Ribbon requires at least four Cα atoms. Try ball-and-stick or spacefill.',
  '丝带配色':'Ribbon color','翡翠绿':'Jade','彩虹色':'Rainbow','自定义颜色':'Custom color','组件':'Components',
  '隐藏全部':'Hide all','显示隐藏的原子':'Show hidden atoms','组件操作':'Component actions','当前选区':'Current selection','全部原子':'All atoms',
  '自定义':'Custom','已隐藏':'Hidden','软件联动':'Integrations','导出图片':'Export image','数据与附件':'Data & attachments',
  '展开对话与回执':'Show chat and results','收起对话与回执':'Hide chat and results','选择模型与设置接口':'Choose a model or configure an API',
  '添加工作流数据':'Attach workflow data','输入操作指令…':'Enter a command…','发送指令':'Send','指令示例 (Ctrl K)':'Command examples (Ctrl K)',
  '查看执行步骤':'View steps','手动操作':'Manual','手动':'Manual','历史':'History','Mol* 渲染':'Mol*',
  '↑ 上传文件':'↑ Upload file','读取中…':'Loading…','点击或拖放结构、模拟输入、轨迹、结果包或数据表':'Click or drop a structure, simulation input, trajectory, results or data table',
  '数据分析':'Analyze data','保存场景':'Save scene','打开场景':'Open scene','导出包含当前帧的 MolViewSpec 文件':'Save the current frame as a MolViewSpec package',
  '恢复 BioDesk 2.1.0 导出的 .mvsx 场景':'Open a BioDesk 2.1.0 .mvsx scene','显示球棍':'Ball & stick','显示球体':'Spheres','显示线框':'Wireframe',
  '恢复默认显示':'Reset local style','选中':'Select','聚焦':'Focus','隐藏':'Hide','取消隐藏':'Show','标注':'Label','着色…':'Color…','局部着色':'Color selection',
  '删除此选区名称':'Remove selection name','保存选区…':'Save selection…','选区名称':'Selection name','输入选区名称':'Enter a selection name',
  '点击第一个原子':'Click the first atom','再点一个原子':'Click another atom','清除':'Clear','选区':'Selection',
  '想怎么看这个结构？':'How would you like to view this structure?','试试这些指令':'Try these commands',
  '选择「原子」后点击结构，按住 Shift 可多选。点左下角色块染色，双击聚焦。':'Choose Atom and click the structure. Shift-click to select more, use the swatches to color, or double-click to focus.',
  '切换到球棍模型':'Switch to ball-and-stick','把结构染成紫色':'Color the structure purple','开始自动旋转':'Start spinning',
  '载入双链示例并测量首个 Cα 距离':'Load the two-chain example and measure the first Cα distance',
  '网页 · 当前视角':'Browser · current view','PyMOL · 独立视角':'PyMOL · separate view','渲染中…':'Rendering…','渲染 PNG':'Render PNG',
  '云端发送输入的指令 · 请使用 HTTPS 接口':'Commands are sent to the cloud. Use an HTTPS endpoint.',
  '本地模型 · 指令将发往配置的模型接口':'Local model · sends commands to the configured endpoint',
  '请使用系统对应的启动脚本启用模型':'Use the launcher for your operating system to enable models',
  '手动操作 · 发送指令前请选择模型':'Choose a model before sending commands.',
  '手动指定模型 · 不自动切换':'Manual model selection · no automatic switching','正在读取接口列表…':'Loading available models…',
  '按版本号选择 Astra · 不代表性能排名':'Astra is selected by version number, independent of performance.',
  '共享项目':'Shared project','项目已互通':'Project synced','项目已连接':'Connected','待重连':'Reconnecting','连接项目…':'Connecting…',
  '版本冲突':'Version conflict','保留本端并同步':'Keep this version and sync','载入服务中的版本':'Load server version',
  '另一端也有更改，请选择要保留的版本':'Both clients have changes. Choose which version to keep.',
  '当前浏览器和 VS Code 共用一个项目。点击查看连接状态。':'This project is shared with VS Code. Click for connection details.',
  '此窗口与另一端同时修改了项目。请选择保留此窗口的内容，或载入服务中的版本。当前草稿不会发送。':'Both clients edited this project. Keep this version or load the server version. Unsent drafts stay private.',
  '文件视图':'File view','● 本机已接入':'● Connected','可调用本机程序':'Local tools available','本机未检测到引擎':'No local engine detected',
  '原生窗口与 AI 可用':'Desktop and AI available','离屏渲染可用':'Offscreen rendering available','未检测到 ChimeraX':'ChimeraX unavailable',
  '桌面可用':'Desktop available','未检测到桌面程序':'Desktop unavailable','对比转换前后':'Compare conversion',
  '▶ 播放':'▶ Play','Ⅱ 暂停':'Ⅱ Pause','轨迹帧':'Trajectory frame','连接 VMD':'Connect VMD','轨迹回放':'Trajectory playback',
  '导出 SDF':'Export SDF','导出 GRO':'Export GRO','读取拓扑':'Read topology','读取 PDB':'Read PDB','读取残基':'Read residues','检查 pdbaa':'Check pdbaa',
  '查询':'Query','命中':'Hit','一致率':'Identity','查询区间':'Query range','E 值':'E-value','得分':'Score'
}
const colors={'蓝':'blue','紫':'purple','绿':'green','粉':'pink','红':'red','黄':'yellow','橙':'orange','青':'cyan','白':'white'}
for(const [key,value] of Object.entries(colors)){
  labels['染成'+key+'色']='Color '+value
  labels['●　'+key+'色']='● '+value
}
const noun=(n,word)=>n+' '+word+(+n===1?'':'s')
const lookup=(dict,key)=>Object.hasOwn(dict,key)?dict[key]:key
function english(text){
  if(Object.hasOwn(labels,text))return labels[text]
  if(!/[\u3400-\u9fff]/.test(text))return text
  return text
    .replace(/^已将选中的 (\d+) 个原子显示为球棍，整体样式仍为 (.+)。$/,(_,n,style)=>'Ball and stick applied to '+n+' selected atoms. Global style remains '+lookup(labels,style)+'.')
    .replace(/^(\d+) 个结构$/,'$1 structures')
    .replace(/^当前连接 (\d+) 个界面。已同步的内容包括.+$/,(_,n)=>noun(n,'client')+' connected. Structures, views, selections, attachments, chat and tasks are shared. Export important results before closing. Temporary data expires after 30 minutes of inactivity.')
    .replace(/^(选中|已选|已染色|清除局部样式|保存选区|选区)\s*(·\s*)?(\d+) 个原子$/,(_,verb,separator,n)=>({
      '选中':'Selected','已选':'Selected','已染色':'Colored','清除局部样式':'Clear local styles','保存选区':'Save selection','选区':'Selection'
    })[verb]+' · '+noun(n,'atom'))
    .replace(/^(\d+) \/ 4 个窗口已连接$/,'$1 / 4 windows connected')
    .replace(/^(\d+) 个(模型|候选|附件)/,(_,n,k)=>noun(n,{'模型':'model','候选':'candidate','附件':'attachment'}[k]))
    .replace(/(\d+) 条链/g,(_,n)=>noun(n,'chain'))
    .replace(/(\d+) 个残基/g,(_,n)=>noun(n,'residue'))
    .replace(/(\d+) 个原子/g,(_,n)=>noun(n,'atom'))
    .replace(/ 等 (\d+) 原子$/,(_,n)=>' · '+noun(n,'atom'))
    .replace(/^链 (.+)$/,'Chain $1')
    .replace(/^第 ([\d,]+) 步$/,'Step $1')
    .replace(/^第 ([\d,]+) 帧$/,'Frame $1')
    .replace(/^第 (\d+) \/ (\d+) 帧$/,'Frame $1 / $2')
    .replace(/^(\d+) 帧(?= · |$)/,(_,n)=>noun(n,'frame'))
    .replace(/ · (\d+) 帧(?= · |$)/,(_,n)=>' · '+noun(n,'frame'))
    .replace(/^旋转演示 · 第 (\d+) \/ 24 帧$/,'Rotation demo · Frame $1 / 24')
    .replace(/^示例 · (.+)$/,'Example · $1')
    .replace(/^正在连接 (.+)…$/,'Connecting to $1…')
    .replace(/^正在检查 (.+)…$/,'Checking $1…')
    .replace(/^完成 (\d+) \/ (\d+) 项 · 详情见「任务与结果」$/,'Completed $1 / $2 · See Jobs & results')
    .replace(/^平均 ([\d.,-]+) K$/,'Average $1 K')
    .replace(/^历史 (\d+)$/,'History $1')
    .replace(/^引用操作 #(\d+)$/,'Reference action #$1')
    .replace(/^跳到第 (\d+) 帧$/,'Go to frame $1')
    .replace(/^保存选区为 (.+)$/,'Save selection as $1')
    .replace(/^模型接口返回 HTTP (\d+)/,'Model API returned HTTP $1')
    .replace(/^快照 (\d+)$/,'Snapshot $1')
    .replace(/^(打开|显示|查看) (PyMOL|ChimeraX|VMD)$/,(_,action,app)=>({打开:'Open',显示:'Show',查看:'View'})[action]+' '+app)
    .replace(/^视角 (\d+)$/,'View $1')
    .replace(/^(恢复视角|改名|删除) · /,(_,verb)=>({'恢复视角':'Restore','改名':'Rename','删除':'Delete'})[verb]+' · ')
    .replace(/^已切换到(.+)$/,(_,style)=>'View changed to '+lookup(labels,style).toLowerCase())
    .replace(/^端到端时延 (.+)$/,'Elapsed $1').replace(/(\d) 毫秒$/,'$1 ms').replace(/(\d) 秒$/,'$1 s')
    .replace(/(^| · |　)([^·　]+?)(?= · |　|$)/g,(_,prefix,label)=>prefix+lookup(labels,label))
}
function treeChinese(text){
  if(/^Wiggle [(][0-9]+ Layers?[)]$/.test(text))return '振动（'+text.split(' ')[1].slice(1)+' 层）'
  if(/^Assembly [0-9]+ [0-9]+ elements$/.test(text)){
    const [,assembly,count]=text.split(' ')
    return '组装体 '+assembly+' · '+count+' 个元素'
  }
  if(/^\d+ structures$/.test(text))return text.split(' ')[0]+' 个结构'
  if(Object.hasOwn(molstar,text))return molstar[text]
  return text.replace(/^(\d+) of (\d+)$/, '$1 / $2')
    .replace(/^(\d+) colors?$/,'$1 种颜色')
    .replace(/^(Model|All) (\d+) elements?$/,(_,key,n)=>lookup(molstar,key)+' '+n+' 个元素')
    .replace(/^(.+)\. Click for help\.$/,(_,name)=>lookup(molstar,name)+'，点击查看帮助')
    .replace(/^Model (\d+)$/,'模型 $1')
    .replace(/^(\d+) models?$/i,'$1 个模型').replace(/^(\d+) elements?$/i,'$1 个元素')
    .replace(/^(Update|Apply) (.+)$/,(_,op,target)=>(op==='Apply'?'应用':'更新')+lookup(molstar,target))
}

const attributes=['title','aria-label','placeholder','alt']
const storageKey='biodesk.language'
let language='zh'
try{if(localStorage.getItem(storageKey)==='en')language='en'}catch{}
const originals=new WeakMap()
const roots=[]
// Track source and rendered strings separately because React and BioDesk
// replace text nodes during ordinary updates. Translations are reversible.
function renderText(node,key,value,write,native){
  if(!value)return
  let fields=originals.get(node)
  const previous=fields?.[key]
  const source=previous?.shown===value?previous.source:value
  const text=source.trim()
  if(!text)return
  const translated=language==='en'?english(text):native?treeChinese(text):text
  const shown=text===translated?source:source.replace(text,()=>translated)
  if(value===shown)return
  if(!fields){fields={};originals.set(node,fields)}
  fields[key]={source,shown}
  write(shown)
}
const excluded='script,style,pre,code,svg,canvas,[translate=no],#sequence,#bd-sequence-track,#chips,.me,.reply,.trace,#pv-language'
function bind(root,native){
  function translate(node){
    if(node.nodeType===Node.TEXT_NODE){
      const el=node.parentElement
      if(!el||el.matches('option,textarea')||el.closest(excluded))return
      renderText(node,'text',node.data,s=>{node.data=s},native)
      return
    }
    if(node.nodeType!==Node.ELEMENT_NODE||node.closest(excluded))return
    // An option's text can double as its internal value. Only change its label.
    if(node.tagName==='OPTION'){
      if(!native&&node.parentElement?.id==='model'&&node.index>1)return
      const original=node.text
      const value=language==='en'?english(original):native?treeChinese(original):original
      if(original!==value)node.label=value
      else if(node.dataset.bioLabel)node.removeAttribute('label')
      if(original!==value)node.dataset.bioLabel='1'
      else delete node.dataset.bioLabel
    }
    if(native&&node.classList.contains('msp-tree-row')){
      const controls=node.querySelectorAll('button')
      for(const [i,key] of [[0,'Expand or collapse'],[controls.length-1,'Toggle visibility'],[2,'Delete']]){
        if(controls[i]&&!(key==='Delete'&&controls.length<4)){
          const str=language==='en'?key:{'Expand or collapse':'展开或折叠','Toggle visibility':'显示或隐藏','Delete':'删除'}[key]
          if(controls[i].getAttribute('aria-label')!==str)controls[i].setAttribute('aria-label',str)
        }
      }
    }
    for(const key of attributes){
      if(node.hasAttribute(key))renderText(node,key,node.getAttribute(key),s=>node.setAttribute(key,s),native)
    }
  }
  function subtree(node){
    if(node.nodeType===Node.TEXT_NODE){translate(node);return}
    if(node.nodeType===Node.ELEMENT_NODE&&node.closest(excluded))return
    translate(node)
    const walker=document.createTreeWalker(node,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT,{
      acceptNode:n=>n.nodeType===1&&n.matches(excluded)?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT
    })
    while(walker.nextNode())translate(walker.currentNode)
  }
  const observer=new MutationObserver(records=>{
    for(const r of records){
      if(r.type==='childList'){
        if(r.target.nodeName==='OPTION')translate(r.target)
        for(const added of r.addedNodes)if(added.isConnected)subtree(added)
      }else if(r.target.isConnected)translate(r.target)
    }
  })
  observer.observe(root,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:attributes})
  roots.push(()=>subtree(root))
}
export function mountLanguage(toggle,tree,viewer){
  bind(document.body,false)
  bind(tree,true)
  if(viewer)bind(viewer,true)
  const apply=()=>{
    const en=language==='en'
    document.documentElement.lang=en?'en':'zh-CN'
    document.title=en?'BioDesk 2.1.0 · Molecular Workbench':'BioDesk 2.1.0 · 分子工作台'
    toggle.textContent=en?'中文':'EN'
    toggle.title=en?'切换为中文':'Switch to English'
    toggle.setAttribute('aria-label',toggle.title)
    for(const redraw of roots)redraw()
  }
  apply()
  toggle.onclick=()=>{
    language=language==='zh'?'en':'zh'
    try{localStorage.setItem(storageKey,language)}catch{}
    apply()
  }
}
export const translateLabel=text=>language==='en'?english(text):text
