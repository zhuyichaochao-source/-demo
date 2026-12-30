// The PyMOL window is independent. Keep its handle for explicit show/detach.
window.bioDesktop=(()=>{
 const launch=$('linkMol'),status=$('desktopStatus'),openTitle=launch.title
 let session=null,opening=false,detached=''
 const send=async body=>{
   const data=await (await post('desktop',body)).json()
   if(data.error)throw Error(data.error)
   return data
 }
 function describe(summary){
   $('desktopText').textContent='PyMOL 已连接 · '+summary.atoms+' 个原子'
   $('desktopText').title='对象 '+(summary.objects||[]).join('、')
 }
 function detach(tell=true){
   const previous=session
   if(previous)detached=previous.address.id
   session=null
   status.hidden=true;launch.classList.remove('linked');launch.textContent='打开 PyMOL';launch.title=openTitle
   window.recommendations?.refresh()
   window.links?.refresh()
   if(tell&&previous)send({op:'detach',...previous.address}).catch(()=>{})
 }
 function start(address,data){
   detached=''
   session={address,slot:idx,summary:data.summary}
   describe(data.summary)
   status.hidden=false;launch.classList.add('linked')
   launch.title='将已连接的 PyMOL 窗口带到前台'
   launch.textContent='显示 PyMOL'
   window.deskActivity?.add('open',{source:'pymol'})
   window.recommendations?.record('openMol')
   window.links?.refresh()
 }
 async function open(fromAgent=false){
   if(opening)throw Error('PyMOL 正在启动。')
   opening=true;launch.disabled=true
   try{
     if(session){
       const previous=session
       let data
       try{data=await send({op:'raise',...previous.address})}
       catch(e){if(session===previous)detach(false);throw e}
       if(previous!==session)throw Error('当前窗口已断开。')
       session.summary=data.summary
       describe(data.summary)
       return {ok:true,result:data.summary,text:'已显示 PyMOL 桌面，共 '+data.summary.atoms+' 个原子。'}
     }
     if(window.bioGeometry?.dirty)throw Error('请先恢复原始坐标，或导出并载入副本。')
     if(formats[idx]&&formats[idx]!=='pdb')throw Error('请先导入 PDB 结构。')
     launch.textContent='启动中…'
     const project=projectID,opts=window.links.launch(true)
     const data=await send({op:'open',project,pdb:samples[idx],settings:webSettings(),...opts})
     const address={project,page:opts.page,id:data.id}
     if(projectID!==project){
       send({op:'detach',...address}).catch(()=>{})
       throw Error('结构已切换，请重新打开 PyMOL。')
     }
     start(address,data)
     const text='PyMOL 桌面和 Agent 面板已打开，已载入 '+data.summary.atoms+' 个原子。'
     if(!fromAgent)msg(text)
     return {ok:true,result:data.summary,text}
   }finally{launch.textContent=session?'显示 PyMOL':'打开 PyMOL';opening=false;launch.disabled=false}
 }
 async function join(id){
   if(!id||id===detached||session||opening)return
   const address={project:projectID,page:window.links.page,id}
   opening=launch.disabled=true
   try{
     const data=await send({op:'status',...address})
     if(address.project===projectID&&!session)start(address,data)
   }finally{opening=launch.disabled=false}
 }
 function loaded(){
   if(session&&session.slot!==idx){detach();msg('网页已切换结构，已断开原 PyMOL 窗口。')}
 }
 launch.onclick=()=>{
   if(location.protocol==='file:')return msg('打开 PyMOL 需要本机服务。请双击「启动.command」或「Start-Windows.cmd」，然后在「软件联动」中打开 PyMOL。')
   return open().catch(e=>msg(e.message||'PyMOL 启动失败。'))
 }
 $('unlink').onclick=()=>detach()
 return {open,loaded,join,detach,closed:id=>{if(session?.address.id===id)detach(false)},context:()=>session?.summary??null}
})()
