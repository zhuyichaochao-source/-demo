"""Historical fixtures for archived datasets. Excluded from BioDesk releases."""
import re
from web_commands import PALETTE, enabled, canonical

def followup(q,previous,ctx):
    """A rules-mode followup may fill a single missing field, never replay history."""
    if not isinstance(previous,dict):return q
    request=previous.get('query','')
    if not isinstance(request,str):return q
    fields=previous.get('fields',[])
    if fields==['file']:
        names=[f['name'] for f in named_files(q,ctx['files'])]
        if len(names)==1 and q.strip(' 。！') in (names[0],'用 '+names[0],'用'+names[0],'就用 '+names[0]):
            for candidate in named_files(request,ctx['files']):
                request=request.replace(candidate['name'],' ')
            request=re.sub(r'[\w.-]+\.(?:log|out|xvg|csv|xml|xyz|pdb|ent|crd)\b',' ',request,flags=re.I|re.ASCII)
            return request+'，用 '+names[0]
    if fields==['color'] and re.fullmatch(r'[蓝紫绿粉红黄橙青白]色?[。！]?',q):return request.rstrip('。')+q
    if fields in (['selection'],['atoms'],['step_ps']) and re.fullmatch('选好了|好了|继续|填好了|继续执行|已选好',q.strip('。！')):
        return request
    if fields==['column'] and any(q in (f.get('columns') or []) for f in ctx['files']):return request+' '+q
    return q

def viewer_plan(q,ctx,*,target=None):
    """Handle the local viewer grammar before generic whole-view shortcuts."""
    if re.search(r'不要运行工具|不用工具|界面显示',q) and re.search('选.*原子',q):return {'answer':str(ctx['selected'])}
    if re.search(r'count .*atoms',q,re.I) and re.search('selection|highlighted|selected',q,re.I):return [('count_atoms','selected')]
    if re.search('(?:不要|不必|别|禁止|不需要|不用再|不想)(?:再|把|给|动|改|换|撤|隐藏|染|涂|显示|标注|聚焦|转|恢复|着色|执行|保存|删除|移除)',q):
        return {'answer':'未修改网页。请单独发送需要执行的操作。'}
    if re.search('撤销.*(?:染色|配色|改色|着色)|撤回.*染色',q):return [('undo_color',)]
    if re.search('(?:旋转|转动|平移).*坐标|坐标.*(?:旋转|转动|平移)|按模型轴',q):
        if (ctx.get('geometry') or {}).get('api')==1:
            return {'ask':'请指定平移或旋转、目标原子范围及变换参数。','fields':['goal']}
        return {'answer':'当前网页不能直接修改原子坐标，未改变视角或结构。'}
    q=q.strip('。！ ')
    name=r'([\w-]{1,32})'
    ref=re.search('@'+name,q)
    if ref:
        # A saved Chinese name can touch a Chinese verb with no space between them.
        candidates=[item['name'] for item in ctx.get('selection',{}).get('saved',[])
                    if re.match(r'@'+re.escape(item['name'])+r'(?=$|[\s，,。]|染|改|的|涂|换|显示|隐藏|有|恢复)',q[ref.start():])]
        if candidates:ref=re.search('@'+re.escape(max(candidates,key=len)),q)
    chain=re.search(r'([a-zA-Z0-9])\s*链|链\s*([a-zA-Z0-9])',q)
    if target:scope=target
    elif ctx.get('serial_target'):scope=ctx['serial_target']
    elif ref:scope=ref[0]
    elif re.search('刚才选|上次选|之前选|上一(?:个|次)?选区|之前的选区|刚才那[组块部]|上一个选区',q):scope='previous'
    elif chain:scope=chain[1] or chain[2]
    elif re.search('选中|选区|点选|点到|点中|高亮|选的|选着|刚选|选了|我点了|刚点|剩下的|这两个点|这个原子|这俩|按住 Shift',q):scope='selected'
    else:scope=None
    match=re.search(r'(?:保存(?:当前)?选区(?:为|叫)?|(?:选区|选中的(?:原子)?|选中部分)(?:保存为|命名为|起名|存为|叫))\s*@?'+name+r'(?:\s+留着用)?(?:[，,。].*)?$',q)
    if match:return [('save_selection',scope if scope and not ref else 'selected',match[1])]
    match=re.search(r'(恢复|选择|载入|删除|移除)(?:已保存的?)?选区\s*@?'+name+'$',q)
    if match and not re.search('默认|显示|样式|配色',q):
        return [('drop_selection',match[2])] if match[1] in ('删除','移除') else [('restore_selection','@'+match[2])]
    if '恢复' in q and scope in ('previous',) and '样式' not in q:return [('restore_selection',scope)]
    if not scope or ('双链示例' in q and re.search('载入|加载|打开|距离|间距',q)) or ('链' in q and len(re.findall(r'[A-Za-z0-9]\s*链',q))>1):return None
    if '丝带' in q or 'cartoon' in q.lower():return {'answer':'局部样式只支持球棍、球体和线框，已保留现有显示。'}
    if re.search('聚焦|镜头|居中',q) and re.search(r'边距|Å',q):return {'answer':'网页只能使用默认聚焦边距，未改动视角。'}
    plan=[]
    if re.search('多少.*原子|原子数|几个原子|数.*原子|统计.*原子',q):
        if re.search('界面显示|不用工具|直接.*报',q) and scope=='selected':return {'answer':str(ctx['selected'])}
        plan.append(('count_atoms',scope))
        if '总共呢' in q:plan.append(('count_atoms','all'))
    if re.search('聚焦|拉到画面中央|镜头对准|居中',q):plan.append(('focus',scope))
    if re.search('取消隐藏|重新显示|恢复可见',q):plan.append(('show',scope))
    elif '隐藏' in q:plan.append(('hide',scope))
    if '标注' in q:plan.append(('label',scope))
    for pattern,style in [('球棍|sticks','sticks'),('球体|空间填充|spheres','spheres'),('线框|lines','lines'),('默认样式|恢复.*样式','reset')]:
        if re.search(pattern,q,re.I):plan.append(('show_as',scope,style));break
    if re.search('测距|距离|间距|相距|隔多远|量一下|量下',q) and not chain:
        if scope=='selected' and ctx.get('selected')!=2:
            return {'ask':'请恰好选择两个原子。选好后回复“选好了”。','fields':['atoms']}
        if scope!='selected':plan.append(('restore_selection',scope))
        plan.append(('selected_distance',))
    if re.search('染|着色|改色|换个颜色|换色|涂|(?:改|标|变|换)成.*色',q):
        color=re.search('[蓝紫绿粉红黄橙青白]',q.replace(ref[0],'') if ref else q)
        if not color:
            match=re.search(r'(?<![a-zA-Z])(blue|purple|green|pink|red|yellow|orange|cyan|white)(?![a-zA-Z])',q,re.I)
            if match:color=[PALETTE[match[1].lower()]]
        if not color:return {'ask':'请指定颜色，例如蓝色或绿色。','fields':['color']}
        plan.append(('color',scope,color[0]))
        if re.search('检查选区|选区有没有清',q):plan.append(('scene',))
    if plan and scope=='selected' and not ctx.get('selected') and any(x[0]!='count_atoms' for x in plan):
        return {'ask':'请先点选操作对象，选好后回复“选好了”。','fields':['selection']}
    return plan or None


