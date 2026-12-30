"""Local tests for the CXS1 boundary. No installed ChimeraX or network needed."""
from collections import OrderedDict
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import cx_surface as cx


TAGS = ('group_PDB id type_symbol label_atom_id label_alt_id label_comp_id '
        'label_asym_id label_entity_id label_seq_id pdbx_PDB_ins_code Cartn_x '
        'Cartn_y Cartn_z occupancy B_iso_or_equiv auth_seq_id auth_comp_id '
        'auth_asym_id auth_atom_id pdbx_PDB_model_num').split()
HEAD = "data_BioDesk\n_entry.id 'BioDesk'\n#\nloop_\n" + ''.join('_atom_site.'+t+'\n' for t in TAGS)
FIRST = "ATOM 1 'N' 'N' . 'THR' 'A' 1 '1' ? 17.047 14.099 3.625 1 13.79 '1' 'THR' 'A' 'N' 1"
SECOND = "ATOM 2 'C' 'CA' . 'THR' 'A' 1 '1' ? 16.967 12.784 4.338 1 10.8 '1' 'THR' 'A' 'CA' 1"
CIF = HEAD + FIRST + '\n' + SECOND + '\n#\n'
JOB = dict(mode='plain', cif=CIF)


def mesh(esp=False):
    import numpy as np
    colors = [(255, 42, 42), (254, 254, 255), (5, 5, 255)] if esp else [(134,184,221)] * 3
    return dict(vertices=np.eye(3, dtype='<f4'), normals=np.eye(3, dtype='<f4'),
                triangles=np.array([[0,1,2]], dtype='<i4'), atom_ids=np.array([0,1,1], dtype='<i4'),
                colors=np.array(colors, dtype='u1'))


