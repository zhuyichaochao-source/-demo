"""Fixed native operations for BioDesk. No model-provided commands or paths."""
import os,sys,subprocess,tempfile,shutil,json,importlib.util
from pathlib import Path
import protein_search
import desktop_vmd
import chimerax_bridge
import pymol_bridge
root=Path(__file__).resolve().parent
work=Path(os.environ.get('BIODESK_TOOLS',root/'.tools')).resolve()
db=Path(os.environ.get('BIODESK_PDBAA',root/'db/pdbaa')).resolve()
names=['PyMOL','VMD','Open Babel','GROMACS','OpenMM','NAMD','CHARMM','BLAST+']
actions=['打开'+n for n in names]+['调用'+n for n in names]+['打开VMD桌面','播放轨迹','暂停轨迹','下一帧','上一帧','显示曲线','隐藏曲线','查看数据库','聚焦选区','隐藏选区','显示全部','清除选择','选区球棍','选区着色']
def binaries():
    search=os.pathsep.join([str(work/'bio/bin'),str(work/'charmm-install/bin'),str(work/'namd'),str(work/'gmx/bin'),str(work/'blast/bin'),str(work/'ncbi-blast-2.17.0+/bin'),'/opt/homebrew/bin','/usr/local/bin',os.getenv('PATH','')])
    if os.environ.get('BIODESK_SUITE_ROOT'):
        search=os.environ.get('PATH','')+os.pathsep+search
    def find(n):
        if os.name=='nt':
            for folder in search.split(os.pathsep):
                path=Path(folder)/(n+'.exe')
                if path.is_absolute() and path.is_file():return str(path)
            return None
        return shutil.which(n,path=search)
    return {'VMD':str(work/'vmd/bin/python') if (work/'vmd/conda-meta').exists() and list((work/'vmd/conda-meta').glob('vmd-python-*.json')) else desktop_vmd.find(),
            'PyMOL':bool(importlib.util.find_spec('pymol2')),'Open Babel':find('obabel'),'GROMACS':find('gmx') or find('gmx_mpi'),'OpenMM':bool(importlib.util.find_spec('openmm')),
            'NAMD':find('namd3') or find('namd2'),'CHARMM':find('charmm'),'BLAST+':find('blastdbcmd'),'BLASTP':find('blastp')}
def launch_native(name, bins):
    """Start a CLI or load the Python engine and return its own startup receipt."""
    if name not in names[2:]:
        raise ValueError('请通过桌面入口打开 PyMOL 或 VMD。')
    if not bins.get(name):
        raise ValueError(name+' 未安装。')
    if name in ('NAMD','CHARMM'):
        return invoke({'tool':name})
    args={'Open Babel':[bins[name],'-V'], 'BLAST+':[bins[name],'-version'],
          'GROMACS':[bins[name],'--version'],
          'OpenMM':[sys.executable,'-I','-c',
              'import openmm as mm; P=mm.Platform; print("OpenMM",mm.__version__," / ".join(P.getPlatform(i).getName() for i in range(P.getNumPlatforms())))']}[name]
    with tempfile.TemporaryDirectory() as folder:
        p=subprocess.run(args,cwd=folder,stdin=subprocess.DEVNULL,capture_output=True,timeout=25,
                         text=True,errors='replace')
    lines=[line.strip() for line in (p.stdout+'\n'+p.stderr).splitlines() if line.strip()]
    if p.returncode or not lines: raise ValueError(name+' 未返回有效的启动信息。')
    version=next((x for x in lines if x.lower().startswith('gromacs version')),lines[0])
    return {'text':version[:180]+' · 本机引擎可用'}

