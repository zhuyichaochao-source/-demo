"""Local and model-assisted continuations, without desktop software or network access."""
import json
import sys
import unittest
from unittest.mock import patch

import activity_commands as activity
import workflow
from test_workflow import scripted


class Continuations(unittest.TestCase):
    def setUp(self):
        self.rows=[
            dict(id=1,source='web',action='select',target='#1',count=4),
            dict(id=2,source='web',action='color',target='#2',count=4,color='蓝'),
            dict(id=3,source='web',action='measure',target='#3',count=2),
            dict(id=4,source='web',action='hide',target='#4',count=4),
            dict(id=5,source='pymol',action='select',target='#5',count=2),
            dict(id=6,source='vmd',action='select',target='#6',count=1,frame=3),
            dict(id=7,source='web',action='point',frame=4),
            dict(id=8,source='player',action='pause',frame=0,version=2),
            dict(id=9,source='web',action='select',target='#9',count=1),
            dict(id=10,source='web',action='frame',frame=6),
        ]
        self.ctx=dict(files=[],native=[],step_ps=None,frames=8,web_frame=6,web_api=2,
                      operation_api=1,selected=1,player=dict(initial=True,frame=1,total=10,version=2))

    def submit(self,q,model=None):
        self.calls=[]
        def exchange(backend,call):
            self.calls.append((backend,call['tool'],*call['args']))
            return dict(ok=True,result={},text='完成')
        return workflow.run(dict(context=self.ctx,operations=self.rows,query=q),exchange,model or scripted(ask='operation'))

    def test_exact_actions(self):
        for q,call in [
            ('把刚才染色的那组原子改成球棍',('pymol','show_as','#2','sticks')),
            ('把刚才染成蓝色的那些原子改成红色',('pymol','color','#2','红')),
            ('把刚才隐藏的原子显示出来',('pymol','show','#4')),
            ('选中刚刚染过色的原子',('pymol','restore_selection','#2')),
            ('把刚才在 PyMOL 里选中的也染成绿色',('pymol','color','#5','绿')),
            ('聚焦刚才在VMD点选的原子',('pymol','focus','#6')),
            ('把操作 #3 的原子染成粉色',('pymol','color','#3','粉')),
            ('继续把它们染成绿色',('pymol','color','#9','绿')),
            ('把这个选区染成和刚才一样的颜色',('pymol','color','selected','蓝')),
            ('回到刚才点击的曲线对应帧',('vmd','frame',4)),
            ('回到刚才暂停的那一帧',('vmd','player_frame',2,0)),
            ('回到操作 #8 对应的帧',('vmd','player_frame',2,0)),
            ('继续播放刚才那段模拟',('vmd','player_control',2,'播放')),
            ('回放面板跳到第 5 帧',('vmd','player_frame',2,5)),
            ('查看独立回放的温度',('vmd','player_info',2)),
        ]:
            with self.subTest(q):
                self.submit(q,scripted(call))
                self.assertEqual(self.calls,[call])
        self.submit('重新测量刚才的距离',scripted(('pymol','restore_selection','#3'),('pymol','selected_distance')))
        self.assertEqual(self.calls,[('pymol','restore_selection','#3'),('pymol','selected_distance')])

    def test_atom_serial_and_same_numbered_action_are_distinct(self):
        self.ctx['geometry']=dict(api=1,frame=1,frames=8,selected_serials=[9])
        for q,call in [
            ('把 #2 染成红色',('pymol','color','serial:#2','红')),
            ('把 #2、#3 显示为线框',('pymol','show_as','serial:#2,#3','lines')),
            ('把操作 #2 的原子染成红色',('pymol','color','#2','红')),
            ('把 #2 沿 X 轴平移 1 Å',('pymol','translate','#2',1,0,0,'current')),
            ('查询 #2 的坐标',('pymol','coordinates','#2',0)),
            ('以 #2 为中心把 #10 绕 Y 轴旋转 45 度',('pymol','rotate','#10','y',45,'#2','current')),
        ]:
            with self.subTest(q=q):
                self.submit(q,scripted(call))
                self.assertEqual(self.calls,[call])
        self.ctx['operation_api']=0
        self.submit('把 #2 染成红色',scripted(('pymol','color','serial:#2','红')))
        self.assertEqual(self.calls,[('pymol','color','serial:#2','红')])

    def test_offline_dataset_builder_entry_points(self):
        self.assertEqual(activity.references('操作 #2'),[2])
        self.assertEqual(activity.plan('聚焦操作 #2',self.ctx,self.rows),[('pymol','focus','#2')])

    def test_history_handles_and_atom_serials_use_distinct_typed_scopes(self):
        self.ctx['geometry']=dict(api=1,frame=1,frames=8,selected_serials=[9])
        with patch.dict(sys.modules,offline_activity=None):
            for q,scope in [
                ('给操作 #2 所指的那组选点换个红色。','#2'),
                ('用红色标出原子 2。','serial:#2'),
                ('给我指着的那几颗换个红色。','selected'),
            ]:
                with self.subTest(scope=scope):
                    call=('pymol','color',scope,'红')
                    self.submit(q,scripted(call))
                    self.assertEqual(self.calls,[call])
        for bad in ['#','#2,#3','#7','#200','serial:2','serial:#2,3','serial:#３',
                    'serial:#0','serial:#1,#01','serial:#9007199254740992']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                activity.check_call(dict(tool='color',args=[bad,'红']),self.rows,self.ctx)
        # A marker in the geometry namespace never requires an activity record.
        activity.check_call(dict(tool='coordinates',args=['#200',0]),self.rows,self.ctx)
        with self.assertRaises(ValueError):
            activity.check_call(dict(tool='focus',args=['#2']),[],self.ctx)

    def test_no_replay_or_silent_scope_expansion(self):
        for q in ['继续','继续刚才的操作','再来一次','先别把操作 #1 的原子染成蓝色',
                  '不要隐藏刚才染色的原子','聚焦之前标注的原子','把操作 #7 的原子染成绿色',
                  '测量刚才染色的原子的距离','回到操作 #2 对应的帧','解释操作 #2']:
            with self.subTest(q):
                self.submit(q)
                self.assertFalse(self.calls)
        self.assertEqual(self.submit('继续',scripted(ask='operation'))['type'],'ask')
        self.assertFalse(self.calls)
        self.ctx['player']['version']=4
        self.assertIn('已切换',self.submit('回到上次暂停的帧',scripted(('vmd','player_frame',2,0)))['text'])
        self.assertFalse(self.calls)

    def test_repeat_only_visual_style_on_new_selection(self):
        self.rows.append(dict(id=11,source='web',action='style',target='#11',count=4,style='line'))
        self.rows.append(dict(id=12,source='simulation',action='start',engine='NAMD'))
        for request in ('给新选区用刚才的样式','照刚才那样处理新选区'):
            self.submit(request,scripted(('pymol','show_as','selected','lines')))
            self.assertEqual(self.calls,[('pymol','show_as','selected','lines')])
        self.ctx['selected']=0
        self.submit('照刚才那样处理新选区')
        self.assertFalse(self.calls)

    def test_invalid_operation_input(self):
        self.assertIn('找不到',self.submit('聚焦操作 #123 的原子',scripted(('pymol','focus','#123')))['text'])
        self.assertFalse(self.calls)
        self.rows[0]['ids']=[1,3]
        with self.assertRaisesRegex(ValueError,'记录无效'):self.submit('统计原子',self.fail)
        del self.rows[0]['ids']
        self.rows[0]['target']='#5'
        with self.assertRaisesRegex(ValueError,'记录无效'):self.submit('统计原子',self.fail)
        self.ctx.pop('operation_api')
        self.assertEqual(self.submit('聚焦操作 #1 的原子')['type'],'ask')

    def test_model_only_sees_summaries_and_paged_history(self):
        def model(messages):
            last=json.loads(messages[-1]['content'])
            if 'request' in last:
                ctx=last['workspace']
                self.assertEqual(ctx['recent_operations'],self.rows[2:])
                self.assertNotIn('referenced_operations',ctx)
                self.assertNotIn('operations',ctx)
                return {'use':'pymol'}
            if 'dispatch' in last:
                self.assertIn('operation_history',last['interfaces'])
                return {'call':dict(tool='operation_history',args=[3])}
            result=last['receipt']
            if 'items' in result['result']:
                self.assertEqual(result['result']['items'],self.rows[:2])
                return {'call':dict(tool='focus',args=['#1'])}
            return {'answer':'已完成'}
        self.submit('聚焦操作 #1 的原子',model)
        self.assertEqual(self.calls,[('pymol','focus','#1')])
        self.assertEqual(activity.history(self.rows,0)['result']['before'],3)

    def test_model_cannot_use_an_expired_handle_or_replay_version(self):
        for b,op,args in [('pymol','color',['#55','蓝']),('pymol','focus',['#7']),
                          ('vmd','player_info',[8]),('vmd','player_frame',[2,11])]:
            def model(messages):
                msg=json.loads(messages[-1]['content'])
                if 'workspace' in msg:return {'use':b}
                if 'dispatch' in msg:return {'call':dict(tool=op,args=args)}
                self.assertFalse(msg['receipt']['ok'])
                return {'answer':'已停止'}
            self.submit('核对历史',model)
            self.assertFalse(self.calls)

    def test_model_chooses_specific_history_target_without_inferred_scope(self):
        def model(messages):
            last=json.loads(messages[-1]['content'])
            if 'workspace' in last:
                self.assertNotIn('resolved_target',last['workspace'])
                return {'use':'pymol'}
            if 'dispatch' in last:return {'call':dict(tool='color',args=['#2','红'])}
            self.assertTrue(last['receipt']['ok'])
            return {'answer':'已执行'}
        self.submit('把刚才染色的原子改成红色',model)
        self.assertEqual(self.calls,[('pymol','color','#2','红')])
        self.ctx['operation_api']=0
        self.submit('聚焦刚才染色的原子',scripted(ask='operation'))
        self.assertFalse(self.calls)

    def test_player_arguments_and_history_cursor_require_structured_integers(self):
        for op,args in [('player_info',[]),('player_frame',[2,True]),('player_control',[2,'重播']),
                        ('player_frame',[2,-1]),('player_info',[2.0]),('player_frame',[2,2.0])]:
            with self.subTest(tool=op,args=args), self.assertRaises(ValueError):
                activity.check_call(dict(tool=op,args=args),self.rows,self.ctx)
        self.ctx['player']['initial']=False
        with self.assertRaises(ValueError):
            activity.check_call(dict(tool='player_frame',args=[2,0]),self.rows,self.ctx)
        for cursor in [-1,False,'3']:
            with self.assertRaises(ValueError):activity.history(self.rows,cursor)

    def test_desktops_cannot_control_other_views(self):
        self.ctx.update(inside_vmd=True)
        self.submit('回到刚才点击的曲线对应帧',scripted(('vmd','frame',4)))
        self.assertEqual(self.calls,[('vmd','frame',4)])
        self.submit('聚焦操作 #1 的原子')
        self.assertFalse(self.calls)
        self.ctx.pop('inside_vmd')
        self.ctx.update(inside_pymol=True)
        self.submit('回到刚才点击的曲线对应帧')
        self.assertFalse(self.calls)
        self.submit('把刚才在网页选中的原子染成绿色',scripted(('pymol','color','#9','绿')))
        self.assertEqual(self.calls,[('pymol','color','#9','绿')])
