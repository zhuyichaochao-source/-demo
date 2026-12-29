"""Geometry tools for the browser only. All coordinates remain in the tab."""
from __future__ import annotations

import re
from web_commands import enabled as web_enabled, named_files

VIEW = {
    'coordinates': ('si','范围、从 0 开始的偏移量。返回该范围几何中心及最多 12 个原子的序号和 XYZ，单位 Å。'),
    'measure_geometry': ('ss','指标、范围。当前帧按顺序测 distance 两点距离、angle 三点夹角、dihedral 四点二面角、rg 等权回转半径。'),
    'translate': ('snnns','范围、dx、dy、dz（模型轴 Å）、current 或 all（帧范围）。只移动网页预览的坐标。'),
    'rotate': ('ssnss','范围、模型轴 x/y/z 或方向字符串 "1,1,0"、有符号角度 °、中心 center/origin/#序号/"x,y,z"、帧范围 current/all。右手定则。'),
    'center_coordinates': ('snnns','范围、目标中心 x、y、z（Å）、current 或 all。将范围内各原子等量平移，使每帧形心到达指定位置。'),
    'align_coordinates': ('sis','范围、参考帧、current 或 all。移动范围内的原子，使其以等权刚体拟合到参考帧相同原子。只在明确要求实际叠合坐标时使用。'),
    'turn': ('sn','镜头轴 x/y/z、角度 °。只转视角，坐标不变。'),
    'undo_transform': ('','撤销上一次原子坐标变换，不改配色。'),
    'reset_coordinates': ('','恢复当前结构所有帧的原始坐标。'),
    'atom_xyz': ('si','来源、原子序号。当前网页或单帧 PDB/XYZ 的 [x,y,z]，单位 Å。'),
    'atom_pair_distance': ('sii','来源、两个原子序号。当前网页或单帧 PDB/XYZ 的距离 Å。'),
    'preview_translate': ('sisn','来源、原子序号、轴 x/y/z、位移 Å。只返回试算的 XYZ，不修改预览。'),
    'pdb_distance': ('siii','来源、序号 A、序号 B、从 1 起的帧号。返回间距 Å，不换帧。'),
}
TRACK = {
    'atom_rmsf': ('ssiiii','来源、范围、起始帧、终止帧（0 到最后）、参考帧（0 不叠合，正数先作等权刚体拟合）、从 0 开始的原子偏移量。返回逐原子 RMSF（Å），每页最多 48 个及全局极值。'),
    'trajectory_stats': ('sssiii','来源、指标、范围、起始帧、终止帧（0 到末尾）、参考帧（默认 1）。返回逐帧值、均值和极值帧，不换帧。'),
    'frame_xyz': ('sii','来源、帧号、原子序号。返回该帧 [x,y,z]，单位 Å。'),
    'frames': ('s','来源，返回实际可读帧数。'),
    'distance': ('si','来源、帧号。只返回该帧前两个原子的距离 Å。'),
    'peak_x_frame': ('si','来源、原子序号。返回该原子 X 最大的首个帧号。'),
    'rightmost_marker': ('si','来源、帧号。返回该帧 X 最大的首个原子序号。'),
    'span_last_angstrom': ('s','来源，返回末帧前两个原子的距离 Å。'),
    'first_to_last_dx_angstrom': ('s','来源，返回第一个原子从首帧到末帧 X 的变化量 Å，末减首。'),
}
CARD = {
    'atom_count': ('s','CRD 文件名，返回原子数。'),
    'card_distance': ('sii','CRD 文件名、两个原子序号，返回间距 Å。'),
    'max_x_index': ('s','CRD 文件名，返回 X 最大的首个原子序号。'),
    **{f'{a}_at_index': ('si',f'CRD 文件名、原子序号，返回 {a.upper()} 坐标 Å。') for a in 'xyz'},
    **{f'centroid_{a}_angstrom': ('s',f'CRD 文件名，返回所有原子几何中心的 {a.upper()} 坐标 Å。') for a in 'xyz'},
}
GUIDE = """
网页几何接口。geometry 是当前网页状态，selected_serials 最多列出 8 个按点击顺序的序号。
对用户直接指定的原子进行配色、聚焦或局部显示时，请按请求中的原子序号填写范围（如 "serial:#2"）。读取坐标或进行几何操作时仍用 "#2"。操作记录编号只用于历史选区，不能当作原子序号。
来源用 current 表示网页当前结构及其预览，或写 PDB/XYZ 附件全名。附件只读，范围仅 all 或 "#1,#3"。XYZ 的序号按行从 1 起。
网页范围也可用 selected、previous、@名称、链名或有序原子序号串。帧号从 1 起。单帧编辑默认 current，整轨迹必须明确授权。范围、轴、角度、位移等缺失时先追问。
平移、旋转、中心归位及实际叠合只改网页预览的指定范围。测量 RMSD 或 RMSF 不得调用坐标变换。逐原子 RMSF 是相对各自时间平均位置的均方根波动。叠合 RMSF 和实际叠合坐标至少需要 3 个不共线原子。
previous_geometry 是上轮只读测量的调用参数，可以按要求沿用范围、帧区间、参考帧和编号。若 stale 为 true，先重新确认数据来源和原子范围。
中心 center 是指定范围每帧的几何中心，origin 是原点。试算不修改坐标。单纯查看结果不得重做变换。
trajectory_stats 的指标有 distance、angle、dihedral、x/y/z、center_x/center_y/center_z、rg、raw_rmsd（不叠合）、rmsd（等权刚体最优叠合）。只计算可见预览帧或附件，不做周期边界修正。二面角用圆均值。只有明确要求跳转时才用 frame。
"""
TRANSLATE=r'平移|沿.{0,12}轴.{0,6}(?:挪|移)|挪动|移动.{0,8}(?:Å|埃)|\btranslate\b'
ROTATE=r'旋转|旋一下|转动|绕.{0,25}转|转(?:正|负)?\s*[-+\d]|转一下|\brotate\b'
CAMERA=r'镜头|相机|视角|画面|视图|camera|view\b'
FIXED=r'(?:镜头|相机|视角|视图|画面)(?:固定|保持不变|不变|别动|不动)|(?:保持|固定|不改|别动|不要转)(?:镜头|相机|视角|视图|画面)|(?:fixed|keep the) camera'
ALL_FRAMES=r'所有帧|每一?帧|全部帧|逐帧|全帧|整(?:个|条)?轨迹|(?:all|every) frames?'
NUMBER=r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)'
TRIPLE=rf'({NUMBER})\s*[,，]\s*({NUMBER})\s*[,，]\s*({NUMBER})'
NEGATIVE=r'(?:先别|先不|不要|别|禁止|不准|不用|无需|不许|暂不|不需要|不想|不必)(?:再|实际|执行|做|把.{0,18}?)?(?:坐标)?(?:变换|旋转|转动|移动|挪动|平移|恢复|重置|撤销|改动?坐标|修改坐标|叠合|对齐|居中)|(?:do not|don.t|never) (?:rotate|translate|move|change|modify)'
CENTER=r'(?:几何中心|形心|中心点).{0,12}(?:移到|平移到|放到|归零|移至|归位|对准|置于)|(?:移到|平移到|置于).{0,10}(?:原点|坐标中心)|(?:坐标|原子|选区)居中|center (?:the )?(?:selection|atoms)'
ALIGN=r'叠合|对齐|superpose|align'
READ_ONLY=r'只看|只查|只需要|只读取|仅查看|只想看|仅查询|(?:上次|刚才).*(?:旋转|平移|叠合)后'
UNDO=r'撤销.*(?:平移|旋转|变换|坐标|移动|归位|叠合|对齐)|撤回.*(?:移动|变换|旋转|坐标|平移|归位|叠合|对齐)|undo.*(?:rotation|translation|transform)'
RESET=r'(?:还原|恢复|重置|复原).{0,15}(?:坐标|变换)|坐标(?:都|全部|全都)?(?:还原|恢复|重置|复原)|(?:reset|restore).*coordinates'
AXIS=r'(?:沿|绕|围绕|模型轴|轴为|轴是|about|around|along|axis)\s*(?:模型|坐标|the )?\s*([xyz])(?:\s*轴)?|([xyz])\s*(?:模型)?轴'
NO_JUMP=r'(?:别|不|勿|无需|不用|不要|不必)(?:自动|再|实际|去)?(?:切(?:换)?|跳(?:转)?|定位|移动视图|动[画视]面)|保持(?:画面|当前帧|视图)|画面(?:保持|不动)|留在(?:这里|本帧)|without (?:jumping|changing)'
JUMP=r'跳到|跳转|切到|切换到|定位到|移到|前往|转到|go to|jump to'
ANGLE=rf'({NUMBER})\s*(?:度|°|degrees?|deg\b)'


