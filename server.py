from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json,http.client,subprocess,sys,os,threading,webbrowser
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
port=int(os.environ.get('BIODESK_PORT','18762'))
host='127.0.0.1:'+str(port)
import web_commands as web
actions=list(web.QUICK_STYLES)+['默认配色','放大','缩小','开始旋转','停止旋转','重置','载入双链示例','载入1CRN','测量首个 Cα 距离','PyMOL渲染']+[x+'色' for x in '蓝紫绿粉红黄橙青白']
import adapters
import simulations
import workflow
import pymol_bridge
import shared_project
import cloud_settings
import skill_profiles
import recommendations
import workbench
workbench.HOST=host
import vmd_agent
import chimerax_agent
actions+=adapters.actions+['打开ChimeraX','重置视角','撤销上次染色']+['选区'+x+'色' for x in '蓝紫绿粉红黄橙青白']

def connection(d):
    headers={'Content-Type':'application/json'}
    if d['provider']=='cloud':
        return cloud_settings.connect(cloud_settings.settings.current())
    if d['provider']!='local':raise ValueError()
    config=cloud_settings.local_settings.current()
    if config.base:
        return cloud_settings.connect(config,timeout=60)
    port=int(d['port'])
    if not 1024<=port<=65535:raise ValueError()
    return http.client.HTTPConnection('127.0.0.1',port,timeout=60),headers,'/v1'

def catalog(d):
    c=None
    try:
        local=d.get('provider')=='local'
        config=(cloud_settings.local_settings if local else cloud_settings.settings).current()
        if (local and config.base) or d.get('provider')=='cloud':
            if not config.key or not config.base:
                return {'error':'点击「接口设置」填写 API 地址和密钥。'}
            result=cloud_settings.probe(config)
            if config.model:result['preferred']=config.model
            return result
        c,headers,base=connection(d)
        c.timeout=10
        c.request('GET',base+'/models',headers=headers)
        r=c.getresponse()
        if r.status!=200:return {'error':f'模型列表 HTTP {r.status}，可手动输入'}
        ids=[x.get('id','') for x in json.loads(r.read(2000000))['data'] if isinstance(x,dict)]
        return {'models':list(dict.fromkeys(i for i in ids if isinstance(i,str) and 0<len(i)<=180))}
    except PermissionError:return {'error':'请先填写云端接口设置。'}
    except Exception:return {'error':'未读取到模型列表，可手动输入 ID'}
    finally:
        if c is not None:c.close()

def astra_version(name):
    parts=name.lower().split('-')
    if len(parts)!=3 or parts[0]!='gpt' or 'astra' not in parts[1:]:
        return ()
    values=(parts[2] if parts[1]=='astra' else parts[1]).split('.')
    if not all(v.isascii() and v.isdigit() for v in values):
        return ()
    return tuple(map(int,values))


def desktop_model(data,project=None):
    shared_project.resolve(data,project)
    if data.get('provider') not in ('local','cloud') or data.get('model','').strip():return
    choices=catalog(data)
    if choices.get('preferred'):
        data['model']=choices['preferred']
        return
    ids=choices.get('models',[])
    if data['provider']=='cloud':
        ids=sorted((i for i in ids if astra_version(i)),key=astra_version,reverse=True)
    else:
        ids=[i for i in ids if not any(t in i.lower() for t in ('embedding','audio','image','rerank','tts'))]
    if not ids:raise ValueError('未找到合适模型，请手动填写模型 ID。')
    data['model']=ids[0]


def _unsupported_tool_parameter(response):
    # Retry only an explicit capability rejection before any action. Never
    # reflect raw provider errors, request data, or credentials to the page.
    if response.status not in (400,422):
        return None
    try:
        body=json.loads(response.read(32768))
        issue=body.get('error',body) if isinstance(body,dict) else {}
        if isinstance(issue,dict) and issue.get('param') in ('tools','tool_choice','parallel_tool_calls') and issue.get('code') in (
                'unsupported_parameter','unsupported_value','not_supported'):
            return issue['param']
        text=issue.get('message') if isinstance(issue,dict) else issue
        value=text.lower() if isinstance(text,str) else ''
        if any(word in value for word in ('not supported','does not support','unsupported','unknown parameter',
                'not available','not enabled','--enable-auto-tool-choice','tool-call-parser')):
            if 'parallel_tool_calls' in value:
                return 'parallel_tool_calls'
            if any(key in value for key in ('tools','tool_choice','tool calling','function calling','tool use','tool calls')):
                return 'tools'
    except (ValueError,TypeError):
        pass
    return None


