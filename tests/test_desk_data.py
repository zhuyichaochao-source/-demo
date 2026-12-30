"""Integration checks with real Gemmi, DuckDB and MDAnalysis on tiny local fixtures."""
import base64
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import desk_data as data


CIF = """data_local
loop_
_atom_site.id
_atom_site.type_symbol
_atom_site.label_atom_id
_atom_site.auth_atom_id
_atom_site.label_asym_id
_atom_site.auth_asym_id
_atom_site.label_seq_id
_atom_site.auth_seq_id
_atom_site.label_comp_id
_atom_site.pdbx_PDB_ins_code
_atom_site.label_alt_id
_atom_site.Cartn_x
_atom_site.Cartn_y
_atom_site.Cartn_z
_atom_site.pdbx_PDB_model_num
81 C CA CA AX CHAIN_LONG 7 -2 GLY A A 0.123456 0 0 1
82 C CA CA AX CHAIN_LONG 7 -2 GLY A B 1 2 3 1
83 C CA CA AX CHAIN_LONG 7 -2 GLY A A 4 5 6 2
"""


class TestData(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('gemmi'), 'Gemmi unavailable')
    def test_site_identity(self):
        query = {'op':'structure', 'text':CIF}
        result = data.structure(query)
        self.assertEqual(result['models'], {'1':2, '2':1})
        a, b = [dict(zip(result['columns'], row)) for row in result['records']]
        self.assertEqual([a['authChain'], a['labelChain'], a['authSeq'], a['ins'], a['id']],
                         ['CHAIN_LONG', 'AX', '-2', 'A', '81'])
        self.assertAlmostEqual(a['x'], .123456)
        self.assertEqual([a['alt'], b['alt']], ['A','B'])
        self.assertEqual(data.structure(dict(query, model='2'))['records'][0][:2], ['83',3])
        self.assertIn('error', data.request(dict(query, text=CIF.replace('82 C','81 C'))))
        points = [[a['id'],7.125,0,0], [b['id'],1,2,3]]
        edited = data.structure(dict(query, op='export', points=points))
        new = data.structure(dict(query, text=edited['text']))
        self.assertEqual(new['records'][0][-3:], [7.125,0,0])
        self.assertEqual(new['records'][0][:-3], result['records'][0][:-3])
        second = data.structure(dict(query, text=edited['text'], model='2'))
        self.assertEqual(second['records'][0][-3:], [4,5,6])
        self.assertIn('error', data.request(dict(query, op='export', points=points[::-1])))

    @unittest.skipUnless(importlib.util.find_spec('duckdb'), 'DuckDB unavailable')
    def test_cross_file_units_ties_and_missing(self):
        left = dict(file='exp.csv', column='T', unit='K', key='Time (ns)', keyUnit='ns',
                    keys=[1.1, 2.2, 3.3], values=[300,321,321], lines=[3,7,8])
        right = dict(file='data.xvg', column='Density', unit='g/ml', key='time_ps', keyUnit='ps',
                     keys=[2200,1100], values=[1.08,1.23], lines=[5,9])
        query = dict(op='join', left=left, right=right, mode='max')
        r = data.join(query)
        self.assertEqual([r['count'], r['matched']], [2,1])
        self.assertEqual(r['rows'], [(2200,321,1.08,7,5),(3300,321,None,8,None)])
        self.assertEqual(data.join(dict(query, mode='min'))['rows'], [(1100,300,1.23,3,9)])
        for invalid in (dict(right, keys=[1,1]), dict(right, keyUnit='K'), dict(right, key='step')):
            self.assertIn('error', data.request(dict(query, right=invalid)))
        self.assertIn('error', data.request(dict(query, mode='DROP TABLE l')))

    @unittest.skipUnless(importlib.util.find_spec('duckdb'), 'DuckDB unavailable')
    def test_join_pages_rank_globally_and_preserve_missing_values(self):
        left=dict(file='l.csv',column='x',key='step',keys=list(range(9)),
                  values=[0,1,1,1,1,1,1,0,1],lines=list(range(2,11)))
        right=dict(file='r.csv',column='y',key='step',keys=[2,5],values=[3,4],lines=[10,11])
        query=dict(op='join',left=left,right=right,mode='max',limit=6)
        first=data.request(query)
        page=data.request(dict(query,offset=6))
        self.assertEqual((first['count'],first['matched'],len(first['rows'])),(7,2,6))
        self.assertEqual(page['rows'],[(8,1,None,10,None)])
        self.assertEqual(first['rows']+page['rows'],data.join(dict(query,limit=7))['rows'])
        self.assertIn('error',data.request(dict(query,offset=7)))

    @unittest.skipUnless(importlib.util.find_spec('duckdb'), 'DuckDB unavailable')
    def test_join_export_keeps_full_selection_and_validates_keys(self):
        left=dict(file='a.csv', column='x', key='step', keys=list(range(245)),
                  values=[i % 2 for i in range(245)], lines=list(range(2,247)))
        right=dict(file='b.csv', column='y', key='step', keys=[1,2], values=[-1,4], lines=[3,4])
        query=dict(op='join_export', left=left, right=right, mode='all', limit=40, offset=40)
        result=data.request(query)
        self.assertEqual((result['offset'],result['count'],result['matched'],len(result['rows'])),(0,245,2,245))
        self.assertEqual(result['rows'][1],(1,1,-1,3,3))
        self.assertEqual(result['rows'][-1],(244,0,None,246,None))
        peaks=data.request(dict(query,mode='max'))
        self.assertEqual(peaks['rows'],result['rows'][1::2])
        self.assertIn('error',data.request(dict(query,right=dict(right,keys=[1,1]))))
        self.assertIn('error',data.request(dict(query,mode='unknown')))

    @unittest.skipUnless(importlib.util.find_spec('MDAnalysis'), 'MDAnalysis unavailable')
    def test_upload_chunks_window_random_access_and_pbc(self):
        import MDAnalysis as mda
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {'BIODESK_DATA_HOME':root}):
            for fmt in ['dcd','xtc']:
                src = Path(root) / ('test.' + fmt)
                u = mda.Universe.empty(2, trajectory=True)
                with mda.Writer(str(src), n_atoms=2) as w:
                    for i in range(6):
                        u.atoms.positions = [[.2,0,0], [9.8-i,0,0]]
                        u.dimensions = [10,10,10,90,90,90]
                        u.trajectory.ts.time = float(i)
                        w.write(u)
                blob = src.read_bytes()
                token = data.trajectory(dict(op='begin', kind=fmt, size=len(blob)))['token']
                try:
                    self.assertIn('error', data.request(dict(op='append', token=token, offset=2, chunk='AA==')))
                    for i in range(0,len(blob),87):
                        data.trajectory(dict(op='append', token=token, offset=i,
                            chunk=base64.b64encode(blob[i:i+87]).decode('ascii')))
                    page = data.trajectory(dict(op='window', token=token, first=4, count=2))
                    self.assertEqual((page['first'], page['last'], page['total']), (4,5,6))
                    self.assertEqual(len(base64.b64decode(page['xyz'])), 2*2*3*4)
                    self.assertEqual(len(page['boxes']), 2)
                    page = data.trajectory(dict(op='window', token=token, first=6, count=2))
                    self.assertEqual(len(page['rows']), 1)
                    q = dict(op='distance', token=token, a=1, b=2, frame=1)
                    self.assertAlmostEqual(data.trajectory(dict(q,boundary='pbc'))['distance'], .4, places=4)
                    self.assertAlmostEqual(data.trajectory(dict(q,boundary='direct'))['distance'], 9.6, places=4)
                finally:
                    data.trajectory(dict(op='close',token=token))
                self.assertIn('error', data.request(dict(op='window', token=token)))

