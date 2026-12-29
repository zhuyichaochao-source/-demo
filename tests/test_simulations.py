"""Unit tests without external engines. Set BIODESK_TEST_MD=1 for four real CPU runs."""
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

import md_engines
import simulations
import workflow
from test_workflow import completion


class Presets(unittest.TestCase):
    def test_native_groups(self):
        for name in md_engines.ENGINES:
            with self.subTest(engine=name):
                pack=md_engines.input_package(name,5000,110)
                self.assertEqual(set(pack['files']),set(md_engines.INPUTS[name]))
                self.assertEqual(pack['files']['argon.pdb'].count('ATOM  '),500)
                self.assertEqual(pack['temperature'],110)
                self.assertEqual(pack['steps'],5000)

    def test_only_allowlisted_options(self):
        for args in [('OpenMM',-1,100),('NAMD',1000,79),('CHARMM',20000,True),
                     ('GROMACS',20000,161),('OpenMM',1e3,110),('not-an-engine',1000,100)]:
            with self.assertRaises(ValueError):
                md_engines.options(*args)

    def test_agent_dispatch(self):
        ctx=dict(web_api=2,md_api=1,simulation_review=1,frames=0,native=['openmm'],files=[],selected=0,step_ps=None)
        request=dict(provider='local',model='offline-stub',context=ctx,query='用 OpenMM 运行 2 ps 氩原子模拟，温度 110 K')
        event=workflow.step(request,completion(('openmm','run_simulation',1000,110)))
        self.assertEqual(event.get('backend'),'openmm')
        self.assertEqual(event['call'],{'tool':'run_simulation','args':[1000,110]})
        reply=workflow.step(dict(id=event['id'],seq=event['seq'],
                            receipt=dict(ok=True,text='已提交',result={'state':'queued'})),None)
        self.assertEqual(reply['text'],'已提交')

    def test_review_is_bounded_and_single_submission_only(self):
        from test_workflow import scripted
        from unittest.mock import Mock
        ctx=dict(web_api=2,md_api=1,simulation_review=1,frames=0,native=['openmm'],files=[],selected=0,step_ps=None)
        model=scripted(*[('openmm','run_simulation',*args) for args in
                       ((100,110),(1000,161),(5000,True),(1000,110),(20000,120))])
        exchange=Mock(return_value=dict(ok=False,error='用户取消'))
        result=workflow.run(dict(query='运行模拟',context=ctx),exchange,model)
        exchange.assert_called_once_with('openmm',dict(tool='run_simulation',args=[1000,110]))
        self.assertIn('一次',result['text'])

    def test_legacy_clients_cannot_submit_without_review_ui(self):
        ctx=dict(web_api=2,md_api=1,frames=0,native=['openmm'],files=[],selected=0,step_ps=None)
        for q in ['用 OpenMM 运行 2 ps 氩原子模拟','读取当前结构']:
            ctx['md_intent']=('openmm','run_simulation',[20000,130])
            actions=iter([{'use':'openmm'},{'call':{'tool':'run_simulation','args':[20000,130]}}])
            def infer(messages):
                reply=json.loads(messages[-1]['content'])
                if 'receipt' in reply:
                    self.assertFalse(reply['receipt']['ok'])
                    return {'answer':'blocked'}
                return next(actions)
            result=workflow.run(dict(context=ctx,query=q),lambda *a:self.fail('Unexpected submission'),infer)
            self.assertEqual(result['text'],'blocked')


class Queue(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.queue=simulations.LocalQueue(self.home.name,lookup=lambda:{'NAMD':True})

    def test_api_does_not_accept_paths_or_commands(self):
        for payload in [{'op':'status','id':'../foo'}, {'op':'start','engine':'NAMD','script':'text'},
                        {'op':'start','engine':'NAMD','pdb':'anything'}, {'op':'download','id':'a'*32},
                        {'op':'inputs','engine':'NAMD','cwd':'/'},{'op':'start','engine':'OpenMM'}]:
            with self.assertRaises(ValueError):
                self.queue.request(payload)
        self.assertFalse(self.queue.request({'op':'list'})['jobs'])

    def test_stop_active_and_cancel_queued(self):
        ready=threading.Event()
        release=threading.Event()
        def fake(job):
            ready.set()
            release.wait(5)
            self.queue._check(job)
            self.fail('Should be cancelled')
        request=self.queue.request
        with patch.object(self.queue,'_run',side_effect=fake):
            first=request({'op':'start','engine':'NAMD'})
            self.assertTrue(ready.wait(2))
            second=request({'op':'start','engine':'NAMD'})
            worker=self.queue.thread
            self.assertEqual(request({'op':'cancel','id':second['id']})['state'],'cancelled')
            self.assertEqual(request({'op':'cancel','id':first['id']})['state'],'cancelling')
            release.set()
            worker.join(3)
            self.assertFalse(worker.is_alive())
        self.assertEqual([x['state'] for x in request({'op':'list'})['jobs']],['cancelled','cancelled'])
        with self.assertRaises(ValueError):
            request({'op':'result','id':first['id']})

    def test_interrupted_tasks_are_not_shown_as_completed(self):
        task=self.queue._new(md_engines.options('NAMD',1000,100))
        restored=simulations.LocalQueue(self.home.name)
        self.assertEqual(restored.request({'op':'status','id':task['id']})['state'],'failed')

    @unittest.skipUnless(os.environ.get('BIODESK_TEST_MD')=='1','requires all four native engines')
    def test_real_native_outputs(self):
        q=simulations.LocalQueue(self.home.name)
        jobs=[q.request(dict(op='start',engine=e,steps=1000)) for e in md_engines.ENGINES]
        deadline=time.monotonic()+360
        while q.thread and time.monotonic()<deadline:
            time.sleep(.15)
        self.assertIsNone(q.thread)
        for j in jobs:
            k=j['id']
            status=q.request(dict(op='status',id=k))
            self.assertEqual(status['state'],'succeeded',status)
            data=q.request(dict(op='result',id=k))
            self.assertEqual(len(data['rows']),101)
            self.assertEqual(data['rows'][-1][:2],[1000,2.0])
            self.assertEqual(status['summary']['lastK'],data['rows'][-1][2])
            with zipfile.ZipFile(Path(self.home.name)/k/'results.zip') as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(json.loads(z.read('trajectory.bdsim')),data)
                self.assertIn('argon.xtc' if j['engine']=='GROMACS' else 'argon.dcd',z.namelist())
