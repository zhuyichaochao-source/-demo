"""BioDesk's ChimeraX tool vocabulary and the native AI panel's authenticated turn."""
import json
import re

import chimerax_bridge as bridge
import shared_project
from web_commands import PALETTE

CORE = {
    'cx_status': ('', '仅参数 []。读取真实 ChimeraX 场景、选区数量、当前帧和最近设置的显示方式。'),
    'cx_style': ('s', '设置整个 ChimeraX 结构的显示方式。仅一个参数，例如 ["球棍"]。可用丝带、球棍、空间填充、分子表面。'),
    'cx_pick': ('s', '按 PDB 原子序号替换 ChimeraX 选区。仅逗号分隔的十进制序号，如 "2,11"。'),
    'cx_clear': ('', '清空 ChimeraX 选区。'),
    'cx_color': ('ss', '给 ChimeraX 染色。参数 ["selected","蓝"] 或 ["all","蓝"]，颜色仅蓝紫绿粉红黄橙青白单字。'),
    'cx_focus': ('s', '将 ChimeraX 镜头定位到 selected 或 all。'),
    'cx_distance': ('', '仅参数 []。读取 ChimeraX 当前帧中恰好两个已选原子间的距离，单位 Å。'),
    'cx_pair': ('ii', '读取当前帧两个指定 PDB 原子序号之间的距离，单位 Å，保持选区不变。参数为两个不同整数，如 [2,10]。'),
    'cx_frame': ('i', '切换 ChimeraX 帧，从 1 开始。'),
    'cx_image': ('', '仅参数 []。按用户要求渲染当前 ChimeraX 视图 PNG，在本机预览或另存。无需传格式、范围、路径。'),
}
WEB = {
    'desktop': ('', '将当前网页结构或轨迹在 ChimeraX 中打开，或定位已连接会话。默认独立，服务器可用离屏模式。'),
    'cx_selection': ('', '仅参数 []。按明确要求将网页当前非空选区发送到 ChimeraX 一次，不持续同步。'),
    'cx_receive': ('', '仅参数 []。按明确要求将 ChimeraX 的非空选区取回网页一次，不持续同步。'),
}
GUIDE = """
ChimeraX 是独立的结构视图。只能用 chimerax 接口，不能生成原生命令、脚本、文件路径或网络地址。
inside_chimerax 表示在 ChimeraX 的 AI 面板中，只能直接操作当前 BioDesk 模型。linked_chimerax 是实际摘要。
网页、PyMOL、VMD 和 ChimeraX 的选区、镜头及帧可能不同。
从网页要求打开 ChimeraX 并继续操作时，必须先调用 {"call":{"tool":"desktop","args":[]}}，看到成功回执后再做后续操作。
例如“打开 ChimeraX，把网页选区发过去测距”只用 chimerax 后端。依次调用 desktop、cx_selection、cx_distance，参数都是 []。
如未要求打开且 linked_chimerax 为空，先提示用户打开。查看信息调用 cx_status，不要猜测。
按要求传递网页选区先用 cx_selection，测距前确保 ChimeraX 恰好选了两个原子。渲染图保留在本机，不可声称已读取像素或完成另存。
“1 号原子和 2 号原子之间的距离”指 PDB 原子序号。直接用 cx_pair，参数 [1,2]，无需修改选区。对当前选区测距用 cx_distance，参数 []。
全局显示方式只传一个参数。例如切换为球棍并出图，先调用 {"call":{"tool":"cx_style","args":["球棍"]}}，再调用 {"call":{"tool":"cx_image","args":[]}}。
"""
NAME = r'(?:ucsf\s*)?chimera[\s-]*x'
STOP = r'先别|别打开|别动|别改|别导出|不要|不用|不必|不需要|不允许|无需|别再|请勿|不执行|不操作|禁止|等我|待确认|暂停执行|先不|暂不|do not|don.t|wait for'
HELP = r'如何|怎么|解释|介绍|能不能|能否|是否支持|会不会|支持哪些|是什么|什么是|只读|教程|怎样|how (?:do|can|to)|what is'
HELP_TEXT = ('ChimeraX 支持查看结构、按 PDB 序号选原子、染色、聚焦、切换显示方式和轨迹帧、测距及导出 PNG。'
             '例如“选中 2 和 10 号原子并测距”。本轮未更改视图。')
