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
EVENT_TIMEOUT=8.0


def _signal(room):
    '''Wake the project owner on explicit requests or window lifecycle events.'''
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
                guard=guard,wake=threading.Condition(guard),event=0,waiters=0,web_seq=0,web_ack=0,peers=None)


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
    """Read the current selection from the owner once on an explicit request."""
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


def _announce(r):
    """Publish window availability only. Each application owns its own view."""
    kinds=('pymol','vmd','chimerax')
    sessions=[_live(r,k) for k in kinds]
    peers={k:r[k] if s else None for k,s in zip(kinds,sessions)}
    if peers!=r['peers']:
        r['peers']=peers
        _signal(r)
        status=f"{int(bool(peers['pymol']))} {int(bool(peers['vmd']))}\n"
        for session in sessions:
            if not session:continue
            root=session.get('root') or session['path']
            tmp=root/'peers.tmp'
            try:
                tmp.write_text(status,encoding='utf8')
                tmp.replace(root/'peers.txt')
            except OSError:pass
    return dict(peers,seq=r['web_seq'],event=r['event'],
                closed={k:r[k] for k in kinds if not peers[k] and r.get(k)})


def _pdb(r):
    return r['frames'][r['frame']-1] if r['frames'] else r['pdb']


def _show(r,kind,initial_frame=1):
    show=bool(_live(r,kind))
    config=shared_project.settings(r['project'])
    if kind=='pymol':
        if show:
            reply=pymol_bridge.handle(dict(op='raise',id=r[kind]))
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
            reply=chimerax_bridge.handle(dict(op='raise',id=r[kind]))
        else:
            initial=(r['frames'] or [r['pdb']])[0]
            reply=chimerax_bridge.open_structure(initial,r['frames'],r['project'],initial_frame,r['label'],HOST)
    else:
        if show:
            reply=desktop_vmd.control({'id':r[kind],'raise':True})
            reply.update(id=r[kind],text='已定位到当前 VMD 窗口。')
        else:
            reply=desktop_vmd.open_structure((r['frames'] or [r['pdb']])[0],r['frames'],r['project'],config or None,r['label'])
    if 'error' not in reply and reply.get('id'):
        r[kind]=reply['id']
        _announce(r)
    return reply


def launch(data,kind):
    """Register a scene once, and serialize repeated opens from any connected window."""
    allowed={'page','project','pdb','frames','label','demo','frame','selected','settings'}
    allowed.update(('tool','desktop') if kind=='vmd' else ('op',))
    if not shared_project.valid(data.get('page')) or set(data)-allowed:
        raise ValueError('无效的窗口启动请求。')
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
        settings=data.get('settings')
        if settings:shared_project.configure(key,settings)
        # An explicit ChimeraX launch may choose the starting frame once.
        frame=r['frame'] if kind=='chimerax' and 'frame' in data else 1
        return _show(r,kind,frame)


def update_project(data):
    """Publish the read-only project summary and refresh the desktop model labels."""
    result=shared_project.web(data)
    key=data['project']
    with _lock:room=_rooms.get(key)
    if not room or 'settings' not in data:return result
    with room['guard']:
        config=shared_project.settings(key)
        if config and config!=room.get('display_settings'):
            for kind in ('pymol','chimerax'):
                session=_live(room,kind)
                if session and session.get('mode')!='offscreen':
                    try:pymol_bridge.write(session['root']/'settings.json',config)
                    except OSError:pass
            room['display_settings']=config
    return result


def open_simulation(job_id, settings=None):
    """Open a separate project for this trajectory. DCDs come only from completed local jobs."""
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


def _web(r):
    with r['guard']:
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
            if data.get('op')=='status':
                if data.get('page')!=r['page']:return {'moved':True}
                if set(data)-{'op','project','page','ack','operations'}:
                    raise ValueError('无效的窗口状态请求。')
                _update(r,data)
                state=_announce(r)
                if r.get('lookup'):state['lookup']=r['lookup'][0]
                return state
            source,target=data.get('source'),data.get('target')
            if data.get('op')!='locate' or source not in ('vmd','pymol','chimerax') or target not in NAMES or target==source:
                raise ValueError('无效的窗口操作。')
            if data.get('id')!=r.get(source) or not _live(r,source):
                raise ValueError('此窗口已断开，请从网页重新打开。')
            if target=='chimerax' and chimerax_bridge.mode()=='offscreen':
                raise ValueError('当前使用离屏渲染，请从网页打开 ChimeraX 面板。')
            if target!='web':
                reply=_show(r,target)
                if reply.get('error'):raise ValueError(reply['error'])
                return {'text':'已定位到 '+NAMES[target]+'。'}
        return {'text':_web(r)}
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as exc:
        return {'error':str(exc)[:180] or '未能定位窗口。'}


def web_control(kind,data,dispatch):
    """Only the current owner can query, raise or detach its own window."""
    allowed={'id','page','project'}
    if kind=='pymol':
        allowed.add('op')
        valid=data.get('op') in ('raise','status','detach')
    elif kind=='vmd':
        allowed.update(('tool','kind','raise','detach'))
        valid=(data.get('tool')=='VMD' and data.get('kind')=='control' and
               all(type(data.get(flag,False)) is bool for flag in ('raise','detach')))
    else:valid=False
    if not valid or set(data)-allowed or not shared_project.valid(data.get('project')):
        return {'error':'无效的窗口操作。'}
    with _lock:room=_rooms.get(data['project'])
    if not room:return {'error':'桌面项目已结束。'}
    with room['guard']:
        if data.get('page')!=room['page'] or room.get(kind)!=data.get('id') or not _live(room,kind):
            return {'error':'此页面没有接管该桌面窗口。'}
        result=dispatch(data)
        if data.get('op')=='detach' or data.get('detach') is True:_announce(room)
        return result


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
    allowed.add('id')
    if op=='act':allowed.add('patch')
    if op not in ('act','status','raise','detach') or set(data)-allowed:
        raise ValueError('无效的 ChimeraX 操作或项目。')
    with _lock:r=_rooms.get(data['project'])
    if not r:raise ValueError('项目已结束。')
    with r['guard']:
        if r.get('page')!=data['page'] or not r.get('chimerax') or data.get('id')!=r['chimerax']:
            raise ValueError('此页面没有接管该 ChimeraX 会话。')
        reply=chimerax_bridge.handle(data)
        if op=='detach':_announce(r)
        return reply



def chimerax_connected(data):
    key=data.get('project')
    if not shared_project.valid(key):return False
    with _lock:r=_rooms.get(key)
    return bool(r and r['page']==data.get('page') and r.get('chimerax')==data.get('id') and _live(r,'chimerax'))
