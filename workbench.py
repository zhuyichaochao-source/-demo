"""Local desktop links. Full session keys and structure data never enter model context."""
import json
import secrets
import threading
import time
import webbrowser

import desktop_vmd
import chimerax_bridge
import pymol_bridge
import shared_project

HOST='127.0.0.1:18762'
_rooms={}
_tickets={}
_lock=threading.RLock()
NAMES={'pymol':'PyMOL','vmd':'VMD','chimerax':'ChimeraX','web':'网页'}
DESKTOPS={'vmd','pymol'}
EVENT_TIMEOUT=8.0


def _signal(room):
    '''Wake every owner request. The event cursor is independent of edit permission versions.'''
    with room['wake']:
        room['event']+=1
        room['wake'].notify_all()


def desktop_closed(project,sid):
    # Called after releasing the adapter's lock, so these locks always nest in
    # the same order as an ordinary control request.
    if not project:return
    with _lock:room=_rooms.get(project)
    if not room:return
    with room['guard']:
        if any(room.get(k)==sid for k in ('pymol','vmd','chimerax')):
            _announce(room)



def _live(room,kind):
    sid=room.get(kind)
    if not sid:return None
    if kind=='vmd':
        with desktop_vmd._lock:s=desktop_vmd._sessions.get(sid)
    elif kind=='chimerax':
        with chimerax_bridge.lock:s=chimerax_bridge.sessions.get(sid)
    else:
        with pymol_bridge.lock:s=pymol_bridge.sessions.get(sid)
    if s and s['proc'].poll() is None and s['project']==room['project']:return s
    return None


def _discard():
    now=time.monotonic()
    with _lock:
        for token,(key,expires) in list(_tickets.items()):
            if expires<now:_tickets.pop(token,None)
        for key,r in list(_rooms.items()):
            if now-r['seen']>60 and not any(_live(r,k) for k in NAMES if k!='web'):
                _rooms.pop(key,None)


def _ids(pdb):
    return [int(l[6:11]) for l in pdb.splitlines() if l.startswith(('ATOM  ','HETATM'))]


def _create(d):
    key=d['project']
    if not shared_project.valid(key) or not shared_project.valid(d.get('page')):
        raise ValueError('无效的项目或网页标识。')
    frames=d.get('frames')
    if frames is not None:desktop_vmd.multiframe(frames)
    pdb=d['pdb']
    if not isinstance(pdb,str) or len(pdb)>6_000_000:raise ValueError('结构文件过大。')
    try:
        ids=_ids(pdb)
        if not ids or len(set(ids))!=len(ids) or (frames and ids!=_ids(frames[0])):ids=[]
    except ValueError:ids=[]
    guard=threading.RLock()
    return dict(project=key,page=d['page'],label=d.get('label','PDB'),pdb=pdb,frames=frames,
                demo=d.get('demo') is True,ids=set(ids),selected=[],frame=1,seen=time.monotonic(),
                guard=guard,wake=threading.Condition(guard),event=0,waiters=0,web_seq=0,web_ack=0,peers=None,members=[],version=0,
                picked=0,last_frame=None,last_selection=None,open_sync=False)


def _update(r,data):
    # Snapshot only the owning page for explicit browser recovery. Never apply
    # these values to an independent desktop, even during a locate request.
    n=data.get('frame')
    if type(n) is int and 1<=n<=len(r['frames'] or [1]):r['frame']=n
    ids=data.get('selected')
    if isinstance(ids,list) and len(ids)<=60000 and all(type(i) is int and i in r['ids'] for i in ids):
        r['selected']=list(dict.fromkeys(ids))
    if data.get('ack')==r['web_seq'] and r['web_ack']<r['web_seq']:
        r['web_ack']=r['web_seq']
        r['open_sync']=False
        r['wake'].notify_all()
    if 'operations' in data:
        history=data['operations']
        r.pop('operations',None)
        if (isinstance(history,dict) and history.get('enabled') is True and type(history.get('epoch')) is int
                and isinstance(history.get('items'),list) and len(history['items'])<=8
                and len(json.dumps(history,ensure_ascii=False))<6000):
            r['operations']=(time.monotonic(),history['epoch'],history['items'])
        refresh=r.pop('refresh_history',None)
        if refresh:refresh.set()
    r['seen']=time.monotonic()


