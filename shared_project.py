"""Store only the latest snapshots for a single BioDesk tab, outside model prompts."""
import json
import re
import threading
import time

_data={}
_lock=threading.Lock()
# Keep old workspace preferences readable and tell older panels to leave keys alone.
DEFAULT_SHORTCUT='off'
LEGACY_SHORTCUTS=('Space','Tab','ArrowRight','CtrlSpace','off')


def valid(key):
    return isinstance(key,str) and re.fullmatch(r'[0-9a-f-]{32,48}',key)


def clean_settings(values):
    if not isinstance(values,dict) or values.get('provider') not in ('rules','local','cloud'):
        raise ValueError('网页模型设置无效。')
    model=str(values.get('model','')).strip()
    if len(model)>180 or not model.isprintable():
        raise ValueError('模型 ID 无效。')
    shortcut=values.get('shortcut',DEFAULT_SHORTCUT)
    if shortcut not in LEGACY_SHORTCUTS:raise ValueError('未知的快捷键。')
    port=str(values.get('port') or '11434')
    if not port.isdecimal() or len(port)>5:raise ValueError('本地端口无效。')
    return dict(provider=values['provider'],model=model,port=port,shortcut=DEFAULT_SHORTCUT)


def configure(key,values):
    if not valid(key) or values is None:return
    config=clean_settings(values)
    with _lock:
        entry=_data.setdefault(key,{'parts':{}})
        entry.update(settings=config,seen=time.monotonic())


def settings(key):
    if not valid(key):return {}
    with _lock:
        return dict(_data.get(key,{}).get('settings',{}))


def resolve(data,key):
    """Resolve the web choice at the beginning of each turn, outside model context."""
    if data.get('provider','follow')=='follow':
        web_config=settings(key)
        if not web_config:
            raise ValueError('网页连接已断开，请从 BioDesk 重新打开窗口，或单独选择模型。')
        if web_config['provider']!='rules' and not web_config['model']:
            raise ValueError('请先在网页选择模型，或在当前窗口单独指定。')
        data.update(web_config)
    elif data['provider'] not in ('rules','cloud','local'):
        raise ValueError('未知模型来源。')


def publish(key,name,summary):
    if not valid(key):return
    with _lock:
        now=time.monotonic()
        for token in list(_data):
            if now-_data[token]['seen']>7200:del _data[token]
        entry=_data.setdefault(key,{'parts':{}})
        if summary is None:entry['parts'].pop(name,None)
        else:entry['parts'][name]=summary
        entry['seen']=now


def bind(key,name,reader):
    if not valid(key):return
    with _lock:
        entry=_data.setdefault(key,{'parts':{}})
        entry['seen']=time.monotonic()
        entry.setdefault('readers',{})[name]=reader


def snapshot(key):
    if not valid(key):return {}
    with _lock:
        entry=_data.get(key,{})
        parts=dict(entry.get('parts',{}))
        readers=dict(entry.get('readers',{}))
    for name,read in readers.items():
        try:latest=read()
        except (OSError,KeyError,ValueError):latest=None
        if latest:parts[name]=latest
        else:parts.pop(name,None)
    return parts


def describe(parts):
    parts=parts or {}
    pieces=[]
    mol=parts.get('pymol')
    if mol:
        pieces.append(f"PyMOL · {mol['atoms']} 个原子，选中 {mol['selected']} 个，{mol['style']}。"+'、'.join(mol.get('examples',[])[:6]))
    vm=parts.get('vmd')
    if vm:pieces.append(f"VMD · 第 {vm['frame']} / {vm['total']} 帧，{vm['atoms']} 个原子。")
    cx=parts.get('chimerax')
    if cx:
        pieces.append(f"ChimeraX · 第 {cx['frame']} / {cx['total']} 帧，{cx['atoms']} 个原子，选中 {cx['selected']} 个，{cx['style']}。")
    web=parts.get('web') or {}
    point=web.get('point')
    if point:
        pieces.append(f"曲线 · {point.get('metric')} {point.get('value')}，{point.get('axis')} {point.get('x')}，关联帧 {point.get('frame') or '未标定'}。")
        if point.get('raw_displacement_rms_A') is not None:
            pieces.append(f"与首帧相比，未叠合的位移均方根为 {point['raw_displacement_rms_A']} Å，包含整体平移和旋转。")
    if web.get('files'):pieces.append('附件 · '+'、'.join(web['files'][:8]))
    if web.get('result'):pieces.append('最近一次比对 · '+web['result'])
    return '\n'.join(pieces) or '当前项目还没有桌面或曲线回执。'


def web(data):
    key=data.get('project')
    if not valid(key):raise ValueError('无效的项目标识。')
    item=data.get('data',{})
    if not isinstance(item,dict) or len(json.dumps(item,ensure_ascii=False))>4000:
        raise ValueError('共享摘要过长。')
    configure(key,data.get('settings'))
    publish(key,'web',item)
    return {'ok':True}


MARK_COLORS=('#74e5cd','#ffad80','#9ac5ff','#dfb6ff','#f5d976','#f9aaca','#b4e88c','#91d9fa')


def badge(key,name='PDB'):
    """A short, non-secret display label. Never use it to address a session."""
    prefix=key.replace('-','')[:6].upper() if valid(key) else ''
    if len(prefix)!=6:return ('BioDesk','#74e5cd')
    label=name if name in ('1CRN','双链','PDB','轨迹') else 'PDB'
    return (f'◆ {label} · {prefix}',MARK_COLORS[int(prefix[0],16)%len(MARK_COLORS)])
