// The service retains the live project in memory. Share data only, never scripts,
// HTML, API credentials, in-flight work, unsubmitted drafts or tool approvals.
window.deskLink = (() => {
  'use strict'
  const editor = !!window.bioDeskEditor
  let key = ''
  if (!editor) {
    const ticket = /^#workspace=([\w-]{43})$/.exec(location.hash)
    if (ticket) {
      key = ticket[1]
      history.replaceState(history.state, '', location.pathname + location.search)
      try { sessionStorage.setItem('biodesk.workspace', key) } catch {}
    } else if (!location.hash) {
      try { key = sessionStorage.getItem('biodesk.workspace') || '' } catch {}
    }
  }
  if (!editor && !key) return null
  const peer = crypto.randomUUID()
  const badge = make('button',document.querySelector('footer'),'连接项目…')
  badge.id = 'sharedState'
  badge.type = 'button'
  badge.style.cssText = 'color:#89e4cf;font-size:11px;line-height:17px;padding:2px 7px;border:1px solid #78ddba44;border-radius:7px;order:-1;flex:none'
  const modal = make('dialog',document.body,'')
  modal.style.cssText = 'max-width:min(470px,92vw);background:#1a1d2b;border:1px solid #494e65;color:#eef1ff;border-radius:14px;padding:20px'
  make('h3',modal,'共享项目')
  const note = make('p',modal,'')
  const row = make('div',modal,'')
  row.style.cssText='display:flex;gap:8px;flex-wrap:wrap'
  const keep = make('button',row,'保留本端并同步',()=>decide(true))
  const take = make('button',row,'载入服务中的版本',()=>decide(false))
  make('button',row,'关闭',()=>modal.close()).className='border'
  keep.className=take.className='border'
  let instance='', revision=-1, baseline=null, running=false, blocked=false, peers=0, failure=''
  let remoteSlot, lastFile=-1, fileCache='', geoStamp=-1, geoCache='', sourceStamp, sourceCache=''
  let localEdit=0, lastActivity=0
  const stringify=JSON.stringify
  const valid=i=>Number.isInteger(i)&&i>=0&&i<atoms.length
  const displayed=()=>frameSlot===idx&&!!frames.length
  function decisionState(){
    keep.disabled=take.disabled=running||bioFlow.busy||$('go').disabled
    modal.setAttribute('aria-busy',String(blocked&&running))
  }
  new MutationObserver(decisionState).observe($('go'),{attributes:true,attributeFilter:['disabled']})
  const update=()=>{
    const text=blocked?'版本冲突':failure?'待重连':revision<0?'连接项目…':peers>1?'项目已互通':'项目已连接'
    if(badge.textContent!==text)badge.textContent=text
    badge.style.color=blocked||failure?'#ffd483':'#89e4cf'
    badge.title=blocked?'另一端也有更改，请选择要保留的版本':failure||'当前浏览器和 VS Code 共用一个项目。点击查看连接状态。'
    keep.hidden=take.hidden=!blocked
    decisionState()
    note.textContent=failure||(blocked?'此窗口与另一端同时修改了项目。请选择保留此窗口的内容，或载入服务中的版本。当前草稿不会发送。':
      '当前连接 '+peers+' 个界面。已同步的内容包括结构、视角、选区、附件、对话和任务记录。关闭所有入口后，服务空闲 30 分钟会清除临时项目。重要结果请先导出。')
  }
  badge.onclick=()=>{update();modal.showModal()}
  let debounce
  function localChange(){
    clearTimeout(debounce)
    debounce=setTimeout(()=>sync(),225)
  }
  const noteEdit=event=>{
    if(event.target===badge||modal.contains(event.target))return
    localEdit++;lastActivity=performance.now();localChange()
  }
  for(const name of ['pointerdown','pointerup','keyup','input','wheel','change'])
    document.addEventListener(name,noteEdit,{capture:true,passive:true})
  // Reconstruct native disclosure widgets from data. Never import a peer's
  // DOM, handlers, pending prompts or executable markup.
  function sharedMessages(){
    const rows=[...log.children].filter(el=>el.matches('.me,.reply,.trace')).slice(-80)
    const examples=!!log.querySelector('.flowIntro,button.card')
    return {examples,rows:rows.map(el=>{
      const badge=el.querySelector(':scope > .commandLatency')
      const timing=badge?{elapsedMs:Number(badge.dataset.ms)}:{}
      if(!el.classList.contains('trace')){
        const text=badge?el.firstChild?.nodeValue||'':el.textContent
        return {kind:el.classList.contains('me')?'me':'reply',text:text.slice(0,8192),...timing}
      }
      const fields=[]
      let basic=4096,details=4096
      for(const node of el.children){
        if(node===badge)continue
        if(node.matches('small,.readout')){
          const t=node.textContent.slice(0,basic);basic-=t.length
          if(t)fields.push([node.matches('small')?'label':node.classList.contains('problem')?'error':'line',t])
        }else if(node.matches('details')){
          const name=(node.querySelector('summary')?.textContent||'').slice(0,Math.min(240,basic))
          basic-=name.length
          const raw=node.querySelector('pre')?.textContent||''
          const body=raw.length>details&&details?raw.slice(0,details-1)+'…':raw.slice(0,details)
          details-=body.length
          if(name)fields.push([node.classList.contains('failure')?'failed':'step',name,body])
        }
      }
      return {kind:'trace',complete:el.classList.contains('complete'),fields,...timing}
    })}
  }
  function resumeMessages(data){
    const prev=[...log.children].filter(el=>el.matches('.me,.reply,.trace')).slice(-80)
    const old=sharedMessages().rows
    if(data.examples)suggestions()
    else log.replaceChildren()
    for(const [i,row] of data.rows.slice(-80).entries()){
      if(prev[i]&&stringify(old[i])===stringify(row)){
        // Keep existing report buttons and expanded details in their own window.
        log.append(prev[i]);continue
      }
      if(row.kind!=='trace'){
        msg(String(row.text),row.kind==='me'?'me':'reply')
        showCommandLatency(log.lastElementChild,row.elapsedMs)
        continue
      }
      const trace=make('div',log,'')
      trace.className=row.complete?'trace complete':'trace'
      for(const [kind,title,text] of row.fields.slice(0,128)){
        if(kind==='step'||kind==='failed'){
          const block=make('details',trace,'')
          block.className=kind==='failed'?'failure':'success'
          make('summary',block,String(title))
          make('pre',block,String(text||'详情请在执行窗口查看。'))
        }else if(kind==='label')make('small',trace,String(title))
        else make('div',trace,String(title)).className=kind==='error'?'readout problem':'readout'
      }
      showCommandLatency(trace,row.elapsedMs)
    }
    if(data.rows.length)log.scrollTop=log.scrollHeight
  }
  function snapshot(){
    const movie=displayed()
    const source=movie?frames:samples[idx]
    if(sourceStamp!==source||!sourceCache||sourceCache.project!==projectID){
      sourceStamp=source
      sourceCache={project:projectID,data:stringify({project:projectID,label:model.options[idx]?.text||'结构',
        example:idx<=1?idx:null,format:formats[idx]||'pdb',sample:movie&&window.sampleDesk.active(),
        cifModel:formats[idx]==='cif'?window.bioData?.modelNumber(idx):undefined,
        pdbSource:bioFlow.pdbSource?.(idx),
        ...(movie?{frames}:{text:samples[idx]})})}
    }
    if(lastFile!==bioFlow.fileStamp()){
      lastFile=bioFlow.fileStamp()
      fileCache=stringify(bioFlow.sharedFiles())
    }
    if(geoStamp!==bioGeometry.revision){
      geoStamp=bioGeometry.revision
      geoCache=stringify(bioGeometry.share())
    }
    const view={frame:movie?frameNo:0,inputName:v.inputName?.(),style:mode,tint,appearance:v.appearance,ribbon:window.viewerLayout?.ribbon(),scope:scope.value,
      selected:[...chosen],hidden:[...hiddenAtoms],dyes:[...dyes],overrides:[...overrides],historyColors,
      selections:bioSelection.saveView(),camera:v.getView().slice(0,8).map(x=>+x.toFixed(6))}
    return {model:sourceCache.data,view:stringify(view),geometry:geoCache,files:fileCache,
      preferences:stringify({flow:bioFlow.enabled,step:$('stepPs').value,...webSettings()}),
      turns:stringify(bioFlow.turns()),operations:stringify(deskActivity.share()),
      tasks:stringify(analysisDesk.sharedTasks()),
      messages:stringify(sharedMessages())}
  }
  async function setModel(s){
    if(!/^[a-f\d-]{36}$/.test(s.project)||!['pdb','xyz','sdf','mol2','gro','cif'].includes(s.format))
      throw Error('无法识别共享结构')
    if(projectID===s.project)return
    const stamp=localEdit
    const prepared=s.format==='cif'?await window.bioData.parse(s.text,s.cifModel):null
    if(prepared&&(stamp!==localEdit||bioFlow.busy))throw Error('本端结构已更新，请重新同步。')
    stop()
    if(s.frames){
      if(s.sample)window.sampleDesk.loadDemo()
      else{trajectory(s.frames,s.label,undefined,s.format);remoteSlot=idx}
    }else if(s.example===0||s.example===1){
      load(s.example)
    }else{
      // Never reuse a user-imported slot when receiving another structure.
      if(remoteSlot==null||remoteSlot===frameSlot||remoteSlot===idx){
        remoteSlot=samples.push(s.text)-1
        model.add(new Option(s.label))
      }else{
        samples[remoteSlot]=s.text
        model.options[remoteSlot].text=s.label
      }
      formats[remoteSlot]=s.format
      if(prepared)await window.bioData.bind(remoteSlot,s.cifModel,prepared)
      load(remoteSlot)
    }
    if(idx===remoteSlot)bioFlow.bindPdbSource?.(idx,s.pdbSource)
    projectID=s.project
    window.links.changed()
    window.links.refresh()
    sourceStamp=null;geoStamp=-1
  }
  function setView(s){
    if(displayed()&&Number.isInteger(s.frame)&&s.frame>=0&&s.frame<frames.length&&frameNo!==s.frame){
      stop();frame(s.frame,true)
    }
    if(Number.isInteger(s.style)&&s.style>=0&&s.style<=3)mode=s.style
    tint=Object.hasOwn(colors,s.tint)?s.tint:''
    v.setAppearance?.(s.appearance)
    if(typeof s.inputName==='string'&&s.inputName!==v.inputName?.()){
      try{v.restoreInputName?.(s.inputName)}catch(e){msg(e.message)}
    }
    window.viewerLayout?.restoreRibbon?.(s.ribbon)
    if([...scope.options].some(o=>o.value===s.scope))scope.value=s.scope
    ;[chosen,hiddenAtoms].forEach((set,i)=>{
      set.clear()
      for(const n of (i?s.hidden:s.selected))if(valid(n))set.add(n)
    })
    dyes.clear();overrides.clear()
    for(const [i,color] of s.dyes)if(valid(i)&&/^#[a-f0-9]{6}$/i.test(color))dyes.set(i,color)
    for(const [i,style] of s.overrides)if(valid(i)&&['stick','sphere','line'].includes(style))overrides.set(i,style)
    historyColors.splice(0,historyColors.length,...s.historyColors.slice(-30).map(group=>group.filter(([i,c])=>valid(i)&&(!c||/^#[a-f0-9]{6}$/i.test(c)))))
    bioSelection.restore(s.selections,valid)
    first=null;ruling=false;clearTips();paint()
    if(s.camera.length===8&&s.camera.every(Number.isFinite))v.setView(s.camera.slice())
  }
  function preferences(s){
    if(bioFlow.enabled!==!!s.flow)$(s.flow?'flowMode':'quickMode').click()
    $('stepPs').value=s.step||''
    const before=webSettings()
    if(!['local','rules','cloud'].includes(s.provider))return
    if(before.provider===s.provider&&before.port===s.port&&before.model===s.model)return
    if(s.provider==='local'&&/^\d{1,5}$/.test(s.port))$('port').value=s.port
    provider.value=s.provider
    // Restore immediately without waiting for a catalog or using the other profile's ID.
    const id=s.model||profiles.get(s.provider)?.model||''
    const models=catalogs.get(s.provider)?.models||[]
    nextCatalog={models:id?[...new Set([id,...models])]:models,preferred:id}
    provider.onchange()
  }
  async function receive(changes){
    const a=Object.fromEntries(Object.entries(changes).map(([k,v])=>[k,JSON.parse(v)]))
    if(a.model)await setModel(a.model)
    if(a.preferences)preferences(a.preferences)
    if(a.files)bioFlow.resumeFiles(a.files)
    if(Object.hasOwn(a,'geometry'))bioGeometry.resume(a.geometry)
    if(a.view)setView(a.view)
    if(a.turns)bioFlow.resumeTurns(a.turns)
    if(a.operations)deskActivity.resume(a.operations)
    if(a.tasks)analysisDesk.resumeTasks(a.tasks)
    if(a.messages)resumeMessages(a.messages)
    window.links.refresh()
  }
  async function exchange(op,body={}){
    const r=await fetch('/shared',{method:'POST',headers:{'Content-Type':'application/json','X-BioDesk-Key':key},
      body:stringify({op,revision,peer,instance,...body})})
    if(!r.ok)throw Error(r.status===403?'服务已更换，请从 BioDesk 启动器重新打开。':
      r.status===413?'当前数据超过共享上限，请移除较大的附件再同步。':'共享项目未连接，正在重试。')
    return r.json()
  }
  // Configuration travels directly to the local service. It never enters
  // the shared project, action history, task tracker or model prompts.
  function cxSurface(body,signal){
    return fetch('/cx-surface',{method:'POST',headers:{'Content-Type':'application/json','X-BioDesk-Key':key},body:stringify(body),signal})
  }
  function cloudSettings(body){
    return fetch('/cloud',{method:'POST',headers:{'Content-Type':'application/json','X-BioDesk-Key':key},body:stringify(body)})
  }
  function skills(body){
    return fetch('/skills',{method:'POST',headers:{'Content-Type':'application/json','X-BioDesk-Key':key},body:stringify(body)})
  }
  function accept(reply){
    instance=reply.instance;revision=reply.revision;peers=reply.peers;failure=''
  }
  async function write(current,changes){
    const reply=await exchange('write',{changes})
    if(reply.conflict){blocked=true;return}
    accept(reply);baseline=current
  }
  async function decide(local){
    if(!blocked||running||bioFlow.busy||$('go').disabled)return
    running=true
    decisionState()
    try{
      const latest=await exchange('read',{revision:-1})
      if(!local)await receive(latest.changes)
      accept(latest);blocked=false
      const now=snapshot()
      if(local)await write(now,now)
      else baseline=now
      if(!blocked)modal.close()
    }catch(e){
      // A failed explicit resolution must not turn into an automatic overwrite.
      blocked=true
      failure=e.message
    }
    finally{running=false;update()}
  }
  async function sync(initial=false){
    if(running||blocked||bioFlow.busy||$('go').disabled||window.links.resuming()||
      (!initial&&performance.now()-lastActivity<150))return
    running=true
    try{
      const stamp=localEdit
      const current=snapshot()
      const changes=Object.fromEntries(Object.entries(current).filter(([k,v])=>baseline&&baseline[k]!==v))
      if(baseline&&Object.keys(changes).length){
        // Replacing a model also resets the slot-dependent session in the peer.
        const complete=changes.model||changes.preferences||changes.files||changes.geometry
        await write(current,complete?current:changes)
      }else{
        const reply=await exchange('read')
        if(stamp!==localEdit&&!initial||bioFlow.busy)return
        if(reply.revision===0){
          accept(reply)
          await write(current,current)
          if(blocked&&initial){
            // Two empty windows opened at the same time. Follow the first one.
            const state=await exchange('read',{revision:-1})
            await receive(state.changes);accept(state);blocked=false;baseline=snapshot()
          }
        }else{
          if(Object.keys(reply.changes).length){
            if(!initial&&baseline&&Object.values(snapshot()).some((v,i)=>v!==Object.values(current)[i]))return
            await receive(reply.changes)
            baseline=snapshot()
          }
          accept(reply)
        }
      }
    }catch(e){failure=e.message||'无法同步，正在重试'}
    finally{running=false;update()}
  }
  const ready=sync(true)
  // Each authenticated waiter wakes on the next revision, with a presence heartbeat.
  async function listen(){
    await ready
    while(true){
      if(!instance||blocked||failure){
        await new Promise(r=>setTimeout(r,2500))
        if(!blocked)await sync()
        continue
      }
      try{
        const start=revision
        const notice=await exchange('wait')
        if(notice.closed)break
        if(notice.revision!==revision||notice.instance!==instance){
          await sync()
          if(start===revision)await new Promise(r=>setTimeout(r,300))
        }else{
          peers=notice.peers
          update()
          if(start===revision)await sync()
        }
      }catch{failure='连接中断，正在重试。';update()}
    }
  }
  void listen()
  window.addEventListener('biodesk-state',localChange)
  window.addEventListener('focus',()=>sync())
  document.addEventListener('visibilitychange',()=>sync())
  return {ready,sync,cloudSettings,cxSurface,skills,get revision(){return revision},get connected(){return !!instance&&!failure&&!blocked}}
})()
