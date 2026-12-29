"""Independent table-edit examples. No benchmark, weights or network access."""
import json
import random
import unittest
from unittest.mock import Mock

import reading_history as rh
import workflow
from test_workflow import legacy_history
from test_reading_history import entry, workspace, drive


class TableEdits(unittest.TestCase):
    def setUp(self):
        self.base = [entry(1, 10), entry(2, 20), entry(3, 30)]

    def run_local(self, query, history, ctx=None):
        no_call = Mock(side_effect=AssertionError('history fixture requested a new measurement'))
        data = dict(query=query, context=ctx or workspace(history), archive=history)
        event = workflow.run(data, no_call, legacy_history(available=bool(history)))
        no_call.assert_not_called()
        return event

    def test_correction_or_extra(self):
        last = '核对表格第 2 项当前填的数字。'
        for q, want in (
            ('把第 2 项改成 99，别追加。', 99),
            ('更正一下，第二项现在记为 99。', 99),
            ('第 2 项更新为 99，别新增一行。', 99),
            ('替换原来的第二项，记为 99。', 99),
            ('请把第２格修正成新读数，这次只报新的。', 99),
            ('核实后，请订正表格第 2 栏。', 99),
            ('把第二项换成另一个数，这次用重新读出的值。', 99),
            ('Correction: the value in box 2 should be 99.', 99),
            ('Please overwrite slot #2 with the new measurement.', 99),
            ('仅供对照，第 2 项保持不变。', 20),
            ('只作参考，不覆盖第 2 格。', 20),
            ('For comparison only. Keep entry 2 unchanged.', 20),
        ):
            records = self.base+[entry(4, 99, q)]
            with self.subTest(edit=q):
                self.assertEqual(drive(last, records)[0], dict(answer=want))
                self.assertEqual(self.run_local(last, records), dict(type='answer', text=str(want)))

    def test_old_first_current(self):
        h = self.base+[
            entry(4, 44, '更正一下，第二项现在记为本次读数。'),
            entry(5, 77, '第 2 项更新为这个数。', status='cancelled'),
            entry(6, -7, '订正第 2 格，这次报更正后的数。'),
            entry(7, 31, '更新第 3 项。'),
            entry(8, 999, '仅作对照，第 2 项保持不变。'),
            entry(9, -22, '再加一个数字。')]
        for q, value in (
                ('第二格最初的值？', 20),
                ('请核对第 2 格更正前的数。', 44),
                ('表格第二格现在是多少？', -7),
                ('表格第 3 栏当前的值？', 31),
                ('只复述上次替换前的旧值。', 30),
                ('修改后的表倒序报给我。', [-22,31,-7,10]),
                ('Give the corrected row in reverse order.', [-22,31,-7,10]),
                ('从已报读数中依次摘取第 2、4、5 项，返回数组。', [20,44,-7])):
            with self.subTest(query=q):
                self.assertEqual(json.loads(self.run_local(q,h)['text']), value)

    def test_conditional_and_malformed(self):
        last = '核对表格第 2 项当前填的数字。'
        for q in ('更正这一格。','更新第二项和第三项。','把第 7 项改成最新读数。','第 2 项改为…',
                  '如果满足要求才更新第 2 项。', '仅作对照，但也把第 2 项改成新值。',
                  'Update slot 2 if the file is correct.', 'Do not replace slot 2.',
                  '第 2 项填成一个数。', '撤销上一次修改。', '第 2 项有误。'):
            h = self.base+[entry(4, -191, q)]
            with self.subTest(edit=q):
                event = self.run_local(last,h)
                self.assertEqual(event['type'],'ask')
                prefix = drive(last,h)[1]
                self.assertEqual(rh.policy_action(prefix), dict(ask=event['text'], fields=['goal']))
        for q in ('把第二项改成最新读数', '把现在表格第 2 格输出并保存', '当前表第 1 项和第 2 项各是多少？',
                  '核对第 2 项当前数值并染色。', 'Give the current value in slot 2 and open the file.',
                  '表格中第一项更正前后各是多少？'):
            with self.subTest(query=q):
                self.assertIsNone(rh.parse(q))

    def test_long_edit(self):
        h = self.base + [entry(4, 9, '重新核实。'*50+'请把第 2 项更新为本次读数。')]
        ctx = workspace(h)
        ctx['recent_turns'][-1]['query'] = h[-1]['query'][:179]+'…'
        q = '第二格当前是多少？'
        self.assertEqual(self.run_local(q,h,ctx),dict(type='answer',text='9'))
        ctx['recent_turns'][-1]['query']='不一致的开头…'
        self.assertEqual(self.run_local(q,h,ctx)['type'],'ask')
        self.assertEqual(self.run_local(q,[],ctx)['type'],'ask')

    def test_indexed_stream(self):
        rng = random.Random(267115)
        for _ in range(75):
            values = [rng.randrange(-40,40) for _ in range(14)]
            seen = [entry(i+1,v) for i,v in enumerate(values)]
            original = values.copy()
            prior = {}
            for i in range(8):
                slot = rng.randrange(1,15)
                val = rng.randint(-1300,1300)/8
                previous = values[slot-1]
                if i%4==2:
                    query = f'只作比较，第 {slot} 项保留原数。'
                else:
                    query = rng.choice([f'第 {slot} 格更新为这个值。',f'Replace entry {slot} with this number.',
                                        f'更正一下，第 {slot} 项改成刚取到的数。'])
                    prior[slot]=previous
                    values[slot-1]=val
                seen.append(entry(len(seen)+1,val,query))
            self.assertEqual(drive('请把更新后的整张表逆序写成数组。',seen)[0],{'answer':values[::-1]})
            pos = rng.choice(list(prior))
            for when,want in (('最初的值',original[pos-1]),('更新前的值',prior[pos]),('当前的值',values[pos-1])):
                self.assertEqual(drive(f'表格第{pos}项{when}是多少？',seen)[0],dict(answer=want))


if __name__ == '__main__':
    unittest.main()
