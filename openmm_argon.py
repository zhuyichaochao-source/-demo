"""BioDesk single-site argon example for OpenMM. Run from the input directory."""
import json
from pathlib import Path

SIDE, MASS, EPSILON, SIGMA, COUNT = 28.5, 39.948, 0.2381, 3.405, 500
DT_PS = .002
FIELDS = ('step', 'time_ps', 'temperature_K', 'potential_kcal_mol', 'kinetic_kcal_mol', 'total_kcal_mol')


def openmm_run(steps, temperature):
    """Runs only in an isolated child of the local job runner."""
    if steps not in (1000,5000,10000,20000) or type(temperature) is not int or not 80<=temperature<=160:
        raise ValueError("Invalid preset parameters")
    import csv
    import openmm as mm
    from openmm import app, unit
    pdb = app.PDBFile('argon.pdb')
    system = mm.System()
    side = SIDE * .1
    system.setDefaultPeriodicBoxVectors(mm.Vec3(side, 0, 0), mm.Vec3(0, side, 0), mm.Vec3(0, 0, side))
    lj = mm.NonbondedForce()
    lj.setNonbondedMethod(mm.NonbondedForce.CutoffPeriodic)
    lj.setCutoffDistance(1.15)
    lj.setUseSwitchingFunction(True)
    lj.setSwitchingDistance(1.0)
    lj.setUseDispersionCorrection(False)
    for _ in range(COUNT):
        system.addParticle(MASS)
        lj.addParticle(0.0, SIGMA / 10, EPSILON * 4.184)
    system.addForce(lj)
    integrator = mm.LangevinMiddleIntegrator(temperature, 1, DT_PS)
    integrator.setRandomNumberSeed(271828)
    platform = mm.Platform.getPlatformByName('CPU')
    sim = app.Simulation(pdb.topology, system, integrator, platform, {'Threads': '2'})
    sim.context.setPositions(pdb.positions)
    sim.context.setVelocitiesToTemperature(temperature, 271829)
    stride = steps // 100
    print('OpenMM', mm.__version__, platform.getName(), flush=True)
    with open('argon.dcd', 'wb') as dcd, open('openmm.csv', 'w', newline='') as csvfile:
        trajectory = app.DCDFile(dcd, pdb.topology, DT_PS * unit.picoseconds, firstStep=stride, interval=stride)
        report = csv.writer(csvfile)
        report.writerow(FIELDS)
        for step in range(0, steps + 1, stride):
            if step:
                sim.step(stride)
            state = sim.context.getState(getPositions=True, getEnergy=True, enforcePeriodicBox=True)
            if step:
                trajectory.writeModel(state.getPositions(), periodicBoxVectors=state.getPeriodicBoxVectors())
            ke = state.getKineticEnergy().value_in_unit(unit.kilocalories_per_mole)
            pe = state.getPotentialEnergy().value_in_unit(unit.kilocalories_per_mole)
            temp = (2 * state.getKineticEnergy() / (3 * COUNT * unit.MOLAR_GAS_CONSTANT_R)).value_in_unit(unit.kelvin)
            report.writerow([step, step * DT_PS, temp, pe, ke, pe + ke])
            csvfile.flush()
            print(f'Step {step}   T {temp:.3f} K   E {pe+ke:.4f} kcal/mol', flush=True)
    sim.saveState('final.xml')


if __name__ == '__main__':
    settings = json.loads(Path('argon-openmm.json').read_text())
    openmm_run(settings['steps'], settings['temperature'])