def complete(d, messages, *, timeout=None, tools=None):
    model=str(d.get('model','')).strip()
    if not model or len(model)>180:raise ValueError('请选择模型或输入模型 ID。')
    payload=dict(model=model,messages=messages)
    if tools:
        payload.update(tools=tools,parallel_tool_calls=False)
    while True:
        c,headers,base=connection(d)
        if timeout:c.timeout=timeout
        try:
            c.request('POST',base+'/chat/completions',json.dumps(payload,allow_nan=False).encode(),headers)
            r=c.getresponse()
            if r.status==200:
                return json.loads(r.read(1000000))
            unsupported=_unsupported_tool_parameter(r) if tools else None
            if unsupported=='parallel_tool_calls' and 'parallel_tool_calls' in payload:
                # The driver still rejects simultaneous edits on older providers.
                del payload['parallel_tool_calls']
                continue
            if unsupported in ('tools','tool_choice'):
                raise workflow.UnsupportedTools('当前模型接口不支持原生函数调用。')
            raise ValueError('模型接口返回 HTTP '+str(r.status))
        finally:
            c.close()


def _bind_turn(d):
    model=str(d.get('model','')).strip()
    if d.get('provider')=='cloud' and astra_version(model):
        config=cloud_settings.settings.current()
        if config.base.rstrip('/')=='https://api.openai.com/v1':
            # Chat Completions rejects Astra's default reasoning with functions.
            # Keep ordinary text requests and third-party providers unchanged.
            from response_tools import ResponseTurn
            return ResponseTurn(model,config,complete)
    return complete


complete.supports_tools=True
complete.bind_turn=_bind_turn


def plan(d):
    workflow.require_provider(d)
    if not isinstance(d.get('query'),str) or not 0<len(d['query'].strip())<=2000:
        return {'error':'请输入 1 至 2000 字的指令。'}
    model=str(d.get('model','')).strip()
    if not model or len(model)>180:return {'error':'请选择模型或输入模型 ID。'}
    prompt='Convert a molecular viewer request to a JSON array of exact UI actions from this list: '+json.dumps(actions,ensure_ascii=False)+'. Output only JSON. No code. For ordinary molecular surface use 表面. For ChimeraX-style surface use ChimeraX 表面. For Coulombic electrostatic potential use 静电势着色. These are inline viewer actions, never launch or control the desktop application for them. For illustrative spacefill use the single action 空间填充插画描边. 标准光照 and 插画描边 retain the current representation. For unrelated or unsupported requests return []. Choose the application, exact target and action order yourself. 打开 opens a workspace or desktop. 调用 invokes a native tool. 选区蓝色 targets the selection and 蓝色 targets the structure. Do not act if the user asks a question, withholds permission, requests confirmation or leaves a required choice unclear.'
    try:
        response=complete(d,[dict(role='system',content=prompt),dict(role='user',content=d['query'])])
    except PermissionError:return {'error':'请在右侧「接口设置」中填写 API 地址和密钥。'}
    except ValueError as exc:return {'error':str(exc)}
    raw=response['choices'][0]['message']['content']
    a=json.loads(raw.strip().removeprefix('```json').removeprefix('```').strip().removesuffix('```'))
    if isinstance(a,list):a=[web.canonical_view_action(x) for x in a]
    if not isinstance(a,list) or len(a)>10 or any(x not in actions for x in a):raise ValueError()
    return {'actions':a, 'model':response.get('model',model)}
