// Browser indices stay here. Only a requested PyMOL action resolves them to local PDB serials.
window.deskActivity=(()=>{
  const max=64, sources={web:'网页',pymol:'PyMOL',vmd:'VMD',player:'模拟回放',simulation:'模拟任务'}
  const actions={select:'选中',clear:'取消选择',color:'染色',uncolor:'清除配色',undo:'撤销染色',
    style:'局部显示',view:'切换显示',focus:'聚焦',hide:'隐藏',show:'取消隐藏',label:'标注',
    measure:'测距',save:'保存选区',remove:'删除选区名',frame:'定位',pause:'暂停',play:'播放',
    point:'选择曲线点',load:'载入轨迹',attach:'导入附件',file:'选用附件',detach:'移除附件',
    start:'提交模拟',finish:'模拟结束',open:'打开',peak:'温度峰值',low:'能量最低点'}
  const styles={stick:'球棍',sphere:'球体',line:'线框',reset:'默认样式'}
  const clip=(s,n=60)=>String(s??'').replace(/[\u0000-\u001f]/g,' ').slice(0,n)
  const key=()=>JSON.stringify([projectID,idx,provider.value,provider.value==='rules'?'':selectedModel(),
    provider.value==='local'?$('port').value:''])
  let scope=key(), number=0, epoch=0, entries=[], actor='', boundPlayer=null
  let enabled=saved('activity')!=='off'
  function clear(){
    scope=key();entries=[];epoch++;boundPlayer=null
    $('operationList').replaceChildren()
    update()
  }
  function sync(){
    if(scope!==key())clear()
  }
  function update(){
    $('operationTab').textContent='操作记录 · '+entries.length
    $('clearOperations').disabled=!entries.length||$('go').disabled
    $('historyBtn').title=enabled?'操作记录 '+entries.length+' 条 · 对话与回执':'操作记忆已关 · 对话与回执'
    $('historyBtn').classList.toggle('hasActivity',entries.length>0)
  }
  function describe(item){
    const detail=[actions[item.action]]
    if(item.detail)detail.push(item.detail)
    if(item.count)detail.push(item.count+' 个原子')
    if(item.frame!=null)detail.push(item.source==='player'&&item.frame===0?'初始结构':'第 '+item.frame+' 帧')
    return detail.join(' · ')
  }
  function add(action,{source='web',ids,detail,frame,metric,value,color,style,engine,version}={}){
    sync()
    if(!enabled||window.links?.resuming()||!actions[action])return
    const time=Date.now(), item={id:++number,source,action}
    if(actor&&source==='web')item.by=actor
    if(detail)item.detail=clip(detail,84)
    if(color)item.color=clip(color,12)
    if(style)item.style=clip(style,16)
    if(engine)item.engine=clip(engine,24)
    if(metric)item.metric=clip(metric,36)
    if(Number.isFinite(value))item.value=value
    if(Number.isInteger(frame))item.frame=frame
    if(Number.isInteger(version))item.version=version
    let target
    if(ids?.length){
      if(!ids.every(i=>Number.isInteger(i)&&i>=0&&i<atoms.length))return
      target=Uint32Array.from(ids)
      item.target='#'+item.id;item.count=ids.length
      item.sample=ids.slice(0,2).map(i=>clip(ident(atoms[i]),48))
      if(source==='web'&&frameSlot===idx)item.frame=frameNo+1
    }
    const last=entries.at(-1)
    // Keep only the landing point of a continuous drag. Never reuse an issued ID.
    if(action==='frame'&&last?.item.action==='frame'&&last.item.source===source&&
        last.item.by===item.by&&last.item.version===version&&time-last.time<240&&!$('go').disabled)entries.pop()
    entries.push({item,target,time})
    if(entries.length>max)entries.shift()
    update()
    if(source==='web'&&!actor)queueMicrotask(()=>window.links?.poll())
    window.recommendations?.refresh()
  }
  function atom(action,ids,extra={}){
    if(ids.length)add(action,{ids,...extra})
  }
  function color(ids,hex,source='web'){
    const name=Object.keys(colors).find(k=>colors[k]===hex?.toLowerCase())
    atom(hex?'color':'uncolor',ids,{source,color:name||hex,detail:name?name+'色':hex})
  }
  function resolve(ref){
    sync()
    const hit=entries.find(e=>e.item.target===ref)
    if(!hit?.target)throw Error('操作 '+ref+' 没有可用的原子记录，或已过期。请从历史重新选择。')
    return Array.from(hit.target)
  }
  function serials(ids){
    if(!ids?.length||ids.length>atoms.length)return []
    const byId=new Map(atoms.map(a=>[a.serial,a.index]))
    if(byId.size!==atoms.length||new Set(ids).size!==ids.length||!ids.every(id=>Number.isInteger(id)&&byId.has(id)))return []
    return ids.map(id=>byId.get(id))
  }
  function desktopMol(data,prev,sent){
    if(!enabled||!data.summary||data.summary.atoms!==atoms.length)return
    const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
    if(!prev)add('open',{source:'pymol',detail:data.summary.style})
    if(!equal(data.selected,prev?.selected||[])&&!equal(data.selected,sent?.selected)){
      if(data.selected?.length)atom('select',serials(data.selected),{source:'pymol'})
      else if(prev?.selected?.length)add('clear',{source:'pymol'})
    }
    if(!equal(data.paint,prev?.paint||{})&&!equal(data.paint,sent?.paint)){
      const old=new Map()
      for(const [hex,ids] of Object.entries(prev?.paint||{}))for(const id of ids)old.set(id,hex)
      let changes=0
      for(const [hex,ids] of Object.entries(data.paint||{})){
        const fresh=ids.filter(id=>old.get(id)!==hex)
        for(const id of ids)old.delete(id)
        if(fresh.length&&/^#[a-f\d]{6}$/i.test(hex)&&++changes<=6)color(serials(fresh),hex,'pymol')
      }
      if(old.size)color(serials([...old.keys()]),null,'pymol')
    }
    if(prev&&prev.summary?.style!==data.summary.style&&sent?.mode!==data.mode)
      add('view',{source:'pymol',detail:data.summary.style})
  }
  function desktopVmd(data,prev,sent){
    if(!enabled||data.atoms!==atoms.length)return
    if(data.pick&&data.pick!==prev.pick)atom('select',serials([data.atom]),{source:'vmd',frame:data.frame})
    if('frame' in sent||'playing' in sent)return
    if(data.playing!==prev.playing)add(data.playing?'play':'pause',{source:'vmd',frame:data.frame})
    else if(!data.playing&&data.frame!==prev.frame)add('frame',{source:'vmd',frame:data.frame})
  }
  function replay(action,info){
    sync()
    if(!enabled||!info)return
    boundPlayer=info.version
    const detail=[info.engine,info.time_ps!=null?info.time_ps+' ps':'',info.temperature_K!=null?Number(info.temperature_K.toFixed(3))+' K':''].filter(Boolean).join(' · ')
    add(action,{source:'player',version:info.version,frame:info.frame,engine:info.engine,detail})
  }
  function player(){
    sync()
    const p=window.mdPlayer?.context()
    return enabled&&p&&p.version===boundPlayer?p:null
  }
  function mainFrame(action){
    if(frameSlot===idx&&frames.length)add(action,{frame:frameNo+1})
  }
  function asAgent(fn){
    const before=actor
    actor='agent'
    try{return fn()}finally{actor=before}
  }
  function archive(){
    sync()
    return entries.map(e=>e.item)
  }
  function relay(){
    sync()
    return {epoch,enabled,items:archive().slice(-8)}
  }
  function requestedSerials(lookup){
    sync()
    if(!enabled||lookup.epoch!==epoch||!window.bioDesktop.context())return []
    try{
      const ids=resolve(lookup.target).map(i=>atoms[i].serial)
      return serials(ids).length===ids.length?ids:[]
    }catch{return []}
  }
  function show(operations){
    sync()
    $('operationTab').setAttribute('aria-pressed',String(operations))
    $('turnTab').setAttribute('aria-pressed',String(!operations))
    $('historyList').hidden=$('turnInfo').hidden=operations
    $('operationPane').hidden=!operations
    if(!operations)return
    update()
    $('operationEnabled').checked=enabled
    $('operationEnabled').disabled=$('go').disabled
    const list=$('operationList')
    list.replaceChildren()
    if(!entries.length)make('p',list,enabled?'点选、染色或暂停轨迹后，相关操作会出现在这里。':'已停止记录新操作。')
    for(const {item,time} of [...entries].reverse()){
      const row=make('div',list,'');row.className='operationEntry'
      const body=make('div',row,'')
      const when=new Date(time).toLocaleTimeString('zh-CN',{hour12:false})
      make('small',body,'#'+item.id+'　'+sources[item.source]+(item.by?' · Agent':'')+'　'+when)
      make('strong',body,describe(item))
      if(item.sample)make('span',body,item.sample.join('，')+(item.count>2?' …':''))
      const ref='操作 #'+item.id
      const btn=make('button',row,'引用',()=>{
        const draft=field.value.trim()
        const text=item.target?ref+' 的原子':item.frame!=null?ref+' 对应的帧':ref
        field.value=draft?'针对'+text+'，'+draft:item.target?'聚焦'+text:item.frame!=null?'回到'+text:'解释'+ref
        $('historyPanel').close()
        field.focus();field.dispatchEvent(new Event('input',{bubbles:true}))
        if(!draft&&item.target)field.setSelectionRange(0,2)
      })
      btn.disabled=$('go').disabled
      btn.title='填入指令，编辑后再发送'
      btn.setAttribute('aria-label','引用'+ref)
    }
  }
  $('turnTab').onclick=()=>show(false)
  $('operationTab').onclick=()=>show(true)
  $('clearOperations').onclick=()=>{clear();show(true)}
  $('operationEnabled').onchange=e=>{
    enabled=e.target.checked;save('activity',enabled?'on':'off')
    clear();show(true)
  }
  update()
  function resume(records){
    clear()
    if(!enabled)return
    for(const {item,target,time} of records.slice(-max)){
      if(!Number.isSafeInteger(item.id)||!Object.hasOwn(actions,item.action))continue
      if(target&&!target.every(i=>Number.isSafeInteger(i)&&i>=0&&i<atoms.length))continue
      entries.push({item,target:target?Uint32Array.from(target):undefined,time})
      number=Math.max(number,item.id)
    }
    update()
  }
  function share(){
    sync()
    return entries.map(({item,target,time})=>({item,target:target&&Array.from(target),time}))
  }
  return {add,atom,color,resolve,clear,sync,show,mainFrame,desktopMol,desktopVmd,asAgent,archive,relay,requestedSerials,player,replay,share,resume,
    epoch:()=>{sync();return epoch},
    localStyle:(ids,style)=>atom('style',ids,{style,detail:styles[style]}),
    stamp:()=>{sync();return [epoch,entries.at(-1)?.item.id,player()?.frame]},
    get enabled(){return enabled}}
})()
