"""Regression coverage for upload inspection, isolated execution and VMD handoff."""
import array
import base64
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

import md_engines
import md_inputs
import md_native
import md_results
import simulations
import vmd_simulation
try:
    from .md_examples import examples
except ImportError:
    from md_examples import examples


def items(files):
    return [dict(name=k,data=base64.b64encode(v).decode('ascii')) for k,v in files.items()]


class NativeFiles(unittest.TestCase):
    def setUp(self):
        cache=tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.root=Path(cache.name)
        self.q=simulations.LocalQueue(self.root/'home',lambda:dict.fromkeys(md_engines.ENGINES,'local'))

    def group(self,engine):
        return {p.name:p.read_bytes() for p in examples(self.root,engine).iterdir()}

    def inspect(self,engine,content,**settings):
        return self.q.custom(dict(op='inspect',engine=engine,files=items(content),settings=settings))

    def test_native_data_and_overrides_are_isolated(self):
        for e in ('NAMD','CHARMM','GROMACS'):
            with self.subTest(engine=e):
                files=self.group(e)
                p=self.inspect(e,files)
                self.assertEqual((p['atoms'],p['steps'],p['temperature'],p['timestepFs'],p['stride']),(256,400,35,1,4))
                p=self.inspect(e,files,temperature=100,steps=250,timestepFs=1.5)
                self.assertEqual((p['steps'],p['temperature'],p['timestepFs']),(250,100,1.5))
                self.assertFalse(any(k in p for k in ('files','pdb','options','topology')))
        self.assertEqual(self.q.request(dict(op='list')),{'jobs':[]})

    def test_input_validation_does_not_run_examples(self):
        files=self.group('NAMD')
        for path in ('../outside.prm','/absolute.prm','test.py','evil\\test.prm','start.sh','file\x00.xml','-arg.psf'):
            with self.assertRaises(ValueError):self.inspect('NAMD',{**files,path:b'file'})
        for value in (0,-1,1.5,True,'NaN',1000001):
            with self.assertRaises(ValueError):self.inspect('NAMD',files,steps=value)
        with self.assertRaises(ValueError):self.inspect('NAMD',files,command='exit')
        with self.assertRaises(ValueError):self.inspect('NAMD',files,temperature=0)
        files.pop('neon.prm')
        with self.assertRaisesRegex(ValueError,'neon.prm'):
            self.q.custom(dict(op='start',engine='NAMD',files=items(files)))
        self.assertEqual(self.q.request(dict(op='list')),{'jobs':[]})

    def test_both_namd_and_charmm_detect_structure_mismatch(self):
        for e in ('NAMD','CHARMM'):
            files=self.group(e)
            good=files['neon.pdb']
            files['neon.pdb']=good.replace(b'NE   NE',b'CC   NE',1)
            with self.assertRaisesRegex(ValueError,'名称'):self.inspect(e,files)
            files['neon.pdb']=b'\n'.join(good.splitlines()[:-2])
            with self.assertRaisesRegex(ValueError,'原子'):self.inspect(e,files)

    def test_never_runs_unsupported_command_files(self):
        for name,ext,commands in [('NAMD','namd',[b'exec script',b'source script',b'run 10',b'if {1} {exit}',b'set name [pwd]']),
                                  ('CHARMM','inp',[b'stream other.inp',b'system command',b'open read unit 1 name any'])]:
            files=self.group(name)
            for cmd in commands:
                data=files.copy()
                data['neon.'+ext]+=b'\n'+cmd+b'\n'
                with self.assertRaises(ValueError):self.inspect(name,data)
        group=self.group('NAMD')
        group['neon.namd']=group['neon.namd'].replace(b'outputName neon',b'outputName /outside/directory')
        plan,files=md_inputs.prepare('NAMD',items(group),{},self.q.lookup)
        sandbox=self.root/'job'
        sandbox.mkdir()
        calls=[]
        md_native.run(sandbox,plan,files,'mock',lambda args,*a,**kw:calls.append(args))
        self.assertEqual(calls,[['mock','+p2','run.namd']])
        self.assertNotIn('/outside',(sandbox/'run.namd').read_text())
        self.assertIn('DCDfile trajectory.dcd',(sandbox/'run.namd').read_text())

    def test_gromacs_uses_only_chosen_dependencies(self):
        files=self.group('GROMACS')
        good=files['neon.top']
        for target in (b'/etc/included.itp',b'../outside.itp',b'not-chosen.itp'):
            files['neon.top']=good.replace(b'neon.itp',target)
            with self.assertRaises(ValueError):self.inspect('GROMACS',files)
        files['neon.top']=good
        files['neon.itp']+=b'\n#include "neon.itp"\n'
        with self.assertRaisesRegex(ValueError,'循环'):self.inspect('GROMACS',files)
        files=self.group('GROMACS')
        files['neon.mdp']+=b'\ninclude = -I/tmp/data\n'
        with self.assertRaisesRegex(ValueError,'include'):self.inspect('GROMACS',files)

    def test_openmm_requires_system_not_state_or_executable(self):
        atoms=b'ATOM      1 NE   NE  A   1       1.000   2.000   3.000  1.00  0.00      GAS NE\nEND\n'
        sample=b'<System type="System"><Particles><Particle mass="20"/></Particles><Forces><Force type="NonbondedForce"/></Forces></System>'
        for xml in (b'<State/>',b'<ForceField/>',b'<!DOCTYPE System>'+sample,
                    sample.replace(b'NonbondedForce',b'CustomExternalForce'),sample.replace(b'<Particle mass="20"/>',b'')):
            with self.assertRaises(ValueError):self.inspect('OpenMM',{'s.xml':xml,'p.pdb':atoms})
        with self.assertRaises(ValueError):self.inspect('OpenMM',{'s.xml':sample,'p.pdb':atoms,'run.json':b'{"command":"anything"}'})

    def test_cancelled_data_are_released_and_not_published(self):
        hold,release=threading.Event(),threading.Event()
        def fake(job):
            hold.set()
            release.wait(5)
            self.q._check(job)
        with patch.object(self.q,'_run',side_effect=fake):
            req=dict(op='start',engine='NAMD',files=items(self.group('NAMD')))
            first=self.q.custom(req)
            self.assertTrue(hold.wait(2))
            second=self.q.custom(req)
            self.q.request(dict(op='cancel',id=second['id']))
            self.assertNotIn(second['id'],self.q.pending)
            self.q.request(dict(op='cancel',id=first['id']))
            worker=self.q.thread
            release.set()
            worker.join(3)
            self.assertFalse(self.q.pending)
            self.assertNotIn('data',json.dumps(self.q.request(dict(op='list'))))

    def test_vmd_chooser_only_uses_private_numbered_slots(self):
        folder=self.root/'md-input-1'
        folder.mkdir()
        files=self.group('NAMD')
        panel=vmd_simulation.Panel(dict(path=self.root),self.q)
        for i,raw in enumerate(files.values()):(folder/f'{i}.bin').write_bytes(raw)
        (self.root/'md-request.txt').write_text('1\ninspect\nNAMD\n'+'\n'.join(files))
        panel.poll()
        self.assertIn('ready\n0\nNAMD · 256',(self.root/'md-status.txt').read_text())
        with self.assertRaises(ValueError):panel.read_packet(['../secret.pdb'])
        self.assertFalse(self.q.jobs)

    def test_archive_only_dcd_and_truncated_record(self):
        out=io.BytesIO()
        data=array.array('f',range(18))
        md_results.write_dcd(out,data,2,2,5,.002)
        with zipfile.ZipFile(self.root/'results.zip','w') as archive:
            archive.writestr('argon.dcd',out.getvalue())
        copied=md_results.dcd_download(self.root,{'engine':'NAMD'})
        self.assertEqual(copied,out.getvalue())
        f=self.root/'copy.dcd'
        f.write_bytes(copied)
        self.assertEqual(list(md_results.dcd_records(f,5,2,2,.002)),[list(range(6,12)),list(range(12,18))])
        f.write_bytes(copied[:-2])
        with self.assertRaises(ValueError):list(md_results.dcd_records(f,5,2,2,.002))

    @unittest.skipUnless(os.environ.get('BIODESK_TEST_MD')=='1','requires local engines')
    def test_four_real_custom_runs_and_compiled_input(self):
        q=simulations.LocalQueue(self.root/'real-jobs')
        def check(e,files,steps,settings):
            request=dict(engine=e,files=items(files),settings=settings)
            info=q.custom(dict(op='inspect',**request))
            self.assertEqual(info['atoms'],256)
            job=q.custom(dict(op='start',**request))
            key=job['id']
            if q.thread:q.thread.join(120)
            state=q.request(dict(op='status',id=key))
            self.assertEqual(state['state'],'succeeded',state)
            data=q.request(dict(op='result',id=key))
            rows=data['rows']
            self.assertEqual(rows[-1][:2],[steps,steps*.001])
            self.assertEqual(state['completed'],steps)
            self.assertEqual(len(rows),1+steps//info['stride'])
            dcd=q.request(dict(op='dcd',id=key))
            self.assertEqual(struct.unpack_from('<4siii',dcd,4),(b'CORD',len(rows)-1,info['stride'],info['stride']))
            frames=list(md_results.dcd_records(q.path/key/'trajectory.dcd',info['stride'],256,len(rows)-1,.001))
            raw=base64.b64decode(data['xyz'])
            self.assertEqual(tuple(frames[-1]),struct.unpack('<768f',raw[-3072:]))
            first=md_inputs.coords_pdb(data['pdb'])[1]
            self.assertLess(max(abs(a-b) for a,b in zip(sum(first,[]),struct.unpack('<768f',raw[:3072]))),.00052)
            self.assertNotEqual(frames[0],frames[-1])
            with zipfile.ZipFile(io.BytesIO(q.request(dict(op='download',id=key)))) as z:
                self.assertEqual(z.read('trajectory.dcd'),dcd)
                self.assertEqual(z.read('structure.pdb').decode(),data['pdb'])
                self.assertIn('energy.csv',z.namelist())
                if e=='GROMACS':self.assertIn('simulation.xtc',z.namelist())
            return q.path/key
        for e in md_engines.ENGINES:
            files=self.group(e)
            out=check(e,files,200,dict(steps=200,temperature=36))
            if e=='GROMACS':
                tpr={'custom.tpr':(out/'run.tpr').read_bytes()}
                check(e,tpr,200,{})
                with self.assertRaisesRegex(ValueError,'TPR'):q.custom(dict(op='inspect',engine=e,files=items(tpr),settings={'steps':20}))
            if e in ('NAMD','CHARMM'):
                files.pop('neon.namd' if e=='NAMD' else 'neon.inp')
                check(e,files,97,dict(steps=97,temperature=35))