def agent_history(data,key,kind,sid):
    """Share summaries with a live project only. Resolve an atom scope on demand via its owning tab."""
    data.pop('operations',None)
    data['context']['operation_api']=0
    if not sid or not shared_project.valid(key):return
    with _lock:r=_rooms.get(key)
    if not r:return
    with r['guard']:
        if r.get(kind)!=sid or not _live(r,kind):return
        page=r['page']
        if 'operations' not in r and not r['waiters'] and time.monotonic()-r['seen']>6:return
        refresh=r.setdefault('refresh_history',threading.Event())
        _signal(r)
    # Require the owner to refresh its snapshot without holding the room lock.
    if not refresh.wait(2):return
    with r['guard']:
        if r.get(kind)!=sid or r['page']!=page or not r.get('operations'):return
        _,epoch,items=r['operations']
        data['operations']=items
        data['context']['operation_api']=1
    if kind!='pymol':return

    def resolve(target):
        error='操作已过期、原子编号不匹配或网页已断开，请重新选择。'
        row=next((x for x in items if x.get('target')==target),None)
        if not row:raise ValueError(error)
        lookup=dict(request=secrets.token_urlsafe(16),target=target,epoch=epoch)
        done=threading.Event()
        with r['guard']:
            if r.get('lookup') or r['page']!=page or r.get(kind)!=sid:raise ValueError(error)
            r['lookup']=(lookup,done)
            _signal(r)
        try:
            done.wait(4)
            with r['guard']:
                ids=r.get('response')
                if (r['page']!=page or r.get(kind)!=sid or not _live(r,kind) or not ids
                        or len(ids)!=row['count'] or not r.get('operations') or r['operations'][1]!=epoch):
                    raise ValueError(error)
                return ids
        finally:
            with r['guard']:
                r.pop('lookup',None)
                r.pop('response',None)
    return resolve


def send_selection_to_chimerax(project,sid):
    """Read the current selection from the owner once, without enabling the sync group."""
    with _lock:r=_rooms.get(project)
    error='未收到当前网页选区，请确认原页面仍打开且已选中原子。'
    if not r:raise ValueError(error)
    request=dict(request=secrets.token_urlsafe(16),kind='cx_selection')
    done=threading.Event()
    with r['guard']:
        if r.get('lookup') or r.get('chimerax')!=sid or not _live(r,'chimerax'):
            raise ValueError(error)
        page=r['page']
        r.pop('response',None)
        r['lookup']=(request,done)
        _signal(r)
    try:
        if not done.wait(4):raise ValueError(error)
        with r['guard']:
            ids=r.get('response')
            if r['page']!=page or r.get('chimerax')!=sid or not _live(r,'chimerax') or not ids:
                raise ValueError(error)
            return chimerax_bridge.handle(dict(op='act',id=sid,patch=dict(selected=ids)))
    finally:
        with r['guard']:
            r.pop('lookup',None)
            r.pop('response',None)


def _set_members(r,members):
    if not isinstance(members,list) or any(not isinstance(m,str) or m not in NAMES for m in members):
        raise ValueError('请从网页、PyMOL、VMD 和 ChimeraX 中选择视图。')
    members=list(dict.fromkeys(members))
    if len(members)==1:raise ValueError('请至少选择两个视图。')
    if 'chimerax' in members and 'web' not in members:
        raise ValueError('ChimeraX 通过网页同步选区和帧，请同时勾选网页。')
    for name in members:
        if name!='web' and not _live(r,name):raise ValueError('请先打开 '+NAMES[name]+'。')
    if members and not r['ids']:raise ValueError('同步要求 PDB 原子编号有效且唯一。')
    if set(members)==set(r['members']):return
    r['members']=members
    r['version']+=1
    r['last_frame']=r['last_selection']=None
    r['picked']=0
    if DESKTOPS.issubset(members):
        r['picked']=desktop_vmd.control({'id':r['vmd']}).get('pick',0)


