"""Checks for versioned web-only routing. No renderer or model needed."""
import json
import unittest
from unittest.mock import Mock

import workflow
from test_workflow import scripted
import web_commands as web

LOG=dict(name='run.log',backend='namd',kind='table',columns=['TS','TEMP','TEMPAVG','TOTAL'])
CURVE=dict(name='trace.xvg',backend='gromacs',kind='table',
           columns=['Time (ps)','step','frame','temp_K','density'],units=['ps','','','K',''])
XML=dict(name='system.xml',backend='openmm',kind='xml')


def workspace(**values):
    return dict(dict(files=[],frames=0,selected=2,native=[],step_ps=None,web_api=2),**values)


class WebCommands(unittest.TestCase):
    def drive(self,query,previous=None,*,proposals=(),ask=None,**values):
        self.calls=[]
        def exchange(backend,call):
            self.calls.append((backend,call['tool'],*call['args']))
            return dict(ok=True,text='已完成',result=dict(x=10,value=2))
        return workflow.run(dict(query=query,context=workspace(**values),previous=previous),exchange,
                            scripted(*proposals,ask=ask))

    def test_dynamic_menu_is_limited_to_connected_clients_and_attachments(self):
        for params in (dict(web_api=1),dict(inside_pymol=True),dict(inside_vmd=True)):
            menu=workflow.interfaces(workspace(files=[LOG],**params))
            self.assertNotIn('show_as',menu.get('pymol',{}))
            self.assertNotIn('lookup',menu.get('namd',{}))
        menu=workflow.interfaces(workspace(files=[LOG,CURVE,XML]))
        self.assertTrue(set(web.SELECTION)<=menu['pymol'].keys())
        for backend,items in web.LEGACY.items():
            self.assertTrue(set(items)<=menu[backend].keys())
            self.assertTrue(set(web.ANALYSIS)<=menu[backend].keys())
        self.assertNotIn('lookup',menu['openmm'])
        self.assertNotIn('total_mass_da',workflow.interfaces(workspace(files=[dict(XML,kind='table')]))['openmm'])
        self.assertNotIn('namd',workflow.interfaces(workspace()))

    def test_legacy_aliases_are_for_offline_conversion_only(self):
        for old,new in [(('count_atoms',['%ui_pick']),['selected']),
                        (('show_as',['sticks','%ui_pick']),['selected','sticks']),
                        (('color',['blue','%ui_pick']),['selected','蓝'])]:
            exchange=Mock(return_value=dict(ok=True,result={},text='已完成'))
            actions=iter([dict(use='pymol'),dict(call=dict(tool=old[0],args=old[1])),dict(answer='ok')])
            workflow.run(dict(query='已选对象',context=workspace()),exchange,lambda _:next(actions))
            self.assertEqual(web.canonical('pymol',dict(tool=old[0],args=old[1]),workspace())['args'],new)
            exchange.assert_called_once_with('pymol',dict(tool=old[0],args=old[1]))
        with self.assertRaises(ValueError):
            web.canonical('pymol',dict(tool='color',args=['blue','%old_object']),workspace())
        for template in ([True],['run.log',3],[]):
            with self.assertRaises(ValueError):
                workflow.validate(workflow.interfaces(workspace(files=[LOG])),'namd',dict(tool='peak_step',args=template))

    def test_scoped_changes_and_receipt_order(self):
        proposals=[('pymol','selected_distance'),('pymol','color','selected','蓝')]
        self.drive('把选中的染成蓝色，距离也报一下。',proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('pymol','show_as','previous','sticks')]
        self.drive('把刚才选中的显示成球棍',selected=0,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('pymol','color','@site1','绿')]
        self.drive('把 @site1染成绿色',selection=dict(saved=[dict(name='site1')]),proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('pymol','save_selection','selected','panel_688')]
        self.drive('把现在这组选区命名为 panel_688，之后还要回来对照。',proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('pymol','save_selection','selected','site22')]
        self.drive('给这组选区起名 site22 留着用',proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('pymol','count_atoms','selected')]
        self.drive('当前选区有多少个原子？',selected=0,proposals=proposals)
        self.assertEqual(self.calls,proposals)

    def test_clarification_does_not_execute_incomplete_requests(self):
        event=self.drive('给当前选区换个颜色',ask='color')
        self.assertEqual(event['fields'],['color'])
        self.assertFalse(self.calls)
        proposals=[('pymol','color','selected','黄')]
        self.drive('黄色',previous=dict(query=event['request'],fields=event['fields']),proposals=proposals)
        self.assertEqual(self.calls,proposals)
        event=self.drive('把选中的显示为球体',selected=0,ask='selection')
        self.assertEqual(event['fields'],['selection'])
        self.assertFalse(self.calls)

    def test_wait_returns_model_question_without_execution(self):
        for q in ('把选中的染成蓝色，等我确认','先不要执行，查一下 run.log','do nothing until I confirm'):
            infer=Mock(return_value=dict(ask='确认后再继续吗？',fields=['confirmation']))
            exchange=Mock()
            event=workflow.run(dict(query=q,context=workspace()),exchange,infer)
            self.assertEqual(event['type'],'ask')
            self.assertEqual(event['fields'],['confirmation'])
            self.assertIn('暂停、拒绝、取消时不执行',infer.call_args.args[0][0]['content'])
            exchange.assert_not_called()
            self.assertEqual(infer.call_count,1)
        for q in ('不要把选区涂蓝色','不要隐藏选中原子','当前选区换成 cartoon 表示'):
            self.drive(q)
            self.assertFalse(self.calls)

    def test_pick_file_respects_explicit_name_and_ambiguity(self):
        files=[LOG,dict(LOG,name='backup_run.log')]
        event=self.drive('看一下末步温度',files=files,ask='file')
        self.assertEqual(event['fields'],['file'])
        self.assertFalse(self.calls)
        proposals=[('namd','column_stats','backup_run.log','TEMP')]
        self.drive('backup_run.log',files=files,previous=dict(query=event['request'],fields=event['fields']),proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('namd','lookup','run.log','TS',20,'TEMPAVG')]
        self.drive('查 run.log 第 20 步的 TEMPAVG',files=files,active_file='backup_run.log',proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('namd','range_stats','run.log','TEMP',10,20)]
        self.drive('查第 10 到 20 步的温度均值',files=files,active_file='run.log',proposals=proposals)
        self.assertEqual(self.calls,proposals)
        self.assertEqual(self.drive('找 missing.log 末步温度',files=[LOG],ask='file')['type'],'ask')
        self.assertFalse(self.calls)

    def test_frame_and_step_do_not_require_time_hint(self):
        for query,src,value,dst in [('第 3 帧对应步号','frame',3,'step'),('步号 250 对应保存帧号','step',250,'frame'),
                                    ('保存帧 3 的密度','frame',3,'density'),('0.1 ps 对应第几帧','Time (ps)',0.1,'frame')]:
            proposals=[('gromacs','lookup','trace.xvg',src,value,dst)]
            self.drive('查 trace.xvg '+query,files=[CURVE],proposals=proposals)
            self.assertEqual(self.calls,proposals,query)
        self.drive('查 trace.xvg 在 0.2 ns 的密度',files=[CURVE])
        self.assertFalse(self.calls)

    def test_readback_is_paged_and_bound_to_one_archive(self):
        first=[dict(turn=2,query='first',answer='1'*2500)]
        other=[dict(turn=2,query='second')]
        read=web.page_reader(first)
        page=read(2,0)
        text=page['text']+read(2,page['next_offset'])['text']
        self.assertEqual(json.loads(text),first[0])
        self.assertNotIn('first',web.page_reader(other)(2,0)['text'])
        for args in ((False,0),(1,0),(2,-1),(2,99999)):
            self.assertRaises(ValueError,read,*args)
        self.assertRaises(ValueError,web.page_reader,first*2)
        self.assertIsNone(web.page_reader([]))
