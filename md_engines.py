"""Fixed, non-scriptable argon simulations. All inputs are generated locally."""
import itertools
import json
import tempfile
import sys
from pathlib import Path

from openmm_argon import SIDE, MASS, EPSILON, SIGMA, COUNT, DT_PS, FIELDS

ENGINES = ('NAMD', 'GROMACS', 'OpenMM', 'CHARMM')
STEPS = (1000, 5000, 10000, 20000)


def options(engine, steps, temperature):
    if engine not in ENGINES:
        raise ValueError('请选择 NAMD、GROMACS、OpenMM 或 CHARMM。')
    if type(steps) is not int or steps not in STEPS:
        raise ValueError('步数可选 1000、5000、10000 或 20000。')
    if type(temperature) is not int or not 80 <= temperature <= 160:
        raise ValueError('目标温度应为 80 到 160 K 的整数。')
    return {'engine': engine, 'steps': steps, 'temperature': temperature}


def sites():
    basis = ((0, 0, 0), (.5, .5, 0), (0, .5, .5), (.5, 0, .5))
    return [tuple(round(((c + d + .25) / 5 - .5) * SIDE, 3) for c, d in zip(cell, v))
            for cell in itertools.product(range(5), repeat=3) for v in basis]


def write(folder, name, text):
    (folder / name).write_text(text.strip('\n') + '\n', encoding='ascii')


def topology(folder):
    pdb = ['CRYST1   28.500   28.500   28.500  90.00  90.00  90.00 P 1           1']
    psf = ['PSF', '', '       1 !NTITLE', ' REMARKS 500 atomic argon sites, no bonded terms',
           '', f'{COUNT:8d} !NATOM']
    for i, (x, y, z) in enumerate(sites(), 1):
        pdb.append(f'ATOM  {i:5d} AR   AR  A{i:4d}    {x:8.3f}{y:8.3f}{z:8.3f}  1.00  0.00      GAS AR')
        psf.append(f'{i:8d} GAS  {i:<4d} AR   AR   AR     0.000000       39.9480           0')
    pdb.append('END')
    for title in ('NBOND: bonds', 'NTHETA: angles', 'NPHI: dihedrals', 'NIMPHI: impropers',
                  'NDON: donors', 'NACC: acceptors', 'NNB'):
        psf.extend(['', '       0 !' + title, ''])
    psf.extend('       0' * min(8, COUNT - i) for i in range(0, COUNT, 8))
    psf.extend(['', '       1       0 !NGRP NST2', '       0       0       0'])
    write(folder, 'argon.pdb', '\n'.join(pdb))
    write(folder, 'argon.psf', '\n'.join(psf))
    write(folder, 'argon.prm', f'''
* Neutral one-site argon. LJ sigma=3.405 A, epsilon=0.2381 kcal/mol.
*
BONDS
ANGLES
DIHEDRALS
IMPROPER
NONBONDED nbxmod 5 atom cdiel shift vatom vdistance vswitch -
cutnb 13.0 ctofnb 11.5 ctonnb 10.0 eps 1.0 e14fac 1.0 wmin 1.5
AR       0.000000   -{EPSILON:.6f}    {SIGMA * 2**(1/6) / 2:.9f}
END''')


