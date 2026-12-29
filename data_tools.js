// BioDesk 2.0. Only the local /data service receives files. Agent receipts are
// projections with explicit source lines and units, never opaque upload handles.
window.bioData=(()=>{
  const structures=new Map(), sources=new WeakMap()
  const ext=f=>f.name.toLowerCase().split('.').at(-1)
  const fail=message=>{throw Error(message)}
  async function rpc(params){
    if(location.protocol==='file:')fail('请启动 BioDesk 本机服务以使用数据工具。')
    const data=await (await post('data',params)).json()
    if(data.error)fail(data.error)
    return data
  }

  // Keep mmCIF itself available to Mol* and exports. Never round-trip through
  // PDB, whose single-character chain and numeric fields lose site identities.
  const handlesOne=f=>['cif','mmcif'].includes(ext(f))
  const modelNumber=i=>structures.get(i)?.model
  const parse=(text,model)=>rpc({op:'structure',text,model:model==null?undefined:String(model)})
  async function bind(i,model,prepared){
    const text=samples[i]
    const data=prepared||await parse(text,model)
    if(samples[i]!==text||formats[i]!=='cif')fail('结构已切换。')
    structures.set(i,data)
  }
  async function exportCif(){
    if(formats[idx]!=='cif'||!structures.has(idx))fail('请先载入 mmCIF 文件。')
    const text=samples[idx]
    if(!window.bioGeometry?.dirty)return text
    const points=atoms.map(a=>[a.site.id,a.x,a.y,a.z])
    return (await rpc({op:'export',text,model:modelNumber(idx),points})).text
  }
  function modelFor(i){
    const data=structures.get(i)
    if(!data||formats[i]!=='cif')return null
    const points=data.records.map(row=>Object.fromEntries(data.columns.map((k,n)=>[k,row[n]])))
    const m=v.addModel()
    try{
      m.addAtoms(points.map((site,k)=>{
        const {x,y,z}=site,raw=site.authSeq||site.labelSeq
        const elem=site.elem.slice(0,1).toUpperCase()+site.elem.slice(1).toLowerCase()
        return {serial:k+1,index:k,site:{...site,model:data.model},x,y,z,elem,
          atom:site.authAtom||site.labelAtom,chain:site.authChain||site.labelChain,
          icode:site.ins,altLoc:site.alt,resn:site.authComp||site.labelComp,
          resi:raw&&Number.isSafeInteger(+raw)?+raw:raw,hetflag:site.group==='HETATM',
          bonds:[],bondOrder:[],properties:{}}
      }))
      return m
    }catch(e){v.removeModel(m);throw e}
  }
  async function importFiles(files){
    for(const file of files){
      if(!handlesOne(file)||file.size>24000000)fail('请选择 24 MB 以内的 mmCIF 文件。')
      const text=await file.text(),data=await rpc({op:'structure',text})
      const slot=samples.push(text)-1
      model.add(new Option(file.name));formats[slot]='cif';structures.set(slot,data)
      try{load(slot);panel.hidden=true}
      catch(error){structures.delete(slot);samples.pop();delete formats[slot];model.remove(slot);throw error}
      $('info').textContent='Gemmi · mmCIF · 模型 '+data.model+' / '+Object.keys(data.models).length
      msg('Gemmi 已载入 '+file.name+' · 模型 '+data.model+' · '+data.records.length+' 条原子记录。可在数据与分析中查看原始标识。')
    }
  }

  // Each chunk has its own typed coordinate array. The source and read handle
  // remain in this tab; the player and tool context only get numeric bounds.
  let active=null,readVersion=0
  const acceptsTrack=list=>list.some(f=>['xtc','dcd'].includes(ext(f)))
  async function readTrack(list,progress,live){
    const tracks=list.filter(f=>acceptsTrack([f]))
    const pdbs=list.filter(f=>['pdb','ent'].includes(ext(f)))
    const logs=list.filter(f=>['log','out','csv','xvg'].includes(ext(f)))
    if(tracks.length!==1||pdbs.length>1||logs.length>1||1+pdbs.length+logs.length!==list.length)
      fail('请选择一条轨迹，可配一份 PDB 和一份能量表。')
    if([...pdbs,...logs].some(f=>f.size>32000000))fail('配套 PDB 或能量表限 32 MB。')
    const file=tracks[0],pdb=pdbs[0]?await pdbs[0].text():''
    const metrics=logs[0]?window.mdFiles.measurements(await logs[0].text()):null
    const {token,chunkSize}=await rpc({op:'begin',kind:ext(file),size:file.size})
    try{
      for(let at=0;at<file.size;){
        if(!live())fail('轨迹导入已停止。')
        progress('MDAnalysis · 上传至本机服务 '+Math.round(at/file.size*100)+'%')
        const chunk=window.mdFiles.b64(await file.slice(at,at+chunkSize).arrayBuffer())
        const receipt=await rpc({op:'append',token,offset:at,chunk})
        if(receipt.offset!==Math.min(at+chunkSize,file.size))fail('上传中断，已停止读取。')
        at=receipt.offset
      }
      progress('MDAnalysis · 正在索引轨迹…')
      return await page({token,pdb,metrics,title:file.name},1)
    }catch(e){void rpc({op:'close',token}).catch(()=>{});throw e}
  }
  async function page(source,first){
    const r=await rpc({op:'window',token:source.token,first,count:120})
    const {atoms,rows,last,total,width,boxes}=r,{pdb,title,metrics}=source
    if(r.first!==first||rows.length!==last-first+1)fail('轨迹窗口回执不一致。')
    if(pdb&&pdb.split('\n').filter(l=>l.startsWith('ATOM  ')||l.startsWith('HETATM')).length!==atoms)
      fail('PDB 与轨迹的原子数不同，请选择配套结构。')
    const coords=new Float32Array(Uint8Array.from(atob(r.xyz),c=>c.charCodeAt(0)).buffer)
    if(coords.length!==rows.length*atoms*3)fail('轨迹坐标长度无效。')
    const d={atoms,rows,pdb,coords,engine:r.kind,title,boxes,window:{first,last,total,width}}
    if(metrics){
      try{window.mdFiles.align(d,metrics)}
      catch(e){
        if(e.message!=='没有找到时间对应的温度或能量记录。')throw e
        d.warning='当前分段没有相应的能量记录。'
      }
    }
    d.timed=d.rows.every((row,i)=>Number.isFinite(row[1])&&(!i||row[1]>d.rows[i-1][1]))
    d.thermal=d.rows.some(r=>Number.isFinite(r[2]))
    d.energy=d.rows.some(r=>r.slice(3).some(Number.isFinite))
    sources.set(d,source)
    return d
  }
  function release(d){
    const source=sources.get(d)
    if(source)void rpc({op:'close',token:source.token}).catch(()=>{})
    sources.delete(d)
  }
  async function seek(n,autoplay=false){
    const player=window.mdPlayer,d=player.current(),source=sources.get(d)
    if(!source||!Number.isInteger(n)||n<1||n>d.window.total)fail('目标帧超出当前轨迹范围。')
    const serial=++readVersion
    player.pause()
    if(n>=d.window.first&&n<=d.window.last)player.jump(n-d.window.first)
    else{
      const first=n-(n-1)%d.window.width
      const next=await page(source,first)
      if(player.current()!==d||serial!==readVersion||!$('mdStudio').open)return
      window.mdStudio.display(next,null,n-first)
    }
    if(autoplay&&n<d.window.total)player.play()
  }
  function advance(d){
    if(!sources.has(d))return false
    const {last,total}=d.window
    if(last===total&&(d.window.first===1||$('mdLoop').getAttribute('aria-pressed')!=='true'))return false
    seek(last===total?1:last+1,true).catch(e=>{$('dataPbcResult').textContent=e.message})
    return true
  }
  const sameSource=(d,other)=>sources.has(d)&&sources.get(d)===sources.get(other)
  function canMeasure(){return sources.has(window.mdPlayer?.current())}
  async function distance([a,b,boundary]){
    const player=window.mdPlayer,d=player.current(),source=sources.get(d)
    if(!source)fail('请先用 MDAnalysis 打开 DCD 或 XTC 轨迹。')
    player.pause()
    const frame=d.window.first+player.index()
    const result=await rpc({op:'distance',token:source.token,a,b,boundary,frame})
    if(player.current()!==d||frame!==d.window.first+player.index())fail('当前轨迹帧已改变。')
    const text=['MDAnalysis','第 '+frame+' 帧',a+' ↔ '+b,boundary==='pbc'?'最小镜像':'直线',
      Number(result.distance.toFixed(5))+' Å'].join(' · ')
    return {ok:true,result,text}
  }
  function shown(d){
    if(active&&sources.get(active)!==sources.get(d))release(active)
    active=d.window?d:null
    $('dataWindow')?.remove()
    if(!active)return
    const {first,last,total,width}=d.window
    const node=document.createElement('div');node.id='dataWindow'
    $('mdCaption').before(node)
    $('mdDcd').hidden=true
    const row=make('div',node,'');row.className='dataRow'
    make('strong',row,'MDAnalysis')
    make('span',row,first+'–'+last+' / '+total+' 帧')
    const number=(parent,name,n,max)=>{
      const input=make('input',parent,'');input.setAttribute('aria-label',name)
      Object.assign(input,{type:'number',step:1,min:1,max,value:n})
      return input
    }
    const go=n=>seek(n).catch(e=>{output.textContent=e.message})
    make('button',row,'上一段',()=>go(Math.max(1,first-width))).disabled=first===1
    make('button',row,'下一段',()=>go(last+1)).disabled=last===total
    const target=number(row,'轨迹全局帧号',first,total)
    make('button',row,'定位',()=>go(+target.value))
    const measure=make('div',node,'');measure.className='dataRow'
    make('span',measure,'原子序号（从 1 开始）')
    const a=number(measure,'第一个原子位置',1,d.atoms),b=number(measure,'第二个原子位置',2,d.atoms)
    const type=make('select',measure,'');type.setAttribute('aria-label','距离计算方式')
    type.add(new Option('周期最小镜像','pbc'));type.add(new Option('直线距离','direct'))
    if(!d.boxes.some(Boolean))type.value='direct'
    make('button',measure,'测距',async()=>{
      try{output.textContent=(await distance([+a.value,+b.value,type.value])).text}
      catch(e){output.textContent=e.message}
    })
    const output=make('small',node,'统计、导出和发送到主视图仅覆盖当前分段。')
    output.id='dataPbcResult';output.setAttribute('role','status')
  }

  function project(map,name,key,column){
    const file=map.get(name)
    if(!file?.rows||!file.header||!file.lineNumbers)fail('请先附加带列名的数值表 '+String(name)+'。')
    const index=field=>file.header.findIndex(x=>x.toLowerCase()===field.toLowerCase())
    const k=index(key),v=index(column)
    if(k<0||v<0)fail(name+' 列名不匹配。可选列为 '+file.header.join('、'))
    return {file:name,key:file.header[k],column:file.header[v],keyUnit:file.units[k],unit:file.units[v],
      keys:file.rows.map(row=>row[k]),values:file.rows.map(row=>row[v]),lines:file.lineNumbers}
  }
  function query(map,args,limit=40,offset=0){
    if(args.length!==7||!args.every(s=>typeof s==='string'))fail('请给出两表的文件、键、取值列和查询模式。')
    return rpc({op:'join',left:project(map,...args.slice(0,3)),right:project(map,...args.slice(3,6)),
      mode:args[6],limit,offset})
  }
  function summary(r){
    return 'DuckDB · '+r.left.file+' ↔ '+r.right.file+' · '+r.matched+' / '+r.count+' 条匹配'+
      (r.matched<r.count?' · 右表缺失值留空，未插值':'')
  }
  function columnTitle(t){return t.column+(t.unit?' ('+t.unit+')':'')}
  async function join(map,args){
    const r=await query(map,args,6)
    const result={...r,columns:['key','leftValue','rightValue','leftLine','rightLine'],
      truncated:r.count>r.rows.length}
    const detail=r.rows.map(([k,a,b,i,j])=>k+' '+r.keyUnit+' · 左表行 '+i+' = '+a+' '+r.left.unit+
      (b==null?' · 右表未匹配':' · 右表行 '+j+' = '+b+' '+r.right.unit))
    return {ok:true,result,text:[summary(r),...detail].join('\n')}
  }

  function table(parent,columns,rows){
    const box=make('div',parent,'');box.className='dataScroll'
    const t=make('table',box,''),h=make('tr',make('thead',t,''),'')
    for(const c of columns)make('th',h,c)
    const body=make('tbody',t,'')
    for(const values of rows){
      const row=make('tr',body,'')
      for(const v of values)make('td',row,v==null||v===''?'—':String(v))
    }
  }
  function open(){
    if($('dataDesk')?.open)return
    const dialog=make('dialog',document.body,'');dialog.id='dataDesk'
    dialog.setAttribute('aria-label','数据与分析')
    dialog.onclose=()=>dialog.remove()
    const head=make('div',dialog,'');head.className='dataRow'
    make('strong',head,'数据与分析')
    make('button',head,'关闭',()=>dialog.close()).className='dataClose'
    const actions=make('div',dialog,'');actions.className='dataRow'
    const content=make('div',dialog,'')
    function fileButton(parent,label,accept,fn){
      const field=make('input',parent,'')
      field.type='file';field.hidden=true;field.multiple=true;field.accept=accept
      const button=make('button',parent,label,()=>field.click())
      field.onchange=async()=>{
        button.disabled=true
        try{await fn([...field.files])}
        catch(e){notice.textContent=e.message||'文件导入失败，请检查格式。'}
        finally{field.value='';button.disabled=false}
      }
    }
    fileButton(actions,'导入 mmCIF','.cif,.mmcif',async files=>{await importFiles(files);dialog.close()})
    fileButton(actions,'打开轨迹','.dcd,.xtc,.pdb,.ent,.csv,.log,.out,.xvg',async files=>{
      if(!acceptsTrack(files))fail('请选择 DCD 或 XTC 轨迹。')
      dialog.close();await window.mdStudio.importFiles(files)
    })
    fileButton(actions,'添加数据表','.csv,.log,.txt,.out,.xvg',async files=>{
      if(!window.bioFlow.enabled)fail('请先开启工作流模式，再添加数据表。')
      for(const file of files){
        if(file.size>3000000)fail('单张数据表限 3 MB。')
        window.bioFlow.include(file.name,await file.text())
      }
      draw()
    })
    const notice=make('div',dialog,'');notice.className='dataNotice';notice.setAttribute('role','status')
    function draw(){
      content.replaceChildren();notice.textContent=''
      if(structures.has(idx)){
        const info=structures.get(idx),sites=(chosen.size?[...chosen]:atoms.map(a=>a.index)).slice(0,16)
        make('h3',content,'Gemmi · 原子标识')
        const bar=make('div',content,'');bar.className='dataRow'
        make('small',bar,model.options[idx].text+' · '+(chosen.size?'当前选区':'前 '+sites.length+' 条原子记录'))
        make('button',bar,'导出 mmCIF 副本',async()=>{
          try{
            const text=await exportCif()
            saveFile(new Blob([text],{type:'chemical/x-mmcif'}),'BioDesk-coordinates.cif')
          }catch(e){notice.textContent=e.message||'导出未完成，请检查结构大小。'}
        })
        const models=Object.keys(info.models)
        if(models.length>1){
          const select=make('select',bar,'');select.setAttribute('aria-label','mmCIF 模型')
          for(const n of models)select.add(new Option('模型 '+n,n))
          select.value=info.model
          select.onchange=async()=>{
            const asset=idx;select.disabled=true
            try{
              const next=await rpc({op:'structure',text:samples[asset],model:select.value})
              if(idx!==asset||!dialog.open)return
              // Use a separate slot to keep edits, picks and provenance distinct.
              const slot=samples.push(samples[asset])-1
              model.add(new Option(model.options[asset].text.split(' · 模型 ')[0]+' · 模型 '+next.model))
              formats[slot]='cif';structures.set(slot,next)
              try{load(slot)}catch(e){
                structures.delete(slot);samples.pop();delete formats[slot];model.remove(slot);throw e
              }
              draw()
            }catch(e){notice.textContent=e.message;select.disabled=false}
          }
        }
        table(content,['网页 #','模型','原始 id','链 auth / label','残基 auth / label','插入码','原子 auth / label','备选位置'],
          sites.map(i=>{
            const s=atoms[i].site,pair=(a,b)=>(a||'—')+' / '+(b||'—')
            return [i+1,s.model,s.id,pair(s.authChain,s.labelChain),pair(s.authSeq,s.labelSeq),s.ins,
              pair(s.authAtom,s.labelAtom),s.alt]
          }))
      }
      make('h3',content,'DuckDB · 跨文件取数')
      const files=window.bioFlow?.tables?.()||[]
      if(files.length<2){
        make('p',content,'添加两份带列名的数据表，按步号、时间或帧号精确对齐。支持 NAMD、CHARMM 日志、XVG 和 CSV。')
        if(files.length)make('small',content,'已读入 '+files[0].name+' · '+files[0].rows.length+' 行')
        return
      }
      const sources=new Map(files.map(f=>[f.name,f]))
      const selectors=make('div',content,'');selectors.className='dataJoin'
      const select=(parent,label,options)=>{
        const box=make('label',parent,label),input=make('select',box,'')
        for(const [name,value] of options)input.add(new Option(name,value))
        return input
      }
      function fields(n){
        const file=select(selectors,n?'右表':'左表',files.map(f=>[f.name,f.name]))
        file.selectedIndex=n
        const key=select(selectors,'关联键',[]),column=select(selectors,'取值列',[])
        function sync(){
          const f=sources.get(file.value)
          for(const s of [key,column]){
            s.replaceChildren()
            for(const h of f.header)s.add(new Option(h,h))
          }
          column.selectedIndex=Math.min(1,f.header.length-1)
        }
        file.onchange=sync;sync()
        return ()=>[file.value,key.value,column.value]
      }
      const left=fields(0),right=fields(1)
      const row=make('div',content,'');row.className='dataRow'
      const mode=select(row,'筛选',[['全部左表行','all'],['左表最高值','max'],['左表最低值','min']])
      const button=make('button',row,'查询',()=>run(0))
      const output=make('div',content,'')
      let revision=0
      function invalidate(){revision++;button.disabled=false;output.replaceChildren();notice.textContent=''}
      selectors.addEventListener('change',invalidate)
      mode.onchange=invalidate
      async function run(offset){
        invalidate();const turn=revision;button.disabled=true
        try{
          const r=await query(sources,[...left(),...right(),mode.value],40,offset)
          if(turn!==revision)return
          make('p',output,summary(r))
          table(output,['关联键 '+r.keyUnit,columnTitle(r.left),columnTitle(r.right),'左表行号','右表行号'],r.rows)
          if(r.count>r.rows.length){
            const pager=make('div',output,'');pager.className='dataRow'
            make('button',pager,'上一页',()=>run(offset-40)).disabled=!offset
            make('span',pager,(offset+1)+'–'+(offset+r.rows.length)+' / '+r.count)
            make('button',pager,'下一页',()=>run(offset+40)).disabled=offset+r.rows.length>=r.count
          }
        }catch(e){if(turn===revision)notice.textContent=e.message||'查询失败，请检查服务状态。'}
        finally{if(turn===revision)button.disabled=false}
      }
    }
    draw();dialog.showModal()
  }
  return {open,sameSource,bind,parse,exportCif,modelNumber,modelFor,handlesOne,importFiles,acceptsTrack,readTrack,release,shown,canMeasure,distance,seek,advance,join}
})()