def enabled(ctx):
    return web_enabled(ctx) and (ctx.get('geometry') or {}).get('api')==1


def viewer_serials(q):
    """Keep explicit atom numbers distinct from the viewer's #N history handles."""
    if not re.search('染|涂|着色|改色|配色|聚焦|隐藏|标注|球棍|球体|线框|空间填充|恢复可见|重新显示',q):
        return None
    groups=re.findall(r'[#＃]\s*\d+(?:\s*[,，、和与及]\s*[#＃]?\s*\d+)*',q)
    if groups:
        return 'serial:'+','.join('#'+n for group in groups for n in re.findall(r'\d+',group))


def extend(menu,ctx):
    if not enabled(ctx):return
    menu['pymol'].update(VIEW)
    if ctx.get('frames') or any(f.get('kind')=='trajectory' for f in ctx['files']):
        menu.setdefault('vmd',{}).update(TRACK)
    if any(f.get('kind')=='crd' for f in ctx['files']):
        menu.setdefault('charmm',{}).update(CARD)


def canonical(backend,call):
    """Allow the two legacy viewer signatures only for verifiable web scopes."""
    if backend!='pymol' or call.get('tool') not in ('rotate','translate'):return call
    tool,args=call['tool'],call.get('args')
    if type(args) is not list or len(args)!=(2 if tool=='translate' else 3):return call
    if set(call)-{'tool','args','kwargs'}:return call
    if 'kwargs' in call and call['kwargs']!={'camera':0}:raise ValueError('仅支持模型坐标轴变换。')
    scope=args[-1]
    if not isinstance(scope,str) or (scope.startswith('%') and scope!='%ui_pick'):
        raise ValueError('旧版对象名不能自动绑定到网页。请重新指定范围。')
    if scope=='%ui_pick':scope='selected'
    if tool=='translate':
        if type(args[0]) is not list or len(args[0])!=3:raise ValueError('位移需要三个数值。')
        params=[scope,*args[0],'current']
    else:
        params=[scope,args[0],args[1],'center','current']
    return dict(tool=tool,args=params)


def edit_permission(q,previous):
    """A short literal reply may complete an earlier explicit edit authorization."""
    if not isinstance(previous.get('query'),str):
        return q
    fields=previous.get('fields')
    literal={'geo_vector':r'[(（\[]?\s*'+TRIPLE+r'\s*[)）\]]?',
             'geo_axis':r'[xyzXYZ]\s*轴?', 'geo_angle':NUMBER+r'\s*(?:°|度)',
             'geo_reference':r'第?\s*\d+\s*帧', 'geo_scope':r'(?:\w\s*链|选区|当前选区|#\d+)'}
    if not (isinstance(fields,list) and len(fields)==1 and isinstance(fields[0],str)
            and fields[0] in literal and re.fullmatch(literal[fields[0]],q.strip(' 。！'))):
        return q
    earlier=previous.get('earlier',[])
    if not isinstance(earlier,list) or not all(isinstance(item,str) for item in earlier):
        return q
    return ' '.join([*earlier[-3:],previous['query'],q])


