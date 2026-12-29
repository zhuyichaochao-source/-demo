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
    def test_preset_files_are_taken_from_the_pinned_version(self):
        for name, expected in md_engines.INPUTS.items():
            question = f'内置 {name} 氩气示例的输入包有哪些文件？'
            text = loop.product_guide(question, ROOT)
            self.assertIn('.bdrun', text)
            self.assertIn('无需自备', text)
            self.assertEqual({s.lower() for s in loop._ENGINE.findall(text)}, {name.lower()})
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
            guide = loop.product_guide(f'{name} 自备体系有哪些必需文件？', ROOT)
            self.assertIn('我的文件',guide)
            for t in tokens:
                self.assertIn(t,guide)
        text = loop.product_guide('How can I upload a trajectory?',ROOT)
        for t in ('.bdsim','ZIP','轨迹回放','DCD','XTC','PDB'):
            self.assertIn(t,text)
        text = loop.product_guide('内置氩原子示例的结果包怎么查看？',ROOT)
        for t in ('trajectory.bdsim','energy.csv','argon.pdb','argon.dcd','VMD'):
            self.assertIn(t,text)
        self.assertNotIn('.bdrun',text)

    def test_fail_closed_and_only_for_questions(self):
        for q in ('测量当前两点的距离','运行 NAMD 模拟 1000 步','查温度最高的帧是哪帧？'):
            self.assertEqual(loop.product_guide(q,ROOT),'')
        q = 'NAMD 输入文件需要哪些？'
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'index.html').write_bytes((ROOT/'index.html').read_bytes())
            for value in (None, 'stale'):
                if value:
                    (p/'md_inputs.py').write_text(value)
                text = loop.product_guide(q,p)
                self.assertIn('版本未核对', text)
                self.assertNotIn('.conf', text)
        self.assertEqual(loop.system_prompt('m',request=q),loop.system_prompt('m'))
        self.assertNotIn('token42',loop.product_guide(q+' token42',ROOT))

    def test_only_requested_topics(self):
        queries = {
            '我有旧结果想回放，需要怎么准备？': {'轨迹导入'},
            '不用内置的氩气示例。NAMD 我的文件要求哪些格式？': {'自备输入'},
            '氩气示例算完会导出哪些文件，能量和回放分别用哪个？': {'结果包'},
            'NAMD 的示例输入包和结果包分别有哪些文件？': {'内置示例','结果包'},
            '怎么上传旧结果的 DCD 轨迹，结果包中还有哪些文件？': {'轨迹导入','结果包'},
        }
        for q,expected in queries.items():
            text = loop.product_guide(q,ROOT)
            self.assertEqual(set(text.splitlines()) & set(loop._TOPICS),expected,q)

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
