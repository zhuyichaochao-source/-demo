"""BioDesk's ChimeraX tool vocabulary and the native AI panel's authenticated turn."""
import json

import chimerax_bridge as bridge
import shared_project
from web_commands import PALETTE

CORE = {
    'cx_status': ('', '仅参数 []。读取真实 ChimeraX 场景、选区数量、当前帧和最近设置的显示方式。'),
    'cx_style': ('s', '设置整个 ChimeraX 结构的显示方式。仅一个参数，例如 ["球棍"]。可用丝带、球棍、空间填充、分子表面。'),
    'cx_show_as': ('ss', '仅将 ChimeraX 选区显示为球棍，保留选区、配色和其他原子的表示。仅参数 ["selected","球棍"]。'),
    'cx_pick': ('s', '按 PDB 原子序号替换 ChimeraX 选区。仅逗号分隔的十进制序号，如 "2,11"。'),
    'cx_clear': ('', '清空 ChimeraX 选区。'),
    'cx_color': ('ss', '给 ChimeraX 染色。参数 ["selected","蓝"] 或 ["all","蓝"]，颜色仅蓝紫绿粉红黄橙青白单字。'),
    'cx_focus': ('s', '将 ChimeraX 镜头定位到 selected 或 all。'),
    'cx_distance': ('', '仅参数 []。读取 ChimeraX 当前帧中恰好两个已选原子间的距离，单位 Å。'),
    'cx_pair': ('ii', '读取当前帧两个指定 PDB 原子序号之间的距离，单位 Å，保持选区不变。参数为两个不同的整数序号。'),
    'cx_frame': ('i', '切换 ChimeraX 帧，从 1 开始。'),
    'cx_image': ('', '仅参数 []。按用户要求渲染当前 ChimeraX 视图 PNG，在本机预览或另存。无需传格式、范围、路径。'),
}
WEB = {
    'desktop': ('', '将当前网页结构或轨迹在 ChimeraX 中打开，或定位已连接会话。默认独立，服务器可用离屏模式。'),
    'cx_selection': ('', '仅参数 []。按明确要求将网页当前非空选区发送到 ChimeraX 一次。'),
    'cx_receive': ('', '仅参数 []。按明确要求将 ChimeraX 的非空选区取回网页一次。'),
}
GUIDE = """
ChimeraX 是独立的结构视图。只能用 chimerax 接口，不能生成原生命令、脚本、文件路径或网络地址。
inside_chimerax 表示在 ChimeraX 的 AI 面板中，只能直接操作当前 BioDesk 模型。linked_chimerax 是实际摘要。
网页、PyMOL、VMD 和 ChimeraX 的选区、镜头及帧可能不同。
desktop 建立或定位会话。其他 ChimeraX 操作需要有效会话。仅按用户要求打开窗口、更改选区、修改视图或渲染。
cx_selection 传入一次网页选区，cx_receive 反向传出。cx_pair 使用 PDB 原子序号，不改选区。cx_distance 读取恰好两个已选原子。
只将选中原子显示为球棍用 cx_show_as，范围 selected、样式 球棍。不要改用全局 cx_style。选区为空时请用户指定目标。若还要求染色，先核实 local_style 为球棍且 affected、selected_ball_stick 和 selected 相等且大于零，再用 cx_color 对 selected 染色。回执 style 始终指整体样式。
渲染图保留在本机，不可声称已读取像素或完成另存。
"""
STYLES = {'分子表面':'分子表面', '表面':'分子表面', 'surface':'分子表面', '空间填充':'空间填充',
          '球棍':'球棍', 'ball':'球棍', '丝带':'丝带', 'cartoon':'丝带'}


def serials(value):
    parts = value.split(',') if isinstance(value,str) else []
    if not 1<=len(parts)<=64 or any(not 1<=len(s)<=5 or not s.isascii() or not s.isdigit() for s in parts):
        raise ValueError('请用逗号分隔 PDB 原子序号。')
    ids = [int(i) for i in parts]
    if len(set(ids)) != len(ids):
        raise ValueError('原子序号不可重复。')
    return ids