OPEN = r'打开|启动|唤起|调出|定位.*(?:窗口|chimera)|载入|加载|open|launch'
SEND = r'(?:网页|页面|当前|web).*?(?:选区|选择|选中).*?(?:发|传|带|交|同步|复制|推送)|(?:发|传|带|交|同步|复制|推送|用|取|导入).*?(?:网页|页面|web).*?(?:选区|选择|选中)|(?:把|将|发送|同步).*?选区.*?(?:给|到).*?chimera'
RECEIVE = r'chimera.*?(?:选区|选中|选择).*?(?:回|到|给).*?(?:网页|页面|web)|(?:取回|接收|拉取|导回|取出).*?chimera.*?(?:选区|选择|选中)'
STYLES = {'分子表面':'分子表面', '表面':'分子表面', 'surface':'分子表面', '空间填充':'空间填充',
          '球棍':'球棍', 'ball':'球棍', '丝带':'丝带', 'cartoon':'丝带'}
IMAGE = r'截图|渲染|快照|(?:导出|保存|生成|另存|下载|拍).{0,10}(?:图|png)|snapshot|render|save png'
CLEAR = r'(?:清除|清空|取消).{0,10}(?:选择|选区|选中)|deselect'
FOCUS = r'聚焦|对准|居中|重置视角|显示全景|focus'
ALL = r'所有|全部|整体|整个|全图|全景|重置视角|全分子|\ball\b'


def mentioned(q, ctx):
    return bool(ctx.get('inside_chimerax') or re.search(NAME, q, re.I))


def serials(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,5}(?:,[0-9]{1,5}){0,63}', value):
        raise ValueError('请用逗号分隔 PDB 原子序号。')
    ids = [int(i) for i in value.split(',')]
    if len(set(ids)) != len(ids):
        raise ValueError('原子序号不可重复。')
    return ids


def picks(q):
    match = re.search(r'(?:选中|选择|选取|挑选|选定|pick|select)(?:原子|序号|编号|id|#|\s)*'
                      r'([0-9]{1,5}(?:\s*(?:号原子|号)?\s*(?:和|与|及|、|，|,|and)(?:#|原子|序号|\s)*[0-9]{1,5})*)'
                      r'(?![0-9]|\s*(?:号)?(?:个|残基|链|帧|氨基酸))', q, re.I)
    return ','.join(re.findall('[0-9]+',match[1])) if match else None


def distance_pair(q):
    """An explicitly named pair is read directly, never from a pre-existing selection."""
    m=re.search(r'(?<![0-9.])([0-9]{1,5})\s*(?:号原子|号)?\s*(?:和|与|及|、|,|，|and|to)'
                r'\s*(?:#|原子|序号)?\s*([0-9]{1,5})(?![0-9.]|\s*(?:个|残基|链|帧|氨基酸))',q,re.I)
    if m and not re.search('残基|氨基酸',q):
        return int(m[1]),int(m[2])


