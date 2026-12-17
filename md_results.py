"""Turn local engine output into a time-aligned, portable BioDesk recording."""
import array
import base64
import csv
import json
import math
import re
import struct
import sys
import zipfile

from md_engines import COUNT, DT_PS, FIELDS, SIDE, sites


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def energy_rows(folder, engine, dt=DT_PS, logname='argon.log'):
    log = (folder / logname).read_text(errors='replace')
    if engine == 'OpenMM':
        with (folder / 'openmm.csv').open() as f:
            reader = csv.reader(f)
            require(tuple(next(reader)) == FIELDS, 'OpenMM 数据列不匹配。')
            for row in reader:
                yield list(map(float, row))
    elif engine == 'GROMACS':
        require('Finished mdrun' in log, 'GROMACS 未完成计算。')
        xvg = (folder / 'energy.xvg').read_text()
        names = re.findall(r'(?m)^@\s+s\d+\s+legend\s+"([^"]+)"', xvg)
        keys = [names.index(k) for k in ('Temperature', 'Potential', 'Kinetic En.', 'Total Energy')]
        for line in xvg.splitlines():
            if line.strip() and not line.lstrip().startswith(('#', '@')):
                t, *data = map(float, line.split())
                temp, pe, ke, total = [data[i] for i in keys]
                yield [round(t / dt), t, temp, pe/4.184, ke/4.184, total/4.184]
    elif engine == 'CHARMM':
        require('NORMAL TERMINATION BY NORMAL STOP' in log, 'CHARMM 未正常完成。')
        for line in log.splitlines():
            if line.startswith('DYNA>'):
                step, t, total, ke, pe, temp = map(float, line.split()[1:7])
                yield [step, t, temp, pe, ke, total]
    elif engine == 'NAMD':
        require('End of program' in log and 'FATAL ERROR' not in log, 'NAMD 未正常完成。')
        keys = []
        for line in log.splitlines():
            if line.startswith('ETITLE:'):
                keys = line.split()[1:]
            elif line.startswith('ENERGY:'):
                row = dict(zip(keys, map(float, line.split()[1:])))
                step = row['TS']
                yield [step, step*dt, row['TEMP'], row['POTENTIAL'], row['KINETIC'], row['TOTAL']]


def dcd_records(path, stride, count, frames, dt, side=None):
    """Read the three native writers, with clock, box and Fortran record checks."""
    with path.open('rb') as f:
        endian = '<' if f.read(4) == struct.pack('<i', 84) else '>'
        f.seek(0)

        def record(expected):
            marker = f.read(4)
            require(len(marker) == 4, 'DCD 缺少轨迹帧。')
            size, = struct.unpack(endian + 'i', marker)
            require(size == expected if expected else 0 < size < 4096, 'DCD 记录大小异常。')
            data = f.read(size)
            require(len(data) == size and f.read(4) == marker, 'DCD 数据不完整。')
            return data

        header = struct.unpack(endian + '4s9if10i', record(84))
        require(header[:4] == (b'CORD', frames, stride, stride) and header[9] == 0
                and header[11] in (0,1) and header[12] == 0 and
                math.isclose(header[10]*.04888821, dt, rel_tol=2e-5),
                'DCD 采样与任务设置不一致。')
        record(None)
        require(struct.unpack(endian + 'i', record(4))[0] == count, 'DCD 原子数不一致。')
        for _ in range(frames):
            box = struct.unpack(endian + '6d', record(48)) if header[11] else None
            if side is not None:
                require(box and all(abs(box[i] - side) < 1e-4 for i in (0, 2, 5)), '周期盒尺寸不一致。')
            axes = [struct.unpack(endian + str(count) + 'f', record(count*4)) for _ in range(3)]
            yield [value for point in zip(*axes) for value in point]
        require(not f.read(1), 'DCD 帧数超过预期。')


def dcd_frames(folder, stride):
    yield [a for point in sites() for a in point]
    yield from dcd_records(folder/'argon.dcd', stride, COUNT, 100, DT_PS, SIDE)


def g96_frames(folder, stride):
    # GROMACS emits an additional t=0 frame. Use its XTC clock, never assume row parity.
    frames = (folder / 'frames.g96').read_text().split('\nTIMESTEP\n')[1:]
    require(len(frames) == 101, 'XTC 采样数量与任务设置不一致。')
    for index, chunk in enumerate(frames):
        step, time = map(float, chunk.splitlines()[0].split())
        require(step == index*stride and abs(time-step*DT_PS) < 1e-5, 'XTC 帧与能量时间不一致。')
        block = chunk.split('\nPOSITIONRED\n', 1)[1].split('\nEND', 1)[0]
        yield [float(x) * 10 for x in block.split()]


