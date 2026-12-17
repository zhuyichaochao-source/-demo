"""Small, nonbiological input sets for exercising native file imports on all engines."""
import itertools
import json
from pathlib import Path


def examples(root,engine,steps=400):
    folder=Path(root)/engine
    folder.mkdir(exist_ok=True,parents=True)
    def write(ext,src):
        (folder/('neon.'+ext)).write_text(src.strip('\n')+'\n',encoding='utf-8')
    side=24.0
    mass=20.1797
    eps=.0702
    sigma=2.8
    temp=35
    basis=((0,0,0),(0,.5,.5),(.5,0,.5),(.5,.5,0))
    xyz=[tuple((v+w+.25)*side/4-side/2 for v,w in zip(cell,b))
         for cell in itertools.product(range(4),repeat=3) for b in basis]
    n=len(xyz)
    pdb=['CRYST1   24.000   24.000   24.000  90.00  90.00  90.00 P 1           1']
    psf=['PSF','','       1 !NTITLE',' REMARKS Example only, 256 neutral neon sites','',f'{n:8d} !NATOM']
    for i,(x,y,z) in enumerate(xyz,1):
        pdb.append(f'ATOM  {i:5d} NE   NE  A{i:4d}    {x:8.3f}{y:8.3f}{z:8.3f}  1.00  0.00      GAS NE')
        psf.append(f'{i:8d} GAS  {i:<4d} NE   NE   NE     0.000000       {mass:.4f}           0')
    pdb.append('END')
    write('pdb','\n'.join(pdb))
    if engine in ('NAMD','CHARMM'):
        for label in ('NBOND: bonds','NTHETA: angles','NPHI: dihedrals','NIMPHI: impropers',
                      'NDON: donors','NACC: acceptors','NNB'):
            psf.extend(['','       0 !'+label,''])
        psf.extend('       0'*min(8,n-i) for i in range(0,n,8))
        psf.extend(['','       1       0 !NGRP NST2','       0       0       0'])
        write('psf','\n'.join(psf))
        write('prm',f'''* Neutral neon teaching example
*
BONDS
ANGLES
DIHEDRALS
IMPROPER
NONBONDED nbxmod 5 atom cdiel shift vatom vdistance vswitch -
cutnb 10.5 ctofnb 9.0 ctonnb 8.0 eps 1.0 e14fac 1.0 wmin 1.5
NE       0.000000   -{eps:.6f}    {sigma*2**(1/6)/2:.9f}
END''')
    if engine=='NAMD':
        write('namd',f'''# Simple data-only NAMD job, no executable Tcl
set input neon
structure $input.psf
coordinates $input.pdb
paraTypeCharmm on
parameters $input.prm
temperature {temp}
seed 171727
timestep 1.0
stepspercycle 10
nonbondedFreq 1
exclude none
cutoff 9
switching on
switchdist 8
pairlistdist 10.5
cellBasisVector1 24 0 0
cellBasisVector2 0 24 0
cellBasisVector3 0 0 24
cellOrigin 0 0 0
wrapAll on
langevin on
langevinTemp {temp}
langevinDamping 1.0
outputName neon
outputEnergies 4
DCDfile neon.dcd
DCDfreq 4
run {steps}''')
    if engine=='CHARMM':
        write('inp',f'''* Neon teaching example
*
read para card name neon.prm
read psf card xplor name neon.psf
read coor pdb name neon.pdb
crystal define cubic 24.0 24.0 24.0 90.0 90.0 90.0
crystal build cutoff 11.5 noper 0
image byres select all end
energy atom cdiel vatom vswitch cutnb 10.5 cutim 10.5 ctofnb 9.0 ctonnb 8.0
scalar fbeta set 1.0 select all end
open write file unit 21 name neon.dcd
open write card unit 22 name final.res
dynamics leap langevin start nstep {steps} timestep 0.001 -
 firstt {temp}.0 finalt {temp}.0 tbath {temp}.0 -
 iasvel 1 iscvel 0 ichecw 0 ihtfrq 0 ieqfrq 0 ntrfrq 0 -
 inbfrq 10 imgfrq 10 iuncrd 21 iunwri 22 nsavc 4 nsavv 0 -
 nprint 4 iprfrq 40
stop''')
    if engine=='GROMACS':
        write('itp',f'''[ atomtypes ]
NE 10 {mass} 0 A {sigma/10:.7f} {eps*4.184:.9f}
[ moleculetype ]
NE 1
[ atoms ]
1 NE 1 NE NE 1 0 {mass}''')
        write('top',f'''[ defaults ]
1 2 no
#include "neon.itp"
[ system ]
Neon example
[ molecules ]
NE {n}''')
        write('mdp',f'''integrator = sd
dt = 0.001
nsteps = {steps}
nstxout-compressed = 4
compressed-x-precision = 10000
nstenergy = 4
nstcalcenergy = 4
nstlog = 4
cutoff-scheme = Verlet
nstlist = 10
coulombtype = Cut-off
rcoulomb = 0.90
vdwtype = Cut-off
vdw-modifier = Potential-switch
rvdw-switch = 0.80
rvdw = 0.90
pbc = xyz
tc-grps = System
tau-t = 1.0
ref-t = {temp}
ld-seed = 271828
gen-vel = yes
gen-temp = {temp}
gen-seed = 271829
comm-mode = None''')
    if engine=='OpenMM':
        import openmm as mm
        system=mm.System()
        system.setDefaultPeriodicBoxVectors(mm.Vec3(2.4,0,0),mm.Vec3(0,2.4,0),mm.Vec3(0,0,2.4))
        lj=mm.NonbondedForce()
        lj.setNonbondedMethod(mm.NonbondedForce.CutoffPeriodic)
        lj.setCutoffDistance(.9)
        lj.setUseSwitchingFunction(True)
        lj.setSwitchingDistance(.8)
        lj.setUseDispersionCorrection(False)
        for _ in xyz:
            system.addParticle(mass)
            lj.addParticle(0,sigma*.1,eps*4.184)
        system.addForce(lj)
        write('xml',mm.XmlSerializer.serialize(system))
        write('json',json.dumps(dict(steps=steps,temperature=temp,timestep_fs=1.0,friction=1.0),indent=2))
    return folder


if __name__=='__main__':
    import sys
    for engine in ('GROMACS','CHARMM','OpenMM','NAMD'):
        print(examples(sys.argv[1],engine))
