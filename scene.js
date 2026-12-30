// The BioDesk sidecar restores only local structure data and vetted display
// settings. Mol* readers can open the native states. We never execute a
// serialized transform, behavior, URL, asset or command from an imported file.
;(()=>{
  if(!window.viewerLayout)document.title='BioDesk 2.1.0 · 分子工作台'
  const {MVSData,zipSync,unzipSync,strToU8,strFromU8,rainbow}=window.BioMol
  const types={cartoon:'cartoon',line:'line',ball:'ball_and_stick',space:'spacefill',spot:'spacefill',surface:'surface'}
  const atomIndex=i=>({atom_index:i})
  async function packFrame(){
    await v.ready()
    const {text,layers,camera}=v.scene()
    const builder=MVSData.createBuilder()
    builder.canvas({background_color:'#fcfbf9'})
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
    const state=describe(v.captureState().display)
    const entries={'index.mvsj':strToU8(MVSData.toMVSJ(spec)),'structure.cif':strToU8(text),
      'biodesk.json':strToU8(JSON.stringify(state))}
    if(Object.values(entries).reduce((s,x)=>s+x.length,0)>96*1024**2)throw Error('场景超过 96 MiB，请缩小结构范围。')
    return zipSync(entries,{level:4})
  }
  function describe(display){
    return {format:formats[idx]||'pdb',source:samples[idx],modelNumber:window.bioData?.modelNumber?.(idx),
      version:2,name:model.options[idx].text.slice(0,160),points:atoms.map(a=>[a.x,a.y,a.z]),
      edited:!!window.bioGeometry?.dirty,view:v.getView(),mode,tint,ribbon:window.viewerLayout?.ribbon(),appearance:v.appearance,
      chosen:[...chosen],hidden:[...hiddenAtoms],dyes:[...dyes],styles:[...overrides],scope:scope.value,
      selections:bioSelection.saveView(),annotations:v.annotations(),display}
  }
  const fileLimit=64*1024**2, totalLimit=96*1024**2
  const invalid=()=>{throw Error('BioDesk 场景数据无效。')}
  function validate(s){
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
    const point=p=>Array.isArray(p)&&p.length===3&&p.every(num)
    const list=a=>Array.isArray(a)&&a.length<=s.points.length&&a.every(id)
    if(s.appearance&&['illustrative','surface'].some(k=>typeof s.appearance[k]!=='boolean'))invalid()
    if(s.appearance?.cxSurface!==undefined&&(!['plain','esp'].includes(s.appearance.cxSurface)||
        !s.appearance.surface||s.appearance.illustrative||s.mode!==2))invalid()
    if(s.appearance?.outlineWidth!==undefined&&![1,2,3,4].includes(s.appearance.outlineWidth))invalid()
    if(s.selections&&(!Array.isArray(s.selections.named)||s.selections.named.length>16||
      !s.selections.named.every(p=>Array.isArray(p)&&typeof p[0]==='string'&&p[0].length<=64&&list(p[1]))||
      !list(s.selections.previous)))invalid()
    const notes=s.annotations
    if(notes&&(!Array.isArray(notes.labels)||!Array.isArray(notes.lines)||notes.labels.length>10000||notes.lines.length>10000||
      !notes.labels.every(t=>Array.isArray(t)&&typeof t[0]==='string'&&t[0].length<=512&&point(t[1])&&num(t[2]))||
      !notes.lines.every(l=>Array.isArray(l)&&point(l[0])&&point(l[1]))))invalid()
    return s
  }
  // Keep local Mol* layers for a subsequent export even when the user hasn't
  // visited that thumbnail. Never pass this data to the live plugin on import.
  const localTransforms=new Set([
    'build-in.root','ms-plugin.raw-data','ms-plugin.parse-cif','ms-plugin.trajectory-from-mmcif',
    'ms-plugin.model-from-trajectory','ms-plugin.custom-model-properties','ms-plugin.structure-from-model',
    'ms-plugin.custom-structure-properties','ms-plugin.structure-component',
    'ms-plugin.structure-representation-3d','ms-plugin.overpaint-structure-representation-3d-from-bundle'
  ])
  function exportedLayers({data,camera,canvas3d}){
    const transforms=data?.tree?.transforms
    if(!Array.isArray(transforms)||!transforms.length||!transforms.every(t=>localTransforms.has(t?.transformer)))return
    return {data:{tree:{transforms}},camera,canvas3d}
  }
  function parse(bytes){
    if(!bytes.length||bytes.length>fileLimit)throw Error('文件超过 64 MiB 或内容为空。')
    let session
    if(bytes[0]===0x50&&bytes[1]===0x4b){
      const names=new Set(['state.json','biodesk.json','index.mvsj','structure.cif'])
      let size=0
      const files=unzipSync(bytes,{filter(f){
        if(!names.delete(f.name))return false
        size+=f.originalSize
        if(size>totalLimit)throw Error('场景文件过大。')
        return true
      }})
      if(!files['state.json']){
        if(!files['biodesk.json']||!files['index.mvsj']||!files['structure.cif'])invalid()
        if(!MVSData.isValid(MVSData.fromMVSJ(strFromU8(files['index.mvsj']))))throw Error('MolViewSpec 格式无效。')
        return {state:validate(JSON.parse(strFromU8(files['biodesk.json'])))}
      }
      session=JSON.parse(strFromU8(files['state.json']))
    }else session=JSON.parse(strFromU8(bytes))
    if(session?.biodesk!==1||!Array.isArray(session.entries)||!session.entries.length)
      throw Error('请打开由 BioDesk 导出的会话文件。')
    const ids=new Set()
    const items=session.entries.map(entry=>{
      const state=validate(entry.biodesk)
      const {name,thumbnail:image,snapshot}=entry
      if(!snapshot||typeof snapshot.id!=='string'||!snapshot.id||typeof name!=='string'||name.length>180)invalid()
      if(image&&!(typeof image==='string'&&image.length<100000&&/^data:image\/jpeg;base64,[a-zA-Z0-9+/=]+$/.test(image)))invalid()
      if(ids.has(snapshot.id))invalid()
      ids.add(snapshot.id)
      return {name,image,state,id:snapshot.id,snapshot:exportedLayers(snapshot)}
    })
    const selected=items.find(x=>x.id===session.current)
    if(!selected)invalid()
    return {state:selected.state,selected,items}
  }
  const read=bytes=>parse(bytes).state
  async function apply(s){
    // Reuse a matching model, including its camera bookmarks. An individual
    // trajectory frame stays independent of the live trajectory and player.
    let i=samples.findIndex((text,k)=>k!==frameSlot&&text===s.source&&(formats[k]||'pdb')===s.format&&
      (s.format!=='cif'||bioData.modelNumber(k)===s.modelNumber))
    const fresh=i===-1
    if(fresh){
      i=samples.push(s.source)-1
      formats[i]=s.format
    }
    try{
      if(fresh&&s.format==='cif')await bioData.bind(i,s.modelNumber)
      const m=window.bioData?.modelFor(i)||v.addModel(s.source,s.format)
      const a=m.selectedAtoms({})
      if(a.length!==s.points.length||a.some(p=>![p.x,p.y,p.z].every(Number.isFinite)))throw Error('场景与结构的原子不匹配。')
      if(!s.edited&&a.some((p,i)=>[p.x,p.y,p.z].some((x,k)=>x!==s.points[i][k])))throw Error('结构坐标与场景不一致。')
    }catch(e){if(fresh){samples.pop();delete formats[i]}throw e}
    if(fresh)model.add(new Option(s.name.slice(0,160)))
    stop();rotate(false);load(i)
    if(s.edited)bioGeometry.resume([s.points])
    mode=s.mode;tint=s.tint
    if(['atom','res','chain'].includes(s.scope))scope.value=s.scope
    v.setAppearance(s.appearance)
    if($('pv-ribbon')&&['#249c81','spectrum'].includes(s.ribbon))$('pv-ribbon').value=s.ribbon
    for(const [k,c] of s.dyes)dyes.set(k,c)
    for(const [k,kind] of s.styles)overrides.set(k,kind)
    for(const k of s.hidden)hiddenAtoms.add(k)
    for(const k of s.chosen)chosen.add(k)
    if(s.selections)bioSelection.restore(s.selections,k=>Number.isInteger(k)&&k>=0&&k<atoms.length)
    const vec=([x,y,z])=>({x,y,z})
    for(const [start,end] of s.annotations?.lines||[])v.addLine({start:vec(start),end:vec(end)})
    for(const [text,pos,font] of s.annotations?.labels||[])v.addLabel(text,{position:vec(pos),fontSize:Math.min(26,Math.max(10,font))})
    paint();v.setView(s.view)
    await v.ready()
    const complete=!s.display||await v.restoreState(s.display)
    if(!complete)msg('已恢复结构，部分自定义显示参数未载入。')
    return complete
  }

  let items=[],serial=0,busy=false
  const thumbnail=()=>{
    const canvas=document.createElement('canvas'),src=v.capture()
    canvas.width=180;canvas.height=112
    const g=canvas.getContext('2d'),k=Math.min(180/src.width,112/src.height)
    g.fillStyle='#fcfbf9';g.fillRect(0,0,180,112)
    g.drawImage(src,(180-src.width*k)/2,(112-src.height*k)/2,src.width*k,src.height*k)
    return canvas.toDataURL('image/jpeg',.82)
  }
  async function capture(name){
    await v.ready()
    const {snapshot,version,display}=v.captureState()
    const state=describe(display)
    return JSON.parse(JSON.stringify({id:snapshot.id,version,name:name||state.name,
      timestamp:Date.now(),state,image:thumbnail(),snapshot}))
  }
  async function pack(type='mvsx'){
    if(type==='mvsx')return packFrame()
    if(!['molx','molj'].includes(type))invalid()
    const current=await capture()
    const active=JSON.stringify(current.state)
    const at=items.findIndex(item=>JSON.stringify(item.state)===active)
    const ordered=items.slice()
    if(at<0)ordered.push(current)
    else {
      current.id=items[at].id
      ordered[at]={...current,name:items[at].name}
    }
    if(ordered.some(item=>!item.snapshot))throw Error('部分快照包含不支持的图层，请先逐一恢复并更新这些快照。')
    const entries=ordered.map(item=>({
      name:item.name,timestamp:item.timestamp||Date.now(),snapshot:{...item.snapshot,id:item.id},
      biodesk:item.state,thumbnail:item.image
    }))
    const doc={version:current.version,timestamp:Date.now(),current:current.id,biodesk:1,
      playback:{isPlaying:false,nextSnapshotDelayInMs:1500},entries}
    const json=strToU8(JSON.stringify(doc))
    if(json.length>totalLimit)throw Error('场景文件过大。')
    const bytes=type==='molj'?json:zipSync({'state.json':json},{level:4})
    if(bytes.length>fileLimit)throw Error('场景超过 64 MiB。')
    return bytes
  }
  async function open(bytes){
    const {state,items:loaded,selected}=parse(bytes)
    const complete=await apply(state)
    if(loaded){
      const active=await capture(selected.name)
      // Preserve unsaved snapshots when opening another file in this tab.
      for(const item of loaded){
        const old=items.findIndex(x=>x.id===item.id)
        const value=item===selected?{...active,id:item.id}:item
        if(old<0)items.push(value)
        else if(item===selected)items[old]=value
      }
      drawList()
    }
    note(complete?'已恢复场景。':'已恢复结构，部分自定义显示参数未载入。')
  }

  const ui=make('div',$('pv-panel-snapshots'),'')
  ui.className='bd-session'
  $('pv-bookmarks').parentElement.before(ui)
  const makeButton=(parent,id,text,fn,title)=>{
    const b=make('button',parent,text,fn)
    b.type='button'
    if(id)b.id=id
    if(title)b.title=title
    return b
  }
  makeButton(document.querySelector('.pv-open'),'bd-data','数据分析',()=>bioData.open(),'轨迹分段、周期测距和跨表查询')
  const type=make('select',ui,'')
  type.id='bd-session-type';type.setAttribute('aria-label','保存格式')
  for(const [key,label] of [['molx','Mol* 会话 · .molx'],['molj','Mol* 会话 · .molj'],['mvsx','当前场景 · .mvsx']])type.add(new Option(label,key))
  const fileRow=make('div',ui,'');fileRow.className='pv-row'
  const save=makeButton(fileRow,'bd-save-scene','保存文件',()=>run(async()=>{
    const format=type.value, bytes=await pack(format)
    saveFile(new Blob([bytes],{type:format==='molj'?'application/json':'application/zip'}),'BioDesk.'+format)
    note('已请求下载文件。')
  }),'保存到本机 (⌘/Ctrl S)')
  const input=make('input',ui,'')
  input.type='file';input.accept='.molx,.molj,.mvsx';input.hidden=true
  makeButton(fileRow,'bd-load-scene','打开文件',()=>input.click(),'打开 BioDesk 保存的会话或场景')
  input.onchange=()=>{
    const file=input.files[0];input.value=''
    if(file)run(async()=>{
      if(file.size>fileLimit)throw Error('场景超过 64 MiB。')
      await open(new Uint8Array(await file.arrayBuffer()))
    })
  }
  const tip=make('p',ui,'')
  type.onchange=()=>{tip.textContent=type.value==='mvsx'?'仅保存当前结构的一帧。':'保存当前画面和下方所有快照。每个快照记录一帧。'}
  type.onchange()
  const feedback=make('div',ui,'')
  feedback.id='bd-save-status';feedback.setAttribute('role','status')
  function note(text,error=false){
    feedback.textContent=text
    feedback.classList.toggle('problem',error)
    if(error&&$('pv-panel-snapshots').hidden)msg(text)
  }
  async function run(fn){
    if(busy)return
    if(window.bioFlow?.busy)return note('请先等待本轮 Agent 完成。',true)
    busy=true;ui.inert=true;ui.setAttribute('aria-busy','true')
    note('')
    try{await fn()}catch(e){note(e.message||'保存失败',true)}
    finally{busy=false;ui.inert=false;ui.removeAttribute('aria-busy')}
  }
  make('h3',ui,'场景快照')
  const form=make('div',ui,'');form.className='pv-row'
  const title=make('input',form,'')
  title.maxLength=64;title.placeholder='快照名称（可选）';title.setAttribute('aria-label','快照名称')
  const add=makeButton(form,'bd-add-snapshot','＋ 添加',()=>run(async()=>{
    let name=title.value.trim()
    if(!name)do{name='快照 '+ ++serial}while(items.some(item=>item.name===name))
    const entry=await capture(name)
    items.push(entry);title.value=''
    drawList()
    note('快照已添加。关闭页面前请保存文件。')
  }))
  title.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();add.click()}}
  const list=make('div',ui,'')
  list.id='bd-snapshot-list'
  function drawList(){
    list.replaceChildren()
    if(!items.length)make('p',list,'添加快照后，点缩略图恢复结构、选区、标注和视角。')
    for(const [n,item] of items.entries()){
      const line=make('div',list,'');line.className='pv-row bd-snapshot'
      const restore=makeButton(line,'','',()=>run(async()=>{
        const ok=await apply(item.state)
        if(!item.snapshot&&ok)Object.assign(item,await capture(item.name),{id:item.id})
        note(ok?'已恢复快照。':'已恢复结构，部分自定义显示参数未载入。')
      }),'恢复快照')
      if(item.image){
        const img=make('img',restore,'')
        img.alt='';img.src=item.image
      }
      const name=make('span',restore,item.name)
      if(!/^快照 \d+$/.test(item.name))name.translate=false
      const more=makeButton(line,'','⋯',()=>{
        const expand=tools.hidden
        for(const menu of list.querySelectorAll('.bd-edit'))menu.hidden=true
        for(const btn of list.querySelectorAll('[aria-expanded]'))btn.setAttribute('aria-expanded','false')
        tools.hidden=!expand;more.setAttribute('aria-expanded',String(expand))
      },'管理快照')
      more.setAttribute('aria-label','管理快照');more.setAttribute('aria-expanded','false')
      const tools=make('div',list,'');tools.className='pv-row bd-edit';tools.hidden=true
      const edit=make('input',tools,'')
      edit.maxLength=64;edit.value=item.name;edit.setAttribute('aria-label','快照名称')
      const rename=()=>{if(edit.value.trim()){item.name=edit.value.trim();name.translate=false;name.textContent=item.name}else edit.value=item.name}
      edit.onchange=rename
      edit.onkeydown=e=>{
        if(e.isComposing)return
        if(e.key==='Escape')edit.value=item.name
        if(e.key==='Enter'||e.key==='Escape'){e.preventDefault();e.stopPropagation();edit.blur();more.click();more.focus()}
      }
      const shift=delta=>{items.splice(n,1);items.splice(n+delta,0,item);drawList()}
      makeButton(tools,'','↑',()=>shift(-1),'上移快照').disabled=n===0
      makeButton(tools,'','↓',()=>shift(1),'下移快照').disabled=n===items.length-1
      makeButton(tools,'','更新',()=>run(async()=>{
        items[n]=await capture(item.name)
        drawList();note('快照已更新。')
      }),'用当前画面替换此快照')
      makeButton(tools,'','删除',()=>{items.splice(n,1);drawList();note('已移除快照。')
        makeButton(feedback,'','撤销',()=>{items.splice(n,0,item);drawList();note('')})
      })
    }
  }
  drawList()
  document.addEventListener('keydown',e=>{
    if(e.defaultPrevented||e.isComposing||e.altKey||e.shiftKey||!(e.ctrlKey||e.metaKey)||e.code!=='KeyS'||
      document.querySelector('dialog[open]')||e.target.closest?.('input,textarea,[contenteditable=true]'))return
    e.preventDefault()
    if(!e.repeat)save.click()
  })
  window.bioScene={pack,read,open}
})()
