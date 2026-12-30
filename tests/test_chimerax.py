"""Protocol, ownership and model boundaries. No installed ChimeraX or API is required."""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import uuid

import chimerax_agent as agent
import chimerax_bridge as cx
import chimerax_session as native
import shared_project
import workbench
import workflow
from test_workflow import scripted

SAMPLE = json.loads((cx.ROOT/'models.js').read_text().split('=',1)[1])[1]
CTX = dict(web_api=2,files=[],native=[],step_ps=None,frames=0,selected=0,
           chimerax_api=1,chimerax_desktop=True,shared={})
SUMMARY = dict(atoms=12,residues=3,chains=2,total=1,frame=1,style='球棍',selected=2,mode='desktop')


class SceneTest(unittest.TestCase):
    def test_focus_fits_both_desktop_and_snapshot(self):
        scene = native.Scene.__new__(native.Scene)
        scene.cmd = Mock()
        scene.session = Mock()
        view = scene.session.main_view
        selected = Mock()
        for size in [(520, 920), (960, 720), (1600, 900)]:
            with self.subTest(size=size):
                view.window_size = size
                view.camera.view_all.reset_mock()
                scene.fit('(#1 & sel)', selected)
                if size == (520, 920):
                    view.camera.view_all.assert_called_once_with(
                        selected.scene_bounds, window_size=(960, 720), pad=0.18)
                else:
                    view.camera.view_all.assert_not_called()

    def test_pdb_and_frames(self):
        text,ids,n = cx.scene('REMARK do not use this\n'+SAMPLE)
        self.assertNotIn('REMARK',text)
        self.assertEqual((ids,n),(list(range(1,13)),1))
        text,ids,n = cx.scene(SAMPLE,[SAMPLE]*3)
        self.assertEqual((text.count('MODEL'),len(ids),n),(3,12,3))
        atom = next(line for line in SAMPLE.splitlines() if line.startswith('ATOM'))
        for bad in ('', 'HEADER PDB\nEND', SAMPLE+'\n'+atom, atom[:30]+'     NaN'+atom[38:],
                    'MODEL 1\n'+atom+'\nMODEL 2\n'+atom,atom[:6]+' abcd'+atom[11:]):
            with self.assertRaises(ValueError):
                cx.scene(bad)
        for frames in ([],[None],[SAMPLE,SAMPLE.replace('GLY B','GLY A')],[SAMPLE]*121):
            with self.assertRaises(ValueError):
                cx.scene(SAMPLE,frames)

    def test_no_interpreter_paths_or_untyped_edits(self):
        for bad in ({'cmd':'open'}, {'path':'file'}, {'style':'unknown'}, {'image':'here'},
                    {'scope':'all'}, {'scope':'all','color':'red'}, {'frame':True}, {'selected':[False]},
                    {'frame':3},{'selected':[5]},{'selected':[1,1]}, {'raise':1},
                    {'selected':[1],'distance':True}, {'distance':'true'}, {'pair':[1]},
                    {'pair':[1,1]}, {'pair':[1,3]}, {'pair':[1,True]}, {}, []):
            with self.assertRaises(ValueError,msg=str(bad)):
                cx.validate_patch(bad,{1,2},2,explicit=True)
        for bad in ({'color':'蓝','scope':'all'}, {'distance':True}, {'image':True}):
            with self.assertRaises(ValueError):
                cx.validate_patch(bad,{1},1,explicit=False)
        for good in ({'frame':2},{'selected':[]},{'style':'分子表面'},{'color':'蓝','scope':'selected'},{'pair':[1,2]}):
            self.assertEqual(good,cx.validate_patch(good,{1,2},2,explicit=True))
        with patch.dict(os.environ,BIODESK_CHIMERAX='/definitely-missing/chimerax'):
            self.assertIsNone(cx.find())

    def test_offscreen_in_headless_linux(self):
        with patch.object(cx.sys,'platform','linux'),patch.dict(os.environ,{},clear=True):
            self.assertEqual(cx.mode(),'offscreen')
            os.environ['DISPLAY']=':1'
            self.assertEqual(cx.mode(),'desktop')
            os.environ['BIODESK_CHIMERAX_MODE']='offscreen'
            self.assertEqual(cx.mode(),'offscreen')

    def test_status_rejects_wrong_frame_or_serials(self):
        session=dict(id='private',ids=set(range(1,13)),mode='desktop',total=1)
        packet=dict(SUMMARY,selected=[2,10])
        self.assertEqual(cx._status(session,packet)['summary'],SUMMARY)
        for bad in (dict(total=2),dict(atoms=13),dict(selected=[100]),dict(frame=3),
                    dict(distance=float('inf')),dict(fatal='模型已关闭')):
            with self.assertRaises(ValueError):
                cx._status(session,dict(packet,**bad))

    def test_local_balls_require_one_explicit_scoped_action(self):
        local=dict(scope='selected',show_as='球棍')
        self.assertEqual(cx.validate_patch(local,{1,2},1,explicit=True),local)
        with self.assertRaises(ValueError):cx.validate_patch(local,{1,2},1,explicit=False)
        for bad in (dict(show_as='球棍'),dict(local,scope='all'),dict(local,show_as='丝带'),
                    dict(local,style='球棍'),dict(local,color='蓝'),dict(local,selected=[1])):
            with self.assertRaises(ValueError):cx.validate_patch(bad,{1,2},1,explicit=True)

    def test_local_readback_never_promotes_a_partial_or_unknown_result(self):
        session=dict(id='private',ids=set(range(1,13)),mode='desktop',total=1)
        packet=dict(SUMMARY,selected=[2,10],style='空间填充')
        for invalid in (-1,True,1.5,3):
            with self.assertRaises(ValueError):
                cx._status(session,dict(packet,selected_ball_stick=invalid))
        for state in (packet,dict(packet,selected_ball_stick=1),dict(packet,selected=[],selected_ball_stick=0)):
            self.assertFalse(agent.receipt(cx._status(session,state),'cx_show_as')['ok'])
        actual=cx._status(session,dict(packet,selected_ball_stick=2))
        result=agent.receipt(actual,'cx_show_as')
        self.assertTrue(result['ok'])
        self.assertEqual(result['result'],dict(SUMMARY,scope='selected',style='空间填充',affected=2,
                                              selected_ball_stick=2,local_style='球棍'))
        self.assertNotIn('private',repr(result))
        self.assertNotIn('[2, 10]',repr(result))