def convert(folder, engine, steps, temperature):
    stride = steps // 100
    rows = list(energy_rows(folder, engine))
    require(len(rows) == 101, '日志中没有完整的能量采样。')
    trajectory = g96_frames(folder, stride) if engine == 'GROMACS' else dcd_frames(folder, stride)
    coords = array.array('f')
    previous = None
    for i, frame in enumerate(trajectory):
        step, t, temp, pe, ke, total = rows[i]
        require(step == i*stride and abs(t - step*DT_PS) < 1e-5, '能量时间轴与轨迹不一致。')
        require(all(map(math.isfinite, rows[i])) and temp > 0 and abs(pe+ke-total) < .001,
                '温度或能量校验失败。')
        require(len(frame) == COUNT*3 and all(map(math.isfinite, frame)) and frame != previous,
                '轨迹存在缺失、重复或无效坐标。')
        # All four engines use the same cubic box. Center periodic images for viewing.
        coords.extend((value + SIDE/2) % SIDE - SIDE/2 for value in frame)
        previous = frame
        rows[i] = [int(step), round(t, 6), *[round(x, 6) for x in (temp, pe, ke, total)]]
    require(len(coords) == 101*COUNT*3, '轨迹长度与日志不匹配。')
    if engine=='GROMACS':
        with (folder/'argon.dcd').open('wb') as out:
            write_dcd(out,coords,COUNT,100,stride,DT_PS,[(SIDE,0,SIDE,0,0,SIDE)]*101)
    if sys.byteorder == 'big':
        coords.byteswap()
    result = dict(format='BioDesk-MD-1', title=f'{engine} · 500 个氩原子', engine=engine,
                  atoms=COUNT, cell=SIDE, target=temperature, initial=True,
                  pdb=(folder / 'argon.pdb').read_text(), columns=FIELDS, rows=rows,
                  xyz=base64.b64encode(coords.tobytes()).decode('ascii'))
    with (folder / 'energy.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    (folder / 'trajectory.bdsim').write_text(json.dumps(result, ensure_ascii=False, allow_nan=False,
                                                        separators=(',', ':')), encoding='utf-8')
    return {'atoms': COUNT, 'frames': len(rows)-1, 'durationPs': rows[-1][1],
            'lastK': rows[-1][2], 'meanK': round(sum(r[2] for r in rows[1:]) / 100, 4),
            'total': rows[-1][5]}


