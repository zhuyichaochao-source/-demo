"""Per-turn OpenAI-compatible function calling adapter for BioDesk.

Only the current workspace's typed menu is exposed. Client messages never
supply the provider schema. The legacy JSON driver remains the single path for
validating and executing decisions, including proposals and history requests.
"""
from __future__ import annotations

import json
import os

import web_commands as web


class Cancelled(Exception):
    """The user stopped the job between two calls."""


class UnsupportedTools(ValueError):
    """The provider explicitly rejected the request's tools capability."""


def _function(name, description, properties, required=None):
    params = dict(type='object', properties=properties, additionalProperties=False,
                  required=list(properties) if required is None else required)
    return dict(type='function', function=dict(name=name, description=description, parameters=params))


# Where practical, give the model semantic names in addition to the ordered
# signature. Other tools retain their declared positional order a1, a2, ...
_FIELDS = {
    'color': 'scope color', 'cx_color': 'scope color', 'focus': 'scope', 'view': 'action',
    'cx_show_as': 'scope style',
    'show_as': 'scope style', 'turn': 'axis angle_deg', 'rotate': 'scope axis angle_deg center frames',
    'translate': 'scope dx dy dz frames', 'center_coordinates': 'scope x y z frames',
    'align_coordinates': 'scope reference frames', 'coordinates': 'scope offset',
    'measure': 'chain1 res1 atom1 chain2 res2 atom2', 'measure_geometry': 'metric scope',
    'frame': 'frame', 'cx_frame': 'frame', 'load_sample': 'sample', 'count_atoms': 'scope',
    'trajectory_stats': 'source metric scope start end reference',
    'atom_rmsf': 'source scope start end reference offset',
    'cross_table': 'left_file left_key left_value right_file right_key right_value mode',
    'cross_table_page': 'left_file left_key left_value right_file right_key right_value mode offset',
    'structure_move': 'target dx dy dz', 'structure_action': 'target action',
    'structure_style': 'target style', 'structure_color': 'target color', 'structure_animation': 'target effect',
    'player_distance': 'first_atom second_atom boundary', 'peak_step': 'file column',
    'at_time': 'file time column', 'table': 'file', 'lookup': 'file key value column',
    'run_simulation': 'steps temperature_K', 'panel': 'name', 'file_guide': 'topic',
    'scene_guide': 'section', 'operation_history': 'before', 'blastp': 'source chain',
}
_TYPES = {'i':'integer', 'n':'number', 's':'string'}
_NATIVE = """BioDesk 原生工具模式。按当前工作区和用户要求选软件，一次只调用一个函数。
函数名使用 软件__操作，参数用函数声明中的字段名，说明里的顺序与字段顺序相同。
收到真实工具回执后再决定下一步。executor 是实际执行端，不能将网页预览或读表说成启动了桌面软件。
需要补充信息时使用 ask。查旧记录仅用已提供的 recall_turn。最终直接用中文回复用户。
不要输出 JSON 指令、调用代码或模拟工具回执。"""
_COUNTS = ('prompt_tokens', 'completion_tokens', 'total_tokens')


def _json_action(raw):
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('模型未返回有效动作。')
    return json.loads(raw.strip().removeprefix('```json').removeprefix('```').strip().removesuffix('```'))


