"""Synchronize preview frames with a real VMD display via an isolated numeric mailbox."""
from pathlib import Path
import shared_project
import vmd_agent
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

_sessions={}
_lock=threading.Lock()

# Only numeric control messages enter Tcl. A raise-only request preserves playback.
STARTUP = """
set bdMol [mol new input.pdb type pdb waitfor all]
if {[file exists result.dcd]} {
    mol addfile result.dcd type dcd waitfor all molid $bdMol
}
display resetview
display update
set bdSeq 0
set bdPlay 0
set bdLast ""
animate style Loop
animate speed 0.08
animate goto 0
proc bd_sync {} {
    global bdMol bdSeq bdPlay bdLast
    if {[lsearch -exact [molinfo list] $bdMol] < 0} {file delete -force status.txt;return}
    if {[file exists request.txt]} {
        set f [open request.txt r]
        set line [gets $f]
        close $f
        if {[scan $line "%d %d %d %d" id seek play show] == 4 && $id > $bdSeq} {
            if {$play >= 0} {
                animate pause
                mol top $bdMol
                if {$seek >= 0} {animate goto $seek}
                if {$play == 1} {animate forward}
                set bdPlay $play
            }
            if {$show == 1} {
                catch {menu main on}
                catch {bdShow}
                display update
            }
            set bdSeq $id
        }
    }
    set row "$bdSeq [molinfo $bdMol get frame] [molinfo $bdMol get numframes] [molinfo $bdMol get numatoms] $bdPlay [display get size]"
    if {$row ne $bdLast} {
        set f [open status.tmp w]
        puts $f $row
        close $f
        file rename -force status.tmp status.txt
        set bdLast $row
    }
    after 120 bd_sync
}
bd_sync
if {[catch {source -encoding utf-8 agent.tcl} problem]} {
  set f [open panel-error.txt w]
  puts $f $problem
  close $f
} else {
  set f [open panel-ready.txt w]
  puts $f ok
  close $f
}
"""


def find():
    configured=os.environ.get('BIODESK_VMD')
    if configured:return shutil.which(configured)
    if sys.platform=='darwin':
        for root in (Path('/Applications'),Path.home()/'Applications'):
            for app in sorted(root.glob('VMD*.app'),reverse=True):
                for exe in ('Resources/VMD.app/Contents/MacOS/VMD','MacOS/VMD'):
                    binary=app/'Contents'/exe
                    if binary.is_file() and os.access(binary,os.X_OK):return str(binary)
    if os.name=='nt':
        for folder in [os.getenv('ProgramFiles'),os.getenv('ProgramFiles(x86)')]:
            if folder:
                for name in ('University of Illinois/VMD/vmd.exe','VMD/vmd.exe'):
                    exe=Path(folder)/name
                    if exe.is_file():return str(exe)
    return shutil.which('vmd')


def _watch(proc,folder,key):
    try:
        proc.wait()
    finally:
        with _lock:closed=_sessions.pop(key,None)
        if closed:
            import workbench
            workbench.desktop_closed(closed.get('project'),key)
        proc.stdin.close()
        folder.cleanup()


def _read(s, timeout):
    deadline=time.monotonic()+timeout
    path=s['path']/'status.txt'
    while time.monotonic()<deadline:
        if s['proc'].poll() is not None:
            return {'error':'VMD 桌面已退出，请检查图形环境和文件。'}
        if path.is_file():
            try:
                seq,index,count,atoms,play,w,h=map(int,path.read_text().split())
                if seq>=s['seq'] and min(count,atoms,w,h)>0:
                    s['count']=count
                    report=dict(frame=index+1,total=count,atoms=atoms,playing=bool(play))
                    return report
            except (ValueError,OSError):
                pass
        time.sleep(.05)
    return {'error':'未收到 VMD 窗口回执，请检查桌面程序。'}


def control(d):
    with _lock:s=_sessions.get(d.get('id'))
    if not s:return {'error':'VMD 会话已关闭，请重新连接。'}
    with s['lock']:
        if d.get('detach') is True:
            s['project']=None
            try:(s['path']/'detached').touch()
            except OSError:pass
            return {'ok':True}
        if 'selected' in d and s.get('indices'):
            ids=d['selected']
            if not isinstance(ids,list) or len(ids)>60000 or any(type(i) is not int or i not in s['indices'] for i in ids):
                return {'error':'当前结构的原子编号不匹配。'}
            # A manual pick changes the display without editing highlight.txt.
            # Starting a new group must be able to reapply even an empty list.
            try:pick=(s['path']/'picked.txt').read_bytes()
            except OSError:pick=None
            if ids!=s['highlight'] or pick!=s.get('highlight_pick'):
                s['rev']+=1
                temp=s['path']/'highlight.tmp'
                try:
                    temp.write_text(' '.join([str(s['rev']),*(str(s['indices'][i]) for i in ids)])+'\n')
                    temp.replace(s['path']/'highlight.txt')
                    s['highlight']=ids
                    s['highlight_pick']=pick
                except OSError:return {'error':'VMD 会话已结束。'}
        show=d.get('raise',False)
        if type(show) is not bool:return {'error':'无效的窗口控制。'}
        if 'frame' in d or 'playing' in d or show:
            frame=d.get('frame')
            playing=d.get('playing',False)
            if frame is not None and (type(frame) is not int or not 1<=frame<=s['count']):
                return {'error':'帧编号超出 VMD 轨迹范围。'}
            if type(playing) is not bool:return {'error':'无效的播放状态。'}
            s['seq']+=1
            target=s['path']/'request.txt'
            temp=target.with_suffix('.tmp')
            try:
                playback=int(playing) if 'playing' in d or frame is not None else -1
                temp.write_text(f"{s['seq']} {frame-1 if frame else -1} {playback} {int(show)}\n")
                temp.replace(target)
            except OSError:return {'error':'VMD 会话已结束。'}
        reply=_read(s,3)
        if s.get('serials'):
            try:
                rev,index=map(int,(s['path']/'picked.txt').read_text().split())
                if rev>0 and 0<=index<len(s['serials']):
                    reply.update(pick=rev,atom=s['serials'][index])
            except (OSError,ValueError):pass
        return reply


