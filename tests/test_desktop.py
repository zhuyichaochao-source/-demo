"""Offline checks for local search, desktop handoff and the project-scoped agents."""
from pathlib import Path
import json
import tempfile
import unittest
import uuid
from unittest.mock import patch

import desktop_vmd
import protein_search
import pymol_bridge
import shared_project
import workflow
from test_workflow import scripted

SAMPLES=json.loads((Path(__file__).resolve().parents[1]/'models.js').read_text().split('=',1)[1])
CONTEXT=dict(selected=0,frames=0,files=[],native=[],step_ps=None)


class SearchTest(unittest.TestCase):
    def test_seqres_and_coordinate_query_agree(self):
        meta,seq=protein_search.read_chain(dict(target='1CRN',chain='A'))
        self.assertEqual((meta['query'],meta['length'],meta['source']),('1CRN_A',46,'SEQRES'))
        stripped='\n'.join(l for l in SAMPLES[0].splitlines() if not l.startswith('SEQRES'))
        fallback,other=protein_search.read_chain(dict(target='current',chain='A',pdb=stripped))
        self.assertEqual(fallback['source'],'CA')
        self.assertEqual(other,seq)

    def test_bad_chain_and_source(self):
        for target,chain in [('1CRN','B'),('1CRN','-query x'),('/tmp/file','A')]:
            with self.assertRaises(ValueError):
                protein_search.read_chain(dict(target=target,chain=chain))

    def test_alignment_groups(self):
        meta=dict(query='test_A',length=4,source='SEQRES')
        same='test_A test_A 100 4 0 0 1 4 1 4 1e-5 30 100 4 4 pdb|test|A;pdb|test|B hit AAAA AAAA'
        diff='test_A other_A 100 3 0 0 1 3 1 3 1e-4 25 75 4 3 pdb|other|A other AAA AAA'
        r=protein_search.parse_results(same.replace(' ','\t')+'\n'+diff.replace(' ','\t'),meta)
        self.assertEqual(r['summary']['identicalIDs'],['test_A','test_B'])
        self.assertEqual(r['summary']['topDistinct'][0]['id'],'other_A')
        self.assertTrue(all(len(l.split('\t'))==12 for l in r['tsv'].splitlines()))
        self.assertFalse(protein_search.parse_results('',meta)['hits'])

    def test_timeout_and_no_program(self):
        self.assertIn('error',protein_search.search(None,Path('x'),{}))
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'example'
            db.with_suffix('.pin').touch()
            with patch('protein_search.subprocess.run',side_effect=protein_search.subprocess.TimeoutExpired('blastp',60)):
                self.assertIn('60',protein_search.search('blastp',db,dict(target='1CRN',chain='A'))['error'])


class ControlsTest(unittest.TestCase):
    def test_desktop_routing(self):
        for query,ctx,expected in [
          ('打开我的PyMOL',dict(pymol_desktop=True),('pymol','desktop',[])),
          ('打开 VMD',dict(vmd_desktop=True),('vmd','desktop',[])),
          ('对 crambin 用 BLASTP 找相似序列',dict(blastp=True),('blast','blastp',['1CRN','A'])),
          ('比对当前结构 B 链的相似序列',dict(blastp=True,pdb_chains=['A','B']),('blast','blastp',['current','B'])),
          ('定位到第 4 帧',dict(frames=7),('vmd','frame',[4])),
          ('暂停轨迹',dict(frames=7),('vmd','playback',['暂停'])),
          ('定位曲线峰值',dict(frames=7,curve={'name':'distance'}),('vmd','curve_peak',[]))]:
            seen=[]
            def exchange(target,call):
                seen.append((target,call['tool'],call['args']))
                return {'ok':True,'result':{},'text':'ok'}
            result=workflow.run(dict(query=query,context=dict(CONTEXT,**ctx)),exchange,scripted((*expected[:2],*expected[2])))
            self.assertEqual(seen,[expected],query)
            self.assertEqual(result['text'],'ok')

    def test_multichain_asks_without_side_effects(self):
        result=workflow.run(dict(query='用 BLASTP 查询当前结构',context=dict(CONTEXT,blastp=True,pdb_chains=['A','B'])),self.fail,scripted(ask='chain'))
        self.assertEqual(result['type'],'ask')

    def test_project_scope_and_live_updates(self):
        k1,k2=str(uuid.uuid4()),str(uuid.uuid4())
        state={'frame':1,'total':7,'atoms':12}
        shared_project.bind(k1,'vmd',lambda:state)
        self.assertNotIn('vmd',shared_project.snapshot(k2))
        state['frame']=4
        ctx=dict(CONTEXT,inside_pymol=True,shared=shared_project.snapshot(k1))
        result=workflow.run(dict(query='查询VMD当前帧',context=ctx),self.fail,scripted(('pymol','shared_state')))
        self.assertIn('第 4 / 7',result['text'])
        self.assertNotIn('vmd',workflow.interfaces(ctx))
        shared_project.bind(k1,'vmd',lambda:None)
        self.assertNotIn('vmd',shared_project.snapshot(k1))

    def test_guest_can_read_selection(self):
        scene=dict(atoms=12,selected=2,style='球棍',examples=['A/1/N','A/1/CA'])
        ctx=dict(CONTEXT,inside_vmd=True,frames=7,shared={'pymol':scene})
        result=workflow.run(dict(query='查看 PyMOL 选区',context=ctx),self.fail,scripted(('vmd','shared_state')))
        self.assertIn('A/1/CA',result['text'])
        self.assertNotIn('pymol',workflow.interfaces(ctx))

    def test_vmd_frame_identity(self):
        self.assertEqual(desktop_vmd.multiframe([SAMPLES[1]]*3).count('ENDMDL'),3)
        with self.assertRaises(ValueError):
            desktop_vmd.multiframe([SAMPLES[1],SAMPLES[0]])
        self.assertIn('error',desktop_vmd.control(dict(id='closed',frame=1)))

    def test_pymol_state_is_data_only(self):
        for data in [dict(command='unknown'),dict(mode=True),dict(camera=[1]*12),dict(selected=['1']),dict(paint={'bad':[2]}),dict(coords=[[1,2,3,float('nan')]])]:
            with self.assertRaises(ValueError):pymol_bridge.clean_patch(data)
        self.assertEqual(pymol_bridge.clean_patch(dict(mode=1)),dict(mode=1))
        for data in (dict(selected=[1,2]),dict(coords=[]),dict(paint={}),dict(camera=[1]*13)):
            with self.assertRaises(ValueError):pymol_bridge.clean_patch(data)


