// BioDesk host. Viewer objects and file contents stay in this page.
window.bioFlow = (() => {
  const names = {pymol:'PyMOL',vmd:'VMD',namd:'NAMD',gromacs:'GROMACS',
    charmm:'CHARMM',openbabel:'Open Babel',openmm:'OpenMM',blast:'BLAST+'}
  const captions = {curve_peak:'曲线峰值定位',curve_point:'读取曲线点',blastp:'本机 BLASTP 比对',desktop:'打开桌面窗口',scene:'读取当前结构',load_sample:'载入示例',color:'局部染色',view:'调整显示',
    measure:'原子测距',first_ca:'首个 Cα 测距',selected_distance:'选区测距',focus:'聚焦',table:'读取列名',
    at_time:'精确查值',peak_step:'定位峰值',trajectory:'检查轨迹',frame:'定位帧',
    playback:'控制播放',native:'调用本机程序',hits:'读取命中表',records:'统计记录',
    card_atom:'查看坐标卡',mass:'读取粒子质量'}
  const fileMode = location.protocol==='file:'
  const files = new Map()
  let enabled=!fileMode, busy=false, cancelled=false, job='', follow=null
  const fail = text => {throw Error(text)}
  const ok = (result,text) => ({ok:true,result,text})
  const number = x => Number(Number(x).toPrecision(12))
  const lineSplit = s => s.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)
  const tableFields = line => line.includes(',') ? line.split(',').map(x=>x.trim()) : line.split(/\s+/)
  const nameOf = () => model.options[idx].text.slice(0,130)
  const currentScope = () => [idx,frameNo,provider.value,selectedModel()].join('/')
  const note = () => {
    if(fileMode) $('note').textContent='离线查看 · 启动本机服务后可运行科研工作流'
    else if(provider.value==='cloud') $('note').textContent=enabled
      ? '云端接收指令、工作区信息和操作结果 · 示例仅在本地运行'
      : '云端接收指令 · 不上传结构文件'
    else $('note').textContent=provider.value==='rules'?'本地规则 · 不调用模型':'本机模型 · 数据在本机处理'
  }

  function parseTable(name,txt,backend){
    let header=[],rows=[],legends=[],xLabel='',unit='',yLabel=''
    for(const line of lineSplit(txt)){
      if(backend==='namd'){
        if(line.startsWith('ETITLE:')){
          const cols=tableFields(line.slice(7).trim())
          if(header.length && header.join()!==cols.join())fail('日志中途更改了列定义。')
          header=cols
        }
        if(!line.startsWith('ENERGY:'))continue
        rows.push(tableFields(line.slice(7).trim()).map(Number))
      }else if(backend==='charmm'){
        if(/^DYNA\s+\w+>/.test(line)&&/Step/i.test(line))header=tableFields(line.split('>')[1].trim())
        if(/^DYNA>/.test(line))rows.push(tableFields(line.slice(5).trim()).map(Number))
      }else if(backend==='gromacs'){
        const l=line.match(/^@\s+s(\d+)\s+legend\s+"([^"]+)"/i)
        if(l)legends[+l[1]]=l[2]
        if(/^@\s+xaxis\s+label/i.test(line))xLabel=line.split('"')[1]||''
        if(/^@\s+yaxis\s+label/i.test(line))yLabel=line.split('"')[1]||''
        if(line.startsWith('&')&&rows.length)fail('请导入单个数据集的 XVG 文件。')
        if(!/^[#@&]/.test(line))rows.push(tableFields(line).map(Number))
      }else{
        if(!header.length&&/[a-z]/i.test(line)&&line.includes(',')){
          header=tableFields(line.replace(/[#"]/g,''));continue
        }
        if(!line.startsWith('#'))rows.push(tableFields(line).map(s=>s===''?NaN:Number(s)))
      }
    }
    if(!rows.length||rows[0].length<2)fail(name+' 没有可读取的数值行。')
    if(backend==='gromacs'){
      unit=(yLabel.match(/\(([^()]+)\)/)||[])[1]||''
      header=rows[0].map((_,i)=> i ? legends[i-1] || (i===1&&yLabel.split('(')[0].trim()) || '列'+(i+1) : xLabel||'X')
    }
    if(!header.length||rows.some(r=>r.length!==header.length||!r.every(Number.isFinite)))fail(name+' 缺少表头，或列数和数值不一致。')
    if(backend==='namd'&&!/^(TS|STEP)$/i.test(header[0]))fail('NAMD 日志首列必须是步号 TS 或 STEP。')
    return {header,rows,unit,xLabel}
  }

  function include(name,txt,source){
    if(!enabled||busy)return
    const ext=name.split('.').pop().toLowerCase()
    let backend=({xvg:'gromacs',xml:'openmm',csv:'openmm',crd:'charmm',sdf:'openbabel',tsv:'blast',m8:'blast'})[ext]
    if(!backend)backend=/^\s*ETITLE:/m.test(txt)?'namd':/^\s*DYNA>/m.test(txt)?'charmm':source==='BLAST+'?'blast':null
    if(!backend)fail('无法判断 '+name+' 的格式，请使用带表头的日志或指定格式的文件。')
    if(files.size>=8&&!files.has(name))fail('最多保留 8 个附件，请先移除不用的文件。')
    if(files.get(name)?.txt===txt)return
    if(name.length>160||files.has(name))fail('附件名过长或重复，请先移除同名文件。')
    const kind=['xml','crd','sdf'].includes(ext)?ext:'table'
    const f={name,backend,kind,txt}
    if(kind==='table'&&backend!=='blast')Object.assign(f,parseTable(name,txt,backend))
    else if(backend==='blast'){
      f.hits=lineSplit(txt).filter(l=>!l.startsWith('#')).map(l=>l.split('\t'))
      if(!f.hits.length||f.hits.some(r=>r.length!==12||!r.slice(2).every(x=>x!==''&&Number.isFinite(+x))))fail('需要标准 12 列 BLAST TSV。')
    }
    files.set(name,f);chips();window.recommendations?.record('attach')
  }
  function chips(){
    $('chips').replaceChildren()
    for(const [name,f] of files){
      const chip=make('button',$('chips'),name+' ×',()=>{if(!busy){files.delete(name);chips();window.recommendations?.record('file')}})
      chip.title=names[f.backend]+' · 点击移除 '+name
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
    if(tool==='mass'&&f.kind==='xml'){
      if(/<!DOCTYPE/i.test(f.txt))fail('不支持包含 DTD 的 XML。')
      const doc=new DOMParser().parseFromString(f.txt,'application/xml')
      if(doc.documentElement.nodeName!=='System')fail('需要 OpenMM System XML。')
      const particles=doc.querySelectorAll('System > Particles > Particle')
      const value=particles[key]?.getAttribute('mass')
      if(!value||!Number.isFinite(+value))fail('粒子不存在或质量无效。')
      return ok({file:id,index:key,mass_Da:+value,count:particles.length},id+' · 粒子 '+key+'，'+value+' Da')
    }
    if(tool==='card_atom'&&f.kind==='crd'){
      const row=lineSplit(f.txt).filter(l=>!l.startsWith('*')).slice(1).map(tableFields).find(r=>+r[0]===key)
      if(!row||row.length<9)fail('未找到标准坐标卡记录。')
      return ok({file:id,atom:key,segment:row[7],residue:row[8],name:row[3]},id+' · '+row[7]+' / '+row[8]+' / '+row[3])
    }
    if(tool==='records'&&f.kind==='sdf'){
      const records=f.txt.split(/^\$\$\$\$\s*$/m).filter(x=>x.trim())
      const counts=records[0]?.split(/\r?\n/)[3]||''
      if(!counts.includes('V2000'))fail('此处仅读取 V2000 SDF。')
      const a=parseInt(counts.slice(0,3)),bonds=parseInt(counts.slice(3,6))
      if(!Number.isInteger(a)||!Number.isInteger(bonds))fail('SDF 计数行无效。')
      return ok({file:id,records:records.length,atoms:a,bonds},id+' · '+records.length+' 条，首条 '+a+' 个原子、'+bonds+' 个键')
    }
    if(!f.rows)fail('文件类型与操作不匹配。')
    const {rows,header}=f
    if(tool==='table')return ok({file:id,columns:header,rows:rows.length,first:rows[0][0],last:rows.at(-1)[0]},id+' · '+rows.length+' 行 · '+header.join(' / '))
    const col=tool==='peak_step'?key:field
    const pos=header.findIndex(c=>c.toLowerCase()===col.toLowerCase())
    if(pos<1)fail('未找到 '+col+' 列，可用列为 '+header.slice(1).join('、'))
    let row
    if(tool==='peak_step')row=rows.reduce((prev,next)=>next[pos]>prev[pos]?next:prev)
    else{
      if(b==='gromacs'&&!/\bps\b/i.test(f.xLabel))fail('请确认 XVG 的 xaxis label 已声明时间单位 ps，不自动猜测单位。')
      const matches=rows.filter(r=>Math.abs(r[0]-key)<=1e-9*Math.max(1,Math.abs(key)))
      if(matches.length!==1)fail('横坐标 '+number(key)+' 的记录不唯一或不存在，未插值。')
      row=matches[0]
    }
    const unit=b==='namd'&&header[pos]==='TEMP'?'K':f.unit||''
    const x=b==='namd'?'第 '+row[0]+' 步':b==='gromacs'&&/\bps\b/i.test(f.xLabel)?row[0]+' ps':header[0]+' '+row[0]
    return ok({file:id,x:row[0],axis:header[0],column:header[pos],value:row[pos],unit},id+' · '+x+'，'+header[pos]+' '+row[pos]+' '+unit)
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
  function viewer(tool,args){
    const [key,value]=args
    const scene=()=>({structure:nameOf(),chains:Object.fromEntries([...chains].map(([k,ids])=>[k,ids.length])),
      atoms:atoms.length,residues:residues.size,selected:chosen.size,style:labels[mode],desktop:window.links?.enabled('pymol')?window.bioDesktop.context():null,frame:frames.length&&idx===frameSlot?frameNo+1:null})
    if(tool==='scene'||tool==='load_sample'){
      if(tool==='load_sample'){
        if(!['two_chains','1CRN'].includes(key))fail('未知样例。')
        load(key==='two_chains'?1:0)
      }
      const r=scene()
      return ok(r,r.structure+' · '+r.atoms+' 个原子，'+r.residues+' 个残基，选中 '+r.selected+' 个原子')
    }
    if(tool==='color'||tool==='focus'){
      const ids=targetIds(key)
      if(tool==='color'){
        if(!Object.hasOwn(colors,value))fail('请选择色板中已有的颜色。')
        dye(ids,colors[value])
        if(!ids.every(i=>dyes.get(i)===colors[value]))fail('未能将颜色应用到整个选区。')
      }else focusOn(ids)
      return ok({scope:key,count:ids.length,color:value},(key==='selected'?'点选':key==='all'?'全部':key+' 链')+' · '+ids.length+' 个原子'+(value?'已染成'+value+'色':'已聚焦'))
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
      if(labels.includes(key)){
        if(key==='丝带'&&atoms.filter(a=>a.atom==='CA').length<4)fail('结构太短，无法使用丝带。')
        mode=labels.indexOf(key);paint();window.recommendations?.record('style')
      }else if(key==='放大'||key==='缩小')v.zoom(key==='放大'?1.3:1/1.3)
      else if(key==='开始旋转'||key==='停止旋转')rotate(key==='开始旋转')
      else if(key==='清除选择')clearPick()
      else if(key==='默认配色'){tint='';dyes.clear();historyColors.length=0;paint();window.recommendations?.record('colors')}
      else if(key==='重置')load(idx)
      else if(key==='显示全部'){hiddenAtoms.clear();paint();window.recommendations?.record('show')}
      else fail('不支持的视图操作。')
      return ok({action:key,style:labels[mode],rotating:spin},'已执行「'+key+'」')
    }
    fail('当前视图未提供此操作。')
  }
  async function perform(source,b,{tool,args}){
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
    if(b==='pymol')return viewer(tool,args)
    if(b==='vmd'){
      const desk=window.analysisDesk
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
      }else if(tool==='trajectory'&&desk.synced())await desk.control()
      else if(tool!=='trajectory')fail('未知的轨迹操作。')
      const active=!!timer||desk.context().vmd_playing
      return ok({frame:frameNo+1,total:frames.length,playing:active,desktop:desk.synced()},
        (desk.synced()?'VMD 桌面':'网页预览')+' · 第 '+(frameNo+1)+' / '+frames.length+' 帧'+(active?' · 播放中':' · 已暂停'))
    }
    return readEvidence(source,b,tool,args)
  }

  function examples(){
    if(busy)return
    follow=null;log.replaceChildren()
    const intro=make('div',log,'');intro.className='flowIntro'
    make('h3',intro,'从结构或数据开始')
    make('p',intro,'以下示例在本地运行。展开每一步可查看参数和结果。')
    const card=(icon,title,detail,fn)=>{
      const b=make('button',intro,'',fn);b.className='card'
      make('span',b,icon)
      const body=make('div',b,title);make('small',body,detail)
    }
    card('◆','1CRN 八软件示例','PyMOL、VMD 独立视图 · 六项本机检查',()=>window.sampleDesk.show())
    card('↔','双链染色与测距','载入示例 · A 链蓝色，B 链橙色',()=>start('载入双链示例，A 链染成蓝色，B 链染成橙色，测量 A、B 链 1 号残基的 Cα 距离。',true))
    card('≋','查找 Crambin 相似序列','1CRN · A 链 → 本机 BLASTP / pdbaa',()=>start('用 BLASTP 查找 1CRN A 链的相似序列。',true))
    card('▷','轨迹与曲线联动','7 帧合成示例 · 可选同步至 VMD',()=>window.analysisDesk.demo())
    card('⌁','最高温度时的密度','NAMD → GROMACS · 内置示例数据',()=>start('查询最高温度所在步对应的密度。',true,true))
    card('◎','检查当前结构和选区','读取当前原子、残基和点选数量',()=>start('读取当前结构和选区信息。',true))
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
    field.placeholder=enabled?'例如「读取当前结构和选区信息」':'输入指令，例如「换成蓝色球棍模型」'
    follow=null;note()
    const saved=sessions.get(enabled)
    field.value=saved?.draft||''
    $('completionHint').hidden=true
    window.recommendations?.refresh()
    if(saved){
      log.replaceChildren(...saved.nodes)
      log.scrollTop=saved.scroll
      sessions.delete(enabled)
    }else suggestions()
  }
  function lock(value){
    busy=value
    for(const k of ['go','flowMode','quickMode','attach','stepPs','clear','provider','sync','port','llm'])$(k).disabled=value||fileMode&&['flowMode','provider'].includes(k)
    if(!value||list.value)list.disabled=value
    $('go').hidden=value;$('abortFlow').hidden=!value
    window.recommendations?.refresh()
    $('log').setAttribute('aria-busy',String(value))
    for(const btn of document.querySelectorAll('.flowIntro button'))btn.disabled=value
  }
  const scroll=()=>{log.scrollTop=log.scrollHeight}
  const rpc=async body=>(await post('workflow',body)).json()
  async function start(query,recipe=false,demo=false){
    if(busy||!query.trim())return
    let q=query.trim()
    const engine=recipe?'rules':provider.value
    const modelId=engine==='rules'?'':selectedModel()
    if(engine!=='rules'&&!modelId)return msg('请先选择可用模型或手动输入模型 ID。')
    const step=demo ? 0.002 : $('stepPs').value ? Number($('stepPs').value) : null
    if(step!==null&&(!Number.isFinite(step)||step<=0))return msg('步长应为正数，单位为 ps/步。')
    if(!recipe)field.value=''
    const source=demo?demoFiles():new Map(files)
    const previous=follow?.scope===currentScope()&&!recipe?follow.details:null
    follow=null;cancelled=false;job=''
    msg(q,'me')
    const trace=make('div',log,'');trace.className='trace'
    const label=make('small',trace,demo?'本地示例 · 步长 0.002 ps/步':recipe?'本地示例 · 当前页面':engine==='rules'?'科研工作流 · 本地规则':modelId)
    const waiting=make('div',trace,'正在选择工具…');waiting.className='pending'
    const selectionKey=()=>[...chosen].join(',')
    let expected=current,expectedSelection=selectionKey(),lastId,done=false
    lock(true);scroll()
    try{
      if(timer&&!/播放|暂停|帧|轨迹/.test(q))stop()
      await check()
      const context={...window.analysisDesk.context(),
        blastp:!!(inventory.tools?.BLASTP&&inventory.db),pdb_chains:window.bioBlast.pdbChains(),
        vmd_desktop:!!inventory.vmdDesktop,pymol_desktop:!!inventory.pymolDesktop,is_1crn:idx===0,
        linked_pymol:window.links?.enabled('pymol')?window.bioDesktop.context():null,
        selected:chosen.size, frames:frameSlot===idx?frames.length:0,step_ps:step,
        native:Object.keys(names).filter(b=>inventory.tools?.[names[b]]&&(b!=='blast'||inventory.db)),
        files:[...source.values()].map(f=>({name:f.name,backend:f.backend,kind:f.kind,columns:f.header?.slice(0,30)}))
      }
      let req={project:projectID,query:q,provider:engine,model:modelId,port:$('port').value,context,previous}
      for(;;){
        if(cancelled)break
        const event=await rpc(req)
        job=event.id
        if(cancelled)break
        if(event.type==='pending'){req={id:job};continue}
        if(event.type==='call'){
          if(current!==expected&&!(event.backend==='vmd'&&frameSlot===idx))fail('结构已切换，停止本轮。')
          if(selectionKey()!==expectedSelection)fail('选区已改变，停止本轮。请确认选区后重新发送。')
          const {backend:b,seq,call}=event
          if(seq!==(lastId||0)+1)fail('回执序号异常，已停止。')
          lastId=seq
          const block=make('details',trace,'')
          make('summary',block,seq+'　'+names[b]+' · '+captions[call.tool])
          trace.append(waiting);waiting.textContent=call.tool==='desktop'?'等待桌面窗口载入…':call.tool==='blastp'?'正在查询本机 pdbaa…':'正在读取…';scroll()
          let receipt
          try{receipt=await perform(source,b,call)}
          catch(error){receipt={ok:false,error:error.message||'读取失败'}}
          if(b==='vmd'||call.tool==='load_sample'||call.tool==='frame'||call.tool==='view'&&call.args[0]==='重置')expected=current
          if(b==='pymol'&&call.tool!=='native'||call.tool==='frame')expectedSelection=selectionKey()
          block.className=receipt.ok?'success':'failure'
          make('pre',block,JSON.stringify({call,receipt},null,2))
          const line=make('div',trace,receipt.text||receipt.error);line.className='readout'+(receipt.ok?'':' problem')
          if(call.tool==='blastp'&&receipt.ok){
            const data=window.bioBlast.latest()
            make('button',trace,'查看比对表',()=>window.bioBlast.show(data)).className='reportLink'
          }
          trace.append(waiting);waiting.textContent='等待下一步…';scroll()
          req={id:job,seq,receipt};continue
        }
        done=true
        if(event.model)statusText.textContent='本次响应 · '+event.model
        const answer=event.text||'未返回结果。'
        if(event.type==='ask'){
          follow={scope:currentScope(),details:{query:q,asked:answer}}
          if(engine==='rules')field.value=q
        }
        label.textContent+=' · '+(event.type==='error'?'已停止':event.type==='ask'?'等待补充':(lastId||0)+' 步')
        if(!lastId)trace.remove()
        if(engine==='rules'&&lastId&&event.type==='answer')trace.classList.add('complete')
        else msg((event.type==='error'?'执行停止 · ':'')+answer)
        break
      }
      if(cancelled)msg('已停止本轮，已完成的操作保留。')
    }catch(error){
      msg(cancelled?'已停止本轮。':error.message||'无法连接科研工作流服务，请通过启动脚本打开新版网站。')
    }finally{
      if(!done&&job)rpc({id:job,cancel:true}).catch(()=>{})
      job='';waiting.remove();lock(false);scroll()
    }
  }
  $('abortFlow').onclick=()=>{cancelled=true}
  $('flowMode').hidden=fileMode
  $('flowMode').onclick=()=>switchMode(true)
  $('quickMode').onclick=()=>switchMode(false)
  provider.addEventListener('change',()=>{follow=null;note()})
  $('clear').addEventListener('click',()=>{follow=null})
  window.addEventListener('pagehide',()=>{
    if(job)fetch('/workflow',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},body:JSON.stringify({id:job,cancel:true})}).catch(()=>{})
  })
  const api={filenames:()=>[...files.keys()],latestSummary,
    attachments:()=>[...files.values()].map(({kind,backend,header})=>({kind,backend,hasTemp:header?.includes('TEMP')})),get enabled(){return enabled},send:start,include,examples}
  window.bioFlow=api
  switchMode(!fileMode)
  return api
})()
