"""Local session for one BioDesk-launched PyMOL window. Only JSON state crosses it."""
from pathlib import Path
import importlib.util
import json
import os
import secrets
import shared_project
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
lock = threading.Lock()
sessions = {}


def available():
    if os.environ.get('BIODESK_PYMOL_PYTHON'):
        return Path(os.environ['BIODESK_PYMOL_PYTHON']).is_file()
    return bool(importlib.util.find_spec('pymol') and any(importlib.util.find_spec(name)
                for name in ('PyQt5', 'PyQt6', 'PySide6', 'PySide2')))


def write(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, allow_nan=False), encoding='utf8')
    temp.replace(path)


def clean_patch(patch):
    keys = {'mode','settings'}
    if not isinstance(patch,dict) or not set(patch).issubset(keys):
        raise ValueError('不支持的桌面操作。')
    if 'mode' in patch and (type(patch['mode']) is not int or not 0<=patch['mode']<=3):
        raise ValueError('显示方式无效。')
    if 'settings' in patch:
        patch['settings']=shared_project.clean_settings(patch['settings'])
    return patch


def start(data):
    if not available():
        raise ValueError('请在运行 BioDesk 的 Python 环境中安装 PyMOL 和 Qt。')
    lines=[]
    for line in data['pdb'].splitlines():
        if line.startswith(('ATOM  ','HETATM','HELIX ','SHEET ','CONECT','TER')):
            lines.append(line[:80])
    atoms=[line[6:11].strip() for line in lines if line.startswith(('ATOM  ','HETATM'))]
    if not 0<len(atoms)<=60000 or any(not n.isdigit() for n in atoms) or len(set(map(int,atoms)))!=len(atoms):
        raise ValueError('启动 PyMOL 需要原子序号唯一的单帧 PDB 结构，最多 60000 个原子。')
    patch=clean_patch(data['patch'])
    temp=tempfile.TemporaryDirectory(prefix='biodesk-')
    root=Path(temp.name)
    (root/'scene.pdb').write_text('\n'.join(lines)+'\nEND\n',encoding='utf8')
    write(root/'in.json',dict(seq=1,patch=patch))
    env={k:v for k,v in os.environ.items() if k not in ('BIODESK_API_KEY','BIODESK_BASE_URL','OPENAI_API_KEY')}
    env['BIODESK_SESSION']=str(root)
    custom=os.environ.get('BIODESK_PYMOL_PYTHON')
    if not custom and env.get('BIODESK_SUITE_ROOT'):
        from suite_env import pymol_environment
        pymol_environment(env)
    # Qt on macOS may fail to find Cocoa when the environment directory is a
    # symlink. Keep the venv's bin/python link itself intact for site-packages.
    interpreter=Path(custom or sys.executable)
    launch=[str(interpreter.parent.resolve()/interpreter.name)]
    if custom:launch.extend(['-I','-B'])
    project=data.get('project')
    if shared_project.valid(project):
        env['BIODESK_PROJECT']=project
        shared_project.configure(project,patch.get('settings'))
    key=secrets.token_urlsafe(24)
    env['BIODESK_WINDOW']=key
    env['BIODESK_LABEL'],env['BIODESK_COLOR']=shared_project.badge(project,data.get('label'))
    proc=subprocess.Popen(launch+['-m','pymol','-q','-r',str(ROOT/'pymol_plugin.py')],
                          cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,start_new_session=(os.name!='nt'))
    def latest():
        if proc.poll() is not None or (root/'detached').exists():return None
        return json.loads((root/'out.json').read_text(encoding='utf8')).get('summary')
    shared_project.bind(project,'pymol',latest)
    def watch():
        proc.wait()
        with lock:sessions.pop(key,None)
        import workbench
        workbench.desktop_closed(project,key)
        temp.cleanup()
    threading.Thread(target=watch,daemon=True).start()
    return dict(id=key,root=root,proc=proc,seq=1,project=project)


def handle(data):
    with lock:
        try:
            action=data.get('op')
            session=sessions.get(data.get('id'))
            launch=action=='open'
            if launch:
                session=start(data)
                sessions[session['id']]=session
            elif not session or session['id']!=data.get('id') or session['proc'].poll() is not None:
                return {'error':'PyMOL 桌面已关闭或断开。'}
            elif 'patch' in data:
                return {'error':'不支持的桌面操作。'}
            elif action=='detach':
                (session['root']/'detached').touch()
                shared_project.publish(session['project'],'pymol',None)
                sessions.pop(session['id'],None)
                return {'ok':True}
            elif action=='raise':
                session['seq']+=1
                write(session['root']/'in.json',dict(seq=session['seq'],patch={'raise':True}))
            elif action!='status':
                return {'error':'未知桌面请求。'}
            deadline=time.monotonic()+(25 if launch else 4)
            result=session['root']/'out.json'
            while time.monotonic()<deadline:
                if session['proc'].poll() is not None:
                    raise ValueError('PyMOL 窗口已退出，请检查 Qt 与图形环境。')
                if result.exists():
                    msg=json.loads(result.read_text(encoding='utf8'))
                    if msg['seq']>=session['seq']:
                        shared_project.publish(session['project'],'pymol',msg.get('summary'))
                        if msg.get('error'):return {'error':msg['error']}
                        return dict(summary=msg['summary'],id=session['id'])
                time.sleep(.05)
            return {'error':'等待 PyMOL 窗口响应超时。'}
        except (OSError,TypeError,KeyError,AttributeError):
            return {'error':'无法与 PyMOL 桌面通信，请检查本机环境与文件。'}
        except ValueError as exc:
            return {'error':str(exc)[:180]}
