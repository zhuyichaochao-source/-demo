// BioDesk host. Viewer objects and file contents stay in this page.
window.bioFlow = (() => {
  const names = {workspace:'BioDesk',pymol:'PyMOL',chimerax:'ChimeraX',vmd:'VMD',namd:'NAMD',gromacs:'GROMACS',
    charmm:'CHARMM',openbabel:'Open Babel',openmm:'OpenMM',blast:'BLAST+'}
  const captions = {structure_style:'切换结构样式',structure_color:'结构配色',structure_animation:'结构动画',structure_move:'移动显示位置',structure_action:'调整结构显示',cross_table_page:'跨表翻页',cross_table:'跨表匹配',player_distance:'独立回放测距',panel:'打开面板',reset_view:'重置镜头',open_app:'打开软件',file_guide:'读取文件说明',cx_status:'读取 ChimeraX 场景',cx_pick:'按序号选择',cx_clear:'清除选择',cx_style:'切换显示方式',
    cx_show_as:'选区球棍',cx_color:'指定范围染色',cx_focus:'调整镜头',cx_frame:'定位帧',cx_image:'渲染快照',cx_distance:'两原子测距',cx_pair:'按序号测距',
    cx_selection:'发送网页选区',cx_receive:'取回选区',center_coordinates:'移动几何中心',align_coordinates:'叠合坐标',atom_rmsf:'逐原子 RMSF',coordinates:'读取坐标',measure_geometry:'几何测量',translate:'平移原子',rotate:'旋转原子',turn:'转动视角',
    undo_transform:'撤销变换',reset_coordinates:'恢复原坐标',trajectory_stats:'逐帧分析',atom_xyz:'原子坐标',
    atom_pair_distance:'原子间距',pdb_distance:'指定帧间距',preview_translate:'位移试算',frames:'轨迹帧数',
    frame_xyz:'指定帧坐标',distance:'轨迹间距',span_last_angstrom:'末帧间距',first_to_last_dx_angstrom:'首末位移',
    peak_x_frame:'X 峰值帧',rightmost_marker:'最右标记',atom_count:'坐标卡计数',card_distance:'坐标卡间距',
    x_at_index:'读取 X',y_at_index:'读取 Y',z_at_index:'读取 Z',max_x_index:'最右原子',
    centroid_x_angstrom:'几何中心 X',centroid_y_angstrom:'几何中心 Y',centroid_z_angstrom:'几何中心 Z',
    count_atoms:'统计原子',show_as:'局部显示',hide:'隐藏选区',show:'取消隐藏',label:'标注原子',
    operation_history:'回读操作记录',player_info:'读取独立回放',player_frame:'定位独立回放',player_control:'控制独立回放',
    run_simulation:'提交氩原子模拟',simulation_status:'检查模拟进度',replay_simulation:'回放最近模拟',
    save_selection:'保存选区',restore_selection:'恢复选区',drop_selection:'移除选区名称',undo_color:'撤销染色',
    frame_at_time:'按时间查帧',interval_mean_kelvin:'区间平均温度',last_complete_step:'最后完整步号',
    particles:'粒子总数',total_mass_da:'粒子总质量',zero_mass_particles:'零质量粒子数',particle_mass_da:'粒子质量',
    value_at_step:'按步读取',total_at_step:'按步读取 TOTAL',min_total_step:'TOTAL 最低步号',last_step:'末步',
    last_temp_kelvin:'末温',delta_total_kcal_mol:'TOTAL 首末差',frame_at_step:'按步查帧',step_at_frame:'按帧查步',
    density_at_frame:'按帧查密度',temp_at_frame:'按帧查温度',peak_frame:'温峰帧号',average_kelvin:'平均温度',
    peak_kelvin:'最高温度',elapsed_ps:'首末时间间隔',column_stats:'统计整列',range_stats:'区间统计',lookup:'按列精确查询',curve_peak:'曲线峰值定位',curve_point:'读取曲线点',blastp:'本机 BLASTP 比对',desktop:'打开桌面窗口',scene:'读取当前结构',load_sample:'载入示例',color:'局部染色',view:'调整显示',
    measure:'原子测距',first_ca:'首个 Cα 测距',selected_distance:'选区测距',focus:'聚焦',table:'读取列名',
    at_time:'精确查值',peak_step:'定位峰值',trajectory:'检查轨迹',frame:'定位帧',
    playback:'控制播放',native:'调用本机程序',hits:'读取命中表',records:'统计记录',
    card_atom:'查看坐标卡',mass:'读取粒子质量'}
  const fileMode = location.protocol==='file:'
  const files = new Map()
  let enabled=!fileMode, busy=false, cancelled=false, job='', follow=null
  const fail = text => {throw Error(text)}
  const ok = (result,text) => ({ok:true,result,text})
  const fileLines = s => s.replaceAll('\r\n','\n').replaceAll('\r','\n').split('\n')
  const lineSplit = s => fileLines(s).map(x=>x.trim()).filter(Boolean)
  function tableFields(line){
    if(line.includes(','))return line.split(',').map(x=>x.trim())
    const fields=[]
    let word=''
    for(const char of line){
      if(char.trim())word+=char
      else if(word){fields.push(word);word=''}
    }
    if(word)fields.push(word)
    return fields
  }
  const nameOf = () => model.options[idx].text.slice(0,130)
  // Limit identity evidence to structured PDB fields. Do not copy coordinates,
  // author lists or free-form remarks into the model request.
  const headerLimit=32768
  const endOfAnnotations=new Set(['SOURCE','KEYWDS','EXPDTA','REVDAT','SEQRES','MODEL','ATOM','HETATM','END'])
  // Only real imports register their filename. A generated result can have
  // any label in the model selector, including one that looks like a file.
  const pdbSources=new WeakMap()
  const basename=name=>typeof name==='string'?name.split('\\').pop().split('/').pop():undefined
  function bindPdbSource(slot,source){
    const option=model.options[slot]
    if(!option)return
    pdbSources.delete(option)
    if((formats[slot]||'pdb')!=='pdb'||!source)return
    const name=basename(source.name)
    const info=source.info
    // Synchronized workspaces can only contribute the same short fields.
    const record={}
    if(name&&name.length<=160)record.name=name
    if(info&&slot===frameSlot){
      const fields={}
      for(const [key,limit] of [['entry',4],['title',160],['molecule',100]]){
        const value=info[key]
        if(typeof value==='string'&&value){
          fields[key]=value.slice(0,limit)
          if(value.length>limit)fields.truncated=true
        }
      }
      if(info.truncated===true)fields.truncated=true
      if(Object.keys(fields).length)record.info=fields
    }
    if(record.name||record.info)pdbSources.set(option,record)
  }
  function pdbInfo(text,more=false){
    if(typeof text!=='string'||!text)return
    const title=[],compound=[]
    let entry='',cut=more||text.length>headerLimit
    for(const line of text.slice(0,headerLimit).replace(/^\uFEFF/,'').split(/\r\n?|\n/)){
      const record=line.slice(0,6).trim()
      if(endOfAnnotations.has(record)){cut=false;break}
      if(record==='HEADER')entry=line.slice(62,66).trim()
      if(record==='TITLE')title.push(line.slice(10,80).trim())
      if(record==='COMPND')compound.push(line.slice(10,80).trim())
    }
    const t=title.join(' ')
    const m=compound.join(' ').split(';').map(x=>x.trim()).filter(x=>x.startsWith('MOLECULE:'))
      .map(x=>x.slice(9).trim()).filter(Boolean).join(' / ')
    if(!entry&&!m&&!t&&!cut)return
    return {entry:entry||undefined,title:t.slice(0,160)||undefined,molecule:m.slice(0,100)||undefined,
      truncated:cut||t.length>160||m.length>100||undefined}
  }
  // Walk from this structure to its own imported file, never by name or order.
  function referenceFile(transforms,ref){
    let node=transforms?.get(ref)
    for(let i=0;node&&i<40;i++){
      if(node.transformer==='ms-plugin.read-file'){
        const asset=node.params?.file
        const f=asset?.file||asset
        if(f instanceof File)return f
        break
      }
      if(node.parent===node.ref)break
      node=transforms.get(node.parent)
    }
  }
  async function addFileEvidence(scene){
    const rows=scene.viewer?.structures
    if(!rows?.length)return
    const renderer=window.bioRenderer, original=current, slot=idx, source=samples[idx], before=referenceStamp()
    const refs=rows.map(row=>renderer.structureRef?.(row.id))
    let transforms
    if(rows.some(row=>row.id!=='main')){
      try{
        const tree=renderer.captureState().snapshot.data.tree
        transforms=new Map(tree.transforms.map(node=>[node.ref,node]))
      }catch{ /* The source cannot be established from this scene. */ }
    }
    // Leave space for verification and the host's 6000-character receipt limit.
    let remaining=5200-JSON.stringify(scene).length
    for(const [i,row] of rows.entries()){
      let info,filename
      if(row.id==='main'){
        const imported=pdbSources.get(model.options[slot])
        filename=imported?.name
        if(['pdb','ent','brk'].includes((formats[slot]||'pdb').toLowerCase()))
          info=imported?.info||pdbInfo(source)
      }else{
        const f=referenceFile(transforms,refs[i])
        filename=f?.name
        if(f&&['pdb','ent','brk'].includes(f.name.split('.').pop().toLowerCase())){
          try{info=pdbInfo(await f.slice(0,headerLimit).text(),f.size>headerLimit)}catch{}
        }
      }
      const base=basename(filename)
      for(const [key,value] of [['pdb_info',info],['source_file',base]]){
        if(!value)continue
        const size=JSON.stringify(value).length+key.length+4
        if(size<=remaining&&(key!=='source_file'||value.length<=160)){
          row[key]=value
          remaining-=size
        }else scene.viewer.annotations_truncated=true
      }
    }
    if(current!==original||slot!==idx||samples[slot]!==source||before!==referenceStamp()||
       rows.some((r,i)=>renderer.structureRef?.(r.id)!==refs[i]))
      fail('读取期间结构已变化，请重新核对当前文件。')
  }
  const appearanceTools={structure_style:'style',structure_color:'color',structure_animation:'animation'}
  const referenceTools=new Set(['structure_move','structure_action',...Object.keys(appearanceTools)])
  const referenceRows=()=>window.bioRenderer?.referenceState?.().structures||[]
  const referenceTarget=()=>window.viewerLayout?.comparison?.target
  // Read the real scene again before an AI operation, including references
  // imported, removed or repositioned while the provider was responding.
  function referenceStamp(){
    const rows=referenceRows()
    return rows.length?JSON.stringify([referenceTarget(),rows.map(r=>[r.id,r.name,r.label,r.visible,r.center,r.offset,r.type,r.color,r.animation,r.spinning])]):''
  }
  const compactRows=rows=>rows.map(({id,name,custom,label,visible,center,offset,type,color,animation,spinning,polymer})=>({
    id,name,custom,type,color,animation,spinning,polymer,label:label.slice(0,72),visible,center:center.map(n=>+n.toFixed(4)),offset:offset.map(n=>+n.toFixed(4))
  }))
  function viewerContext(summary=false){
    const renderer=window.bioRenderer
    if(!renderer)return
    const tree=renderer.treeStatus?.(),camera=renderer.getView?.()
    const rows=referenceRows()
    const structures=compactRows(rows)
    const target=referenceTarget()||rows[0]?.id
    const detail={structures}
    // Only the UI uses joined IDs. Each tool call still resolves to one
    // stable ID or all, with its own scene check and verified receipt.
    if(target?.includes(',')){
      const ids=new Set(target.split(','))
      const selected=structures.filter(row=>ids.has(row.id)).map(row=>row.id)
      if(selected.length<2||selected.length>=structures.length||selected.join(',')!==target)
        fail('结构已变化，请重新操作。')
      detail.active_targets=selected
    }else detail.active_target=target
    if(summary&&structures.length>12){
      detail.total=structures.length
      detail.truncated=true
      // Reserve room for each selected row while retaining the scene order.
      const selected=new Set(detail.active_targets||[target])
      const remaining=12-structures.filter(row=>selected.has(row.id)).length
      let others=0
      detail.structures=structures.filter(row=>selected.has(row.id)||++others<=remaining).slice(0,12)
    }
    return {layout:'full',main_structure:nameOf(),
      ...(rows.length?detail:{}),main_type:tree?.mainType??tree?.type??'',
      selected:chosen.size,camera:camera?.length===8&&camera.every(Number.isFinite)?Array.from(camera):undefined}
  }
  const scope=()=>JSON.stringify([projectID,idx,provider.value,provider.value==='rules'?'':selectedModel(),provider.value==='local'?$('port').value:''])
  const currentScope=()=>scope()+'/'+frameNo
  const memory=window.deskActivity
  const stamp=()=>JSON.stringify([currentScope(),referenceStamp(),window.bioGeometry?.revision,window.bioSelection.context().revision,fileRevision,$('stepPs').value,window.analysisDesk.context().curve?.point,memory?.stamp()])
  const geometryStamp=({tool,args},source=files)=>{
    const viewer=window.bioGeometry
    if(!viewer)return null
    if(args[0]!=='current')return source.get(args[0])?.version
    const key=tool==='atom_rmsf'?args[1]:tool==='trajectory_stats'?args[2]:''
    const mutable=['selected','previous'].includes(key)||key.startsWith('@')
    return JSON.stringify([viewer.revision,mutable?window.bioSelection.context().revision:null])
  }
  const journal=window.createDeskSession({scope,stamp,geometryStamp,run:(q,timing,confirmed)=>start(q,false,false,timing,confirmed),clearFollow:()=>{follow=null}})
  function followDetails(query,asked,event,previous){
    const details={query,asked,fields:event.fields||[]}
    if(event.proposal)details.proposal=event.proposal
    if(previous){
      // Only the latest question can carry a proposal. Preserve literal
      // exchanges for the model, never an earlier click or executable intent.
      const {query,asked,fields}=previous
      const dialogue=[...(previous.dialogue||[]),{query,asked,fields}]
      details.dialogue=dialogue
      details.earlier=[...(previous.earlier||[]),query].slice(-3)
      // Keep the initial goal and the newest questions within the host's
      // 12,000-character budget. Reserve space for the optional button flag.
      while(dialogue.length>1&&(dialogue.length>8||JSON.stringify(details).length>11980))dialogue.splice(1,1)
      while(details.earlier.length&&JSON.stringify(details).length>11980)details.earlier.shift()
    }
    if(JSON.stringify(details).length>11980)fail('追问内容过长，请重新发送完整指令。')
    return details
  }
  const validFollow=prior=>prior&&prior.scope===currentScope()&&(!prior.stamp||prior.stamp===stamp())
  const note = () => {
    if(fileMode) $('note').textContent='离线查看 · 启动本机服务后可运行科研工作流'
    else if(provider.value==='cloud') $('note').textContent=enabled
      ? '云端接收指令、近期对话与工作区摘要，可回读回执。附件和场景查询可含 PDB 编号、标题和分子名。操作记忆可在历史中关闭。'
      : '云端接收指令 · 不上传结构文件'
    else $('note').textContent=provider.value==='rules'?'手动操作 · 发送指令前请选择模型':'本地模型 · 指令和工作区摘要会发往所选接口'
  }

  const parseTable=(...args)=>window.bioTables.parseTable(...args)
  let activeFile=null, fileRevision=0

  function include(name,txt,source){
    if(!enabled||busy)return
    const ext=name.split('.').pop().toLowerCase()
    let backend=({xyz:'vmd',pdb:'vmd',ent:'vmd',xvg:'gromacs',xml:'openmm',csv:'openmm',crd:'charmm',sdf:'openbabel',tsv:'blast',m8:'blast'})[ext]
    if(!backend){
      const lines=lineSplit(txt)
      if(lines.some(line=>line.startsWith('ETITLE:')))backend='namd'
      else if(lines.some(line=>line.startsWith('DYNA>')))backend='charmm'
      else if(source==='BLAST+')backend='blast'
    }
    if(!backend)fail('无法判断 '+name+' 的格式，请使用带表头的日志或指定格式的文件。')
    if(files.size>=8&&!files.has(name))fail('最多保留 8 个附件，请先移除不用的文件。')
    if(files.get(name)?.txt===txt)return
    if(name.length>160||files.has(name))fail('附件名过长或重复，请先移除同名文件。')
    const kind=backend==='vmd'?'trajectory':['xml','crd','sdf'].includes(ext)?ext:'table'
    const f={name,backend,kind,txt}
    if(ext==='pdb'||ext==='ent')f.pdb_info=pdbInfo(txt)
    if(kind==='trajectory')f.geometry=window.bioMath.parse(name,txt)
    else if(kind==='table'&&backend!=='blast')Object.assign(f,parseTable(name,txt,backend))
    else if(backend==='blast'){
      f.hits=lineSplit(txt).filter(l=>!l.startsWith('#')).map(l=>l.split('\t'))
      if(!f.hits.length||f.hits.some(r=>r.length!==12||!r.slice(2).every(x=>x!==''&&Number.isFinite(+x))))fail('需要标准 12 列 BLAST TSV。')
    }
    f.version=++fileRevision;files.set(name,f);chips();window.geometryUI?.choices();window.recommendations?.record('attach')
    memory?.add('attach',{detail:name,version:f.version})
  }
  function chips(){
    $('chips').replaceChildren()
    for(const [name,f] of files){
      const item=make('span',$('chips'),'');item.className='fileEntry'
      const chip=make('button',item,name,()=>{
        if(busy)return
        activeFile=activeFile===name?null:name;fileRevision++;chips()
        if(activeFile)memory?.add('file',{detail:name,version:f.version})
        window.recommendations?.record('file')
      })
      chip.title=names[f.backend]+' · 点击切换当前附件'+(f.warning?' · '+f.warning:'')
      chip.setAttribute('aria-pressed',String(activeFile===name))
      if(f.geometry)chip.title+=' · '+f.geometry.frames.length+' 帧，'+f.geometry.atoms.length+' 个原子'
      const del=make('button',item,'×',()=>{
        if(busy)return
        if(name===activeFile)activeFile=null
        files.delete(name);fileRevision++;window.geometryUI?.removed(name);chips();window.recommendations?.record('file')
        memory?.add('detach',{detail:name,version:f.version})
      })
      del.setAttribute('aria-label','移除 '+name)
    }
  }
  $('attach').onclick=()=>$('attachments').click()
  $('attachments').onchange=async e=>{
    const attachments=[...e.target.files];e.target.value=''
    for(const file of attachments){
      try{
        if(file.size>3000000)fail('附件上限为每份 3 MB。')
        include(file.name,await file.text())
      }catch(err){msg(err.message)}
    }
  }

  function readEvidence(source,b,tool,args){
    const [id,key,field]=args, f=source.get(id)
    if(!f||f.backend!==b)fail('当前后端没有此附件，请检查文件名。')
    if(tool==='hits'&&f.hits){
      const best=f.hits.reduce((a,c)=>+a[11]>=+c[11]?a:c)
      return ok({file:id,count:f.hits.length,query:best[0],target:best[1],bitscore:+best[11]},id+' · '+f.hits.length+' 条命中，最高分 '+best[11])
    }
    if(['mass','particle_mass_da','particles','total_mass_da','zero_mass_particles'].includes(tool)&&f.kind==='xml'){
      if(f.txt.toUpperCase().includes('<!DOCTYPE'))fail('不支持包含 DTD 的 XML。')
      const doc=new DOMParser().parseFromString(f.txt,'application/xml')
      if(doc.documentElement.nodeName!=='System')fail('需要 OpenMM System XML。')
      const particles=doc.querySelectorAll('System > Particles > Particle')
      const count=particles.length
      if(!count||doc.querySelectorAll('System > Particles').length!==1)fail('需要一份包含显式粒子的 System XML。')
      if(tool==='particles')return ok(count,id+' · 共 '+count+' 个粒子')
      function mass(node){
        const value=node?.getAttribute('mass')?.trim()
        if(!value||value.startsWith('-')||!Number.isFinite(Number(value))||
           [...value].some(char=>!'+-0123456789.eE'.includes(char)))
          fail('粒子不存在或质量无效。')
        return +value
      }
      if(tool==='total_mass_da'||tool==='zero_mass_particles'){
        let total=0,zero=0
        for(const node of particles){
          const value=mass(node)
          total+=value
          if(value===0)zero++
        }
        if(tool==='zero_mass_particles')return ok(zero,id+' · 零质量粒子 '+zero+' 个')
        if(!Number.isFinite(total))fail('质量总和超出数值范围。')
        return ok(total,id+' · '+count+' 个粒子的质量总和 '+Number(total.toPrecision(12))+' Da')
      }
      const value=mass(particles[key])
      return ok(tool==='mass'?{file:id,index:key,mass_Da:value,count}:value,id+' · 粒子 '+key+'，'+value+' Da')
    }
    if(tool==='card_atom'&&f.kind==='crd'){
      const row=lineSplit(f.txt).filter(l=>!l.startsWith('*')).slice(1).map(tableFields).find(r=>+r[0]===key)
      if(!row||row.length<9)fail('未找到标准坐标卡记录。')
      return ok({file:id,atom:key,segment:row[7],residue:row[8],name:row[3]},id+' · '+row[7]+' / '+row[8]+' / '+row[3])
    }
    if(tool==='records'&&f.kind==='sdf'){
      // V2000 allows empty header rows. Count physical lines between separators.
      const lines=fileLines(f.txt)
      let records=0,counts='',start=0,nonempty=false
      for(let i=0;i<=lines.length;i++){
        if(i<lines.length&&lines[i].trimEnd()!=='$$$$'){
          if(lines[i].trim())nonempty=true
          continue
        }
        if(nonempty){
          if(records===0&&i-start>=4)counts=lines[start+3]
          records++
        }
        start=i+1;nonempty=false
      }
      if(!counts.includes('V2000'))fail('此处仅读取 V2000 SDF。')
      const a=parseInt(counts.slice(0,3)),bonds=parseInt(counts.slice(3,6))
      if(!Number.isInteger(a)||!Number.isInteger(bonds))fail('SDF 计数行无效。')
      return ok({file:id,records,atoms:a,bonds},id+' · '+records+' 条，首条 '+a+' 个原子、'+bonds+' 个键')
    }
    return window.bioTables.read(f,tool,args)
  }

  function latestSummary(){
    const f=[...files.values()].reverse().find(f=>f.kind==='table'||f.kind==='sdf')
    if(!f)fail('当前没有可读取的表格或 SDF 附件。')
    return readEvidence(files,f.backend,f.backend==='blast'?'hits':f.kind==='sdf'?'records':'table',[f.name]).text
  }
  function targetIds(key){
    const ids=key==='selected'?[...chosen]:key==='all'?indices(atoms):chains.get(key)
    if(!ids?.length)fail('选区为空或指定链不存在。当前链为 '+[...chains.keys()].join('、'))
    return [...ids]
  }
  function findAtom(chain,resi,name){
    const hits=atoms.filter(a=>a.chain===chain&&a.resi===resi&&a.atom===name)
    if(hits.length!==1)fail(chain+' / '+resi+' / '+name+' 匹配到 '+hits.length+' 个原子，需要唯一匹配。')
    return hits[0]
  }
  async function viewer(tool,args){
    const extra=window.bioSelection?.perform(tool,args)
    if(extra)return extra
    const [key,value]=args
    const scene=()=>({structure:nameOf(),viewer:viewerContext(true),selection:window.bioSelection?.context(),chains:Object.fromEntries([...chains].map(([k,ids])=>[k,ids.length])),
      atoms:atoms.length,residues:residues.size,selected:chosen.size,...quickStyleState(),frame:frames.length&&idx===frameSlot?frameNo+1:null})
    if(tool==='scene'||tool==='load_sample'){
      if(tool==='load_sample'){
        if(!['two_chains','1CRN'].includes(key))fail('未知样例。')
        load(key==='two_chains'?1:0)
      }
      const target=current
      await window.bioRenderer?.ready?.()
      if(current!==target)fail('结构已切换，请重新读取场景。')
      const r=scene()
      if(tool==='scene')await addFileEvidence(r)
      return ok(r,r.structure+' · '+r.atoms+' 个原子，'+r.residues+' 个残基，选中 '+r.selected+' 个原子 · '+quickStyleText(r))
    }
    if(tool==='color'||tool==='focus'){
      const ids=window.bioSelection?.ids(key)??targetIds(key)
      if(tool==='color'){
        if(!Object.hasOwn(colors,value))fail('请选择色板中已有的颜色。')
        const keep=key.startsWith('serial:')||key.startsWith('#')&&chosen.size>0&&(chosen.size!==ids.length||!ids.every(i=>chosen.has(i)))
        dye(ids,colors[value],keep)
        if(!ids.every(i=>dyes.get(i)===colors[value]))fail('未能将颜色应用到整个选区。')
      }else focusOn(ids)
      const label=key.startsWith('serial:')?'原子 '+key.slice(7):key.startsWith('#')?'操作 '+key:
        key==='selected'?'点选':key==='all'?'全部':key==='previous'?'上一选区':key.startsWith('@')?key:key+' 链'
      return ok({scope:key,count:ids.length,color:value},label+' · '+ids.length+' 个原子'+(value?'已染成'+value+'色':'已聚焦'))
    }
    if(tool==='measure'||tool==='selected_distance'||tool==='first_ca'){
      if(tool==='selected_distance'&&chosen.size!==2)fail('请恰好选择两个原子。')
      const [a,b]=tool==='selected_distance'?[...chosen].map(i=>atoms[i]):
        tool==='first_ca'?['A','B'].map(chain=>atoms.find(a=>a.chain===chain&&a.atom==='CA')):
        [findAtom(...args.slice(0,3)),findAtom(...args.slice(3))]
      if(!a||!b)fail('当前结构缺少 A 链或 B 链的 Cα。')
      if(a===b)fail('需要两个不同的原子。')
      const label=distance(a,b,false)
      return ok({structure:nameOf(),endpoints:[ident(a),ident(b)],value:Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z),unit:'Å'},ident(a)+' ↔ '+ident(b)+' · '+label)
    }
    if(tool==='view'){
      const preset=quickStylePreset(key)
      if(preset){
        const state=await applyStylePreset(preset,true)
        return ok({action:preset.action,...state,rotating:spin},quickStyleText(state))
      }else if(key==='放大'||key==='缩小')v.zoom(key==='放大'?1.3:1/1.3)
      else if(key==='开始旋转'||key==='停止旋转')rotate(key==='开始旋转')
      else if(key==='清除选择')clearPick()
      else if(key==='默认配色'){tint='';dyes.clear();historyColors.length=0;paint();window.recommendations?.record('colors')}
      else if(key==='重置')load(idx)
      else if(key==='显示全部')showAllAtoms()
      else fail('不支持的视图操作。')
      return ok({action:key,...quickStyleState(),rotating:spin},'已执行「'+key+'」')
    }
    fail('当前视图未提供此操作。')
  }
  // The VS Code Webview sandbox can suppress window.confirm. Only the
  // affirmative button in a displayed HTML dialog may submit a simulation.
  let stopReview=null
  async function reviewSimulation(name,steps,temperature){
    const block=()=>fail('当前窗口无法显示模拟确认框，未提交任务。')
    if(!document.body||!document.createElement)block()
    const dialog=document.createElement('dialog')
    if(typeof dialog.showModal!=='function'||typeof dialog.close!=='function')block()
    dialog.id='simulationReview'
    dialog.setAttribute('aria-labelledby','simulationReviewTitle')
    make('h3',dialog,'确认提交内置氩原子模拟？').id='simulationReviewTitle'
    make('p',dialog,'引擎　'+name)
    make('p',dialog,'步数　'+steps)
    make('p',dialog,'目标温度　'+temperature+' K')
    const controls=make('div',dialog,'')
    controls.className='row'
    const reject=make('button',controls,'取消'),approve=make('button',controls,'确认提交')
    reject.autofocus=true
    const state=stamp()
    let timer
    document.body.append(dialog)
    try{
      dialog.showModal()
      if(!dialog.open)block()
      const accepted=await new Promise(resolve=>{
        stopReview=()=>resolve(false)
        dialog.oncancel=dialog.onclose=reject.onclick=stopReview
        approve.onclick=()=>resolve(dialog.open)
        // Leave time to return the refusal to the host before its receipt timeout.
        timer=window.setTimeout(stopReview,90000)
      })
      if(!accepted||cancelled)fail('模拟未获确认，未提交任务。')
      if(state!==stamp())fail('工作区已变化，未提交模拟任务。')
    }finally{
      stopReview=null
      window.clearTimeout(timer)
      if(dialog.open)dialog.close()
      dialog.remove()
    }
  }
  // Use the UI's own action handlers, then check the mounted target/tab.
  // Opening a panel does not imply any work inside it has been performed.
  const visible=id=>!!$(id)?.getClientRects().length
  const pressed=id=>visible(id)&&$(id).getAttribute('aria-pressed')==='true'
  const modal=id=>$(id)?.open&&visible(id)
  const mdTab=page=>[()=>window.mdStudio.show(page),()=>modal('mdStudio')&&pressed('md'+page+'Tab')]
  const nativeTab=[id=>{window.viewerLayout.closePane();return window.bioRenderer.openTab(id)},
                   id=>window.bioRenderer.tabVisible(id)]
  const sidePane=[id=>window.viewerLayout.openPane(id),id=>visible(id==='tools'?'pv-extra-tools':'pv-panel-'+id)]
  const panelActions={
    viewer_home:nativeTab,state_tree:nativeTab,viewer_snapshots:nativeTab,viewer_settings:nativeTab,viewer_help:nativeTab,
    volseg:[()=>{window.viewerLayout.closePane();return window.bioRenderer.showVolseg()},
            ()=>window.bioRenderer.tabVisible('viewer_home')],
    tools:sidePane,snapshots:sidePane,reference:sidePane,
    data:[()=>window.bioData.open(),()=>modal('dataDesk')],
    geometry:[()=>window.geometryUI.open(0),()=>pressed('geomTransform')],
    trajectory:[()=>window.geometryUI.open(2),()=>pressed('geomSeries')],
    connections:[()=>window.links.openSettings(),()=>modal('connections')],
    apps:mdTab('Apps'),simulation:mdTab('Run'),replay:mdTab('Replay'),
    history:[()=>{journal.show(false);window.deskActivity?.show(false)},()=>modal('historyPanel')&&pressed('turnTab')],
    activity:[()=>journal.show(true),()=>modal('historyPanel')&&pressed('operationTab')],
    examples:[()=>window.sampleDesk.show(),()=>modal('sampleDesk')],
    search_results:[()=>{
      const data=window.bioBlast.latest()
      if(!data)fail('当前没有可查看的比对结果。')
      window.bioBlast.show(data)
    },()=>visible('blastReport')]
  }
  async function perform(source,b,{tool,args}){
    if(b==='workspace'){
      if(referenceTools.has(tool)){
        const [target,...values]=args
        if(target!=='all'&&!referenceRows().some(row=>row.id===target))fail('结构已变化，请重新操作。')
        const action=appearanceTools[tool]||(tool==='structure_move'?'move':values[0])
        const parameters=tool==='structure_action'?[]:values
        const panel=window.viewerLayout.comparison
        const state=await panel.run(target,action,parameters)
        const rows=compactRows(state.structures.filter(row=>target==='all'||target===row.id))
        // Verify every structure locally. Keep large folder import receipts
        // within the workflow transport limit even with long file names.
        const detail=rows.length>14?{structures:rows.slice(0,14),total:rows.length,truncated:true}:{structures:rows}
        return ok({target,action,...detail,...(action==='move'?{delta:values,unit:'Å'}:appearanceTools[tool]?{value:values[0]}:{})},
          'Mol* · '+(target==='all'?'全部结构':rows[0]?.name||target)+' · '+action+(action==='move'?' ('+values.join(', ')+') Å':appearanceTools[tool]?' · '+values[0]:''))
      }
      if(tool==='cross_table_page')return window.bioData.join(source,args.slice(0,7),args[7])
      if(tool==='cross_table')return window.bioData.join(source,args)
      if(tool==='reset_view'){
        reset()
        return ok({reset:true},'已重置镜头，保留选区和配色。')
      }
      const id=args[0]
      if(tool!=='panel'||!Object.hasOwn(panelActions,id))fail('未提供该面板。')
      if(document.querySelector('dialog[open]'))fail('请先关闭当前对话框。')
      await panelActions[id][0](id)
      return ok({panel:args[0]},'已打开面板 · '+args[0])
    }
    if(tool==='open_app'){
      if(!['namd','gromacs','openmm','charmm','openbabel','blast'].includes(b))fail('未提供该软件。')
      const report=await window.mdStudio.launch(names[b])
      if(!report)fail('未取得启动结果，请检查软件状态。')
      return ok({application:names[b]},String(report))
    }
    if(b==='chimerax')return window.bioChimeraX.perform(tool,args)
    const geometry=window.bioGeometry?.perform(source,b,{tool,args})
    if(geometry)return geometry
    if(['run_simulation','simulation_status','replay_simulation'].includes(tool)){
      const name=names[b]
      if(tool==='run_simulation')await reviewSimulation(name,args[0],args[1])
      const j=tool==='run_simulation'?await window.mdStudio.start(name,args[0],args[1],true)
        :await window.mdStudio.latest(name,tool==='replay_simulation')
      const data={engine:name,system:j.custom?j.atoms+' atoms':'500 Ar',state:j.state,steps:j.steps,completed:j.completed,target_K:j.temperature,...j.summary}
      const prefix=tool==='replay_simulation'?'正在回放':tool==='run_simulation'?'已提交':'最近一次'
      const description=j.summary?j.summary.durationPs+' ps，末温 '+j.summary.lastK.toFixed(2)+' K，共 '+j.summary.frames+' 帧。'
        :j.stage+'，'+j.completed+' / '+j.steps+' 步。'
      return ok(data,prefix+' '+name+(j.custom?' 自定义模拟 · ':' 氩原子模拟 · ')+description+' 可在「模拟与回放」中查看。')
    }
    if(tool==='desktop'){
      if(b==='pymol')return window.bioDesktop.open(true)
      if(b!=='vmd')fail('此软件不支持打开桌面。')
      const text=await execute('VMD',true,true)
      if(!text)fail('没有收到 VMD 的载入回执。')
      return ok(text,text)
    }
    if(b==='blast'&&tool==='blastp'){
      const data=await window.bioBlast.search(...args)
      return ok(data.summary,data.text)
    }
    if(tool==='native'){
      const answer=await execute(names[b],false,true)
      if(!answer)fail('未取得本机程序回执。')
      const text=answer===true?'PyMOL 已生成 PNG':String(answer).slice(0,600)
      return ok(text,text)
    }
    if(b==='pymol')return memory?memory.asAgent(()=>viewer(tool,args)):viewer(tool,args)
    if(b==='vmd'){
      const desk=window.analysisDesk
      if(tool==='player_distance')return window.bioData.distance(args)
      if(['player_info','player_frame','player_control'].includes(tool)){
        const info=memory?.player(),player=window.mdPlayer
        if(!info||info.version!==args[0])fail('回放已切换或关闭操作记忆，请重新查看轨迹后再发送。')
        if(tool==='player_frame'){
          const n=args[1]
          if(!Number.isInteger(n)||n<(info.initial?0:1)||n>info.total)fail('帧号超出当前回放范围。')
          window.mdStudio.show('Replay')
          if(player.current?.()?.window)await window.bioData.seek(n)
          else player.jump(info.initial?n:n-1)
        }else if(tool==='player_control'){
          if(!['播放','暂停'].includes(args[1]))fail('仅支持播放或暂停。')
          window.mdStudio.show('Replay')
          if(args[1]==='播放')player.play();else player.pause()
        }
        const p=player.context()
        const infoText=[p.engine+' 独立回放',p.frame?'第 '+p.frame+' / '+p.total+' 帧':'初始结构',p.playing?'播放中':'已暂停',
          p.time_ps!=null?p.time_ps+' ps':'',p.temperature_K!=null?'温度 '+p.temperature_K+' K':'',
          p.total_kcal_mol!=null?'总能量 '+p.total_kcal_mol+' kcal/mol':''].filter(Boolean).join(' · ')
        return ok(p,infoText)
      }
      if(tool==='curve_peak')return desk.peak()
      if(tool==='curve_point'){
        const p=desk.context().curve?.point
        if(!p)fail('请先在曲线上点击一个数据点。')
        return ok(p,p.metric+' · '+p.value+'，'+p.axis+' '+p.x+(p.frame?'，关联第 '+p.frame+' 帧':'')+
          (p.raw_displacement_rms_A!=null?'。相对首帧位移均方根 '+p.raw_displacement_rms_A+' Å，包含整体平移和旋转，尚未叠合。':''))
      }
      if(!frames.length||frameSlot!==idx)fail('请先在 VMD 工作区打开轨迹。')
      if(tool==='frame')await desk.jump(args[0])
      else if(tool==='playback'){
        if(!['暂停','播放'].includes(args[0]))fail('仅支持播放或暂停。')
        await desk.playing(args[0]==='播放')
      }else if(tool!=='trajectory')fail('未知的轨迹操作。')
      const active=!!timer
      return ok({frame:frameNo+1,total:frames.length,playing:active},
        '网页预览 · 第 '+(frameNo+1)+' / '+frames.length+' 帧'+(active?' · 播放中':' · 已暂停'))
    }
    return readEvidence(source,b,tool,args)
  }

  function examples(){
    if(busy)return
    follow=null;journal.dismiss();log.replaceChildren()
    const intro=make('div',log,'');intro.className='flowIntro'
    make('h3',intro,'从结构或数据开始')
    make('p',intro,'自然语言示例将调用所选模型。展开执行步骤可查看工具参数和回执。')
    const card=(icon,title,detail,fn)=>{
      const b=make('button',intro,'',fn);b.className='card'
      make('span',b,icon)
      const body=make('div',b,title);make('small',body,detail)
    }
    card('◆','1CRN 软件联用示例','PyMOL、VMD、ChimeraX · 六项本机检查',()=>window.sampleDesk.show())
    card('∠','坐标与轨迹几何','平移 · 旋转 · 逐帧曲线 · 导出副本',()=>window.geometryUI.open())
    card('↔','双链染色与测距','载入示例 · A 链蓝色，B 链橙色',()=>start('载入双链示例，A 链染成蓝色，B 链染成橙色，测量 A、B 链 1 号残基的 Cα 距离。',true))
    card('≈','查找 Crambin 相似序列','1CRN · A 链 → 本机 BLASTP / pdbaa',()=>start('用 BLASTP 查找 1CRN A 链的相似序列。',true))
    card('▷','轨迹与曲线联动','7 帧合成示例 · 点击曲线定位主视图帧',()=>window.analysisDesk.demo())
    card('⌁','最高温度时的密度','NAMD → GROMACS · 内置示例数据',()=>start('查询最高温度所在步对应的密度。',true,true))
    card('○','检查当前结构和选区','读取当前原子、残基和点选数量',()=>start('读取当前结构和选区信息。',true))
    log.scrollTop=0
  }
  function demoFiles(){
    const source=new Map()
    for(const [name,backend,txt] of [
      ['run.log','namd','ETITLE: TS TEMP\nENERGY: 0 296\nENERGY: 250 298\nENERGY: 1000 303'],
      ['density.xvg','gromacs','@ xaxis label "Time (ps)"\n@ yaxis label "Density (kg/m³)"\n@ s0 legend "Density"\n0 1000\n0.5 990\n2 1020']
    ])source.set(name,{name,backend,kind:'table',...parseTable(name,txt,backend)})
    return source
  }
  const sessions=new Map()
  let initialized=false
  function switchMode(on){
    if(busy||$('go').disabled)return
    if(initialized){
      if(enabled===on)return
      sessions.set(enabled,{nodes:[...log.childNodes],draft:field.value,scroll:log.scrollTop})
    }
    initialized=true
    enabled=on&&!fileMode
    $('flowMode').setAttribute('aria-pressed',String(enabled))
    $('quickMode').setAttribute('aria-pressed',String(!enabled))
    $('flowFiles').hidden=!enabled
    $('historyBtn').hidden=!enabled;journal.dismiss()
    field.placeholder=enabled?'例如「读取当前结构和选区信息」':'输入指令，例如「换成蓝色球棍模型」'
    follow=null;note()
    const saved=sessions.get(enabled)
    field.value=saved?.draft||''
    window.recommendations?.refresh()
    if(saved){
      log.replaceChildren(...saved.nodes)
      log.scrollTop=saved.scroll
      sessions.delete(enabled)
    }else suggestions()
  }
  function lock(value){
    busy=value
    for(const k of ['go','flowMode','quickMode','attach','stepPs','clear','provider','cloudOpen','sync','port','llm'])$(k).disabled=value||fileMode&&['flowMode','provider'].includes(k)
    if(!value||list.value)list.disabled=value
    $('go').hidden=value;$('abortFlow').hidden=!value
    $('abortFlow').disabled=false
    $('abortFlow').textContent='停止'
    window.recommendations?.refresh()
    $('log').setAttribute('aria-busy',String(value))
    for(const btn of document.querySelectorAll('.flowIntro button, #chips button'))btn.disabled=value
    if(!value&&$('historyPanel').open&&!$('operationPane').hidden)memory?.show(true)
  }
  const scroll=()=>{log.scrollTop=log.scrollHeight}
  async function rpc(body){
    // Only transport retries of a previously issued job ID are safe. Never
    // retry a model request, button click or execution in the browser.
    const nonce=body.id&&!body.cancel&&window.crypto?.randomUUID?.()
    const payload=nonce?{...body,request_id:nonce}:body
    const send=async()=>(await post('workflow',payload)).json()
    try{return await send()}
    catch(error){
      if(!nonce||cancelled)throw error
      return send()
    }
  }
  const transforms=new Set(['rotate','translate','center_coordinates','align_coordinates','undo_transform','reset_coordinates'])
  const geometricReads=new Set(['atom_xyz','atom_pair_distance','preview_translate','pdb_distance','measure_geometry','coordinates',
    'atom_rmsf','trajectory_stats','frame_xyz','frames','distance','peak_x_frame','rightmost_marker','span_last_angstrom','first_to_last_dx_angstrom'])
  function executor(b,{tool},result){
    if(b==='chimerax')return {surface:result?.mode==='desktop'?'desktop':result?.mode==='offscreen'?'offscreen':'session',engine:names[b]}
    if(tool==='desktop')return {surface:'desktop',engine:names[b]}
    if(tool==='cross_table'||tool==='cross_table_page')return {surface:'local',engine:'DuckDB'}
    if(tool==='player_distance')return {surface:'local',engine:'MDAnalysis'}
    if(['native','open_app','blastp'].includes(tool))return {surface:'native',engine:tool==='blastp'?'BLASTP':names[b]}
    if(['run_simulation','simulation_status'].includes(tool))return {surface:'job',engine:names[b]}
    if(b==='workspace')return {surface:'web',engine:referenceTools.has(tool)?'Mol*':'BioDesk'}
    if(['player_control','player_frame','player_info','replay_simulation'].includes(tool))
      return {surface:'web',engine:window.mdPlayer?.engine||'BioDesk 回放'}
    if(geometricReads.has(tool)||transforms.has(tool))return {surface:'web',engine:'BioDesk 几何'}
    if(b==='pymol'||b==='vmd')return {surface:'web',engine:window.bioRenderer?.engine||'BioDesk 视图'}
    return {surface:'file',engine:names[b]+' 文件'}
  }
  const executorName=e=>({web:'网页',local:'本机',file:'读取',native:'原生',job:'任务',session:'会话',offscreen:'离屏',desktop:'桌面'}[e.surface]||'')+' '+e.engine

  function capture(b,{tool,args}){
    if(b==='workspace'&&referenceTools.has(tool))return {structures:referenceRows()}
    if(b!=='pymol'||typeof atoms==='undefined')return null
    const geometry=window.bioGeometry
    if(['color','show_as','restore_selection','hide','show'].includes(tool)){
      return {ids:[...window.bioSelection.ids(args[0])]}
    }
    if(!transforms.has(tool)||!geometry?.endpoints)return null
    const before={revision:geometry.revision}
    if(!['rotate','translate'].includes(tool))return before
    before.xyz=atoms.map(a=>[a.x,a.y,a.z])
    before.targets=new Set(geometry.endpoints(args[0]))
    if(tool==='rotate'){
      const pivot=args[3],idx='xyz'.indexOf(args[1].toLowerCase())
      const vector=s=>s.replaceAll('，',',').split(',').map(Number)
      before.center=pivot==='center'?window.bioMath.center([...before.targets].map(window.bioMath.xyz))
        :pivot==='origin'?[0,0,0]:pivot.startsWith('#')?window.bioMath.xyz(geometry.endpoints(pivot)[0]):vector(pivot)
      const axis=idx<0?vector(args[1]):[0,1,2].map(i=>+(i===idx))
      const half=(args[2]%360)*Math.PI/360
      before.vector=axis.map(x=>x*Math.sin(half)/Math.hypot(...axis))
      before.scalar=Math.cos(half)
    }
    return before
  }
  function verify(before,{tool,args},result){
    const require=(ok)=>{if(!ok)fail('操作已返回，但当前状态与请求不符。请检查实际结果，勿直接重复执行。')}
    if(tool==='cx_show_as'){
      require(args[0]==='selected'&&args[1]==='球棍'&&result.scope==='selected'&&result.local_style==='球棍'&&
        Number.isInteger(result.selected)&&result.selected>0&&result.affected===result.selected&&
        result.selected_ball_stick===result.selected)
      return {check:'chimerax-selection',style:result.local_style,affected:result.affected}
    }
    if(referenceTools.has(tool)){
      const rows=referenceRows(),target=args[0],action=appearanceTools[tool]||(tool==='structure_move'?'move':args[1])
      require(result.target===target&&result.action===action&&rows.length===before.structures.length)
      let affected=0
      for(const old of before.structures){
        const row=rows.find(r=>r.id===old.id),selected=target==='all'||old.id===target
        require(row&&row.name===old.name)
        if(selected)affected++
        const visibility=selected&&(action==='show'||action==='hide')?action==='show':old.visible
        require(row.visible===visibility)
        if(appearanceTools[tool]){
          require(result.value===args[1])
          if(!selected||action!=='style')require(row.type===old.type)
          if(!selected||action==='animation')require(row.color===old.color)
          if(!selected||action!=='animation'){
            require(row.spinning===old.spinning&&row.animation===old.animation)
          }else{
            const spinning=args[1]==='spin'||(!['stop-spin','clear'].includes(args[1])&&old.spinning)
            const animation=['spin','stop-spin'].includes(args[1])?old.animation:args[1]
            require(row.spinning===spinning&&row.animation===animation)
          }
          if(selected&&action==='style')require(args[1]==='default'?!!row.type:row.type===args[1])
          if(selected&&action==='color')require(row.color===args[1])
        }
        if(action==='separate')continue
        for(let i=0;i<3;i++){
          const dx=!selected?0:action==='move'?args[i+1]:action==='reset'?-old.offset[i]:0
          require(Math.abs(row.offset[i]-old.offset[i]-dx)<.001&&Math.abs(row.center[i]-old.center[i]-dx)<.01)
        }
      }
      require(affected>0)
      if(action==='separate')for(let i=1;i<rows.length;i++){
        const a=rows[i-1],b=rows[i]
        require(b.center[0]-a.center[0]>=a.radius+b.radius-.01)
      }
      if(action==='focus'){
        const shown=rows.filter(row=>row.visible&&(target==='all'||row.id===target))
        const camera=window.bioRenderer.referenceCameraTarget()
        require(shown.length>0&&camera.length===3)
        for(let i=0;i<3;i++){
          const low=Math.min(...shown.map(row=>row.center[i]-row.radius))
          const high=Math.max(...shown.map(row=>row.center[i]+row.radius))
          require(Math.abs(camera[i]-(low+high)/2)<.01)
        }
      }
      return {check:'molstar-structures',target,action,affected}
    }
    if(tool==='panel'){
      require(result.panel===args[0]&&panelActions[args[0]][1](args[0]))
      return {check:'panel',panel:result.panel}
    }
    if(tool==='view'&&result?.main_type&&typeof result.outline==='boolean'){
      const shown=window.bioRenderer.treeStatus()
      require(shown.mainType===result.main_type&&shown.outline===result.outline)
      return {check:'molstar',main_type:shown.mainType,outline:shown.outline}
    }
    if(before?.ids){
      const ids=before.ids
      require(result.count===ids.length)
      if(tool==='color')require(ids.every(i=>dyes.get(i)===colors[args[1]]))
      if(tool==='restore_selection')require(chosen.size===ids.length&&ids.every(i=>chosen.has(i)))
      if(tool==='hide'||tool==='show')require(ids.every(i=>hiddenAtoms.has(i)===(tool==='hide')))
      if(tool==='show_as')require(ids.every(i=>args[1]==='reset'?!overrides.has(i):overrides.get(i)===({sticks:'stick',spheres:'sphere',lines:'line'})[args[1]]))
      return {check:'atom_state',atoms:ids.length}
    }
    if(before&&transforms.has(tool)){
      require(result.revision===window.bioGeometry.revision&&result.revision>before.revision)
      if(!before.xyz)return {check:'geometry_revision',revision:result.revision}
      // Verify the displayed coordinates independently of the geometry editor:
      // quaternion rotation for all targets, unchanged positions elsewhere.
      const cross=([a,b,c],[x,y,z])=>[b*z-c*y,c*x-a*z,a*y-b*x]
      require(before.xyz.length===atoms.length&&result.atoms===before.targets.size)
      let maxError=0
      for(let i=0;i<atoms.length;i++){
        const original=before.xyz[i],atom=atoms[i]
        let expected=original
        if(before.targets.has(atom)){
          if(tool==='translate')expected=original.map((x,k)=>x+args[k+1])
          else{
            const dp=original.map((x,k)=>x-before.center[k])
            const t=cross(before.vector,dp).map(x=>2*x),u=cross(before.vector,t)
            expected=original.map((x,k)=>x+before.scalar*t[k]+u[k])
          }
        }
        const error=Math.hypot(atom.x-expected[0],atom.y-expected[1],atom.z-expected[2])
        maxError=Math.max(maxError,error)
        require(error<=1e-7+1e-12*Math.hypot(...original,...expected))
      }
      return {check:'current_frame_xyz',atoms:atoms.length,frame:result.frame,max_error_A:maxError}
    }
    if(['frame','cx_frame','player_frame'].includes(tool)){
      require(result.frame===args.at(-1))
      return {check:'frame',frame:result.frame}
    }
    return {check:'receipt'}
  }
  async function start(query,example=false,demo=false,timing,confirmed=false){
    if(busy||!query.trim())return
    if(!timing&&typeof timeCommand==='function')return timeCommand(query,t=>start(query,example,demo,t,confirmed))
    let q=query.trim()
    if(!example&&!journal.valid())return
    journal.sync()
    const receipts=[]
    const engine=provider.value
    if(!['cloud','local'].includes(engine))return msg('当前为手动操作。请先连接本地模型或云端 API。')
    const modelId=selectedModel()
    if(!modelId)return msg('请先选择可用模型或手动输入模型 ID。')
    const step=demo ? 0.002 : $('stepPs').value ? Number($('stepPs').value) : null
    if(step!==null&&(!Number.isFinite(step)||step<=0))return msg('步长应为正数，单位为 ps/步。')
    if(!example)field.value=''
    const source=demo?demoFiles():new Map(files)
    if(example||!validFollow(follow))follow=null
    const prior=follow,held=journal.suspend()
    if(confirmed&&(!held||!prior))return msg('待确认操作已失效，请重新发送完整指令。')
    const previous=prior?{...prior.details,...(confirmed?{confirmed:true}:{})}:null
    cancelled=false;job=''
    msg(q,'me')
    const trace=make('div',log,'');trace.className='trace'
    const label=make('small',trace,(demo?'示例 · 步长 0.002 ps/步 · ':example?'示例 · ':'')+modelId)
    const waiting=make('div',trace,'正在选择工具…');waiting.className='pending'
    const selectionKey=()=>[...chosen].join(',')
    let coordinateRevision=window.bioGeometry?.revision,inference,progress=false
    const dispatched=new Set()
    let expected=current,expectedScope=scope(),expectedSelection=selectionKey(),lastId,done=false,failed=false
    lock(true);scroll()
    try{
      const userSkill=await window.bioSkills?.forTurn()
      await check()
      if(expectedScope!==scope()||coordinateRevision!==window.bioGeometry?.revision||selectionKey()!==expectedSelection)fail('工作区、选区或坐标已变化，请重新发送。')
      if(prior&&(!validFollow(prior)||follow!==prior))fail('追问对应的工作区已变化，请重新发送完整指令。')
      const context={...window.analysisDesk.context(),
        web_api:2,ui_api:1,md_api:window.mdStudio?1:0,simulation_review:1,
        renderer:window.bioRenderer?.engine,viewer:viewerContext(),data_api:window.bioData?1:0,player_distance:!!window.bioData?.canMeasure?.(),
        simulation_engines:window.mdStudio?.enginesWithJobs?.()||[],selection:window.bioSelection.context(),geometry:window.bioGeometry?.context(),
        ...(memory&&!example?{operation_api:memory.enabled?1:0,player:memory.player()}:{}),
        web_frame:frameSlot===idx?frameNo+1:null,
        quick_style:typeof quickStyleState==='function'?quickStyleState():undefined,
        ...(example?{}:journal.snapshot()),active_file:demo?null:activeFile,
        blastp:!!(inventory.tools?.BLASTP&&inventory.db),pdb_chains:window.bioBlast.pdbChains(),
        ...(window.bioChimeraX?
           {chimerax_api:1,chimerax_desktop:!!inventory.chimeraxDesktop,linked_chimerax:window.bioChimeraX.context()}:{}),
        vmd_desktop:!!inventory.vmdDesktop,pymol_desktop:!!inventory.pymolDesktop,is_1crn:idx===0,
        selected:chosen.size, frames:frameSlot===idx?frames.length:0,step_ps:step,
        native:Object.keys(names).filter(b=>b!=='workspace'&&b!=='chimerax'&&inventory.tools?.[names[b]]&&(b!=='blast'||inventory.db)),
        files:[...source.values()].map(f=>({name:f.name,backend:f.backend,kind:f.kind,version:f.version,pdb_info:f.pdb_info,frames:f.geometry?.frames.length,atoms:f.geometry?.atoms.length,columns:f.header?.slice(0,30),units:f.units?.slice(0,30),warning:f.warning||undefined}))
      }
      let req={receipt_api:2,project:projectID,query:q,provider:engine,model:modelId,port:$('port').value,context,previous,archive:example?[]:journal.archive()}
      if(userSkill)req.user_skill=userSkill
      if(context.operation_api)req.operations=memory.archive()
      let expectedStamp=stamp(),expectedReferences=referenceStamp()
      for(;;){
        if(cancelled)break
        const event=await rpc(req)
        job=event.id||job
        inference=event.inference||inference
        if(cancelled)break
        if(expectedScope!==scope())fail('工作区已切换，已停止本轮。')
        if(event.type==='pending'){req={id:job};continue}
        if(event.type==='call'){
          if(held&&(expectedStamp!==stamp()||follow!==prior))fail('待确认操作的工作区已变化，已停止本轮。')
          if(current!==expected&&!(event.backend==='vmd'&&frameSlot===idx))fail('结构已切换，停止本轮。')
          if(coordinateRevision!==window.bioGeometry?.revision)fail('坐标已变化，停止本轮。')
          if(selectionKey()!==expectedSelection)fail('选区已改变，停止本轮。请确认选区后重新发送。')
          const {backend:b,seq,call,call_id}=event
          if(referenceTools.has(call.tool)&&expectedReferences!==referenceStamp())fail('结构已变化，请重新操作。')
          if(seq!==(lastId||0)+1||call_id&&dispatched.has(call_id))fail('回执序号或调用标识异常，已停止。')
          if(call_id)dispatched.add(call_id)
          lastId=seq
          const block=make('details',trace,'')
          const title=make('summary',block,seq+'　'+executorName(executor(b,call))+' · '+captions[call.tool])
          trace.append(waiting);waiting.textContent=call.tool==='desktop'?'等待桌面窗口载入…':call.tool==='blastp'?'正在查询本机 pdbaa…':'正在读取…';scroll()
          let receipt,observed
          if(!example){
            journal.beforeCall(call,source)
            progress=true
            journal.checkpoint(q,receipts,{backend:b,call,call_id})
          }
          try{
            const before=capture(b,call)
            observed=await perform(source,b,call)
            receipt={...observed}
            if(receipt.ok){
              if(b==='pymol'&&!['desktop','native'].includes(call.tool))await window.bioRenderer?.ready?.()
              receipt.verification=verify(before,call,receipt.result)
            }
          }catch(error){
            receipt={ok:false,error:error.message||'读取失败'}
            if(observed?.ok)receipt.verification={check:'unverified',applied:true}
          }
          receipt.executor=executor(b,call,observed?.result)
          title.textContent=seq+'　'+executorName(receipt.executor)+' · '+captions[call.tool]
          receipts.push({backend:b,call,call_id,executor:receipt.executor,verification:receipt.verification,
            ok:receipt.ok,text:String(receipt.text||receipt.error||'').slice(0,400),
            result:JSON.stringify(receipt.result??null).length<=600?receipt.result:undefined})
          if(!example)journal.checkpoint(q,receipts)
          if(b==='pymol')coordinateRevision=window.bioGeometry?.revision
          if(call.tool==='load_sample'&&receipt.ok)expectedScope=scope()
          if(b==='vmd'||b==='chimerax'&&call.tool==='cx_frame'||call.tool==='load_sample'||call.tool==='frame'||call.tool==='view'&&call.args[0]==='重置')expected=current
          if(b==='pymol'&&call.tool!=='native'||call.tool==='frame'||b==='chimerax'&&['cx_pick','cx_clear','cx_receive'].includes(call.tool))expectedSelection=selectionKey()
          if((referenceTools.has(call.tool)||b==='pymol'&&['view','load_sample'].includes(call.tool))&&receipt.ok)expectedReferences=referenceStamp()
          expectedStamp=stamp()
          block.className=receipt.ok?'success':'failure'
          make('pre',block,JSON.stringify({backend:b,call_id,call,receipt},null,2))
          const line=make('div',trace,receipt.text||receipt.error);line.className='readout'+(receipt.ok?'':' problem')

          if(['trajectory_stats','atom_rmsf'].includes(call.tool)&&receipt.ok){
            const id=coordinateRevision,version=fileRevision,selection=selectionKey()
            make('button',trace,'查看曲线和导出 CSV',()=>{
              if(id!==window.bioGeometry.revision||version!==fileRevision||selection!==selectionKey())return msg('数据已变化，请重新计算。')
              try{window.geometryUI.plot(call.tool==='atom_rmsf'?window.bioGeometry.rmsf(files,call.args):receipt.result)}
              catch(e){msg(e.message)}
            }).className='reportLink'
          }
          if(call.tool==='blastp'&&receipt.ok){
            const data=window.bioBlast.latest()
            make('button',trace,'查看比对表',()=>window.bioBlast.show(data)).className='reportLink'
          }
          trace.append(waiting);waiting.textContent='等待下一步…';scroll()
          req={id:job,seq,call_id,receipt};continue
        }
        failed=event.type==='error'
        if(event.model)statusText.textContent='本次响应 · '+event.model
        const answer=event.text||'未返回结果。'
        const approval=event.type==='ask'&&(event.fields?.includes('confirmation')||!!event.proposal)
        if(event.type==='ask'&&!example){
          const bind=approval||event.fields?.some(f=>String(f).startsWith('geo_'))
          if(bind&&expectedStamp!==stamp())fail('追问时工作区已变化，请核对后重新发送指令。')
          follow={scope:currentScope(),stamp:bind?expectedStamp:null,details:followDetails(q,answer,event,previous)}
        }
        if(!example){
          if(approval)journal.stage(q,answer,receipts,timing,event.proposal,inference)
          else journal.record(q,answer,receipts,event.type,timing,inference)
        }
        done=true
        if(inference)label.textContent+=' · '+(inference.protocol==='native'?'原生工具':'JSON')+
          (inference.usage_complete?' · '+inference.usage.total_tokens+' tokens':'')
        label.textContent+=' · '+(event.type==='error'?'已停止':event.type==='ask'?'等待补充':(lastId||0)+' 步')
        if(!lastId)trace.remove()
        if(lastId&&event.type==='answer')trace.classList.add('complete')
        msg((event.type==='error'?'执行停止 · ':event.type==='ask'?'模型追问 · ':'模型回答 · ')+answer)
        break
      }
      if(cancelled)msg('已停止本轮，已完成的操作保留。')
    }catch(error){
      failed=true
      msg(cancelled?'已停止本轮。':error.message||'无法连接科研工作流服务，请通过启动脚本打开新版网站。')
    }finally{
      if(prior&&follow===prior){
        if(failed&&!cancelled&&!lastId&&validFollow(prior)&&(!held||journal.restore(held))){
          msg(held?'待确认操作未执行，已保留提议。请核对后重新确认或取消。':'已保留上次追问，请重新发送补充内容。')
        }else follow=null
      }
      if(progress){
        if(!done&&expectedScope===scope()){
          const text=cancelled?'已停止。已执行的工具见下方回执。':'连接中断。请核对已完成的步骤，已执行的操作不会自动重试。'
          journal.record(q,text,receipts,cancelled?'cancelled':'interrupted',timing,inference)
          if(!cancelled)msg(text)
        }
        journal.settle()
      }
      if(!done&&job)rpc({id:job,cancel:true}).catch(()=>{})
      job='';waiting.remove();lock(false);scroll()
    }
  }
  $('abortFlow').onclick=()=>{
    if(!busy||cancelled)return
    cancelled=true
    $('abortFlow').disabled=true
    $('abortFlow').textContent='停止中'
    stopReview?.()
  }
  $('flowMode').hidden=fileMode
  $('flowMode').onclick=()=>switchMode(true)
  $('quickMode').onclick=()=>switchMode(false)
  provider.addEventListener('change',()=>{journal.clear();note()})
  window.addEventListener('biodesk-skill-change',()=>{
    // A confirmation belongs to the rules under which it was proposed.
    follow=null
    journal.dismiss()
  })
  for(const id of ['modelList','llm','port','model'])$(id).addEventListener('change',()=>journal.sync())
  $('clear').addEventListener('click',()=>{if(enabled){journal.clear();journal.forgetRecovery();memory?.clear()}})
  window.addEventListener('pagehide',()=>{
    stopReview?.()
    if(job)fetch('/workflow',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},body:JSON.stringify({id:job,cancel:true})}).catch(()=>{})
  })
  const api={tables:()=>[...files.values()].filter(f=>f.rows),geometrySources:()=>[...files.values()].filter(f=>f.kind==='trajectory').map(f=>({name:f.name,frames:f.geometry.frames.length})),
    geometryRmsf:args=>window.bioGeometry.rmsf(files,args),
    geometrySeries:args=>window.bioGeometry.perform(files,'vmd',{tool:'trajectory_stats',args}),
    get busy(){return busy},syncSession:journal.sync,hasHistory:journal.hasHistory,filenames:()=>[...files.keys()],latestSummary,
    attachments:()=>[...files.values()].map(({kind,backend,header})=>({kind,backend,hasTemp:header?.includes('TEMP')})),get enabled(){return enabled},send:(q,timing)=>start(q,false,false,timing),include,examples}
  api.sharedFiles=()=>({activeFile,items:Array.from(files.values(),f=>[f.name,f.txt,f.backend])})
  api.fileStamp=()=>fileRevision
  api.resumeFiles=state=>{
    const quick=!enabled
    if(quick)switchMode(true)
    try{
      for(const name of files.keys())window.geometryUI?.removed(name)
      files.clear();activeFile=null;fileRevision++
      for(const [name,txt,backend] of state.items.slice(0,8)){
        if(typeof txt==='string')include(name,txt,backend==='blast'?'BLAST+':undefined)
      }
      if(files.has(state.activeFile))activeFile=state.activeFile
      chips();window.geometryUI?.choices()
    }finally{if(quick)switchMode(false)}
  }
  api.rememberPdbSource=(slot,name,text)=>bindPdbSource(slot,{name,info:pdbInfo(text)})
  api.pdbSource=slot=>pdbSources.get(model.options[slot])
  api.bindPdbSource=bindPdbSource
  api.turns=()=>{journal.sync();return journal.archive(true)}
  api.resumeTurns=journal.resume
  window.bioFlow=api
  switchMode(!fileMode)
  return api
})()
