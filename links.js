// Link native windows by the full random project and page IDs. The badge is display-only.
window.links=(()=>{
 const colors=['#74e5cd','#ffad80','#9ac5ff','#dfb6ff','#f5d976','#f9aaca','#b4e88c','#91d9fa']
 const mark=$('projectMark'),dialog=$('connections'),mol=window.bioDesktop,vmd=window.analysisDesk
 const url=new URL(location.href)
 const reload=performance.getEntriesByType('navigation')[0]?.type==='reload'?history.state?.biodesk:null
 const ticket=/^#join=([a-zA-Z0-9_-]{32})$/.exec(url.hash)?.[1]
 const page=reload?.page||crypto.randomUUID()
 const cx=window.bioChimeraX
 const names={web:'网页',pymol:'PyMOL',vmd:'VMD',chimerax:'ChimeraX'}
 const syncBoxes=[$('syncWeb'),$('syncMol'),$('syncVmd'),$('syncCx')]
 let members=[],version=-1,configuring=false,revision=0
 const participates=name=>members.includes(name)
 const enabled=name=>participates('web')&&participates(name)
 const available=name=>name==='web'||(name==='pymol'?!!mol.context():name==='vmd'?vmd.hasVMD():name==='chimerax'&&!!cx?.context())
 const chosenViews=()=>syncBoxes.filter(el=>!el.disabled&&el.checked).map(el=>el.value)
 const same=(a,b)=>a.length===b.length&&a.every(m=>b.includes(m))
 function showSync(){
   $('syncMol').disabled=!mol.context()
   $('syncVmd').disabled=!vmd.hasVMD()
   $('syncCx').disabled=!cx?.context()
   for(const box of syncBoxes)box.checked=!box.disabled&&members.includes(box.value)
   $('syncState').textContent=members.length?'正在同步　'+members.map(m=>names[m]).join(' ↔ '):'各个视图独立显示。打开或定位窗口不会启动同步。'
   $('syncViews').textContent=members.length?'同步中 · '+members.length+' 窗':'视图同步 · 关'
   $('syncViews').classList.toggle('syncing',members.length>0)
   $('syncViews').title=members.length?members.map(m=>names[m]).join(' ↔ ')+' · 点击修改或停止':'选择参与同步的窗口'
   syncHint()
 }
 function syncHint(){
   const selected=chosenViews()
   const needsWeb=selected.includes('chimerax')&&!selected.includes('web')
   const ready=selected.length>=2&&!needsWeb
   $('applySync').disabled=configuring||!ready||same(members,selected)
   $('applySync').textContent=configuring?'正在设置…':members.length?'应用选择':'开始同步'
   $('stopSync').disabled=configuring||!members.length
   $('syncHint').textContent=needsWeb?'ChimeraX 通过网页同步，请同时勾选 BioDesk 网页。':
     selected.includes('chimerax')&&ready?'以网页为起点。ChimeraX 双向同步选区和轨迹帧，镜头、染色和显示方式各自保留。':
     !ready?'请勾选至少两个已打开的视图，再点击开始同步。':
     !selected.includes('web')?'网页保持独立。开始时使用 PyMOL 的选区和 VMD 的帧，随后双向同步选区。':
     selected.length===3?'开始时以网页为准。三窗同步选区和轨迹帧，网页与 PyMOL 还同步染色和视角。':
     selected.includes('pymol')?'开始时以网页为准。同步选区、染色、视角和当前帧，VMD 保持独立。':
     '开始时以网页为准。同步选区、播放和当前帧，两个视角独立。PyMOL 不参与。'
 }
 async function updateMembers(group){
   const connected=group.filter(available)
   const next=connected.length>1?connected:[]
   if(same(members,next))return
   const wasMol=enabled('pymol'),wasVm=enabled('vmd'),wasCx=enabled('chimerax')
   members=next;revision++
   showSync()
   if(wasCx!==enabled('chimerax'))cx?.syncChanged()
   if(wasMol!==enabled('pymol'))mol.syncChanged()
   if(wasVm!==enabled('vmd'))await vmd.syncChanged()
   else vmd.refreshStatus()
   window.recommendations?.refresh()
 }
 function receive(state){
   if(!Array.isArray(state.sync)||!Number.isInteger(state.version)||state.version<version)return
   version=state.version
   return updateMembers(state.sync)
 }
 async function setSync(views){
   if(views.includes('web')&&window.bioGeometry?.dirty){
     $('syncState').textContent='请先恢复网页原始坐标，或将坐标副本另存并重新载入。'
     return
   }
   if(configuring)return
   configuring=true;syncHint()
   const group=projectID
   try{
     const data=await postLink({op:'sync',members:views})
     if(group!==projectID)return
     if(data.error||data.moved)throw Error(data.error||'项目已切换。')
     await receive(data)
     showSync()
   }catch(e){if(group===projectID)$('syncState').textContent=e.message||'同步设置失败。'}
   finally{configuring=false;syncHint()}
 }
 for(const box of syncBoxes)box.onchange=syncHint
 $('applySync').onclick=()=>setSync(chosenViews())
 $('stopSync').onclick=()=>setSync([])
 function openSettings(){
   refresh();showSync()
   if(!dialog.open&&!document.querySelector('dialog[open]'))dialog.showModal()
 }
 let previous='',requesting=false,ack=0,seen=0,resuming=false,labelOverride=''
 let waiting='',eventCursor=null,retryTimer=null,again=false
 const connected=()=>location.protocol!=='file:'&&!resuming&&!!(mol.context()||vmd.hasVMD()||cx?.context())
 const label=()=>labelOverride||(idx===0||window.sampleDesk.active()?'1CRN':idx===1?'双链':idx===frameSlot?'轨迹':'PDB')
 const selected=()=>[...chosen].map(i=>atoms[i].serial)
 const postLink=async data=>(await rawPost('links',{project:projectID,page,...data})).json()
 function launch(includeFrames){
   return {page,label:label(),frame:frameSlot===idx?frameNo+1:1,selected:selected(),
      demo:window.sampleDesk.active(),...(includeFrames&&idx===frameSlot?{frames}:{})}
 }
 function refresh(){
   const hasMol=!!mol.context(),hasVm=vmd.hasVMD(),hasCx=!!cx?.context()
   const id=projectID.slice(0,6).toUpperCase()
   const name='◆ '+label()+' · '+id
   const next=name+hasMol+hasVm+hasCx
   if(previous===next)return
   window.sampleDesk.refresh()
   previous=next
   if(connected())queueMicrotask(poll)
   // The last desktop may leave before another poll runs. Drop its membership
   // immediately so a subsequently opened window cannot inherit the old opt-in.
   if(members.some(m=>!available(m)))updateMembers(members)
   const count=1+Number(hasMol)+Number(hasVm)+Number(hasCx)
   const tint=colors[parseInt(id[0],16)%colors.length]
   mark.style.setProperty('--project',tint)
   $('badgeText').style.setProperty('--project',tint)
   $('badgeText').textContent=mark.textContent=name
   mark.title='项目窗口 · 已连接 '+count+' / 4 · 点击切换或查看示例'
   mark.setAttribute('aria-label','查看关联窗口 '+name)
   document.title='BioDesk · '+name
   $('linkDetail').textContent=count+' / 4 个窗口已连接'
   $('projectMol').textContent=hasMol?'定位 PyMOL':'打开 PyMOL'
   $('projectVmd').textContent=hasVm?'定位 VMD':'打开 VMD'
   $('projectCx').textContent=hasCx?'查看 ChimeraX':'打开 ChimeraX'
   $('projectCx').classList.toggle('connected',hasCx)
   $('projectMol').classList.toggle('connected',hasMol)
   $('projectVmd').classList.toggle('connected',hasVm)
   showSync()
   if(!resuming)history.replaceState({biodesk:count>1?{page,project:projectID}:null},'')
 }
 function changed(){
   ack=seen=0;previous='';labelOverride='';eventCursor=null;clearTimeout(retryTimer)
   members=[];version=-1;revision++
   showSync()
 }
 async function attach(state,group){
   if(state.vmd&&!vmd.hasVMD())await vmd.join(state.vmd)
   if(group!==projectID)return
   if(state.pymol&&!mol.context())await mol.join(state.pymol)
   if(group===projectID&&state.chimerax&&cx&&!cx.context())await cx.join(state.chimerax)
   if(group===projectID)refresh()
 }
 function focusPage(seq){
   if(seq<=ack)return
   if(seen!==seq){
     seen=seq
     window.focus()
     mark.classList.add('locating')
     setTimeout(()=>mark.classList.remove('locating'),2200)
   }
   if(!document.hidden&&document.hasFocus())ack=seq
 }
 // A lightweight, versioned notification never carries a stale selection.
 // The owner separately submits its latest snapshot on wake or UI change.
 async function waitForEvent(){
   if(!connected()||waiting===projectID||eventCursor===null)return
   const project=projectID
   waiting=project
   let retry=false
   try{
     const reply=await postLink({op:'wait',after:eventCursor})
     retry=!!reply.error
   }catch{retry=true}
   if(waiting===project)waiting=''
   if(project!==projectID||!connected())return
   if(retry)scheduleRetry()
   else poll()
 }
 function scheduleRetry(){
   clearTimeout(retryTimer)
   if(connected())retryTimer=setTimeout(poll,2000)
 }
 async function poll(){
   if(!connected())return
   if(requesting){again=true;return}
   clearTimeout(retryTimer)
   let ok=false
   const project=projectID
   requesting=true
   try{
     const state=await postLink({op:'poll',frame:frameNo+1,selected:selected(),ack,operations:window.deskActivity?.relay()})
     if(project!==projectID)return
     if(state.moved){
       mol.detach(false);vmd.disconnect(false);cx?.detach(false)
       projectID=crypto.randomUUID();changed();refresh()
       return msg('桌面连接已移交给新标签页。此页面保留独立副本。')
     }
     if(state.error)return
     eventCursor=Number.isSafeInteger(state.event)?state.event:null
     if(state.closed?.pymol)mol.closed(state.closed.pymol)
     if(state.closed?.vmd)vmd.closed(state.closed.vmd)
     if(state.closed?.chimerax)cx?.closed(state.closed.chimerax)
     if(state.lookup){
       const ids=state.lookup.kind==='cx_selection'
         ?(window.bioGeometry?.dirty?[]:selected())
         :(window.deskActivity?.requestedSerials(state.lookup)||[])
       await postLink({op:'atoms',request:state.lookup.request,ids})
       if(project!==projectID)return
     }
     await attach(state,project)
     if(project!==projectID)return
     await receive(state)
     if(project!==projectID)return
     if(state.seq>ack){
       if(state.openSync&&!dialog.open)openSettings()
       focusPage(state.seq)
       if(ack===state.seq)await postLink({op:'poll',ack})
     }
     ok=true
   }catch(e){if(project===projectID&&e.message)console.warn('窗口连接',e.message)}
   finally{
     requesting=false
     if(again){again=false;queueMicrotask(poll)}
     else if(ok&&eventCursor!==null)waitForEvent()
     else scheduleRetry()
   }
 }
 async function resume(){
   if(!ticket&&!reload?.project)return refresh()
   resuming=true
   try{
     if(ticket)history.replaceState(null,'',url.pathname+url.search)
     const s=await postLink({op:'resume',ticket,project:reload?.project})
     if(s.error){if(ticket)msg(s.error);return}
     if(s.frames){
       workspace('VMD')
       trajectory(s.frames,s.demo?'1CRN · 24 帧旋转演示':'恢复的轨迹')
       if(s.demo)window.sampleDesk.restore()
       if(s.frame>1)frame(s.frame-1,true)
     }else if(s.label==='1CRN'||s.label==='双链')load(s.label==='1CRN'?0:1)
     else{
       const i=samples.push(s.pdb)-1
       model.add(new Option('恢复的 PDB'))
       load(i)
     }
     projectID=s.project;labelOverride=s.label
     const ids=new Set(s.selected)
     if(ids.size)choose(atoms.filter(a=>ids.has(a.serial)).map(a=>a.index),false,false)
     if(s.settings){
       const settings=s.settings
       $('port').value=settings.port
       provider.value=settings.provider
       $('completionKey').value=settings.shortcut||'Space'
       const configured=provider.onchange()
       if(settings.model){
         await configured
         if([...list.options].some(o=>o.value===settings.model))list.value=settings.model
         else {list.value=':manual';modelInput.value=settings.model}
         modelInput.hidden=list.value!==':manual'
         statusText.textContent='项目模型 · '+settings.model
         window.recommendations.changedModel()
       }
     }
     await attach(s,s.project)
     if(s.project!==projectID)return
     await receive(s)
     if(s.openSync)openSettings()
     ack=seen=s.seq
     msg('已恢复桌面项目 · '+s.label+'，当前选中 '+chosen.size+' 个原子。')
     if(s.mdJob&&!s.openSync)await window.mdStudio?.restoreJob(s.mdJob)
   }catch(e){msg(e.message||'无法恢复桌面连接。')}
   finally{resuming=false;previous='';refresh()}
 }
 mark.onclick=$('syncViews').onclick=openSettings
 $('closeConnections').onclick=()=>dialog.close()
 $('projectMol').onclick=()=>{dialog.close();$('linkMol').click()}
 $('projectVmd').onclick=()=>{dialog.close();$('linkVmd').click()}
 $('projectCx').onclick=()=>{dialog.close();$('linkCx').click()}
 $('showSample').onclick=()=>{dialog.close();window.sampleDesk.show()}
 if(location.protocol!=='file:'){
   // History recording can be disabled. A fresh frame and selection are
   // still needed for explicit resume and one-time desktop lookup requests.
   let previousSnapshot=''
   const observe=new MutationObserver(()=>{
     if(!connected())return
     const key=[projectID,frameNo,...chosen].join(',')
     if(key!==previousSnapshot){previousSnapshot=key;poll()}
   })
   observe.observe($('selection'),{childList:true})
   observe.observe($('timeline'),{childList:true,subtree:true})
   window.addEventListener('focus',poll)
   document.addEventListener('visibilitychange',poll)
 }
 resume()
 return {launch,changed,refresh,poll,enabled,participates,stamp:()=>({page,version}),revision:()=>revision,resuming:()=>resuming,openSettings}
})()