def _announce(r):
    mol,vm=_live(r,'pymol'),_live(r,'vmd')
    cx=_live(r,'chimerax')
    flags=(mol and r['pymol'],vm and r['vmd'],cx and r['chimerax'])
    live={'web':True,'pymol':bool(mol),'vmd':bool(vm),'chimerax':bool(cx)}
    remaining=[x for x in r['members'] if live[x]]
    if len(remaining)!=len(r['members']):_set_members(r,remaining if len(remaining)>1 else [])
    signature=(*flags,r['version'])
    if signature!=r['peers']:
        r['peers']=signature
        _signal(r)
        for kind,s in (('pymol',mol),('vmd',vm),('chimerax',cx)):
            if not s:continue
            root=s.get('root') or s['path']
            members=r['members']
            status=('同步 · '+'、'.join(NAMES[m] for m in members if m!=kind)) if kind in members else '独立视图'
            for name,content in (('peers',f'{int(bool(mol))} {int(bool(vm))}'),('sync',status)):
                tmp=root/(name+'.tmp')
                try:
                    tmp.write_text(content+'\n',encoding='utf8')
                    tmp.replace(root/(name+'.txt'))
                except OSError:pass
    return dict(pymol=flags[0],vmd=flags[1],chimerax=flags[2],seq=r['web_seq'],sync=r['members'],
                version=r['version'],event=r['event'],openSync=r['open_sync'],
                closed={k:r[k] for k in ('pymol','vmd','chimerax') if not live[k] and r.get(k)})


def _relay(r):
    """Only bridge explicit desktop pairs. No web state enters this path."""
    if not DESKTOPS.issubset(r['members']):return
    if 'web' in r['members'] and (r['waiters'] or time.monotonic()-r['seen']<2):return
    mol=_live(r,'pymol')
    if not mol or not _live(r,'vmd'):
        _announce(r)
        return
    report=desktop_vmd.control(dict(id=r['vmd']))
    if report.get('error'):return
    try:
        state=json.loads((mol['root']/'out.json').read_text(encoding='utf-8'))
        ids=state['selected']
    except (OSError,ValueError,KeyError):return
    if not all(i in r['ids'] for i in ids):return
    patch={}
    frame=report['frame']
    if r['frames'] and frame!=r['last_frame'] and 1<=frame<=len(r['frames']):
        rows=r['frames'][frame-1].splitlines()
        patch['coords']=[[int(l[6:11]),float(l[30:38]),float(l[38:46]),float(l[46:54])]
                         for l in rows if l.startswith(('ATOM  ','HETATM'))]
    if report.get('pick',0)>r['picked'] and report.get('atom') in r['ids']:
        ids=patch['selected']=[report['atom']]
    elif ids!=r['last_selection']:
        if desktop_vmd.control(dict(id=r['vmd'],selected=ids)).get('error'):return
    if patch:
        if pymol_bridge.handle(dict(op='sync',id=r['pymol'],patch=patch)).get('error'):return
    r['last_frame']=frame
    r['last_selection']=ids
    r['picked']=max(r['picked'],report.get('pick',0))


def tick(key,sid):
    """Called only from the local VMD window watcher, including with no tab open."""
    if not key:return
    with _lock:r=_rooms.get(key)
    if not r or r.get('vmd')!=sid or not r['guard'].acquire(blocking=False):return
    try:
        if not _live(r,'pymol'):_announce(r)
        elif DESKTOPS.issubset(r['members']):_relay(r)
    finally:
        r['guard'].release()


