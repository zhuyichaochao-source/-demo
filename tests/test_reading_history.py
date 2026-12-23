"""Numeric history, with fresh values and phrases independent of training files."""
import json
import random
import unittest
from unittest.mock import Mock

import reading_history as history
import web_commands
import workflow


def entry(n, value, query='请报读数', status='answer', receipts=None):
    return dict(turn=n, status=status, query=query, answer=json.dumps(value),
                receipts=[] if receipts is None else receipts)


def workspace(records):
    recent = [dict(item, receipts=[{'ok': r['ok']} for r in item['receipts'][-3:]], query=item['query'][:180]) for item in records[-5:]]
    return dict(web_api=2, files=[], frames=0, selected=0, step_ps=None, native=[],
                archived_turns=[item['turn'] for item in records], recent_turns=recent)


def drive(query, records):
    start = dict(request=query, workspace=workspace(records))
    messages = [dict(role='user', content=json.dumps(start, ensure_ascii=False))]
    page = web_commands.page_reader(records)
    for _ in range(34):
        action = history.next_action(messages)
        if not action or 'recall_turn' not in action:
            return action, messages
        response = dict(archive_page=page(action['recall_turn'], action['offset']))
        messages.extend([dict(role='assistant', content=json.dumps(action)),
                         dict(role='user', content=json.dumps(response, ensure_ascii=False))])
    raise AssertionError('recall loop')