def specs(q):
    def has(pattern):
        return re.search(pattern,q,re.I)
    found = []
    if has(RECEIVE):
        found.append(('cx_receive',))
    elif has(SEND):
        found.append(('cx_selection',))
    n = re.search(r'第\s*(\d+)\s*帧|(?:跳到|切换到|定位到|frame)\s*(\d+)',q,re.I)
    if n and not has('一共|总共|总帧|有多少|是不是|是否'):
        found.append(('cx_frame',int(n[1] or n[2])))
    ids = picks(q)
    if has(CLEAR):
        found.append(('cx_clear',))
    elif ids:
        found.append(('cx_pick',ids))
    for word, name in STYLES.items():
        if word in q.lower():
            found.append(('cx_style',name))
            break
    scope = 'all' if has(ALL) else 'selected'
    color = re.search(r'(?:染|涂|着色|上色|改为|变成|颜色|设为|改成|设成|标成|标为|用).{0,6}?([蓝紫绿粉红黄橙青白])',q)
    if color:
        found.append(('cx_color',scope,color[1]))
    if has(FOCUS):
        found.append(('cx_focus',scope))
    if has('距离|间距|测距|distance'):
        pair=distance_pair(q) if not ids else None
        found.append(('cx_pair',*pair) if pair else ('cx_distance',))
    if has(IMAGE):
        found.append(('cx_image',))
    return found


def recipe(q,ctx):
    if re.search(STOP,q,re.I):
        return [], '已暂停，未执行 ChimeraX 操作。'
    if re.search(HELP,q,re.I):
        return [], HELP_TEXT
    inside = ctx.get('inside_chimerax')
    if not inside and not ctx.get('chimerax_desktop'):
        return [], '未检测到 ChimeraX。请安装后重试，或用 BIODESK_CHIMERAX 指定本机程序。'
    steps = specs(q)
    if re.search('共享数据|共享状态|项目状态|(?:pymol|vmd).*(?:帧|选区|状态)',q,re.I):
        if ctx.get('shared') is None:
            return [],'当前没有共享数据。'
        return [('shared_state',)], None
    if inside and any(t[0] in WEB and not (t[0]=='cx_selection' and ctx.get('chimerax_page')) for t in steps):
        return [], '请在网页操作选区传递，或用「设置同步」勾选网页和 ChimeraX。'
    opening = not inside and re.search(OPEN,q,re.I)
    if opening:
        steps.insert(0,('desktop',))
    elif not inside and not ctx.get('linked_chimerax'):
        return [], '请先打开 ChimeraX。可以说“打开 ChimeraX 并切换到球棍”。'
    if not steps:
        if re.search('状态|结构|选区|原子|残基|链|信息|多少|几帧|帧数|当前帧|第几帧|概览|status|scene', q,re.I):
            steps.append(('cx_status',))
        else:
            return [], '请说明要在 ChimeraX 中做什么。可以读取结构、按序号选原子、染色、测距、换帧或导出 PNG。'
    return steps,None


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
    if tool=='cx_pick':
        serials(args[0])
    if tool=='cx_pair' and (not all(0<=i<=99999 for i in args) or args[0]==args[1]):
        raise ValueError('请指定两个不同的 PDB 原子序号。')
    if ((tool=='cx_frame' and args[0]<1)
        or (tool=='cx_style' and args[0] not in bridge.STYLE)
        or (tool in ('cx_color','cx_focus') and args[0] not in bridge.SCOPES)
        or (tool=='cx_color' and args[1] not in bridge.COLORS)):
        raise ValueError('ChimeraX 参数不在可用范围内。')


def guard(q,ctx,call,trace=()):
    if not mentioned(q,ctx) or re.search(STOP,q,re.I):
        raise ValueError('本轮没有授权操作 ChimeraX。')
    if call['tool'] in ('cx_status','shared_state'):
        return
    allowed,_ = recipe(q,ctx)
    requested=(call['tool'], *call['args'])
    if requested not in allowed:
        raise ValueError('请明确指定所需的 ChimeraX 操作、范围及参数。')
    done={event['call']['tool'] for event in trace if event.get('backend')=='chimerax'
          and event.get('receipt',{}).get('ok')}
    for earlier in allowed[:allowed.index(requested)]:
        if earlier[0] not in done and (earlier[0] in ('cx_frame','cx_selection','cx_pick','desktop') or
                                      call['tool']=='cx_image'):
            raise ValueError('请先完成已请求的 '+earlier[0]+'，再继续。')