def canonical(call):
    """Translate recognized labels only. A model never supplies a ChimeraX expression."""
    if (set(call)=={'tool','args','description'} and isinstance(call['description'],str)
            and len(call['description'])<=256):
        call={'tool':call['tool'],'args':call['args']}
    if set(call)!={'tool','args'} or not isinstance(call['args'],list):
        return call
    tool,args=call['tool'],list(call['args'])
    if tool=='cx_image' and len(args)==1 and isinstance(args[0],str) and args[0].lower()=='png':
        args=[]
    elif tool=='cx_color' and len(args)==2 and all(isinstance(x,str) for x in args):
        if args[1] in bridge.SCOPES and args[0] not in bridge.SCOPES:
            args.reverse()
        args[1]=PALETTE.get(args[1].lower(),args[1])
    elif tool=='cx_style':
        if len(args)==2 and args[0]=='all':
            args=args[1:]
        if len(args)==1 and isinstance(args[0],str):
            names=dict(STYLES,sphere='空间填充',spheres='空间填充',ribbon='丝带',**{'ball-and-stick':'球棍'})
            args[0]=names.get(args[0].lower(),args[0])
    return dict(tool=tool,args=args)


def validate(tool,args):
    """Check the wire signature and closed parameter sets before touching a session."""
    if not isinstance(tool,str):
        raise ValueError('ChimeraX 接口无效。')
    signature = CORE.get(tool) or WEB.get(tool)
    if tool=='shared_state':
        signature = ('', '')
    if not signature or not isinstance(args,list) or len(args)!=len(signature[0]):
        raise ValueError('ChimeraX 接口或参数个数无效。')
    for kind,arg in zip(signature[0],args):
        if kind=='i' and type(arg) is not int or kind=='s' and not isinstance(arg,str):
            raise ValueError('ChimeraX 参数类型无效。')
    if tool=='cx_pick':
        serials(args[0])
    if tool=='cx_pair' and (not all(0<=i<=99999 for i in args) or args[0]==args[1]):
        raise ValueError('请指定两个不同的 PDB 原子序号。')
    if ((tool=='cx_frame' and args[0]<1)
        or (tool=='cx_style' and args[0] not in bridge.STYLE)
        or (tool=='cx_show_as' and args!=['selected','球棍'])
        or (tool in ('cx_color','cx_focus') and args[0] not in bridge.SCOPES)
        or (tool=='cx_color' and args[1] not in bridge.COLORS)):
        raise ValueError('ChimeraX 参数不在可用范围内。')


def check_call(ctx,call,trace=()):
    """Check available connections and observations. Only the model interprets user text."""
    tool, args = call['tool'], call['args']
    validate(tool,args)
    inside = ctx.get('inside_chimerax')
    if tool=='shared_state':
        if ctx.get('shared') is None:
            raise ValueError('当前没有共享数据。')
        return
    if inside and tool in WEB and not (tool=='cx_selection' and ctx.get('chimerax_page')):
        raise ValueError('当前窗口不支持这项操作。')
    if tool=='desktop':
        if not ctx.get('chimerax_desktop'):
            raise ValueError('未检测到 ChimeraX。')
        return
    scene = ctx.get('linked_chimerax') or {}
    if not isinstance(scene,dict):
        raise ValueError('ChimeraX 会话摘要无效。')
    connected = inside or bool(scene)
    selected, total = scene.get('selected'), scene.get('total')
    for event in trace:
        receipt = event.get('receipt',{})
        if event.get('backend')!='chimerax' or receipt.get('ok') is not True:
            continue
        previous = event.get('call',{}).get('tool')
        if previous=='desktop':
            connected = True
            selected = total = None
        if previous in ('cx_pick','cx_selection','cx_clear'):
            # Never use a pre-edit selection after a successful change.
            selected = 0 if previous=='cx_clear' else None
        if previous in CORE or previous in WEB:
            result = receipt.get('result')
            if isinstance(result,dict):
                selected = result.get('selected',selected)
                total = result.get('total',total)
    if not connected:
        raise ValueError('请先打开 ChimeraX。')
    # In a native panel ctx.selected refers to ChimeraX, not the webpage.
    if tool=='cx_selection' and not inside and ctx.get('selected')==0:
        raise ValueError('请先在网页选择原子。')
    if ((selected is not None and (type(selected) is not int or selected<0))
            or (total is not None and (type(total) is not int or total<1))):
        raise ValueError('ChimeraX 会话摘要无效。')
    if tool=='cx_frame' and total is not None and args[0]>total:
        raise ValueError('帧号超出当前 ChimeraX 轨迹范围。')
    if tool=='cx_distance' and selected is not None and selected!=2:
        raise ValueError('请在 ChimeraX 中恰好选中两个原子。')
    if selected==0 and (tool in ('cx_receive','cx_show_as') or tool in ('cx_color','cx_focus') and args[0]=='selected'):
        raise ValueError('ChimeraX 选区为空。')


