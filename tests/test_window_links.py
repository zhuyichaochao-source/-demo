"""Exercise the actual project registry with isolated, in-memory desktop sessions."""
import json
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

import desktop_vmd
import pymol_bridge
import shared_project
import workbench as wb


def uid():
    return str(uuid.uuid4())


PDB=json.loads((Path(__file__).resolve().parents[1]/'models.js').read_text().split('=',1)[1])[1]


class WindowLinks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.key,self.page=uid(),uid()
        self.a,self.b=uid(),uid()
        self.room=wb._create(dict(project=self.key,page=self.page,pdb=PDB,frames=[PDB]*4,label='双链'))
        self.room.update(pymol=self.a,vmd=self.b)
        self.mol=dict(root=self.root/'mol',project=self.key,proc=Mock())
        self.vmd=dict(path=self.root/'vm',project=self.key,proc=Mock())
        self.mol['proc'].poll.return_value=self.vmd['proc'].poll.return_value=None
        self.mol['root'].mkdir()
        self.vmd['path'].mkdir()
        self.report=dict(frame=3,total=4)
        for source,data in ((wb._rooms,{self.key:self.room}),(wb._tickets,{}),
                            (pymol_bridge.sessions,{self.a:self.mol}),(desktop_vmd._sessions,{self.b:self.vmd})):
            stub=patch.dict(source,data,clear=True)
            stub.start()
            self.addCleanup(stub.stop)
        self.to_mol=Mock(return_value={'id':self.a})
        self.to_vmd=Mock(side_effect=lambda payload:dict(self.report))
        for module,name,handler in ((desktop_vmd,'control',self.to_vmd),(pymol_bridge,'handle',self.to_mol)):
            stub=patch.object(module,name,handler)
            stub.start()
            self.addCleanup(stub.stop)

    def status(self,**kw):
        return wb.handle(dict(op='status',project=self.key,page=self.page,**kw))

    def test_action_refs_require_current_tab_and_do_not_enable_sync(self):
        body={'context':{}}
        row=dict(id=7,source='web',action='select',target='#7',count=2)
        store=dict(enabled=True,items=[row],epoch=5)
        def wait_until(field):
            for _ in range(100):
                if field in self.room:return
                time.sleep(.005)
            self.fail('缺少请求 '+field)
        with ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(wb.agent_history,body,self.key,'pymol',self.a)
            wait_until('refresh_history')
            self.status(operations=store)
            resolve=result.result(2)
            self.assertEqual(body['operations'],[row])
            self.assertEqual(body['context'],{'operation_api':1})
            self.assertNotIn('ids',body['operations'][0])
            with self.assertRaises(ValueError):resolve('#2')
            for epoch,ids,success in [(5,[1,3],True),(5,[1,1],False),(5,[1,90000],False),(6,[1,3],False)]:
                task=pool.submit(resolve,'#7')
                wait_until('lookup')
                lookup=self.status(operations=dict(store,epoch=epoch))['lookup']
                self.assertEqual(lookup['target'],'#7')
                reply=dict(op='atoms',project=self.key,page=self.page,request=lookup['request'],ids=ids)
                self.assertIn('error',wb.handle(dict(reply,page=uid())))
                self.assertTrue(wb.handle(reply)['ok'])
                if success:self.assertEqual(task.result(2),ids)
                else:
                    with self.assertRaises(ValueError):task.result(2)
                self.assertNotIn('response',self.room)
                self.assertIn('error',wb.handle(reply))
            self.assertNotIn('members',self.room)
            self.to_mol.assert_not_called()
            self.to_vmd.assert_not_called()

    def wait_event(self,after,**extra):
        return wb.handle(dict(op='wait',project=self.key,page=self.page,after=after,**extra))

    def wait_for_owner(self):
        for _ in range(200):
            with self.room['guard']:
                if self.room['waiters']:return
            time.sleep(.005)
        self.fail('owner did not subscribe')

    def test_event_wait_releases_room_and_cannot_overwrite_current_selection(self):
        self.room.update(selected=[1],frame=2)
        first=self.status()
        with ThreadPoolExecutor(max_workers=1) as worker:
            reply=worker.submit(self.wait_event,first['event'],selected=[8],frame=4)
            self.wait_for_owner()
            self.vmd['proc'].poll.return_value=0
            wb.desktop_closed(self.key,self.b)
            after=reply.result(timeout=1)['event']
        self.assertGreater(after,first['event'])
        self.assertEqual((self.room['selected'],self.room['frame']),([1],2))
        self.assertEqual(self.room['waiters'],0)
        self.assertEqual(self.wait_event(first['event'])['event'],after)
        self.assertIn('error',self.wait_event(True))
        with patch.object(wb,'EVENT_TIMEOUT',.01):
            self.assertEqual(self.wait_event(after),dict(event=after))

    def test_close_and_handoff_wake_owner_without_granting_sync(self):
        first=self.status()
        with ThreadPoolExecutor(max_workers=1) as worker:
            reply=worker.submit(self.wait_event,first['event'])
            self.wait_for_owner()
            self.vmd['proc'].poll.return_value=0
            wb.desktop_closed(self.key,self.b)
            event=reply.result(timeout=1)['event']
            self.assertEqual(self.status()['closed'],{'vmd':self.b})
            self.assertEqual(self.status()['pymol'],self.a)
            moved=worker.submit(self.wait_event,event)
            self.wait_for_owner()
            ticket=uid()
            wb._tickets[ticket]=(self.key,time.monotonic()+60)
            wb.handle(dict(op='resume',ticket=ticket,page=uid()))
            self.assertEqual(moved.result(timeout=1),{'moved':True})
            self.assertEqual(self.wait_event(event),{'moved':True})

    def test_desktop_history_lookup_wakes_owner_with_no_fixed_poll(self):
        event=self.status()['event']
        body={'context':{}}
        row=dict(id=2,source='web',action='select',target='#2',count=1)
        with ThreadPoolExecutor(max_workers=1) as worker:
            ask=worker.submit(wb.agent_history,body,self.key,'pymol',self.a)
            self.assertGreater(self.wait_event(event)['event'],event)
            sent=self.status(operations=dict(enabled=True,epoch=1,items=[row]))
            resolve=ask.result(timeout=1)
            task=worker.submit(resolve,'#2')
            self.assertGreater(self.wait_event(sent['event'])['event'],sent['event'])
            lookup=self.status()['lookup']
            wb.handle(dict(op='atoms',project=self.key,page=self.page,request=lookup['request'],ids=[7]))
            self.assertEqual(task.result(timeout=1),[7])

    def test_status_and_locate_do_not_change_views(self):
        state=self.status()
        self.assertEqual((state['pymol'],state['vmd']),(self.a,self.b))
        self.assertFalse(set(state)&{'sync','version','openSync','selected','frame'})
        for root in (self.mol['root'],self.vmd['path']):
            self.assertEqual((root/'peers.txt').read_text().strip(),'1 1')
            self.assertFalse((root/'sync.txt').exists())
        self.to_mol.assert_not_called()
        self.to_vmd.assert_not_called()
        for src,dst in [('pymol','vmd'),('vmd','pymol')]:
            reply=wb.handle(dict(op='locate',project=self.key,source=src,id=self.room[src],target=dst))
            self.assertIn('已定位',reply['text'])
        self.to_mol.assert_called_once_with({'op':'raise','id':self.a})
        self.to_vmd.assert_called_once_with({'id':self.b,'raise':True})

    def test_web_model_change_updates_labels_only(self):
        for model in ('first','second'):
            settings=dict(provider='local',model=model,port='11434',api_key='discard')
            wb.update_project(dict(project=self.key,settings=settings,data={'files':['run.csv']}))
            label=json.loads((self.mol['root']/'settings.json').read_text())
            self.assertEqual(label,shared_project.clean_settings(settings))
            self.assertFalse((self.mol['root']/'in.json').exists())
        self.to_mol.assert_not_called()
        self.to_vmd.assert_not_called()

    def test_removed_protocol_never_dispatches(self):
        stamp=dict(project=self.key,page=self.page)
        for request in (dict(op='sync',members=['web','pymol','vmd']),dict(op='poll'),
                        dict(op='status',frame=2,selected=[3]),
                        dict(op='locate',source='vmd',id=self.b,target='settings')):
            self.assertIn('error',wb.handle(dict(stamp,**request)))
        for kind,data in (('pymol',dict(id=self.a,op='sync',patch={'selected':[1]})),
                          ('pymol',dict(id=self.a,op='status',patch={'mode':1})),
                          ('vmd',dict(id=self.b,tool='VMD',kind='control',frame=3)),
                          ('vmd',dict(id=self.b,tool='VMD',kind='control',selected=[1])),
                          ('vmd',dict(id=self.b,tool='VMD',kind='control',playing=True))):
            self.assertIn('error',wb.web_control(kind,dict(stamp,**data),self.fail))
        self.assertEqual((self.room['selected'],self.room['frame']),([],1))
        self.assertNotIn('members',self.room)
        self.to_mol.assert_not_called()
        self.to_vmd.assert_not_called()

    def test_controls_require_current_project_page_and_live_window(self):
        for kind,data in (('pymol',dict(id=self.a,op='status')),('pymol',dict(id=self.a,op='raise')),
                          ('vmd',dict(id=self.b,tool='VMD',kind='control')),
                          ('vmd',{'id':self.b,'tool':'VMD','kind':'control','raise':True})):
            body=dict(data,project=self.key,page=self.page)
            self.assertEqual(wb.web_control(kind,body,dict),body)
            for changes in (dict(project=uid()),dict(page=uid()),dict(id=uid()),dict(version=0)):
                self.assertIn('error',wb.web_control(kind,dict(body,**changes),self.fail))
        self.vmd['proc'].poll.return_value=0
        self.assertIn('error',wb.web_control('vmd',body,self.fail))

    def test_replacement_desktop_starts_at_frame_one_with_no_web_edits(self):
        self.mol['proc'].poll.return_value=0
        incoming=dict(project=self.key,page=self.page,frame=4,selected=[2],pdb=PDB,
                      settings=dict(provider='rules'))
        with self.assertRaises(ValueError):wb.launch(dict(incoming,patch={'mode':3}),'pymol')
        self.room['frames'][-1]=PDB+'\nREMARK  Frame four'
        wb.launch(incoming,'pymol')
        args=self.to_mol.call_args.args[0]
        self.assertEqual(args['pdb'],PDB)
        self.assertEqual(args['patch'],dict(mode=1,settings=shared_project.clean_settings(incoming['settings'])))
        self.assertNotIn('members',self.room)
        self.vmd['proc'].poll.return_value=0
        with patch.object(desktop_vmd,'open_structure',return_value={'id':self.b}) as start:
            wb.launch(incoming,'vmd')
        self.assertEqual(start.call_args.args[0],PDB)
        self.to_vmd.assert_not_called()
        with patch.object(wb.chimerax_bridge,'open_structure',return_value={'id':uid()}) as start:
            wb.launch(incoming,'chimerax')
        self.assertEqual(start.call_args.args[3],4)

    def test_web_handoff_is_single_use_and_old_page_cannot_edit_or_detach(self):
        wb.launch(dict(project=self.key,page=self.page,pdb=PDB,frame=3,selected=[5]),'pymol')
        ticket=uid()
        wb._tickets[ticket]=(self.key,time.monotonic()+60)
        new_page=uid()
        data=dict(op='resume',page=new_page,ticket=ticket)
        resumed=wb.handle(data)
        self.assertEqual((resumed['selected'],resumed['frame']),([5],3))
        self.assertIn('error',wb.handle(data))
        self.assertTrue(self.status().get('moved'))
        for kind,request in [('pymol',dict(op='detach',id=self.a)),('vmd',dict(tool='VMD',kind='control',id=self.b,detach=True))]:
            self.assertIn('error',wb.web_control(kind,dict(request,project=self.key,page=self.page),self.fail))
        self.assertIn('error',wb.handle(dict(op='resume',page=self.page,project=self.key)))

    def test_resume_preserves_independent_session_ids(self):
        data=wb.handle(dict(op='resume',project=self.key,page=self.page))
        self.assertEqual((data['pymol'],data['vmd']),(self.a,self.b))
        self.to_mol.assert_not_called()
        self.to_vmd.assert_not_called()
        self.assertIn('error',wb.handle(dict(op='locate',project=self.key,id=uid(),source='pymol',target='vmd')))

    def test_badge_is_a_label_not_a_session_key(self):
        label,color=shared_project.badge(self.key,'1CRN')
        self.assertTrue(label.endswith(self.key[:6].upper()))
        self.assertRegex(color,r'^#[0-9a-f]{6}$')
        self.assertNotIn(self.key,label)
        self.assertIn('error',wb.handle(dict(op='status',project=label,page=self.page)))


class VmdControls(unittest.TestCase):
    def test_selection_and_web_playback_rejected_but_native_playback_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/'status.txt').write_text('2 1 2 2 0 100 100\n')
            s=dict(path=path,proc=Mock(),seq=1,count=2,lock=threading.Lock())
            s['proc'].poll.return_value=None
            with patch.dict(desktop_vmd._sessions,{'vm':s}):
                self.assertIn('error',desktop_vmd.control(dict(id='vm',selected=[2])))
                self.assertIn('error',desktop_vmd.control(dict(id='vm',kind='control',frame=2)))
                self.assertFalse((path/'request.txt').exists())
                self.assertEqual(desktop_vmd.control(dict(id='vm',frame=2))['frame'],2)
                self.assertEqual((path/'request.txt').read_text().strip(),'2 1 0 0')
