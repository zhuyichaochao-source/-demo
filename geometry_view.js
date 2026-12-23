// The editable coordinate preview is separate from source file bytes and camera
// state. A linked peer can resume the preview without replacing the user's file.
window.bioGeometry=(()=>{
  const M=window.bioMath
  const fail=text=>{throw Error(text)}
  const ok=(result,text)=>({ok:true,result,text})
  const mutations=new Set(['translate','rotate','center_coordinates','align_coordinates','undo_transform','reset_coordinates'])
  const frameIndex=()=>idx===frameSlot?frameNo:0
  const trajectoryData=()=>idx===frameSlot&&frames.length?frames:null
  const format=()=>formats[idx]||'pdb'
  const linked=()=>!!(window.links?.enabled('pymol')||window.links?.enabled('vmd')||window.links?.enabled('chimerax'))
  let slot,source,edit,original,revision=0
  function loadData(){
    const points=atoms.map(M.xyz)
    const labels=atoms.map((a,i)=>({serial:format()==='pdb'?a.serial:i+1,atom:a.atom||a.elem||'X',element:a.elem||'X',chain:a.chain||''}))
    let list=[points]
    if(source){
      // Use deposited serials, never an assumed correspondence between a
      // rendered atom index and an unfiltered PDB record (e.g. hydrogens).
      const parsed=source.map(text=>M.parse('frame.'+format(),text))
      const expected=parsed[0]
      const order=labels.map(a=>M.index(expected,a.serial))
      list=parsed.map((data,j)=>{
        if(data.frames.length!==1||data.atoms.length!==expected.atoms.length||data.atoms.some((a,k)=>{
          const b=expected.atoms[k]
          return a.serial!==b.serial||a.identity!==b.identity||a.element!==b.element
        }))fail('第 '+(j+1)+' 帧的原子身份或顺序发生变化，已停止几何计算。')
        return order.map(i=>data.frames[0][i])
      })
      if(points.some((p,i)=>p.some((x,k)=>Math.abs(x-list[frameIndex()][i][k])>1e-5)))
        fail('当前显示与轨迹文件的坐标不匹配，未猜测原子对应关系。')
    }
    original=M.dataset(labels,list,format())
    edit=M.editor(original)
  }
  function active(){
    if(slot!==idx||source!==trajectoryData())loaded()
    if(!edit)loadData()
    return edit.data
  }
  function writePoints(){
    const next=edit.data.frames[frameIndex()]
    if(!next||atoms.length!==next.length)fail('当前帧与已有预览不匹配。')
    atoms.forEach((atom,i)=>{[atom.x,atom.y,atom.z]=next[i]})
  }
  function loaded(){
    const data=trajectoryData()
    if(slot!==idx||data!==source){
      if(edit?.edits)msg('已切换结构，上一份坐标预览已结束。原文件未改动。')
      slot=idx;source=data;edit=original=null;revision++
      window.geometryUI?.changed(true)
    }else if(edit?.edits)writePoints()
  }
  function changed(){
    revision++
    const view=v.getView().slice()
    writePoints()
    first=null;lastHit=null;ruling=false;clearTips()
    v.removeAllShapes();v.removeAllLabels()
    window.analysisDesk?.clearPoint?.()
    paint();v.setView(view)
    window.geometryUI?.changed(false)
    window.recommendations?.record('coordinates')
  }
  function scopeIds(data,key,isActive){
    return M.indices(data,key,isActive?name=>window.bioSelection.ids(name):null)
  }
  function context(){
    const serials=[]
    for(const i of chosen){
      serials.push(format()==='pdb'?atoms[i].serial:i+1)
      if(serials.length===8)break
    }
    return {api:1,revision,frame:frameIndex()+1,frames:trajectoryData()?.length||1,
      name:model.options[idx].text.slice(0,130),format:format(),atoms:atoms.length,
      selected_serials:serials,
      edited:!!edit?.edits,undo_depth:edit?.depth||0,linked:linked()}
  }
  function resolve(files,name,backend){
    if(name==='current'&&backend!=='charmm')return active()
    const f=files.get(name)
    if(!f||f.kind!==(backend==='charmm'?'crd':'trajectory'))fail('没有找到指定的坐标附件，请核对文件名。')
    if(!f.geometry)f.geometry=M.parse(f.name,f.txt)
    return f.geometry
  }
  function readScope(tool,args){
    const data=active(),key=tool==='coordinates'?args[0]:args[1],ids=scopeIds(data,key,true)
    const frame=frameIndex()+1,points=ids.map(i=>data.frames[frame-1][i])
    const base={scope:key,frame,count:ids.length}
    if(tool==='coordinates'){
      const offset=args[1]
      if(!Number.isInteger(offset)||offset<0||offset>=ids.length)fail('坐标分页起点超出范围，从 0 开始。')
      const rows=ids.slice(offset,offset+12).map((i,k)=>({serial:data.atoms[i].serial,xyz:points[k+offset].map(M.precision)}))
      const centroid=M.center(points).map(M.precision)
      const result={...base,unit:'Å',centroid,atoms:rows,next_offset:offset+rows.length<ids.length?offset+rows.length:null}
      const text='第 '+frame+' 帧 · '+ids.length+' 个原子，几何中心 '+M.display(centroid)+' Å\n'+
        rows.map(r=>'#'+r.serial+' '+M.display(r.xyz)).join('　')+(result.next_offset!=null?' …':'')
      return ok(result,text)
    }
    const metric=args[0]
    if(['rmsd','raw_rmsd'].includes(metric))fail('RMSD 需要参考帧，请使用轨迹分析。')
    const value=M.precision(M.measure(metric,points)),unit=M.unitOf(metric)
    return ok({...base,metric,value,unit},'第 '+frame+' 帧 · '+M.labels[metric]+' '+value+' '+unit)
  }
  function mutate(tool,args){
    if(linked()&&!['undo_transform','reset_coordinates'].includes(tool))fail('请先停止网页与桌面视图的同步，再编辑独立预览。')
    if(timer)stop()
    const data=active()
    if(tool==='reset_coordinates'||tool==='undo_transform'){
      if(!edit.edits)fail('当前没有坐标变换记录。')
      if(tool==='reset_coordinates')edit.reset()
      else edit.rollback()
      changed()
      return ok({revision,edited:!!edit.edits,undo_depth:edit.depth},
        tool==='reset_coordinates'?'已恢复原始坐标。':'已撤销上次坐标变换。')
    }
    const [key,a,b,c]=args,range=args.at(-1),ids=scopeIds(data,key,true)
    const frame=frameIndex()+1,centroid=()=>M.center(ids.map(i=>data.frames[frame-1][i])).map(M.precision)
    const before=centroid()
    if(tool==='align_coordinates'){
      if(data.frames.length<2)fail('请先载入多帧轨迹。')
      if(range==='current'&&a===frame)fail('已在参考帧，请选择另一帧或对所有帧操作。')
    }
    const count=edit.change(tool,ids,tool==='align_coordinates'?[a]:[a,b,c],frame,range)
    changed()
    const after=centroid()
    const r={scope:key,atoms:ids.length,frame,range,frames:count,unit:'Å',before,after,revision}
    let value
    if(tool==='rotate')value='绕 '+a+' 轴旋转 '+b+'°，中心 '+c
    else if(tool==='align_coordinates'){
      value='将指定原子刚体叠合到第 '+a+' 帧'
      r.reference=a
    }else if(tool==='center_coordinates')value='将几何中心移至 '+M.display([a,b,c])+' Å'
    else value='平移 '+M.display([a,b,c])+' Å'
    return ok(r,'已在网页预览中'+value+' · '+ids.length+' 个原子 × '+count+' 帧。第 '+frame+' 帧几何中心 '+M.display(before)+' → '+M.display(after)+' Å。')
  }
  function rmsf(files,[source,scope,start,end,ref]){
    const data=resolve(files,source,'vmd'),ids=scopeIds(data,scope,source==='current')
    return {source,scope,...M.fluctuations(data,ids,start,end,ref)}
  }
  function perform(files,backend,{tool,args}){
    if(backend==='pymol'){
      if(mutations.has(tool))return mutate(tool,args)
      if(tool==='coordinates'||tool==='measure_geometry')return readScope(tool,args)
      if(tool==='turn'){
        const [axis,angle]=args
        if(!['x','y','z'].includes(axis)||!Number.isFinite(angle)||Math.abs(angle)>360000)fail('请指定 x、y 或 z 轴及有效视角角度。')
        rotate(false);v.rotate(angle,axis);v.render()
        return ok({axis,angle},'已将视角绕 '+axis+' 轴转动 '+angle+'°，原子坐标保持不变。')
      }
    }
    if(backend==='vmd'&&tool==='atom_rmsf'){
      const r=rmsf(files,args),offset=args[5]
      if(!Number.isInteger(offset)||offset<0||offset>=r.count)fail('RMSF 分页起点超出范围，从 0 开始。')
      const result={...r,atoms:r.atoms.slice(offset,offset+48),next_offset:offset+48<r.count?offset+48:null}
      return ok(result,r.source+' · 第 '+r.start+'–'+r.end+' 帧，'+(r.aligned?'叠合到第 '+r.reference+' 帧后':'未叠合')+
        '逐原子 RMSF · 均值 '+r.mean+' Å，最小 #'+r.min_serial+' '+r.min+' Å，最大 #'+r.max_serial+' '+r.max+' Å。')
    }
    if(backend==='vmd'&&tool==='trajectory_stats'){
      const [sourceName,metric,key,start,end,ref]=args
      const data=resolve(files,sourceName,backend),ids=scopeIds(data,key,sourceName==='current')
      const result={source:sourceName,scope:key,...M.series(data,metric,ids,start,end,ref)}
      return ok(result,sourceName+' · '+M.summary(result))
    }
    if(!M.classic[backend]?.includes(tool))return
    const data=resolve(files,args[0],backend)
    if(args[0]!=='current'&&data.frames.length>1&&['atom_xyz','atom_pair_distance','preview_translate'].includes(tool))
      fail('多帧文件需要明确帧号，请使用 frame_xyz 或 pdb_distance。')
    return M.legacy(data,tool,args,args[0]==='current'?frameIndex()+1:1)
  }
  function download(kind){
    const data=active()
    if(kind==='pdb'&&format()!=='pdb')fail('仅原始 PDB 可以另存为 PDB。')
    const text=kind==='pdb'?M.toPDB(data,source||[samples[idx]]):M.toXYZ(data)
    saveFile(new Blob([text],{type:'text/plain'}),'BioDesk-coordinates.'+kind)
  }
  function displacement(i){
    if(!edit||!source)return null
    return +M.measure('raw_rmsd',edit.data.frames[i],edit.data.frames[0]).toFixed(3)
  }
  function syncCoords(){
    // A desktop joining later receives source frames, never local previews.
    return atoms.map((a,i)=>[a.serial,...(edit?.edits?original.frames[frameIndex()][i]:M.xyz(a))])
  }
  loaded()
  function endpoints(key){
    const data=active()
    return scopeIds(data,key,true).map(i=>atoms[i])
  }
  function resume(frames){
    if(!frames&&!edit?.edits)return
    active()
    if(frames)edit.restore(frames)
    else edit.reset()
    changed()
  }
  return {context,loaded,perform,rmsf,download,displacement,syncCoords,endpoints,resume,
    share:()=>edit?.edits?edit.data.frames:null,
    get revision(){return revision},get dirty(){return !!edit?.edits}}
})()
