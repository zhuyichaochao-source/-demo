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


class WindowGroups(unittest.TestCase):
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
        self.write_selection([1,2])
        self.report=dict(frame=3,total=4,pick=5,atom=8)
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

    def write_selection(self,ids):
        (self.mol['root']/'out.json').write_text(json.dumps({'selected':ids}))

    def poll(self,**kw):
        return wb.handle(dict(op='poll',project=self.key,page=self.page,**kw))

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
            self.poll(operations=store)
            resolve=result.result(2)
            self.assertEqual(body['operations'],[row])
            self.assertEqual(body['context'],{'operation_api':1})
            self.assertNotIn('ids',body['operations'][0])
            with self.assertRaises(ValueError):resolve('#2')
            for epoch,ids,success in [(5,[1,3],True),(5,[1,1],False),(5,[1,90000],False),(6,[1,3],False)]:
                task=pool.submit(resolve,'#7')
                wait_until('lookup')
                lookup=self.poll(operations=dict(store,epoch=epoch))['lookup']
                self.assertEqual(lookup['target'],'#7')
                reply=dict(op='atoms',project=self.key,page=self.page,request=lookup['request'],ids=ids)
                self.assertIn('error',wb.handle(dict(reply,page=uid())))
                self.assertTrue(wb.handle(reply)['ok'])
                if success:self.assertEqual(task.result(2),ids)
                else:
                    with self.assertRaises(ValueError):task.result(2)
                self.assertNotIn('response',self.room)
                self.assertIn('error',wb.handle(reply))
            self.assertEqual(self.room['members'],[])
            self.to_mol.assert_not_called()
            self.to_vmd.assert_not_called()

    def choose(self,*members):
        r=wb.handle(dict(op='sync',project=self.key,page=self.page,members=list(members)))
        self.assertEqual(r.get('sync'),list(members),r)
        return r['version']

    def edit(self,kind,version=None,page=None):
        stamp=dict(page=page or self.page,version=self.room['version'] if version is None else version)
        if kind=='pymol':
            msg=dict(op='sync',id=self.a,patch={'mode':1,'selected':[1],'coords':[],'settings':{},'raise':True},**stamp)
        else:
            msg=dict(tool='VMD',kind='control',id=self.b,frame=3,selected=[1],playing=True,**{'raise':True},**stamp)
        return wb.web_control(kind,msg,lambda d:d)

    def wait_event(self,after,**extra):
        return wb.handle(dict(op='wait',project=self.key,page=self.page,after=after,**extra))

    def wait_for_owner(self):
        for _ in range(200):
            with self.room['guard']:
                if self.room['waiters']:return
            time.sleep(.005)
        self.fail('owner did not subscribe')

    def test_event_wait_releases_room_and_cannot_overwrite_current_selection(self):
        first=self.poll(selected=[1],frame=2)
        with ThreadPoolExecutor(max_workers=1) as worker:
            reply=worker.submit(self.wait_event,first['event'],selected=[8],frame=4)
            self.wait_for_owner()
            self.choose('web','vmd')
            after=reply.result(timeout=1)['event']
        self.assertGreater(after,first['event'])
        self.assertEqual((self.room['selected'],self.room['frame']),([1],2))
        self.assertEqual(self.room['waiters'],0)
        self.assertEqual(self.wait_event(first['event'])['event'],after)
        self.assertIn('error',self.wait_event(True))
        with patch.object(wb,'EVENT_TIMEOUT',.01):
            self.assertEqual(self.wait_event(after),dict(event=after))

    def test_close_and_handoff_wake_owner_without_granting_sync(self):
        self.choose('web','pymol','vmd')
        first=self.poll()
        with ThreadPoolExecutor(max_workers=1) as worker:
            reply=worker.submit(self.wait_event,first['event'])
            self.wait_for_owner()
            self.vmd['proc'].poll.return_value=0
            wb.desktop_closed(self.key,self.b)
            event=reply.result(timeout=1)['event']
            self.assertEqual(self.poll()['closed'],{'vmd':self.b})
            self.assertEqual(self.room['members'],['web','pymol'])
            moved=worker.submit(self.wait_event,event)
            self.wait_for_owner()
            ticket=uid()
            wb._tickets[ticket]=(self.key,time.monotonic()+60)
            wb.handle(dict(op='resume',ticket=ticket,page=uid()))
            self.assertEqual(moved.result(timeout=1),{'moved':True})
            self.assertEqual(self.wait_event(event),{'moved':True})

    def test_desktop_history_lookup_wakes_owner_with_no_fixed_poll(self):
        event=self.poll()['event']
        body={'context':{}}
        row=dict(id=2,source='web',action='select',target='#2',count=1)
        with ThreadPoolExecutor(max_workers=1) as worker:
            ask=worker.submit(wb.agent_history,body,self.key,'pymol',self.a)
            self.assertGreater(self.wait_event(event)['event'],event)
            sent=self.poll(operations=dict(enabled=True,epoch=1,items=[row]))
            resolve=ask.result(timeout=1)
            task=worker.submit(resolve,'#2')
            self.assertGreater(self.wait_event(sent['event'])['event'],sent['event'])
            lookup=self.poll()['lookup']
            wb.handle(dict(op='atoms',project=self.key,page=self.page,request=lookup['request'],ids=[7]))
            self.assertEqual(task.result(timeout=1),[7])

    def test_poll_and_locate_are_independent_by_default(self):
        self.assertEqual(self.poll(frame=4,selected=[3])['sync'],[])
        for root in (self.mol['root'],self.vmd['path']):
            self.assertEqual((root/'sync.txt').read_text(encoding='utf8').strip(),'独立视图')
        self.assertEqual(set(self.edit('pymol')['patch']),{'settings','raise'})
        self.assertEqual(set(self.edit('vmd')),{'tool','kind','id','raise'})
        wb.tick(self.key,self.b)
        self.to_mol.assert_not_called()
        self.to_vmd.assert_not_called()
        for src,dst in [('pymol','vmd'),('vmd','pymol')]:
            reply=wb.handle(dict(op='locate',project=self.key,source=src,id=self.room[src],target=dst))
            self.assertIn('已定位',reply['text'])
        self.to_mol.assert_called_once_with({'op':'sync','id':self.a,'patch':{'raise':True}})
        self.to_vmd.assert_called_once_with({'id':self.b,'raise':True})
        self.assertEqual(self.poll()['sync'],[])

    def test_web_edits_only_reach_checked_desktops_and_current_version(self):
        one=self.choose('web','pymol')
        self.assertIn('selected',self.edit('pymol')['patch'])
        self.assertNotIn('frame',self.edit('vmd'))
        self.choose('web','vmd')
        self.assertNotIn('coords',self.edit('pymol')['patch'])
        self.assertIn('playing',self.edit('vmd'))
        three=self.choose('web','vmd','pymol')
        self.assertIn('frame',self.edit('vmd'))
        self.assertIn('mode',self.edit('pymol')['patch'])
        self.assertNotIn('selected',self.edit('pymol',one)['patch'])
        self.assertNotIn('frame',self.edit('vmd',three,page=uid()))
        self.choose()
        self.assertNotIn('frame',self.edit('vmd',three))
        self.assertNotIn('selected',self.edit('pymol',three)['patch'])

    def test_native_pair_does_not_read_or_change_browser_selection(self):
        self.poll(frame=4,selected=[6])
        self.choose('pymol','vmd')
        self.assertNotIn('selected',self.edit('pymol')['patch'])
        self.assertNotIn('frame',self.edit('vmd'))
        wb.tick(self.key,self.b)
        self.assertEqual(self.to_vmd.call_args.args[0]['selected'],[1,2])
        initial=self.to_mol.call_args.args[0]['patch']
        self.assertIn('coords',initial)
        self.assertNotIn('selected',initial,'ignore VMD picks made before opt-in')
        self.report.update(pick=6,atom=5)
        wb.tick(self.key,self.b)
        self.assertEqual(self.to_mol.call_args.args[0]['patch'],{'selected':[5]})
        self.write_selection([8,9])
        wb.tick(self.key,self.b)
        self.assertEqual(self.to_vmd.call_args.args[0]['selected'],[8,9])
        self.assertEqual((self.room['frame'],self.room['selected']),(4,[6]))
        self.choose()
        self.to_mol.reset_mock()
        self.to_vmd.reset_mock()
        self.report.update(pick=7,atom=6)
        wb.tick(self.key,self.b)
        self.to_mol.assert_not_called()
        self.to_vmd.assert_not_called()

    def test_automatic_pruning_and_reopen_cannot_rejoin(self):
        self.choose('web','pymol','vmd')
        self.vmd['proc'].poll.return_value=0
        self.assertEqual(self.poll()['sync'],['web','pymol'])
        self.mol['proc'].poll.return_value=0
        self.assertEqual(self.poll()['sync'],[])
        self.mol['proc'].poll.return_value=None
        self.assertEqual(self.poll()['sync'],[])
        self.assertNotIn('selected',self.edit('pymol')['patch'])

    def test_replacement_desktop_starts_at_frame_one_with_no_web_edits(self):
        self.choose('web','pymol')
        self.mol['proc'].poll.return_value=0
        incoming=dict(project=self.key,page=self.page,frame=4,selected=[2],pdb=PDB,
                      patch=dict(mode=3,selected=[2],paint={'#112233':[1]}))
        self.room['frames'][-1]=PDB+'\nREMARK  Frame four'
        wb.launch(incoming,'pymol')
        args=self.to_mol.call_args.args[0]
        self.assertEqual(args['pdb'],PDB)
        self.assertEqual(args['patch'],{'mode':1})
        self.assertEqual(self.room['members'],[])
        self.vmd['proc'].poll.return_value=0
        with patch.object(desktop_vmd,'open_structure',return_value={'id':self.b}) as start:
            wb.launch(incoming,'vmd')
        self.assertEqual(start.call_args.args[0],PDB)
        self.to_vmd.assert_called_once_with(dict(id=self.b,frame=1))

    def test_web_handoff_is_single_use_and_old_page_cannot_edit_or_detach(self):
        self.choose('web','pymol')
        self.poll(frame=3,selected=[5])
        ticket=uid()
        wb._tickets[ticket]=(self.key,time.monotonic()+60)
        new_page=uid()
        data=dict(op='resume',page=new_page,ticket=ticket)
        resumed=wb.handle(data)
        self.assertEqual((resumed['sync'],resumed['selected'],resumed['frame']),([],[5],3))
        self.assertIn('error',wb.handle(data))
        self.assertTrue(self.poll().get('moved'))
        self.assertEqual(self.edit('pymol')['patch'],{})
        for kind,request in [('pymol',dict(op='detach',id=self.a)),('vmd',dict(kind='control',id=self.b,detach=True))]:
            wb.web_control(kind,dict(request,page=self.page),self.fail)
        self.assertIn('error',wb.handle(dict(op='resume',page=self.page,project=self.key)))

    def test_reload_does_not_enable_web_or_cancel_independent_desktop_pair(self):
        self.choose('pymol','vmd')
        data=wb.handle(dict(op='resume',project=self.key,page=self.page))
        self.assertEqual(data['sync'],['pymol','vmd'])
        self.choose('web','vmd')
        self.assertEqual(wb.handle(dict(op='resume',project=self.key,page=self.page))['sync'],[])

    def test_bad_members_or_session_cannot_mutate_a_group(self):
        self.choose('web','pymol')
        for members in [['web'],['web','web'],['unknown','web'],['pymol',None],{}]:
            data=wb.handle(dict(op='sync',project=self.key,page=self.page,members=members))
            self.assertIn('error',data)
        self.vmd['project']=uid()
        self.assertIn('error',wb.handle(dict(op='sync',project=self.key,page=self.page,members=['web','vmd'])))
        self.assertIn('error',wb.handle(dict(op='locate',project=self.key,id=uid(),source='pymol',target='vmd')))
        self.assertEqual(self.poll()['sync'],['web','pymol'])

    def test_badge_is_a_label_not_a_session_key(self):
        label,color=shared_project.badge(self.key,'1CRN')
        self.assertTrue(label.endswith(self.key[:6].upper()))
        self.assertRegex(color,r'^#[0-9a-f]{6}$')
        self.assertNotIn(self.key,label)
        self.assertIn('error',wb.handle(dict(op='poll',project=label,page=self.page)))


class VmdSelection(unittest.TestCase):
    def test_reassert_empty_selection_after_independent_manual_pick(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/'status.txt').write_text('1 0 1 2 0 100 100\n')
            s=dict(path=path,proc=Mock(),seq=1,indices={1:0,2:1},serials=[1,2],rev=0,highlight=None,lock=threading.Lock())
            s['proc'].poll.return_value=None
            with patch.dict(desktop_vmd._sessions,{'vm':s}):
                for _ in range(2):desktop_vmd.control(dict(id='vm',selected=[]))
                self.assertEqual(s['rev'],1)
                (path/'picked.txt').write_text('1 1\n')
                self.assertEqual(desktop_vmd.control(dict(id='vm'))['atom'],2)
                self.assertEqual(s['rev'],1)
                desktop_vmd.control(dict(id='vm',selected=[]))
                self.assertEqual((path/'highlight.txt').read_text().strip(),'2')
