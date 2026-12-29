"""Exercise BioDesk's bridge, including its request/receipt transport, offline."""
import json
from unittest import TestCase
from unittest.mock import Mock

import workflow


def scripted(*steps, ask=None, text=None):
    """Turn explicit (backend, tool, *args) tuples into a stream of model messages."""
    actions = []
    active = None
    for backend, tool, *args in steps:
        if backend != active:
            actions.append({'use': backend})
            active = backend
        actions.append({'call': {'tool': tool, 'args': args}})
    if ask:
        actions.append({'ask': text or '请补充信息。', 'fields': [ask]})
    elif text is not None:
        actions.append({'answer': text})

    def decide(messages):
        if actions:
            return actions.pop(0)
        receipts = [json.loads(m['content'])['receipt'] for m in messages if
                    m['role']=='user' and 'receipt' in json.loads(m['content'])]
        return {'answer': '\n'.join(r.get('text') or r.get('error') or 'ok' for r in receipts) or '未执行操作。'}
    return decide


def completion(*steps, **kwargs):
    decide = scripted(*steps, **kwargs)
    def complete(data, messages):
        return {'model': 'scripted', 'choices': [{'message': {'content': json.dumps(decide(messages))}}]}
    return complete


def legacy_history(fallback=None, available=True):
    """Explicit fixture for testing the archived, offline history algorithm in isolation."""
    import reading_history
    def decide(messages):
        action = reading_history.policy_action(messages, archive_available=available)
        if action is not None:
            return action
        if fallback is not None:
            return fallback(messages)
        raise AssertionError('no offline history action')
    return decide


def request(query='读取当前结构', provider='local', **context):
    ctx = dict(files=[], native=[], frames=0, selected=0, step_ps=None)
    ctx.update(context)
    return dict(query=query, provider=provider, context=ctx, model='test-model')


FILES = [dict(name='simulation.log', backend='namd', kind='table'),
         dict(name='data.xvg', backend='gromacs', kind='table')]


def report(event, text, **result):
    return {'id': event['id'], 'seq': event['seq'],
            'receipt': {'ok': True, 'result': result, 'text': text}}


class WebWorkflowTest(TestCase):
    def step(self, data, complete=None):
        event = workflow.step(data, complete)
        for _ in range(3):
            if event['type'] != 'pending':
                break
            event = workflow.step({'id': event['id']}, complete)
        return event

    def test_cross_file_lookup_uses_returned_step(self):
        for step, dt, expected in [(250, .002, .5), (120, .005, .6)]:
            with self.subTest(step=step):
                def lookup_model(data,messages):
                    last=json.loads(messages[-1]['content'])
                    if 'workspace' in last: action={'use':'namd'}
                    elif last.get('dispatch')=='namd':
                        action={'call':{'tool':'peak_step','args':['simulation.log','TEMP']}}
                    elif last.get('dispatch')=='gromacs':
                        peak=json.loads(messages[-3]['content'])['receipt']['result']['x']
                        action={'call':{'tool':'at_time','args':['data.xvg',peak*dt,'Density']}}
                    elif 'x' in last['receipt']['result']: action={'use':'gromacs'}
                    else: action={'answer':'peak\nvalue'}
                    return {'choices':[{'message':{'content':json.dumps(action)}}]}
                event = self.step(request('最高温度时的密度', files=FILES, step_ps=dt),lookup_model)
                self.assertEqual(event['backend'], 'namd')
                self.assertEqual(event['call'], {'tool': 'peak_step', 'args': ['simulation.log', 'TEMP']})
                lookup = self.step(report(event, 'peak', x=step))
                self.assertEqual(lookup['backend'], 'gromacs')
                self.assertEqual(lookup['call'], {'tool': 'at_time', 'args': ['data.xvg', expected, 'Density']})
                answer = self.step(report(lookup, 'value', value=1001))
                self.assertEqual(answer['text'], 'peak\nvalue')
                self.assertNotIn(answer['id'], workflow._jobs)

    def test_missing_or_ambiguous_inputs_ask_before_lookup(self):
        for files, dt in [([], .002), (FILES, None), (FILES + [dict(FILES[0], name='other.log')], .002)]:
            answer = self.step(request('最高温度时的密度', files=files, step_ps=dt),completion(ask='file'))
            self.assertEqual(answer['type'], 'ask')
        self.assertEqual(self.step(request('最高温度时的密度', files=FILES, step_ps=-2))['type'], 'error')

    def test_selection_and_chain_scopes(self):
        for query, scope in [('把选中的原子染成蓝色', 'selected'), ('把 A 链染成蓝色', 'A'), ('全部改成蓝色', 'all')]:
            event = self.step(request(query, selected=2),completion(('pymol','color',scope,'蓝')))
            self.assertEqual(event['call'], {'tool': 'color', 'args': [scope, '蓝']})
            self.assertEqual(self.step(report(event, 'done'))['type'], 'answer')
        self.assertEqual(self.step(request('测量 A 链和 B 链 10 号残基距离'),completion(ask='atoms'))['type'], 'ask')

    def test_model_observes_real_browser_receipt_and_dynamic_menu(self):
        seen = []
        decisions = iter([{'use': 'pymol'}, {'call': {'tool': 'scene', 'args': []}}, {'answer': '17 atoms'}])

        def complete(data, messages):
            seen.append(json.loads(messages[-1]['content']))
            return {'model': 'actual', 'choices': [{'message': {'content': json.dumps(next(decisions))}}]}

        event = self.step(request(provider='local'), complete)
        self.assertEqual(event['call']['tool'], 'scene')
        self.assertNotIn('native', seen[1]['interfaces'])
        answer = self.step(report(event, '17 atoms', atoms=17))
        self.assertEqual(seen[-1]['receipt']['result']['atoms'], 17)
        self.assertEqual((answer['model'], answer['text']), ('actual', '17 atoms'))

    def test_bad_model_call_is_not_executed(self):
        bad = {'call': {'tool': 'measure', 'args': ['A', True, 'CA', 'B', 1, 'CA']}}
        decisions = iter([{'use': 'pymol'}, bad, bad])
        exchange = Mock()
        with self.assertRaisesRegex(ValueError, '重复'):
            workflow.run(request(), exchange, lambda _: next(decisions))
        exchange.assert_not_called()
        with self.assertRaisesRegex(ValueError, '没有提供'):
            workflow.validate(workflow.interfaces(request()['context']), 'pymol', {'tool': 'shell', 'args': []})

    def test_failed_browser_receipt_returns_to_model(self):
        first = self.step(request('最高温度时的密度', files=FILES, step_ps=.003),completion(('namd','peak_step','simulation.log','TEMP'),ask='column',text='请检查列名。'))
        event = self.step(dict(id=first['id'], seq=first['seq'], receipt={'ok': False, 'error': 'missing column'}))
        self.assertEqual((event['type'], event['text']), ('ask', '请检查列名。'))

    def test_task_isolation_wrong_sequence_and_cancel(self):
        a, b = (self.step(request(), completion(('pymol','scene'))) for _ in range(2))
        self.assertNotEqual(a['id'], b['id'])
        with self.assertRaisesRegex(ValueError, '序号'):
            self.step(dict(report(a, 'unexpected'), seq=9))
        self.assertEqual(self.step(dict(id=a['id'], cancel=True))['type'], 'cancelled')
        with self.assertRaisesRegex(ValueError, '过期'):
            self.step(report(a, 'too late'))
        self.assertEqual(self.step(report(b, 'ok'))['text'], 'ok')
