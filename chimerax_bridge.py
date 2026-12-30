"""Local ChimeraX sessions. The browser sends structured operations, never command text or paths."""
from __future__ import annotations

import atexit
import base64
import json
import math
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import desktop_vmd
import shared_project

ROOT = Path(__file__).resolve().parent
lock = threading.RLock()
sessions = {}
STYLE = ('丝带', '球棍', '空间填充', '分子表面')
COLORS = tuple('蓝紫绿粉红黄橙青白')
SCOPES = ('all', 'selected')
MAX_ATOMS = 60000
MAX_PNG = 6 * 1024 * 1024


def find():
    """Honor only a server-side executable override or trusted installation locations."""
    custom = os.environ.get('BIODESK_CHIMERAX')
    if custom:
        candidates = [Path(custom).expanduser()]
    else:
        tools = Path(os.environ.get('BIODESK_TOOLS', ROOT / '.tools'))
        candidates = [tools / 'chimerax' / 'bin' / 'chimerax', tools / 'bin' / 'chimerax']
        if sys.platform == 'darwin':
            for p in (Path('/Applications'), Path.home()/'Applications'):
                candidates.extend(sorted(p.glob('ChimeraX*.app/Contents/MacOS/ChimeraX'), reverse=True))
        elif os.name == 'nt':
            for k in ('ProgramFiles', 'LOCALAPPDATA', 'ProgramFiles(x86)'):
                if not os.environ.get(k):
                    continue
                p = Path(os.environ[k])
                for base in (p, p/'Programs', p/'UCSF'):
                    candidates.extend(sorted(base.glob('*ChimeraX*/bin/ChimeraX.exe'), reverse=True))
        for name in ('chimerax', 'ChimeraX'):
            binary = shutil.which(name)
            if binary:
                candidates.append(Path(binary))
        candidates.extend([Path('/usr/bin/chimerax'), Path('/usr/local/bin/chimerax'),
                           Path('/opt/UCSF/ChimeraX/bin/ChimeraX')])
    for path in candidates:
        if path.suffix == '.app':
            path = path / 'Contents/MacOS/ChimeraX'
        if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


def mode():
    requested = os.environ.get('BIODESK_CHIMERAX_MODE', 'auto').lower()
    if requested in ('desktop', 'offscreen'):
        return requested
    if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        return 'offscreen'
    return 'desktop'


def scene(pdb, frames=None):
    """Strip non-structure records and validate the serial-to-atom map in every frame."""
    if not isinstance(pdb, str) or len(pdb) > 6_000_000:
        raise ValueError('请载入有效的 PDB 结构。')
    if frames is not None:
        if not isinstance(frames, list) or not all(isinstance(f, str) for f in frames):
            raise ValueError('轨迹必须是 PDB 帧列表。')
        text = desktop_vmd.multiframe(frames)
    else:
        if sum(l.startswith('MODEL') for l in pdb.splitlines()) > 1:
            raise ValueError('请按多帧轨迹载入这份 PDB。')
        text = '\n'.join(l[:80] for l in pdb.splitlines()
                         if l.startswith(('ATOM  ', 'HETATM', 'HELIX ', 'SHEET ', 'CONECT', 'TER'))) + '\nEND\n'
    ids = []
    try:
        for line in text.splitlines():
            if not line.isascii() or not line.isprintable():
                raise ValueError()
            if line.startswith(('ATOM  ', 'HETATM')):
                serial = line[6:11].strip()
                coords = [float(line[k:k+8]) for k in (30, 38, 46)]
                if not serial.isdigit() or len(line) < 54 or not all(math.isfinite(x) and abs(x)<1e6 for x in coords):
                    raise ValueError()
                ids.append(int(serial))
    except ValueError:
        raise ValueError('PDB 记录、原子序号或坐标无效。') from None
    n = len(frames) if frames else 1
    per_frame = len(ids)//n
    original = ids[:per_frame]
    if not 0 < per_frame <= MAX_ATOMS or len(set(original)) != per_frame or original*n != ids:
        raise ValueError('每帧需要 1 至 60,000 个原子，PDB 序号必须唯一，顺序必须一致。')
    return text, original, n


