// File readers for the simulation studio. All binary clocks are read from the file.
// No uploaded input, topology, or log is evaluated as a command.
window.mdFiles=(()=>{
  const columns=['step','time_ps','temperature_K','potential_kcal_mol','kinetic_kcal_mol','total_kcal_mol']
  const MAX_BYTES=32000000, MAX_POINTS=1800000, MAX_FRAMES=5000, MAX_ATOMS=30000
  const linesOf=pdb=>pdb.split(/\r?\n/).filter(l=>/^(ATOM  |HETATM)/.test(l))
  const fail=text=>{throw Error(text)}
  const finite=Number.isFinite
  function bounds(n,k){
    if(!Number.isInteger(n)||n<1||n>MAX_ATOMS||!Number.isInteger(k)||k<1||k>MAX_FRAMES||n*k>MAX_POINTS)
      fail('回放最多支持 3 万个原子、5,000 帧和总计 180 万个原子坐标。请截取更小的轨迹。')
  }
  function validate(d){
    if(!Array.isArray(d.rows)||!d.rows.length)fail('没有可播放的记录。')
    bounds(d.atoms,d.rows.length)
    if(d.coords.length!==d.rows.length*d.atoms*3||!d.coords.every(x=>finite(x)&&Math.abs(x)<1e7))
      fail('轨迹的原子数、帧数或坐标无效。')
    if(d.pdb&&linesOf(d.pdb).length!==d.atoms)fail('PDB 与轨迹的原子数不同，请选择配套结构。')
    d.rows.forEach((r,i)=>{
      if(!Array.isArray(r)||r.length!==6||r.some(x=>x!==null&&!finite(x)))fail('时间或能量数据无效。')
      if(i&&r[1]!==null&&r[1]<=d.rows[i-1][1])fail('轨迹时间不递增，请检查分段。')
    })
    d.timed=d.rows.every(r=>finite(r[1]))
    d.thermal=d.rows.some(r=>finite(r[2]))
    d.energy=d.rows.some(r=>r.slice(3).some(finite))
    if(d.cell!=null&&(!finite(d.cell)||d.cell<=0))fail('周期盒尺寸无效。')
    if(d.target!=null&&!finite(d.target))fail('目标温度无效。')
    return d
  }
  function unpack(d){
    if(!d||d.format!=='BioDesk-MD-1'||JSON.stringify(d.columns)!==JSON.stringify(columns)||
      typeof d.xyz!=='string'||d.xyz.length>MAX_BYTES||typeof d.pdb!=='string'||d.pdb.length>3000000||
      typeof d.engine!=='string'||typeof d.title!=='string'||!Array.isArray(d.rows))fail('不支持的 BioDesk 模拟文件。')
    bounds(d.atoms,d.rows.length)
    let bytes
    try{bytes=Uint8Array.from(atob(d.xyz),c=>c.charCodeAt(0))}catch{fail('坐标编码损坏。')}
    if(bytes.length!==d.atoms*d.rows.length*12)fail('坐标数据长度异常。')
    return validate({title:d.title.slice(0,120),engine:d.engine.slice(0,24),atoms:d.atoms,pdb:d.pdb,
      coords:new Float32Array(bytes.buffer),rows:d.rows,cell:d.cell,target:d.target,initial:d.initial===true})
  }
  function b64(buffer){
    const data=new Uint8Array(buffer);let str=''
    for(let i=0;i<data.length;i+=24576)str+=btoa(String.fromCharCode(...data.subarray(i,i+24576)))
    return str
  }
  function pack(d){
    const {title,engine,atoms,pdb='',cell,target,initial,rows}=d
    return JSON.stringify({format:'BioDesk-MD-1',title,engine,atoms,pdb,cell,target,initial,columns,rows,xyz:b64(d.coords.buffer)})
  }
  function pdbTrajectory(parts,title){
    const first=linesOf(parts[0]),atoms=first.length
    bounds(atoms,parts.length)
    const coords=new Float32Array(atoms*parts.length*3)
    let at=0
    for(const text of parts){
      const rows=linesOf(text)
      if(rows.length!==atoms)fail('轨迹各帧的原子数量不同。')
      rows.forEach((line,i)=>{
        if(line.slice(6,27)!==first[i].slice(6,27))fail('轨迹的原子顺序或标识发生了变化。')
        for(const j of [30,38,46]){
          const value=line.slice(j,j+8).trim()
          if(!value)fail('轨迹中缺少坐标。')
          coords[at++]=Number(value)
        }
      })
    }
    return {title,engine:'PDB',atoms,pdb:first.join('\n')+'\nEND\n',coords,
      rows:parts.map(()=>[null,null,null,null,null,null])}
  }
  function dcd(buffer,title,pdb=''){
    const view=new DataView(buffer)
    if(view.byteLength<100)fail('DCD 文件不完整。')
    const little=view.getInt32(0,true)===84
    const int=i=>view.getInt32(i,little)
    let pos=0
    function record(expected){
      if(pos+8>view.byteLength)fail('DCD 记录缺失。')
      const len=int(pos),start=pos+4
      if(len<0||start+len+4>view.byteLength||int(start+len)!==len||(expected!==undefined&&len!==expected))
        fail('DCD 记录不完整或格式不支持。')
      pos=start+len+4
      return start
    }
    record(84)
    if(view.getUint32(4)!==0x434f5244||int(40)!==0)fail('需要无固定原子的坐标 DCD 文件。')
    const count=int(8),start=int(12),stride=int(16),charmm=int(84)!==0,hasCell=charmm&&int(48)!==0
    if(stride<=0||start<0||charmm&&int(52)!==0)fail('不支持此 DCD 的时间轴或维度。')
    const delta=charmm?view.getFloat32(44,little):view.getFloat64(44,little)
    const dt=delta>0&&finite(delta)?delta*.04888821:null
    record()
    const atoms=int(record(4))
    bounds(atoms,count)
    if(atoms*count*12>buffer.byteLength)fail('DCD 文件短于帧头声明的长度。')
    const coords=new Float32Array(count*atoms*3),rows=[]
    for(let f=0;f<count;f++){
      if(hasCell)record()
      for(let k=0;k<3;k++){
        const at=record(atoms*4)
        for(let i=0;i<atoms;i++)coords[3*(f*atoms+i)+k]=view.getFloat32(at+4*i,little)
      }
      const step=start+stride*f
      rows.push([step,dt==null?null:+(step*dt).toPrecision(7),null,null,null,null])
    }
    if(pos!==buffer.byteLength)fail('DCD 实际帧数与文件头不一致。')
    return {title,engine:'DCD',atoms,pdb,coords,rows}
  }
  function dcdClock(d){
    const first=d.initial?1:0, rows=d.rows, last=rows.length-1
    if(last<1||last<first)return null
    const stride=rows[1][0]-rows[0][0],start=rows[first][0]
    const dt=(rows[last][1]-rows[0][1])/(stride*last)
    if(!Number.isInteger(stride)||stride<=0||!finite(dt)||dt<=0)return null
    if(!rows.every(([step,t],i)=>Number.isInteger(step)&&step>=0&&step<2147483648&&
       step===start+(i-first)*stride&&finite(t)&&Math.abs(step*dt-t)<Math.max(1e-6,t*1e-5)))return null
    return {start,stride,dt,first,count:rows.length-first}
  }
  // For offline recordings only. Live jobs can download the native engine DCD.
  function toDCD(d){
    const clock=dcdClock(d)
    if(!clock)fail('DCD 导出需要等间隔步号和时间。')
    const {start,stride,dt,first,count}=clock,{atoms,coords,cell}=d
    bounds(atoms,count)
    const buffer=new ArrayBuffer(196+count*((cell?56:0)+24+12*atoms)),v=new DataView(buffer)
    let pos=0
    function i(n){v.setInt32(pos,n,true);pos+=4}
    function f(n){v.setFloat32(pos,n,true);pos+=4}
    function chars(s){for(const char of s)v.setUint8(pos++,char.charCodeAt(0))}
    i(84);chars('CORD')
    ;[count,start,stride,d.rows.at(-1)[0],0,0,0,0,0].forEach(i)
    f(dt/.04888821)
    ;[cell?1:0,0,0,0,0,0,0,0,0,24].forEach(i)
    i(84);i(84);i(1);chars('BioDesk / sampled coordinates (Angstrom)'.padEnd(80));i(84)
    i(4);i(atoms);i(4)
    for(let n=first;n<d.rows.length;n++){
      if(cell){
        i(48)
        for(const x of [cell,0,cell,0,0,cell]){v.setFloat64(pos,x,true);pos+=8}
        i(48)
      }
      for(let k=0;k<3;k++){
        i(4*atoms)
        for(let a=0;a<atoms;a++)f(coords[(n*atoms+a)*3+k])
        i(4*atoms)
      }
    }
    if(pos!==buffer.byteLength)fail('DCD 数据长度有误。')
    return buffer
  }
  function xtcClock(buffer){
    // GROMACS XDR frames store big-endian step and time (ps). VMD builds may return zero for every frame.
    const v=new DataView(buffer),n=buffer.byteLength,rows=[]
    let p=0,atoms
    while(p<n){
      if(p+56>n||v.getInt32(p)!==1995)fail('XTC 帧头无效或不支持此版本。')
      const count=v.getInt32(p+4)
      if((atoms&&count!==atoms)||count!==v.getInt32(p+52))fail('XTC 原子数不一致。')
      atoms=count;bounds(atoms,1)
      rows.push([v.getInt32(p+8),+v.getFloat32(p+12).toPrecision(7),null,null,null,null])
      if(count<=9)p+=56+count*12
      else{
        if(p+92>n)fail('XTC 缺少压缩数据。')
        const bytes=v.getInt32(p+88)
        if(bytes<=0)fail('XTC 压缩块无效。')
        p+=92+4*Math.ceil(bytes/4)
      }
      if(p>n)fail('XTC 文件被截断。')
    }
    if(!rows.length)fail('XTC 没有可播放的帧。')
    return {atoms,rows}
  }
  async function xtc(buffer,title,pdb,readVMD){
    const clock=xtcClock(buffer)
    if(!pdb||linesOf(pdb).length!==clock.atoms)fail('请同时选择与 XTC 匹配的 PDB 文件。')
    if(buffer.byteLength>20000000)fail('XTC 预览上限为 20 MB。')
    const r=await readVMD({tool:'VMD',kind:'xtc',pdb,bytes:b64(buffer)})
    if(!r.frames?.length)fail(r.error||'本机 VMD 未能读取 XTC。')
    const d=pdbTrajectory(r.frames,title)
    if(d.atoms!==clock.atoms||d.rows.length>clock.rows.length)fail('VMD 读取的轨迹与 XTC 帧头不一致。')
    d.engine='XTC';d.pdb=pdb;d.rows=clock.rows.slice(0,r.frames.length)
    if(d.rows.length!==clock.rows.length)d.warning='VMD 预览前 '+d.rows.length+' 帧，共 '+clock.rows.length+' 帧。'
    return d
  }
  function xyz(text,title){
    const lines=text.trim().split(/\r?\n/), data=[],elements=[]
    let i=0,n,frames=0
    while(i<lines.length){
      const count=Number(lines[i++]);i++
      if(n&&n!==count)fail('XYZ 每帧的原子数必须相同。')
      n=count;bounds(n,++frames)
      for(let j=0;j<n;j++){
        const [el,x,y,z]=(lines[i++]||'').trim().split(/\s+/)
        if(frames===1)elements.push(el)
        if(elements[j]!==el)fail('XYZ 原子顺序发生变化。')
        data.push(Number(x),Number(y),Number(z))
      }
    }
    return {title,engine:'XYZ',atoms:n,pdb:'',coords:new Float32Array(data),
      rows:Array.from({length:frames},()=>[null,null,null,null,null,null])}
  }

  function measurements(text){
    const lines=text.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)
    const valid=s=>s!=null&&s!==''&&finite(+s)?+s:null
    if(lines.some(l=>l.startsWith('ETITLE:'))){
      let keys=[]
      const rows=[]
      for(const line of lines){
        if(line.startsWith('ETITLE:'))keys=line.split(/\s+/).slice(1)
        if(line.startsWith('ENERGY:')){
          const a=line.split(/\s+/).slice(1),value=key=>valid(a[keys.indexOf(key)])
          rows.push([value('TS'),null,value('TEMP'),value('POTENTIAL'),value('KINETIC'),value('TOTAL')])
        }
      }
      return rows
    }
    if(lines.some(l=>l.startsWith('DYNA>')))return lines.filter(l=>l.startsWith('DYNA>')).map(l=>{
      const [,step,t,total,ke,pe,temp]=l.split(/\s+/).map(valid)
      return [step,t,temp,pe,ke,total]
    })
    if(/^@\s+s\d+\s+legend/m.test(text)){
      const legends=[]
      for(const line of lines){
        const m=line.match(/^@\s+s(\d+)\s+legend\s+"([^"]+)"/i)
        if(m&&+m[1]<256)legends[+m[1]]=m[2].toLowerCase()
      }
      const axis=lines.find(l=>/^@\s+xaxis\s+label/.test(l))||''
      const unit=axis.match(/time.*?\b(fs|ps|ns)\b/i)?.[1]?.toLowerCase()
      if(!unit)fail('XVG 需要明确标注时间单位 fs、ps 或 ns。')
      return lines.filter(l=>!/^[@#&]/.test(l)).map(line=>{
        const [t,...values]=line.split(/\s+/).map(valid)
        const get=k=>values[legends.indexOf(k)]??null
        const kcal=k=>get(k)==null?null:get(k)/4.184
        return [null,t*({ps:1,fs:.001,ns:1000})[unit],get('temperature'),kcal('potential'),kcal('kinetic en.'),kcal('total energy')]
      })
    }
    const split=line=>line.replace(/["#]/g,'').split(',').map(s=>s.trim())
    const header=split(lines[0]||'').map(s=>s.toLowerCase().replace(/[^a-z0-9]/g,''))
    const find=(...names)=>header.findIndex(k=>names.includes(k))
    const step=find('step','ts'),ps=find('timeps','ps'),temp=find('temperaturek','tempk','temp','temperature')
    const energy=kind=>[find(kind+'kcalmol',kind+'energykcalmol'),find(kind+'kjmol',kind+'energykjmol')]
    const pe=energy('potential'),ke=energy('kinetic'),total=energy('total')
    if(step<0&&ps<0)fail('能量表需要 step 或 time_ps 列。')
    return lines.slice(1).map(l=>{
      const cells=split(l).map(valid)
      const kcal=([a,b])=>a>=0?cells[a]??null:cells[b]!=null?cells[b]/4.184:null
      return [cells[step]??null,cells[ps]??null,cells[temp]??null,kcal(pe),kcal(ke),kcal(total)]
    })
  }
  function align(d,source){
    const step=d.rows.every(r=>finite(r[0]))&&source.every(r=>finite(r[0]))
    const key=step?0:1, map=new Map()
    if(!source.length||!d.rows.every(r=>finite(r[key])))fail('无法按步号或时间对齐轨迹和数据表。')
    const value=r=>key===0?r[0]:+r[1].toPrecision(6)
    for(const row of source){
      if(!finite(row[key])||map.has(value(row)))fail('能量表的时间或步号缺失、重复。')
      map.set(value(row),row)
    }
    let count=0
    d.rows=d.rows.map(row=>{
      const match=map.get(value(row))
      if(!match||!match.slice(2).some(finite))return row
      if(step&&finite(match[1])&&finite(row[1])&&Math.abs(match[1]-row[1])>Math.max(.00001,Math.abs(row[1])*1e-5))
        fail('相同步号对应的轨迹和能量时间不同，请核对文件。')
      count++
      return [row[0]??match[0],match[1]??row[1],...match.slice(2)]
    })
    if(!count)fail('没有找到时间对应的温度或能量记录。')
    if(count!==d.rows.length)d.warning=(d.warning||'')+'已匹配 '+count+' / '+d.rows.length+' 个采样点，缺失值留空。'
  }
  async function fromArchive(file){
    // Read only the playback data, or the named files in the original NAMD demo.
    // No disk extraction. Enforce both compressed and inflated limits.
    const bytes=await file.arrayBuffer(),v=new DataView(bytes),u16=n=>v.getUint16(n,true),u32=n=>v.getUint32(n,true)
    let e=bytes.byteLength-22
    while(e>=Math.max(0,bytes.byteLength-65557)&&u32(e)!==0x06054b50)e--
    if(e<0||u32(e)!==0x06054b50||u16(e+10)>100)fail('请选择 BioDesk 生成的 ZIP 文件。')
    const entries=new Map()
    let pos=u32(e+16)
    for(let i=0;i<u16(e+10);i++){
      if(u32(pos)!==0x02014b50)fail('压缩包目录损坏。')
      const len=u16(pos+28),name=new TextDecoder().decode(new Uint8Array(bytes,pos+46,len)).split('/').pop()
      if(['trajectory.bdsim','argon.pdb','argon.dcd','energy.csv'].includes(name)){
        if(entries.has(name))fail('压缩包中有多套结果，请单独导入。')
        entries.set(name,{offset:u32(pos+42),size:u32(pos+24),compressed:u32(pos+20),method:u16(pos+10),crc:u32(pos+16)})
      }
      pos+=46+len+u16(pos+30)+u16(pos+32)
    }
    const names=entries.has('trajectory.bdsim')?['trajectory.bdsim']:['argon.pdb','argon.dcd','energy.csv']
    const files=[]
    for(const name of names){
      const entry=entries.get(name)
      if(!entry)fail('仅支持 BioDesk 结果包。其他 ZIP 请先解压，再导入轨迹。')
      const {offset,size,compressed,method,crc}=entry
      if(size>MAX_BYTES||![0,8].includes(method)||u32(offset)!==0x04034b50)fail('不支持该压缩包。')
      const start=offset+30+u16(offset+26)+u16(offset+28)
      if(start+compressed>bytes.byteLength)fail('压缩数据不完整。')
      let stream=new Blob([bytes.slice(start,start+compressed)]).stream()
      if(method===8)stream=stream.pipeThrough(new DecompressionStream('deflate-raw'))
      const reader=stream.getReader(),blocks=[]
      let total=0,hash=-1
      while(true){
        const {value,done}=await reader.read()
        if(done)break
        total+=value.byteLength
        if(total>size){await reader.cancel();fail('压缩文件超过声明大小。')}
        for(const byte of value){
          hash^=byte
          for(let bit=0;bit<8;bit++)hash=(hash>>>1)^((hash&1)?0xedb88320:0)
        }
        blocks.push(value)
      }
      if(total!==size||(~hash>>>0)!==crc)fail('压缩包校验失败。')
      files.push(new File(blocks,name))
    }
    return files
  }
  async function load(items,readVMD,fallback=''){
    const files=Array.from(items)
    if(!files.length||files.length>3||files.some(f=>f.size>MAX_BYTES))fail('请选择一条轨迹和可选的结构、能量文件，每个文件最多 32 MB。')
    const find=regex=>files.filter(f=>regex.test(f.name))
    if(files.length===1&&find(/\.zip$/i).length)return load(await fromArchive(files[0]),readVMD)
    if(files.length===1&&find(/\.bdsim$/i).length)return unpack(JSON.parse(await files[0].text()))
    const tracks=find(/\.(xtc|dcd|xyz)$/i),pdbs=find(/\.(pdb|ent)$/i),logs=find(/\.(log|out|csv|xvg)$/i)
    if(tracks.length>1||logs.length>1||pdbs.length>1||tracks.length+pdbs.length+logs.length!==files.length)
      fail('请一次导入一套轨迹文件。')
    const f=tracks[0],pdb=pdbs[0]?await pdbs[0].text():''
    let d
    if(!f&&pdb){
      const blocks=pdb.split(/^ENDMDL.*$/m).filter(x=>/^(ATOM  |HETATM)/m.test(x))
      if(blocks.length<2)fail('单帧 PDB 请从主页面导入，或同时选择 DCD / XTC。')
      d=pdbTrajectory(blocks,pdbs[0].name)
    }else if(!f)fail('请选择轨迹文件，可同时选中配套 PDB 和能量文件。')
    else if(/\.dcd$/i.test(f.name))d=dcd(await f.arrayBuffer(),f.name,pdb)
    else if(/\.xtc$/i.test(f.name))d=await xtc(await f.arrayBuffer(),f.name,pdb||fallback,readVMD)
    else d=xyz(await f.text(),f.name)
    if(logs[0])align(d,measurements(await logs[0].text()))
    return validate(d)
  }
  function toPDB(d){
    if(!d.pdb)fail('请同时导入对应的 PDB，才能将轨迹发送到结构工作区。')
    if(d.rows.length>120||d.rows.length*d.atoms>100000)fail('主视图与桌面联动上限为 120 帧、10 万个原子坐标。仍可在回放页浏览。')
    const lines=linesOf(d.pdb)
    const fmt=n=>{const s=n.toFixed(3);if(s.length>8)fail('坐标超出 PDB 范围。');return s.padStart(8)}
    return d.rows.map((_,k)=>lines.map((l,i)=>{
      const offset=3*(k*d.atoms+i)
      return l.slice(0,30)+fmt(d.coords[offset])+fmt(d.coords[offset+1])+fmt(d.coords[offset+2])+l.slice(54,80)
    }).join('\n')+'\nEND\n')
  }
  const isInput=file=>/\.(bdrun|namd|inp|mdp)$/i.test(file.name)||file.name==='argon-openmm.json'
  async function parameters(items,template){
    // Validate known, local templates. Client file contents never go to an interpreter.
    const files=[...items],input=files.filter(isInput)
    if(input.length!==1||files.length>4||files.some(f=>f.size>300000))fail('请单独选择一份 .bdrun，或同一套原生输入文件。')
    const conf=input[0],txt=await conf.text()
    let engine,steps,temperature,parts={}
    if(/\.bdrun$/i.test(conf.name)){
      const pack=JSON.parse(txt)
      if(files.length!==1||pack.format!=='BioDesk-input-1'||pack.preset!=='argon500'||!pack.files)fail('请选择单个 BioDesk 运行文件。')
      ;({engine,steps,temperature,files:parts}=pack)
    }else{
      if(/\.namd$/i.test(conf.name)){
        engine='NAMD';steps=+txt.match(/^run\s+(\d+)/m)?.[1];temperature=+txt.match(/^temperature\s+(\d+)/m)?.[1]
      }else if(/\.inp$/i.test(conf.name)){
        engine='CHARMM';steps=+txt.match(/nstep\s+(\d+)/)?.[1];temperature=+txt.match(/firstt\s+(\d+)/)?.[1]
      }else if(/\.mdp$/i.test(conf.name)){
        engine='GROMACS';steps=+txt.match(/^nsteps\s*=\s*(\d+)/m)?.[1];temperature=+txt.match(/^ref-t\s*=\s*(\d+)/m)?.[1]
      }else{
        engine='OpenMM';({steps,temperature}=JSON.parse(txt))
      }
      parts=Object.fromEntries(await Promise.all(files.map(async f=>[f.name,await f.text()])))
    }
    if(!['NAMD','OpenMM','CHARMM','GROMACS'].includes(engine)||![1000,5000,10000,20000].includes(steps)
      ||!Number.isInteger(temperature)||temperature<80||temperature>160)fail('未识别的输入参数。当前仅支持 BioDesk 氩原子模板。')
    const expected=await template({engine,steps,temperature})
    for(const [name,value] of Object.entries(expected.files)){
      if(typeof parts[name]!=='string')fail('缺少 '+name+'。可改为只上传 .bdrun 文件。')
      if(parts[name].replace(/\r\n/g,'\n')!==value)fail(name+' 与本机模板不一致，已停止载入。不会执行上传的脚本。')
    }
    if(Object.keys(parts).length!==Object.keys(expected.files).length)fail('请仅选择本次运行所需的输入文件。')
    return {engine,steps,temperature}
  }
  return {load,validate,unpack,pack,toPDB,pdbTrajectory,dcd,toDCD,dcdClock,b64,xtcClock,measurements,align,columns,isInput,parameters}
})()