def _pdb(r):
    return r['frames'][r['frame']-1] if r['frames'] else r['pdb']


def _show(r,kind):
    show=bool(_live(r,kind))
    config=shared_project.settings(r['project'])
    if kind=='pymol':
        if show:
            reply=pymol_bridge.handle(dict(op='sync',id=r[kind],patch={'raise':True}))
        else:
            # Opening a new view always starts independently at frame one.
            initial=(r['frames'] or [r['pdb']])[0]
            ca=sum(l[12:16].strip()=='CA' for l in initial.splitlines() if l.startswith('ATOM  '))
            patch={'mode':0 if ca>=4 else 1}
            if config:patch=dict(patch,settings=config)
            reply=pymol_bridge.handle(dict(project=r['project'],label=r['label'],op='open',
                                            pdb=initial,patch=patch))
    elif kind=='chimerax':
        if show:
            reply=chimerax_bridge.handle(dict(op='sync',id=r[kind],patch={'raise':True}))
        else:
            initial=(r['frames'] or [r['pdb']])[0]
            reply=chimerax_bridge.open_structure(initial,r['frames'],r['project'],r['frame'],r['label'],HOST)
    else:
        if show:
            reply=desktop_vmd.control({'id':r[kind],'raise':True})
            reply.update(id=r[kind],text='已定位到当前 VMD 窗口。')
        else:
            reply=desktop_vmd.open_structure((r['frames'] or [r['pdb']])[0],r['frames'],r['project'],config or None,r['label'])
            if reply.get('id'):
                ready=desktop_vmd.control(dict(id=reply['id'],frame=1))
                reply.update(ready)
    if 'error' not in reply and reply.get('id'):
        if not show and kind in r['members']:
            rest=[x for x in r['members'] if x!=kind]
            _set_members(r,rest if len(rest)>1 else [])
        r[kind]=reply['id']
        _announce(r)
    return reply


def launch(data,kind):
    """Register a scene once, and serialize repeated opens from any connected window."""
    _discard()
    key=data.get('project')
    if not shared_project.valid(key):raise ValueError('项目无效。')
    with _lock:
        r=_rooms.get(key)
        if not r:
            r=_create(data)
            _rooms[key]=r
    with r['guard']:
        if data.get('page')!=r['page']:raise ValueError('此项目已在其他页面接管，请使用当前页面。')
        _update(r,data)
        settings=data.get('settings') or data.get('patch',{}).get('settings')
        if settings:shared_project.configure(key,settings)
        return _show(r,kind)


def open_simulation(job_id, settings=None):
    """Keep the original scene and its sync group intact. DCDs come only from completed local jobs."""
    import simulations
    import md_results
    q=simulations.queue
    data=q.request(dict(op='result',id=job_id))
    dcd=q.request(dict(op='dcd',id=job_id))
    key=secrets.token_hex(16)
    if settings:shared_project.configure(key,settings)
    room=_create(dict(project=key,page=secrets.token_hex(16),label='轨迹',pdb=data['pdb'],
                      frames=md_results.preview_frames(data)))
    room['md_job']=job_id
    with _lock:_rooms[key]=room
    with room['guard']:
        reply=desktop_vmd.open_structure(data['pdb'],project=key,label='轨迹',dcd=dcd)
        if 'error' in reply:return reply
        if reply.get('atoms')!=data['atoms'] or reply.get('total')!=len(data['rows']):
            return {'error':'VMD 载入的结构或帧数与任务不符。'}
        room['vmd']=reply['id']
        _announce(room)
        return {k:reply.get(k) for k in ('text','atoms','total','agent')}


