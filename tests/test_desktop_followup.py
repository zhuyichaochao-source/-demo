"""Offline confirmations through the actual desktop model and plugin adapters."""
from array import array
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import chimerax_agent
import chimerax_bridge
import desktop_followup
import desktop_vmd
import shared_project
import vmd_agent
import workflow


def proposal(backend, tool, *args):
    return dict(backend=backend,call=dict(tool=tool,args=list(args)))


def ask(action):
    return dict(ask='按上面的方案执行吗？',fields=['confirmation'],proposal=action)


class Model:
    """All intent, including cancellation and edits, comes from these replies."""
    def __init__(self,*actions):
        self.actions=iter(actions)
        self.prompts=[]

    def __call__(self,data,messages,**kwargs):
        self.prompts.append([json.loads(m['content']) for m in messages if m['role']=='user'])
        return dict(choices=[dict(message=dict(content=json.dumps(next(self.actions))))])

    @property
    def previous(self):
        return self.prompts[0][0].get('previous_question')


class FollowUp(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)
        self.use(patch.dict(os.environ,BIODESK_TOOL_MODE='json',BIODESK_SESSION=root.name,
                            BIODESK_WINDOW='origin-window',BIODESK_PROJECT='project'))
        self.session=dict(project=None,path=self.path)
        self.state=dict(atoms=12,total=10,frame=3,playing=False)
        self.use(patch.dict(desktop_vmd._sessions,{'window':self.session,'other':dict(project=None)}))
        self.writes=[]
        def control(command):
            change={key:command[key] for key in ('frame','playing') if key in command}
            if change:
                self.writes.append(change)
                self.state.update(change)
            return self.state.copy()
        self.use(patch.object(desktop_vmd,'control',control))

    def use(self,patcher):
        value=patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def vmd(self,query,complete,**changes):
        payload=dict(id='window',query=query,provider='local',model='fake')
        payload.update(changes)
        return vmd_agent.answer(payload,complete,shared_project.resolve)

    def test_vmd_correction_receipts_and_no_replay(self):
        first=proposal('vmd','frame',5)
        self.assertEqual(self.vmd('跳到第 5 帧，先问我',Model(ask(first)))['type'],'ask')
        self.assertFalse(self.writes)
        edited=proposal('vmd','frame',7)['call']
        model=Model(dict(use='vmd'),dict(call=edited),dict(call=edited),dict(answer='第 7 帧'))
        self.assertEqual(self.vmd('改成第七帧就行',model)['type'],'answer')
        self.assertEqual(model.previous,dict(query='跳到第 5 帧，先问我',asked=ask(first)['ask'],
                                             fields=['confirmation'],proposal=first))
        self.assertEqual(model.prompts[0][-1]['request'],'改成第七帧就行')
        self.assertEqual(self.writes,[dict(frame=7)])
        self.assertFalse(model.prompts[-1][-1]['receipt']['ok'])
        again=Model(dict(answer='没有待执行操作'))
        self.vmd('确认',again)
        self.assertIsNone(again.previous)
        self.assertEqual(len(self.writes),1)

    def test_vmd_ask_without_fields_cancel_and_private_window(self):
        self.vmd('帮我定位',Model(dict(ask='第几帧？')))
        other=Model(dict(answer='无待确认指令'))
        self.vmd('继续',other,id='other')
        self.assertIsNone(other.previous)
        second=Model(ask(proposal('vmd','frame',6)))
        self.vmd('第六帧，等我同意',second)
        self.assertEqual(second.previous,dict(query='帮我定位',asked='第几帧？',fields=[]))
        cancel=Model(dict(answer='已取消'))
        self.vmd('确认取消，不要执行',cancel)
        self.assertEqual(cancel.previous['dialogue'],[second.previous])
        self.assertEqual(cancel.previous['proposal']['call']['args'],[6])
        self.assertNotIn('confirmed',cancel.previous)
        follow=Model(dict(answer='请重新说明'))
        self.vmd('现在继续',follow)
        self.assertIsNone(follow.previous)
        self.assertFalse(self.writes)

    def test_vmd_rejects_changed_frame_model_pick_project_or_structure(self):
        for change in ('frame','model','pick','project','atoms'):
            with self.subTest(change=change):
                self.vmd('请先问我',Model(ask(proposal('vmd','frame',6))))
                options={}
                if change=='model':options['model']='another'
                elif change=='pick':(self.path/'picked.txt').write_text('0 3')
                elif change=='project':self.session['project']='other'
                else:self.state[change]+=1
                with self.assertRaisesRegex(ValueError,'失效'):
                    self.vmd('可以',self.fail,**options)
                self.assertNotIn('_dialog_pending',self.session)
                self.assertFalse(self.writes)

    def test_vmd_rechecks_identity_before_acting(self):
        action=proposal('vmd','frame',8)
        self.vmd('先问我',Model(ask(action)))
        replies=Model(dict(use='vmd'),dict(call=action['call']),dict(answer='已停止'))
        def changed(*args):
            self.state['frame']=4
            return replies(*args)
        self.vmd('好的',changed)
        self.assertFalse(self.writes)
        self.assertFalse(replies.prompts[-1][-1]['receipt']['ok'])

    def test_vmd_followup_after_an_action_binds_to_resulting_frame(self):
        first=proposal('vmd','frame',6)
        second=proposal('vmd','playback','播放')
        self.vmd('跳到第六帧，播放前问我',Model(dict(use='vmd'),dict(call=first['call']),ask(second)))
        model=Model(dict(use='vmd'),dict(call=second['call']),dict(answer='播放中'))
        self.vmd('按计划来',model)
        self.assertEqual(model.previous['receipts'],[
            dict(backend='vmd',tool='frame',ok=True,text='VMD 第 6 / 10 帧，已暂停')])
        self.assertEqual(self.writes,[{'frame':6},{'playing':True}])

    def test_successful_command_cannot_be_staged_again_in_same_turn(self):
        action=proposal('vmd','frame',6)
        self.vmd('先问我',Model(ask(action)))
        reply=self.vmd('可以',Model(dict(use='vmd'),dict(call=action['call']),ask(action)))
        self.assertEqual(reply['type'],'answer')
        self.assertNotIn('_dialog_pending',self.session)
        self.assertEqual(self.writes,[{'frame':6}])

    def test_native_tool_followup_and_tool_receipt(self):
        action=proposal('vmd','frame',9)
        def tool(name,**args):
            function=dict(name=name,arguments=json.dumps(args))
            return dict(tool_calls=[dict(id='call_'+name,type='function',function=function)])
        replies=iter([
            tool('ask',question='要切换到第九帧吗？',fields=['confirmation'],proposal=action),
            tool('vmd__frame',frame=9),
            dict(content='已切换')])
        exchanges=[]
        def complete(data,messages,tools):
            exchanges.append(messages)
            return dict(choices=[dict(message=next(replies))])
        with patch.dict(os.environ,BIODESK_TOOL_MODE='native'):
            self.assertEqual(self.vmd('先确认再切换到第九帧',complete)['type'],'ask')
            self.assertFalse(self.writes)
            result=self.vmd('照这个方案来',complete)
        self.assertEqual(result['text'],'已切换')
        self.assertEqual(json.loads(exchanges[1][1]['content'])['previous_question']['proposal'],action)
        self.assertEqual(json.loads(exchanges[1][2]['content'])['request'],'照这个方案来')
        self.assertEqual(exchanges[2][-1]['tool_call_id'],'call_vmd__frame')
        self.assertEqual(self.writes,[{'frame':9}])

    def test_chimerax_selection_identity_and_confirm(self):
        process=Mock()
        process.poll.return_value=None
        window=dict(project=None,mode='desktop',proc=process)
        self.use(patch.dict(chimerax_bridge.sessions,{'cx-window-secret':window}))
        packet=dict(summary=dict(atoms=12,residues=3,chains=2,total=1,frame=1,
                                 style='球棍',selected=2,mode='desktop'),selected=[272,283])
        calls=self.use(patch.object(chimerax_bridge,'handle',return_value=packet))
        action=proposal('chimerax','cx_focus','selected')
        def reply(text,model):
            return chimerax_agent.answer(dict(id='cx-window-secret',query=text,provider='local',
                                              model='fake'),model,shared_project.resolve)
        reply('聚焦选区，执行前确认',Model(ask(action)))
        packet['selected']=[27,28]
        with self.assertRaisesRegex(ValueError,'失效'):
            reply('可以',self.fail)
        reply('请再问一次',Model(ask(action)))
        decision=Model(dict(use='chimerax'),dict(call=action['call']),dict(answer='已聚焦'))
        self.assertEqual(reply('就按那个来',decision)['type'],'answer')
        self.assertEqual(decision.previous['proposal'],action)
        self.assertNotIn('cx-window-secret',json.dumps(decision.prompts))
        self.assertNotIn('[27, 28]',json.dumps(decision.prompts))
        self.assertEqual([c.args[0]['patch'] for c in calls.call_args_list if 'patch' in c.args[0]],
                         [dict(focus='selected')])

    def test_chimerax_show_before_question_and_change_color(self):
        proc=Mock()
        proc.poll.return_value=None
        window=dict(project=None,mode='desktop',proc=proc)
        self.use(patch.dict(chimerax_bridge.sessions,{'cx-window':window}))
        summary=dict(atoms=12,residues=3,chains=2,total=1,frame=1,style='丝带',
                     selected=2,selected_ball_stick=0,mode='desktop')
        patches=[]
        def handle(command):
            if command.get('patch'):
                patches.append(command['patch'])
                if 'show_as' in command['patch']:summary['selected_ball_stick']=2
            return dict(summary=summary.copy(),selected=[27,28])
        self.use(patch.object(chimerax_bridge,'handle',side_effect=handle))
        def send(text,model):
            return chimerax_agent.answer(dict(id='cx-window',query=text,provider='local',
                                              model='fake'),model,shared_project.resolve)
        blue=proposal('chimerax','cx_color','selected','蓝')
        balls=proposal('chimerax','cx_show_as','selected','球棍')
        first=Model(dict(use='chimerax'),dict(call=balls['call']),ask(blue))
        self.assertEqual(send('先改成球棍，染蓝前等我确认',first)['type'],'ask')
        self.assertEqual(patches,[dict(scope='selected',show_as='球棍')])
        red=proposal('chimerax','cx_color','selected','红')
        second=Model(dict(use='chimerax'),dict(call=red['call']),dict(answer='已染红'))
        send('还是红色吧',second)
        self.assertEqual(second.previous['proposal'],blue)
        self.assertEqual(second.previous['receipts'][0]['tool'],'cx_show_as')
        self.assertTrue(second.previous['receipts'][0]['ok'])
        self.assertEqual(patches,[dict(scope='selected',show_as='球棍'),dict(scope='selected',color='红')])
        self.assertNotIn('_dialog_pending',window)
        self.assertNotIn('[27, 28]',json.dumps(second.prompts))

    def pymol(self):
        # Load the real Qt dock without importing Qt, installing a window, or
        # connecting to a service. Keep workflow.step's real job/poll protocol.
        cmd=Mock()
        qt=SimpleNamespace(QtWidgets=SimpleNamespace(QDockWidget=object),QtCore=Mock())
        gui=Mock()
        modules={'pymol':SimpleNamespace(cmd=cmd),'pymol.Qt':qt,
                 'pmg_qt':SimpleNamespace(pymol_qt_gui=gui),'pmg_qt.pymol_qt_gui':gui}
        with patch.dict(sys.modules,modules):
            cls=runpy.run_path(str(Path(workflow.__file__).with_name('pymol_plugin.py')))['Dock']
        dock=object.__new__(cls)
        for key in ('input','button','suggestion','provider','model','port','message','finished'):
            setattr(dock,key,Mock())
        dock.provider.currentData.return_value='local'
        dock.model.text.return_value='fake'
        dock.port.text.return_value='11434'
        dock.follow_up=None
        dock.act=Mock(return_value=dict(ok=True,text='已聚焦',result={'count':1}))
        dock.snapshot=Mock(return_value=dict(selected=[1],summary=dict(state=1,selected=1,atoms=2)))
        cmd.get_coords.return_value=array('f',[0,0,0,1,1,1])
        cmd._call_in_gui_thread.side_effect=lambda fn:fn()
        def post(data):
            return workflow.step(data,self.model)
        def inline(target,args,daemon):
            return SimpleNamespace(start=lambda:target(*args))
        cls.send.__globals__.update(post=post,atoms=lambda:[(1,'A','1','X'),(2,'A','2','X')],
                                    threading=SimpleNamespace(Thread=inline))
        def send(text,model):
            self.model=model
            dock.input.text.return_value=text
            dock.send()
        return dock,cmd,send

    def test_pymol_real_plugin_polls_and_consumes_pending_once(self):
        dock,cmd,send=self.pymol()
        action=proposal('pymol','focus','selected')
        send('聚焦选区，等我确认',Model(ask(action)))
        self.assertTrue(dock.follow_up)
        self.assertFalse(dock.act.called)
        accept=Model(dict(use='pymol'),dict(call=action['call']),dict(answer='已聚焦'))
        send('按刚才说的办',accept)
        self.assertEqual(accept.previous['proposal'],action)
        self.assertEqual(accept.previous['query'],'聚焦选区，等我确认')
        self.assertNotIn('confirmed',accept.previous)
        self.assertIsNone(dock.follow_up)
        self.assertEqual(dock.act.call_args.args[0]['call'],action['call'])
        again=Model(dict(answer='待确认指令为空'))
        send('执行',again)
        self.assertIsNone(again.previous)
        dock.act.assert_called_once()

    def test_pymol_blocks_changed_ids_coordinates_and_window(self):
        dock,cmd,send=self.pymol()
        for change in ('selection','coordinates','window','detach'):
            with self.subTest(change=change):
                send('请先问我',Model(ask(proposal('pymol','focus','selected'))))
                self.assertTrue(dock.follow_up)
                if change=='selection':dock.snapshot.return_value['selected']=[2]
                elif change=='coordinates':cmd.get_coords.return_value[0]+=1
                elif change=='window':os.environ['BIODESK_WINDOW']='different'
                else:(self.path/'detached').touch()
                send('同意',self.fail)
                self.assertIsNone(dock.follow_up)
                self.assertIn('失效',dock.message.emit.call_args.args[0])
                self.assertFalse(dock.act.called)

    def test_question_keeps_initial_goal_and_only_latest_proposal(self):
        event=dict(text='等待确认',fields=['confirmation'],proposal=proposal('vmd','frame',5))
        prior=desktop_followup.question('初始目标',event)
        for i in range(12):
            prior=desktop_followup.question('问题'+str(i),dict(text='补充'*600),prior)
        self.assertEqual(prior['dialogue'][0]['query'],'初始目标')
        self.assertLessEqual(len(prior['dialogue']),8)
        self.assertLessEqual(len(workflow.compact(prior)),12000)
        self.assertNotIn('proposal',str(prior))


if __name__=='__main__':
    unittest.main()
