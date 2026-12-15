import sys,json,tempfile,pathlib
import pymol2
d=json.load(sys.stdin)
pdb='\n'.join(x[:80] for x in d['pdb'].splitlines() if x.startswith(('ATOM  ','HETATM','TER','HELIX ','SHEET ','CONECT')))+'\nEND\n'
with pymol2.PyMOL() as session,tempfile.TemporaryDirectory() as folder:
    c=session.cmd
    c.read_pdbstr(pdb,'scene')
    assert 0<c.count_atoms()<60000
    c.hide('everything')
    c.show(['cartoon','sticks','spheres','lines'][int(d['mode'])])
    if d['mode']==1:
        c.show('spheres');c.set('sphere_scale',0.23);c.set('stick_radius',0.15)
    if d['color']:
        c.set_color('accent',[int(d['color'][i:i+2],16)/255 for i in [1,3,5]])
        c.color('accent')
    elif not d['mode']:c.spectrum('count','rainbow')
    for j,group in enumerate(d.get('paint',[])[:256]):
        color=group['hex']
        rgb=[int(color[i:i+2],16)/255 for i in [1,3,5]]
        shade='custom_'+str(j)
        c.set_color(shade,rgb)
        ids=[str(int(x)) for x in group['serials']]
        for offset in range(0,len(ids),350):
            sel='scene and id '+'+'.join(ids[offset:offset+350])
            c.color(shade,sel)
            if d['mode'] in (0,3):
                c.show('spheres',sel)
                c.set('sphere_scale',0.29,sel)
    c.bg_color('black');c.orient();c.zoom(buffer=2)
    c.set('max_threads',4)
    dest=pathlib.Path(folder)/'preview.png'
    c.png(str(dest),width=1000,height=800,ray=1,quiet=1)
    sys.stdout.buffer.write(dest.read_bytes())