def archive(folder, engine):
    """Bundle only named results, never a project folder, user input, or executables."""
    extra = {
        'GROMACS': ['argon.xtc', 'argon.dcd', 'argon.edr', 'argon.top', 'argon.mdp', 'argon.gro', 'energy.xvg'],
        'OpenMM': ['argon.dcd', 'argon-openmm.json', 'openmm.csv', 'final.xml'],
        'CHARMM': ['argon.dcd', 'argon.inp', 'argon.prm', 'final.res'],
        'NAMD': ['argon.dcd', 'argon.namd', 'argon.prm', 'argon.coor', 'argon.vel', 'argon.xsc', 'argon.xst'],
    }
    note = ('BioDesk · ' + engine + ' · 500 个氩原子\n'
            '将 trajectory.bdsim 单独拖到 BioDesk，即可同步回放坐标、温度和能量。\n'
            '步长 2 fs。时间以 ps 表示，温度以 K 表示，energy.csv 能量以 kcal/mol 表示。'
            '原生 GROMACS 的 XVG 能量单位为 kJ/mol。\n'
            '网页显示初始结构和 100 个后续采样点。DCD 从第一个非零时刻开始，XTC 包含初始帧。\n'
            '可在 VMD 先载入 argon.psf，再添加 .dcd 或 .xtc。初始晶格弛豫包含在内，仅作演示。\n')
    with zipfile.ZipFile(folder / 'results.zip', 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('README.txt', note)
        for name in ['argon.pdb', 'argon.psf', 'trajectory.bdsim', 'energy.csv', *extra[engine]]:
            f = folder / name
            if f.is_file():
                z.write(f, name)
        log = (folder / 'argon.log').read_text(errors='replace')
        # Keep the native tabular records, omit machine names and local paths.
        prefixes = ('ETITLE:', 'ENERGY:', 'DYNA ', 'DYNA>', 'Step ', 'OpenMM ')
        if engine != 'GROMACS':
            z.writestr('argon.log', '\n'.join(line for line in log.splitlines() if line.startswith(prefixes)) + '\n')


def _dcd_box(values):
    """G96 box components (nm) to DCD lengths (angstrom) and angle cosines."""
    require(len(values) in (3,9) and all(map(math.isfinite,values)),'轨迹盒参数有误。')
    a,b,c,*off=values
    xy,xz,yx,yz,zx,zy=off or [0]*6
    u,v,w=(a,xy,xz),(yx,b,yz),(zx,zy,c)
    lengths=[math.hypot(*vector) for vector in (u,v,w)]
    if not any(lengths):return None
    require(min(lengths)>0,'轨迹中缺少周期盒向量。')
    def cosine(p,q):
        return sum(x*y for x,y in zip(p,q))/(math.hypot(*p)*math.hypot(*q))
    return (10*lengths[0],cosine(u,v),10*lengths[1],cosine(u,w),cosine(v,w),10*lengths[2])


def write_dcd(output,coords,atoms,frames,stride,dt,boxes=None):
    """Write sampled coordinates after t=0. The paired PDB supplies the initial frame."""
    def record(data):
        marker=struct.pack('<i',len(data))
        output.write(marker)
        output.write(data)
        output.write(marker)
    require(len(coords)==(frames+1)*atoms*3,'DCD 转换时坐标数不匹配。')
    has_box=bool(boxes and all(boxes))
    record(struct.pack('<4s9if10i',b'CORD',frames,stride,stride,frames*stride,0,0,0,0,0,
                       dt/.04888821,int(has_box),0,0,0,0,0,0,0,0,24))
    record(struct.pack('<i80s',1,b'BioDesk / sampled coordinates (Angstrom)'.ljust(80)))
    record(struct.pack('<i',atoms))
    for i in range(1,frames+1):
        if has_box:record(struct.pack('<6d',*boxes[i]))
        for k in range(3):
            start=i*3*atoms+k
            record(struct.pack('<%df'%atoms,*coords[start:start+3*atoms:3]))


def dcd_download(folder,job):
    """Prefer the engine's exact DCD, including its cell data."""
    dcd=folder/('trajectory.dcd' if job.get('custom') else 'argon.dcd')
    if dcd.is_file():return dcd.read_bytes()
    bundle=folder/'results.zip'
    if bundle.is_file():
        with zipfile.ZipFile(bundle) as z:
            if dcd.name in z.namelist():
                require(z.getinfo(dcd.name).file_size<32000000,'DCD 超出下载范围。')
                return z.read(dcd.name)
    # Older GROMACS demo directories contain just the XTC and sampled recording.
    require(job['engine']=='GROMACS' and not job.get('custom'),'没有找到任务的 DCD。')
    import io
    d=json.loads((folder/'trajectory.bdsim').read_text(encoding='utf-8'))
    data=array.array('f',base64.b64decode(d['xyz']))
    if sys.byteorder=='big':data.byteswap()
    out=io.BytesIO()
    write_dcd(out,data,COUNT,100,job['steps']//100,DT_PS,[(SIDE,0,SIDE,0,0,SIDE)]*101)
    return out.getvalue()


def _custom_g96(folder,dt,stride,boxes):
    with (folder/'frames.g96').open() as stream:
        index=0
        for line in stream:
            if line.strip()!='TIMESTEP':continue
            step,t=map(float,next(stream).split())
            require(step==index*stride and math.isclose(t,step*dt,rel_tol=2e-6,abs_tol=1e-6),
                    'GROMACS 轨迹时间与步号不匹配。')
            require(next(stream).strip()=='END' and next(stream).strip()=='POSITIONRED','G96 缺少轨迹坐标。')
            frame=[]
            for row in stream:
                if row.strip()=='END':break
                frame.extend(float(x)*10 for x in row.split())
            label=next(stream,'').strip()
            if label=='BOX':
                values=[]
                for row in stream:
                    if row.strip()=='END':break
                    values.extend(map(float,row.split()))
                boxes.append(_dcd_box(values))
            else:
                boxes.append(None)
            index+=1
            yield frame


def _coordinate_pdb(rows,xyz,offset=0):
    block=[]
    for i,line in enumerate(rows):
        k=offset+i*3
        values='%8.3f%8.3f%8.3f'%tuple(xyz[k:k+3])
        require(len(values)==24,'坐标范围超过 PDB 可表示的宽度。')
        block.append(line[:30]+values+line[54:80])
    return '\n'.join(block)+'\nEND\n'


def convert_custom(folder,plan):
    from itertools import chain
    from md_inputs import coords_pdb
    engine=plan['engine']
    atoms,steps,stride=plan['atoms'],plan['steps'],plan['stride']
    frames=steps//stride
    dt=plan['timestepFs']/1000
    pdb,points=coords_pdb((folder/'structure.pdb').read_text())
    require(len(points)==atoms,'结构原子数与任务不一致。')
    is_gmx=engine=='GROMACS'
    logname='simulation.log' if is_gmx else 'engine.log'
    energy={}
    for row in energy_rows(folder,engine,dt,logname):
        step=row[0]
        if step%stride==0:
            require(step not in energy and all(map(math.isfinite,row)) and row[2]>=0,
                    '能量表含有重复步号、非有限值或无效温度。')
            require(math.isclose(row[1],step*dt,abs_tol=1.1e-5,rel_tol=3e-6),'能量报表的时间与步长不匹配。')
            energy[step]=[int(step),round(step*dt,10),*[round(v,7) for v in row[2:]]]
    require(set(energy)==set(range(0,steps+1,stride)), '没有得到完整的能量时间轴，请检查积分设置和输出日志。')
    rows=[energy[k] for k in range(0,steps+1,stride)]
    boxes=[]
    if is_gmx:
        trajectory=_custom_g96(folder,dt,stride,boxes)
    else:
        first=[x for point in points for x in point]
        trajectory=chain([first],dcd_records(folder/'trajectory.dcd',stride,atoms,frames,dt))
    coords=array.array('f')
    for frame in trajectory:
        require(len(frame)==atoms*3 and all(math.isfinite(x) and abs(x)<1e7 for x in frame),
                '轨迹中存在无效的坐标或原子数与结构不同。')
        coords.extend(frame)
    require(len(coords)==(frames+1)*atoms*3,'轨迹帧数与时间轴不一致。')
    if is_gmx:
        # grompp can move particles into a different periodic image. Use the
        # actual t=0 frame for VMD to prevent a spurious jump at the first step.
        original=folder/'structure.pdb'
        if not (folder/'input.pdb').exists():(folder/'input.pdb').write_bytes(original.read_bytes())
        lines=pdb.splitlines()
        cell=lines[0]+'\n' if lines[0].startswith('CRYST1') else ''
        pdb=cell+_coordinate_pdb([l for l in lines if l.startswith(('ATOM  ','HETATM'))],coords)
        original.write_text(pdb)
        with (folder/'trajectory.dcd').open('wb') as out:
            write_dcd(out,coords,atoms,frames,stride,dt,boxes)
        for i,frame in enumerate(dcd_records(folder/'trajectory.dcd',stride,atoms,frames,dt),1):
            require(frame==coords[i*atoms*3:(i+1)*atoms*3].tolist(),'GROMACS 转换后的 DCD 坐标不一致。')
    if sys.byteorder=='big':coords.byteswap()
    result=dict(format='BioDesk-MD-1',title=f"{engine} · {plan['system']}",engine=engine,atoms=atoms,
                cell=None,target=plan['temperature'],initial=True,pdb=pdb,columns=FIELDS,rows=rows,
                xyz=base64.b64encode(coords.tobytes()).decode('ascii'))
    with (folder/'energy.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    (folder/'trajectory.bdsim').write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,
                                                     separators=(',',':')),encoding='utf-8')
    note=(f"BioDesk · {engine} · {atoms} 个原子\n步长 {plan['timestepFs']} fs，{steps} 步，每 {stride} 步采样一次。\n"
          '在 BioDesk 中打开 trajectory.bdsim 可同步回放坐标、温度和能量。\n'
          '在 VMD 中先加载 structure.pdb，再将 trajectory.dcd 添加到同一个分子。PDB 提供初始帧。\n'
          'energy.csv 使用 ps、K、kcal/mol。GROMACS 的原生 XVG 能量单位为 kJ/mol。\n')
    if is_gmx:note+='DCD 由 GROMACS 的原生轨迹按网页采样间隔转换，原始 XTC / TRR 一并保留。\n'
    with zipfile.ZipFile(folder/'results.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('README.txt',note)
        for name in ('structure.pdb','structure.psf','trajectory.bdsim','energy.csv','trajectory.dcd',
                     'simulation.xtc','simulation.trr','simulation.edr','simulation.gro','energy.xvg',
                     'final.res','final.xml','result.coor','result.vel','result.xsc'):
            if (folder/name).is_file():z.write(folder/name,name)
    return dict(atoms=atoms,frames=frames,durationPs=rows[-1][1],lastK=rows[-1][2],
                meanK=round(sum(r[2] for r in rows[1:])/frames,4),total=rows[-1][5])


def preview_frames(data):
    """Offer the existing opt-in web synchronization only within its preview limit."""
    n=data['atoms']
    count=len(data['rows'])
    if count>120 or count*n>100000:return None
    xyz=array.array('f',base64.b64decode(data['xyz']))
    if sys.byteorder=='big':xyz.byteswap()
    if any(x< -999.999 or x>9999.999 for x in xyz):return None
    rows=[l for l in data['pdb'].splitlines() if l.startswith(('ATOM  ','HETATM'))]
    return [_coordinate_pdb(rows,xyz,n*frame*3) for frame in range(count)]
