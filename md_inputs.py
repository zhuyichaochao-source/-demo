"""Data-only imports for locally prepared, classical MD input sets.

The frontend submits bytes, never host paths. Config files are parsed into
data and regenerated. No uploaded script is passed to a shell, Tcl or Python.
"""
import base64
import binascii
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from md_engines import ENGINES

MAX_BYTES = 24_000_000
MAX_FILES = 40
MAX_ATOMS = 30000
MAX_STEPS = 1_000_000
MAX_POINTS = 1_700_000
EXT = {'pdb','ent','gro','crd','psf','namd','conf','prm','par','inp','rtf','mdp','itp','top','tpr','ndx','xml','json'}
ENGINE_HINTS = {'namd':'NAMD', 'conf':'NAMD', 'mdp':'GROMACS', 'top':'GROMACS',
                'tpr':'GROMACS', 'rtf':'CHARMM','xml':'OpenMM'}
# A bare .inp can also be a parameters file for NAMD.
SUPPORTED = {
    'NAMD': 'PSF、PDB、PRM，可加 .namd 或 .conf',
    'CHARMM': 'PSF、PDB 或 CRD、PRM，可加 RTF 和 .inp',
    'GROMACS': 'TPR，或 MDP、TOP、GRO / PDB 及所需的 ITP',
    'OpenMM': 'System XML 和 PDB，可加运行参数 JSON'
}


def require(ok, text):
    if not ok:
        raise ValueError(text)


def numeric(value, name, low, high, integer=False):
    try:
        if isinstance(value, bool):
            raise ValueError()
        x = float(value)
        if not (math.isfinite(x) and low <= x <= high) or (integer and not x.is_integer()):
            raise ValueError()
        return int(x) if integer else x
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f'{name}应在 {low} 至 {high} 之间。') from None


def suffix(name):
    return name.rsplit('.',1)[-1].lower()


def valid_name(name):
    return (isinstance(name, str) and 1 <= len(name) <= 165 and name[0] not in '.-' and
            not re.search(r'[\x00-\x1f\x7f/\\:]',name) and suffix(name) in EXT)