class Handler(SimpleHTTPRequestHandler):
    def log_request(self,code='-',size='-'):
        if self.path not in ('/desktop','/chimerax','/tool','/project','/links','/simulation','/shared','/cloud','/skills') or code!=200:
            super().log_request(code,size)
    def send_head(self):
        # Apply the same public asset allowlist to both GET and HEAD. Never
        # fall back to a directory listing if index.html is unavailable.
        path=self.path.split('?',1)[0]
        if path=='/':
            self.path=path='/index.html'
        if self.headers.get('Host')!=host or path not in {
            '/index.html','/mol_engine.js','/scene.js','/data_charts.js','/data_tools.js',
            '/data_charts.css','/data_tools.css','/scene.css','/app.js','/workflow.js',
            '/table_actions.js','/geometry.js','/geometry_view.js','/geometry_panel.js',
            '/geometry.css','/session.js','/activity.js','/blast.js','/viewer.js','/viewer_axes.js',
            '/viewer_layout.js','/viewer_layout.css','/viewer_dialogs.css','/recommendations.js',
            '/palette.js','/links.js','/chimerax.js','/chimerax.css','/sample.js','/desktop.js',
            '/analysis.js','/workflow.css','/3Dmol-min.js','/models.js','/simulation.js',
            '/simulation.css','/md_files.js','/md_player.js','/workspace_sync.js',
            '/cloud_settings.js','/cloud_settings.css',
        }:
            return self.send_error(404)
        return super().send_head()
    def end_headers(self):
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cache-Control','no-store')
        super().end_headers()
    def do_POST(self):
        if self.headers.get('Host')!=host or self.headers.get('Origin')!='http://'+host or self.headers.get('Content-Type')!='application/json':return self.send_error(403)
        try:n=int(self.headers.get('Content-Length',0))
        except ValueError:return self.send_error(400)
        if self.path == '/shared':
            from desk_hub import workspace_request
            return workspace_request(self,n)
        if self.path in ('/cloud','/skills','/cx-surface'):
            # The shared service requires its per-user launch credential. A
            # standalone local server still requires the loopback Origin above.
            import hmac
            desk=getattr(self.server,'desk',None)
            if desk and not getattr(self,'browser_view',False):
                supplied=self.headers.get('X-BioDesk-Key','')
                if not supplied.isascii() or not hmac.compare_digest(supplied,desk.secret):
                    return self.send_error(403)
            if self.path=='/cx-surface':
                if not 0<n<=10*1024**2:return self.send_error(413)
                from cx_surface import generate,SurfaceError
                try:
                    query=json.loads(self.rfile.read(n))
                    data=generate(query)
                    mime='application/octet-stream'
                    status=200
                except (ValueError,RecursionError,SurfaceError) as exc:
                    code=str(exc) if isinstance(exc,SurfaceError) else 'input'
                    data=json.dumps({'error':code}).encode()
                    mime='application/json'
                    status=422
                self.send_response(status)
                self.send_header('Content-Type',mime)
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                try:self.wfile.write(data)
                except (BrokenPipeError,ConnectionResetError):pass
                return
            skills=self.path=='/skills'
            if not 0<n<=(skill_profiles.MAX_REQUEST if skills else 16384):return self.send_error(413)
            try:
                query=json.loads(self.rfile.read(n))
            except (ValueError,RecursionError):
                return self.send_error(400)
            try:
                result=skill_profiles.request(query) if skills else cloud_settings.request(query)
            except skill_profiles.Conflict as exc:
                result={'error':str(exc),'conflict':True}
            except ValueError as exc:
                result={'error':str(exc)}
            data=json.dumps(result).encode()
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            try:self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError):pass
            return
        if self.path=='/simulation' and n>2048:return self.send_error(413)
        if not 0<n<(35000000 if self.path in ('/tool','/desktop','/chimerax','/simulation/files','/data') else 4000000):return self.send_error(400)
        body=self.rfile.read(n)
        try:
            if self.path=='/data':
                import desk_data
                try:
                    result=desk_data.request(json.loads(body))
                except (ValueError,TypeError,RecursionError) as exc:
                    result={'error':str(exc)[:240]}
                except (ModuleNotFoundError, ImportError) as exc:
                    result={'error':f'请在 BioDesk Python 环境安装数据组件 {exc.name or ""}，参见 requirements-data.txt。'}
                data=json.dumps(result,allow_nan=False).encode();mime='application/json'
            elif self.path in ('/simulation','/simulation/files'):
                try:
                    payload=json.loads(body)
                    if self.path=='/simulation/files':
                        result=simulations.queue.custom(payload)
                    elif isinstance(payload,dict) and payload.get('op')=='vmd' and not set(payload)-{'op','id','settings'}:
                        result=workbench.open_simulation(payload.get('id'),payload.get('settings'))
                    else:
                        result=simulations.queue.request(payload)
                except (ValueError,TypeError,RecursionError) as exc:
                    result={'error':str(exc)[:180]}
                except OSError:
                    result={'error':'无法读取或保存本机任务文件，请检查磁盘和目录权限。'}
                if isinstance(result,bytes):
                    data=result;mime='application/octet-stream' if payload.get('op')=='dcd' else 'application/zip'
                else:
                    data=json.dumps(result).encode();mime='application/json'
            elif self.path=='/render':
                data=subprocess.run([sys.executable,'render.py'],input=body,capture_output=True,timeout=45,check=True).stdout
                if not data.startswith(b'\x89PNG'):raise ValueError()
                mime='image/png'
            elif self.path in ('/desktop','/tool','/chimerax','/links'):
                payload=json.loads(body)
                try:
                    if self.path=='/chimerax':
                        result=workbench.chimerax_control(payload)
                    elif self.path=='/links':
                        result=workbench.handle(payload)
                    elif self.path=='/desktop':
                        result=(workbench.launch(payload,'pymol') if payload.get('op')=='open'
                                else workbench.web_control('pymol',payload,pymol_bridge.handle))
                    elif payload.get('desktop') is True and payload.get('tool')=='VMD':
                        result=workbench.launch(payload,'vmd')
                    else:
                        result=(workbench.web_control('vmd',payload,adapters.invoke) if payload.get('tool')=='VMD' and payload.get('kind')=='control'
                                else adapters.invoke(payload))
                except (ValueError,KeyError,TypeError,OSError) as exc:
                    result={'error':str(exc)[:180] or '本机工具未完成操作。'}
                    if self.path=='/chimerax' and isinstance(payload,dict):
                        result['disconnected']=not workbench.chimerax_connected(payload)
                data=json.dumps(result).encode()
                mime='application/json'
            elif self.path=='/models':
                data=json.dumps(catalog(json.loads(body))).encode();mime='application/json'
            elif self.path in ('/workflow','/project','/ai/vmd','/ai/pymol','/ai/chimerax','/recommend'):
                try:
                    payload=json.loads(body)
                    if self.path=='/recommend':
                        event=recommendations.suggest(payload,lambda data,messages:complete(data,messages,timeout=14),desktop_model)
                    elif self.path=='/project':
                        event=workbench.update_project(payload)
                    elif self.path=='/ai/chimerax':
                        event=chimerax_agent.answer(payload,complete,desktop_model)
                    elif self.path=='/ai/vmd':
                        event=vmd_agent.answer(payload,complete,desktop_model)
                    else:
                        resolve_target=None
                        if self.path=='/ai/pymol' and 'id' not in payload:
                            context=payload['context']
                            key=payload.get('project')
                            desktop_model(payload,key)
                            if payload.get('previous'):
                                import desktop_followup
                                if payload.pop('follow_source',None)!=desktop_followup.source(payload):
                                    raise ValueError(desktop_followup.STALE)
                            shared_project.publish(key,'pymol',context.get('linked_pymol'))
                            context.update(inside_pymol=True,shared=shared_project.snapshot(key))
                            resolve_target=workbench.agent_history(payload,key,'pymol',payload.get('window'))
                            if context.get('linked_pymol'):
                                context['shared']['pymol']=context['linked_pymol']
                        if self.path=='/workflow' and 'id' not in payload and shared_project.valid(payload.get('project')):
                            payload['context']['shared']=shared_project.snapshot(payload['project'])
                        event=workflow.step(payload,complete,resolve_target)
                except PermissionError:
                    event={'type':'error','text':'请检查云端接口配置。'}
                except (ValueError,TypeError,KeyError) as exc:
                    event={'type':'error','text':str(exc)[:260]}
                data=json.dumps(event).encode()
                mime='application/json'
            elif self.path=='/plan':
                data=json.dumps(plan(json.loads(body))).encode();mime='application/json'
            else:return self.send_error(404)
        except Exception as e:
            print(type(e).__name__,flush=True)
            return self.send_error(502)
        self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass
if __name__=='__main__':
    if '--quiet' not in sys.argv and not os.environ.get('BIODESK_PORT'):
        import desk_hub
        webbrowser.open(desk_hub.url(desk_hub.ensure(use_installed=True)))
        sys.exit(0)
    try:s=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    except OSError:sys.exit(f'端口 {port} 已占用，请检查 BioDesk 是否已启动。')
    if '--quiet' not in sys.argv:webbrowser.open('http://'+host)
    s.serve_forever()
