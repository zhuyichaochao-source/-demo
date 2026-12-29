"""Exercise both provider wire protocols, with no external API or model access."""
from __future__ import annotations

import json
import os
import threading
import unittest
from unittest.mock import Mock, patch

import server
import workflow
from test_workflow import request


def response(text=None,*calls,reason=None):
    message={'role':'assistant','content':text}
    if calls:
        message.update(tool_calls=list(calls),reasoning_content='MUST NOT LEAK')
    return dict(model='wire-test',choices=[dict(message=message,finish_reason=reason or (
        'tool_calls' if calls else 'stop'))],usage=dict(prompt_tokens=20,completion_tokens=7,total_tokens=27))


def call(identifier,name,**args):
    return dict(id=identifier,type='function',function=dict(name=name,arguments=json.dumps(args)))


def data():
    return dict(request('以当前原子为中心旋转',provider='cloud',web_api=2,ui_api=1,
                        selected=1,geometry=dict(api=1,selected_serials=[238])),receipt_api=2)


def report(event,**overrides):
    d=dict(id=event['id'],seq=event['seq'],call_id=event['call_id'],
           request_id='request-abcdefghijklmnopqrstuvwxyz',
           receipt=dict(ok=True,text='真实回执',result=dict(atoms=327),
                        executor=dict(surface='web',engine='BioDesk 几何')))
    return dict(d,**overrides)


class FakeProvider:
    """Minimal HTTP client for server.complete, including rejected tools."""
    def __init__(self,*replies):
        self.replies=iter(replies)
        self.requests=[]

    def request(self,method,path,payload,headers):
        if method!='POST' or path!='/v1/chat/completions':
            raise AssertionError('wrong provider request')
        self.requests.append(json.loads(payload))

    def getresponse(self):
        value=next(self.replies)
        status,body=value if isinstance(value,tuple) else (200,value)
        reply=Mock(status=status)
        reply.read.return_value=json.dumps(body).encode()
        return reply

    def close(self):
        pass