def multiframe(frames):
    if not isinstance(frames,list) or not 1<=len(frames)<=120:
        raise ValueError('轨迹预览上限 120 帧。')
    blocks=[]
    reference=None
    for i,frame in enumerate(frames):
        lines=[line[:80] for line in frame.splitlines() if line.startswith(('ATOM  ','HETATM'))]
        signature=[line[6:27] for line in lines]
        if not lines or len(lines)*len(frames)>100000 or (reference and reference!=signature):
            raise ValueError('轨迹的原子数量或顺序不一致，或总坐标超过 10 万。')
        reference=signature
        blocks.append(f'MODEL     {i+1:4d}\n'+'\n'.join(lines)+'\nENDMDL\n')
    return ''.join(blocks)+'END\n'


def open_structure(pdb,frames=None,project=None,settings=None,label=None,*,dcd=None):
    shared_project.configure(project,settings)
    binary=find()
    if not binary:return {'error':'未找到 VMD 桌面应用。可用 BIODESK_VMD 指定可执行文件。'}
    try:
        serials=[int(l[6:11]) for l in pdb.splitlines() if l.startswith(('ATOM  ','HETATM'))]
        if len(serials)!=len(set(serials)):serials=[]
    except ValueError:serials=[]
    if frames is not None:
        if dcd is not None:return {'error':'请选择一种轨迹来源。'}
        try:pdb=multiframe(frames)
        except (ValueError,AttributeError) as exc:return {'error':str(exc)}
    if not any(l.startswith(('ATOM  ','HETATM')) for l in pdb.splitlines()):
        return {'error':'请先载入 PDB 结构，再打开 VMD。'}
    folder=tempfile.TemporaryDirectory()
    path=Path(folder.name)
    try:
        shutil.copyfile(Path(__file__).with_name('vmd_agent.tcl'),path/'agent.tcl')
        shutil.copyfile(Path(__file__).with_name('vmd_simulation.tcl'),path/'simulation.tcl')
        if dcd is not None:(path/'result.dcd').write_bytes(dcd)
        (path/'badge.txt').write_text('\n'.join(shared_project.badge(project,label)),encoding='utf8')
        (path/'input.pdb').write_text(pdb,encoding='utf-8')
        (path/'load.tcl').write_text(STARTUP,encoding='ascii')
        env={k:v for k,v in os.environ.items() if k not in ('BIODESK_API_KEY','BIODESK_BASE_URL','OPENAI_API_KEY')}
        proc=subprocess.Popen([binary,'-e','load.tcl'],cwd=path,env=env,stdin=subprocess.PIPE,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              start_new_session=(os.name!='nt'))
    except OSError:
        folder.cleanup()
        return {'error':'无法启动 VMD，请检查桌面程序的路径与执行权限。'}
    key=secrets.token_urlsafe(24)
    s=dict(proc=proc,path=path,seq=0,lock=threading.Lock(),project=project,
           serials=serials,indices={n:i for i,n in enumerate(serials)},highlight=None,rev=0)
    with _lock:_sessions[key]=s
    threading.Thread(target=_watch,args=(proc,folder,key),daemon=True).start()
    status=_read(s,18)
    if 'error' in status:return status
    if frames and len(frames)!=status['total']:
        return {'error':'VMD 实际载入帧数与预览不一致，已停止联动。'}
    def latest():
        if proc.poll() is not None or not s['project']:return None
        _,idx,count,atoms,play,_,_=map(int,(path/'status.txt').read_text().split())
        return dict(frame=idx+1,total=count,atoms=atoms,playing=bool(play))
    shared_project.bind(project,'vmd',latest)
    vmd_agent.watch(s,key)
    for _ in range(20):
        if (path/'panel-ready.txt').exists() or (path/'panel-error.txt').exists():break
        time.sleep(.05)
    ready=(path/'panel-ready.txt').exists()
    note='VMD Agent 已打开。' if ready else '本机 VMD 未能加载 Tk 面板，仍可从网页控制。'
    return dict(status,id=key,agent=ready,text=f"VMD 桌面已载入 {status['atoms']} 个原子，{status['total']} 帧。"+note)