def named_files(q,files):
    # "run.log" must not match "backup_run.log" or "run.log.bak".
    return [f for f in files if re.search(r'(?<![a-zA-Z0-9_.-])'+re.escape(f['name'])+r'(?![a-zA-Z0-9_-]|\.[a-zA-Z0-9])',q)]


def table_plan(q,ctx):
    """Resolve one numeric table and an exact column. Leave multi-file jobs to the existing recipe."""
    files=[f for f in ctx['files'] if f['kind']=='table' and f['backend'] in ('namd','gromacs','charmm','openmm')]
    if re.search('轨迹|跳到|播放|点选原子|聚焦|染色|别查附件|选中.*原子',q):return None
    if re.search('粒子|总质量|质量总和',q):
        xml=[f for f in ctx['files'] if f['kind']=='xml' and f['backend']=='openmm']
        named=named_files(q,xml)
        choices=named or [f for f in xml if f['name']==ctx.get('active_file')] or xml
        if len(choices)!=1 or not named and '.xml' in q.lower():
            return {'ask':'请指定一份已导入的 System XML 文件。','fields':['file']}
        name=choices[0]['name']
        if re.search('总质量|质量总和|质量加起来|质量之和',q):return [('openmm','total_mass_da',name)]
        if re.search('粒子总数|几个粒子|多少个粒子|一共多少粒子',q) and re.search('也算|包含',q):return [('openmm','particles',name)]
        if re.search('零质量|质量为(?:零|0)',q):return [('openmm','zero_mass_particles',name)]
        if re.search('粒子数|粒子总数|几个粒子|多少个?粒子',q):return [('openmm','particles',name)]
        idx=re.search(r'(?:粒子|编号|索引)(?:为|编号|序号)?\s*#?\s*(\d+)',q)
        if idx:return [('openmm','mass',name,int(idx[1]))]
        return {'ask':'请提供从 0 开始的粒子索引。','fields':['index']}
    if not files:return None
    if '密度' in q and re.search('最高温度|温度最高|温峰|峰温|温度峰|最大温度',q):return None
    explicit=named_files(q,ctx['files'])
    if any(f not in files for f in explicit):return None
    subject=q
    for f in explicit:subject=subject.replace(f['name'],' ')
    signal=r'温度|最高温|温峰|峰温|密度|总能|最后一个 TS|最后记录到哪一步|哪一帧|均值|平均|首末|末减首|TEMP|TOTAL|Density|步号|帧号|附件|表格|对应.*(?:帧|步|时间)|时间索引|皮秒|第几帧|时间有多长|saved frame|elapsed time|hottest|logged step'
    if not explicit and ('曲线' in q and ctx.get('curve') or not re.search(signal,subject,re.I)):return None
    if not re.search(signal+r'|极值|最大|最小|峰值|统计|\d+\s*(步|帧|ps|ns)|对应|时长|列名|行数|记录数|多少行|有哪些列|概览',subject,re.I):return None
    unknown=re.findall(r'[A-Za-z0-9_-][\w.-]*\.(?:log|out|xvg|csv)\b',subject,flags=re.I|re.ASCII)
    if unknown:return {'ask':'未找到指定附件，请检查文件名。','fields':['file']}
    chosen=explicit or [f for f in files if f['name']==ctx.get('active_file')] or files
    if len(chosen)!=1:
        return {'ask':'请指定一个附件，直接回复文件名即可。可选文件有 '+'、'.join(f['name'] for f in files),'fields':['file']}
    f=chosen[0]
    cols=f.get('columns') or []
    def action(tool,*args):
        return [(f['backend'],tool,f['name'],*args)]
    def ask_column():
        return {'ask':'请指定唯一的列名。可用列有 '+'、'.join(cols),'fields':['column']}
    if not cols or re.search('有哪些列|列名有哪些|行数|记录数|多少行|概览',subject):return action('table')
    if f['backend']=='gromacs':
        if re.search('首尾相隔|几皮秒|隔了多少 ps|皮秒数|时间有多长|elapsed time',subject,re.I):return action('elapsed_ps')
        if re.search('温峰|最高温|峰温|温度最高|温度曲线上的峰值|peak temperature|maximum-temperature|hottest',subject,re.I) and re.search('帧|frame',subject,re.I):
            return action('peak_frame')
    if f['backend']=='namd' and re.search('末条记录的步号|最后的步号|最后一个 TS|最后记录到哪一步|last logged step',subject,re.I):return action('last_step')
    subject=re.sub(r'(?:保存)?帧(?:号)?\s*(\d+)|(?:saved )?frame\s+(\d+)',lambda m:(m[1] or m[2])+' 帧',subject,flags=re.I)
    subject=re.sub(r'(?:步号|step)\s*(\d+)',r'\1 步',subject,flags=re.I)
    aliases={
        'step':r'ts|step|steps|timestep|step_number',
        'frame':r'(?:saved_)?frame(?:_id|_number)?',
        'time':r'time(?:[_ (]*(?:ps|ns|fs)\)?)?',
        'temperature':r'temp(?:erature)?(?:[_ (]*k\)?)?',
        'density':r'density(?:[_ (].*)?',
        'total':r'total(?:_energy)?',
    }
    def resolve(key):
        matches=[c for c in cols if re.fullmatch(aliases[key],c,re.I)]
        if len(matches)==1:return matches[0]
    def field(text):
        # Prefer an exact header, then user-facing aliases. Do not conflate TEMPAVG and TEMP.
        direct=[c for c in cols if re.search(r'(?<![a-zA-Z0-9_])'+re.escape(c)+r'(?![a-zA-Z0-9_])',text,re.I)]
        if direct:return direct[0] if len(direct)==1 else None
        for pattern,key in [(r'温度|最高温|温峰|峰温|temperature|\btemp\b','temperature'),('密度|density','density'),
                            ('总能|total','total'),('步号|步数|哪一步|第几步|多少步|步长|step','step'),
                            ('帧号|哪一帧|第几帧|多少帧|保存帧|frame','frame'),('时间|时长|几秒|多少皮秒','time')]:
            if re.search(pattern,text,re.I):return resolve(key)
    interval=re.search(r'第?\s*(-?\d+(?:\.\d+)?)\s*(步|帧|ps|ns)?\s*(?:至|到|~|～|–|-)\s*(-?\d+(?:\.\d+)?)\s*(步|帧|ps|ns)',subject,re.I)
    point=re.search(r'第?\s*(-?\d+(?:\.\d+)?)\s*(步|帧|ps|ns)',subject,re.I)
    if interval or point:
        m=interval or point
        label=m[4] if interval else m[2]
        axis=resolve({'步':'step','帧':'frame'}.get(label,'time'))
        if not axis:return {'answer':'该附件缺少唯一的匹配列，未猜测步号、帧号或时间。'}
        if interval and m[2] and m[2].lower()!=label.lower():return {'answer':'区间两端单位不同，未换算。'}
        if label.lower() in ('ps','ns'):
            units=f.get('units') or []
            if len(units)<=cols.index(axis) or units[cols.index(axis)]!=label.lower():
                return {'answer':'时间列的单位缺失或与指令不同，未换算。'}
        dest=field(subject[:m.start()]+' '+subject[m.end():])
        if not dest:return ask_column()
        if interval:
            if axis!=cols[0]:return {'answer':'区间统计目前只支持首列 '+cols[0]+'。'}
            return action('range_stats',dest,float(m[1]),float(m[3]))
        return action('lookup',axis,float(m[1]),dest)
    dest=field(subject)
    if not dest:
        if re.fullmatch(r'[\s的，。]*(?:查看|读取)?[\s的，。]*统计[。 ]*',subject):return action('table')
        return ask_column()
    if re.search('最高|峰值|峰温|温峰|最大|peak temperature',subject) and not re.search('最低|最小|统计|均值|平均',subject) and dest!=cols[0]:
        return action('peak_step',dest)
    return action('column_stats',dest)