def observations(trace):
    return {e['call']['tool']:e['receipt'] for e in trace
            if e.get('backend')=='chimerax' and e.get('receipt',{}).get('ok')}


def decide(infer,messages,steps,trace):
    """Show the one eligible interface first, then finish on actual observations."""
    if not trace:
        return {'use':'chimerax'}
    observed=observations(trace)
    missing=[step for step in steps if step[0] not in observed]
    if not missing:
        return {'answer':'\n'.join(observed[t]['text'] for t,*_ in steps)}
    decision=infer(messages)
    if len(missing)==1 and isinstance(decision,dict) and set(decision)=={'answer'}:
        tool,*args=missing[0]
        # An answer copied from a previous turn cannot replace a fresh read.
        # Never synthesize edits or retry a rejected or failed read.
        attempted=any(isinstance(e.get('call'),dict) and e['call'].get('tool')==tool for e in trace)
        if tool in ('cx_distance','cx_pair','cx_status') and not attempted:
            return {'call':{'tool':tool,'args':args}}
    return decision


def confirmed_answer(q,ctx,answer,trace):
    """Use native receipts for units and completion claims, even if a model replies with a scalar."""
    steps,notice=recipe(q,ctx)
    if notice or not steps:return answer
    observed=observations(trace)
    if steps==[('cx_status',)] and 'cx_status' not in observed and ctx.get('inside_chimerax'):
        # Native turns always start with a fresh, validated sync read, even if
        # the model answers from it without issuing a second identical read.
        return receipt({'summary':ctx['linked_chimerax']},'cx_status')['text']
    missing=[step[0] for step in steps if step[0] not in observed]
    if missing:
        results=[observed[t]['text'] for t,*_ in steps if t in observed]
        failed=next((e['receipt'].get('error') for e in reversed(trace)
                     if e.get('backend')=='chimerax' and e.get('receipt',{}).get('ok') is False),None)
        return '\n'.join([*results,failed or 'ChimeraX 没有返回完整的操作回执，未确认的步骤请重试。'])
    if 'cx_image' in observed or 'cx_distance' in observed or 'cx_pair' in observed:
        return '\n'.join(observed[step[0]]['text'] for step in steps)
    return answer


def native_patch(tool,args):
    if tool=='cx_status':return {}
    if tool=='cx_pick':return {'selected':serials(args[0])}
    if tool=='cx_pair':return {'pair':args}
    if tool=='cx_clear':return {'selected':[]}
    if tool=='cx_color':return {'scope':args[0],'color':args[1]}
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
    if tool=='cx_selection':text = '已从当前网页读取一次选区。' + text
    if tool=='cx_focus':text = '已调整视角。' + text
    return dict(ok=True,result=result,text=text)


def answer(payload,complete,resolve):
    """Resolve the native panel's session locally. Never put identifiers, paths or image bytes into the prompt."""
    import workflow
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
    current = bridge.handle(dict(id=key,op='sync',patch={}))['summary']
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
            return receipt(workbench.send_selection_to_chimerax(s['project'],key),tool)
        patch = native_patch(tool,call['args'])
        result = bridge.handle(dict(id=key,op='act' if patch else 'sync',patch=patch))
        if 'image' in result:
            rendered = True
        return receipt(result,tool)

    def infer(messages):
        response = complete(data,messages)
        value = response['choices'][0]['message']['content'].strip()
        return json.loads(value.removeprefix('```json').removeprefix('```').strip().removesuffix('```'))

    try:
        event = workflow.run(data,execute,None if data.get('provider')=='rules' else infer)
        if rendered:event['rendered'] = True
        return event
    except (ValueError,KeyError,TypeError,PermissionError):
        raise
    except Exception:
        return dict(type='error',text='模型连接失败，请检查服务和模型设置。')
