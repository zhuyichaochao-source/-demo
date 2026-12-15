"""Read a bounded trajectory preview using the local VMD Python runtime."""
from vmd import molecule as m
import sys,json
kind=sys.argv[1]
assert kind in ('xtc','dcd')
i=m.load('pdb','input.pdb')
count=m.numatoms(i)
limit=min(120,100000//max(1,count))
m.read(i,kind,'traj.'+kind,first=0,last=limit-1,waitfor=-1)
assert m.numframes(i)>1
frames=[]
for j in range(1,m.numframes(i)):
    m.write(i,'pdb','frame.pdb',first=j,last=j,waitfor=-1)
    with open('frame.pdb') as f:
        frame=''.join(l for l in f if l.startswith(('ATOM  ','HETATM','TER')))
    assert frame.count('\n')>=count
    frames.append(frame)
with open('frames.json','w') as f:json.dump(frames,f)