def validate_patch(patch, ids, total, *, explicit):
    if not isinstance(patch, dict):
        raise ValueError('缺少 ChimeraX 参数。')
    allowed = {'frame','selected','raise'}
    if explicit:
        allowed.update(('style','show_as','focus','color','distance','pair','image','scope'))
    if set(patch) - allowed:
        raise ValueError('不支持的 ChimeraX 操作。')
    for name in ('raise', 'distance', 'image'):
        if name in patch and patch[name] is not True:
            raise ValueError('ChimeraX 操作标记无效。')
    if 'selected' in patch or 'pair' in patch:
        values = patch.get('pair',patch.get('selected'))
        if (not isinstance(values, list) or len(values)>len(ids) or
                ('pair' in patch and len(values)!=2) or
                any(type(i) is not int or i not in ids for i in values) or len(set(values))!=len(values)):
            raise ValueError('所选原子在当前 ChimeraX 结构中无匹配的唯一序号。')
    if 'frame' in patch and (type(patch['frame']) is not int or not 1<=patch['frame']<=total):
        raise ValueError(f'ChimeraX 帧号范围为 1 到 {total}。')
    for name, options in [('style',STYLE), ('focus',SCOPES), ('scope',SCOPES), ('color',COLORS)]:
        if name in patch and patch[name] not in options:
            raise ValueError('请使用支持的显示方式、颜色和选区范围。')
    if 'show_as' in patch and (patch['show_as']!='球棍' or patch.get('scope')!='selected'):
        raise ValueError('局部显示仅支持选中原子的球棍表示。')
    if ('scope' in patch) != ('color' in patch or 'show_as' in patch):
        raise ValueError('染色必须明确指定 all 或 selected。')
    if explicit and len(set(patch)-{'scope'}) != 1:
        raise ValueError('每次只允许一项 ChimeraX 操作。')
    return patch


def _write(path, obj):
    tmp = path.with_suffix('.writing')
    tmp.write_text(json.dumps(obj, allow_nan=False), encoding='utf-8')
    tmp.replace(path)


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _close(s, failed=False):
    with lock:
        sessions.pop(s['id'], None)
    try:
        (s['root']/'detached').touch()
    except FileNotFoundError:
        pass
    if failed and s['proc'].poll() is None:
        s['proc'].terminate()


def _status(s, packet):
    """Only a bounded summary may enter an Agent receipt. Serial lists stay in the local view."""
    if packet.get('fatal'):
        raise ValueError(str(packet['fatal'])[:180])
    ids = packet['selected']
    frame = packet['frame']
    validate_patch(dict(selected=ids, frame=frame), s['ids'], s['total'], explicit=False)
    if packet['atoms']!=len(s['ids']) or packet['total']!=s['total']:
        raise ValueError('ChimeraX 读取的原子数或帧数与网页不一致，请检查替代构象。')
    summary = {k:packet[k] for k in ('atoms', 'residues', 'chains', 'frame', 'total', 'style')}
    summary.update(selected=len(ids), mode=s['mode'])
    if 'selected_ball_stick' in packet:
        count=packet['selected_ball_stick']
        if type(count) is not int or not 0<=count<=len(ids):
            raise ValueError('选区球棍原子计数无效。')
        summary['selected_ball_stick']=count
    out = dict(id=s['id'], summary=summary, selected=ids)
    if packet.get('error'):
        out['error'] = str(packet['error'])[:180]
    if 'distance' in packet:
        value = packet['distance']
        if type(value) not in (float,int) or not math.isfinite(value) or value<0:
            raise ValueError('ChimeraX 距离读数无效。')
        out['distance'] = value
    return out


def _exchange(s, patch, *, starting=False):
    if s['mode']=='desktop':
        config = shared_project.settings(s['project'])
        if config != s.get('config'):
            _write(s['root']/'settings.json', config)
            s['config'] = config
    if not starting:
        s['seq'] += 1
        _write(s['root']/'in.json', {'seq':s['seq'], 'patch':patch})
    path = s['root']/'out.json'
    deadline = time.monotonic() + (85 if starting else 40 if 'image' in patch or 'style' in patch else 8)
    while time.monotonic() < deadline:
        if path.is_file():
            packet = _read(path)
            if packet.get('fatal') or packet.get('seq')==s['seq']:
                result = _status(s, packet)
                if 'show_as' in patch and not result.get('error'):
                    summary=result['summary']
                    if not summary['selected'] or summary.get('selected_ball_stick')!=summary['selected']:
                        result['error']='未能核实选区的球棍显示。'
                if patch.get('image') and not result.get('error'):
                    png = s['root']/'snapshot.png'
                    if png.stat().st_size > MAX_PNG:
                        raise ValueError('ChimeraX 图像太大。')
                    data = png.read_bytes()
                    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
                        raise ValueError('ChimeraX 未返回 PNG。')
                    result['image'] = base64.b64encode(data).decode('ascii')
                return result
        if s['proc'].poll() is not None:
            raise ValueError('ChimeraX 已退出。请检查安装、图形驱动和显示环境。')
        time.sleep(.035)
    raise ValueError('等待 ChimeraX 回执超时，已断开本次连接。')