def invoke(d):
    n=d.get('tool')
    if n=='VMD' and d.get('kind')=='control':
        return desktop_vmd.control(d)
    bins=binaries()
    if d.get('kind')=='open':
        return launch_native(n,bins)
    if n=='status':
        cx=bool(chimerax_bridge.find())
        return dict(pymolDesktop=pymol_bridge.available(),vmdDesktop=bool(desktop_vmd.find()),
                    chimeraxDesktop=cx,chimeraxMode=chimerax_bridge.mode(),
                    tools=dict({k:bool(v) for k,v in bins.items()},ChimeraX=cx),db=db.with_suffix('.pin').exists())
    if n=='BLASTP' or (n=='BLAST+' and d.get('kind')=='blastp'):
        return protein_search.search(bins['BLASTP'],db,d)
    pdb='\n'.join(l[:80] for l in d.get('pdb','').splitlines() if l.startswith(('ATOM  ','HETATM','TER','CONECT')))+'\nEND\n'
    if n=='VMD' and d.get('desktop') is True:
        return desktop_vmd.open_structure(pdb,d.get('frames'),d.get('project'),d.get('settings'))
    exe=bins[n]
    if not exe:return {'error':n+' 尚未安装。可使用本地文件视图。'}
    with tempfile.TemporaryDirectory() as folder:
        def run(args,stdin='',check=True):
            p=subprocess.run(args,cwd=folder,input=stdin,capture_output=True,text=True,timeout=100,check=check,errors='replace')
            return (p.stdout or p.stderr).strip()
        Path(folder,'input.pdb').write_text(pdb)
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
            # BLAST parses spaces in database arguments as a list of databases.
            try:
                info=subprocess.run([exe,'-db',db.name,'-info'],cwd=db.parent,stdin=subprocess.DEVNULL,
                                    text=True,capture_output=True,timeout=100,check=True,errors='replace')
            except (OSError,subprocess.SubprocessError):
                # The upstream .pjs is a metadata receipt only. Never present it
                # as a successful read by the engine or as a search result.
                try:
                    meta=json.loads(db.with_suffix('.pjs').read_bytes())
                    if meta['dbname']!=db.name: raise ValueError()
                    text=(f"{meta['description']} · {int(meta['number-of-sequences']):,} 条记录 · "
                          f"更新时间 {meta['last-updated'][:10]}。仅显示随库元数据，blastdbcmd 读取失败，"
                          "请检查本机 BLAST+ 环境。")
                    return {'text':text,'source':'pjs','warning':'blastdbcmd 读取失败'}
                except (ValueError,KeyError,TypeError,OSError):
                    return {'error':'本机 blastdbcmd 无法读取数据库，也未找到匹配的元数据。'}
            out=info.stdout.split('Volumes:')[0].replace(str(db),'pdbaa')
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
            check_pdb=any(l.startswith(('ATOM  ','HETATM')) for l in pdb.splitlines())
            script='''set f [open input.pdb r]
set natom 0
set residues [dict create]
while {[gets $f line]>=0} {
  if {[regexp {^(ATOM  |HETATM)} $line]} {
    incr natom
    dict set residues [string range $line 21 26] 1
  }
}
close $f
puts "BD_ATOMS $natom BD_RESIDUES [dict size $residues]"
''' if check_pdb else ''
            Path(folder,'ready.namd').write_text(script+'puts "BioDesk ready"\nexit\n')
            out=run([exe,'+p1','ready.namd'])
            if 'BioDesk ready' not in out: raise ValueError()
            version=next(l for l in out.splitlines() if l.startswith('Info: NAMD ')).replace('Info: ','')
            if check_pdb:
                values=next(l for l in out.splitlines() if l.startswith('BD_ATOMS ')).split()
                return dict(text=f'{version} · Tcl 读取 PDB · {int(values[1])} 个原子，{int(values[3])} 个残基。未运行模拟。')
            out=version+' · 引擎启动成功'
        elif n=='CHARMM':
            if any(l.startswith('ATOM  ') for l in pdb.splitlines()):
                out=run([exe],'* BioDesk PDB\n*\nread sequence pdb name input.pdb\necho BD_RESIDUES ?sqnres\nstop\n')
                counts=[int(l.split()[1]) for l in out.splitlines() if l.strip().startswith('BD_RESIDUES ')]
                if not counts or 'NORMAL TERMINATION' not in out:return {'error':'CHARMM 未能读取当前 PDB 序列。'}
                return dict(text=f'CHARMM · 从 PDB 读取 {counts[-1]} 个残基。未运行模拟。')
            out=run([exe],'* BioDesk version\n*\nstop\n')
        else:raise ValueError()
        if n=='CHARMM':out=next(l.strip() for l in out.splitlines() if '(CHARMM)' in l)
        return {'text':out[:1400]}
