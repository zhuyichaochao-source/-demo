"""Versioned help is independent of tool authorization and the base protocol."""
import tempfile
from test_workflow import scripted
import unittest
from pathlib import Path
from unittest.mock import Mock

import md_engines
import workflow

ROOT = Path(workflow.__file__).resolve().parent
loop = workflow.loop


class ProductTests(unittest.TestCase):
    def test_standalone_default_and_selected_guides(self):
        menu = 'workspace=BioDesk'
        base = loop.system_prompt(menu)
        self.assertEqual(base, loop.host_protocol() + '\n本轮可选软件：' + menu)
        self.assertNotIn('## 5.', base)
        for n in range(1, 9):
            text = loop.system_prompt(menu, scene_ids=[n, n])
            self.assertEqual(text.count('\n## '), 1)
            self.assertIn(f'## {n}. ', text)
        for bad in (True, 0, 9, '5', -1):
            with self.assertRaises(ValueError):
                loop.scene_guide([bad])
        self.assertIn('.bdsim', loop.system_prompt(menu, product_root=ROOT, guide_topics=['轨迹导入']))

    def test_model_requests_one_scene_without_browser_operation(self):
        data = dict(query='查询当时的读数', context=dict(web_api=2, ui_api=1,
                    files=[], frames=0, native=[], step_ps=None, selected=0))
        exchange = Mock(side_effect=AssertionError)
        model = Mock(side_effect=[{'use':'workspace'}, {'call':{'tool':'scene_guide','args':[5]}},
                                  {'answer':'ok'}])
        workflow.run(data, exchange, model)
        history = model.call_args.args[0]
        system = history[0]['content']
        self.assertIn(loop.host_protocol(),system)
        self.assertEqual(system.count('【历史与确认】'),1)
        self.assertIn('【组件与工具发现】',system)
        self.assertIn('state_tree=状态树',system)
        self.assertNotIn('【PyMOL 桌面】',system)
        self.assertIn('## 5.', history[-2]['content'])
        self.assertNotIn('## 6.', history[-2]['content'])
        exchange.assert_not_called()

    def test_preset_files_are_taken_from_the_pinned_version(self):
        for name, expected in md_engines.INPUTS.items():
            text = loop._guide_sections(['内置示例'], {name.lower()}, ROOT)
            self.assertIn('.bdrun', text)
            self.assertIn('无需自备', text)
            self.assertEqual([s.split()[1].lower() for s in text.splitlines() if s.startswith('- ')], [name.lower()])
            for file in expected:
                self.assertIn(file, text)
            other = set().union(*md_engines.INPUTS.values()) - set(expected)
            for file in other:
                self.assertNotIn(file, text)

    def test_custom_requirements_and_replay(self):
        expected = {'CHARMM':['PSF','PDB','CRD','PRM','PAR','数字','RTF','.inp'],
                    'NAMD':['PSF','PDB','PRM','PAR','.namd','.conf'],
                    'GROMACS':['TPR','MDP','TOP','GRO','PDB','ITP','NDX'],
                    'OpenMM':['State XML','System XML','PDB','JSON','Python']}
        for name, tokens in expected.items():
            guide = loop._guide_sections(['自备输入'], {name.lower()}, ROOT)
            self.assertIn('我的文件',guide)
            for t in tokens:
                self.assertIn(t,guide)
        text = loop.file_guide('轨迹导入',ROOT)
        for t in ('.bdsim','ZIP','轨迹回放','DCD','XTC','PDB'):
            self.assertIn(t,text)
        text = loop.file_guide('结果包',ROOT)
        for t in ('trajectory.bdsim','energy.csv','argon.pdb','argon.dcd','VMD'):
            self.assertIn(t,text)
        self.assertNotIn('.bdrun',text)

    def test_only_explicit_tool_topics_and_verified_documents(self):
        for q in ('测量当前两点的距离','运行 NAMD 模拟 1000 步','查温度最高的帧是哪帧？'):
            with self.assertRaises(ValueError):loop.file_guide(q,ROOT)
        q = 'NAMD 输入文件需要哪些？'
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'index.html').write_bytes((ROOT/'index.html').read_bytes())
            for value in (None, 'stale'):
                if value:
                    (p/'md_inputs.py').write_text(value)
                text = loop.file_guide('自备输入',p)
                self.assertIn('版本未核对', text)
                self.assertNotIn('.conf', text)
        self.assertEqual(loop.system_prompt('m',request=q),loop.system_prompt('m'))
        self.assertEqual(loop.system_prompt('m',request=q+' token42',product_root=ROOT),loop.system_prompt('m'))

    def test_only_requested_topics(self):
        for topic in loop._TOPICS:
            text = loop.file_guide(topic,ROOT)
            self.assertEqual(set(text.splitlines()) & set(loop._TOPICS),{topic})
        for invalid in ('NAMD 输入文件需要哪些？','自备输入 token42',''):
            with self.assertRaises(ValueError):loop.file_guide(invalid,ROOT)

    def test_live_message_does_not_add_operations(self):
        infer = Mock(return_value={'answer':'ok'})
        exchange = Mock(side_effect=AssertionError)
        q = 'NAMD 自备体系需要哪些文件？'
        context = dict(web_api=2, md_api=1, ui_api=1, files=[], frames=0, native=[], step_ps=None, selected=0)
        answer = workflow.run(dict(query=q, context=context),exchange,infer)
        self.assertEqual(answer['text'],'ok')
        system = infer.call_args[0][0][0]['content']
        self.assertNotIn('.namd',system)
        model = scripted(('workspace','file_guide','自备输入'))
        guidance = workflow.run(dict(query=q, context=context),exchange,model)
        self.assertIn('.namd',guidance['text'])
        self.assertNotIn('run_simulation',system)
        self.assertNotIn('md_intent',context)
        exchange.assert_not_called()


if __name__ == '__main__':
    unittest.main()
