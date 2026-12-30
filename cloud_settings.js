// API keys stay in this dialog until an explicit test or save. Do not use the
// workflow/analysis request path or serialize drafts with the shared project.
(() => {
  'use strict'
  const dialog=$('cloudPanel'), base=$('cloudBase'), secret=$('cloudKey'), field=$('cloudModel')
  const trigger=$('cloudOpen'), test=$('cloudTest'), apply=$('cloudSave'), clear=$('cloudClear')
  const reveal=$('cloudReveal'), options=$('cloudOptions'), expand=$('cloudExpand'), feedback=$('cloudFeedback')
  let kind='cloud'
  let current=null, epoch=0, ids=[], filtered=[], active=-1, locked=false, confirmClear=false
  let operation='', edited=false, typedModel=false, boundKey=false, connectionError=''
  const offline=window.bioDeskEditor
    ?'未连上设置服务。可继续填写并重连。若刚更新过插件，请保存草稿后重新加载整个 VS Code 窗口。'
    :'未连上设置服务。可继续填写并重连。若仍未连接，请从 BioDesk 启动器重新打开网页。'
  if(location.protocol==='file:'){
    trigger.disabled=true
    trigger.title='请从 BioDesk 启动器或 VS Code 打开工作台'
    return
  }

  function tell(message,kind=''){
    feedback.textContent=message
    feedback.dataset.kind=kind
  }
  function hideSecret(){
    secret.type='password'
    reveal.textContent='显示'
    reveal.setAttribute('aria-pressed','false')
  }
  function updateExpand(){
    // Opening a list must never submit a draft endpoint or key.
    expand.disabled=!!operation||!ids.length
    expand.title=ids.length?'展开模型列表':'点击「测试连接并获取模型」查看列表。'
    expand.setAttribute('aria-expanded',String(!options.hidden))
  }
  function cancelClear(){
    if(!confirmClear)return
    confirmClear=false
    clear.textContent='清除本次配置'
    tell('')
  }
  function dismiss(){
    // Clear the inputs synchronously. The dialog's close event is queued.
    secret.value=base.value=field.value=''
    hideSecret()
    dialog.close()
  }
  function pending(state){
    operation=state
    locked=state==='save'||state==='clear'
    // Reading settings and listing models are independent of the user's draft.
    for(const el of [base,secret,field,reveal,$('cloudClose'),$('cloudCancel')])el.disabled=locked
    test.disabled=!!state
    updateExpand()
    apply.disabled=clear.disabled=!!state||!current
    test.textContent=state==='test'?'正在获取模型…':state==='status'?'正在连接…':current?'测试连接并获取模型':'重新连接'
    apply.textContent=state==='save'?'正在保存…':'保存并使用'
  }
  function closeList(){
    options.hidden=true
    updateExpand()
    field.setAttribute('aria-expanded','false')
    field.removeAttribute('aria-activedescendant')
    active=-1
  }
  function mark(index){
    if(active!==-1)options.children[active]?.setAttribute('aria-selected','false')
    active=index
    const choice=options.children[active]
    if(!choice||!filtered.length){
      field.removeAttribute('aria-activedescendant')
      return
    }
    choice.setAttribute('aria-selected','true')
    field.setAttribute('aria-activedescendant',choice.id)
    choice.scrollIntoView({block:'nearest'})
  }
  function showList(all=false){
    if(!ids.length||field.disabled)return
    const word=field.value.trim().toLowerCase()
    filtered=all?ids:ids.filter(id=>id.toLowerCase().includes(word))
    const fragment=document.createDocumentFragment()
    for(let i=0;i<filtered.length;i++){
      const el=document.createElement('div')
      el.id='cloudOpt'+i
      el.setAttribute('role','option')
      el.setAttribute('aria-selected','false')
      el.dataset.index=String(i)
      el.textContent=filtered[i]
      fragment.append(el)
    }
    if(!filtered.length){
      const hint=document.createElement('div')
      hint.textContent='没有匹配项，可保留手动输入的 ID'
      hint.className='cloudEmpty'
      fragment.append(hint)
    }
    options.replaceChildren(fragment)
    options.hidden=false
    updateExpand()
    field.setAttribute('aria-expanded','true')
    active=-1
    mark(filtered.length?Math.max(0,filtered.indexOf(field.value)):-1)
    $('cloudCount').textContent=filtered.length===ids.length?ids.length+' 个可用模型':filtered.length+' / '+ids.length+' 个模型'
    if(options.getBoundingClientRect().bottom>dialog.getBoundingClientRect().bottom-15)
      options.scrollIntoView({block:'nearest'})
  }
  function select(index){
    if(!filtered[index])return
    cancelClear()
    field.value=filtered[index]
    typedModel=false
    field.focus()
    closeList()
    $('cloudCount').textContent=ids.length+' 个可用模型'
  }
  function updateKey(){
    const same=!!current?.configured&&base.value.trim().replace(/\/+$/,'')===current.base
    $('cloudKeyState').textContent=same?'已配置 · 留空沿用':''
    secret.placeholder=same?'如需更换，请输入新的密钥':'粘贴 API Key，无需输入 Bearer'
  }
  function resetModels(){
    ids=[]
    filtered=[]
    if(!typedModel)field.value=''
    closeList()
    $('cloudCount').textContent=''
    confirmClear=false
    clear.textContent='清除本次配置'
    if(connectionError)tell(connectionError,'error')
    else if(operation!=='status')tell('点击「测试连接并获取模型」查看列表。')
  }
  function editedEndpoint(){
    edited=true
    // Ignore a result requested for an earlier key or URL, even if the
    // user subsequently changes the fields back to the original values.
    if(operation==='test'){++epoch;pending('')}
    resetModels()
  }
  function setModels(data){
    ids=Array.from(new Set(data.filter(id=>typeof id==='string'&&!!id)))
    const other=id=>/(?:image|embedding|audio|whisper|tts|moderation|rerank|dall-e|video)/i.test(id)
    ids.sort((a,b)=>Number(other(a))-Number(other(b))||a.localeCompare(b,undefined,{numeric:true}))
    updateExpand()
    $('cloudCount').textContent=ids.length?ids.length+' 个可用模型':''
  }
  async function request(body){
    const response=window.deskLink?.cloudSettings
      ?await window.deskLink.cloudSettings(body)
      :await fetch('/cloud',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
    if(response.status===403)return {error:'会话已失效。请从 BioDesk 启动器或插件重新打开工作台。',offline:true}
    if(!response.ok)throw Error()
    return response.json()
  }
  // Only public metadata is cached. Requests never contain a key from the other profile.
  async function primeProfiles(){
    await window.deskLink?.ready
    const stamp=generation
    let startupLocal=null, startupCloud=null
    await Promise.all(['local','cloud'].map(async key=>{
      try{
        const d=await request({op:'status',provider:key})
        if(d.revision&&!profiles.has(key))cacheProfile(key,d)
        if(key==='local'&&d.startupLocal&&d.configured&&d.model&&!d.session)startupLocal=d
        if(key==='cloud'&&d.startupCloud&&d.configured&&d.model&&!d.session)startupCloud=d
      }catch{}
    }))
    if(stamp!==generation||window.bioFlow?.busy)return
    // Only initialize a fresh workspace. Joining an active project keeps its selection.
    if((startupCloud||startupLocal)&&window.deskLink?.revision===1&&!dialog.open&&!provider.disabled){
      const initial=startupCloud||startupLocal
      useProfile(startupCloud?'cloud':'local',initial,[initial.model])
      return
    }
    if(provider.value==='rules')return
    const p=profiles.get(provider.value)
    if(p?.configured&&p.model){
      const prev=selectedModel()
      const data=catalogs.get(provider.value)
      if(prev&&prev!==p.model&&data.models.includes(prev))return
      configureModels({...data,preferred:p.model})
    }
  }
  if(typeof cacheProfile==='function')void primeProfiles()
  async function act(op,saveAfter=false){
    const stamp=++epoch
    closeList()
    hideSecret()
    pending(op)
    const body={op,provider:kind,revision:current?.revision}
    if(op==='test'||op==='save'){
      body.base=base.value.trim()
      body.key=secret.value.trim()
      if(body.key)boundKey=true
      if(op==='save')body.model=field.value.trim()
    }
    if(op==='status')tell('正在读取设置，可直接填写。')
    if(op==='test')tell('仅获取模型列表，不发送项目数据。')
    let data,timer
    try{
      const timeout=new Promise((_,reject)=>{
        timer=setTimeout(()=>reject(new Error()),op==='status'?5000:20000)
      })
      data=await Promise.race([request(body),timeout])
      if(!data||typeof data!=='object'||(!data.error&&(
        op==='test'?!Array.isArray(data.models):!data.revision)))throw Error()
    }
    catch{data={error:offline,offline:true}}
    finally{clearTimeout(timer);delete body.key}
    if(stamp!==epoch||!dialog.open)return
    if(data.error){
      if(op==='status'||data.offline||data.stale){
        connectionError=data.error
        current=null
        confirmClear=false
        clear.textContent='清除本次配置'
        clear.hidden=true
        updateKey()
      }
      pending('')
      tell(data.error,'error')
      if(op==='test')setModels([])
      return
    }
    if(op==='status'){
      current=data
      if(data.startupLocal||data.startupCloud){
        $('cloudPrivacy').textContent='默认配置来自这台 Mac 的登录钥匙串。此处的修改仅对本次会话有效，不会改写钥匙串。'
      }
      connectionError=''
      clear.hidden=!data.session
      if(!edited){
        base.value=data.base||''
        const fromPage=provider.value===kind&&data.configured?selectedModel():''
        field.value=fromPage||data.model||''
        if(provider.value===kind&&data.configured)setModels([...list.options].map(e=>e.value).filter(id=>id&&id!==':manual'&&id!==':auto'))
      }
      updateKey()
      pending('')
      tell(edited?'已连接。请确认填写的内容，再测试或保存。':data.configured?'已配置。可刷新模型列表或更换接口。':'只读取模型列表，不发送项目数据。')
    }else if(op==='test'){
      base.value=data.base
      updateKey()
      setModels(data.models)
      pending('')
      if(!typedModel&&kind==='local'&&ids.length===1){
        field.value=ids[0]
        tell('连接成功，已选择 '+ids[0],'ok')
        if(saveAfter)return act('save')
        return
      }
      tell('连接成功，请在下方选择模型。','ok')
      if(![base,secret].includes(document.activeElement)){
        field.focus()
        showList(!typedModel)
      }
    }else{
      pending('')
      dismiss()
      if(op==='clear'){
        catalogs.delete(kind)
        cacheProfile(kind,data)
        save(kind,'');save(kind+'.id','')
        provider.value='rules'
        provider.dispatchEvent(new Event('change',{bubbles:true}))
        msg(data.configured?'已清除本次配置，恢复启动时的接口设置。已切换为手动操作。':'已清除本次配置，已切换为手动操作。')
      }else{
        useProfile(kind,data,ids.slice())
      }
    }
  }
  function validate(save){
    if(operation)return
    cancelClear()
    // Reconnect only reads the revision. Never submit a draft on a retry.
    if(!current)return void act('status')
    if(!base.value.trim()){tell('请填写服务商的 API 根地址。','error');base.focus();return}
    if(!secret.value.trim()&&(!current.configured||base.value.trim().replace(/\/+$/,'')!==current.base)){
      tell('请填写 API Key。更换地址后需要重新填写密钥。','error')
      secret.focus()
      return
    }
    if(save&&kind==='local'&&!field.value.trim()&&!ids.length){
      typedModel=false
      return void act('test',true)
    }
    if(save&&!field.value.trim()){
      tell(ids.length?'请从下方选择模型。':'先获取模型列表，或直接填写模型 ID。','error')
      field.focus()
      showList(true)
      return
    }
    void act(save?'save':'test')
  }
  trigger.onclick=()=>{
    if(dialog.open)return
    kind=provider.value==='local'?'local':'cloud'
    const local=kind==='local'
    $('cloudTitle').textContent=local?'本地模型设置':'云端 API 设置'
    $('cloudHelp').textContent=local?'连接本机或远程部署的模型。请使用完整的 OpenAI 兼容接口地址。':'连接 ChatGPT 或其他兼容 OpenAI 的云端服务。'
    $('cloudPrivacy').textContent='密钥只在本次服务运行期间使用，不写入项目。保存后使用'+(local?'本地模型接口。远程部署请使用 HTTPS。':'云端 API。')
    base.placeholder=local?'https://your-server.example/v1':'https://api.openai.com/v1'
    current=null
    edited=typedModel=boundKey=false
    connectionError=''
    resetModels()
    clear.hidden=true
    base.value=secret.value=field.value=''
    hideSecret()
    updateKey()
    dialog.showModal()
    void act('status')
    base.focus()
  }
  $('cloudClose').onclick=$('cloudCancel').onclick=()=>{if(!locked)dismiss()}
  dialog.addEventListener('cancel',event=>{
    event.preventDefault()
    if(!options.hidden)closeList()
    else if(!locked)dismiss()
  })
  dialog.addEventListener('close',()=>{
    // The browser may dispatch a previous close after a rapid reopen.
    if(dialog.open)return
    ++epoch
    secret.value=base.value=field.value=''
    current=null
    ids=[];filtered=[]
    closeList()
    options.replaceChildren()
    hideSecret()
    pending('')
  })
  base.addEventListener('input',()=>{
    const removed=!!secret.value&&boundKey
    if(removed){secret.value='';boundKey=false}
    hideSecret()
    editedEndpoint()
    updateKey()
    if(removed&&!connectionError)tell('地址已修改，请重新填写密钥。')
  })
  secret.addEventListener('input',()=>{
    boundKey=!!base.value.trim()&&!!secret.value
    editedEndpoint()
  })
  reveal.onclick=()=>{
    if(secret.type==='text')return hideSecret()
    reveal.textContent='隐藏'
    reveal.setAttribute('aria-pressed','true')
    secret.type='text'
  }
  test.onclick=()=>validate(false)
  apply.onclick=()=>validate(true)
  clear.onclick=()=>{
    if(confirmClear)return void act('clear')
    confirmClear=true
    clear.textContent='确认清除'
    tell('两个界面将恢复启动时的配置。再次点击确认。')
  }
  field.addEventListener('input',()=>{cancelClear();edited=typedModel=true;showList(false)})
  field.addEventListener('click',()=>showList(true))
  field.addEventListener('keydown',e=>{
    if(e.isComposing)return
    if(e.key==='ArrowUp'||e.key==='ArrowDown'){
      e.preventDefault()
      if(options.hidden){showList(true);return}
      if(filtered.length)mark((active+(e.key==='ArrowUp'?-1:1)+filtered.length)%filtered.length)
    }else if(e.key==='Enter'&&!options.hidden){
      e.preventDefault()
      if(active>=0)select(active)
      else closeList()
    }else if(e.key==='Escape'&&!options.hidden){
      e.preventDefault()
      e.stopPropagation()
      closeList()
    }else if(e.key==='Tab')closeList()
  })
  options.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse')e.preventDefault()})
  options.addEventListener('click',e=>{
    const item=e.target.closest('[role=option]')
    if(item)select(Number(item.dataset.index))
  })
  expand.onclick=()=>{
    if(!ids.length||operation)return
    field.focus()
    if(options.hidden)showList(true)
    else closeList()
  }
  // Collapsing the list on pointerdown moves the centered dialog before
  // pointerup, so a click on Test/Save or another input can miss its target.
  dialog.addEventListener('click',e=>{if(!$('cloudPicker').contains(e.target))closeList()})
  dialog.addEventListener('keydown',e=>{
    // The VS Code webview also forwards Select All to the extension host.
    // A delayed second selection can erase the first characters typed.
    if(window.bioDeskEditor&&[base,secret,field].includes(e.target)&&(e.ctrlKey||e.metaKey)&&
       !e.altKey&&!e.shiftKey&&!e.isComposing&&(e.code==='KeyA'||e.key.toLowerCase()==='a')){
      e.preventDefault()
      e.stopPropagation()
      e.target.select()
      return
    }
    if(e.key==='Enter'&&(e.target===base||e.target===secret)&&!e.isComposing){
      e.preventDefault()
      if(e.target===base)secret.focus()
      else{field.focus();validate(false)}
    }
  })
})()
