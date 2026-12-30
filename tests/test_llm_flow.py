"""Boundary between conversational decisions and deterministic software dispatch."""
import ast
import inspect
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import desktop_followup
import workflow
from test_workflow import request, scripted

ROOT=Path(workflow.__file__).resolve().parent
CALL=dict(tool='rotate',args=['all','x',90,'#238','current'])
PROPOSAL=dict(backend='pymol',call=CALL)


class ModelBoundary(unittest.TestCase):
    def data(self,q='是的',provider='local',**changes):
        data=request(q,provider,web_api=2,geometry=dict(api=1,selected_serials=[238]),selected=1)
        data.update(changes)
        return data

    def test_execution_does_not_classify_user_text(self):
        # Check the shipped driver, not legacy offline training utilities.
        for module in (workflow,workflow.loop,workflow.geometry,workflow.activity,workflow.web,workflow.cx,desktop_followup):
            tree=ast.parse(inspect.getsource(module))
            for node in ast.walk(tree):
                if isinstance(node,ast.Import):
                    self.assertNotIn('re',[a.name for a in node.names],module.__name__)
                elif isinstance(node,ast.ImportFrom):
                    self.assertNotEqual(node.module,'re',module.__name__)
        tree=ast.parse(inspect.getsource(workflow.run))
        for fn in [n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name in ('execute','dispatch')]:
            self.assertFalse({'data','q','previous'} & {n.id for n in ast.walk(fn) if isinstance(n,ast.Name)})
        for name in ('workflow.js','session.js'):
            text=(ROOT/name).read_text()
            for matcher in ('RegExp(','.match(','.matchAll(','.test('):
                self.assertNotIn(matcher,text,name)

    def test_prior_dialogue_is_preserved_for_both_providers_without_an_offline_router(self):
        first=dict(query='以我现在选中的原子为中心旋转九十度',asked='沿哪条轴？',fields=['axis'])
        second=dict(query='x轴90度',asked='旋转对象是？',fields=['scope'])
        previous=dict(query='整个蛋白质',asked='确认执行吗？',fields=['confirmation'],dialogue=[first,second])
        for provider in ('cloud','local'):
            for reply in ('是的','确认执行','按我上面补充的就行'):
                with self.subTest(provider=provider,reply=reply),patch.dict('sys.modules',
                        {k:None for k in ('offline_web','offline_geometry','offline_chimerax','offline_activity','reading_history')}):
                    exchange=Mock(return_value=dict(ok=True,text='已旋转'))
                    infer=Mock(side_effect=scripted(('pymol','rotate',*CALL['args'])))
                    result=workflow.run(self.data(reply,provider,previous=previous),exchange,infer)
                    self.assertEqual(result['text'],'已旋转')
                    exchange.assert_called_once_with('pymol',CALL)
                    messages=infer.call_args.args[0]
                    self.assertEqual(json.loads(messages[1]['content'])['previous_question'],previous)
                    self.assertEqual(json.loads(messages[2]['content'])['request'],reply)
                    self.assertNotIn(reply,messages[0]['content'])

    def test_staged_click_does_not_allow_a_second_edit(self):
        previous=dict(query='等我点确认',asked='按该参数旋转？',fields=['confirmation'],
                      confirmed=True,proposal=PROPOSAL)
        for other in [CALL,dict(tool='color',args=['all','蓝'])]:
            with self.subTest(tool=other['tool']):
                exchange=Mock(return_value=dict(ok=True,text='已完成'))
                actions=iter([dict(call=other),dict(answer='结束')])
                infer=Mock(side_effect=lambda _:next(actions))
                workflow.run(self.data(previous=previous),exchange,infer)
                exchange.assert_called_once_with('pymol',CALL)
                messages=infer.call_args.args[0]
                receipts=[json.loads(m['content'])['receipt'] for m in messages if m['role']=='user'
                          and 'receipt' in json.loads(m['content'])]
                self.assertEqual([r['ok'] for r in receipts],[True,False])

    def test_invalid_proposal_never_reaches_viewer(self):
        for proposal in (None,{},dict(PROPOSAL,backend='unknown'),
                         dict(PROPOSAL,call=dict(tool='rotate',args=['all'])),
                         dict(PROPOSAL,call=dict(tool='rotate',args=['all','z',30,'#0','current']))):
            exchange=Mock()
            ask=Mock(return_value=dict(ask='确认？',fields=['confirmation'],proposal=proposal))
            with self.subTest(proposal=proposal),self.assertRaises(ValueError):
                workflow.run(self.data(),exchange,ask)
            exchange.assert_not_called()

    def test_no_pending_action_or_a_cancellation_can_finish_without_a_call(self):
        for text,action in [('确认执行',dict(ask='哪一项？',fields=['goal'])),
                            ('取消',dict(answer='已取消'))]:
            exchange=Mock()
            result=workflow.run(self.data(text),exchange,Mock(return_value=action))
            self.assertEqual(result['text'],next(iter(action.values())))
            exchange.assert_not_called()