class NativeTools(unittest.TestCase):
    def setUp(self):
        mode=patch.dict(os.environ,BIODESK_TOOL_MODE='auto')
        mode.start()
        self.addCleanup(mode.stop)

    def connect(self,*replies):
        c=FakeProvider(*replies)
        stub=patch.object(server,'connection',return_value=(c,{},'/v1'))
        stub.start()
        self.addCleanup(stub.stop)
        return c

    def test_skill_c_native_guidance_and_scene(self):
        c=self.connect(response(None,call('help_1','workspace__scene_guide',section=5)),response('ok'))
        self.assertEqual(workflow.step(data(),server.complete)['text'],'ok')
        message=c.requests[0]['messages'][0]['content']
        self.assertNotIn('每轮返回一个 JSON 对象',message)
        self.assertNotIn('{"call":',message)
        self.assertIn('先确定下一步缺少的原始证据',message)
        for line in workflow.loop.host_protocol().splitlines()[-5:]:
            self.assertEqual(message.count(line),1)
        self.assertIn('## 5.',c.requests[1]['messages'][-1]['content'])
        self.assertNotIn('## 6.',c.requests[1]['messages'][-1]['content'])

    def test_real_tool_protocol_call_id_feedback_and_cache(self):
        c=self.connect(response(None,call('rot_1','pymol__rotate',center='#238',axis='x',
            frames='current',scope='all',angle_deg=90)),response('已旋转'))
        first=workflow.step(data(),server.complete)
        self.assertEqual(first['call'],dict(tool='rotate',args=['all','x',90,'#238','current']))
        self.assertEqual(first['call_id'],'rot_1')
        tools={t['function']['name']:t['function'] for t in c.requests[0]['tools']}
        self.assertNotIn('vmd__desktop',tools)
        self.assertIn('pymol__rotate',tools)
        params=tools['pymol__rotate']['parameters']
        self.assertEqual(params['properties']['angle_deg'],{'type':'number'})
        self.assertFalse(params['additionalProperties'])
        for bad in [report(first,call_id='wrong'),report(first,seq=True),report(first,receipt={'ok':1})]:
            with self.assertRaises(ValueError):
                workflow.step(bad,server.complete)
        answer=workflow.step(report(first),server.complete)
        self.assertEqual(answer['text'],'已旋转')
        self.assertEqual(answer['inference']['protocol'],'native')
        self.assertEqual(answer['inference']['usage']['total_tokens'],54)
        self.assertEqual(answer['inference']['finish_reason'],'stop')
        self.assertEqual(answer['inference']['steps'][0]['call_id'],'rot_1')
        self.assertEqual(answer['inference']['steps'][0]['executor']['surface'],'web')
        self.assertTrue(answer['inference']['steps'][0]['ok'])
        last=c.requests[1]['messages']
        self.assertNotIn('MUST NOT LEAK',json.dumps(last))
        self.assertEqual(last[-2]['tool_calls'][0]['id'],'rot_1')
        self.assertEqual((last[-1]['role'],last[-1]['tool_call_id']),('tool','rot_1'))
        self.assertEqual(json.loads(last[-1]['content'])['receipt']['result']['atoms'],327)
        self.assertEqual(workflow.step(report(first),server.complete),answer)
        with self.assertRaisesRegex(ValueError,'改变'):
            workflow.step(report(first,receipt=dict(ok=False)),server.complete)
        self.assertEqual(len(c.requests),2)

    def test_duplicate_parallel_and_truncated_calls_cannot_mutate(self):
        c1=call('ambiguous','pymol__color',scope='all',color='蓝')
        for item in [response(None,c1,c1),response(None,c1,reason='length'),response(None,call('','pymol__scene')),
                     response(None,call('x','pymol__erase')),response(None,call('x','pymol__scene',wrong=True))]:
            with self.subTest(reason=item['choices'][0]['finish_reason']):
                self.connect(item)
                event=workflow.step(data(),server.complete)
                self.assertEqual(event['type'],'error')
                self.assertEqual(event['inference']['finish_reason'],item['choices'][0]['finish_reason'])
        self.connect(response(None,c1),response(None,c1))
        first=workflow.step(data(),server.complete)
        duplicate=workflow.step(report(first),server.complete)
        self.assertEqual(duplicate['type'],'error')
        self.assertIn('重复',duplicate['text'])

    def test_native_clarification_and_recall(self):
        prior=dict(turn=5,query='读数据',answer='已完成',status='answer',receipts=[])
        c=self.connect(response(None,call('old','recall_turn',turn=5)),response(None,
            call('clarify','ask',fields=['confirmation'],question='确认？',
                 proposal=dict(backend='pymol',call=dict(tool='color',args=['all','蓝'])))))
        event=workflow.step(dict(data(),archive=[prior]),server.complete)
        self.assertEqual(event['type'],'ask')
        self.assertEqual(event['proposal']['call']['args'],['all','蓝'])
        self.assertEqual(c.requests[1]['messages'][-1]['tool_call_id'],'old')

    def test_reject_tools_falls_back_only_on_explicit_capability_failure(self):
        bad=(400,{'error':{'code':'unsupported_parameter','param':'tools'}})
        c=self.connect(bad,response('{"use":"pymol"}'),response('{"call":{"tool":"scene","args":[]}}'),
                       response('{"answer":"完整"}'))
        first=workflow.step(data(),server.complete)
        answer=workflow.step(report(first),server.complete)
        self.assertEqual(answer['text'],'完整')
        self.assertEqual(answer['inference']['fallback'],'tools_unsupported')
        self.assertIn('回查先确定编号对象',c.requests[0]['messages'][0]['content'])
        self.assertTrue(c.requests[1]['messages'][0]['content'].startswith(workflow.loop.host_protocol()))
        self.assertEqual(['tools' in packet for packet in c.requests],[True,False,False,False])
        for code in (401,429,500):
            c=self.connect((code,{'error':{'message':'tools not supported'}}))
            event=workflow.step(data(),server.complete)
            self.assertEqual(event['type'],'error')
            self.assertIn(str(code),event['text'])
            self.assertEqual(len(c.requests),1)

    def test_only_unsupported_parallel_option_is_removed(self):
        c=self.connect((422,{'error':{'code':'unsupported_parameter','param':'parallel_tool_calls'}}),
                       response('完成'))
        answer=workflow.step(data(),server.complete)
        self.assertEqual(answer['text'],'完成')
        self.assertFalse(c.requests[0]['parallel_tool_calls'])
        self.assertNotIn('parallel_tool_calls',c.requests[1])
        self.assertEqual(c.requests[0]['tools'],c.requests[1]['tools'])

    def test_disabled_or_silently_ignored_tools(self):
        for mode in ('json','auto'):
            c=self.connect(response('{"answer":"OK"}'))
            with patch.dict(os.environ,BIODESK_TOOL_MODE=mode):
                event=workflow.step(dict(data(),provider='local'),server.complete)
            self.assertEqual(event['text'],'OK')
            self.assertEqual(event['inference']['protocol'],'json')
            self.assertEqual('tools' in c.requests[0],mode=='auto')

    def test_concurrent_delivery_reuses_original_result(self):
        c=self.connect(response(None,call('read','pymol__scene')),response('已读取'))
        event=workflow.step(data(),server.complete)
        results=[]
        barrier=threading.Barrier(3)
        def deliver():
            barrier.wait()
            results.append(workflow.step(report(event),server.complete))
        workers=[threading.Thread(target=deliver) for _ in range(3)]
        for worker in workers:worker.start()
        for worker in workers:worker.join()
        self.assertEqual(len(results),3)
        self.assertEqual(results,[results[0]]*3)
        self.assertEqual(len(c.requests),2)

    def test_workspace_dependent_data_tools(self):
        ctx=dict(data()['context'],data_api=1,player_distance=True,
            files=[dict(kind='table',backend='gromacs'),dict(kind='table',backend='openmm')])
        menu=workflow.interfaces(ctx)
        self.assertIn('cross_table',menu['workspace'])
        self.assertIn('player_distance',menu['vmd'])
        invalid=[('vmd','player_distance',[2,2,'pbc']),('vmd','player_distance',[2,1,'bad']),
                 ('workspace','cross_table',['a']*7)]
        for backend,tool,args in invalid:
            with self.assertRaises(ValueError):
                workflow.validate(menu,backend,dict(tool=tool,args=args))

    def test_large_menus_switch_to_typed_dispatch(self):
        ctx=dict(data()['context'],md_api=1,operation_api=1,player={'version':1},
                 frames=2,curve=True,shared={},vmd_desktop=True,pymol_desktop=True,
                 chimerax_api=1,chimerax_desktop=True,blastp=True,native=list(workflow.NATIVE),
                 files=[dict(backend=k,kind='table') for k in workflow.FILES])
        self.assertGreater(sum(map(len,workflow.interfaces(ctx).values())),124)
        c=self.connect(response(None,call('backend','use',backend='pymol')),
                       response(None,call('view','pymol__scene')),response('已读取'))
        event=workflow.step(dict(data(),context=ctx),server.complete)
        self.assertEqual(event['call_id'],'view')
        answer=workflow.step(report(event),server.complete)
        self.assertEqual(answer['text'],'已读取')
        self.assertTrue(all(len(r['tools'])<=128 for r in c.requests))
        self.assertEqual(c.requests[1]['messages'][-1]['tool_call_id'],'backend')


if __name__=='__main__':
    unittest.main()