def guard(q,call,ctx,trace=()):
    """Prevent a history snippet, a camera request or a measurement from authorizing edits."""
    tool,args=call['tool'],call['args']
    if tool in ('trajectory_stats','atom_rmsf','frame_xyz','pdb_distance','distance') and stale_read(q,ctx):
        raise ValueError('上次测量的结构、选区或附件已变化。请重新指定测量来源与范围。')
    if tool in ('trajectory_stats','atom_rmsf') and missing_read(q,ctx):
        raise ValueError('没有可沿用的上轮轨迹测量，请指定原子范围和帧区间。')
    if tool=='frame' and (re.search(NO_JUMP,q,re.I) or
                         re.search(r'距离|坐标|间距|二面角|回转半径|RMS[DF]|夹角|读.*位置',q,re.I)
                         and not re.search(JUMP,q,re.I)):
        raise ValueError('本轮仅要求读取数据，未切换帧。')
    patterns={'align_coordinates':ALIGN,'center_coordinates':CENTER,'translate':TRANSLATE,'rotate':ROTATE,'undo_transform':UNDO,'reset_coordinates':RESET,'turn':ROTATE}
    if tool not in patterns:return
    # The scope of an edit does not extend to a subsequent read-only
    # calculation (e.g. edit this frame, then analyze all frames).
    pieces=re.split(r'[，,。]?\s*(?:然后|接着|再|随后|并|后)[，,]?\s*(?=(?:计算|分析|统计|测量|读|给出|求|查看|算|测|查))',q,maxsplit=1)
    if len(pieces)>1 and re.search(patterns[tool],pieces[0],re.I):q=pieces[0]
    def has(pattern):return re.search(pattern,q,re.I)
    if not has(patterns[tool]) or has(NEGATIVE):
        raise ValueError('当前指令未授权这项坐标或视角操作。')
    if tool in ('turn','rotate') and (not has(ANGLE) or not (has(AXIS) or has(TRIPLE))):
        raise ValueError('请确认旋转轴和有符号角度，未改变视图。')
    if tool in ('rotate','translate','center_coordinates','align_coordinates'):
        if has(r'(?:\bnm\b|纳米|弧度|radians?|顺时针|逆时针)'):
            raise ValueError('请用模型坐标 Å 和右手定则有符号度数明确给出变换参数。')
        if has(READ_ONLY) or has('RMS[FD]|均方根(?:波动|偏差)|回转半径|不(?:做|要)?叠合'):
            raise ValueError('本轮仅要求查看，未重复执行变换。')
        if tool=='translate' and not (has(TRIPLE) or has(AXIS) and has(NUMBER+r'\s*(?:Å|埃|$|[，。])')):
            raise ValueError('请先确认三个轴的位移量，或给出单轴位移。')
        if tool=='center_coordinates' and not (has(TRIPLE) or has('归位|原点|归零|居中|origin')):
            matches=named_files(q,ctx['files'])
            if len(matches)!=1 or matches[0]['kind']!='trajectory':
                raise ValueError('请指定目标坐标，或明确给出目标附件及原子序号。')
            name=matches[0]['name']
            points=serials(q.replace(name,' '))
            frame=re.search(r'第\s*(\d+)\s*帧',q)
            # Authorize the submitted coordinates against a matching successful
            # receipt. Other reads and dispatches need not follow a fixed order.
            def matches_point(event):
                cmd=event.get('call',{})
                source=cmd.get('args',[])
                receipt=event.get('receipt',{})
                return (event.get('backend')=='vmd' and cmd.get('tool')=='frame_xyz'
                        and isinstance(source,list) and len(source)==3 and source[0]==name
                        and source[2]==points[0] and (not frame or source[1]==int(frame[1]))
                        and receipt.get('ok') and receipt.get('result')==args[1:4])
            if len(points)!=1 or not any(matches_point(e) for e in trace):
                raise ValueError('未取得与目标点完全一致的坐标回执，未移动原子。')
        if tool=='align_coordinates':
            ref=reference_no(q)
            if ref is None or ref!=args[1]:raise ValueError('实际叠合前请明确指定参考帧。')
        if has(UNDO) or has(RESET) or has('只读|试算|假设|假如|如果|what if|without changing'):
            raise ValueError('本轮只可读取或恢复，未执行新变换。')
        if re.search(r'\.(?:pdb|xyz|crd|ent)\b',q,re.ASCII|re.I) and not has('当前网页|当前结构|当前模型'):
            raise ValueError('附件为只读，不能将附件变换转用于网页结构。')
        if re.search(CAMERA,re.sub(FIXED,'',q,flags=re.I),re.I) and not has('模型坐标|模型轴'):
            raise ValueError('镜头操作不能改动原子坐标。')
        if tool!='align_coordinates' and not has(r'\.(?:pdb|xyz|ent)\b'):
            requested=re.search(r'第\s*(\d+)\s*帧',q)
            if requested and int(requested[1])!=ctx['geometry']['frame'] and not has(ALL_FRAMES):
                raise ValueError('指定帧与当前帧不符，请核对后再变换。')
        if args[-1]=='all' and ctx['geometry'].get('frames',1)>1 and not has(ALL_FRAMES):
            raise ValueError('变换所有帧需要用户明确指定。')
        if args[0]=='all' and not scope(q,ctx):
            raise ValueError('请先明确要变换的原子范围。')
        if args[0]=='all' and has(r'选中|选区|点选|#[0-9]|[A-Za-z0-9]\s*链|selected|selection') and not has('全部原子|所有原子|整个结构|all atoms'):
            raise ValueError('不能将局部变换扩大到所有原子。')
    if tool=='turn' and (has(FIXED) or not has(CAMERA)):
        raise ValueError('当前请求没有明确要求改变镜头。')


def ask(text,field):
    return dict(ask=text,fields=[field])


def followup(q,previous,ctx=None):
    if not isinstance(previous,dict) or not isinstance(previous.get('query'),str):return q
    response=q.strip(' 。！')
    fields=previous.get('fields')
    if not isinstance(fields,list) or len(fields)!=1 or not isinstance(fields[0],str):return q
    field=fields[0]
    if field=='geo_axis' and re.fullmatch(r'[xyzXYZ]\s*轴?',response):response='绕 '+response[0]+' 轴'
    elif field=='geo_angle' and re.fullmatch(r'(?:角度用|角度为|转角|用)?\s*'+NUMBER+r'\s*(?:度|°)?',response):
        response=re.sub(r'^(?:角度用|角度为|转角|用)\s*','',response)
        if not response.endswith(('度','°')):response+=' 度'
    elif field=='geo_vector' and re.fullmatch(r'[(（\[]?\s*'+TRIPLE+r'\s*[)）\]]?',response):pass
    elif field=='geo_scope' and re.fullmatch(r'(?:[a-zA-Z0-9]\s*链|链\s*[a-zA-Z0-9]|当前选区|选中的|选区|全部原子|所有原子|#\d+(?:[,，]#?\d+)*|@[\w-]+)',response):pass
    elif field=='geo_reference' and re.fullmatch(r'第?\s*\d+\s*帧?',response):response='参考帧 '+re.search(r'\d+',response)[0]
    elif field=='geo_frame':
        number=re.fullmatch(r'第?\s*(\d+)\s*帧?',response)
        last=re.fullmatch(r'(?:那就|就|改为|改查|改成)?(?:按|在)?(?:可用的|这份附件的)?(?:末帧|最后一帧)(?:[，, ]*(?:读同一个原子吧?|给刚才那个序号的坐标|序号照旧|取这个点的 XYZ))?',response,re.I)
        if not (number or last):return q
        prior=previous['query']
        files=named_files(prior,ctx['files']) if ctx else []
        if len(files)==1 and files[0]['kind']=='trajectory':
            name=files[0]['name']
            text=prior.replace(name,' ')
            ids=serials(text)
            if len(ids)==1 and not metric_name(text):
                which=number[1] if number else files[0].get('frames')
                if which is not None:
                    return f"读取 {name} 第 {which} 帧 #{ids[0]} 的坐标"
        if last:return q
        response='第 '+number[1]+' 帧'
    elif field=='geo_ids' and re.fullmatch(r'#?\d+(?:\s*[,，]\s*#?\d+)*',response):response=','.join('#'+n for n in re.findall(r'\d+',response))
    else:return q
    return previous['query'].rstrip('。')+'，'+response