def _web(r,settings=False):
    with r['guard']:
        r['open_sync']=settings
        r['web_seq']+=1
        seq=r['web_seq']
        _signal(r)
        if r['wake'].wait_for(lambda:r['web_ack']>=seq,timeout=1.8):
            return '已定位到原网页。'
    with _lock:
        if r['web_ack']>=seq:return '已定位到原网页。'
        token=secrets.token_urlsafe(24)
        _tickets[token]=(r['project'],time.monotonic()+60)
    if not webbrowser.open('http://'+HOST+'/#join='+token,new=2):
        raise ValueError('未能唤起浏览器，请打开本机 BioDesk。')
    return '已在浏览器打开本项目。'


def _resume(data):
    with _lock:
        if data.get('ticket'):
            key,until=_tickets.pop(data['ticket'],(None,0))
            if time.monotonic()>until:raise ValueError('此链接已过期，请从桌面重新定位。')
        else:key=data.get('project')
        r=_rooms.get(key)
    if not r or not shared_project.valid(data.get('page')):raise ValueError('项目已结束。')
    with r['guard']:
        if not data.get('ticket') and r['page']!=data['page']:raise ValueError('此页面已移交。')
        if not any(_live(r,k) for k in NAMES if k!='web'):raise ValueError('桌面窗口均已关闭。')
        if 'web' in r['members']:
            keep=[m for m in r['members'] if m in DESKTOPS and _live(r,m)]
            _set_members(r,keep if len(keep)>1 else [])
        r.pop('operations',None)
        r['page']=data['page'];r['web_ack']=r['web_seq'];r['seen']=time.monotonic()
        _signal(r)
        return dict(_announce(r),project=key,pdb=_pdb(r),frames=r['frames'],label=r['label'],
                    frame=r['frame'],selected=r['selected'],demo=r['demo'],
                    settings=shared_project.settings(key),mdJob=r.get('md_job'))


def handle(data):
    try:
        if data.get('op')=='resume':return _resume(data)
        key=data.get('project')
        if not shared_project.valid(key):raise ValueError('桌面已断开，请从网页重新打开。')
        with _lock:r=_rooms.get(key)
        if not r:raise ValueError('桌面项目已结束。')
        with r['guard']:
            if data.get('op')=='wait':
                # Waiting never publishes state. This avoids resurrecting the
                # selection or history that was active when the wait started.
                if data.get('page')!=r['page']:return {'moved':True}
                after=data.get('after')
                if type(after) is not int or after<0:raise ValueError('窗口事件版本无效。')
                r['waiters']+=1
                try:
                    r['wake'].wait_for(lambda:r['event']!=after or data['page']!=r['page'],
                                       timeout=EVENT_TIMEOUT)
                finally:r['waiters']-=1
                if data['page']!=r['page']:return {'moved':True}
                # Keep the web owner live between the end of this wait and
                # its next snapshot. The autonomous VMD relay must not race it.
                r['seen']=time.monotonic()
                return {'event':r['event']}
            if data.get('op')=='atoms':
                pending=r.get('lookup')
                if not pending or data.get('page')!=r['page'] or data.get('request')!=pending[0]['request']:
                    raise ValueError('操作已过期。')
                ids=data.get('ids')
                if (isinstance(ids,list) and len(ids)<=60000 and all(type(i) is int and i in r['ids'] for i in ids)
                        and len(set(ids))==len(ids)):
                    r['response']=ids
                pending[1].set()
                return {'ok':True}
            if data.get('op') in ('poll','sync'):
                if data.get('page')!=r['page']:return {'moved':True}
                if data['op']=='sync':
                    _set_members(r,data.get('members'))
                _update(r,data)
                state=_announce(r)
                if data['op']=='poll' and r.get('lookup'):state['lookup']=r['lookup'][0]
                return state
            source,target=data.get('source'),data.get('target')
            if data.get('op')!='locate' or source not in ('vmd','pymol','chimerax') or target not in (*NAMES,'settings') or target==source:
                raise ValueError('无效的窗口操作。')
            if data.get('id')!=r.get(source) or not _live(r,source):
                raise ValueError('此窗口已断开，请从网页重新打开。')
            if target=='chimerax' and chimerax_bridge.mode()=='offscreen':
                raise ValueError('当前使用离屏渲染，请从网页打开 ChimeraX 面板。')
            if target not in ('web','settings'):
                reply=_show(r,target)
                if reply.get('error'):raise ValueError(reply['error'])
                return {'text':'已定位到 '+NAMES[target]+'。'}
        return {'text':_web(r,target=='settings')}
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as exc:
        return {'error':str(exc)[:180] or '未能定位窗口。'}