def native_patch(tool,args):
    if tool=='cx_status':return {}
    if tool=='cx_pick':return {'selected':serials(args[0])}
    if tool=='cx_pair':return {'pair':args}
    if tool=='cx_clear':return {'selected':[]}
    if tool=='cx_color':return {'scope':args[0],'color':args[1]}
    if tool=='cx_show_as':return {'scope':args[0],'show_as':args[1]}
    if tool in ('cx_style','cx_focus','cx_frame'):return {tool[3:]:args[0]}
    if tool in ('cx_distance','cx_image'):return {tool[3:]:True}
    raise ValueError('当前窗口不支持这项操作。')


def receipt(reply,tool):
    if reply.get('error'):
        return dict(ok=False,error=reply['error'])
    summary = reply['summary']
    result = dict(summary)
    text = (f"ChimeraX · {summary['atoms']} 个原子，{summary['residues']} 个残基，{summary['chains']} 条链，"
            f"第 {summary['frame']} / {summary['total']} 帧，选中 {summary['selected']} 个，{summary['style']}。")
    if 'distance' in reply:
        result['distance_A'] = round(reply['distance'],6)
        text = f"ChimeraX 第 {summary['frame']} 帧的两原子距离为 {reply['distance']:.3f} Å。"
    if tool=='cx_image':
        result['rendered'] = True
        text = '已生成 960 × 720 PNG，可点击面板内的「另存图片」。'
    if tool=='cx_color':text = '已完成染色。' + text
    if tool=='cx_show_as':
        count=summary.get('selected_ball_stick')
        if type(count) is not int or count<=0 or count!=summary['selected']:
            return dict(ok=False,error='未能核实选区的球棍显示。')
        result.update(scope='selected',local_style='球棍',affected=count)
        text=f"已将选中的 {count} 个原子显示为球棍，整体样式仍为 {summary['style']}。"
    if tool=='cx_selection':text = '已从当前网页读取一次选区。' + text
    if tool=='cx_focus':text = '已调整视角。' + text
    return dict(ok=True,result=result,text=text)


def answer(payload,complete,resolve):
    """Resolve the native panel's session locally. Never put identifiers, paths or image bytes into the prompt."""
    import workflow
    import desktop_followup
    if not isinstance(payload,dict) or not isinstance(payload.get('id'),str):
        raise ValueError('无效的 ChimeraX 会话。')
    key = payload['id']
    with bridge.lock:
        s = bridge.sessions.get(key)
    if not s or s['mode']!='desktop' or s['proc'].poll() is not None:
        raise ValueError('ChimeraX 桌面会话已断开。')
    query = payload.get('query')
    if not isinstance(query,str) or not 0<len(query.strip())<=2000:
        raise ValueError('请输入 1 至 2000 字的指令。')
    data = {k:payload[k] for k in ('provider','model','port') if k in payload}
    resolve(data,s['project'])
    workflow.require_provider(data)
    def status():
        with bridge.lock:
            if bridge.sessions.get(key) is not s or s['proc'].poll() is not None:
                raise ValueError('ChimeraX 桌面会话已断开。')
        result = bridge.handle(dict(id=key,op='status'))
        if result.get('error'):raise ValueError(result['error'])
        return result

    def identity(packet):
        summary = packet['summary']
        return (key, summary['atoms'], summary['total'], summary['frame'],
                tuple(sorted(packet['selected'])))

    packet = status()
    current = packet['summary']
    parts = shared_project.snapshot(s['project'])
    parts['chimerax'] = current
    ctx = dict(inside_chimerax=True,chimerax_api=1,chimerax_page=True,linked_chimerax=current,shared=parts,
               selected=current['selected'],frames=current['total'],files=[],native=[],step_ps=None)
    data.update(context=ctx,query=query)
    rendered = False

    def execute(backend,call):
        nonlocal rendered
        if backend!='chimerax':
            raise ValueError('此窗口仅能直接操作当前 ChimeraX 模型。')
        tool = call['tool']
        if tool=='cx_selection':
            import workbench
            result = workbench.send_selection_to_chimerax(s['project'],key)
            return receipt(result,tool), result
        patch = native_patch(tool,call['args'])
        result = bridge.handle(dict(id=key,op='act',patch=patch) if patch else dict(id=key,op='status'))
        if 'image' in result:
            rendered = True
        return receipt(result,tool), result

    infer = workflow.Inference(data,complete)

    try:
        event = desktop_followup.run(s,data,packet,identity,status,execute,infer)
        if rendered:event['rendered'] = True
        return event
    except (ValueError,KeyError,TypeError,PermissionError):
        raise
    except Exception:
        return dict(type='error',text='模型连接失败，请检查服务和模型设置。')


def __getattr__(name):
    # Archived dataset builders still use these entry points.
    if name in ('mentioned', 'picks', 'distance_pair', 'specs', 'recipe'):
        import offline_chimerax
        return getattr(offline_chimerax,name)
    raise AttributeError(name)