def serials(text):
    ids=re.findall(r'[#＃]\s*(\d+)',text)
    if not ids:
        for m in re.finditer(r'(?:原子|标记|编号|序号|atoms?|markers?|serials?)\s*(\d+(?:\s*(?:和|与|、|,|，|及|and)\s*\d+)*)',text,re.I):
            ids.extend(re.findall(r'\d+',m[1]))
    return [int(x) for x in ids]


def scope(text,ctx,default=None):
    nums=serials(text)
    if nums:return ','.join('#'+str(n) for n in nums)
    name=re.search(r'@([a-zA-Z0-9_-]+|[\w-]+)',text)
    if name:
        names=[x['name'] for x in ctx.get('selection',{}).get('saved',[]) if name[1].startswith(x['name'])]
        return '@'+(max(names,key=len) if names and not name[1].isascii() else name[1])
    chain=re.search(r'([A-Za-z0-9])\s*链|链\s*([A-Za-z0-9])(?![A-Za-z0-9])|chain\s+([A-Za-z0-9])',text,re.I)
    if chain:return next(a for a in chain.groups() if a)
    if re.search('上次选|刚才选|上一(?:次|个)?选区|之前选|previous selection',text,re.I):return 'previous'
    if re.search('全部原子|所有原子|整(?:个|体|份)(?:结构|模型|分子)|全体原子|所有点|all atoms|whole (?:model|structure)',text,re.I):return 'all'
    if re.search('选中|选区|点选|选的|高亮|这[两三四]个|当前选择|selected|selection|picked',text,re.I):return 'selected'
    return default


def reference_no(q):
    m=re.search(r'(?:相对|(?:参考|基准)(?:帧)?(?:改成|改为|换成|改到)?|(?:叠合|对齐|拟合)(?:至|到)|reference(?: frame)?)\s*第?\s*(\d+)',q,re.I)
    if not m:m=re.search(r'第\s*(\d+)\s*帧\s*(?:作为|当作|做|为|作)(?:基准|参考|参照)',q)
    if not m:m=re.search(r'(?:以|取)\s*第?\s*(\d+)(?!\d|\s*帧?\s*(?:至|到|~|～|–|-)\s*\d+)',q)
    if m:return int(m[1])
    if re.search('首帧|第一帧|first frame',q,re.I):return 1


def transform(q,ctx):
    moved=re.search(TRANSLATE,q,re.I)
    rotated=re.search(ROTATE,q,re.I)
    if re.search('rms[fd]|均方根(?:波动|偏差)|原子波动',q,re.I):return None
    if re.search(NEGATIVE,q,re.I):return dict(answer='未执行坐标变换，当前预览保持不变。')
    undo=re.search(UNDO,q,re.I)
    if undo or re.search(RESET,q,re.I):
        commands=[('pymol','undo_transform' if undo else 'reset_coordinates')]
        target=scope(q,ctx)
        if target and re.search('读|检查|核对|看|复查|报|形心|中心|重新量',q):
            commands.append(('pymol','coordinates',target,0))
        return commands
    centering=re.search(CENTER,q,re.I)
    aligning=re.search(ALIGN,q,re.I) and re.search('原子|链|坐标|选区|结构|轨迹|当前帧|模型|atoms|selection',q,re.I)
    if not (moved or rotated or centering or aligning):return None
    if re.search(READ_ONLY,q):
        return None
    if re.search('(?:开始|停止|暂停|自动|继续|关闭).*旋转',q) and not re.search('坐标|原子|链|选区',q):return None
    if moved and rotated:return ask('请分开指定平移和旋转，先执行哪个变换？','goal')
    if re.search(r'\bnm\b|纳米|弧度|radian',q,re.I):return dict(answer='模型位移请使用 Å，旋转请使用度数。未改变预览。')
    if re.search(r'\.(?:pdb|xyz|crd|ent)\b',q,flags=re.ASCII|re.I) and not re.search('试算|假设|如果',q):
        return dict(answer='坐标附件只读。请通过顶部上传文件载入结构后，在网页预览中变换。')
    axis_match=re.search(AXIS,q,re.I)
    axis=next(v.lower() for v in axis_match.groups() if v) if axis_match else None
    direction=re.search(r'(?:绕|方向|轴为?|around)\s*(?:向量|方向)?\s*[(（\[]\s*'+TRIPLE+r'\s*[)）\]]',q,re.I)
    if direction and rotated:axis=','.join(direction.groups())
    angle=re.search(ANGLE,q,re.I)
    camera=re.search(CAMERA,re.sub(FIXED,'',q,flags=re.I),re.I)
    if camera and rotated and not re.search('模型坐标|原子坐标',q):
        if axis not in ('x','y','z'):return ask('镜头绕哪个轴转动？请给出 X、Y 或 Z。','geo_axis')
        if not angle:return ask('镜头转动多少度？','geo_angle')
        return [('pymol','turn',axis,float(angle[1]))]
    if camera and moved:return dict(answer='镜头平移请用 Ctrl 拖动，原子坐标没有改变。')
    if re.search('试算|假设|如果|假如|what if|只读',q,re.I):
        nums=serials(q)
        offset=re.search(r'(?:平移|移动|挪动|轴)\s*('+NUMBER+r')\s*(?:Å|埃|$|，|。)',q)
        files=named_files(q,ctx['files'])
        if moved and axis and len(nums)==1 and offset and len(files)<=1:
            return [('pymol','preview_translate',files[0]['name'] if files else 'current',nums[0],axis,float(offset[1]))]
        return dict(answer='未改动坐标。试算请给出单个原子序号、轴和位移。')
    if not aligning and re.search(r'第\s*\d+\s*帧',q) and not re.search(ALL_FRAMES,q):
        requested=int(re.search(r'第\s*(\d+)\s*帧',q)[1])
        if requested!=ctx['geometry']['frame']:return ask('请先切换到目标帧，核对后再发出变换指令。','frame')
    pivot=re.search(r'以\s*#(\d+)\s*(?:为|作)(?:旋转)?中心|(?:中心|基点)(?:为|是)?\s*#(\d+)',q)
    target=scope(q.replace(pivot[0],'') if pivot else q,ctx)
    if not target:return ask('请指定坐标范围，例如当前选区、B 链或全部原子。','geo_scope')
    if target=='selected' and not ctx.get('selected'):return ask('请先选中原子，完成后回复“选好了”。','selection')
    span='all' if re.search(ALL_FRAMES,q,re.I) else 'current'
    if aligning:
        ref=reference_no(q)
        if not ctx.get('frames'):return ask('需要先载入多帧轨迹。','trajectory')
        if ref is None:return ask('要叠合到哪一帧？请指定参考帧号。','geo_reference')
        if ref<1 or ref>ctx['frames']:return dict(answer='参考帧超出轨迹范围，未改变坐标。')
        step=('pymol','align_coordinates',target,ref,span)
    elif centering:
        vector=re.search(TRIPLE,q)
        if vector:args=list(map(float,vector.groups()))
        elif re.search('原点|居中|归零|归位|origin',q,re.I):args=[0.,0.,0.]
        else:return ask('请给出目标中心的 X、Y、Z 坐标（Å）。','geo_vector')
        step=('pymol','center_coordinates',target,*args,span)
    elif moved:
        vector=re.search(TRIPLE,q)
        single=re.search(r'(?:平移|移动|挪动|轴)\s*('+NUMBER+r')\s*(?:Å|埃|$|，|。|,)',q)
        if vector:args=list(map(float,vector.groups()))
        elif single and axis:
            args=[0.,0.,0.]
            args['xyz'.index(axis)]=float(single[1])
        else:return ask('沿模型轴 X、Y、Z 各移动多少 Å？请按顺序给出三个数，例如 1,0,-2。','geo_vector')
        step=('pymol','translate',target,*args,span)
    else:
        if not axis:return ask('绕哪个模型轴旋转？请给出 X、Y 或 Z。','geo_axis')
        if not angle:return ask('请给出旋转角度（度），正角遵循右手定则。','geo_angle')
        if re.search('顺时针|逆时针',q):return ask('请按模型轴的右手定则给出有符号角度，避免观察方向歧义。','goal')
        center='origin' if re.search('原点|origin',q,re.I) else 'center'
        if pivot:center='#'+(pivot[1] or pivot[2])
        point=re.search(r'(?:以|中心为?)\s*[(（\[]\s*'+TRIPLE+r'\s*[)）\]]',q)
        if point:center=','.join(point.groups())
        step=('pymol','rotate',target,axis,float(angle[1]),center,span)
    plan=[step]
    if re.search(r'(?:再|然后|后|并).*(?:读|报|看|显示|给出).*(?:坐标|几何中心)',q):
        plan.append(('pymol','coordinates',target,0))
    return plan