def prepare(folder, engine, steps, temperature):
    options(engine, steps, temperature)
    topology(folder)
    stride = steps // 100
    if engine == 'NAMD':
        write(folder, 'argon.namd', f'''
structure argon.psf
coordinates argon.pdb
paraTypeCharmm on
parameters argon.prm
temperature {temperature}
seed 271828
timestep 2.0
stepspercycle 10
nonbondedFreq 1
exclude none
cutoff 11.5
switching on
switchdist 10.0
pairlistdist 13.0
cellBasisVector1 28.5 0 0
cellBasisVector2 0 28.5 0
cellBasisVector3 0 0 28.5
cellOrigin 0 0 0
wrapAll on
langevin on
langevinTemp {temperature}
langevinDamping 1.0
outputName argon
outputEnergies {stride}
outputTiming {stride * 10}
DCDfile argon.dcd
DCDfreq {stride}
XSTfreq {stride}
restartfreq {steps}
run {steps}''')
    elif engine == 'OpenMM':
        write(folder, 'argon-openmm.json', json.dumps(dict(preset='argon500', steps=steps,
              temperature=temperature, timestep_fs=2), indent=2))
    elif engine == 'CHARMM':
        write(folder, 'argon.inp', f'''
* BioDesk argon, 500 nonbonded sites
*
read rtf card
* Argon
*
22 1
MASS 1 AR 39.948
DEFA FIRS NONE LAST NONE
AUTO ANGLES DIHEDRALS
RESI AR 0.00
GROUP
ATOM AR AR 0.00
END
read para card name argon.prm
read sequence AR 500
generate GAS first none last none
read coor pdb name argon.pdb resid
crystal define cubic 28.5 28.5 28.5 90.0 90.0 90.0
crystal build cutoff 14.0 noper 0
image byres select all end
energy atom cdiel vatom vswitch cutnb 13.0 cutim 13.0 ctofnb 11.5 ctonnb 10.0
scalar fbeta set 1.0 select all end
open write file unit 21 name argon.dcd
open write card unit 22 name final.res
dynamics leap langevin start nstep {steps} timestep 0.002 -
 firstt {temperature}.0 finalt {temperature}.0 tbath {temperature}.0 iseed 271829 314159 161803 141421 -
 iasvel 1 iscvel 0 ichecw 0 ihtfrq 0 ieqfrq 0 ntrfrq 0 -
 inbfrq 10 imgfrq 10 iuncrd 21 iunwri 22 nsavc {stride} nsavv 0 -
 nprint {stride} iprfrq {10 * stride}
stop''')
    elif engine == 'GROMACS':
        write(folder, 'argon.top', f'''
[ defaults ]
1 2 no
[ atomtypes ]
AR 18 {MASS} 0 A {SIGMA/10:.7f} {EPSILON*4.184:.9f}
[ moleculetype ]
AR 1
[ atoms ]
1 AR 1 AR AR 1 0 {MASS}
[ system ]
BioDesk argon
[ molecules ]
AR {COUNT}''')
        write(folder, 'argon.mdp', f'''
integrator = sd
dt = {DT_PS}
nsteps = {steps}
nstxout-compressed = {stride}
compressed-x-precision = 10000
nstenergy = {stride}
nstcalcenergy = {stride}
nstlog = {stride}
cutoff-scheme = Verlet
nstlist = 10
coulombtype = Cut-off
rcoulomb = 1.15
vdwtype = Cut-off
vdw-modifier = Potential-switch
rvdw-switch = 1.0
rvdw = 1.15
pbc = xyz
tc-grps = System
tau-t = 1.0
ref-t = {temperature}
ld-seed = 271828
gen-vel = yes
gen-temp = {temperature}
gen-seed = 271829
comm-mode = None''')


def run_engine(folder, engine, exe, steps, temperature, launch):
    """launch(argv, stage, *, stdin, output) is provided by the cancellable queue."""
    prepare(folder, engine, steps, temperature)
    if engine == 'NAMD':
        launch([exe, '+p2', 'argon.namd'], '积分计算')
    elif engine == 'CHARMM':
        launch([exe], '积分计算', stdin=(folder / 'argon.inp').read_text())
    elif engine == 'GROMACS':
        launch([exe, 'grompp', '-f', 'argon.mdp', '-c', 'argon.pdb', '-p', 'argon.top',
                '-o', 'argon.tpr'], '生成运行输入', output='grompp.log')
        launch([exe, 'mdrun', '-deffnm', 'argon', '-nt', '2', '-ntmpi', '1',
                '-nb', 'cpu', '-v'], '积分计算', output='mdrun.log')
        launch([exe, 'energy', '-f', 'argon.edr', '-s', 'argon.tpr', '-o', 'energy.xvg', '-dp'],
               '提取能量', stdin='Potential\nKinetic-En.\nTotal-Energy\nTemperature\n0\n', output='extract.log')
        launch([exe, 'trjconv', '-f', 'argon.xtc', '-s', 'argon.tpr', '-o', 'frames.g96'],
               '读取轨迹', stdin='0\n', output='convert.log')
    elif engine == 'OpenMM':
        launch([sys.executable, '-I', str(Path(__file__).resolve().with_name('openmm_argon.py'))], '积分计算')


INPUTS = {
    'NAMD': ('argon.namd', 'argon.pdb', 'argon.psf', 'argon.prm'),
    'GROMACS': ('argon.mdp', 'argon.pdb', 'argon.top'),
    'OpenMM': ('argon-openmm.json', 'argon.pdb'),
    'CHARMM': ('argon.inp', 'argon.prm', 'argon.pdb'),
}


def input_package(engine, steps, temperature):
    """The browser can compare external inputs to these known, generated templates."""
    params = options(engine, steps, temperature)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        prepare(folder, **params)
        return dict(format='BioDesk-input-1', preset='argon500', **params,
                    files={name: (folder/name).read_text() for name in INPUTS[engine]})