def join_actions(q,ctx,call):
    """Use actual receipts for the second lookup. No invented frame/time mapping."""
    if not re.search('帧|frame',q,re.I):return False
    files=named_files(q,ctx['files'])
    if len(files)!=2:return False
    sources={f['backend']:f for f in files if f['kind']=='table'}
    if set(sources)!={'gromacs','namd'}:return False
    log,curve=sources['namd']['name'],sources['gromacs']
    cols={c.lower():c for c in curve.get('columns',[])}
    step_col=cols.get('step')
    frame_col=cols.get('frame') or cols.get('saved_frame')
    match=re.search(r'(\d+)\s*帧|frame\s+(\d+)',q,re.I)
    peak=re.search('最高|峰|最大|peak|hottest|maximum',q,re.I)
    last=re.search('末条日志|最后一步|末步|last step|final logged step',q,re.I)
    if not frame_col or not (last or peak or match and re.search(r'TEMP|温度|TOTAL',q,re.I)):return False
    if match and step_col:
        frame=int(match[1] or match[2])
        point=yield from call('gromacs','lookup',curve['name'],frame_col,frame,step_col)
        metric='TEMPAVG' if 'tempavg' in q.lower() else 'TOTAL' if 'total' in q.lower() else 'TEMP'
        yield from call('namd','at_time',log,point['value'],metric)
        return True
    if not last and (not peak or not re.search('温|TEMP|hottest',q,re.I)):return False
    if not step_col and not ctx['step_ps']:
        yield {'ask':'索引没有步号列，请在数据栏填好真实步长（ps/步），再回复“填好了”。','fields':['step_ps']}
        return True
    if last:
        step=yield from call('namd','last_step',log)
    else:
        peak=yield from call('namd','peak_step',log,'TEMP')
        step=peak['x']
    if step_col:
        point=yield from call('gromacs','lookup',curve['name'],step_col,step,frame_col)
    else:
        point=yield from call('gromacs','at_time',curve['name'],step*ctx['step_ps'],frame_col)
    if re.search('切过去|跳转|跳到|切换到|定位到',q):
        frame=point['value']
        if not ctx['frames'] or frame!=int(frame) or not 1<=frame<=ctx['frames']:
            raise ValueError('保存帧号不在当前轨迹范围内，未切换帧。')
        yield from call('vmd','frame',int(frame))
    return True
