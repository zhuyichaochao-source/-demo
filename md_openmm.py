"""Isolated OpenMM worker. All file names are fixed by the local queue."""
import csv
import json
from pathlib import Path


def run(settings):
    import openmm as mm
    from openmm import app, unit
    system=mm.XmlSerializer.deserialize(Path('system.xml').read_text(encoding='utf-8-sig'))
    if not isinstance(system,mm.System) or system.getNumParticles()!=settings['atoms']:
        raise ValueError('System 与结构原子数不一致。')
    # Preserve the exact input ordering, including repeated site names. DCDFile
    # needs only the particle count and box. No force field is inferred from PDB.
    positions=[]
    top=app.Topology()
    chain=top.addChain()
    res=top.addResidue('SYS',chain)
    for line in Path('structure.pdb').read_text().splitlines():
        if line.startswith(('ATOM  ','HETATM')):
            positions.append(mm.Vec3(*(float(line[i:i+8])*.1 for i in (30,38,46))))
            top.addAtom(line[12:16].strip(),None,res)
    if len(positions)!=system.getNumParticles():
        raise ValueError('坐标数量不匹配。')
    periodic=system.usesPeriodicBoundaryConditions()
    if periodic:
        top.setPeriodicBoxVectors(system.getDefaultPeriodicBoxVectors())
    mass=[system.getParticleMass(i).value_in_unit(unit.dalton)>0 for i in range(len(positions))]
    dof=3*sum(mass)
    for idx in range(system.getNumConstraints()):
        i,j,_=system.getConstraintParameters(idx)
        if mass[i] or mass[j]:dof-=1
    if any(isinstance(f,mm.CMMotionRemover) for f in system.getForces()):dof-=3
    if dof<=0:raise ValueError('体系没有可积分的自由度。')
    dt=settings['timestepFs']/1000
    stride=settings['stride']
    temp=settings['temperature']
    integrator=mm.LangevinMiddleIntegrator(temp,settings['friction'],dt)
    integrator.setRandomNumberSeed(271828)
    platform=mm.Platform.getPlatformByName('CPU')
    context=mm.Context(system,integrator,platform,{'Threads':'2'})
    context.setPositions(positions*unit.nanometers)
    context.computeVirtualSites()
    context.setVelocitiesToTemperature(temp,271829)
    print('OpenMM',mm.__version__,platform.getName(),len(positions),'particles',flush=True)
    with open('trajectory.dcd','wb') as dcd,open('openmm.csv','w',newline='') as csvfile:
        trajectory=app.DCDFile(dcd,top,dt*unit.picoseconds,firstStep=stride,interval=stride)
        report=csv.writer(csvfile)
        report.writerow(settings['columns'])
        for step in range(0,settings['steps']+1,stride):
            if step:integrator.step(stride)
            state=context.getState(getPositions=True,getEnergy=True)
            if step:
                trajectory.writeModel(state.getPositions(),periodicBoxVectors=state.getPeriodicBoxVectors() if periodic else None)
            ke=state.getKineticEnergy().value_in_unit(unit.kilocalories_per_mole)
            pe=state.getPotentialEnergy().value_in_unit(unit.kilocalories_per_mole)
            current=(2*state.getKineticEnergy()/(dof*unit.MOLAR_GAS_CONSTANT_R)).value_in_unit(unit.kelvin)
            report.writerow([step,step*dt,current,pe,ke,pe+ke])
            csvfile.flush()
            print(f'Step {step}   T {current:.3f} K   E {pe+ke:.4f} kcal/mol',flush=True)
    final=context.getState(getPositions=True,getVelocities=True,getParameters=True,getIntegratorParameters=True)
    Path('final.xml').write_text(mm.XmlSerializer.serialize(final))


if __name__=='__main__':
    run(json.loads(Path('settings.json').read_text()))