class Inference:
    """Convert one native call to an internal dispatch and one validated call.

    Synthetic dispatches never reach the provider. The next provider request
    has exactly one tool message with the original tool_call_id and receipt.
    """
    def __init__(self, data, complete, stop=None):
        self.data, self.complete = data, complete
        self.stop = stop
        self.model = data.get('model', '')
        self.mode = os.environ.get('BIODESK_TOOL_MODE','auto').strip().lower()
        if self.mode not in ('auto','native','json'):
            raise ValueError('BIODESK_TOOL_MODE 仅支持 auto、native 或 json。')
        self.native = self.mode == 'native' or (
            self.mode == 'auto' and getattr(complete, 'supports_tools', False) is True)
        # A stateless Responses API tool exchange needs its own private buffer
        # for encrypted items. Keep this transport local to this one inference.
        bind = getattr(complete, '__dict__', {}).get('bind_turn')
        if self.native and callable(bind):
            self.complete = bind(data)
        self.history = []
        self.calls = []
        self.ids = set()
        self.call_id = None
        self.next_call = None
        self.fallback = None
        self.active = None

    def configure(self, menu, instructions, recall):
        self.menu = menu
        self.prompt = _NATIVE + '\n' + instructions
        if web.enabled(self.data.get('context', {})):
            self.prompt += ('\n用 pymol__scene 读取网页结构清单和可用的来源注释。只对主结构用 pymol__focus 聚焦、pymol__show_as 调整局部表示。'
                            '主结构的 ChimeraX 表面和静电势着色用 pymol__view。')
            if 'structure_style' in menu.get('workspace',{}):
                self.prompt += '整份结构的表示、配色、动画分别用 workspace__structure_style、workspace__structure_color、workspace__structure_animation。'
            if 'structure_action' in menu.get('workspace',{}):
                self.prompt += '多结构显示位移用 workspace__structure_move，排列、复位、聚焦和显隐用 workspace__structure_action。'
            if 'chimerax' in menu:
                self.prompt += 'chimerax__cx_style 仅用于独立 ChimeraX 会话。'
        # Some providers cap the number of functions per request at 128.
        self.routed = sum(map(len,menu.values())) > 124
        if self.routed:
            self.prompt += '\n请先用 use 选择软件，切换软件也调用 use。'
        self.controls = []
        if self.routed:
            self.controls.append(_function('use', '选择软件并获取可调用的函数。',
                {'backend':dict(type='string', enum=list(menu))}))
        if recall:
            self.controls.append(_function('recall_turn', '按轮号读取已有对话和工具结果，首次 offset 为 0。',
                {'turn':dict(type='integer'), 'offset':dict(type='integer')}, ['turn']))
        proposal_call = dict(type='object', additionalProperties=False, required=['tool','args'],
            properties=dict(tool=dict(type='string'), args=dict(type='array',
                items={'anyOf':[dict(type='string'),dict(type='number')]})))
        proposal = dict(type='object', additionalProperties=False, required=['backend','call'],
            properties=dict(backend=dict(type='string',enum=list(menu)), call=proposal_call))
        self.controls.append(_function('ask', '提出澄清问题。只在用户要求确认时附加 proposal，使用 backend 和 call.tool、call.args 位置参数。',
            dict(question=dict(type='string'), fields=dict(type='array',items=dict(type='string')),
                 proposal=proposal), ['question','fields']))

    def schemas(self):
        schemas = list(self.controls)
        self.signatures = {}
        for backend, commands in self.menu.items():
            if self.routed and backend != self.active:
                continue
            for tool, (signature, description) in commands.items():
                name = backend+'__'+tool
                fields = _FIELDS.get(tool,'').split()
                if len(fields) != len(signature):
                    fields = [f'a{i+1}' for i in range(len(signature))]
                props = {k:dict(type=_TYPES[t]) for k,t in zip(fields,signature)}
                if name=='workspace__panel':
                    props['name']['enum'] = list(web.WEB_PANELS)
                if name=='chimerax__cx_show_as':
                    props['scope']['enum']=['selected']
                    props['style']['enum']=['球棍']
                if backend=='workspace' and (tool=='structure_move' or tool in web.STRUCTURE_OPTIONS):
                    props['target']['enum']=[*commands.structure_targets,*commands.display_names]
                    if tool in web.STRUCTURE_OPTIONS:
                        field,choices=web.STRUCTURE_OPTIONS[tool]
                        props[field]['enum']=list(choices)
                    else:
                        for axis in ('dx','dy','dz'):
                            props[axis].update(minimum=-web.MOVE_LIMIT,maximum=web.MOVE_LIMIT)
                if name=='pymol__view' and web.enabled(self.data.get('context', {})):
                    props['action']['enum'] = list(web.VIEW_ACTIONS)
                if name in ('workspace__cross_table','workspace__cross_table_page'):
                    props['mode']['enum']=['all','max','min']
                    if 'offset' in props:props['offset'].update(minimum=0,maximum=299999)
                self.signatures[name] = (backend,tool,fields)
                schemas.append(_function(name,description,props))
        return schemas

    def metadata(self):
        keys = {k for c in self.calls for k in c['usage']}
        totals = {k:sum(c['usage'].get(k,0) for c in self.calls) for k in keys}
        result = dict(protocol='native' if self.native else 'json', requests=len(self.calls),
                      finish_reason=self.calls[-1]['finish_reason'] if self.calls else None,
                      usage=totals, usage_complete=bool(self.calls) and
                      all(set(_COUNTS) <= set(c['usage']) for c in self.calls), steps=[dict(c) for c in self.calls])
        if self.fallback:
            result['fallback'] = self.fallback
        return result

    def _response(self, response):
        self.model = response.get('model') or self.model
        choice = response['choices'][0]
        reason = choice.get('finish_reason')
        info = response.get('usage') or {}
        usage = {k:info[k] for k in _COUNTS if isinstance(info,dict) and
                 type(info.get(k)) is int and info[k]>=0}
        self.calls.append(dict(finish_reason=reason,usage=usage))
        if reason in ('length','max_tokens'):
            raise ValueError('模型输出达到长度上限，未执行截断的动作。请查看已完成的步骤。')
        if reason not in (None,'stop','tool_calls'):
            raise ValueError('模型提前终止，未执行该动作。')
        return choice['message']

    def _action(self, item):
        name = item['function']['name']
        raw = item['function']['arguments']
        if not isinstance(raw,str) or len(raw)>12000:
            raise ValueError('原生工具参数格式错误或过长。')
        args = json.loads(raw)
        if not isinstance(args,dict):
            raise ValueError('原生工具参数应为对象。')
        if name=='ask' and set(args) in ({'question','fields'}, {'question','fields','proposal'}):
            return {'ask':args.pop('question'),**args}
        if name=='recall_turn' and set(args) in ({'turn'}, {'turn','offset'}):
            return dict(recall_turn=args['turn'],offset=args.get('offset',0))
        if name=='use' and self.routed and set(args)=={'backend'}:
            self.active = args['backend']
            return dict(use=self.active)
        if name not in self.signatures:
            raise ValueError('模型请求了未提供的函数。')
        backend, tool, fields = self.signatures[name]
        if set(fields)!=set(args):
            raise ValueError('原生工具参数名称不匹配。')
        if name=='pymol__view' and web.enabled(self.data.get('context', {})):
            args['action']=web.canonical_view_action(args['action'])
        call = dict(call=dict(tool=tool,args=[args[k] for k in fields]))
        if self.active==backend:
            return call
        self.next_call = call
        self.active = backend
        return dict(use=backend)

    def __call__(self, messages):
        if self.stop is not None and self.stop.is_set():
            raise Cancelled()
        if self.next_call:
            action, self.next_call = self.next_call, None
            return action
        if self.calls and messages[-1]['role']=='user':
            receipt=json.loads(messages[-1]['content']).get('receipt')
            if receipt:
                self.calls[-1]['ok']=receipt['ok']
                executor=receipt.get('executor')
                if isinstance(executor,dict):
                    self.calls[-1]['executor']={k:str(executor[k])[:64] for k in ('surface','engine') if k in executor}
        if self.native:
            if not self.history:
                # Explicit button confirmations can already have a real receipt.
                self.history = [dict(role='system',content=self.prompt), *messages[1:]]
            elif self.call_id:
                self.history.append(dict(role='tool',tool_call_id=self.call_id,
                                         content=messages[-1]['content']))
            self.call_id = None
            try:
                response = self.complete(self.data,self.history.copy(),tools=self.schemas())
            except UnsupportedTools:
                if self.mode!='auto' or self.calls:
                    raise
                self.native, self.fallback = False, 'tools_unsupported'
        if not self.native:
            response = self.complete(self.data,messages)
        message = self._response(response)
        if not self.native:
            return _json_action(message.get('content'))
        items = message.get('tool_calls')
        if not items:
            if self.calls[-1]['finish_reason']=='tool_calls':
                raise ValueError('模型未返回完整的工具调用。')
            text = message.get('content')
            if not isinstance(text,str) or not text.strip():
                raise ValueError('模型未提供回复或工具调用。')
            # Some local adapters silently ignore tools and emit their trained
            # JSON protocol. Only the initial, well-formed action may switch.
            if self.mode=='auto' and len(self.calls)==1:
                try:
                    action = _json_action(text)
                except ValueError:
                    action = None
                if isinstance(action,dict) and {'use','ask','recall_turn','answer','call'}.intersection(action):
                    self.native, self.fallback = False, 'legacy_response'
                    return action
            return dict(answer=text.strip())
        if not isinstance(items,list) or len(items)!=1:
            raise ValueError('一次只接受一个工具调用，并行请求均未执行。')
        item = items[0]
        cid = item.get('id') if isinstance(item,dict) else None
        if (not isinstance(cid,str) or not 0<len(cid)<=200 or not cid.isprintable() or
                not cid.strip() or cid in self.ids or item.get('type')!='function'):
            raise ValueError('工具调用标识无效或重复，未执行本次操作。')
        action = self._action(item)
        self.ids.add(cid)
        self.call_id = cid
        fn = item['function']
        self.calls[-1].update(call_id=cid,function=fn['name'])
        # Keep tool feedback and IDs, never hidden reasoning or arbitrary
        # provider metadata in transcripts, logs, or downstream prompts.
        safe_call = dict(id=cid,type='function',function=dict(name=fn['name'],arguments=fn['arguments']))
        self.history.append(dict(role='assistant',content=None,tool_calls=[safe_call]))
        return action