class DesktopSettingsTest(unittest.TestCase):
    def test_settings_follow_web_without_publishing_credentials(self):
        token=str(uuid.uuid4())
        for provider,model,port,key in [('local','local-test','1234','Space'),
                                        ('local','local-test','1234','Tab'),
                                        ('local','local-test','1234','ArrowRight'),
                                        ('cloud','remote-test','11434','CtrlSpace'),
                                        ('rules','','11434','off')]:
            config=dict(provider=provider,model=model,port=port,shortcut=key)
            shared_project.web(dict(project=token,settings=dict(config,api_key='discard'),data={}))
            data=dict(provider='follow',model='older')
            shared_project.resolve(data,token)
            self.assertEqual(data,dict(config,shortcut='off'))
            self.assertEqual(shared_project.snapshot(token),{'web':{}})
            self.assertNotIn('api_key',shared_project.settings(token))
        with self.assertRaises(ValueError):
            shared_project.resolve({},str(uuid.uuid4()))

    def test_overrides_are_local_to_a_single_turn(self):
        token=str(uuid.uuid4())
        shared_project.configure(token,dict(provider='cloud',model='web-model'))
        for override in ('rules','local','cloud'):
            data=dict(provider=override,model='mine',port='4321')
            shared_project.resolve(data,token)
            self.assertEqual(data,dict(provider=override,model='mine',port='4321'))
        other={}
        shared_project.resolve(other,token)
        self.assertEqual(other['model'],'web-model')
        self.assertEqual(other['shortcut'],'off')

    def test_web_model_not_ready_is_never_substituted(self):
        token=str(uuid.uuid4())
        shared_project.configure(token,dict(provider='cloud',model=''))
        with self.assertRaisesRegex(ValueError,'网页选择模型'):
            shared_project.resolve(dict(provider='follow'),token)
        with self.assertRaises(ValueError):
            shared_project.configure(token,dict(provider='local',model='invalid\nmodel'))
        with self.assertRaises(ValueError):
            shared_project.configure(token,dict(provider='local',shortcut='Enter'))

    def test_static_pdb_never_requires_vmd(self):
        for q in ('打开 PyMOL','打开 PyMOL 和 VMD','只有 PyMOL 数据，没有 VMD 数据，单独打开 PyMOL',
                  '只打开 PyMOL，不要打开 VMD'):
            ctx=dict(CONTEXT,pymol_desktop=True,vmd_desktop=True,native=['vmd'])
            def exchange(b,call):
                self.assertEqual((b,call['tool']),('pymol','desktop'))
                return dict(ok=True,result={},text='已打开')
            result=workflow.run(dict(context=ctx,query=q),exchange,scripted(('pymol','desktop')))
            self.assertEqual(result['text'],'已打开')
        result=workflow.run(dict(context=ctx,query='不要打开 PyMOL'),self.fail,scripted(text='已暂停'))
        self.assertIn('暂停',result['text'])

    def test_shared_snapshot_without_vmd(self):
        ctx=dict(CONTEXT,inside_pymol=True,shared={'pymol':dict(atoms=12,selected=4,style='球棍')})
        result=workflow.run(dict(query='查看共享数据',context=ctx),self.fail,scripted(('pymol','shared_state')))
        self.assertIn('选中 4 个',result['text'])
        self.assertNotIn('VMD',result['text'])

    def test_vmd_agent_follows_updates_and_honors_local_override(self):
        import vmd_agent
        token=str(uuid.uuid4())
        state=dict(total=7,frame=4,atoms=12,playing=False)
        seen=[]
        def complete(payload,messages):
            seen.append((payload['provider'],payload['model'],payload['port']))
            return dict(choices=[dict(message={'content':'{"answer":"ok"}'})])
        with patch.dict(desktop_vmd._sessions,{'active':dict(project=token)}), \
                patch.object(desktop_vmd,'control',return_value=state):
            for provider,model,port in [('local','first','1234'),('cloud','second','11434')]:
                shared_project.configure(token,dict(provider=provider,model=model,port=port))
                request=dict(query='你好',id='active',provider='follow')
                self.assertEqual(vmd_agent.answer(request,complete,shared_project.resolve)['text'],'ok')
                self.assertEqual(seen[-1],(provider,model,port))
            request=dict(query='当前第几帧',id='active',provider='rules')
            with self.assertRaisesRegex(ValueError,'模型'):
                vmd_agent.answer(request,self.fail,shared_project.resolve)
            self.assertEqual(len(seen),2)
