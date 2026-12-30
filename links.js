// A desktop can be raised or reattached without mirroring the web viewport.
// Project and page identifiers, not the short badge, identify its owner.
window.links=(()=>{
 const colors=['#74e5cd','#ffad80','#9ac5ff','#dfb6ff','#f5d976','#f9aaca','#b4e88c','#91d9fa']
 const mark=$('projectMark'),dialog=$('connections'),mol=window.bioDesktop,vmd=window.analysisDesk
 const url=new URL(location.href)
 const reload=performance.getEntriesByType('navigation')[0]?.type==='reload'?history.state?.biodesk:null
 const ticket=/^#join=([a-zA-Z0-9_-]{32})$/.exec(url.hash)?.[1]
 const page=reload?.page||crypto.randomUUID()
 const cx=window.bioChimeraX
 const names={web:'网页',pymol:'PyMOL',vmd:'VMD',chimerax:'ChimeraX'}
 const peers=[
   ['pymol',$('projectMol'),$('linkMol')],
   ['vmd',$('projectVmd'),$('linkVmd')],
   ['chimerax',$('projectCx'),$('linkCx')]
 ]
 const available=name=>name==='pymol'?!!mol.context():name==='vmd'?vmd.hasVMD():!!cx?.context()
 function openSettings(){
   refresh()
   if(!dialog.open&&!document.querySelector('dialog[open]'))dialog.showModal()
   if(connected())inspect()
 }
 let previous='',requesting=false,ack=0,seen=0,resuming=false,labelOverride=''
 let waiting='',eventCursor=null,again=false,answered=''
 const connected=()=>location.protocol!=='file:'&&!resuming&&!!(mol.context()||vmd.hasVMD()||cx?.context())
 const label=()=>labelOverride||(idx===0||window.sampleDesk.active()?'1CRN':idx===1?'双链':idx===frameSlot?'轨迹':'PDB')
 const selected=()=>[...chosen].map(i=>atoms[i].serial)
 const postLink=async data=>(await rawPost('links',{project:projectID,page,...data})).json()
 function launch(includeFrames){
   return {page,label:label(),frame:frameSlot===idx?frameNo+1:1,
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
   if(connected())queueMicrotask(inspect)
   window.analysisDesk?.publishProject?.()
   const count=1+Number(hasMol)+Number(hasVm)+Number(hasCx)
   mark.classList.toggle('linked',count>1)
   const tint=colors[parseInt(id[0],16)%colors.length]
   mark.style.setProperty('--project',tint)
   $('badgeText').style.setProperty('--project',tint)
   $('badgeText').textContent=mark.textContent=name
   mark.title=count+' / 4 个窗口已连接'
   document.title='BioDesk · '+name
   $('linkDetail').textContent=count+' / 4 个窗口已连接'
   for(const [key,button] of peers){
     const online=available(key),isCx=key==='chimerax'
     button.textContent=online?(isCx?'查看面板':'显示窗口'):'打开'
     button.setAttribute('aria-label',(online?(isCx?'查看 ':'显示 '):'打开 ')+names[key])
     button.classList.toggle('connected',online)
   }
   if(!resuming)history.replaceState({biodesk:count>1?{page,project:projectID}:null},'')
 }
 function changed(){
   ack=seen=0;previous='';labelOverride='';eventCursor=null;answered=''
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
 // The service wakes this page for an explicit locate, a desktop closing,
 // or a single lookup. An idle waiter never publishes a view or a selection.
 async function waitForEvent(){
   if(!connected()||waiting===projectID||eventCursor===null)return
   const project=projectID
   waiting=project
   try{
     while(project===projectID&&connected()&&eventCursor!==null){
       const reply=await postLink({op:'wait',after:eventCursor})
       if(project!==projectID||!connected()||reply.error)return
       if(reply.moved||reply.event!==eventCursor)break
     }
   }catch{return}
   finally{if(waiting===project)waiting=''}
   if(project===projectID&&connected())inspect()
 }
 async function inspect(){
   if(!connected())return
   if(requesting){again=true;return}
   let ok=false
   const project=projectID
   requesting=true
   try{
     const state=await postLink({op:'status',ack,operations:window.deskActivity?.relay()})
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
     if(state.lookup&&state.lookup.request!==answered){
       const ids=state.lookup.kind==='cx_selection'
         ?(window.bioGeometry?.dirty?[]:selected())
         :(window.deskActivity?.requestedSerials(state.lookup)||[])
       await postLink({op:'atoms',request:state.lookup.request,ids})
       if(project!==projectID)return
       answered=state.lookup.request
     }
     await attach(state,project)
     if(project!==projectID)return
     if(state.seq>ack){
       focusPage(state.seq)
       if(ack===state.seq)await postLink({op:'status',ack})
     }
     ok=true
   }catch(e){if(project===projectID&&e.message)console.warn('窗口连接',e.message)}
   finally{
     requesting=false
     if(again){again=false;queueMicrotask(inspect)}
     else if(ok&&eventCursor!==null)waitForEvent()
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
     ack=seen=s.seq
     msg('已恢复桌面项目 · '+s.label+'，当前选中 '+chosen.size+' 个原子。')
     if(s.mdJob)await window.mdStudio?.restoreJob(s.mdJob)
   }catch(e){msg(e.message||'无法恢复桌面连接。')}
   finally{resuming=false;previous='';refresh()}
 }
 $('desktopApps').onclick=openSettings
 $('closeConnections').onclick=()=>dialog.close()
 // Keep the existing desktop launch handlers as the single source of truth.
 for(const [,button,launcher] of peers){
   const reflect=()=>{button.disabled=launcher.disabled}
   reflect()
   new MutationObserver(reflect).observe(launcher,{attributes:true,attributeFilter:['disabled']})
   button.onclick=()=>{
     if(launcher.disabled)return
     dialog.close()
     launcher.click()
   }
 }
 $('showSample').onclick=()=>{dialog.close();window.sampleDesk.show()}
 window.addEventListener('focus',inspect)
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)inspect()})
 resume()
 return {page,launch,changed,refresh,resuming:()=>resuming,openSettings}
})()
