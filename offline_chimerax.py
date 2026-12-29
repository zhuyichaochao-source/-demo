"""Historical fixtures for archived datasets. Excluded from BioDesk releases."""
import re
from chimerax_agent import STYLES, WEB

NAME = r'(?:ucsf\s*)?chimera[\s-]*x'
STOP = r'先别|别打开|别动|别改|别导出|不要|不用|不必|不需要|不允许|无需|别再|请勿|不执行|不操作|禁止|等我|待确认|暂停执行|先不|暂不|do not|don.t|wait for'
HELP = r'如何|怎么|解释|介绍|能不能|能否|是否支持|会不会|支持哪些|是什么|什么是|只读|教程|怎样|how (?:do|can|to)|what is'
HELP_TEXT = ('ChimeraX 支持查看结构、按 PDB 序号选原子、染色、聚焦、切换显示方式和轨迹帧、测距及导出 PNG。'
             '例如“选中 2 和 10 号原子并测距”。本轮未更改视图。')
OPEN = r'打开|启动|唤起|调出|定位.*(?:窗口|chimera)|载入|加载|open|launch'
SEND = r'(?:网页|页面|当前|web).*?(?:选区|选择|选中).*?(?:发|传|带|交|同步|复制|推送)|(?:发|传|带|交|同步|复制|推送|用|取|导入).*?(?:网页|页面|web).*?(?:选区|选择|选中)|(?:把|将|发送|同步).*?选区.*?(?:给|到).*?chimera'
RECEIVE = r'chimera.*?(?:选区|选中|选择).*?(?:回|到|给).*?(?:网页|页面|web)|(?:取回|接收|拉取|导回|取出).*?chimera.*?(?:选区|选择|选中)'
IMAGE = r'截图|渲染|快照|(?:导出|保存|生成|另存|下载|拍).{0,10}(?:图|png)|snapshot|render|save png'
CLEAR = r'(?:清除|清空|取消).{0,10}(?:选择|选区|选中)|deselect'
FOCUS = r'聚焦|对准|居中|重置视角|显示全景|focus'
ALL = r'所有|全部|整体|整个|全图|全景|重置视角|全分子|\ball\b'


def mentioned(q, ctx):
    return bool(ctx.get('inside_chimerax') or re.search(NAME, q, re.I))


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
    """Standalone offline recipe. Never called by the model workflow."""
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
