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
    def test_exact_web_view_aliases_only(self):
        for name in ('ChimeraX 表面','静电势着色'):
            self.assertIn(name,web.QUICK_STYLES)
            self.assertIn(name,web.VIEW_HELP)
            self.assertEqual(web.canonical_view_action(name),name)
        self.assertEqual(web.canonical_view_action('ChimeraX表面'),'ChimeraX 表面')
        self.assertEqual(web.canonical_view_action('ChimeraX 静电势'),'静电势着色')
        for other in ('不要切换静电势','如何切换到 ChimeraX 表面？','打开ChimeraX',['静电势'],None):
            self.assertEqual(web.canonical_view_action(other),other)

    def drive(self,query,previous=None,*,proposals=(),ask=None,**values):
        self.calls=[]
        def exchange(backend,call):
            self.calls.append((backend,call['tool'],*call['args']))
            return dict(ok=True,text='已完成',result=dict(x=10,value=2))
        return workflow.run(dict(query=query,context=workspace(**values),previous=previous),exchange,
                            scripted(*proposals,ask=ask))

    def test_independent_connections_panel_replaces_sync(self):
        menu=workflow.interfaces(workspace(ui_api=1))
        workflow.validate(menu,'workspace',dict(tool='panel',args=['connections']))
        with self.assertRaises(ValueError):
            workflow.validate(menu,'workspace',dict(tool='panel',args=['sync']))

    def test_structure_tools_require_a_multi_structure_web_menu(self):
        ids=[dict(id='main'),dict(id='ref3',visible=False)]
        tools={'structure_move','structure_action'}
        def available(rows,**options):
            ctx=workspace(viewer=dict(structures=rows),**dict(dict(ui_api=1),**options))
            return tools&workflow.interfaces(ctx).get('workspace',{}).keys()
        self.assertEqual(available(ids),tools)
        for row in (None,False,{},dict(id='ref0'),dict(id='ref'),dict(id='ref01'),
                    dict(id='ref1 '),dict(id='main'),dict(id='all'),dict(id='ref１')):
            self.assertFalse(available([ids[0],row]))
        for rows in (None,{},[],ids[:1]):self.assertFalse(available(rows))
        for key in ('inside_pymol','inside_chimerax','inside_vmd'):
            self.assertFalse(available(ids,**{key:True}))
        for options in (dict(ui_api=0),dict(web_api=1)):
            self.assertFalse(available(ids,**options))

    def test_structure_commands_validate_live_ids_and_finite_deltas(self):
        state=dict(ui_api=1,viewer=dict(active_target='main',structures=[
            dict(id='main',label='base'),dict(id='ref3',label='copy',visible=False)]))
        menu=workflow.interfaces(workspace(**state))
        def check(tool,args):
            workflow.validate(menu,'workspace',dict(tool=tool,args=args))
        for target in ('all','main','ref3'):
            check('structure_move',[target,-10000,0.25,10000])
            for action in ('reset','focus','hide','show'):
                check('structure_action',[target,action])
        check('structure_action',['all','separate'])
        invalid=[('structure_action',args) for args in (['ref3','separate'],['main','separate'],
                 ['ref3','delete'],['ref3',''],['main','show','hide'])]
        for bad in ('copy','ref1','active_target','REF3',' ref3','all ',None,[],0):
            invalid.extend([('structure_action',[bad,'show']),('structure_move',[bad,1,0,0])])
        invalid.extend(('structure_move',['main',value,0,0]) for value in (
            float('nan'),float('inf'),True,'1',10000.1,-10001))
        for call in invalid:
            with self.subTest(call=call),self.assertRaises(ValueError):check(*call)
        # A well-formed id from an earlier turn cannot be reused after replacement.
        previous=dict(backend='workspace',call=dict(tool='structure_move',args=['ref2',1,0,0]))
        with self.assertRaises(ValueError):
            workflow.check_proposal(dict(fields=['confirmation'],proposal=previous),menu,{},[])

    def test_structure_targets_are_model_decisions_only(self):
        state=dict(ui_api=1,viewer=dict(active_target='main',structures=[
            dict(id='main',label='A'),dict(id='ref2',label='B'),dict(id='ref5',label='B')]))
        event=self.drive('把 B 移到右边',ask='structure',**state)
        self.assertEqual((event['type'],self.calls),('ask',[]))
        plan=[('workspace','structure_action','all','separate'),
              ('workspace','structure_move','ref5',2.5,-1,0)]
        self.drive('按已说明的方案调整两组的位置',proposals=plan,**state)
        self.assertEqual(self.calls,plan)

    def test_partial_scope_keeps_individual_tool_targets(self):
        rows=[dict(id=key) for key in ('main','ref1','ref2')]
        viewer=dict(structures=rows,active_targets=['main','ref2'])
        ctx=workspace(ui_api=1,viewer=viewer)
        plan=[('workspace','structure_color',key,'blue') for key in viewer['active_targets']]
        decide=scripted(*plan)
        def infer(messages):
            self.assertIn('viewer.active_targets',messages[0]['content'])
            self.assertEqual(json.loads(messages[1]['content'])['workspace']['viewer'],viewer)
            return decide(messages)
        calls=[]
        def exchange(backend,call):
            calls.append((backend,call['tool'],*call['args']))
            return dict(ok=True,text='已染色')
        workflow.run(dict(query='给当前作用范围染成蓝色',context=ctx),exchange,infer)
        self.assertEqual(calls,plan)
        for target in ('main,ref2','active_targets',viewer['active_targets']):
            with self.subTest(target=target),self.assertRaises(ValueError):
                workflow.validate(workflow.interfaces(ctx),'workspace',
                                  dict(tool='structure_color',args=[target,'blue']))

    def test_display_names_resolve_to_ids_for_every_structure_operation(self):
        viewer=dict(active_target='main',structures=[
            dict(id='main',name='结构 1',label='1CRN'),
            dict(id='ref3',name='实验组 Ａ',label='1CRN',visible=False),
            dict(id='ref8',name='Structure 9',label='1CRN')])
        plan=[('structure_action','实验组 A','show'),('structure_move','实验组 a',1,2,3),
              ('structure_style',' 实验组 Ａ ','ribbon'),('structure_color','结构 1','purple'),
              ('structure_animation','Structure 9','spin'),('structure_action','all','separate')]
        self.drive('按计划修改展示',proposals=[('workspace',*op) for op in plan],ui_api=1,viewer=viewer)
        expected=['ref3','ref3','ref3','main','ref8','all']
        self.assertEqual(self.calls,[('workspace',op[0],target,*op[2:]) for op,target in zip(plan,expected)])
        event=self.drive('给实验组 A 换颜色',ask='structure',ui_api=1,viewer=viewer)
        self.assertEqual((event['type'],self.calls),('ask',[]))

    def test_unavailable_ambiguous_or_reserved_names_do_not_redirect(self):
        def tools(a,b):
            rows=[dict(id='main',label='source',name=a),dict(id='ref3',name=b)]
            return workflow.interfaces(workspace(ui_api=1,viewer=dict(structures=rows,active_target='ref3')))
        menu=tools('Å',' A\u030a ')
        self.assertEqual(menu['workspace'].display_names,())
        for target in ('Å','å','A\u030a','source','missing','把 Å 改红'):
            with self.subTest(target=target),self.assertRaises(ValueError):
                workflow.validate(menu,'workspace',dict(tool='structure_style',args=[target,'tube']))
        for bad in ('main','all','ref4','ＲＥＦ９','全部','主结构','全部结构','all structures',
                    '全部结构（2）','All Structures (2)','primary structure','对照','reference',
                    '对照 1','reference2','结构2','Structure 2','结构 1','\u200bA','x\u202e','X\nY','x'*49):
            menu=tools('甲',bad)
            with self.subTest(target=bad),self.assertRaises(ValueError):
                workflow.validate(menu,'workspace',dict(tool='structure_color',args=[bad,'blue']))
        for bad in (None,False,{},[],'   '):
            self.assertEqual(tools('甲',bad)['workspace'].display_names,('甲',))
        menu=tools('x'*48,'乙')
        with self.assertRaises(ValueError):
            workflow.validate(menu,'workspace',dict(tool='structure_action',args=['乙','separate']))
        self.assertEqual(menu['workspace'].display_names,('x'*48,'乙'))

    def test_proposals_pin_ids_before_names_can_be_reused(self):
        rows=[dict(id='main',name='原始'),dict(id='ref3',name='对照组')]
        state=dict(ui_api=1,viewer=dict(structures=rows,active_target='main'))
        proposal=dict(backend='workspace',call=dict(tool='structure_style',args=['对照组','tube']))
        question=dict(ask='确认更改对照组吗？',fields=['confirmation'],proposal=proposal)
        event=workflow.run(dict(query='给对照组换成管状，先确认',context=workspace(**state)),
                           Mock(side_effect=AssertionError),lambda messages:question)
        self.assertEqual(event['proposal']['call']['args'],['ref3','tube'])
        rows[0]['name'],rows[1]['name']='对照组','改名了'
        previous=dict(confirmed=True,fields=event['fields'],proposal=event['proposal'])
        self.drive('确认',previous,**state)
        self.assertEqual(self.calls,[('workspace','structure_style','ref3','tube')])
        with self.assertRaises(ValueError):
            self.drive('确认',dict(previous,proposal=proposal),**state)
        self.assertEqual(self.calls,[])
        rows.pop()
        with self.assertRaises(ValueError):self.drive('确认',previous,**state)
        self.assertEqual(self.calls,[])

    def test_targeted_display_rejects_absent_stale_or_malformed_targets(self):
        tools={'structure_style','structure_color','structure_animation'}
        def menu(rows,**options):
            ctx=workspace(viewer=dict(structures=rows),**dict(dict(ui_api=1),**options))
            return workflow.interfaces(ctx)
        main=[dict(id='main',type='cartoon',animation='clear',spinning=False,color='green')]
        both=main+[dict(id='ref4',type='ribbon',animation='dynamics',spinning=True,color='purple')]
        for rows in (None,[],{},both+main,main+[dict(id='ref01')],main+[dict(id='all')]):
            self.assertFalse(tools & menu(rows)['workspace'].keys())
        for option in (dict(ui_api=0),dict(web_api=1),dict(inside_pymol=True),
                       dict(inside_chimerax=True),dict(inside_vmd=True)):
            self.assertFalse(tools & menu(both,**option).get('workspace',{}).keys())
        for rows in (main,both):
            commands=menu(rows)
            self.assertTrue(tools<=commands['workspace'].keys())
            for tool in tools:
                _,choices=web.STRUCTURE_OPTIONS[tool]
                for target in [row['id'] for row in rows]+['all']:
                    for choice in choices:
                        workflow.validate(commands,'workspace',dict(tool=tool,args=[target,choice]))
                for bad in ('ref5','selected','active_target',' main','*',None,0,[]):
                    with self.subTest(tool=tool,target=bad),self.assertRaises(ValueError):
                        workflow.validate(commands,'workspace',dict(tool=tool,args=[bad,choices[0]]))
                for bad in (None,'',choices[0].upper(),'unknown','all',True,5,[]):
                    with self.subTest(tool=tool,choice=bad),self.assertRaises(ValueError):
                        workflow.validate(commands,'workspace',dict(tool=tool,args=['main',bad]))
                previous=dict(backend='workspace',call=dict(tool=tool,args=['ref4',choices[0]]))
                with self.assertRaises(ValueError):
                    workflow.check_proposal(dict(fields=['confirmation'],proposal=previous),menu(main),{},[])

    def test_duplicate_labels_are_not_implicitly_resolved_as_the_active_target(self):
        viewer=dict(active_target='ref9',structures=[dict(id='main',label='1CRN'),
                                                    dict(id='ref9',label='1CRN')])
        event=self.drive('只让那个 1CRN 自转',ask='structure',ui_api=1,viewer=viewer)
        self.assertEqual((event['type'],self.calls),('ask',[]))
        plan=[('workspace','structure_style','main','tube'),
              ('workspace','structure_color','ref9','blue'),
              ('workspace','structure_animation','all','dynamics'),
              ('workspace','structure_animation','main','clear')]
        self.drive('按刚才的计划调整显示',proposals=plan,ui_api=1,viewer=viewer)
        self.assertEqual(self.calls,plan)

    def test_full_folder_display_metadata_has_a_bounded_context_allowance(self):
        rows=[dict(id='ref'+str(i) if i else 'main',label='1CRN'*18,name='组'*46+f'{i:02d}',visible=True,
                   type='molecular-surface',color='secondary-structure',animation='uncertainty',
                   spinning=False,center=[-1234.5678]*3,offset=[1256.9345]*3) for i in range(81)]
        state=dict(ui_api=1,viewer=dict(structures=rows,active_target='ref80'),
                   recent_turns=[{'summary':'回执'*300} for _ in range(5)])
        self.assertGreater(len(workflow.compact(workspace(**state))),25000)
        action=('workspace','structure_animation','ref80','clear')
        self.drive('停掉最后一个结构的动画',proposals=[action],**state)
        self.assertEqual(self.calls,[action])
        with self.assertRaises(ValueError):
            self.drive('读取',**state,excess='x'*20000)
        with self.assertRaises(ValueError):
            self.drive('读取',ui_api=1,excess='x'*25000)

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