def metric_name(q):
    for pattern,name in (
        ('二面角|扭转角|dihedral|torsion','dihedral'),
        ('夹角|三点角|键角|角度|angle','angle'),
        ('回转半径|旋转半径|gyration|\\brg\\b','rg'),
        ('rmsf|均方根波动|原子波动','rmsf'),
        ('rmsd|均方根偏差|位移均方根','rmsd'),
        ('距离|间距|相距|多远|distance','distance'),
    ):
        if re.search(pattern,q,re.I):
            if name in ('rmsd','rmsf') and re.search('未叠合|不(?:再|做)?叠合|不对齐|未对齐|不拟合|原始|位移均方根|raw',q,re.I):return 'raw_'+name
            return name
    axis=re.search(r'([xyz])\s*(?:坐标|分量|值|轴)|(?:几何中心|形心|平均|坐标|的)\s*([xyz])(?:\b|轴|值|最|变化)',q,re.I)
    if axis:
        label=(axis[1] or axis[2]).lower()
        return 'center_'+label if re.search('几何中心|形心|centroid',q,re.I) else label


def target_from_file(q,ctx):
    """An attached point can supply a target only for an explicit web edit."""
    files=named_files(q,ctx['files'])
    if len(files)!=1 or files[0]['kind']!='trajectory':return
    if not re.search(CENTER,q,re.I) or re.search(NEGATIVE+'|'+READ_ONLY+'|试算|假设|如果|只读|等我确认',q,re.I):return
    target=re.search(r'当前(?:网页|结构|模型)([^，。；]*)',q)
    if not target:return
    name=files[0]['name']
    text=q.replace(name,' ')
    nums=serials(text)
    frame=re.search(r'第\s*(\d+)\s*帧',text)
    if not frame or len(nums)!=1:return
    # Do not interpret an attachment serial as a web selection.
    key=scope(re.sub(r'#\s*\d+','',target[1]),ctx)
    if not key or key.startswith('#'):return
    return (name,int(frame[1]),nums[0],key,'all' if re.search(ALL_FRAMES,target[1],re.I) else 'current')


