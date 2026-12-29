// Portable single-frame MolViewSpec package. The BioDesk sidecar is purely
// declarative. Loading a scene never fetches a URL, creates a task or runs tools.
;(()=>{
  document.title='BioDesk 2.0 · 分子工作台'
  const {MVSData,zipSync,unzipSync,strToU8,strFromU8,rainbow}=window.BioMol
  const types={cartoon:'cartoon',line:'line',ball:'ball_and_stick',space:'spacefill',spot:'spacefill'}
  const atomIndex=i=>({atom_index:i})
  async function pack(){
    await v.ready()
    const {text,layers,camera}=v.scene()
    const builder=MVSData.createBuilder()
    builder.canvas({background_color:'#fbfaf9'})
    const scene=builder.download({url:'structure.cif'}).parse({format:'mmcif'}).modelStructure()
    for(const {name,ids,colors:palette} of layers){
      const selector=ids.size===atoms.length?'all':Array.from(ids,atomIndex)
      const rep=scene.component({selector}).representation({type:types[name],...(name==='spot'?{size_factor:.34}:{})})
      const groups=new Map()
      for(const [id,key] of palette){
        const color=key==='spectrum'?rainbow(id,atoms.length):key
        if(!groups.has(color))groups.set(color,[])
        groups.get(color).push(atomIndex(id))
      }
      for(const [color,scope] of groups)rep.color(scope.length===ids.size?{color}:{color,selector:scope})
    }
    const {target,position,up}=camera
    builder.camera({target:[...target],position:[...position],up:[...up]})
    const spec=builder.getState()
    if(!MVSData.isValid(spec))throw Error('MolViewSpec 校验失败 · '+MVSData.validationIssues(spec).join(' '))
    const state={format:formats[idx]||'pdb',source:samples[idx],modelNumber:window.bioData?.modelNumber?.(idx),
      version:2,name:model.options[idx].text.slice(0,160),points:atoms.map(a=>[a.x,a.y,a.z]),
      edited:!!window.bioGeometry?.dirty,view:v.getView(),mode,tint,ribbon:$('pv-ribbon')?.value,
      chosen:[...chosen],hidden:[...hiddenAtoms],dyes:[...dyes],styles:[...overrides]}
    const entries={'index.mvsj':strToU8(MVSData.toMVSJ(spec)),'structure.cif':strToU8(text),
      'biodesk.json':strToU8(JSON.stringify(state))}
    if(Object.values(entries).reduce((s,x)=>s+x.length,0)>96*1024**2)throw Error('场景超过 96 MiB，请缩小结构范围。')
    return zipSync(entries,{level:4})
  }
  function read(bytes){
    const names=new Set(['biodesk.json','index.mvsj','structure.cif'])
    if(!bytes.length||bytes.length>64*1024**2)throw Error('文件超过 64 MiB 或内容为空。')
    let length=0
    const files=unzipSync(bytes,{filter(f){
      if(!names.delete(f.name))return false
      length+=f.originalSize
      if(length>96*1024**2)throw Error('场景文件过大。')
      return true
    }})
    if(names.size)throw Error('请选择由 BioDesk 2.0 导出的 .mvsx 场景。')
    const spec=MVSData.fromMVSJ(strFromU8(files['index.mvsj']))
    if(!MVSData.isValid(spec))throw Error('MolViewSpec 格式无效。')
    const s=JSON.parse(strFromU8(files['biodesk.json']))
    const num=x=>Number.isFinite(x)&&Math.abs(x)<1e8
    const id=k=>Number.isInteger(k)&&k>=0&&k<s.points.length
    const pairs=(a,value)=>Array.isArray(a)&&a.every(p=>Array.isArray(p)&&p.length===2&&id(p[0])&&value(p[1]))
    if(!s||s.version!==2||!['pdb','cif','sdf','xyz','mol2','gro'].includes(s.format)||
       typeof s.source!=='string'||!s.source||s.source.length>24000000||typeof s.name!=='string'||
       !Array.isArray(s.view)||s.view.length!==8||!s.view.every(num)||s.view[3]>=150||
       Math.abs(Math.hypot(...s.view.slice(4))-1)>1e-4||![0,1,2,3].includes(s.mode)||
       !(s.tint===''||Object.keys(colors).includes(s.tint))||!Array.isArray(s.points)||
       !s.points.length||s.points.length>250000||s.points.some(r=>!Array.isArray(r)||r.length!==3||!r.every(num))||
       ![s.chosen,s.hidden].every(a=>Array.isArray(a)&&a.every(id))||
       !pairs(s.dyes,c=>typeof c==='string'&&/^#[0-9a-f]{6}$/i.test(c))||
       !pairs(s.styles,k=>['stick','ball','sphere','line'].includes(k)))throw Error('BioDesk 场景数据无效。')
    return s
  }
  async function open(bytes){
    const s=read(bytes)
    const i=samples.push(s.source)-1
    formats[i]=s.format
    try{
      if(s.format==='cif')await bioData.bind(i,s.modelNumber)
      const m=window.bioData?.modelFor(i)||v.addModel(s.source,s.format)
      const a=m.selectedAtoms({})
      if(a.length!==s.points.length||a.some(p=>![p.x,p.y,p.z].every(Number.isFinite)))throw Error('场景与结构的原子不匹配。')
      if(!s.edited&&a.some((p,i)=>[p.x,p.y,p.z].some((x,k)=>x!==s.points[i][k])))throw Error('结构坐标与场景不一致。')
    }catch(e){samples.pop();delete formats[i];throw e}
    model.add(new Option(s.name.slice(0,160)+' · 场景'))
    load(i)
    if(s.edited)window.bioGeometry.resume([s.points])
    mode=s.mode;tint=s.tint
    if($('pv-ribbon')&&['#249c81','spectrum'].includes(s.ribbon))$('pv-ribbon').value=s.ribbon
    for(const [k,c] of s.dyes)dyes.set(k,c)
    for(const [k,kind] of s.styles)overrides.set(k,kind)
    for(const k of s.hidden)hiddenAtoms.add(k)
    for(const k of s.chosen)chosen.add(k)
    paint();v.setView(s.view)
    await v.ready()
  }
  const bar=document.createElement('div')
  bar.className='bd-scenes'
  const mount=document.querySelector('.pv-open')||$('open').parentElement
  mount.after(bar)
  const input=document.createElement('input')
  input.type='file';input.accept='.mvsx';input.hidden=true;bar.append(input)
  input.onchange=async()=>{
    const file=input.files[0];input.value=''
    if(file)try{
      if(file.size>64*1024**2)throw Error('文件超过 64 MiB。')
      await open(new Uint8Array(await file.arrayBuffer()))
      msg('已恢复场景 · '+atoms.length+' 个原子 · '+chosen.size+' 个选中')
    }catch(e){msg('场景未载入 · '+e.message)}
  }
  function tool(id,text,title,action){
    const b=make('button',bar,text,action)
    b.id=id;b.title=title
  }
  tool('bd-data','数据分析','轨迹分段、周期测距和跨表查询',()=>bioData.open())
  tool('bd-save-scene','保存场景','导出包含当前帧的 MolViewSpec 文件',async()=>{
    try{saveFile(new Blob([await pack()],{type:'application/zip'}),'BioDesk.mvsx')}
    catch(e){msg('场景未导出 · '+e.message)}
  })
  tool('bd-load-scene','打开场景','恢复 BioDesk 2.0 导出的 .mvsx 场景',()=>input.click())
  window.bioScene={pack,read,open}
})()