def decode_files(items):
    require(isinstance(items,list) and 1<=len(items)<=MAX_FILES, f'一次可选择 1 至 {MAX_FILES} 个文件。')
    files = {}
    total = 0
    for item in items:
        require(isinstance(item,dict) and set(item)=={'name','data'}, '文件字段错误。')
        name, data = item['name'], item['data']
        require(valid_name(name), '文件名或格式不支持。请上传数据文件，不支持运行 Python、Shell、Tcl 等脚本。')
        require(name.lower() not in files, '文件重名，请移除重复项。')
        require(isinstance(data,str) and 0<len(data)<=MAX_BYTES*4//3+4, '文件为空或过大。')
        try:
            content=base64.b64decode(data,validate=True)
        except (ValueError,binascii.Error):
            raise ValueError('上传的文件编码不正确。') from None
        total += len(content)
        require(total<=MAX_BYTES,'输入文件合计不能超过 24 MB。')
        files[name.lower()] = content
    return files


def text(raw):
    try:
        value=raw.decode('utf-8-sig')
    except UnicodeError:
        raise ValueError('请使用 UTF-8 纯文本输入。') from None
    require('\x00' not in value, '文本中含有无效字符。')
    return value.replace('\r\n','\n').replace('\r','\n')


def one(files, exts, label, required=True):
    matches=[n for n in files if suffix(n) in exts.split()]
    require(len(matches)<=1, f'有多份{label}，请只选一个体系。')
    if not matches:
        require(not required, f'缺少{label}（{exts.upper()}）。')
        return None
    return matches[0]


def selected(files, ref):
    # References can resolve only to explicitly selected content by basename.
    require(isinstance(ref,str) and ref and not ref.startswith(('/', '\\')) and
            '..' not in re.split(r'[/\\]',ref) and ':' not in ref, '文件引用不能使用绝对路径或上级目录。')
    name=re.split(r'[/\\]',ref)[-1].lower()
    require(name in files, '请同时上传配置引用的 '+name[:100]+'。')
    return name


def coords_pdb(value):
    rows=[line[:80] for line in value.splitlines() if line.startswith(('ATOM  ','HETATM'))]
    require(1<=len(rows)<=MAX_ATOMS and len(re.findall(r'(?m)^MODEL\b',value))<=1,
            f'需要单帧 PDB，原子数为 1 至 {MAX_ATOMS}。')
    xyz=[]
    for i,line in enumerate(rows,1):
        require(len(line)>=54 and line.isascii(),f'PDB 第 {i} 个原子格式不完整。')
        xyz.append([numeric(line[k:k+8],f'第 {i} 个原子的坐标',-999.999,9999.999) for k in (30,38,46)])
    first=next((x[:80] for x in value.splitlines() if x.startswith('CRYST1')),None)
    clean=([first] if first else [])+rows+['END']
    return '\n'.join(clean)+'\n',xyz


def psf_atoms(value):
    lines=value.splitlines()
    require(lines and lines[0].strip().startswith('PSF'),'需要文本 PSF 拓扑文件。')
    offset=next((i for i,l in enumerate(lines) if '!NATOM' in l),None)
    require(offset is not None,'PSF 中缺少 !NATOM。')
    n=numeric(lines[offset].split()[0],'PSF 原子数',1,MAX_ATOMS,True)
    result=[]
    for i,l in enumerate(lines[offset+1:offset+1+n],1):
        v=l.split()
        require(len(v)>=8 and v[0]==str(i),'PSF 原子记录缺失或顺序错误。')
        require(all(re.fullmatch(r'[-A-Za-z0-9_+*.\x27]{1,12}',s) for s in v[1:6]),
                'PSF 中有无法识别的原子名或类型。')
        numeric(v[6],'原子电荷',-100,100)
        numeric(v[7],'原子质量',0,10000)
        result.append(v)
    require(len(result)==n,'PSF 缺少原子记录。')
    return result


def topology(files, coord_name, psf_name):
    raw=text(files[coord_name])
    identities=psf_atoms(text(files[psf_name])) if psf_name else None
    if suffix(coord_name)=='crd':
        require(identities,'读取 CRD 还需匹配的 PSF。')
        data=[l.split() for l in raw.splitlines() if l.strip() and not l.lstrip().startswith('*')]
        require(len(data)==len(identities)+1 and data[0][0]==str(len(identities)), 'CRD 原子数与 PSF 不一致。')
        rows=[]
        for i,v in enumerate(data[1:],1):
            require(len(v)>=7 and v[0]==str(i),'CRD 原子记录无效。')
            x,y,z=[numeric(x,'CRD 坐标',-999.999,9999.999) for x in v[4:7]]
            res=numeric(v[1],'CRD 残基编号',0,9999,True)
            rows.append(f'ATOM  {i:5d} {v[3]:<4.4s} {v[2]:>3.3s} A{res:4d}    {x:8.3f}{y:8.3f}{z:8.3f}  1.00  0.00')
        raw='\n'.join(rows)
    pdb,xyz=coords_pdb(raw)
    if identities:
        require(len(xyz)==len(identities), f'坐标有 {len(xyz)} 个原子，PSF 有 {len(identities)} 个，请核对体系。')
        names=[l[12:16].strip() for l in pdb.splitlines() if l.startswith(('ATOM  ','HETATM'))]
        for i,(name,ident) in enumerate(zip(names,identities),1):
            require(name.upper()==ident[4].upper(), f'第 {i} 个原子名称与 PSF 不同，请核对原子顺序。')
    return pdb,xyz,identities


def pdb_cell(pdb):
    if not pdb.startswith('CRYST1'):
        return None
    row=pdb.splitlines()[0]
    try:
        sides=[float(row[j:j+9]) for j in (6,15,24)]
        angles=[float(row[j:j+7]) for j in (33,40,47)]
    except ValueError:
        raise ValueError('PDB 的 CRYST1 格式有误。') from None
    if max(sides)<=1.01:
        return None
    require(all(abs(a-90)<.01 for a in angles),'当前 PDB 晶胞入口支持正交盒。')
    return [numeric(x,'周期盒边长',1,10000) for x in sides]


def physical(plan,settings):
    require(isinstance(settings,dict) and set(settings)<={'steps','temperature','timestepFs'},'输入设置项不支持。')
    if plan.get('locked'):
        require(not settings,'TPR 使用文件中已编译的设置。')
    plan['steps']=numeric(settings.get('steps',plan.get('steps',1000)),'模拟步数',1,MAX_STEPS,True)
    plan['timestepFs']=numeric(settings.get('timestepFs',plan.get('timestepFs',1.0)),'步长（fs）',.001,10)
    if plan.get('temperature',True) is None:
        require('temperature' not in settings,'该体系的温度由输入文件控制。')
    else:
        plan['temperature']=numeric(settings.get('temperature',plan.get('temperature',300)),'温度（K）',.01,10000)
    count=plan['atoms']
    maxframes=min(100,MAX_POINTS//count-1)
    if not plan.get('stride'):
        snapshots=next(i for i in range(maxframes,0,-1) if plan['steps']%i==0)
        if snapshots<10 and plan['steps']<=min(1000,MAX_POINTS//count-1):
            snapshots=plan['steps']
        plan['stride']=plan['steps']//snapshots
    return plan


def public(plan):
    fields=('engine','system','mode','atoms','steps','timestepFs','temperature','stride','locked','notes')
    return {k:plan[k] for k in fields if k in plan}


def logical(text_value, comment, continuation):
    hold=''
    for raw in text_value.splitlines():
        line=raw.split(comment,1)[0].strip()
        if not line:continue
        if line.endswith(continuation):
            hold+=line[:-1]+' '
            continue
        yield (hold+line).strip()
        hold=''
    require(not hold,'配置最后一行不完整。')


def boolean(s, label):
    require(str(s).lower() in ('true','on','yes','1','false','off','no','0'), label+' 需要 on 或 off。')
    return str(s).lower() in ('true','on','yes','1')


def namd_config(src):
    import shlex
    variables={}
    cfg={'parameters':[]}
    for l in logical(src,'#','\\'):
        require(len(l)<=1000 and not re.search(r'[;\[\]{}]',re.sub(r'\$\{(\w+)\}',r'$\1',l)), 'NAMD 仅支持声明式参数与简单 set 变量，不执行 Tcl 控制流。')
        def substitute(m):
            name=m[1] or m[2]
            require(name in variables,'未定义的 NAMD 变量 '+name+'。')
            return variables[name]
        line=re.sub(r'\$\{(\w+)\}|\$(\w+)',substitute,l)
        require(len(line)<=1024,'NAMD 参数过长。')
        tokens=shlex.split(line)
        require(len(tokens)>1,'NAMD 参数缺少值。')
        key=tokens[0].lower()
        if key=='nonbondedfrequency':key='nonbondedfreq'
        if key=='1-4scaling':key='onefourscaling'
        if key=='set':
            require(len(tokens)==3 and re.fullmatch(r'\w+',tokens[1]),'仅支持 set 名称 值。')
            variables[tokens[1]]=tokens[2];continue
        value=' '.join(tokens[1:])
        if key in ('parameters','parameter'):
            cfg['parameters'].append(value);continue
        if key in ('outputname','dcdfreq','dcdfile','outputenergies','outputtiming','xstfreq','xstfile',
                   'restartfreq','restartname','binaryrestart','binaryoutput','restartsave','outputpressure',
                   'outputmomenta','outputpairlists','veldcdfile','veldcdfreq','outputbonds'):
            continue
        require(key not in cfg,'NAMD 配置重复或包含多个运行段：'+key)
        cfg[key]=value
    return cfg


def _numbers(value,label,n=3):
    parts=value.split()
    require(len(parts)==n,label+' 的数值数量错误。')
    return [numeric(x,label,-1e5,1e5) for x in parts]


def namd(files):
    conf=one(files,'namd conf','NAMD 配置',False)
    cfg=namd_config(text(files[conf])) if conf else {'parameters':[]}
    def locate(key,ext):
        ref=cfg.pop(key,None)
        return selected(files,ref) if ref else one(files,ext,key)
    psf=locate('structure','psf')
    xyz=locate('coordinates','pdb ent')
    params=[selected(files,name) for name in cfg.pop('parameters')] or [n for n in files if suffix(n) in ('prm','par','inp')]
    require(params,'请添加 NAMD 力场参数文件 PRM 或 PAR。')
    require(set(files)==set([psf,xyz,*params]+([conf] if conf else [])), '有未引用的文件，请只选本次计算的拓扑、坐标、参数和配置。')
    require(suffix(psf)=='psf' and suffix(xyz) in ('pdb','ent') and all(suffix(x) in ('prm','par','inp') for x in params),'NAMD 引用的文件类型不匹配。')
    pdb,points,_=topology(files,xyz,psf)
    settings={}
    if conf:
        require('run' in cfg or 'numsteps' in cfg,'NAMD 配置缺少 run 或 numsteps。')
    require(not ('run' in cfg and 'numsteps' in cfg),'请只使用 run 或 numsteps 的一种。')
    settings['steps']=cfg.pop('run',cfg.get('numsteps',1000))
    cfg.pop('numsteps',None)
    settings['timestepFs']=cfg.pop('timestep',1)
    temp=cfg.pop('temperature',cfg.get('langevintemp',300))
    settings['temperature']=cfg.pop('langevintemp',temp)
    require(numeric(temp,'初温',.01,10000)==numeric(settings['temperature'],'目标温度',.01,10000),
            '此入口目前支持初温与目标温度相同的单段模拟。')
    require(numeric(cfg.pop('firsttimestep',0),'起始步号',0,0,True)==0, '需要从第 0 步开始的配置。')
    require(boolean(cfg.pop('paratypecharmm','on'),'paraTypeCharmm'),'需要 CHARMM 格式的力场参数。')
    vectors=[]
    for i in range(1,4):
        key='cellbasisvector'+str(i)
        if key in cfg:vectors.append(_numbers(cfg.pop(key),key))
    if not vectors and not conf:
        dims=pdb_cell(pdb)
        if dims:vectors=[[dims[a] if a==b else 0 for a in range(3)] for b in range(3)]
    require(len(vectors) in (0,3),'请提供完整的三条 cellBasisVector。')
    if vectors:
        for i,v in enumerate(vectors,1):settings['cellBasisVector'+str(i)]=' '.join(map(str,v))
        settings['cellOrigin']=' '.join(map(str,_numbers(cfg.pop('cellorigin','0 0 0'),'cellOrigin')))
    for key in ('langevin','langevinhydrogen','pme','switching','wrapall','wrapwater','wrapnearest',
                'usegrouppressure','zeromomentum','commotion','useflexiblecell',
                'useconstantarea','vdwforceswitching','rigiddie',
                'fixedatoms','langevinpiston','useconstantratio'):
        if key in cfg:
            flag=boolean(cfg.pop(key),key)
            if key=='fixedatoms':require(not flag,'当前入口不支持固定原子文件。')
            settings[key]='on' if flag else 'off'
    settings.setdefault('langevin','off' if conf else 'on')
    if settings.get('pme')=='on':require(vectors,'PME 需要三条周期盒向量。')
    numeric_keys={'cutoff':(.1,100),'switchdist':(0,100),'pairlistdist':(.1,200),
                  'langevindamping':(0,1000),'onefourscaling':(0,100),'dielectric':(.01,1000),
                  'margin':(0,50),'pmegridspacing':(.05,100),'pmetolerance':(1e-12,1),
                  'rigidtolerance':(1e-12,1),'langevinpistontarget':(-1e5,1e5),
                  'langevinpistonperiod':(.1,1e6),'langevinpistondecay':(.1,1e6),
                  'langevinpistontemp':(.01,10000)}
    int_keys={'seed':(1,2147483646),'stepspercycle':(1,1000),'nonbondedfreq':(1,100),
              'fullelectfrequency':(1,1000),'rigiditerations':(1,10000),'pmeinterporder':(3,10),
              'pmegridsizex':(2,512),'pmegridsizey':(2,512),'pmegridsizez':(2,512)}
    for k,(lo,hi) in {**numeric_keys,**int_keys}.items():
        if k in cfg:settings[k]=numeric(cfg.pop(k),k,lo,hi,k in int_keys)
    for k,choices in {'exclude':('none','1-2','1-3','1-4','scaled1-4'),
                      'rigidbonds':('none','water','all'),'watermodel':('tip3','tip4','swm4')}.items():
        if k in cfg:
            val=cfg.pop(k).lower()
            require(val in choices,'不支持 '+k+' 的设置。')
            settings[k]=val
    if cfg:raise ValueError('不支持的 NAMD 指令 '+', '.join(list(cfg)[:4])+'。请使用单段声明式配置。')
    if not conf and vectors:
        settings['cutoff']=min(12.,.375*min(math.hypot(*v) for v in vectors))
    settings.setdefault('cutoff',12)
    settings.setdefault('exclude','scaled1-4')
    if settings['exclude']=='scaled1-4':settings.setdefault('onefourscaling',1.0)
    settings.setdefault('switching','on')
    settings.setdefault('pairlistdist',settings['cutoff']+2)
    if settings['langevin']=='on':settings.setdefault('langevindamping',1)
    require(settings['pairlistdist']>=settings['cutoff'],'pairlistdist 必须不小于 cutoff。')
    if settings.get('switching')=='on':
        settings.setdefault('switchdist',settings['cutoff']*.85)
        require(settings['switchdist']<settings['cutoff'],'switchdist 必须小于 cutoff。')
    if settings.get('pme')=='on' and 'pmegridsizex' not in settings:settings.setdefault('pmegridspacing',1.)
    return dict(mode='NAMD · PSF + PDB',system=xyz,pdb=pdb,atoms=len(points),psf=psf,params=params,
                steps=settings.pop('steps'),timestepFs=settings.pop('timestepFs'),
                temperature=settings.pop('temperature'),options=settings,
                notes=('使用上传的坐标、拓扑与参数。输出位置和采样间隔由 BioDesk 管理。' if conf else
                       f"无配置文件，采用 Langevin、scaled1-4、1-4 缩放 1、截断 {settings['cutoff']:g} Å。可上传 .namd 自行指定。"))


def openmm(files):
    xml=one(files,'xml','OpenMM System XML')
    coord=one(files,'pdb ent','PDB 坐标')
    config=one(files,'json','运行参数 JSON',False)
    require(len(files)==2+bool(config),'OpenMM 请同时选择 System XML、PDB 和可选的参数 JSON。')
    raw=text(files[xml])
    require(not re.search(r'<!DOCTYPE|<!ENTITY',raw,re.I),'System XML 不接受文档类型和外部实体。')
    try:
        system=ET.fromstring(raw)
    except ET.ParseError:
        raise ValueError('System XML 格式有误。') from None
    require(system.tag=='System' and system.get('type','System')=='System','需要序列化的 OpenMM System XML。State XML 只保存状态，不能单独定义力场。')
    allowed={'NonbondedForce','HarmonicBondForce','HarmonicAngleForce','PeriodicTorsionForce','RBTorsionForce',
             'CMMotionRemover','CMAPTorsionForce','GBSAOBCForce'}
    forces=system.findall('./Forces/Force')
    require(0<len(forces)<=128,'System XML 需要有力场。')
    for f in forces:
        require(f.get('type') in allowed, '当前 OpenMM 入口未支持 '+str(f.get('type','未知力场'))[:60]+'。')
    require(len(system.findall('.//Force'))==len(forces),'不支持嵌套的自定义力场。')
    pdb,points=coords_pdb(text(files[coord]))
    count=len(system.findall('./Particles/Particle'))
    require(count==len(points),f'System 有 {count} 个粒子，PDB 有 {len(points)} 个原子。')
    params={}
    if config:
        try:params=json.loads(text(files[config]))
        except ValueError:raise ValueError('运行参数 JSON 格式无效。') from None
        require(isinstance(params,dict) and set(params)<={'steps','temperature','timestepFs','timestep_fs','friction'},
                'OpenMM 参数只接受 steps、temperature、timestep_fs 和 friction。')
    return dict(mode='OpenMM · System XML',system=coord,pdb=pdb,atoms=count,xml=xml,steps=params.get('steps',1000),
                timestepFs=params.get('timestepFs',params.get('timestep_fs',1.0)),temperature=params.get('temperature',300),
                friction=numeric(params.get('friction',1),'摩擦系数',.001,1000),notes='直接使用 XML 中的力场和 PDB 初始坐标。使用 LangevinMiddle 积分器。')


def charmm(files):
    psf=one(files,'psf','PSF 拓扑',False)
    rtf=one(files,'rtf','RTF 拓扑',False)
    inp=one(files,'inp','CHARMM 配置',False)
    coord=one(files,'pdb ent crd','坐标')
    params=[n for n in files if suffix(n) in ('prm','par')]
    require(params,'请添加 CHARMM 参数文件 PRM 或 PAR。')
    require(set(files)==set(filter(None,[psf,rtf,inp,coord,*params])),'请只选择 CHARMM 输入数据。')
    pdb,points,identities=topology(files,coord,psf)
    settings={'temperature':300,'timestepFs':1.0,'steps':1000}
    cell=pdb_cell(pdb)
    cutoff=min(12.,min(cell)*.4) if cell else 12.
    switch=max(.5,cutoff-1.5)
    distance=cutoff+1.5
    damping=1.
    inline=sequence=None
    if inp:
        script=text(files[inp])
        block=re.search(r'(?ims)^\s*read\s+rtf\s+card\s*$\s*(.*?)^\s*end\s*$',script)
        if block:
            require(not rtf,'提供了内嵌和独立两套 RTF。')
            inline=block[1].strip()+'\nEND\n'
            require(all(re.match(r'(?i)^(?:\*|!|\d+\s+\d+|MASS|DEFA|AUTO|RESI|GROUP|ATOM|END)',l.strip())
                        for l in inline.splitlines() if l.strip()),'复杂的内嵌拓扑请改用独立 RTF 和 PSF。')
            script=script[:block.start()]+'\n'+script[block.end():]
        dyn=None
        for line in logical(script,'!','-'):
            if line.startswith('*'):continue
            bits=line.lower().split()
            cmd=bits[0]
            if cmd=='read' and len(bits)>=3:
                kind=bits[1]
                if kind.startswith('sequ'):
                    require(len(bits)==4 and re.fullmatch('[a-z0-9_]{1,4}',bits[2]),'需要 PSF 或简单的 read sequence 段。')
                    sequence=(bits[2],numeric(bits[3],'残基数',1,MAX_ATOMS,True))
                elif kind in ('psf','rtf','para','param','coor'):
                    require('name' in bits and bits.index('name')+1<len(bits),'只读取显式列名的数据文件。')
                    target=selected(files,bits[bits.index('name')+1])
                    ref={'psf':[psf],'rtf':[rtf],'para':params,'param':params,'coor':[coord]}[kind]
                    require(target in ref,'请核对 CHARMM 输入中引用的文件。')
                    if kind.startswith('para') and len(params)>1:
                        params.remove(target);params.append(target)
                else:raise ValueError('不支持 CHARMM read '+kind+'。')
            elif cmd.startswith('gene'):
                require(not psf and sequence and len(bits)>1 and re.fullmatch('[a-z0-9_]{1,4}',bits[1]),
                        '请改用已准备的 PSF 与坐标。')
            elif cmd=='crystal' and 'define' in bits:
                require(len(bits)==9 and bits[2] in ('cubic','orthorhombic','ortho') and
                        all(float(a)==90 for a in bits[6:]),'仅支持简单的正交周期盒。')
                cell=[numeric(x,'边长',1,1e4) for x in bits[3:6]]
            elif cmd=='energy':
                for token in ('cutnb','ctofnb','ctonnb'):
                    if token in bits:
                        idx=bits.index(token)+1
                        require(idx<len(bits),'缺少 CHARMM 截断距离。')
                        val=numeric(bits[idx],token,.01,200)
                        if token=='cutnb':distance=val
                        elif token=='ctofnb':cutoff=val
                        else:switch=val
                require(not any(k in bits for k in ('ewald','pmewald','pme','rdie','vshift')),'不支持该 CHARMM 静电或截断设置。')
            elif cmd=='scalar' and bits[1:3]==['fbeta','set'] and len(bits)>3:
                damping=numeric(bits[3],'FBETA',.0001,1e4)
            elif cmd.startswith('dyna'):
                require(not dyn and 'leap' in bits and ('langevin' in bits or 'lang' in bits)
                        and ('start' in bits or 'strt' in bits),'CHARMM 入口支持单段 LEAP Langevin START 配置。')
                dyn=bits
                def read_value(key,default):
                    if key not in bits:return default
                    require(bits.index(key)+1<len(bits),'缺少 CHARMM 动力学参数。')
                    return bits[bits.index(key)+1]
                settings['steps']=read_value('nstep',None)
                settings['timestepFs']=numeric(read_value('timestep',None),'时间步长（ps）',1e-6,.01)*1000
                t=numeric(read_value('tbath',read_value('finalt',None)),'TBATH',.01,10000)
                require(all(float(read_value(k,t))==t for k in ('firstt','finalt')),'当前支持固定热浴温度。')
                settings['temperature']=t
            elif (cmd=='crystal' and 'build' in bits) or (cmd=='image' and 'byres' in bits):
                continue
            elif cmd in ('open','close','stop','title'):
                require(cmd!='open' or 'write' in bits,'输入文件请使用 read ... name 文件名。')
            else:
                raise ValueError('不支持的 CHARMM 指令 '+cmd[:40]+'。可只上传 PSF、坐标与参数数据。')
        require(dyn,'配置中没有可识别的单段动力学计算。')
    if not psf:
        require(sequence and (inline or rtf) and len(points)==sequence[1],
                '请提供 PSF。无 PSF 的输入只支持带单原子残基定义的 read sequence。')
        topo=inline or text(files[rtf])
        require(len(re.findall(r'(?mi)^\s*atom\s+',topo))==1 and
                re.search(r'(?mi)^\s*resi\s+'+re.escape(sequence[0])+r'\s+',topo),'请提供已准备好的 PSF 拓扑。')
    else:
        require(not sequence,'请只保留 PSF 或 read sequence 中的一种拓扑来源。')
        if not (rtf or inline):
            masses={}
            for atom in identities:
                typ=atom[5]
                require(not typ.isdigit() and re.fullmatch(r'[A-Za-z0-9_+\-*]{1,8}',typ),'数字类型的 PSF 需要配套 RTF。')
                mass=float(atom[7])
                require(typ not in masses or masses[typ]==mass, '同一类型有多个质量，需提供对应 RTF。')
                masses[typ]=mass
            inline='* Atom types from the uploaded PSF\n*\n36 1\n'+'\n'.join(
                f'MASS {i} {typ} {mass:.8f}' for i,(typ,mass) in enumerate(masses.items(),1))+'\nDEFA FIRS NONE LAST NONE\nAUTO ANGLES DIHEDRALS\nEND\n'
    require(0<switch<cutoff<distance,'需要 CTONNB < CTOFNB < CUTNB。')
    require(not cell or min(cell)>cutoff*2,'边长过小，请核对周期盒和截断距离。')
    return dict(mode='CHARMM · LEAP Langevin',system=coord,pdb=pdb,atoms=len(points),psf=psf,rtf=rtf,
                inline=inline,sequence=sequence,params=params,cell=cell,cutoff=cutoff,switch=switch,
                distance=distance,damping=damping,**settings,
                notes='读取拓扑、坐标和参数，使用 LEAP Langevin 与 VSWITCH。输出及随机种子由 BioDesk 管理。')


def gmx_topology(files, root):
    """Make an isolated, flat include graph. Never look up a local GROMACS library."""
    aliases={root:'system.top'}
    parts={}
    stack=set()
    cost={}
    def render(name):
        require(name not in stack, 'TOP 或 ITP 文件包含循环引用。')
        if name in cost:
            return cost[name]
        stack.add(name)
        lines=[]
        size=len(files[name])
        for raw in text(files[name]).splitlines():
            line=raw.split(';',1)[0].strip()
            if not line:continue
            require(not line.endswith('\\') and len(line)<4096, '请将 TOP / ITP 的每条数据写在一行。')
            if line.startswith('#'):
                inc=re.fullmatch(r'#\s*include\s*(?:"([^"]+)"|<([^>]+)>)',line)
                if inc:
                    dep=selected(files,inc[1] or inc[2])
                    require(suffix(dep)=='itp','拓扑中只允许引用本次上传的 ITP 文件。')
                    aliases.setdefault(dep,'part%d.itp'%len(aliases))
                    size+=render(dep)
                    require(size<=MAX_BYTES*2,'拓扑包含的重复数据过多。')
                    line='#include "'+aliases[dep]+'"'
                else:
                    require(re.match(r'^#\s*(?:define|ifdef|ifndef|undef|else|endif)\b',line)
                            and not re.search(r'[<>"\\/]',line),'只支持本地 ITP 与简单的拓扑条件定义。')
            else:
                require('#' not in line and '\\' not in line, '无效的 TOP / ITP 数据。')
            lines.append(line)
        stack.remove(name)
        parts[aliases[name]]='\n'.join(lines)+'\n'
        cost[name]=size
        return size
    render(root)
    require(all(n in aliases for n in files if suffix(n)=='itp'),'上传的 ITP 没有被拓扑引用，请核对文件。')
    return parts


def _gmx_tpr(files, name, exe):
    # Inspect before queuing. Read just the header portion of the dump.
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        (folder/'input.tpr').write_bytes(files[name])
        env={k:v for k,v in os.environ.items() if not k.startswith('BIODESK_')}
        with (folder/'dump.txt').open('w+b') as out:
            try:
                code=subprocess.run([exe,'dump','-s','input.tpr'],stdout=out,stderr=subprocess.DEVNULL,
                        stdin=subprocess.DEVNULL,cwd=folder,timeout=12,env=env).returncode
            except (OSError,subprocess.TimeoutExpired):
                raise ValueError('本机 GROMACS 无法解析此 TPR，请使用 MDP、TOP 和坐标。') from None
            require(code==0,'TPR 格式或版本不兼容，请使用 MDP、TOP 和坐标。')
            out.seek(0)
            dump=out.read(160000).decode('utf-8','replace')
    info={k.lower():v.strip() for k,v in re.findall(r'(?m)^[ \t]*([\w-]+)[ \t]*=[ \t]*([^\n]*)',dump)}
    require(info.get('integrator') in ('md','md-vv','md-vv-avek','sd','bd'),'需要已编译的经典动力学 TPR。')
    require(not re.search(r'(?im)^\s*(?:active|qmmm|interactiveMD)\s*=\s*(?:true|yes|1)\s*$',dump),
            '此 TPR 启用了外部组件或交互模式，请改用普通经典动力学输入。')
    count=numeric(info.get('natoms'),'TPR 原子数',1,MAX_ATOMS,True)
    steps=numeric(info.get('nsteps'),'TPR 步数',1,MAX_STEPS,True)
    numeric(info.get('init-step'),'初始步号',0,0)
    numeric(info.get('tinit'),'初始时间',0,0)
    freq=[numeric(info.get(k,0),k,0,2147483647,True) for k in ('nstenergy','nstxout-compressed','nstxout','nstvout','nstfout')]
    energy,xtc,trr=freq[:3]
    require(energy>0 and (xtc or trr),'TPR 需要同时输出能量与轨迹。可改用 MDP、TOP 和坐标。')
    require(sum((steps//x+1)*count for x in freq[1:] if x)<MAX_POINTS*8 and steps//energy<=100000,
            '该 TPR 输出过密，请改用 MDP 输入或降低写出频率。')
    gap=xtc or trr
    base=math.lcm(energy,gap)
    require(steps%base==0,'TPR 末步需同时写入能量和坐标。也可改用 MDP、TOP 和坐标。')
    frames=next(i for i in range(min(100,MAX_POINTS//count-1),0,-1) if steps//base%i==0)
    stride=steps//frames
    value=info.get('ensemble-temperature')
    temp=float(value) if value and re.fullmatch(r'[0-9.Ee+-]+',value) and float(value)>0 else None
    return dict(mode='GROMACS · TPR',system=name,atoms=count,locked=True,steps=steps,tpr=name,
                timestepFs=numeric(info.get('dt'),'dt',1e-6,.01)*1000,temperature=temp,stride=stride,
                trajectory='xtc' if xtc else 'trr',skip=stride//gap,
                notes='按 TPR 编译设置运行。保留原轨迹，网页和 DCD 按能量与轨迹共同的时间点采样。')


def gromacs(files,exe):
    tpr=one(files,'tpr','TPR',False)
    if tpr:
        require(len(files)==1,'请单独选择 TPR，或选择 MDP、TOP 和坐标。')
        return _gmx_tpr(files,tpr,exe)
    mdp=one(files,'mdp','MDP 参数')
    top=one(files,'top','TOP 拓扑')
    coord=one(files,'gro pdb ent','GRO 或 PDB 坐标')
    ndx=one(files,'ndx','NDX 索引',False)
    require(all(n in (mdp,top,coord,ndx) or suffix(n)=='itp' for n in files), '有额外的文件，请只选一套 GROMACS 输入。')
    if suffix(coord)=='gro':
        rows=text(files[coord]).strip('\n').splitlines()
        count=numeric(rows[1] if len(rows)>1 else None,'GRO 原子数',1,MAX_ATOMS,True)
        require(len(rows)==count+3 and all(len(l)>=40 for l in rows[2:-1]), 'GRO 原子记录不足或包含多帧。')
        pdb=None
    else:
        pdb,points=coords_pdb(text(files[coord]))
        count=len(points)
    options={}
    for line in text(files[mdp]).splitlines():
        content=line.split(';',1)[0].strip()
        if not content:continue
        require('=' in content and len(content)<=4096,'MDP 需要 key = value 格式。')
        k,v=map(str.strip,content.split('=',1))
        k=k.lower().replace('_','-')
        require(re.fullmatch(r'[a-z0-9][a-z0-9-]*',k) and k not in options,'MDP 键重复或不规范：'+k[:32])
        if not v:continue
        if k in ('qmmm','qmmm-cp2k-active','density-guided-simulation-active','imd','colvars-active','nnpot-active'):
            require(not boolean(v,k),'不支持外部组件或交互模式。')
            continue
        require(not k.startswith(('include','qmmm','nnpot','imd-','colvars','density-guided','plumed','userreal','userint'))
                and not re.search(r'[\\/"\'#<>|\x60$]',v), '不支持 MDP 外部文件或命令：'+k[:48])
        if k=='define':
            require(all(re.fullmatch(r'-D[A-Za-z_]\w*(?:=[-+\w.]+)?',s) for s in v.split()),'MDP define 只接受 -D名称 或 -D名称=值。')
        options[k]=v
    require(options.get('integrator','md').lower() in ('md','sd','bd','md-vv','md-vv-avek'),'需要普通动力学 MDP，不支持最小化或重运行。')
    for k in ('tinit','init-step'):numeric(options.get(k,0),k,0,0)
    require(options.get('compressed-x-grps',options.get('xtc-grps','system')).lower()=='system','只支持输出完整体系的坐标。')
    dt=numeric(options.get('dt',.001),'时间步长（ps）',1e-6,.01)*1000
    ref=options.get('ref-t','').split()
    temp=numeric(ref[0],'目标温度',0,10000) if len(ref)==1 else None
    if not temp:temp=None
    for k in ('nstxtcout','xtc-grps','nstxout','nstvout','nstfout','nstxout-compressed','nstenergy','nstcalcenergy','nstlog'):
        options.pop(k,None)
    return dict(mode='GROMACS · MDP + TOP',system=coord,pdb=pdb,atoms=count,ndx=ndx,coord=coord,options=options,
                topology=gmx_topology(files,top),trajectory='xtc',skip=1,
                steps=options.get('nsteps'),timestepFs=dt,temperature=temp,
                notes='保留 MDP 的动力学参数。输出间隔由 BioDesk 管理，保留 XTC 并另存 DCD。')


def prepare(engine,items,settings,lookup):
    require(engine in ENGINES,'请选择计算软件。')
    files=decode_files(items)
    exe=lookup().get(engine)
    require(exe,'本机尚未检测到 '+engine+'。')
    if engine=='GROMACS':
        plan=gromacs(files,exe)
    else:
        plan={'NAMD':namd,'OpenMM':openmm,'CHARMM':charmm}[engine](files)
    plan['engine']=engine
    physical(plan,settings)
    if engine=='NAMD':
        opts=plan['options']
        cycle=math.lcm(int(opts.get('nonbondedfreq',1)),int(opts.get('fullelectfrequency',1)))
        require(plan['steps']%cycle==0,'模拟步数需是非键与长程作用计算间隔的公倍数。')
        require(opts.get('stepspercycle',cycle)%cycle==0,'stepspercycle 和计算间隔不匹配。')
        opts['stepspercycle']=math.gcd(plan['steps'],opts.get('stepspercycle',math.lcm(10,cycle)))
    return plan,files