def joined_actions(q,ctx,call):
    """Use only numeric receipts as lookup keys or target coordinates."""
    if not enabled(ctx):return False
    spec=target_from_file(q,ctx)
    if spec:
        name,frame,no,target,span=spec
        if target=='selected' and not ctx.get('selected'):
            yield ask('请先点选网页中需要移动的原子，完成后回复“选好了”。','selection')
            return True
        xyz=yield from call('vmd','frame_xyz',name,frame,no)
        if not isinstance(xyz,list) or len(xyz)!=3:raise ValueError('附件没有返回三个坐标分量。')
        yield from call('pymol','center_coordinates',target,*xyz,span)
        return True
    refs=named_files(q,ctx['files'])
    tracks=[f for f in refs if f['kind']=='trajectory']
    cards=[f for f in refs if f['kind']=='crd']
    if len(tracks)+len(cards)!=1:return False
    text=q
    for f in refs:text=text.replace(f['name'],' ')
    if re.search(NEGATIVE+'|'+TRANSLATE+'|'+ROTATE+'|不要执行|先别查',text,re.I):return False
    if cards:
        if len(refs)!=1:return False
        if re.search('总数|数量|几个|个数',text) and re.search('最右|x.*最大|最高.*x',text,re.I):
            yield from call('charmm','atom_count',cards[0]['name'])
            yield from call('charmm','max_x_index',cards[0]['name'])
            return True
        return False
    name=tracks[0]['name']
    nums=serials(text)
    tables=[f for f in refs if f['backend']=='gromacs' and f['kind']=='table']
    if len(nums)==1 and re.search(r'x.*(?:最大|峰值|最高)|最靠右',text,re.I):
        if len(tables)>1:
            yield ask('请指定一份按帧号查询的 XVG 表格。','file')
            return True
        if tables and re.search(r'温度|temp_K|密度|density',text,re.I):
            peak=yield from call('vmd','peak_x_frame',name,nums[0])
            for pat,tool in [('温度|temp_K','temp_at_frame'),('密度|density','density_at_frame')]:
                if re.search(pat,text,re.I):
                    try:
                        yield from call('gromacs',tool,tables[0]['name'],peak)
                    except ValueError as err:
                        # Preserve the verified peak even if the table lacks that row.
                        return '未能读取第 '+str(peak)+' 帧的对应记录。'+str(err)
            return True
        if re.search('几帧|帧数|多少帧',text):
            yield from call('vmd','frames',name)
            yield from call('vmd','peak_x_frame',name,nums[0])
            return True
    frame=re.search(r'第\s*(\d+)\s*帧',text)
    if frame and not nums and re.search(r'最右|x.*最大|最靠右|x.*最高',text,re.I) and re.search('三维坐标|位置|xyz|三个坐标',text,re.I):
        n=int(frame[1])
        no=yield from call('vmd','rightmost_marker',name,n)
        yield from call('vmd','frame_xyz',name,n,no)
        return True
    if re.search('末帧|最后一帧',text) and re.search('前两.*(?:距离|间距)',text) and re.search('X.*(?:末减首|末值减初值|位移|变化量)',text,re.I):
        yield from call('vmd','span_last_angstrom',name)
        yield from call('vmd','first_to_last_dx_angstrom',name)
        return True
    return False


REUSE=r'后面一页|这个帧号|这一帧|这一范围|参考改|参考帧改|改用第|刚才|上次|上轮|上一轮|沿用|同一|相同|不变|不改|仍按|还是|继续|重查|复算|并列|翻页|下一页|下页|这条链|那个|那一?帧|那组|再看一次|再查一遍|再算|same |previous |again\b'


def stale_read(q,ctx):
    prev=ctx.get('previous_geometry')
    return (isinstance(prev,dict) and prev.get('stale')
            and re.search('同一|相同|不变|沿用|刚才|上次|上轮|那一?帧|翻页|下一页',q)
            and re.search('RMS[DF]|坐标|波动|轨迹|间距|距离|形心|翻页|帧号|并列',q,re.I))


def missing_read(q,ctx):
    # Avoid falling back to every atom after the journal was cleared.
    if not re.search('RMS[DF]|均方根波动|均方根偏差',q,re.I):return False
    if not re.search('同一范围|相同范围|范围不变|沿用.{0,12}(?:范围|区间)|(?:上次|上轮|刚才)的?范围',q):return False
    prev=ctx.get('previous_geometry')
    return not isinstance(prev,dict) or not prev.get('stale') and prev.get('tool') not in ('trajectory_stats','atom_rmsf')


def read_while_paused(q,ctx):
    """A request to pause edits can still explicitly ask for a coordinate read."""
    if not enabled(ctx):return
    m=re.fullmatch(r'(?:请)?先(?:不要|别)(?:做|执行)?(?:坐标)?(?:变换|平移|旋转)[，,。]\s*((?:重新|只|再)?(?:读|查|看|核对).+)',q)
    if not m:return
    ops=plan(m[1],ctx)
    if isinstance(ops,list) and len(ops)==1 and ops[0][1] in ('coordinates','frame_xyz'):
        return ops[0]


