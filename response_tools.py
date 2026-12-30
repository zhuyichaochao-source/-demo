"""Per-turn adapter for OpenAI's stateless Responses function-calling protocol."""
import json
import cloud_settings


class ResponseTurn:
    def __init__(self, model, config, chat):
        self.model = model
        self.config = config
        self.chat = chat
        self.pending = []
        self.last_id = None

    def __call__(self, data, messages, *, tools=None):
        if not tools:
            return self.chat(data, messages)
        if cloud_settings.settings.current() != self.config:
            raise ValueError('本轮中途更换了云端配置，请重新发送指令。')
        if self.last_id is None:
            self.pending = [dict(role=m['role'], content=m['content']) for m in messages]
        else:
            receipt = messages[-1]
            if receipt.get('role') != 'tool' or receipt.get('tool_call_id') != self.last_id:
                raise ValueError('工具回执与本次调用不匹配。')
            self.pending.append(dict(type='function_call_output', call_id=self.last_id,
                                     output=receipt['content']))
        # Some menu arguments are optional. Disable implicit schema tightening.
        payload = dict(model=self.model, input=self.pending, store=False,
                       tools=[dict(type='function', strict=False, **t['function']) for t in tools],
                       parallel_tool_calls=False)
        conn, headers, path = cloud_settings.connect(self.config)
        try:
            conn.request('POST', path+'/responses', json.dumps(payload, allow_nan=False).encode(), headers)
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(_failure(response))
            result = json.loads(response.read(4_000_000))
        finally:
            conn.close()
        return self._normalize(result)

    def _normalize(self, result):
        status = result.get('status')
        if status == 'incomplete':
            raise ValueError('模型输出不完整，未执行本次工具调用。')
        if status != 'completed' or not isinstance(result.get('output'), list):
            raise ValueError('模型未完成响应，未执行本次工具调用。')
        calls, text = [], []
        for item in result['output']:
            kind = item.get('type')
            if kind == 'function_call':
                if item.get('status', 'completed') != 'completed':
                    raise ValueError('模型未返回完整的工具调用。')
                fn = dict(name=item['name'], arguments=item['arguments'])
                calls.append(dict(id=item['call_id'], type='function', function=fn))
            elif kind == 'message':
                for part in item.get('content', []):
                    if part.get('type') == 'output_text':
                        text.append(part['text'])
                    elif part.get('type') == 'refusal':
                        text.append(part['refusal'])
        message = dict(role='assistant', content=''.join(text) or None)
        if calls:
            message['tool_calls'] = calls
        if len(calls) == 1:
            self.last_id = calls[0]['id']
            # Replay exactly this turn's server-issued items to the same profile.
            # Never expose them to the UI, activity log or shared workspace.
            self.pending.extend(item for item in result['output']
                                if item.get('type') in ('reasoning', 'message', 'function_call'))
        else:
            self.pending.clear()
        usage = result.get('usage') or {}
        counts = {dest:usage[src] for src, dest in (
            ('input_tokens','prompt_tokens'), ('output_tokens','completion_tokens'),
            ('total_tokens','total_tokens')) if src in usage}
        choice = dict(message=message, finish_reason='tool_calls' if calls else 'stop')
        return dict(model=result.get('model') or self.model, choices=[choice], usage=counts)


def _failure(response):
    # Provider messages can contain private input. Surface only known fields.
    labels = {'tools', 'input', 'model', 'reasoning_effort', 'reasoning.effort',
              'parallel_tool_calls', 'store', 'invalid_function_parameters',
              'context_length_exceeded', 'unsupported_parameter', 'unsupported_value',
              'model_not_found', 'invalid_request_error', 'insufficient_quota'}
    hints = []
    try:
        error = json.loads(response.read(32768)).get('error', {})
        for key in ('code', 'param'):
            value = error.get(key)
            if isinstance(value, str) and value in labels:
                hints.append(value)
    except (ValueError, AttributeError, TypeError):
        pass
    return '模型接口返回 HTTP ' + str(response.status) + ''.join(' · '+s for s in hints)
