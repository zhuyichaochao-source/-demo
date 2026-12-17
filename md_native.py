"""Materialize inspected input sets in the queue's private job directory."""
import json
import math
from pathlib import Path
import sys

from md_engines import FIELDS
from md_inputs import coords_pdb, psf_atoms, require, suffix, text


def run(folder,plan,files,exe,launch):
    def write(name,data):
        if isinstance(data,bytes):
            (folder/name).write_bytes(data)
        else:
            (folder/name).write_text(data.rstrip('\n')+'\n',encoding='utf-8')
    engine=plan['engine']
    if plan.get('pdb'):
        write('structure.pdb',plan['pdb'])
    dt=plan['timestepFs']
    stride=plan['stride']
    steps=plan['steps']
    temp=plan['temperature']
    for i,name in enumerate(plan.get('params',[])):
        write(f'params{i}.prm',files[name])
    if engine=='NAMD':
        write('structure.psf',files[plan['psf']])
        config=['structure structure.psf','coordinates structure.pdb','paraTypeCharmm on']
        config.extend(f'parameters params{i}.prm' for i in range(len(plan['params'])))
        config.extend([f'temperature {temp}',f'timestep {dt}'])
        config.extend(f'{k} {v}' for k,v in plan['options'].items())
        if plan['options']['langevin']=='on':config.append(f'langevinTemp {temp}')
        config.extend(['outputName result',f'outputEnergies {stride}',f'outputTiming {10*stride}',
                       'DCDfile trajectory.dcd',f'DCDfreq {stride}',f'run {steps}'])
        write('run.namd','\n'.join(config))
        launch([exe,'+p2','run.namd'],'积分计算',output='engine.log')
    elif engine=='CHARMM':
        # CHARMM shortens NSTEP to multiples of its maintenance/printing
        # periods. Use divisors of the requested length without losing the tail.
        interval=math.gcd(10,steps)
        report=math.gcd(10*stride,steps)
        write('topology.rtf',plan['inline'] or files[plan['rtf']])
        cfg=['* BioDesk local MD','*','read rtf card name topology.rtf']
        for i in range(len(plan['params'])):
            cfg.append('read para card '+('append ' if i else '')+f'name params{i}.prm')
        if plan['psf']:
            psf=text(files[plan['psf']])
            first,rest=psf.split('\n',1)
            symbolic=not psf_atoms(psf)[0][5].isdigit()
            if symbolic and 'XPLOR' not in first.upper().split():
                first=first.rstrip()+' XPLOR'
            write('structure.psf',first+'\n'+rest)
            cfg.append('read psf card '+('xplor ' if symbolic else '')+'name structure.psf')
        else:
            code,count=plan['sequence']
            cfg.extend([f'read sequence {code.upper()} {count}','generate GAS first none last none'])
        if suffix(plan['system'])=='crd':
            write('input.crd',files[plan['system']])
            cfg.append('read coor card name input.crd')
        else:
            cfg.append('read coor pdb name structure.pdb')
        cell=plan['cell']
        dist=plan['distance']
        if cell:
            habit='cubic' if len(set(cell))==1 else 'ortho'
            cfg.extend(['crystal define '+habit+' '+' '.join(str(x) for x in cell)+' 90.0 90.0 90.0',
                        f'crystal build cutoff {dist+1:.10g} noper 0','image byres select all end'])
        cfg.extend([f"energy atom cdiel vatom vswitch cutnb {dist:.10g} cutim {dist:.10g} ctofnb {plan['cutoff']:.10g} ctonnb {plan['switch']:.10g}",
                    f"scalar fbeta set {plan['damping']} select all end",
                    'open write file unit 21 name trajectory.dcd','open write card unit 22 name final.res',
                    f'dynamics leap langevin start nstep {steps} timestep {dt/1000:.12g} -',
                    f' firstt {temp} finalt {temp} tbath {temp} iseed 271829 314159 161803 141421 -',
                    ' iasvel 1 iscvel 0 ichecw 0 ihtfrq 0 ieqfrq 0 ntrfrq 0 -',
                    f' inbfrq {interval} imgfrq {interval if cell else 0} iuncrd 21 iunwri 22 nsavc {stride} nsavv 0 -',
                    f' nprint {stride} iprfrq {report}','stop'])
        script='\n'.join(cfg)+'\n'
        write('run.inp',script)
        launch([exe],'积分计算',stdin=script,output='engine.log')
    elif engine=='OpenMM':
        write('system.xml',files[plan['xml']])
        fields=('steps','temperature','timestepFs','friction','atoms','stride')
        write('settings.json',json.dumps({**{k:plan[k] for k in fields},'columns':FIELDS}))
        launch([sys.executable,'-I',str(Path(__file__).resolve().with_name('md_openmm.py'))],
               '积分计算',output='engine.log')
    elif engine=='GROMACS':
        if plan.get('tpr'):
            write('run.tpr',files[plan['tpr']])
        else:
            options=dict(plan['options'])
            if temp is not None:
                if 'gen-temp' in options and float(options['gen-temp'])==float(options['ref-t']):
                    options['gen-temp']=temp
                options['ref-t']=temp
            options.update(dt=f'{dt/1000:.12g}',nsteps=steps,nstxout=0,nstvout=0,nstfout=0,
                           nstenergy=stride,nstcalcenergy=stride,nstlog=stride)
            options['nstxout-compressed']=stride
            write('run.mdp','\n'.join(f'{k} = {v}' for k,v in options.items()))
            for name,data in plan['topology'].items():write(name,data)
            coord='structure.pdb'
            if not plan['pdb']:
                coord='input.gro'
                write(coord,files[plan['coord']])
            args=[exe,'grompp','-f','run.mdp','-p','system.top','-c',coord,'-r',coord,'-o','run.tpr']
            if plan['ndx']:
                write('groups.ndx',files[plan['ndx']])
                args.extend(['-n','groups.ndx'])
            launch(args,'检查拓扑与坐标',output='grompp.log')
        if not plan.get('pdb'):
            launch([exe,'editconf','-f','run.tpr','-o','initial.pdb'],'提取初始结构',output='structure.log')
            pdb,xyz=coords_pdb((folder/'initial.pdb').read_text())
            require(len(xyz)==plan['atoms'],'TPR 的原子数与初始坐标不匹配。')
            write('structure.pdb',pdb)
        launch([exe,'mdrun','-s','run.tpr','-deffnm','simulation','-nt','2','-ntmpi','1','-nb','cpu','-v'],
               '积分计算',output='mdrun.log')
        launch([exe,'energy','-f','simulation.edr','-s','run.tpr','-o','energy.xvg','-dp'],
               '提取能量',stdin='Potential\nKinetic-En.\nTotal-Energy\nTemperature\n0\n',output='extract.log')
        launch([exe,'trjconv','-f','simulation.'+plan['trajectory'],'-s','run.tpr','-o','frames.g96',
                '-skip',str(plan['skip'])],'读取轨迹',stdin='0\n',output='convert.log')