class OwnershipTest(unittest.TestCase):
    def test_no_raw_launch_or_invalid_settings(self):
        request=dict(op='open',project=uuid.uuid4().hex,page=uuid.uuid4().hex,pdb=SAMPLE)
        with patch.object(workbench,'launch') as launch:
            for update in (dict(path='file'),dict(command='help'),dict(settings='bad'),dict(pdb='bad'),dict(label=[])):
                with self.assertRaises(ValueError):
                    workbench.chimerax_control(dict(request,**update))
            launch.assert_not_called()

    def test_native_selection_needs_fresh_owner_response(self):
        project,page=uuid.uuid4().hex,uuid.uuid4().hex
        room=workbench._create(dict(project=project,page=page,pdb=SAMPLE))
        room.update(chimerax='session',selected=[1,2])
        with patch.dict(workbench._rooms,{project:room}),patch.object(workbench,'_live',return_value=True), \
                patch.object(cx,'handle',return_value={'ok':True}) as send, ThreadPoolExecutor(1) as pool:
            for ids in ([],[2,10],[10,10],[99999]):
                job=pool.submit(workbench.send_selection_to_chimerax,project,'session')
                for _ in range(100):
                    if room.get('lookup'):break
                    time.sleep(.01)
                query=room['lookup'][0]
                request=dict(op='atoms',project=project,page=page,request=query['request'],ids=ids)
                self.assertIn('error',workbench.handle(dict(request,page=uuid.uuid4().hex)))
                self.assertIn('error',workbench.handle(dict(request,request='old')))
                self.assertTrue(workbench.handle(request)['ok'])
                if ids==[2,10]:
                    self.assertTrue(job.result(timeout=2)['ok'])
                    send.assert_called_once_with(dict(op='act',id='session',patch=dict(selected=ids)))
                else:
                    with self.assertRaises(ValueError):job.result(timeout=2)
                self.assertNotIn('lookup',room)
                self.assertNotIn('members',room)
            self.assertEqual(send.call_count,1)

    def test_only_explicit_owner_actions_can_change_chimerax(self):
        project,page=uuid.uuid4().hex,uuid.uuid4().hex
        body=dict(id='session',project=project,page=page,op='act',patch={'selected':[2]})
        r=workbench._create(dict(project=project,page=page,pdb=SAMPLE))
        r.update(chimerax='session')
        with tempfile.TemporaryDirectory() as folder:
            proc=Mock()
            proc.poll.return_value=None
            state=dict(project=project,proc=proc,root=Path(folder))
            with patch.dict(workbench._rooms,{project:r}),patch.dict(cx.sessions,{'session':state}), \
                    patch.object(cx,'handle',return_value={'ok':True}) as handler:
                for update in (dict(page=uuid.uuid4().hex),dict(id='other'),dict(project=uuid.uuid4().hex),
                               dict(op='detach',page=uuid.uuid4().hex),dict(version=0),dict(op='sync'),
                               dict(op='status'),dict(op='raise')):
                    with self.assertRaises(ValueError):
                        workbench.chimerax_control(dict(body,**update))
                handler.assert_not_called()
                self.assertTrue(workbench.chimerax_control(dict(body,op='act'))['ok'])
                for op in ('status','raise'):
                    self.assertTrue(workbench.chimerax_control(dict(id='session',project=project,page=page,op=op))['ok'])
                resumed=workbench.handle(dict(op='resume',project=project,page=page))
                self.assertEqual(resumed['chimerax'],'session')
                self.assertNotIn('sync',resumed)
                proc.poll.return_value=0
                self.assertFalse(workbench.chimerax_connected(body))


