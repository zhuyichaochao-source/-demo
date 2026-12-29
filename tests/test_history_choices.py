"""Exercise read-only routing on independent, synthetic journal entries."""
import random
import unittest
from unittest.mock import Mock

import reading_history as rh
import workflow
from test_workflow import legacy_history
from test_reading_history import drive, entry, workspace


class HistoryChoiceTests(unittest.TestCase):
    def setUp(self):
        self.rows = [entry(i, v, f'第 {i} 格填入本轮读数。')
                     for i, v in enumerate([5, 11, 17, 23], 1)]
        self.rows.extend([
            entry(5, 71, '更新第 2 项。'),
            entry(6, 30, '第 4 项保持原值，只作比较。'),
            entry(7, -3, '更正第 4 项。'),
            entry(8, 991, '把第一项改为 991。', status='cancelled'),
        ])
        self.question = '表中有两处更新，我想知道其中一处更新前的数，还没选哪一处。'

    def run_local(self, query, rows=None, previous=None, model=None):
        if rows is None:
            rows = self.rows
        exchange = Mock(side_effect=AssertionError('A historical read must not run tools'))
        data = dict(query=query, context=workspace(rows), archive=rows, previous=previous)
        return workflow.run(data, exchange, legacy_history(model, bool(rows)))

    def test_missing_target_then_cell_reply(self):
        for model in (None, Mock(side_effect=AssertionError)):
            first = self.run_local(self.question, model=model)
            self.assertEqual(first['type'], 'ask')
            self.assertEqual(first['fields'], ['goal'])
            for fragment in ('第 2 格', '第 4 格'):
                self.assertIn(fragment, first['text'])
            self.assertNotIn('第 1 格', first['text'])
            previous = dict(query=self.question, asked=first['text'], fields=first['fields'])
            rows = self.rows + [entry(9, None, self.question, status='ask')]
            for answer, value in [('第二格', 11), ('就看第 4 格。', 23)]:
                result = self.run_local(answer, rows, previous, model)
                self.assertEqual(result, dict(type='answer', text=str(value)))
            self.assertEqual(self.run_local('第一格', rows, previous, model)['type'], 'ask')

    def test_one_change_and_explicit_last_change(self):
        self.assertEqual(drive('更新前的数字是多少？', self.rows[:5])[0], dict(answer=11))
        self.assertEqual(drive('上次更新前的数字是多少？', self.rows)[0], dict(answer=23))
        self.assertEqual(drive('表格第二格更新前的数。', self.rows)[0], dict(answer=11))
        self.assertEqual(drive('the superseded value', self.rows)[0]['fields'], ['goal'])
        self.assertEqual(drive('the last superseded value', self.rows)[0], dict(answer=23))

    def test_writeback_and_read_only_followup(self):
        rows = self.rows + [entry(9, None, self.question, status='ask'),
                            entry(10, 11, '第二格'),
                            entry(11, 0, '请把最新读数写回第 2 格。'),
                            entry(12, -1, '仅作对照，不写回第 2 格。')]
        for q, value in [('刚才改掉的那个数是多少？', 71),
                         ('表格第二格当前的值。', 0),
                         ('第二格最初的值。', 11),
                         ('第 2 项第一次修改前的值。', 11)]:
            self.assertEqual(drive(q, rows)[0], dict(answer=value))
        self.assertIsNone(rh.parse('把刚才改掉的那个数改成 12。'))

    def test_two_versions_in_one_cell(self):
        rows = self.rows + [entry(9, 42, '第 2 项改为 42。')]
        q = '改了两次的那格，我想要某次写回前的数，还没选哪次。'
        ask = self.run_local(q, rows)
        self.assertEqual(ask['type'], 'ask')
        self.assertIn('第 2 格', ask['text'])
        self.assertNotIn('第 4 格', ask['text'])
        prev = dict(query=q, fields=['goal'], asked=ask['text'])
        for follow, want in [('第一次', 11), ('第 2 次写回前', 71), ('最近那次', 71)]:
            self.assertEqual(self.run_local(follow, rows, prev)['text'], str(want))
        self.assertEqual(self.run_local('第三次', rows, prev)['type'], 'ask')
        for q, want in [('第二格第一次更新前的数。', 11),
                        ('第 2 格第 2 次修改前的值。', 71),
                        ('第 2 格修改前的数。', 71),
                        ('表格第 2 格当前的值。', 42)]:
            self.assertEqual(drive(q, rows)[0], dict(answer=want))

    def test_never_apply_unrelated_followup_or_compound_action(self):
        for old in (None, {}, dict(query='读取新的表格。', fields=['goal']),
                    dict(query=self.question, fields=['file'])):
            self.assertIsNone(rh.request_for('第 2 格', old))
        prev = dict(query=self.question, fields=['goal'])
        for q in ('2', '第一格和第四格', '第 2 格，然后保存文件', '更新第 2 格', '选第 0 格', '第 2 格改成 5'):
            self.assertIsNone(rh.request_for(q, prev))

    def test_explicit_values_never_trigger_an_archive_request(self):
        for q in ('按记录顺序看，已报 27、13、8，之后暂停，恢复后依次报 31、24。停顿那轮不计，第四个数是多少？',
                  '已报读数为 7、8、9，按给定顺序返回数组。',
                  '已报数字是 4、3、4，将数字倒序。',
                  'The reported values were 5, 4, 3. Give them in reverse order.'):
            for rows in ([], self.rows):
                model = Mock(return_value={'answer': 'delegated'})
                self.assertIsNone(rh.parse(q))
                self.assertEqual(self.run_local(q, rows, model=model)['text'], 'delegated')
                model.assert_called_once()
                self.assertFalse(any('archive_page' in m['content'] for m in model.call_args.args[0]))

    def test_output_constraint_does_not_select_history(self):
        for q in ('读当前附件按文件顺序第 4 个粒子的质量，只给数字。',
                  '读取我点亮的附件第 2 个值，只给数值。'):
            self.assertIsNone(rh.parse(q))
        self.assertEqual(drive('复述已报的第 4 个数，只给数字。', self.rows)[0], dict(answer=23))

    def test_mixed_reports_and_edits_with_repeated_values(self):
        rng = random.Random(327820)
        for _ in range(24):
            values = [rng.randint(-2, 2) for _ in range(7)]
            rows = [entry(i, x, f'第 {i} 项记为该读数。') for i, x in enumerate(values, 1)]
            edits = rng.sample(range(1, 8), 2)
            for k in edits:
                rows.append(entry(len(rows)+1, 999, f'第 {k} 格保留原值，只作比较。'))
                rows.append(entry(len(rows)+1, 777, f'更新第 {k} 格。', status='pending'))
                rows.append(entry(len(rows)+1, 12, f'更正第 {k} 项。'))
            reply, prefix = drive(self.question, rows)
            self.assertEqual(reply['fields'], ['goal'])
            self.assertEqual(rh.policy_action(prefix), reply)
            for k in edits:
                self.assertEqual(drive(f'第{k}项修改前的值？', rows)[0], dict(answer=values[k-1]))
            self.assertEqual(drive('复述已报的第 8 个数。', rows)[0], dict(answer=999))


if __name__ == '__main__':
    unittest.main()
