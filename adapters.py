"""Fixed read-only operations for BioDesk. No model-provided commands or paths."""
import os,sys,subprocess,tempfile,shutil,json,importlib.util
from pathlib import Path
root=Path(__file__).resolve().parent
work=Path(os.environ.get('BIODESK_TOOLS',root/'.tools')).resolve()
db=Path(os.environ.get('BIODESK_PDBAA',root/'db/pdbaa')).resolve()
names=['PyMOL','VMD','Open Babel','GROMACS','OpenMM','NAMD','CHARMM','BLAST+']
actions=['打开'+n for n in names]+['调用'+n for n in names]+['打开VMD桌面','播放轨迹','暂停轨迹','下一帧','上一帧','显示曲线','隐藏曲线','查看数据库','聚焦选区','隐藏选区','显示全部','清除选择','选区球棍','选区着色']
def binaries():
    search=os.pathsep.join([str(work/'bio/bin'),str(work/'charmm-install/bin'),str(work/'namd'),str(work/'gmx/bin'),str(work/'blast/bin'),str(work/'ncbi-blast-2.17.0+/bin'),'/opt/homebrew/bin','/usr/local/bin',os.getenv('PATH','')])
    def find(n):
        if os.name=='nt':
            for folder in search.split(os.pathsep):
                path=Path(folder)/(n+'.exe')
                if path.is_absolute() and path.is_file():return str(path)
            return None
        return shutil.which(n,path=search)
    return {'VMD':str(work/'vmd/bin/python') if (work/'vmd/conda-meta').exists() and list((work/'vmd/conda-meta').glob('vmd-python-*.json')) else (os.getenv('BIODESK_VMD') or find('vmd') or (find_windows_vmd() if os.name=='nt' else None)),
            'PyMOL':bool(importlib.util.find_spec('pymol2')),'Open Babel':find('obabel'),'GROMACS':find('gmx') or find('gmx_mpi'),'OpenMM':bool(importlib.util.find_spec('openmm')),
            'NAMD':find('namd3') or find('namd2'),'CHARMM':find('charmm'),'BLAST+':find('blastdbcmd')}
def find_windows_vmd():
    for folder in [os.getenv('ProgramFiles'),os.getenv('ProgramFiles(x86)')]:
        if folder:
            for name in ('University of Illinois/VMD/vmd.exe','VMD/vmd.exe'):
                exe=Path(folder)/name
                if exe.is_file():return str(exe)
    return shutil.which('vmd.exe')
def invoke(d):
    n=d.get('tool')
    bins=binaries()
    if n=='status':return {'tools':{k:bool(v) for k,v in bins.items()},'db':db.with_suffix('.pin').exists()}
    exe=bins[n]
    if not exe:return {'error':n+' 尚未安装。可使用本地文件视图。'}
    pdb='\n'.join(l[:80] for l in d.get('pdb','').splitlines() if l.startswith(('ATOM  ','HETATM','TER','CONECT')))+'\nEND\n'
    with tempfile.TemporaryDirectory() as folder:
        def run(args,stdin='',check=True):
            p=subprocess.run(args,cwd=folder,input=stdin,capture_output=True,text=True,timeout=100,check=check,errors='replace')
            return (p.stdout or p.stderr).strip()
        Path(folder,'input.pdb').write_text(pdb)
        if n=='VMD' and d.get('desktop') is True:
            import threading
            native=Path(os.getenv('BIODESK_VMD',shutil.which('vmd') or '/Applications/VMD 1.9.4a57-arm64-Rev12.app/Contents/Resources/VMD.app/Contents/MacOS/VMD'))
            if os.name=='nt' and find_windows_vmd():native=Path(find_windows_vmd())
            if not native.exists(): return {'error':'找不到 VMD 桌面应用。'}
            def launch():
                with tempfile.TemporaryDirectory() as wd:
                    Path(wd,'scene.pdb').write_text(pdb)
                    subprocess.run([str(native),'scene.pdb'],cwd=wd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            threading.Thread(target=launch,daemon=True).start()
            return {'text':'已请求在 VMD 桌面打开当前 PDB。'}
        if n=='VMD' and d.get('kind') in ('dcd','xtc'):
            import base64
            kind=d['kind']
            Path(folder,'traj.'+kind).write_bytes(base64.b64decode(d['bytes'],validate=True))
            if exe.endswith('/python'):
                run([exe,str(root/'frames.py'),kind])
            else:
                script='mol new input.pdb type pdb waitfor all\nmol addfile traj.'+kind+' type '+kind+' first 0 last 119 waitfor all\nset last [expr {min([molinfo top get numframes]-1,100000/[molinfo top get numatoms])}]\nfor {set i 1} {$i <= $last} {incr i} {animate write pdb frame$i.pdb beg $i end $i waitfor all}\nquit\n'
                Path(folder,'read.tcl').write_text(script)
                run([exe,'-dispdev','text','-e','read.tcl'])
                frames=[Path(folder,f'frame{i}.pdb').read_text() for i in range(1,121) if Path(folder,f'frame{i}.pdb').exists()]
                return {'frames':frames}
            return {'frames':json.loads(Path(folder,'frames.json').read_text())}
        if n=='BLAST+':
            if not db.with_suffix('.pin').exists():return {'error':'未找到 pdbaa 数据库。'}
            out=run([exe,'-db',str(db),'-info']).split('Volumes:')[0].replace(str(db),'pdbaa')
        elif n=='Open Babel':
            out=run([exe,'-ipdb','input.pdb','-osdf'])
            if '$$$$' not in out:raise ValueError()
            return {'text':'Open Babel 已将当前结构转换为 SDF。','sdf':out+'\n'}
        elif n=='OpenMM':
            from openmm.app import PDBFile
            import io
            t=PDBFile(io.StringIO(pdb)).topology
            out=f'{t.getNumChains()} 条链 · {t.getNumResidues()} 个残基 · {t.getNumAtoms()} 个原子 · {t.getNumBonds()} 个键'
        elif n=='GROMACS':
            run([exe,'editconf','-f','input.pdb','-o','view.gro'])
            return {'text':'GROMACS 已导出当前结构的 GRO 坐标。','gro':Path(folder,'view.gro').read_text()}
        elif n=='VMD':
            if exe.endswith('/python'):
                out=run([exe,'-c','from vmd import molecule as m; i=m.load("pdb","input.pdb");print("VMD:",m.numatoms(i),"atoms")'])
            else:out=run([exe,'-dispdev','text','-eofexit','input.pdb'],'puts "VMD: [molinfo top get numatoms] atoms"\nquit\n')
            out=next((line for line in out.splitlines() if line.startswith('VMD:')),out[:250])
        elif n=='NAMD':
            Path(folder,'ready.namd').write_text('puts "BioDesk ready"\nexit\n')
            out=run([exe,'+p1','ready.namd'])
            if 'BioDesk ready' not in out: raise ValueError()
            out=next(l for l in out.splitlines() if l.startswith('Info: NAMD ')).replace('Info: ','')+' · 引擎启动成功'
        elif n=='CHARMM':out=run([exe],'* BioDesk version\n*\nstop\n')
        else:raise ValueError()
        if n=='CHARMM':out=next(l.strip() for l in out.splitlines() if '(CHARMM)' in l)
        return {'text':out[:1400]}
