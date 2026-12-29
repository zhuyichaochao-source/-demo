// One page owns one independent ChimeraX model. Only explicit sync shares serials and frames.
window.bioChimeraX=(()=>{
 const panel=$('cxPanel'),launch=$('linkCx'),picture=$('cxImage'),save=$('cxDownload')
 const styles=[...$('cxStyles').querySelectorAll('button')]
 let connection=null,summary=null,serials=[],lastWeb=null,opening=false,revision=0
 let queue=Promise.resolve(),pending=0,monitor=null,removed='',snapshot='',invalidate=0
 const synced=()=>!!window.links?.enabled('chimerax')
 const serialList=()=>[...chosen].map(i=>atoms[i].serial).sort((a,b)=>a-b)
 const pageState=()=>({frame:frameSlot===idx?frameNo+1:1,selected:serialList()})
 const equal=(a,b)=>a?.length===b?.length&&a.every((x,i)=>x===b[i])
 const current=c=>c&&connection===c&&c.project===projectID
 const context=()=>current(connection)&&summary?{...summary}:null
 const fail=text=>{throw Error(text)}
 function ordered(fn){
   pending++
   const result=queue.then(fn)
   queue=result.catch(()=>{}).finally(()=>{pending--})
   return result
 }
 function message(text,bad=false){
   $('cxResult').textContent=text
   $('cxResult').classList.toggle('problem',bad)
 }
 function show(available=true){
   $('cxUnavailable').hidden=available
   $('cxBody').hidden=$('cxDetach').hidden=!available
   $('cxMode').textContent=available?(summary?.mode==='desktop'?'本机窗口 · AI 面板':'离屏渲染'):'尚未连接'
   if(!available)$('cxInfo').textContent='安装包由 UCSF 提供，BioDesk 不代为接受许可。'
   if(!panel.open)panel.showModal()
 }
 function clearPicture(){
   snapshot=''
   picture.removeAttribute('src');save.removeAttribute('href')
   picture.hidden=save.hidden=true
   $('cxEmpty').hidden=false
   $('cxEmpty').textContent='点击「刷新快照」查看当前画面'
   $('cxCaption').textContent='尚未渲染'
 }
 function update(){
   launch.textContent=opening?'连接中…':summary?'查看 ChimeraX':'打开 ChimeraX'
   launch.classList.toggle('linked',!!summary)
   launch.disabled=opening
   if(!summary)return
   const s=summary
   $('cxTitle').textContent=model.options[idx].text.slice(0,72)
   $('cxStats').textContent=s.atoms+' 原子 · '+s.residues+' 残基 · '+s.chains+' 链'
   $('cxPicked').textContent='已选 '+s.selected+' 个'
   $('cxRaise').hidden=s.mode!=='desktop'
   $('cxInfo').textContent=(synced()?'选区与帧已同步':'独立视图')+' · '+(s.mode==='desktop'?
     '桌面调整后请刷新快照。断开后保留桌面窗口。':'图片由本机 ChimeraX 生成。断开后结束离屏进程。')
   $('cxSync').textContent=synced()?'同步中 · 设置':'设置同步'
   $('cxTimeline').hidden=s.total<2
   $('cxFrame').max=s.total
   if(!$('cxFrame').matches(':active'))$('cxFrame').value=s.frame
   $('cxTime').textContent=s.frame+' / '+s.total
   $('cxDistance').disabled=s.selected!==2
   $('cxDistance').title=s.selected===2?'读取当前帧的直线距离':'请恰好选中两个原子'
   $('cxClear').disabled=$('cxReceive').disabled=!s.selected
   $('cxSend').disabled=!chosen.size
   $('cxSend').title=chosen.size?'从网页复制 '+chosen.size+' 个原子':'请先在网页上选择原子'
   for(const button of styles)button.setAttribute('aria-pressed',String(button.dataset.style===s.style))
   if(snapshot&&snapshot!==revision)$('cxCaption').textContent='画面有变化 · 请刷新快照'
 }
 function busy(flag){
   $('cxBody').setAttribute('aria-busy',String(flag))
   $('cxRender').textContent=flag?'处理中…':'刷新快照'
   $('cxControls')?.toggleAttribute('inert',flag)
 }
 function copyToWeb(ids,record=false){
   const values=new Set(ids)
   const indexes=atoms.filter(a=>values.has(a.serial)).map(a=>a.index)
   if(indexes.length!==ids.length)fail('原子序号与网页不匹配，未改动选区。')
   choose(indexes,false,false,record)
 }
 function accept(c,data,before,stamp){
   if(!current(c)||data.id!==c.id)fail('已切换项目或断开连接。')
   const s=data.summary,ids=[...data.selected].sort((a,b)=>a-b)
   if(!summary||s.frame!==summary.frame||s.style!==summary.style||!equal(ids,serials))revision++
   summary=s;serials=ids
   if(before&&synced()&&window.links.stamp().version===stamp.version&&!window.bioGeometry?.dirty){
     const after=pageState()
     if(s.frame!==before.frame&&before.frame===after.frame&&idx===frameSlot&&s.total===frames.length){
       stop();frame(s.frame-1,true)
       window.analysisDesk?.seek(s.frame)
     }
     if(!equal(ids,before.selected)&&equal(after.selected,before.selected))copyToWeb(ids)
     lastWeb={frame:s.frame,selected:ids}
   }
   if(data.image){
     picture.src=save.href='data:image/png;base64,'+data.image
     picture.hidden=save.hidden=false
     $('cxEmpty').hidden=true
     $('cxCaption').textContent='第 '+s.frame+' 帧 · 960 × 720'
     save.download='BioDesk-ChimeraX-frame-'+s.frame+'.png'
     snapshot=revision
   }
   update()
 }
 async function send(body){
   const response=await (body.op==='open'?post:rawPost)('chimerax',body)
   const data=await response.json()
   if(data.error)throw Object.assign(Error(data.error),{disconnected:!!data.disconnected})
   return data
 }
 const address=c=>({id:c.id,project:c.project,page:c.page})
 async function exchange(c,patch={},op='act',polling=false){
   if(!current(c))fail('请先打开 ChimeraX。')
   const stamp=window.links.stamp(),before=synced()?pageState():null
   if(before&&polling&&!window.bioGeometry?.dirty){
     if(lastWeb?.frame!==before.frame)patch.frame=before.frame
     if(!equal(before.selected,lastWeb?.selected))patch.selected=before.selected
   }
   const data=await send({op,...address(c),version:stamp.version,patch})
   if('color' in patch||'focus' in patch)revision++
   accept(c,data,before,stamp)
   return data
 }
 async function render(c){
   try{
     if(picture.hidden)$('cxEmpty').textContent='ChimeraX 正在渲染…'
     return await exchange(c,{image:true})
   }catch(e){
     if(current(c)&&picture.hidden)$('cxEmpty').textContent='渲染未完成，请点击「刷新快照」重试'
     throw e
   }
 }
 function detach(tell=true){
   const c=connection
   connection=summary=lastWeb=null;serials=[];invalidate++
   if(c)removed=c.id
   clearInterval(monitor)
   if(tell&&c)send({op:'detach',...address(c)}).catch(()=>{})
   if(panel.open)panel.close()
   clearPicture();message('');update()
   window.links?.refresh();window.recommendations?.refresh()
 }
 function loaded(){
   if(connection&&!current(connection))detach()
   else if(connection)update()
 }
 function poll(){
   if(pending||opening||!current(connection))return
   const c=connection,version=window.links.stamp().version
   ordered(()=>exchange(c,{},'sync',true)).catch(e=>{
     if(!current(c)||window.links.stamp().version!==version)return
     if(e.disconnected){
       detach(false);msg(e.message||'ChimeraX 连接已关闭。')
     }else if(panel.open)message(e.message||'ChimeraX 连接暂时不可用。',true)
   })
 }
 function syncChanged(){
   lastWeb=null;update()
   if(synced())poll()
 }
 function start(data){
   const c=connection={id:data.id,project:projectID,page:window.links.stamp().page}
   removed='';lastWeb=null
   accept(c,data)
   window.links.refresh()
   window.recommendations?.record('openCx')
   clearInterval(monitor)
   let idle=0
   monitor=setInterval(()=>{
     if(synced()||panel.open||++idle>=6){idle=0;poll()}
   },650)
   return c
 }
 async function join(id){
   if(!id||connection||opening||id===removed)return
   const token=invalidate,project=projectID
   opening=true;update()
   try{
     const data=await send({op:'sync',id,...window.links.stamp(),project,patch:{}})
     if(!connection&&project===projectID&&token===invalidate)start(data)
   }finally{opening=false;update()}
 }
 function receipt(data,what=''){
   const s=data.summary,result={...s}
   let text='ChimeraX · '+s.atoms+' 个原子，'+s.residues+' 个残基，'+s.chains+' 条链，第 '+s.frame+' / '+s.total+' 帧，选中 '+s.selected+' 个，'+s.style+'。'
   if(what==='desktop')text=(s.mode==='desktop'?'已连接原生窗口与 AI 面板。':'已连接离屏渲染。')+text
   if(what==='cx_color')text='已完成染色。'+text
   if(what==='cx_focus')text='已调整视角。'+text
   if(what==='cx_selection')text='已发送网页选区。'+text
   if(what==='cx_receive')text='已取回 '+s.selected+' 个原子到网页。'
   if(Number.isFinite(data.distance)){
     result.distance_A=+data.distance.toFixed(6)
     text='ChimeraX 第 '+s.frame+' 帧的两原子距离为 '+data.distance.toFixed(3)+' Å。'
   }
   if(data.image){result.rendered=true;text='已生成 ChimeraX 快照，可在面板下载 PNG。'}
   return {ok:true,result,text}
 }
 async function open(fromAgent=false){
   if(opening){if(fromAgent)fail('ChimeraX 正在启动。');return}
   const project=projectID,token=invalidate
   opening=true;update()
   try{
     if(location.protocol==='file:')fail('请先启动 BioDesk 本机服务，再连接 ChimeraX。')
     if(formats[idx]&&formats[idx]!=='pdb')fail('ChimeraX 联动需要 PDB 结构或带有 PDB 拓扑的轨迹。')
     if(window.bioGeometry?.dirty)fail('请先恢复网页原始坐标，或导出坐标副本并重新载入。')
     if(!connection&&!inventory.chimeraxDesktop)await check()
     if(!connection&&!inventory.chimeraxDesktop){
       if(!fromAgent)show(false)
       fail('未检测到本机 ChimeraX。可指定 BIODESK_CHIMERAX 后重启服务。')
     }
     if(project!==projectID||token!==invalidate)fail('结构已切换，请重新打开。')
     let data
     if(connection)data=await ordered(()=>exchange(connection,{raise:true},'sync'))
     else{
       const opts=window.links.launch(true)
       data=await send({op:'open',project,pdb:samples[idx],settings:webSettings(),...opts})
       if(project!==projectID||token!==invalidate){
         send({op:'detach',id:data.id,project,page:opts.page}).catch(()=>{})
         fail('网页结构已切换，旧连接已断开。')
       }
       start(data)
     }
     const result=receipt(data,'desktop')
     if(!fromAgent){
       msg(result.text)
       $('cxScope').value=summary.selected?'selected':'all'
       message('');show();busy(true)
       const c=connection
       try{await ordered(()=>render(c))}
       catch(e){if(current(c))message(e.message||'渲染未完成。',true)}
       finally{busy(false)}
     }
     return result
   }catch(e){
     if(e.disconnected)detach(false)
     if(fromAgent)throw e
     msg(e.message||'ChimeraX 连接失败，请检查本机服务。')
   }finally{opening=false;update()}
 }
 async function operate(what,args=[]){
   const c=connection
   if(!current(c))fail('请先打开 ChimeraX。')
   if(window.bioGeometry?.dirty)fail('网页坐标预览尚未传到 ChimeraX，请先恢复或重新载入坐标副本。')
   let patch={},op='act'
   switch(what){
     case 'cx_status':case 'cx_receive':op='sync';break
     case 'cx_selection':
       if(!chosen.size)fail('请先在网页选择原子。')
       patch={selected:serialList()};break
     case 'cx_clear':patch={selected:[]};break
     case 'cx_pick':patch={selected:args[0].split(',').map(Number)};break
     case 'cx_style':patch={style:args[0]};break
     case 'cx_color':patch={scope:args[0],color:args[1]};break
     case 'cx_focus':patch={focus:args[0]};break
     case 'cx_frame':patch={frame:args[0]};break
     case 'cx_distance':patch={distance:true};break
     case 'cx_pair':patch={pair:args};break
     case 'cx_image':return receipt(await render(c),what)
     case 'raise':patch={raise:true};break
     default:fail('未知的 ChimeraX 操作。')
   }
   const data=await exchange(c,patch,op)
   if(what==='cx_receive'){
     if(!data.selected.length)fail('ChimeraX 选区为空，已保留网页选区。')
     copyToWeb(data.selected,true)
   }
   if(['cx_selection','cx_pick'].includes(what))$('cxScope').value='selected'
   return receipt(data,what)
 }
 async function perform(what,args){
   if(what==='desktop')return open(true)
   const c=connection
   return ordered(async()=>{
     if(!current(c))fail('请先打开 ChimeraX。')
     const reply=await operate(what,args)
     if(what==='cx_image')show()
     return reply
   })
 }
 async function manual(what,...args){
   const c=connection
   if(!current(c)||$('cxBody').getAttribute('aria-busy')==='true')return
   busy(true);message('')
   try{
     const reply=await perform(what,args)
     if(!current(c))return
     if(what==='cx_distance'||what==='cx_receive'||what==='cx_selection')message(reply.text.split('。')[0]+'。')
     if(!['raise','cx_image','cx_distance','cx_receive'].includes(what)&&panel.open)await ordered(()=>render(c))
   }catch(e){
     if(current(c))message(e.message||'操作未完成。',true)
   }finally{busy(false);update()}
 }
 launch.onclick=$('cxRetry').onclick=()=>open()
 $('cxClose').onclick=()=>panel.close()
 $('cxDetach').onclick=()=>detach()
 $('cxRaise').onclick=()=>manual('raise')
 $('cxRender').onclick=()=>manual('cx_image')
 $('cxDistance').onclick=()=>manual('cx_distance')
 $('cxClear').onclick=()=>manual('cx_clear')
 $('cxFocus').onclick=()=>manual('cx_focus',$('cxScope').value)
 $('cxSend').onclick=()=>manual('cx_selection')
 $('cxReceive').onclick=()=>manual('cx_receive')
 $('cxFrame').oninput=e=>$('cxTime').textContent=e.target.value+' / '+summary.total
 $('cxFrame').onchange=e=>manual('cx_frame',+e.target.value)
 $('cxSync').onclick=()=>{panel.close();window.links.openSettings()}
 $('cxAsk').onclick=()=>{
   panel.close()
   if(!window.bioFlow.enabled)return msg('请切换到「科研工作流」，再用 AI 操作 ChimeraX。')
   if(!field.value)field.value=summary.selected===2?'在 ChimeraX 测量选中的两个原子间的距离':'在 ChimeraX 中显示分子表面并导出图片'
   field.focus();field.select();window.commandCompletion?.refresh()
 }
 for(const button of styles)button.onclick=()=>manual('cx_style',button.dataset.style)
 for(const [name,hex] of Object.entries(colors)){
   const button=make('button',$('cxColors'),'',()=>manual('cx_color',$('cxScope').value,name))
   button.title='染成'+name+'色';button.setAttribute('aria-label',button.title)
   button.style.setProperty('--cxColor',hex)
 }
 return {open,perform,loaded,join,detach,syncChanged,context,poll,closed:id=>{if(connection?.id===id)detach(false)}}
})()
