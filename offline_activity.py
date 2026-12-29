"""Historical fixtures for archived datasets. Excluded from BioDesk releases."""
import re
import web_commands
from activity_commands import _UNAVAILABLE, describe

# A bare #N is an atom serial in coordinate and trajectory commands.
_REF = re.compile(r'(?:操作(?:记录)?|记录)\s*[#＃]?\s*([0-9]+)|第\s*([0-9]+)\s*(?:条|次|个)操作')
_TIMING = r'(?:刚刚|刚才|上一次|上次|之前|先前|前面|刚|上一个)'

def references(text):
    """Legacy offline recipe helper. The model workflow only receives structured history."""
    return [int(next(s for s in match.groups() if s)) for match in _REF.finditer(text)]


def ambiguous(text):
    return bool(re.fullmatch(r'(?:请)?(?:继续|继续操作|接着做|下一步|然后呢|再来一次|照刚才做|继续刚才的操作)[？?。！!]?',text.strip()))


def needs_history(text):
    return bool(references(text) or
                (re.search(_TIMING,text) and re.search(r'染|涂|颜色|聚焦|隐藏|标注|球棍|球体|线框|选中|样式|显示|暂停.*帧|曲线.*帧',text)
                 and not re.search('撤销|撤回|撤消|上一选区|上一个选区',text)))


def _ask(message=_UNAVAILABLE):
    return {'ask':message,'fields':['operation']}


def _jump(row,ctx):
    if not row or 'frame' not in row:return _ask('这条操作没有关联帧，请指明轨迹和帧号。')
    if row['source']=='player':
        p=ctx.get('player')
        if not p or p['version']!=row.get('version'):return _ask('独立回放已更换，请先重新打开当时的轨迹。')
        return [('vmd','player_frame',p['version'],row['frame'])]
    if not 1<=row['frame']<=ctx['frames']:return _ask('当前主视图没有这条记录对应的轨迹帧。')
    return [('vmd','frame',row['frame'])]


def _player_plan(q,ctx):
    p=ctx.get('player')
    if not p:return _ask('请在「模拟与回放」中先打开轨迹。')
    version=p['version']
    match=re.search(r'(?:跳到|切到|定位到|回到|转到|查看|显示|前往|打开|第)(?:第)?(\d+)帧',q)
    if match:return [('vmd','player_frame',version,int(match[1]))]
    if re.search('下一帧|上一帧',q):return [('vmd','player_frame',version,p['frame']+(1 if '下一帧' in q else -1))]
    if re.search('暂停|停下|停止播放',q) and not re.search('是否|刚才|上次',q):
        return [('vmd','player_control',version,'暂停')]
    if re.search('继续播放|接着播放|从这里播放|继续回放',q):
        return [('vmd','player_control',version,'播放')]
    return [('vmd','player_info',version)]


