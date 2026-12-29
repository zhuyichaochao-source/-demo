"""Web-only planning and dispatch tests. All responses come from synthetic points."""
import json
import sys
import unittest
from unittest.mock import Mock, patch

import geometry_commands as geo
import workflow
from test_workflow import scripted


def ctx(**extra):
    base=dict(web_api=2,geometry=dict(api=1,frame=1,frames=7,selected_serials=[2,10]),
              files=[],selected=2,frames=7,step_ps=None,native=[])
    return {**base,**extra}


class GeometryProtocols(unittest.TestCase):
    def drive(self,q,previous=None,*,proposals=(),ask=None,text=None,**extra):
        self.calls=[]
        def call(b,c):
            self.calls.append((b,c['tool'],*c['args']))
            return dict(ok=True,text='成功',result=dict(max_frame=4,min_frame=2))
        return workflow.run(dict(context=ctx(**extra),query=q,previous=previous),call,
                            scripted(*proposals,ask=ask,text=text))

    def test_only_versioned_web_clients_offer_geometry(self):
        for overrides in (dict(geometry=None),dict(inside_pymol=True),dict(inside_vmd=True),dict(web_api=1)):
            menu=workflow.interfaces(ctx(**overrides))
            self.assertNotIn('rotate',menu.get('pymol',{}))
            self.assertNotIn('trajectory_stats',menu.get('vmd',{}))
        menu=workflow.interfaces(ctx())
        self.assertTrue(set(geo.VIEW)<=menu['pymol'].keys())
        self.assertTrue(set(geo.TRACK)<=menu['vmd'].keys())
        self.assertNotIn('vmd',workflow.interfaces(ctx(frames=0)))
        files=[dict(backend='vmd',name='track.xyz',kind='trajectory'),dict(backend='charmm',name='card.crd',kind='crd')]
        menu=workflow.interfaces(ctx(files=files,frames=0))
        self.assertIn('trajectory_stats',menu['vmd'])
        self.assertNotIn('frame',menu['vmd'])
        self.assertIn('card_distance',menu['charmm'])

    def test_transform_camera_and_numbers(self):
        rows=[
            ('把 B 链沿模型 X 轴平移 2 Å，镜头固定',('translate','B',2,0,0,'current')),
            ('将选区所有帧的原子坐标平移 [1.5,-2,0]',('translate','selected',1.5,-2,0,'all')),
            ('以原点为中心，把 A 链绕 Z 轴旋转 -90°',('rotate','A','z',-90,'origin','current')),
            ('以 #2 为中心把 #10 绕 y 轴旋转 45 度',('rotate','#10','y',45,'#2','current')),
            ('把选区绕 Z 轴旋转 15 度',('rotate','selected','z',15,'center','current')),
            ('把 A 链绕方向 (1,1,0) 旋转 45 度',('rotate','A','1,1,0',45,'center','current')),
            ('把镜头绕 Y 轴转 30 度',('turn','y',30)),
            ('撤销上次坐标变换',('undo_transform',)),
            ('恢复原始坐标',('reset_coordinates',)),
            ('读原子 #10 的坐标',('coordinates','#10',0)),
            ('测量 #1,#2,#3 的夹角',('measure_geometry','angle','#1,#2,#3')),
            ('查看 #2、#3、#4、#5 的二面角',('measure_geometry','dihedral','#2,#3,#4,#5')),
            ('试算把 #2 沿 Y 轴平移 -2 Å',('preview_translate','current',2,'y',-2)),
        ]
        for q,expect in rows:
            with self.subTest(q=q):
                proposals=[('pymol',*expect)]
                self.drive(q,proposals=proposals)
                self.assertEqual(self.calls,proposals)

    def test_missing_parameters_solicit_one_field_at_a_time(self):
        previous=None
        earlier=[]
        for q,field in [('旋转原子坐标','geo_scope'),('B 链','geo_axis'),('Z 轴','geo_angle')]:
            event=self.drive(q,previous,ask=field)
            self.assertFalse(self.calls)
            self.assertEqual(event['fields'],[field])
            previous=dict(query=event['request'],fields=event['fields'],earlier=earlier[:])
            earlier.append(q)
        proposals=[('pymol','rotate','B','z',45,'center','current')]
        self.drive('45 度',previous,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        e=self.drive('把选区的原子坐标平移',ask='geo_vector')
        proposals=[('pymol','translate','selected',1,2,3,'current')]
        self.drive('(1,2,3)',dict(query=e['request'],fields=e['fields']),proposals=proposals)
        self.assertEqual(self.calls,proposals)

    def test_model_can_pause_or_change_tasks_without_replaying_pending_edit(self):
        pending = dict(query='将选区平移', fields=['geo_vector'])
        for query, field in [('先别平移选区', None), ('不要旋转 B 链的坐标', None),
                             ('选区绕 X 轴旋转，等我确认', 'confirmation'),
                             ('当前选区平移 (2,3,0)', 'geo_scope'), ('不要转动镜头', None)]:
            with self.subTest(query=query):
                event = self.drive(query, pending, selected=0, ask=field)
                self.assertEqual(event['type'], 'ask' if field else 'answer')
                self.assertFalse(self.calls)
        for query, action in [
            ('换个问题，先看看距离', ('pymol', 'measure_geometry', 'distance', 'selected')),
            ('只读选区坐标', ('pymol', 'coordinates', 'selected', 0)),
            ('试算平移选区', ('pymol', 'preview_translate', 'current', 2, 'x', 1)),
            ('把镜头绕 Z 轴转动 90 度', ('pymol', 'turn', 'z', 90)),
            ('撤销上次旋转', ('pymol', 'undo_transform')),
            ('把选区坐标绕 Z 轴旋转 90 度', ('pymol', 'rotate', 'selected', 'z', 90, 'center', 'current')),
        ]:
            with self.subTest(query=query):
                self.drive(query, pending, proposals=[action])
                self.assertEqual(self.calls, [action])

    def test_confirmed_rotation_uses_structured_pivot_and_scope(self):
        first = '以我现在选中的原子为中心按照x轴旋转九十度'
        action = ('pymol', 'rotate', 'all', 'x', 90, '#238', 'current')
        state = dict(selected=1, frames=1, geometry=dict(api=1, frame=1, frames=1, atoms=327,
                                              selected_serials=[238], linked=False))
        for query, previous in [
            ('整个蛋白质', dict(query=first, asked='旋转对象是？', fields=['geo_scope'])),
            ('确认执行', dict(query='整个蛋白质', asked='以 #238 为中心转整个结构，是否确认？',
                          fields=['confirmation'], earlier=[first])),
            ('x轴90度', dict(query='把整个蛋白质以选中的原子为中心旋转', asked='请给出轴和角度。',
                         fields=['geo_axis', 'geo_angle'])),
            ('整个蛋白质以 #238 为中心，绕 x 轴旋转九十度', None),
        ]:
            # The packaged viewer omits the dataset builders' legacy parser.
            with self.subTest(query=query), patch.dict(sys.modules, {'offline_geometry': None}):
                self.drive(query, previous, proposals=[action], **state)
                self.assertEqual(self.calls, [action])

    def test_rotation_button_resumes_proposal_but_typed_correction_can_change_it(self):
        first = '以我现在选中的原子为中心按照x轴旋转九十度'
        state = dict(selected=1, frames=1, geometry=dict(api=1, frame=1, frames=1, atoms=327,
                                                        selected_serials=[238], linked=False))
        request = dict(query='整个蛋白质', context=ctx(**state),
                       previous=dict(query=first, asked='旋转对象是？', fields=['geo_scope']))
        proposal = dict(backend='pymol', call=dict(tool='rotate', args=['all', 'x', 90, '#238', 'current']))
        exchange = Mock()
        def ask(messages):
            return dict(ask='以 #238 为中心，整个结构绕 X 轴转 90°，确认执行？',
                        fields=['confirmation'], proposal=proposal)
        event = workflow.run(request, exchange, ask)
        exchange.assert_not_called()
        self.assertEqual(event['proposal'], proposal)
        previous = dict(query=event['request'], asked=event['text'], fields=event['fields'],
                        proposal=event['proposal'], earlier=[first])
        self.drive('确认执行', dict(previous, confirmed=True), **state)
        self.assertEqual(self.calls, [('pymol', 'rotate', 'all', 'x', 90, '#238', 'current')])
        action = ('pymol', 'rotate', 'all', 'y', -35, '#238', 'current')
        self.drive('改成绕 y 轴负 35 度', previous, proposals=[action], **state)
        self.assertEqual(self.calls, [action])
        # A view linked to the desktop after the question is no longer editable.
        with self.assertRaises(ValueError):
            self.drive('确认执行', dict(previous, confirmed=True), geometry=dict(api=1, linked=True))
        self.assertFalse(self.calls)

    def test_structured_coordinate_arguments_support_live_viewer_scopes(self):
        for scope, axis, pivot in [
            ('all', 'x', '#238'), ('#2,#10', '-1,1,0', '#238'),
            ('@位点_1', '1，0，-1', '0.5, -1, 2e-3'), ('previous', 'Z', 'center'),
            ('A', 'y', 'origin'), ('serial:#2,#10', '0,0,1', '11.49,15.773,7.038'),
            ('#2，10', 'x', '#10'),
        ]:
            with self.subTest(scope=scope):
                action = ('pymol', 'rotate', scope, axis, -12.5, pivot, 'all')
                self.drive('按上述要求执行', proposals=[action])
                self.assertEqual(self.calls, [action])

    def test_inconsistent_or_invalid_geometry_arguments_produce_an_error_without_dispatch(self):
        for tool, args, extra in [
            ('rotate', ['selected', 'x', 90, 'center', 'current'], dict(selected=0)),
            ('rotate', ['all', 'x', 90, '#238', 'current'], dict(geometry=dict(api=1, linked=True))),
            ('rotate', ['#2,#2', 'x', 90, '#238', 'current'], {}),
            ('rotate', ['serial:#2,10', 'x', 90, '#238', 'current'], {}),
            ('rotate', ['all', 'x', 90, '#0', 'current'], {}),
            ('rotate', ['all', 'x', 90, '#2,#10', 'current'], {}),
            ('rotate', ['all', 'x', 90, 'selected', 'current'], {}),
            ('rotate', ['all', 'x', 90, '0,nan,1', 'current'], {}),
            ('rotate', ['all', 'x', 90, '1,1e99,1', 'current'], {}),
            ('rotate', ['all', 'x', 360001, 'origin', 'current'], {}),
            ('rotate', ['all', 'x', '90', 'origin', 'current'], {}),
            ('rotate', ['all', '0,0,0', 90, 'origin', 'current'], {}),
            ('rotate', ['all', 'xyz', 90, 'origin', 'current'], {}),
            ('rotate', ['all', 'x', 90, 'origin', 'unknown'], {}),
            ('turn', ['1,1,0', 45], {}),
            ('turn', ['x', -360001], {}),
            ('translate', ['selected', 0, 0, 1, 'current'], dict(selected=0)),
            ('translate', ['all', 1e10, 0, 1, 'current'], {}),
            ('align_coordinates', ['all', 8, 'current'], {}),
            ('frame', [0], {}), ('frame', [8], {}),
        ]:
            with self.subTest(tool=tool, args=args, extra=extra):
                exchange = Mock()
                state = ctx(**extra)
                propose = scripted(('vmd' if tool == 'frame' else 'pymol', tool, *args))
                receipts = []
                def decide(messages):
                    packet = json.loads(messages[-1]['content'])
                    if 'receipt' in packet:
                        receipts.append(packet['receipt'])
                    return propose(messages)
                event = workflow.run(dict(query='执行操作', context=state), exchange, decide)
                exchange.assert_not_called()
                self.assertEqual(event['type'], 'answer')
                self.assertEqual(len(receipts), 1)
                self.assertFalse(receipts[0]['ok'])
                self.assertTrue(receipts[0]['error'])

    def test_numeric_boundaries_before_json_encoding(self):
        # Non-finite values cannot be sent as JSON messages.
        for angle in (float('nan'), float('inf'), float('-inf')):
            with self.subTest(angle=angle), self.assertRaises(ValueError):
                geo.validate_call(dict(tool='rotate', args=['all', 'x', angle, '#238', 'current']), ctx())
        for angle in (-360000, 360000):
            geo.validate_call(dict(tool='rotate', args=['all', 'x', angle, '#238', 'current']), ctx())

    def test_named_attachments_and_cross_frame_queries_dont_jump(self):
        files=[dict(backend='vmd',kind='trajectory',name='track.xyz',frames=9),dict(backend='charmm',kind='crd',name='card.crd')]
        for q,action in [
            ('track.xyz 第 3 帧原子 2 的坐标',('vmd','frame_xyz','track.xyz',3,2)),
            ('查 track.xyz 的第 4 帧原子 1 和 2 的距离',('pymol','pdb_distance','track.xyz',1,2,4)),
            ('track.xyz 第 3 帧最右的原子',('vmd','rightmost_marker','track.xyz',3)),
            ('track.xyz 中标记 4 的 X 坐标最大在哪一帧',('vmd','peak_x_frame','track.xyz',4)),
            ('看 card.crd 中标记 3 和 1 的直线距离',('charmm','card_distance','card.crd',3,1)),
            ('分析选区第 2 到 6 帧的距离',('vmd','trajectory_stats','current','distance','selected',2,6,1)),
            ('整条轨迹全部原子相对第 2 帧的未叠合 RMSD',('vmd','trajectory_stats','current','raw_rmsd','all',1,0,2)),
        ]:
            with self.subTest(q=q):
                proposals=[action]
                self.drive(q,files=files,proposals=proposals)
                self.assertEqual(self.calls,proposals)
        self.drive('查 missing.xyz 的第 3 帧原子 1 和 2 的距离',files=files)
        self.assertFalse(self.calls)
        result=self.drive('查 track.xyz 第 38 帧原子 1 的坐标',files=files,ask='geo_frame')
        self.assertFalse(self.calls)
        self.assertEqual(result['fields'],['geo_frame'])
        previous=dict(query=result['request'],fields=result['fields'])
        proposals=[('vmd','frame_xyz','track.xyz',9,1)]
        self.drive('改为最后一帧，给刚才那个序号的坐标',files=files,previous=previous,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('vmd','frame_xyz','track.xyz',4,1)]
        self.drive('第 4 帧',files=files,previous=previous,proposals=proposals)
        self.assertEqual(self.calls,proposals)

    def test_frame_jump_uses_only_the_returned_peak(self):
        proposals=[('vmd','trajectory_stats','current','distance','#2,#10',1,0,1),('vmd','frame',4)]
        self.drive('计算轨迹中 #2 和 #10 的距离，跳到最大值帧',proposals=proposals)
        self.assertEqual(self.calls,proposals)

    def test_precise_legacy_migrations(self):
        self.assertEqual(geo.canonical('pymol',dict(tool='translate',args=[[1,0,-2],'%ui_pick'],kwargs=dict(camera=0))),
                         dict(tool='translate',args=['selected',1,0,-2,'current']))
        with self.assertRaises(ValueError):
            geo.canonical('pymol',dict(tool='rotate',args=['z',30,'%old and chain "A"']))
        with self.assertRaises(ValueError):
            geo.canonical('pymol',dict(tool='rotate',args=['z',30,'selected'],kwargs=dict(camera=1)))

    def test_fit_center_rmsf_and_explicit_navigation(self):
        for q,expect in [
            ('把 B 链的几何中心移到原点',[('pymol','center_coordinates','B',0,0,0,'current')]),
            ('把选区所有帧的几何中心移至 (1,2,3)',[('pymol','center_coordinates','selected',1,2,3,'all')]),
            ('将 A 链所有帧的坐标叠合到第 2 帧',[('pymol','align_coordinates','A',2,'all')]),
            ('求 A 链未叠合 RMSF',[('vmd','atom_rmsf','current','A',1,0,0,0)]),
            ('分析全部原子第 2 到 6 帧相对第 3 帧的叠合 RMSF',[('vmd','atom_rmsf','current','all',2,6,3,0)]),
            ('不切帧，读取第 5 帧 #143 的位置',[('vmd','frame_xyz','current',5,143)]),
            ('切到第 3 帧然后读 #10 的坐标',[('vmd','frame',3),('pymol','coordinates','#10',0)]),
            ('撤销上一次坐标变换，查选区几何中心',[('pymol','undo_transform'),('pymol','coordinates','selected',0)]),
            ('按文件顺序列出第 14 个原子的坐标',[('pymol','coordinates','all',13)]),
        ]:
            with self.subTest(q=q):
                proposals=expect
                self.drive(q,proposals=proposals)
                self.assertEqual(self.calls,proposals)
        for q,tool,args in [
            ('叠合到第 1 帧后选区的 RMSF','align_coordinates',['selected',1,'current']),
            ('不要切换帧，看看第 6 帧','frame',[6]),
            ('只看刚才平移后的坐标','translate',['selected',1,0,0,'current']),
            ('选区的坐标叠合到第 5 帧','align_coordinates',['selected',1,'current']),
        ]:
            with self.assertRaises(ValueError):
                geo.guard(q,dict(tool=tool,args=args),ctx())

    def test_chained_geometry_uses_received_frame_serial_and_target(self):
        files=[dict(backend='vmd',name='points.xyz',kind='trajectory',frames=8),
               dict(backend='gromacs',name='table.xvg',kind='table',columns=['frame','temp_K'])]
        point=[1.25,-3,0.5]
        def read(q,first,follow):
            calls=[]
            def exchange(b,c):
                calls.append((b,c['tool'],*c['args']))
                values={'peak_x_frame':6,'temp_at_frame':307,'frame_xyz':point,'rightmost_marker':11,'center_coordinates':{}}
                return dict(ok=True,text='ok',result=values[c['tool']])
            def model(messages):
                last=json.loads(messages[-1]['content'])
                if 'workspace' in last:return {'use':first[0]}
                if 'dispatch' in last and not calls:
                    return {'call':{'tool':first[1],'args':list(first[2:])}}
                if len(calls)==1:
                    record=messages[-3] if 'dispatch' in last else messages[-1]
                    b,tool,*args=follow(json.loads(record['content'])['receipt']['result'])
                    return {'use':b} if b!=first[0] and 'dispatch' not in last else {'call':{'tool':tool,'args':args}}
                return {'answer':'已核对'}
            workflow.run(dict(context=ctx(files=files),query=q),exchange,model)
            return calls
        self.assertEqual(read('points.xyz 的 #5 哪帧 X 最大？按帧号去 table.xvg 查 temp_K',
                              ('vmd','peak_x_frame','points.xyz',5),lambda frame:('gromacs','temp_at_frame','table.xvg',frame)),[
            ('vmd','peak_x_frame','points.xyz',5),('gromacs','temp_at_frame','table.xvg',6)])
        self.assertEqual(read('请读 points.xyz 第 2 帧最右点和对应的 XYZ',
                              ('vmd','rightmost_marker','points.xyz',2),lambda serial:('vmd','frame_xyz','points.xyz',2,serial)),[
            ('vmd','rightmost_marker','points.xyz',2),('vmd','frame_xyz','points.xyz',2,11)])
        q='先从 points.xyz 读第 3 帧 #5 的位置，再把当前结构选区形心移至这个点'
        self.assertEqual(read(q,('vmd','frame_xyz','points.xyz',3,5),
                              lambda xyz:('pymol','center_coordinates','selected',*xyz,'current')),[('vmd','frame_xyz','points.xyz',3,5),('pymol','center_coordinates','selected',*point,'current')])
        for results in ([],[dict(backend='vmd',call=dict(tool='frame_xyz',args=['points.xyz',3,5]),receipt=dict(ok=True,result=point))]):
            with self.assertRaisesRegex(ValueError,'目标点'):
                geo.guard(q,dict(tool='center_coordinates',args=['selected',9,9,9,'current']),ctx(files=files),results)
        for query,tool,args in [
                ('平移选区','translate',['selected',3,3,3,'current']),
                ('旋转 A 链的坐标','rotate',['A','x',90,'origin','current']),
                ('读取第 3 帧的坐标','frame',[3])]:
            with self.assertRaises(ValueError):geo.guard(query,dict(tool=tool,args=args),ctx())

    def test_followup_reuses_geometry_only_from_a_matching_read(self):
        last=dict(tool='atom_rmsf',args=['current','B',2,6,0,0])
        proposals=[('vmd','atom_rmsf','current','B',2,6,3,0)]
        self.drive('沿用相同范围，叠合到第 3 帧后再算 RMSF',previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('vmd','atom_rmsf','current','B',2,6,0,48)]
        self.drive('刚才的 RMSF 继续翻页，给我第 55 行',previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('vmd','atom_rmsf','current','B',2,6,0,48)]
        self.drive('继续翻页，给我第 55 行',previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('vmd','atom_rmsf','current','B',2,5,4,0)]
        self.drive('同一范围取第 2 至 5 帧，叠合到第 4 帧，求 RMSF',previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        last=dict(tool='trajectory_stats',args=['current','raw_rmsd','A',2,6,5])
        proposals=[('vmd','trajectory_stats','current','rmsd','A',2,6,7)]
        self.drive('沿用这条链，把参考改成第 7 帧，再算叠合 RMSD',previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('vmd','trajectory_stats','current','raw_rmsd','A',2,6,5)]
        self.drive('相同范围相同参考，给未叠合 RMSD',previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        event=self.drive('沿用上次范围，再算未叠合 RMSD',previous_geometry={'stale':True},ask='geo_scope')
        self.assertEqual(event['type'],'ask')
        self.assertEqual(self.calls,[])
        event=self.drive('沿用上次范围，再算未叠合 RMSD',selected=0,ask='geo_scope',text='没有可沿用的选区。')
        self.assertEqual(event['type'],'ask')
        self.assertIn('没有可沿用',event['text'])
        self.assertEqual(self.calls,[])
        proposals=[('pymol','translate','selected',2,0,0,'current')]
        self.drive('把选区沿 X 轴平移 2 Å',previous_geometry={'stale':True},proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('pymol','coordinates','selected',0)]
        self.drive('先不要做变换，重新读出当前选区的坐标',proposals=proposals)
        self.assertEqual(self.calls,proposals)
        self.drive('先不要做变换，重新读取后将选区沿 X 轴平移 2 Å')
        self.assertEqual(self.calls,[])
        with self.assertRaisesRegex(ValueError,'已变化'):
            geo.guard('沿用上次范围，再算 RMSF',dict(tool='atom_rmsf',args=['current','all',1,0,1,0]),ctx(previous_geometry={'stale':True}))

    def test_missing_table_row_preserves_peak_and_failure(self):
        files=[dict(backend='vmd',kind='trajectory',name='a.xyz',frames=7),
               dict(backend='gromacs',kind='table',name='table.xvg',columns=['frame','temp_K'])]
        def exchange(b,c):
            if b=='vmd':return dict(ok=True,text='峰值出现在第 5 帧。',result=5)
            return dict(ok=False,error='表中没有这一帧。')
        event=workflow.run(dict(query='a.xyz 的 #2 哪帧 X 最大？按帧号去 table.xvg 查 temp_K',context=ctx(files=files)),exchange,
                           scripted(('vmd','peak_x_frame','a.xyz',2),('gromacs','temp_at_frame','table.xvg',5)))
        self.assertEqual(event['type'],'answer')
        self.assertIn('峰值出现在第 5 帧',event['text'])
        self.assertIn('表中没有这一帧',event['text'])

    def test_previous_frame_works_across_explicit_file_changes(self):
        files=[dict(backend='vmd',kind='trajectory',name=f,frames=7) for f in ('a.xyz','b.xyz')]
        last=dict(tool='frame_xyz',args=['a.xyz',5,2])
        proposals=[('pymol','pdb_distance','a.xyz',2,3,5)]
        self.drive('还是刚才那帧，读取 #2 到 #3 的距离',files=files,previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        proposals=[('vmd','frame_xyz','b.xyz',5,2)]
        self.drive('回到高亮文件，重查同一个点和帧',files=files,active_file='b.xyz',previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
        last=dict(tool='peak_x_frame',args=['a.xyz',2],value=4,column='temp_at_frame')
        files.append(dict(backend='gromacs',kind='table',name='next.xvg',columns=['frame','temp_K']))
        proposals=[('gromacs','temp_at_frame','next.xvg',4)]
        self.drive('用 next.xvg 查这个帧号，别重算峰值',files=files,previous_geometry=last,proposals=proposals)
        self.assertEqual(self.calls,proposals)