def open_structure(pdb, frames, project, current=1, label='PDB', host='127.0.0.1:18762'):
    binary = find()
    if not binary:
        raise ValueError('未检测到 ChimeraX。请安装后重试，或用 BIODESK_CHIMERAX 指定本机程序。')
    text, serials, total = scene(pdb, frames)
    ids = set(serials)
    patch = validate_patch({'frame':current}, ids, total, explicit=False)
    base = Path(os.environ.get('BIODESK_CHIMERAX_WORK', ROOT/'work/chimerax')).resolve()
    base.mkdir(parents=True, exist_ok=True)
    temp = tempfile.TemporaryDirectory(prefix='session-', dir=base)
    root = Path(temp.name)
    key = secrets.token_urlsafe(24)
    how = mode()
    try:
        (root/'scene.pdb').write_text(text, encoding='ascii')
        mark, tint = shared_project.badge(project,label)
        plugin = dict(project=project, id=key, host=host, tint=tint) if how=='desktop' else {}
        _write(root/'in.json', dict(seq=1, patch=patch, ids=serials, total=total,
                                     label=mark, **plugin))
        # Only the trusted bundled script runs. No filename from a web request is used.
        shutil.copyfile(ROOT/'chimerax_session.py', root/'biodesk_scene.py')
        if how=='desktop':
            shutil.copyfile(ROOT/'chimerax_plugin.py', root/'biodesk_plugin.py')
        args = [binary, '--silent', '--nostatus']
        if how=='offscreen':
            args.extend(['--offscreen','--exit'])
        args.extend(['--script','biodesk_scene.py'])
        env = {k:v for k,v in os.environ.items() if not k.startswith(('BIODESK_', 'PYTHON'))
               and not any(part in k.upper() for part in ('API_KEY','TOKEN','SECRET','PASSWORD','CREDENTIAL'))}
        # The standalone ChimeraX application carries its own Qt libraries.
        for name in ('QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH','QML2_IMPORT_PATH','DYLD_FALLBACK_LIBRARY_PATH'):
            env.pop(name,None)
        env['BIODESK_CX_ROOT'] = str(root)
        # The optional diagnostic destination is local administrator configuration only.
        log_path = os.environ.get('BIODESK_CHIMERAX_LOG') or root/'native.log'
        with open(log_path,'ab') as log:
            proc = subprocess.Popen(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
                stdout=log, stderr=subprocess.STDOUT, start_new_session=(os.name!='nt'))
    except Exception:
        temp.cleanup()
        raise
    s = dict(id=key, project=project, root=root, proc=proc, total=total, ids=ids,
             mode=how, seq=1, guard=threading.Lock())
    try:
        result = _exchange(s, patch, starting=True)
        if 'error' in result:
            raise ValueError(result['error'])
    except Exception:
        _close(s, failed=True)
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        temp.cleanup()
        raise
    with lock:
        sessions[key] = s

    def latest():
        if proc.poll() is not None or (root/'detached').exists():
            return None
        return _status(s, _read(root/'out.json'))['summary']

    def watch():
        proc.wait()
        with lock:
            sessions.pop(key, None)
        import workbench
        workbench.desktop_closed(project,key)
        temp.cleanup()
    shared_project.bind(project, 'chimerax', latest)
    threading.Thread(target=watch, name='ChimeraX lifecycle', daemon=True).start()
    return result


def handle(data):
    key = data.get('id')
    with lock:
        s = sessions.get(key) if isinstance(key,str) else None
    if not s or s['proc'].poll() is not None:
        raise ValueError('ChimeraX 已关闭或断开，请重新打开。')
    with s['guard']:
        if (s['root']/'detached').exists():
            raise ValueError('ChimeraX 已断开。')
        op = data.get('op')
        if op!='act' and 'patch' in data:
            raise ValueError('该请求不接受 ChimeraX 操作参数。')
        if op=='detach':
            _close(s)
            return {'ok':True}
        if op=='act':
            patch = validate_patch(data.get('patch'), s['ids'], s['total'], explicit=True)
        elif op=='status':patch = {}
        elif op=='raise':patch = {'raise':True}
        else:raise ValueError('未知 ChimeraX 请求。')
        try:
            return _exchange(s, patch)
        except (OSError, ValueError, KeyError):
            _close(s, failed=s['mode']=='offscreen')
            raise



@atexit.register
def _shutdown():
    with lock:
        pending = list(sessions.values())
    for s in pending:
        try:
            _close(s)
        except OSError:
            pass