def web_control(kind,data,dispatch):
    """Serialize each edit with opt-in changes, including the write to the desktop."""
    if kind=='pymol' and data.get('op') not in ('sync','detach'):return dispatch(data)
    if kind=='vmd' and data.get('kind')!='control':return dispatch(data)
    sid=data.get('id')
    if not isinstance(sid,str):return dispatch(data)
    with _lock:
        room=next((r for r in _rooms.values() if r.get(kind)==sid),None)
    if not room:return dispatch(data)
    with room['guard']:
        owner=data.get('page')==room['page']
        if data.get('op')=='detach' or data.get('detach') is True:
            if not owner:return {'ok':True}
            result=dispatch(data)
            _announce(room)
            return result
        if not (owner and data.get('version')==room['version'] and {'web',kind}.issubset(room['members'])):
            if kind=='pymol':
                allowed={'raise','settings'} if owner else set()
                data=dict(data,patch={k:v for k,v in data.get('patch',{}).items() if k in allowed})
            else:
                allowed={'tool','kind','id'}
                if owner:allowed.add('raise')
                data={k:v for k,v in data.items() if k in allowed}
        return dispatch(data)


def chimerax_control(data):
    """A tab must own both the project and the live session to drive ChimeraX."""
    if not isinstance(data,dict) or not shared_project.valid(data.get('page')):
        raise ValueError('缺少有效的网页标识。')
    if not shared_project.valid(data.get('project')):
        raise ValueError('缺少有效的项目标识。')
    op=data.get('op')
    allowed={'op','page','project'}
    if op=='open':
        allowed.update(('pdb','frames','label','demo','frame','selected','settings'))
        if set(data)-allowed or not isinstance(data.get('pdb'),str):
            raise ValueError('无效的 ChimeraX 结构请求。')
        if 'settings' in data:shared_project.clean_settings(data['settings'])
        if not isinstance(data.get('label','PDB'),str):
            raise ValueError('结构名称无效。')
        chimerax_bridge.scene(data['pdb'],data.get('frames'))
        return launch(data,'chimerax')
    allowed.update(('id','version'))
    if op in ('act','sync'):allowed.add('patch')
    if op not in ('act','sync','detach') or set(data)-allowed:
        raise ValueError('无效的 ChimeraX 操作或项目。')
    with _lock:r=_rooms.get(data['project'])
    if not r:raise ValueError('项目已结束。')
    with r['guard']:
        if r.get('page')!=data['page'] or not r.get('chimerax') or data.get('id')!=r['chimerax']:
            raise ValueError('此页面没有接管该 ChimeraX 会话。')
        if op=='sync':
            patch=data.get('patch',{})
            if not isinstance(patch,dict):
                raise ValueError('无效的同步参数。')
            if set(patch)-{'raise'} and not (type(data.get('version')) is int and
                    data['version']==r['version'] and {'web','chimerax'}.issubset(r['members'])):
                raise ValueError('ChimeraX 同步已停止或设置已变化。')
        reply=chimerax_bridge.handle(data)
        if op=='detach':_announce(r)
        return reply



def chimerax_connected(data):
    key=data.get('project')
    if not shared_project.valid(key):return False
    with _lock:r=_rooms.get(key)
    return bool(r and r['page']==data.get('page') and r.get('chimerax')==data.get('id') and _live(r,'chimerax'))
