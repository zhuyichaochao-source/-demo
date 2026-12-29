"""Model-assisted ordering of locally available BioDesk commands, never execution."""
import json
import threading

# Only these predefined descriptions can be sent to a model for suggestions.
COMMANDS = {
    'openCx':'打开 ChimeraX', 'showCx':'定位 ChimeraX', 'cxScene':'读取 ChimeraX 结构和选区',
    'cxTransfer':'发送网页选区到 ChimeraX', 'cxSurface':'切换 ChimeraX 分子表面', 'cxImage':'渲染 ChimeraX 图片',
    'openMol':'打开 PyMOL', 'openVmd':'打开 VMD', 'showMol':'显示已连接的 PyMOL', 'showVmd':'显示已连接的 VMD',
    'scene':'读取结构和选区信息', 'shared':'查看项目共享摘要', 'otherSelection':'查看 PyMOL 选区',
    'dye':'将选中原子染成蓝色', 'focus':'聚焦选区', 'clear':'清除选择', 'measure':'测量选中的两个原子间距',
    'geometryDesk':'打开坐标与轨迹', 'coordinates':'读取选区坐标和几何中心', 'undoGeometry':'撤销上次坐标变换',
    'geomAngle':'测量三点夹角', 'geomTorsion':'测量二面角', 'geomSeries':'计算选区逐帧距离', 'geomRmsd':'计算轨迹叠合 RMSD', 'geomRmsf':'计算逐原子 RMSF',
    'localSticks':'选区显示为球棍', 'localSpheres':'选区显示为球体', 'localLines':'选区显示为线框',
    'localReset':'恢复选区默认样式', 'saveSelection':'保存当前选区', 'history':'查看会话历史记录',
    'operations':'查看近期操作','followColor':'聚焦刚才染色的原子','followHide':'显示刚才隐藏的原子',
    'followMol':'聚焦最近在 PyMOL 选中的原子','followVmd':'聚焦最近在 VMD 点选的原子','readPlayer':'查看当前独立回放帧',
    'undo':'撤销上次染色', 'colors':'恢复默认配色', 'wholeColor':'将整个结构染成紫色',
    'play':'播放轨迹', 'pause':'暂停轨迹', 'current':'读取当前帧', 'next':'查看下一帧', 'previous':'查看上一帧',
    'jump':'定位到指定帧', 'peak':'查看曲线峰值', 'point':'解读已选曲线点', 'plot':'显示曲线',
    'table':'查看已导入表格的统计', 'temperature':'查看日志温度峰值', 'reports':'查看最近的比对表',
    'blast':'查看示例结构的本地序列比对', 'render':'渲染结构图', 'convert':'转换当前结构格式',
    'topology':'查看拓扑', 'sticks':'切换球棍模型', 'cartoon':'切换丝带', 'lines':'切换线框',
    'readNam':'用 NAMD 读取原子和残基数', 'readCharm':'用 CHARMM 读取残基数',
    'examples':'查看软件联用示例', 'syncSettings':'打开视图同步设置面板',
    'show':'恢复显示全部', 'rotate':'开始旋转', 'stop':'停止旋转', 'reset':'重置视角',
    'zoom':'放大', 'unzoom':'缩小', 'colorChain':'区分双链配色', 'demoDistance':'测量示例双链距离',
}
ACTIVITIES = set(COMMANDS) | {'load','select','deselect','hide','style','file','curve','paint','frame',
                             'workspace','trajectory','comparison','inspect','pick','attach','result','view'}
WORKSPACES = {'PyMOL','VMD','ChimeraX','Open Babel','GROMACS','OpenMM','NAMD','CHARMM','BLAST+'}
slots=threading.BoundedSemaphore(3)


def clean_state(raw):
    if not isinstance(raw,dict):raise ValueError('工作区状态无效。')
    state={}
    for key,valid in (('workspace',WORKSPACES),('surface',{'web','pymol','vmd','chimerax'}),
                      ('mode',{'丝带','球棍','空间填充','线框','表面','分子表面','其他'})):
        if isinstance(raw.get(key),str) and raw[key] in valid:state[key]=raw[key]
    for key in ('selected','frames','frame','attachments','painted','hidden'):
        value=raw.get(key)
        if type(value) is int and 0<=value<=1_000_000:state[key]=value
    for key in ('playing','curve','mapped','point','pymol','vmd','chimerax','rotating','report','pdb'):
        if type(raw.get(key)) is bool:state[key]=raw[key]
    history=raw.get('recent',[])
    if isinstance(history,list):
        state['recent']=[s for s in history[-5:] if isinstance(s,str) and s in ACTIVITIES]
    return state


def parse_rank(content,choices):
    if not isinstance(content,str) or len(content)>2000:raise ValueError()
    text=content.strip()
    if text.startswith("```") and text.endswith("```"):
        text=text[3:-3].strip()
        if text[:4].lower()=='json':
            text=text[4:].strip()
    result=json.loads(text)
    if isinstance(result,dict):result=result.get('rank')
    if not isinstance(result,list):raise ValueError()
    rank=list(dict.fromkeys(x for x in result if isinstance(x,str) and x in choices))[:4]
    if not rank:raise ValueError()
    return rank


def suggest(data,complete,resolve=None):
    try:
        if not isinstance(data,dict):raise ValueError()
        if data.get('provider')=='rules':
            return {'rank':[], 'notice':'本地规则下使用即时推荐。'}
        options=data.get('choices')
        if not isinstance(options,list) or len(options)>50:raise ValueError()
        choices={key:COMMANDS[key] for key in options if isinstance(key,str) and key in COMMANDS}
        if not choices:return {'rank':[], 'notice':'当前没有可供模型排序的指令。'}
        state=clean_state(data.get('state'))
        if resolve:
            resolve(data,data.get('project'))
        if data.get('provider') not in ('local','cloud'):
            return {'rank':[], 'notice':'当前使用即时推荐。请先选择云端或本地模型。'}
        messages=[
            {'role':'system','content':(
                '你是 BioDesk 的指令推荐器。根据当前状态和最近操作，挑选最有用的 3 条后续操作，按相关性排序。'
                'recent 从旧到新。避免重复刚完成的动作。优先考虑选区、正在播放的轨迹、用户刚选择的曲线点。'
                '只从 choices 给出的键中选择。只输出 JSON 对象 {"rank":["键1","键2","键3"]}，不要执行操作。')},
            {'role':'user','content':json.dumps({'state':state,'choices':choices},ensure_ascii=False)}]
        if not slots.acquire(blocking=False):return {'rank':[], 'notice':'模型正忙，已保留即时推荐。'}
        try:
            result=complete(data,messages)
        finally:
            slots.release()
        rank=parse_rank(result['choices'][0]['message']['content'],choices)
        return {'rank':rank,'model':str(result.get('model') or data.get('model',''))[:180]}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError):
        return {'rank':[], 'notice':'模型未返回可用的指令，已保留即时推荐。'}
    except Exception:
        return {'rank':[], 'notice':'暂时无法连接模型，已保留即时推荐。'}