def previous_read(q,ctx):
    """Resolve an explicit follow-up on the last successful read in this tab.

    Only build known, read-only operations. Do not execute a historical call,
    or reuse a point set after its binding changed.
    """
    prev=ctx.get('previous_geometry')
    if not isinstance(prev,dict) or not re.search(REUSE,q,re.I):return
    if re.search(UNDO+'|'+RESET+'|'+TRANSLATE+'|'+ROTATE+'|'+JUMP+'|'+NEGATIVE+'|染色|隐藏|保存选区',q,re.I):return
    if prev.get('stale'):
        if stale_read(q,ctx):
            return ask('上次测量的结构、选区或附件已变化。请重新指定测量来源与范围。','goal')
        return
    tool,args=prev.get('tool'),prev.get('args')
    if not isinstance(args,list) or not args or not isinstance(args[0],str):return
    refs=named_files(q,ctx['files'])
    text=q
    for f in refs:text=text.replace(f['name'],' ')
    name=args[0]
    files={f['name']:f for f in ctx['files']}
    if name!='current' and name not in files:return
    ids=serials(text)
    if tool=='peak_x_frame' and type(prev.get('value')) is int:
        tables=[f for f in refs if f['kind']=='table' and f['backend']=='gromacs']
        if len(tables)==1 and re.search('帧|峰值|上轮',text) and not re.search(r'\d+\s*帧',text):
            op='temp_at_frame' if re.search('温度|temp_K',text,re.I) else 'density_at_frame' if re.search('密度|density',text,re.I) else None
            if not op and prev.get('column') in ('temp_at_frame','density_at_frame'):op=prev['column']
            if op:return [('gromacs',op,tables[0]['name'],prev['value'])]
        if re.search('前两|头两',text) and re.search('距离|间距|多远',text) and not re.search(r'\d+\s*帧',text):
            if not refs or [f['name'] for f in refs]==[name]:return [('vmd','distance',name,prev['value'])]
    if refs and [f['name'] for f in refs]!=[name]:return
    if tool=='frame_xyz' and len(args)==3 and not re.search(r'\d+\s*帧',text):
        if name!='current' and re.search('点亮|高亮|选中.*(?:附件|文件)|切换附件',text):
            active=files.get(ctx.get('active_file'))
            if not active or active['kind']!='trajectory':return ask('请先选中一份轨迹附件。','file')
            name=active['name']
        if len(ids)==2 and re.search('距离|间距|多远',text):return [('pymol','pdb_distance',name,*ids,args[1])]
        if len(ids)<=1 and re.search('坐标|点和帧|序号|原子编号|XYZ|同一个点',text,re.I):
            return [('vmd','frame_xyz',name,args[1],ids[0] if ids else args[2])]
    if tool=='max_x_index' and type(prev.get('value')) is int:
        axis=re.search(r'([xyz])\s*(?:坐标|分量|轴|值)',text,re.I)
        if axis and len(ids)==1 and re.search('间距|多远|距离',text):
            return [('charmm',axis[1].lower()+'_at_index',name,prev['value']),
                    ('charmm','card_distance',name,prev['value'],ids[0])]
    if tool not in ('trajectory_stats','atom_rmsf') or len(args)!=6:return
    if tool=='atom_rmsf':
        _,prior_key,start,end,ref,offset=args
        if type(offset) is not int:return
        mode='rmsf' if ref else 'raw_rmsf'
    else:_,mode,prior_key,start,end,ref=args
    if not isinstance(prior_key,str) or not isinstance(mode,str) or not all(type(n) is int for n in (start,end,ref)):return
    if name!='current' and re.search('当前网页|当前结构|当前轨迹',text):return
    metric=metric_name(text)
    key=scope(text,ctx) or prior_key
    if name!='current' and key!='all' and not key.startswith('#'):return ask('请指定附件中的原子序号。','geo_ids')
    if tool=='trajectory_stats' and re.search('并列|相同的最高|所有.*峰值帧',text) and not metric:
        return [('vmd','trajectory_stats',name,mode,key,start,end,ref)]
    if mode.startswith('center_') and len(ids)==1 and re.search('同一.*分量|同.*轴|那一轴',text):
        return [('vmd','trajectory_stats',name,mode[-1],key,start,end,1)]
    if not metric and tool=='atom_rmsf' and re.search('翻页|下一页|下页|后面一页|第\\s*\\d+\\s*(?:项|行|条|个结果)',text):
        metric=mode
    if metric not in ('rmsd','raw_rmsd','rmsf','raw_rmsf'):return
    if metric[-4:]!=mode[-4:]:return
    window=re.search(r'(\d+)\s*帧?\s*(?:至|到|~|～|–|-)\s*(\d+)\s*帧',text)
    if window:start,end=int(window[1]),int(window[2])
    elif re.search('所有帧|整条轨迹|全部帧|从头到尾',text):start,end=1,0
    explicit=reference_no(text)
    if explicit is not None:
        if explicit<1:return ask('参考帧从 1 开始，请重新指定。','geo_reference')
        ref=explicit
    if tool=='atom_rmsf':
        page=re.search(r'第\s*(\d+)\s*(?:行|条|项|个结果)',text)
        if page or re.search('翻页|下一页|下页|后面一页',text):
            if page and int(page[1])<1:return ask('结果行从 1 开始，请重新指定行号。','goal')
            pos=max(0,(int(page[1])-1)//48)*48 if page else offset+48
            return [('vmd','atom_rmsf',name,key,start,end,ref,pos)]
        return [('vmd','atom_rmsf',name,key,start,end,0 if metric=='raw_rmsf' else ref or 1,0)]
    return [('vmd','trajectory_stats',name,metric,key,start,end,ref)]


def plan(q,ctx):
    """Only claim geometry requests. Preserve unrelated playback and table routes."""
    if not enabled(ctx):return None
    if missing_read(q,ctx):
        return ask('没有可沿用的上轮轨迹测量，请指定原子范围和帧区间。','goal')
    repeated=previous_read(q,ctx)
    if repeated:return repeated
    if not re.search('回转半径|旋转半径',q):
        move=transform(q,ctx)
        if move is not None:return move
    refs=named_files(q,ctx['files'])
    matched=[f for f in refs if f['kind'] in ('crd','trajectory')]
    if refs and not matched:return None
    if re.search(r'\.(?:xyz|pdb|ent|crd)\b',q,re.I|re.ASCII) and not matched:
        return ask('未找到指定坐标附件。请上传后指定文件名。','file')
    if len(matched)>1:return ask('请指定一份坐标附件。','file')
    text=q
    for f in matched:text=text.replace(f['name'],' ')
    metric=metric_name(text)
    nums=serials(text)
    coords=re.search(r'坐标|几何中心|形心|coordinates|(?<![a-z])xyz(?![a-z])|三维位置|原子位置|在哪[里儿]',text,re.I)
    if not coords and ('位置' in text or '形心' in text or '中心' in text) and (nums or scope(text,ctx)):coords=True
    explicit=bool(matched)
    requested_track=re.search(r'轨迹|逐帧|每一?帧|所有帧|各帧|随帧|帧间|第\s*\d+\s*(?:到|至|[-~～])\s*\d+\s*帧|trajectory|per frame',text,re.I)
    fr=re.search(r'第?\s*(\d+)\s*帧|(?:frame|帧号|帧)\s*(\d+)',text,re.I)
    n=int(fr[1] or fr[2]) if fr else None
    probe=re.search('最右|最靠右|x.*最大|最高.*x|rightmost|maximum x',text,re.I)
    if not (metric or coords or probe or explicit or requested_track):return None
    if not explicit and not requested_track and not nums and not coords and not probe and metric in ('distance',None) and scope(text,ctx)!='previous':
        return None
    if re.search('时间索引|对应.*(?:步号|温度|密度)|(?:温度|密度).*(?:帧|步)|曲线点|结构变化',text):return None
    if not explicit and re.search('点亮的附件|高亮文件|点亮的那份|选中附件|点选文件',text):
        text='附件 '+text
    if not explicit and not re.search('当前网页|当前结构|当前轨迹',text) and (requested_track or '附件' in text or '坐标卡' in text):
        choices=[f for f in ctx['files'] if f['kind'] in ('crd','trajectory')]
        active=[f for f in choices if f['name']==ctx.get('active_file')]
        if '坐标卡' in text:choices=[f for f in choices if f['kind']=='crd']
        if '附件' in text or '坐标卡' in text or requested_track and not ctx['frames'] and choices:
            matched=[f for f in active if f in choices] or choices
            if len(matched)!=1:return ask('请指定一份已添加的坐标文件。','file')
    f=matched[0] if matched else None
    name=f['name'] if f else 'current'
    if f and f['kind']=='crd':
        if re.search('数量|多少|几个|总数|count',text,re.I) and not metric:return [('charmm','atom_count',name)]
        if probe:return [('charmm','max_x_index',name)]
        if metric=='distance' and len(nums)==2:return [('charmm','card_distance',name,*nums)]
        if metric in ('x','y','z') and len(nums)==1:return [('charmm',metric+'_at_index',name,nums[0])]
        if not metric and re.search('几何中心|形心|等权中心',text):return [('charmm','centroid_'+a+'_angstrom',name) for a in 'xyz']
        if metric and metric.startswith('center_'):return [('charmm','centroid_'+metric[-1]+'_angstrom',name)]
        if re.search('原子编号|坐标卡.*原子',text) and len(nums)==1:return [('charmm','card_atom',name,nums[0])]
        return None
    if f and re.search('帧数|几帧|多少帧|frame count|how many frames',text,re.I) and not metric:
        return [('vmd','frames',name)]
    if not metric and not coords and not probe and not (requested_track and '位移' in text):return None
    if not f and not nums and not requested_track and not coords and metric=='distance' and not scope(text,ctx):return None
    if not f and not nums and re.search('双链|Cα|首个|第一个.*链',text) and metric=='distance' and not requested_track:return None
    count=f.get('frames',1) if f else ctx['geometry']['frames']
    file_multi=f and count>1
    if probe:
        if nums and not re.search('并列|最大值是多少|均值|最小|几何中心|形心',text) and re.search('哪.*帧|帧号|峰值帧|峰值.*帧|which frame|峰.*帧|所在帧',text,re.I):
            return [('vmd','peak_x_frame',name,nums[0])]
        if n is not None and not nums:return [('vmd','rightmost_marker',name,n)]
        if nums and not metric:metric='x'
    if re.search('首.*末|第一帧.*最后一帧|first.*last',text,re.I) and re.search('x.*(?:位移|变化|差值)|dx',text,re.I) and (not nums or nums==[1]):
        return [('vmd','first_to_last_dx_angstrom',name)]
    if metric=='distance' and re.search('前两个|头两个|first two',text,re.I):
        if re.search('末帧|最后一帧|last frame',text,re.I):return [('vmd','span_last_angstrom',name)]
        if n is not None:return [('vmd','distance',name,n)]
    if n is None and f and re.search('末帧|最后一帧|last frame',text,re.I) and not requested_track:n=count
    if file_multi and n is None and metric not in ('raw_rmsd','rmsd','rmsf','raw_rmsf') and not requested_track and not re.search('曲线|最大|最小|平均',text):
        return ask('请指定从 1 开始的帧号，或要求逐帧分析。','geo_frame')
    if n is not None and (n<1 or n>count):
        message='帧号超出可用范围（1 至 '+str(count)+'），未移动视图。'
        if f and coords and len(nums)==1 and not metric:
            return ask(message+'要查第几帧？也可以指定末帧。','geo_frame')
        return dict(answer=message)
    if not f and n is not None and ctx['frames'] and re.search(JUMP,text,re.I) and not re.search(NO_JUMP,text,re.I) and not requested_track and not metric:
        target=scope(text,ctx)
        if coords and target:return [('vmd','frame',n),('pymol','coordinates',target,0)]
    if not f and not ctx['frames'] and (requested_track or metric in ('raw_rmsd','rmsd','rmsf','raw_rmsf')):
        return ask('请先载入轨迹或添加 PDB、XYZ 轨迹附件。','trajectory')
    default='selected' if ctx.get('selected') and not f else None
    target=scope(text,ctx,default)
    if f and target not in (None,'all') and not target.startswith('#'):
        return ask('附件不使用网页点选，请按顺序给出附件中的原子序号。','geo_ids')
    if not f and coords and not metric:
        position=re.search(r'第\s*(\d+)\s*(?:个(?:点|原子)|行)',text)
        if position and not nums:return [('pymol','coordinates','all',int(position[1])-1)]
        if re.search(r'最后[一1]个原子|末行原子|末尾那个点',text) and ctx['geometry'].get('atoms'):
            return [('pymol','coordinates','all',ctx['geometry']['atoms']-1)]
    if not target and metric in ('rg','raw_rmsd','rmsd','rmsf','raw_rmsf','center_x','center_y','center_z'):target='all'
    if target=='selected' and not ctx.get('selected'):return ask('请先点击目标原子，选好后回复“选好了”。','selection')
    if not target:return ask('请按顺序给出原子序号，或指定当前选区。','geo_ids')
    if coords and not metric:
        if not f and n is None and not nums and re.search('那个(?:序号|点|原子)|刚才.*编号',text):
            return ask('请给出要复查的文件、帧号和原子序号。','geo_ids')
        if not f and n is None and re.search('球棍|球体|线框|默认样式',text):
            from web_commands import viewer_plan
            view=viewer_plan(q,ctx)
            if isinstance(view,dict):return view
            if view and len(view)==1 and view[0][0]=='show_as':
                return [('pymol',*view[0]),('pymol','coordinates',target,0)]
        if not f and n is None and re.search('上次|上一',text) and re.search('当前|本次|现在',text) and re.search('分别|对照|两个|各自',text):
            return [('pymol','coordinates','previous',0),('pymol','coordinates','selected',0)]
        if f or n is not None:
            if len(nums)!=1:return ask('请指定一个原子序号。','geo_ids')
            if n is not None and (f or ctx['frames']):return [('vmd','frame_xyz',name,n,nums[0])]
            return [('pymol','atom_xyz',name,nums[0])]
        return [('pymol','coordinates',target,0)]
    if not metric:return None
    if metric=='distance' and len(nums)==2 and n is not None and not requested_track:
        return [('pymol','pdb_distance',name,*nums,n)]
    if metric=='distance' and len(nums)==2 and f and not file_multi:return [('pymol','atom_pair_distance',name,*nums)]
    if f or requested_track or n is not None and ctx['frames'] or metric in ('raw_rmsd','rmsd','rmsf','raw_rmsf'):
        start,end,ref=1,0,1
        region=re.search(r'(\d+)\s*帧?\s*(?:至|到|~|～|–|-)\s*(\d+)\s*帧',text)
        reference=reference_no(text)
        if reference is not None:ref=reference
        if region:start,end=int(region[1]),int(region[2])
        elif not f and '当前帧' in text and metric in ('rmsd','raw_rmsd'):start=end=ctx['geometry']['frame']
        elif n is not None and not reference and not re.search('逐帧|每一?帧|各帧|随帧',text):start=end=n
        if metric in ('rmsf','raw_rmsf'):
            if metric=='rmsf' and (target=='selected' and ctx.get('selected',0)<3 or target.startswith('#') and len(nums)<3):
                return ask('叠合需要至少 3 个不共线的原子。请调整范围，或改用未叠合 RMSF。','geo_scope')
            return [('vmd','atom_rmsf',name,target,start,end,ref if metric=='rmsf' else 0,0)]
        return [('vmd','trajectory_stats',name,metric,target,start,end,ref)]
    return [('pymol','measure_geometry',metric,target)]