def plan(query,ctx,rows):
    """Rules mode resolves narrowly defined follow-ups. Never evaluate stored text."""
    q=re.sub(r'[\s，,。！!]','',query)
    if re.search('撤销.*染色|撤回.*染色|撤消.*染色',q):return None
    if re.search('不要|不必|暂不|先别|不用|别再|别把|禁止|取消操作|等我|不执行|不要动|不想',q):
        if references(q) or re.search(_TIMING,q):return {'answer':'未执行历史操作。'}
        return None
    if ambiguous(q):
        last=describe(rows[-1])+'。' if rows else ''
        return _ask(last+'请说明下一步，例如“聚焦刚才染色的原子”或“回到刚才暂停的帧”。')
    if re.fullmatch(r'(?:我)?(?:刚才|上次|之前)(?:我)?(?:都)?(?:做了什么|干了什么|操作了什么|有哪些操作)[？?]?',q):
        return {'answer':'\n'.join(map(describe,rows[-5:])) or '当前还没有操作记录。'}
    numbers=references(q)
    if len(numbers)>1:return _ask('请一次指定一条操作记录。')
    row=next((r for r in rows if r['id']==numbers[0]),None) if numbers else None
    if numbers and not row:return _ask()
    if row and re.search('解释|做了什么|是什么|详情|内容',q):return {'answer':describe(row)}
    destination=re.search('回到|回去|跳到|定位|切到|返回|切换到|回看|回放到',q)
    player=re.search('回放面板|模拟回放|播放器|独立回放|回放中|回放的|回放里|继续回放|(?:继续|接着)播放.*(?:那段|模拟|回放)',q)
    if row and destination and ('帧' in q or not row.get('target')):return _jump(row,ctx)
    if not row and destination and re.search(_TIMING,q) and re.search('帧|时间点|曲线|暂停|停下|温峰|最高点|最低点',q):
        action=('pause' if re.search('暂停|停下',q) else 'point' if re.search('曲线|点击|点的',q)
                else 'peak' if re.search('温峰|温度最高|峰值',q) else 'low' if '最低' in q else None)
        source='player' if player else 'vmd' if re.search('vmd',q,re.I) else 'web' if '主视图' in q else None
        for match in reversed(rows):
            if source and match['source']!=source:continue
            if action and match['action']!=action:continue
            if not action and match['action'] not in ('pause','point','frame','peak','low'):continue
            if not action:
                now=(ctx.get('player') or {}).get('frame') if match['source']=='player' else ctx.get('web_frame',ctx.get('vmd_frame'))
                if match.get('frame')==now:continue
            return _jump(match,ctx)
        return _ask()
    if not row and (player or (re.fullmatch('(?:接着|继续)播放',q) and rows and rows[-1]['source']=='player') or
            ctx.get('player') and not ctx['frames'] and re.search('当前帧|第几帧|下一帧|上一帧|这一帧|哪一帧',q)):
        return _player_plan(q,ctx)
    reuse=re.search(r'(?:同样|一样|相同|刚才|上次|刚刚)的?(颜色|配色|样式|显示方式)',q)
    if reuse or re.search(r'(?:照|像|按)刚才(?:那样|一样).*?(?:选区|原子|残基)|(?:选区|选中的|这组|这些)也(?:照刚才|一样处理|这么做|这样处理)',q):
        if not ctx['selected']:return _ask('请先选中要沿用配色或样式的原子。')
        kinds={'style','color'}
        if reuse:kinds={'style'} if reuse[1] in ('样式','显示方式') else {'color'}
        prior=row or next((r for r in reversed(rows) if r['action'] in kinds),None)
        if not prior or prior['action'] not in kinds:return _ask()
        if prior['action']=='style':
            style={'stick':'sticks','sphere':'spheres','line':'lines','reset':'reset'}.get(prior.get('style'))
            if not style:return _ask('请明确指定球棍、球体或线框。')
            return [('pymol','show_as','selected',style)]
        color=prior.get('color')
        if color not in web_commands.PALETTE.values():return _ask('最近一次颜色不在标准色板中或未记录，请明确指定颜色。')
        return [('pymol','color','selected',color)]
    subject=q
    if row:subject=_REF.sub('',q)
    else:
        match=re.search(_TIMING+r'(?:我|在|的|用|对|被|网页|主视图|pymol|vmd|里面|中|里|所|已经|把)*'
                        r'(染(?:成[蓝紫绿粉红黄橙青白]色?|[过了]色?|色)?|上色|着色|涂色|隐藏|测距|测量|量距离|距离|选中|选择|选过|点选|选的|选区|点击|聚焦|标注|显示为球棍|显示为球体|显示为线框)'
                        r'(?:过|了|的|那组|那几个|这组|两个|那些|那批|那部分|原子|残基|选区|部分)*',q,re.I)
        # When the temporal modifier precedes the requested verb, it is not a description.
        if match and (match.end()<len(q) or re.search('聚焦|标注|重新选|恢复|显示|隐藏|统计|测距|测量|取消隐藏|选中|选择|高亮',q[:match.start()])):
            verb=match[1]
            kind=('color' if re.match('染|上色|着色|涂色',verb) else 'hide' if verb=='隐藏' else
                  'measure' if verb in ('测量','测距','量距离','距离') else 'focus' if verb=='聚焦' else
                  'label' if verb=='标注' else 'style' if verb.startswith('显示') else 'select')
            origin='pymol' if re.search('pymol',q,re.I) else 'vmd' if re.search('vmd',q,re.I) else 'web' if re.search('网页|主视图',q) else None
            tone=re.search('染成([蓝紫绿粉红黄橙青白])',verb)
            row=next((r for r in reversed(rows) if r['action']==kind and r.get('target') and
                      (not origin or r['source']==origin) and (not tone or r.get('color')==tone[1])),None)
            if not row:return _ask()
            subject=q[:match.start()]+q[match.end():]
            if verb=='距离' and '测量' in subject:subject+='距离'
        elif re.search('它们|它俩|他们|这些原子|[这那]一?(?:组|批|几个|两个)原子|刚才那组|刚才那批',q) or re.match(
                r'(?:再|然后|接着|继续)(?:把它们)?(?:染成|改成|聚焦|隐藏|标注|测距|显示为|换成)',q):
            row=next((r for r in reversed(rows) if r.get('target')),None)
            if not row:return _ask()
        elif re.search(_TIMING,q) and re.search('染成|上色|改成|涂成|换成|聚焦|隐藏|标注|显示为|重新选',q):
            return _ask('请明确要继续处理的对象，例如“把刚才染色的原子显示为球棍”，或引用操作编号。')
        else:return None
    if not row.get('target'):return _ask('这条记录没有可操作的原子范围，请引用选区或染色等操作。')
    target=row['target']
    if re.search('为什么|如何|怎么|能否|是否|可以吗|能不能|吗[?？]?$|哪些|什么|哪几个',subject):return {'answer':describe(row)}
    if row['action']=='hide' and re.search('显示出来|显示回来|重新显示|恢复显示|取消隐藏|恢复可见|^显示|^恢复',subject):
        return [('pymol','show',target)]
    if re.search('恢复选区|重新选|再次选|选中|选择|选回来|恢复选择|高亮|恢复$',subject) and not re.search('染|球棍|线框|球体|隐藏|聚焦|标注|多少',subject):
        return [('pymol','restore_selection',target)]
    if '测量' in subject and '距离' not in subject:subject+='距离'
    if re.search('测距|距离|间距|相距',subject) and row['count']!=2:return _ask('该记录没有恰好两个原子，请指定两个测距端点。')
    if re.search('球体|球棍|线框|空间填充|默认样式',subject) and not re.search('染|着色|涂',subject):
        subject=re.sub('改成|换成|变成','显示为',subject)
    result=web_commands.viewer_plan(subject,ctx,target=target)
    if isinstance(result,dict):return result
    if not result:return _ask(describe(row)+'。请说明下一步，例如聚焦、染色或显示为球棍。')
    return [('pymol',*step) for step in result]