class HistoryTests(unittest.TestCase):
    def check(self, q, records, expected):
        result, _ = drive(q, records)
        self.assertEqual(json.dumps(result), json.dumps({'answer': expected}), q)

    def test_long_tables(self):
        rng = random.Random(405092)
        for size in range(8, 13):
            for _ in range(10):
                nums = [rng.randint(-80, 100) / 4 for _ in range(size)]
                nums[1] = 0
                nums[4] = nums[0]
                indices = [size, 2, rng.randrange(1, size), 2, 1]
                records = [entry(1, 991, status='pending'), entry(2, 992, status='cancelled')]
                for value in nums:
                    if len(records) > 2 and rng.random() < 0.16:
                        records.append(entry(len(records)+1, 993, status='ask'))
                    records.append(entry(len(records)+1, value))
                values = [nums[i-1] for i in indices]
                order = '、'.join(map(str, indices))
                self.check(f'从已报读数中依次摘取第 {order} 项，保留重复项，返回数组。', records, values)
                self.check(f'From the previous readings, return positions {indices} as an array.', records, values)
                self.check('把之前的读数按从新到旧的顺序列成数组。', records, nums[::-1])
                self.check('Sort the recorded readings in ascending order.', records, sorted(nums))
                self.check('已报读数从大到小排序。', records, sorted(nums, reverse=True))
                self.check(f'复述已报的第 {size} 个数。', records, nums[-1])
                self.check('Repeat the value reported in turn 3.', records, nums[0])
                slot = rng.randint(1, size)
                update = entry(len(records)+1, -777.25, f'用新读数替换第 {slot} 项，其余保持原位。')
                compare = entry(len(records)+2, -888, f'仅作对照，第 {slot} 项保持不变。')
                revised = nums.copy()
                revised[slot-1] = -777.25
                self.check('将更新后的表格从末尾往前列成数组。', records+[update, compare], revised[::-1])
                self.check(f'根据历史，表格第 {slot} 项当前是多少？', records+[update, compare], -777.25)
                self.check('只复述上次替换前的旧值。', records+[update], nums[slot-1])

    def test_original_receipts_paginate(self):
        receipts = [dict(ok=True, result=x, text='字'*920) for x in (42, 2, 3.0, -1.25)]
        records = [entry(1, -1.25, receipts=receipts), entry(2, 4)]
        query = '按第一轮的工具回执顺序，取第 3、1、2 项组成数组。'
        self.check(query, records, [3.0, 42, 2])
        res, messages = drive(query, records)
        self.assertGreater(len(messages), 3)
        page = json.loads(messages[-1]['content'])['archive_page']
        self.assertEqual(page['turn'], 1)
        for key, value in [('turn', True), ('turn', 2), ('next_offset', 1), ('text', '')]:
            bad = dict(page, **{key: value})
            changed = messages[:-1]+[dict(role='user', content=json.dumps(dict(archive_page=bad)))]
            self.assertIsNone(history.next_action(changed))
        receipts[0]['ok'] = False
        self.assertIsNone(drive(query, records)[0])

    def test_no_silent_reindex_or_new_operation(self):
        records = [entry(n, n) for n in range(1, 10)]
        for q in ('读出第 2 帧的数据', '打开文件再把之前的读数倒序给我',
                  '把已报读数倒序列成数组。\n再给 A 链染成红色。', '把已报读数倒序，同时保存文件',
                  '把第 3 项改成最新读数', '别倒序，把之前的读数相加。', '已报读数的平均数是多少？',
                  '第 3 次报数后再测一次。', '把旧读数倒序并计算差值', 'Reverse the reported numbers and run a new measurement.',
                  'List the previous readings in reverse order and export them.',
                  '从已报读数取第 1 到 3 项', '从已报读数取第 0 项', '从已报读数取第 10 项',
                  '从已报读数取第 3 项，单位换成 nm。', 'Give me the last 3 readings in reverse order.',
                  '把已报读数倒序，再打开 PyMOL。', '只重复已报的第2个数并加一。',
                  '已报读数升序再逆序。', '不要按升序或降序排列已报读数。', '之前的读数去重后倒序。',
                  '读取第2轮和第3轮的工具回执，把第1个排成数组。',
                  'Return positions 1,2 of previous readings and send them.',
                  'Reverse all the reported numbers and delete them.',
                  '把已报读数倒序。\n只数已报出的值，上传文件，不附单位或说明。'):
            self.assertIsNone(drive(q, records)[0], q)
        q = '把之前的读数倒序列成数组。'
        for item in (True, [], '2.0', None, float('nan'), float('inf')):
            self.assertIsNone(drive(q, records[:-1]+[entry(9, item)])[0])
        self.assertIsNone(drive(q, records[1:])[0])
        self.assertIsNone(drive(q, records[:3]+records[4:])[0])
        self.assertIsNone(drive(q, records+[entry(10, 3, status='unknown')])[0])
        self.assertIsNone(drive(q, records[:-1]+[entry(9, 4, receipts=[{'ok':False}])])[0])

    def test_fallback_is_one_report_not_two(self):
        readings = [entry(1, 8), entry(2, 9, receipts=[{'ok':False}, {'ok':True, 'result':9}])]
        self.check('把已报的读数倒序列成数组。', readings, [9, 8])
        readings[-1]['receipts'].reverse()
        self.assertIsNone(drive('把已报的读数倒序列成数组。', readings)[0])

    def test_integration(self):
        records = [entry(n, n/2) for n in range(1, 13)]
        exchange = Mock(side_effect=AssertionError)
        model = Mock(side_effect=AssertionError)
        req = dict(query='把之前的读数按从新到旧的顺序列成数组。', context=workspace(records), archive=records)
        for policy in (model, None):
            answer = workflow.run(req, exchange, policy)
            self.assertEqual(answer['type'], 'answer')
            self.assertEqual(json.loads(answer['text']), [n/2 for n in range(12,0,-1)])
        for policy in (model, None):
            missing = workflow.run(dict(req, archive=[]), exchange, policy)
            self.assertEqual(missing['type'], 'ask')
        model.assert_not_called()
        exchange.assert_not_called()
        fresh = Mock(return_value={'answer': 'ok'})
        workflow.run(dict(req, query='请读取最新温度。'), exchange, fresh)
        fresh.assert_called_once()


if __name__ == '__main__':
    unittest.main()
