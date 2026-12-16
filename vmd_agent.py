"""Model interface and local file transport for the VMD/Tk desktop panel."""
import json
import threading
import time
import shared_project
import workflow


def answer(data,complete,resolve):
    import desktop_vmd
    key=data.get('id')
    if not isinstance(key,str) or not key:raise ValueError('VMD 连接不可用。')
    with desktop_vmd._lock:s=desktop_vmd._sessions.get(key)
    if not s:raise ValueError('VMD 窗口已关闭。')
    resolve(data,s['project'])
    current=desktop_vmd.control({'id':key})
    if 'error' in current:raise ValueError(current['error'])
    project=shared_project.snapshot(s['project'])
    project['vmd']=current
    ctx=dict(inside_vmd=True,files=[],native=[],frames=current['total'],selected=0,
             step_ps=None,vmd_frame=current['frame'],shared=project)
    data=dict(data,context=ctx)
    def execute(backend,call):
        args=call['args']
        if backend!='vmd':raise ValueError('此窗口仅可直接控制 VMD。')
        patch={}
        if call['tool']=='frame':patch={'frame':args[0]}
        elif call['tool']=='playback' and args[0] in ('播放','暂停'):patch={'playing':args[0]=='播放'}
        elif call['tool']!='trajectory':raise ValueError('未提供此操作。')
        r=desktop_vmd.control(dict(patch,id=key))
        if 'error' in r:return dict(ok=False,error=r['error'])
        return dict(ok=True,result=r,text=f"VMD 第 {r['frame']} / {r['total']} 帧，"+('播放中' if r['playing'] else '已暂停'))
    def infer(messages):
        res=complete(data,messages)
        raw=res['choices'][0]['message']['content'].strip()
        return json.loads(raw.removeprefix('```json').removeprefix('```').strip().removesuffix('```'))
    try:
        return workflow.run(data,execute,None if data.get('provider')=='rules' else infer)
    except (ValueError,KeyError,TypeError,PermissionError):
        raise
    except Exception:
        return dict(type='error',text='模型连接失败，请检查服务、网络和模型设置。')


def watch(s,key):
    import http.client
    root=s['path']
    def loop():
        last=''
        previous=None
        while s['proc'].poll() is None:
            time.sleep(.25)
            try:
                config=shared_project.settings(s['project'])
                if config!=previous:
                    source={'cloud':'云端 API','rules':'本地规则','local':'本地模型'}.get(config.get('provider'),'网页未连接')
                    caption=source+' '+config.get('model','')
                    tmp=root/'settings.tmp'
                    tmp.write_text(config.get('shortcut',shared_project.DEFAULT_SHORTCUT)+'\n'+caption,encoding='utf8')
                    tmp.replace(root/'settings.txt')
                    previous=config
                path=root/'question.txt'
                if not path.is_file():continue
                seq,provider,model,port,q=path.read_text(encoding='utf8').split('\n',4)
                if seq==last:continue
                last=seq
                host='127.0.0.1:18762'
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