class AgentTest(unittest.TestCase):
    def ask(self,query,*actions,**options):
        self.calls=[]
        def exchange(backend,call):
            self.calls.append((backend,call['tool'],*call['args']))
            return dict(ok=True,result={},text='回执')
        return workflow.run(dict(context=dict(CTX,**options),query=query),exchange,
                            scripted(*[('chimerax',*a) for a in actions]))

    def test_multi_tool_actions_and_pause(self):
        self.ask('打开 ChimeraX，把网页选区发过去，染成蓝色，聚焦并导出图片',
                 ('desktop',),('cx_selection',),('cx_color','selected','蓝'),('cx_focus','selected'),('cx_image',),selected=2)
        self.assertEqual(self.calls,[('chimerax','desktop'),('chimerax','cx_selection'),
            ('chimerax','cx_color','selected','蓝'),('chimerax','cx_focus','selected'),('chimerax','cx_image')])
        self.ask('选中 2 和 10 号原子并测距',('cx_pick','2,10'),('cx_distance',),inside_chimerax=True)
        self.assertEqual(self.calls,[('chimerax','cx_pick','2,10'),('chimerax','cx_distance')])
        self.ask('测量选中2个原子的距离',('cx_distance',),inside_chimerax=True)
        self.assertEqual(self.calls,[('chimerax','cx_distance')])
        self.ask('在 ChimeraX 中切换到第 2 帧显示分子表面',('cx_frame',2),('cx_style','分子表面'),
                 linked_chimerax=dict(SUMMARY,total=2))
        self.assertEqual(self.calls,[('chimerax','cx_frame',2),('chimerax','cx_style','分子表面')])
        for q in ('先不要打开 ChimeraX','暂不染色，等我确认','请勿导出图片','别打开 ChimeraX',
                  '如何显示分子表面？','怎么把选区染成蓝色？','什么是球棍？','能否导出 PNG？'):
            self.ask(q,inside_chimerax=True)
            self.assertFalse(self.calls)
        self.ask('打开 ChimeraX',chimerax_desktop=False)
        self.assertFalse(self.calls)

    def test_local_balls_use_only_the_live_chimerax_selection(self):
        call=dict(tool='cx_show_as',args=['selected','球棍'])
        empty=dict(CTX,selected=2,linked_chimerax=dict(SUMMARY,selected=0))
        with self.assertRaisesRegex(ValueError,'选区为空'):agent.check_call(empty,call)
        for args in (['all','球棍'],['selected','分子表面'],['selected'],['球棍','selected']):
            with self.assertRaises(ValueError):agent.validate('cx_show_as',args)
        self.assertEqual(agent.native_patch('cx_show_as',call['args']),dict(scope='selected',show_as='球棍'))
        self.assertEqual(agent.native_patch('cx_style',['球棍']),dict(style='球棍'))
        events=[dict(backend='chimerax',call=dict(tool='cx_pick'),receipt=dict(ok=True,result=SUMMARY))]
        agent.check_call(empty,call,events)
        events.append(dict(backend='chimerax',call=dict(tool='cx_clear'),receipt=dict(ok=True,result={})))
        with self.assertRaisesRegex(ValueError,'选区为空'):agent.check_call(empty,call,events)

    def test_selected_ball_and_color_chain_for_both_model_protocols(self):
        from test_native_tools import response, call
        actions=[('cx_show_as',['selected','球棍']),('cx_color',['selected','蓝'])]
        state=dict(SUMMARY,style='丝带',selected_ball_stick=2)
        for mode in ('native','json'):
            with self.subTest(mode=mode),patch.dict(os.environ,BIODESK_TOOL_MODE=mode):
                if mode=='native':
                    replies=iter([response(None,call('s','chimerax__cx_show_as',scope='selected',style='球棍')),
                                  response(None,call('c','chimerax__cx_color',scope='selected',color='蓝')),
                                  response('已显示并染色')])
                else:
                    replies=iter([response('{"use":"chimerax"}'),
                                  *[response(json.dumps(dict(call=dict(tool=t,args=a)))) for t,a in actions],
                                  response('{"answer":"已显示并染色"}')])
                seen=[]
                def complete(data,messages,tools=None):
                    if tools:
                        schema=next(t['function'] for t in tools if t['function']['name']=='chimerax__cx_show_as')
                        props=schema['parameters']['properties']
                        self.assertEqual((props['scope']['enum'],props['style']['enum']),(['selected'],['球棍']))
                    seen.append(messages[-1])
                    return next(replies)
                calls=[]
                def exchange(backend,cmd):
                    self.assertEqual(backend,'chimerax')
                    calls.append((cmd['tool'],cmd['args']))
                    return agent.receipt(dict(summary=state),cmd['tool'])
                data=dict(context=dict(CTX,inside_chimerax=mode=='native',linked_chimerax=SUMMARY),
                          query='在 ChimeraX 中把选区显示为球棍并染成蓝色')
                result=workflow.run(data,exchange,workflow.Inference(data,complete))
                self.assertEqual(calls,actions)
                self.assertEqual(result['text'],'已显示并染色')
                local=json.loads(seen[-2]['content'])['receipt']['result']
                self.assertEqual((local['selected_ball_stick'],local['local_style'],local['style']),(2,'球棍','丝带'))

    def test_pair_read_does_not_replace_selection_or_use_an_old_pair(self):
        self.ask('测量 1 号原子和 2 号原子之间的距离',('cx_pair',1,2),inside_chimerax=True)
        self.assertEqual(self.calls,[('chimerax','cx_pair',1,2)])
        self.ask('选中 2 号和 10 号原子并测距',('cx_pick','2,10'),('cx_distance',),inside_chimerax=True)
        self.assertEqual(self.calls,[('chimerax','cx_pick','2,10'),('chimerax','cx_distance')])
        self.ask('把网页选区发送到 ChimeraX，测量这两个原子的距离',('cx_selection',),('cx_distance',),inside_chimerax=True,chimerax_page=True)
        self.assertEqual(self.calls,[('chimerax','cx_selection'),('chimerax','cx_distance')])

    def test_restricted_model_calls(self):
        menu=workflow.interfaces(dict(CTX,inside_chimerax=True))
        self.assertEqual(set(menu),{'chimerax'})
        for tool,args in [('cx_color',['all','绿;']),('cx_style',['超强']),('cx_frame',[True]),
                          ('cx_pick',['2,2']),('cx_pick',['1-20']),('desktop',[]),
                          ('cx_image',['output']),('cx_selection',[]),('run',['help'])]:
            with self.assertRaises(ValueError):
                workflow.validate(menu,'chimerax',dict(tool=tool,args=args))
        for tool,args in [('cx_pair',[1,True]),('cx_pick',['2,02']),('cx_pick',['７,9']),
                          ('cx_pick',['10,']),('cx_pick',['100000']),('cx_pick',['1'*6]),
                          ('cx_pick',[','.join(map(str,range(65)))]),('cx_focus',['local']),
                          ('cx_style',[]),('cx_image',['path']),('cx_frame',[0]),('run',[])]:
            with self.subTest(tool=tool,args=args), self.assertRaises(ValueError):
                agent.validate(tool,args)
        with self.assertRaisesRegex(ValueError,'打开'):
            agent.check_call(CTX,dict(tool='cx_image',args=[]))
        with self.assertRaisesRegex(ValueError,'选区为空'):
            agent.check_call(dict(CTX,linked_chimerax=dict(SUMMARY,selected=0)),
                             dict(tool='cx_color',args=['selected','蓝']))
        with self.assertRaisesRegex(ValueError,'网页'):
            agent.check_call(dict(CTX,linked_chimerax=SUMMARY),dict(tool='cx_selection',args=[]))
        with self.assertRaisesRegex(ValueError,'摘要'):
            agent.check_call(dict(CTX,linked_chimerax=dict(SUMMARY,total='1')),
                             dict(tool='cx_frame',args=[1]))

    def test_trace_receipts_supersede_initial_selection_and_frame_limit(self):
        def entry(tool,result,ok=True):
            return dict(backend='chimerax',call=dict(tool=tool),receipt=dict(ok=ok,result=result))
        distance=dict(tool='cx_distance',args=[])
        failed=entry('desktop',SUMMARY,False)
        with self.assertRaisesRegex(ValueError,'打开'):
            agent.check_call(CTX,distance,[failed])
        opened=entry('desktop',dict(SUMMARY,selected=0))
        with self.assertRaisesRegex(ValueError,'两个'):
            agent.check_call(CTX,distance,[opened])
        picked=entry('cx_pick',SUMMARY)
        agent.check_call(CTX,distance,[opened,picked])
        with self.assertRaisesRegex(ValueError,'帧号'):
            agent.check_call(CTX,dict(tool='cx_frame',args=[2]),[opened,picked])
        with self.assertRaisesRegex(ValueError,'两个'):
            agent.check_call(CTX,distance,[opened,picked,entry('cx_clear',dict(SUMMARY,selected=0))])
        with self.assertRaisesRegex(ValueError,'两个'):
            agent.check_call(CTX,distance,[opened,picked,entry('cx_clear',{})])
        ctx=dict(CTX,linked_chimerax=dict(SUMMARY,selected=0))
        agent.check_call(ctx,dict(tool='cx_pair',args=[2,10]))
        agent.check_call(ctx,dict(tool='cx_focus',args=['all']))
        with self.assertRaisesRegex(ValueError,'当前窗口'):
            agent.check_call(dict(ctx,inside_chimerax=True),dict(tool='cx_receive',args=[]))

    def test_offline_dataset_builder_entry_points(self):
        self.assertEqual(agent.recipe('选择2和10',dict(CTX,linked_chimerax=SUMMARY)),
                         ([('cx_pick','2,10')],None))

    def test_scripted_choice_is_not_reparsed_as_a_command(self):
        with patch.dict(sys.modules,offline_chimerax=None):
            self.ask('在 ChimeraX 把这两个标记为活动端点。',('cx_pick','2,10'),linked_chimerax=SUMMARY)
            self.assertEqual(agent.serials('2,10'),[2,10])
            agent.validate('cx_pick',['2,10'])
        self.assertEqual(self.calls,[('chimerax','cx_pick','2,10')])

    def test_model_chooses_interface_and_reports_distance(self):
        ctx=dict(CTX,linked_chimerax=SUMMARY)
        exchange=Mock(return_value=dict(ok=True,result={'distance_A':1.2},text='1.200 Å'))
        data=dict(context=ctx,query='在 ChimeraX 测量 1 号原子和 2 号原子之间的距离')
        decisions=iter([{'use':'chimerax'},{'call':{'tool':'cx_pair','args':[1,2]}},{'answer':'1.200 Å'}])
        def guess(messages):
            last=json.loads(messages[-1]['content'])
            if 'request' in last:
                self.assertNotIn('required_order',last['workspace'])
                self.assertIn('pymol=PyMOL',messages[0]['content'])
            elif 'dispatch' in last:
                self.assertTrue(set(agent.CORE)<=last['interfaces'].keys())
            else:
                self.assertEqual(last['receipt']['result']['distance_A'],1.2)
            return next(decisions)
        self.assertEqual(workflow.run(data,exchange,guess)['text'],'1.200 Å')
        exchange.assert_called_once_with('chimerax',dict(tool='cx_pair',args=[1,2]))
        exchange.reset_mock()
        data['query']='如何打开 ChimeraX 并导出 PNG？'
        infer=Mock(return_value={'answer':'模型提供的说明'})
        self.assertEqual(workflow.run(data,exchange,infer)['text'],'模型提供的说明')
        infer.assert_called_once()
        exchange.assert_not_called()

    def test_local_model_aliases_and_confirmed_units(self):
        ctx=dict(CTX,inside_chimerax=True)
        ordered=agent.canonical(dict(tool='cx_color',args=['selected','blue']))
        self.assertEqual(ordered['args'],['selected','蓝'])
        self.assertEqual(ordered,agent.canonical(dict(tool='cx_color',args=['blue','selected'])))
        self.assertEqual(agent.canonical(dict(tool='cx_image',args=['PNG']))['args'],[])
        self.assertEqual(agent.canonical(dict(tool='cx_selection',args=[],description='读取网页选区')),
                         dict(tool='cx_selection',args=[]))
        self.assertIn('command',agent.canonical(dict(tool='cx_image',args=[],command='other')))
        self.assertEqual(agent.canonical(dict(tool='cx_image',args=['a.png']))['args'],['a.png'])
        self.assertEqual(agent.canonical(dict(tool='cx_style',args=['surface']))['args'],['分子表面'])
        self.assertEqual(agent.canonical(dict(tool='cx_style',args=['all','球棍']))['args'],['球棍'])
        self.assertEqual(agent.canonical(dict(tool='cx_style',args=['selected','球棍']))['args'],['selected','球棍'])

    def test_native_user_model_loop_uses_summary_only(self):
        project=uuid.uuid4().hex
        state=dict(project=project,mode='desktop',proc=Mock())
        state['proc'].poll.return_value=None
        raw=dict(summary=SUMMARY,id='secret-session',selected=[2,10],image='raw-png-contents')
        outputs=iter([dict(use='chimerax'),dict(call=dict(tool='cx_image',args=[])),dict(answer='已渲染')])
        def complete(data,messages):
            serialized=json.dumps([data,messages],ensure_ascii=False)
            for forbidden in ('raw-png-contents','secret-session',project,'[2,10]','ATOM      2'):
                self.assertNotIn(forbidden,serialized)
            self.assertEqual(data['provider'],'local')
            return dict(choices=[dict(message=dict(content=json.dumps(next(outputs))))])
        with patch.dict(shared_project._data,{}),patch.dict(cx.sessions,{'secret-session':state}), \
                patch.object(cx,'handle',return_value=raw) as handle:
            shared_project.configure(project,dict(provider='local',model='stub'))
            event=agent.answer(dict(query='渲染一张图片',id='secret-session'),complete,shared_project.resolve)
            self.assertEqual(event['type'],'answer')
            self.assertTrue(event['rendered'])
            self.assertEqual('已渲染',event['text'])
            self.assertEqual(handle.call_args.args[0]['patch'],{'image':True})
            with self.assertRaises(ValueError):
                agent.answer(dict(query='测距',id='wrong'),complete,shared_project.resolve)
        result=agent.receipt(dict(raw,distance=6.0),'cx_distance')
        self.assertEqual(result['result']['distance_A'],6.0)
        self.assertNotIn('image',result['result'])
        self.assertEqual(result['result']['selected'],2)


if __name__=='__main__':
    unittest.main()
