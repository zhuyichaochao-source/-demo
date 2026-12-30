"""Model interface and local file transport for the VMD/Tk desktop panel."""
import json
import os
import threading
import time
import desktop_followup
import shared_project
import workflow


def answer(data,complete,resolve):
    import desktop_vmd
    import workbench
    key=data.get('id')
    if not isinstance(key,str) or not key:raise ValueError('VMD 连接不可用。')
    with desktop_vmd._lock:s=desktop_vmd._sessions.get(key)
    if not s:raise ValueError('VMD 窗口已关闭。')
    data={k:data[k] for k in ('query','provider','model','port') if k in data}
    resolve(data,s['project'])
    workflow.require_provider(data)
    def status():
        with desktop_vmd._lock:
            if desktop_vmd._sessions.get(key) is not s:raise ValueError('VMD 窗口已关闭。')
        current=desktop_vmd.control({'id':key})
        if 'error' in current:raise ValueError(current['error'])
        return current
    def identity(state):
        picked=None
        if s.get('path'):
            try:picked=(s['path']/'picked.txt').read_text(encoding='ascii').strip()
            except FileNotFoundError:pass
        # During playback the displayed index advances without user input.
        frame=None if state['playing'] else state['frame']
        return key,state['total'],state['atoms'],state['playing'],frame,picked
    current=status()
    project=shared_project.snapshot(s['project'])
    project['vmd']=current
    ctx=dict(inside_vmd=True,files=[],native=[],frames=current['total'],selected=0,
             step_ps=None,vmd_frame=current['frame'],shared=project)
    data=dict(data,context=ctx)
    workbench.agent_history(data,s['project'],'vmd',key)
    def execute(backend,call):
        args=call['args']
        if backend!='vmd':raise ValueError('此窗口仅可直接控制 VMD。')
        patch={}
        if call['tool']=='frame':patch={'frame':args[0]}
        elif call['tool']=='playback' and args[0] in ('播放','暂停'):patch={'playing':args[0]=='播放'}
        elif call['tool']!='trajectory':raise ValueError('未提供此操作。')
        r=desktop_vmd.control(dict(patch,id=key))
        if 'error' in r:return dict(ok=False,error=r['error']),None
        return dict(ok=True,result=r,text=f"VMD 第 {r['frame']} / {r['total']} 帧，"+('播放中' if r['playing'] else '已暂停')),r
    infer=workflow.Inference(data,complete)
    try:
        return desktop_followup.run(s,data,current,identity,status,execute,infer)
    except (ValueError,KeyError,TypeError,PermissionError):
        raise
    except Exception:
        return dict(type='error',text='模型连接失败，请检查服务、网络和模型设置。')


def watch(s,key):
    import http.client
    import vmd_simulation
    vmd_simulation.watch(s)
    root=s['path']
    def loop():
        last=last_rank=last_link=''
        previous=None
        while s['proc'].poll() is None:
            time.sleep(.25)
            try:
                config=shared_project.settings(s['project'])
                if config!=previous:
                    source={'cloud':'云端 API','rules':'未连接模型','local':'本地模型'}.get(config.get('provider'),'网页未连接')
                    caption=source+' '+config.get('model','')
                    tmp=root/'settings.tmp'
                    tmp.write_text(config.get('shortcut',shared_project.DEFAULT_SHORTCUT)+'\n'+caption,encoding='utf8')
                    tmp.replace(root/'settings.txt')
                    previous=config
                path=root/'locate.txt'
                if path.is_file():
                    seq,target=path.read_text().split()
                    if seq!=last_link and seq.isascii() and seq.isdecimal():
                        last_link=seq
                        threading.Thread(target=_locate,args=(s,key,seq,target),daemon=True).start()
                path=root/'rank.txt'
                if path.is_file():
                    seq,provider,model,port,options=path.read_text(encoding='utf8').split('\n',4)
                    if seq!=last_rank and seq.isascii() and seq.isdecimal():
                        last_rank=seq
                        args=(s,key,seq,provider,model,port,options.split())
                        threading.Thread(target=_rank,args=args,daemon=True).start()
                path=root/'question.txt'
                if not path.is_file():continue
                seq,provider,model,port,q=path.read_text(encoding='utf8').split('\n',4)
                if seq==last:continue
                last=seq
                host='127.0.0.1:'+os.environ.get('BIODESK_PORT','18762')
                conn=http.client.HTTPConnection(host,timeout=180)
                try:
                    body=dict(id=key,provider=provider,model=model,port=port,query=q.strip())
                    conn.request('POST','/ai/vmd',json.dumps(body).encode(),
                                 {'Content-Type':'application/json','Origin':'http://'+host})
                    text=json.loads(conn.getresponse().read())['text']
                except Exception:
                    text='连接失败，请检查 BioDesk 服务和模型配置。'
                finally:conn.close()
                tmp=root/'answer.tmp'
                tmp.write_text(seq+'\n'+text,encoding='utf8')
                tmp.replace(root/'answer.txt')
            except (OSError,ValueError):
                if not root.exists():return
    threading.Thread(target=loop,daemon=True).start()


def _rank(s,key,seq,provider,model,port,ids):
    """Handle an explicit suggestion request independently of the chat mailbox."""
    import desktop_vmd
    import http.client
    host='127.0.0.1:'+os.environ.get('BIODESK_PORT','18762')
    conn=http.client.HTTPConnection(host,timeout=28)
    rank=[]
    try:
        current=desktop_vmd.control({'id':key})
        playing=current['playing']
        state=dict(surface='vmd',workspace='VMD',vmd=True,frames=current['total'],
                   frame=0 if playing else current['frame'],playing=playing,
                   recent=['play' if playing else 'frame'])
        body=dict(project=s['project'],provider=provider,model=model,port=port,
                  state=state,choices=ids)
        conn.request('POST','/recommend',json.dumps(body).encode(),
                     {'Content-Type':'application/json','Origin':'http://'+host})
        result=json.loads(conn.getresponse().read())
        rank=[i for i in result.get('rank',[]) if i in ids and i.isascii() and i.isalpha()]
    except Exception:
        pass
    finally:
        conn.close()
    try:
        tmp=s['path']/'ranked.tmp'
        tmp.write_text(seq+'\n'+' '.join(rank)+'\n',encoding='ascii')
        tmp.replace(s['path']/'ranked.txt')
    except OSError:
        pass  # The window was closed while the model was responding.


def _locate(s,key,seq,target):
    import workbench
    data=dict(project=s['project'],source='vmd',target=target,id=key,op='locate')
    reply=workbench.handle(data)
    try:
        tmp=s['path']/'located.tmp'
        tmp.write_text(seq+'\n'+(reply.get('text') or reply.get('error','定位失败。')),encoding='utf-8')
        tmp.replace(s['path']/'located.txt')
    except OSError:pass