@unittest.skipUnless(importlib.util.find_spec('gemmi') and importlib.util.find_spec('numpy'), 'BioDesk data dependencies unavailable')
class TestSurface(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.base = Path(base.name)
        for p in (patch.dict(os.environ, BIODESK_CHIMERAX_WORK=base.name),
                  patch.object(cx, '_cache', OrderedDict()),
                  patch.object(cx.chimerax_bridge, 'find', return_value=str(cx.SCRIPT))):
            p.start()
            self.addCleanup(p.stop)

    def rejects(self, body, code):
        with self.assertRaises(cx.SurfaceError) as raised:
            cx.generate(body)
        self.assertEqual(str(raised.exception), code)

    def test_whitelist_and_limits_before_launch(self):
        with patch.object(cx, '_run') as launch:
            for body in (None, [], {}, dict(JOB, path='input.cif'), dict(JOB, script='x'),
                         dict(JOB, mode='other'), dict(JOB, cif=123), dict(JOB, mode=['plain'])):
                self.rejects(body, 'input')
            for bad in (CIF.replace('BioDesk','Other'), CIF.replace('_atom_site.id','_atom_site.foo'),
                        CIF.replace('ATOM 2','ATOM 3'), CIF.replace('ATOM 1','ATOM 0'),
                        CIF.replace('17.047','NaN'), CIF.replace('17.047','1e999'),
                        CIF.replace("'THR'", "'a/b'"), CIF.replace("'THR'", "'A;B'"),
                        CIF.replace("'N'", "'ZZ'"), CIF.replace("1 '1' ?", "9 '1' ?"),
                        CIF.replace('13.79','1#z'), CIF.replace('3.625 1','3.625 0'),
                        CIF.replace("'CA' 1\n", "'CA' 2\n"), CIF.replace('ATOM 2', 'ATOM  2'),
                        CIF.replace('4.338','4.338\x00'), CIF + 'data_second\n#\n',
                        CIF.replace('17.047', '17.047\n_cmd.run stop')):
                self.rejects(dict(JOB, cif=bad), 'input')
            for large in (CIF.replace('17.047','301'), CIF.replace('17.047','100001'),
                          CIF.replace('17.047 14.099 3.625','200 200 200')):
                self.rejects(dict(JOB, cif=large), 'limit')
            with patch.object(cx, 'MAX_ATOMS', 1):
                self.rejects(JOB, 'limit')
            with patch.object(cx, 'MAX_INPUT', 30):
                self.rejects(JOB, 'limit')
            other = SECOND.replace("'A' 1", "'B' 2").replace("'A' 'CA'", "'B' 'CA'")
            with patch.object(cx, 'MAX_CHAINS', 1):
                self.rejects(dict(JOB, cif=CIF.replace(SECOND,other)), 'limit')
            with patch.object(cx, 'MAX_CELLS', 50_000):
                self.rejects(dict(JOB, cif=CIF.replace(SECOND,other)), 'limit')
            launch.assert_not_called()

    def test_alternate_site_and_heteroatom(self):
        alt = FIRST.replace("'N' .", "\"O5'\" 'B'").replace(" ? ", " 'A' ")
        hetero = "HETATM 2 'O' 'O' . 'HOH' 'A_HOH' 2 . ? -1e-7 0 4.3 1 0 '-1' 'HOH' 'A' 'O' 1"
        self.assertEqual(cx._validate(HEAD + alt + '\n' + hetero + '\n#\n'), 2)

    def test_binary_cache_and_job_cleanup(self):
        import numpy as np
        def render(binary, folder):
            self.assertEqual(folder.parent, self.base.resolve())
            self.assertEqual((folder/'input.cif').read_bytes(), CIF.encode())
            self.assertEqual((folder/cx.SCRIPT.name).read_bytes(),cx.SCRIPT.read_bytes())
            mode = (folder/'mode.txt').read_text()
            np.savez(folder/'output.npz', **mesh(mode=='esp'))

        with patch.object(cx, '_run', side_effect=render) as launch:
            plain = cx.generate(JOB)
            self.assertIsInstance(plain, bytes)
            self.assertEqual(plain, struct.pack('<III', 0x31535843, 3, 1) +
                             b''.join(a.tobytes() for a in mesh().values()))
            self.assertIs(plain, cx.generate(JOB))
            esp = cx.generate(dict(JOB, mode='esp'))
            self.assertEqual(plain[:-9], esp[:-9])
            self.assertNotEqual(plain[-9:], esp[-9:])
            self.assertEqual(launch.call_count, 2)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_no_malformed_or_fake_mesh(self):
        import numpy as np
        invalid = [('vertices', np.full((3,3), np.nan, dtype='<f4'), 'output'),
                   ('triangles', np.array([[0,1,3]],dtype='<i4'), 'output'),
                   ('atom_ids', np.array([-1,0,1],dtype='<i4'), 'atom_map'),
                   ('normals', np.zeros((3,3),dtype='<f4'), 'output'),
                   ('normals', np.eye(3,dtype='<f8'), 'output'),
                   ('colors', np.full((3,3),255,dtype='u1'), 'esp'),
                   ('colors', mesh()['colors'], 'esp')]
        for key, array, code in invalid:
            def bad(binary, folder):
                arrays = mesh(True)
                arrays[key] = array
                np.savez(folder/'output.npz', **arrays)
            with self.subTest(key=key, code=code), patch.object(cx, '_run', side_effect=bad):
                self.rejects(dict(JOB, mode='esp'), code)
                self.assertFalse(cx._cache)
                self.assertEqual(list(self.base.iterdir()), [])

    def test_bounded_cache_busy_and_unavailable(self):
        with cx._slot:
            self.rejects(JOB, 'busy')
        with patch.object(cx.chimerax_bridge, 'find', return_value=None):
            self.rejects(JOB, 'unavailable')
        with patch.object(cx, '_compute', return_value=b'1234') as compute, patch.object(cx,'CACHE_BYTES',9):
            for value in ('1','2','3','1'):
                cx.generate(dict(JOB, cif=CIF.replace('17.047', value)))
            self.assertEqual(compute.call_count, 4)
            self.assertEqual(len(cx._cache),2)
        with patch.object(cx,'_compute',return_value=b'abc'), patch.object(cx,'CACHE_ITEMS',1):
            cx.generate(JOB)
            self.assertEqual(len(cx._cache),1)

    def test_timeout_reaps_only_new_process_and_cleans_folder(self):
        with patch.object(cx.subprocess, 'Popen') as start, patch.object(cx.os, 'killpg', create=True) as kill:
            proc = start.return_value.__enter__.return_value
            proc.pid = 76543
            proc.wait.side_effect = [subprocess.TimeoutExpired('worker',cx.TIMEOUT), 1]
            self.rejects(JOB, 'timeout')
            args = start.call_args.args[0]
            self.assertEqual(args[1:],['--nogui','--notools','--nostatus','--exit','--script',cx.SCRIPT.name])
            self.assertNotIn('BIODESK_CHIMERAX_WORK', start.call_args.kwargs['env'])
            if os.name=='posix':
                self.assertTrue(start.call_args.kwargs['start_new_session'])
                kill.assert_called_once_with(proc.pid, cx.signal.SIGKILL)
            else:
                proc.kill.assert_called_once()
            self.assertEqual(proc.wait.call_count,2)
            self.assertEqual(list(self.base.iterdir()), [])

    def test_native_error_is_whitelisted(self):
        for message,code in [('esp','esp'),('atom_map','atom_map'),('untrusted','output')]:
            with patch.object(cx.subprocess, 'Popen') as start:
                def wait(timeout):
                    (start.call_args.kwargs['cwd']/'error.txt').write_text(message)
                    return 0
                start.return_value.__enter__.return_value.wait.side_effect=wait
                self.rejects(JOB,code)
                self.assertEqual(list(self.base.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
