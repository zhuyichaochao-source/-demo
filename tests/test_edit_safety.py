"""Unit tests for explicit table state, separate from the model benchmark."""
from unittest import TestCase
from test_reading_history import entry, drive
from reading_history import policy_action, parse

class EditSafety(TestCase):
    def test_reading_a_cell_never_changes_it(self):
        rows = [entry(1,10), entry(2,20), entry(3,30), entry(4,99,'第 2 项改成 99。')]
        reply = [('第 2 项更新前的值是多少？',20),
                 ('表格第二格现在的值是多少？',99),
                 ('复述已报的第 2 个数。',20),
                 ('请把修订后的表格倒序输出。',[30,99,10]),
                 ('第二格最初的值是多少？',20)]
        for query,v in reply:
            self.assertEqual(drive(query,rows)[0],dict(answer=v))
            rows.append(entry(len(rows)+1,v,query))
            self.assertEqual(drive('表格第二项当前是多少？',rows)[0],{'answer':99})
            self.assertEqual(drive('第二格修改前的值是多少？',rows)[0],{'answer':20})
            self.assertEqual(drive('修订后整张表格倒序给我。',rows)[0],{'answer':[30,99,10]})
        rows.append(entry(len(rows)+1,37,'更新第 2 格为这个数。'))
        self.assertEqual(drive('第二格修改前的值是多少？',rows)[0],{'answer':99})
        self.assertEqual(drive('表格第二项当前是多少？',rows)[0],{'answer':37})
        self.assertEqual(drive('第二格最初的值是多少？',rows)[0],{'answer':20})

    def test_one_selection_list(self):
        rows = [entry(i,x) for i,x in enumerate((2.125,4,1,8),1)]
        for text in ('从已报数字取第2项、第4项和第2项，给我数组。',
                     '已报的所有读数按 2 4 2 的顺序给数组。',
                     'Take positions 2, 4 and 2 from my previous readings as a list.'):
            self.assertEqual(drive(text,rows)[0],dict(answer=[4,8,4]),text)
        for text in ('已报数按 2、4、2 的顺序给数组，我只取 3 个。',
                     '把 4 次报数按 2、4、2 的顺序给数组。',
                     '读取第 2 帧，按报数先后取第 4 项，返回数组。',
                     'From my 4 previous readings, return positions 2, 4, 2 as a list.',
                     'List positions 2, 4, 2 of previous readings as an array for step 3.'):
            self.assertIsNone(parse(text), text)

    def test_conflicting_edit_does_not_invent_a_value(self):
        rows = [entry(1, 10), entry(2, 20), entry(3, 30)]
        self.assertIsNone(drive('请核实表格第2项最初的值。', rows)[0])
        q = '表格第二格当前的值是多少？'
        self.assertEqual(drive(q,rows+[entry(4,47.5,'Update cell 2 to 47.5.')])[0],{'answer':47.5})
        self.assertIsNone(drive(q,rows+[entry(4,17,'Update cell 2 to 47.5.')])[0])
        for edit in ('第二格改成 -9.25。', '第二格用-9.25代替。',
                     'Update slot 2 to -9.25.', 'Cell 2 should now read -9.25.'):
            with self.subTest(edit=edit):
                self.assertEqual(drive(q,rows+[entry(4,-9.25,edit)])[0],{'answer':-9.25})
                a, messages = drive(q,rows+[entry(4,99,edit)])
                self.assertIsNone(a)
                self.assertIn('ask',policy_action(messages))
        for text in ('更新第 2 项和3项。', '订正第二格至第三格。',
                     'Update slot 2 and 3.', '替换第 2、3 项。'):
            with self.subTest(text=text):
                self.assertIsNone(drive(q, rows+[entry(4,99,text)])[0])
        self.assertIsNone(policy_action([{'role':'user','content':'not JSON'}]))

    def test_unbound_cell_is_not_an_ordinal(self):
        rows=[entry(1,10),entry(2,20),entry(3,30)]
        q='表格第二项当前是多少？'
        # No verified binding from order of reporting to current table order.
        self.assertIsNone(drive(q, rows)[0])
        self.assertIn('ask',policy_action(drive(q, rows)[1]))
        self.assertEqual(drive('复述已报的第 2 个数。',rows)[0],{'answer':20})
        explicit=[entry(i,v,f'第 {i} 项请查这个读数。') for i,v in enumerate([10,20,30],1)]
        self.assertEqual(drive(q,explicit)[0],{'answer':20})
        for extra in ('更改原值。', '这一格需要订正。', '原第二项作废。', '表格第 2 项有误。'):
            action,history=drive(q,explicit+[entry(4,99,extra)])
            self.assertIsNone(action)
            self.assertIn('ask',policy_action(history))

    def test_reported_order_and_numbering(self):
        rows=[entry(i,x) for i,x in enumerate([1,6,8,6,0],1)]
        for question,answer in (
          ('请把报过的数字按由大至小排列，保留重复。',[8,6,6,1,0]),
          ('已报的全部数字放进数组，最小数排在最前。',[0,1,6,6,8]),
          ('请从收到的数字里依次摘取第 2、3、2 项给数组。',[6,8,6]),
          ('已报读数第一项算 1，按 4、1 的顺序给数组。',[6,1]),
          ('Take the previous answers in reply order, starting at 1. Give items 3, 3 and 1 as a list.',[8,8,1]),
          ('Give the previous readings in ascending order.',[0,1,6,6,8])):
            self.assertEqual(drive(question,rows)[0],dict(answer=answer),question)
        for q in ('已报读数从零开始编号，按 2、3 的顺序给数组。','把已报读数倒序再按升序排列。',
                  '把已报数字保留两位小数后升序排列。',
                  'Add all the previous answers in ascending order.','Update slot 3 using the current result.'):
            self.assertIsNone(parse(q),q)

    def test_named_current_and_prior(self):
        rows=[entry(1,2),entry(2,7),entry(3,-4,'更新第二项，记为新数。'),
              entry(4,10,'仅供对照，第2项数值保持原样。')]
        self.assertEqual(drive('第二项更新前的读数是多少？',rows)[0],{'answer':7})
        self.assertEqual(drive('第二项当前的值呢？',rows)[0],{'answer':-4})
        self.assertEqual(drive('核实表格第 2 项最初的值。',rows)[0],{'answer':7})

    def test_missing_page_or_excess_pages_asks(self):
        import workflow
        from test_workflow import legacy_history
        from test_reading_history import workspace
        def never(*args, **kwargs):
            self.fail('Journal example requested a new tool')
        request = '请把已报读数从新到旧列成数组。'
        rows = [entry(i, 3*i, receipts=[dict(ok=True, text='文'*4100)]) for i in range(1, 28)]
        for log in (rows, rows[1:]):
            result = workflow.run(dict(query=request, context=workspace(rows), archive=log),never,legacy_history())
            self.assertEqual(result['type'],'ask')
