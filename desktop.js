// Mirror the linked PDB by serial number, never by array position across applications.
window.bioDesktop=(()=>{
 const launch=$('linkMol'),status=$('desktopStatus')
 const openTitle=launch.title
 let slot=null,coordinateFrame=null,session='',owner=null,lastWeb=null,lastRemote=null,meta=null,syncing=null,opening=false,monitor=null
 const shared=()=>!!window.links?.enabled('pymol')
 const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b)

 const send=async body=>{
   const data=await (await post('desktop',body)).json()
   if(data.error)throw Error(data.error)
   return data
 }
 function camera(){
   const [a,b,c,z,x,y,w,r]=v.getView()
   return [1-2*y*y-2*w*w,2*(x*y+r*w),2*(x*w-r*y),
     2*(x*y-r*w),1-2*x*x-2*w*w,2*(y*w+r*x),
     2*(x*w+r*y),2*(y*w-r*x),1-2*x*x-2*y*y,
     -a,-b,-c,window.viewTools.base()/(v.CAMERA_Z-z)].map(n=>+n.toFixed(6))
 }
 function cameraFrom(mat){
   // PyMOL stores the OpenGL rotation as three columns. Convert to a unit quaternion.
   const [a,d,g,b,e,h,c,f,i,tx,ty,tz,zoom]=mat
   let x,y,z,w,s
   if(a+e+i>0){
     s=2*Math.sqrt(1+a+e+i);w=s/4;x=(h-f)/s;y=(c-g)/s;z=(d-b)/s
   }else if(a>e&&a>i){
     s=2*Math.sqrt(1+a-e-i);x=s/4;w=(h-f)/s;y=(d+b)/s;z=(c+g)/s
   }else if(e>i){
     s=2*Math.sqrt(1+e-a-i);y=s/4;w=(c-g)/s;x=(d+b)/s;z=(h+f)/s
   }else{
     s=2*Math.sqrt(1+i-a-e);z=s/4;w=(d-b)/s;x=(c+g)/s;y=(h+f)/s
   }
   const n=Math.hypot(x,y,z,w)
   if(n>0&&zoom>0)v.setView([-tx,-ty,-tz,v.CAMERA_Z-window.viewTools.base()/Math.max(.2,Math.min(12,zoom)),x/n,y/n,z/n,w/n])
 }
 const serial=i=>atoms[i].serial
 function capture(){
   if(!shared())return {settings:webSettings()}
   const paint={}
   if(tint&&colors[tint]){
     for(const a of atoms)(paint[dyes.get(a.index)||colors[tint]]??=[]).push(a.serial)
   }else for(const [color,ids] of colorGroups())paint[color]=ids.map(serial)
   return {selected:[...chosen].map(serial),paint,mode,camera:camera(),settings:webSettings()}
 }
 function apply(data,before){
   window.deskActivity?.desktopMol(data,lastRemote,before)
   const now=capture(),pending={}
   const changed=key=>{
     if(!shared()||!before.selected)return false
     if(!equal(before[key],now[key])){pending[key]=before[key];return false}
     return lastRemote&&!equal(data[key],lastRemote[key])
   }
   const byID=new Map(atoms.map(a=>[a.serial,a.index]))
   let redraw=false,activity=''
   if(changed('selected')){
     chosen=new Set(data.selected.filter(id=>byID.has(id)).map(id=>byID.get(id)))
     lastHit=null;redraw=true
     if(!equal(data.selected,before.selected))activity=chosen.size?'select':'deselect'
   }
   if(changed('paint')&&!equal(data.paint,before.paint)){
     tint='';dyes.clear();historyColors.length=0
     for(const [color,ids] of Object.entries(data.paint))for(const id of ids)if(byID.has(id))dyes.set(byID.get(id),color)
     redraw=true;activity||='paint'
   }
   if(changed('mode')&&Number.isInteger(data.mode)){if(data.mode!==mode)activity||='style';mode=data.mode;redraw=true}
   if(redraw)paint()
   if(changed('camera')&&!spin&&!equal(before.camera,data.camera))cameraFrom(data.camera)
   if(!equal(before.settings,now.settings))pending.settings=before.settings
   meta=data.summary
   if(activity)window.recommendations?.record(activity)
   if(shared()&&data.activity&&data.activity!==lastRemote?.activity)msg('PyMOL 插件 · '+data.activity)
   $('desktopText').textContent=(shared()?'PyMOL 同步中':'PyMOL 已连接')+' · '+meta.atoms+' 个原子 · 选中 '+meta.selected+' · '+meta.style
   $('desktopText').title='对象 '+meta.objects.join('、')+' · 选区 '+(meta.selections.join('、')||'无')+' · 状态 '+meta.state
   lastRemote=data;lastWeb=shared()&&!before.selected?{settings:before.settings}:{...capture(),...pending}
 }
 function detach(tell=true){
   const id=session
   clearInterval(monitor);session='';lastWeb=null;lastRemote=null;meta=null;owner=null
   status.hidden=true;launch.classList.remove('linked');launch.textContent='打开 PyMOL';launch.title=openTitle
   window.recommendations?.refresh()
   window.links?.refresh()
   if(tell&&id)send({op:'detach',id,...window.links?.stamp()}).catch(()=>{})
 }
 async function poll(raise=false){
   if(!session)return
   // A button click during an ordinary sync must still bring the window forward.
   const id=session
   if(syncing){
     if(!raise)return
     await syncing
     if(session!==id)return
   }
   syncing=sync(raise)
   try{await syncing}finally{syncing=null}
 }
 async function sync(raise){
   const id=session
   try{
     const snap=capture(),patch={},revision=window.links?.revision()
     for(const key of Object.keys(snap))if(!equal(snap[key],lastWeb[key]))patch[key]=snap[key]
     if(shared()&&coordinateFrame!==frameNo&&idx===frameSlot){
       patch.coords=window.bioGeometry?.syncCoords()??atoms.map(a=>[a.serial,a.x,a.y,a.z]);coordinateFrame=frameNo
     }
     if(raise)patch.raise=true
     const data=await send({op:'sync',id,patch,...window.links?.stamp()})
     if(id===session&&revision===window.links?.revision())apply(data,snap)
   }catch(err){
     if(id===session){detach();msg(err.message||'与 PyMOL 的连接中断。')}
   }
 }
 async function open(fromAgent=false){
   if(opening)throw Error('PyMOL 正在启动。')
   opening=true;launch.disabled=true
   try{
     if(session){
       await poll(true)
       if(session)return {ok:true,result:meta,text:'已连接 PyMOL 桌面，共 '+meta.atoms+' 个原子。'}
     }
     if(window.bioGeometry?.dirty)throw Error('网页坐标预览未传至 PyMOL。请先恢复原始坐标，或导出并载入副本。')
     if(formats[idx]&&formats[idx]!=='pdb')throw Error('请先导入 PDB 结构。')
     launch.textContent='启动中…'
     const target=projectID,initialFrame=frameNo
     const snap={settings:webSettings()}
     const data=await send({op:'open',project:projectID,pdb:samples[idx],patch:snap,...window.links?.launch(true)})
     if(projectID!==target){send({op:'detach',id:data.id,...window.links?.stamp()}).catch(()=>{});throw Error('结构已切换，请重新打开 PyMOL。')}
     start(data,initialFrame,snap,false)
     const text='PyMOL 桌面和 Agent 面板已打开，已连接 '+meta.atoms+' 个原子。'
     if(!fromAgent)msg(text)
     return {ok:true,result:meta,text}
   }finally{launch.textContent=session?'显示 PyMOL':'打开 PyMOL';opening=false;launch.disabled=false}
 }
 function start(data,initialFrame,snap,joining){
     owner=current;slot=idx;coordinateFrame=initialFrame;session=data.id
     if(joining&&shared())lastRemote={}
     apply(data,snap)
     status.hidden=false;launch.classList.add('linked')
     launch.title='将已连接的 PyMOL 窗口带到前台'
     window.recommendations?.record('openMol')
     // Confirm startup once before switching an independent window to its heartbeat.
     let idle=7
     monitor=setInterval(()=>{
       if(shared()||++idle>=8){idle=0;return poll()}
     },500)
     launch.textContent='显示 PyMOL';window.links?.refresh()
 }
 async function join(id){
   if(!id||session||opening)return
   const group=projectID
   opening=true
   try{
     const snap=capture()
     const data=await send({op:'sync',id,patch:{}})
     if(group===projectID&&!session)start(data,frameNo,snap,true)
   }finally{opening=false}
 }
 function loaded(){
   if(owner&&owner!==current&&slot===idx){
     owner=current
     return
   }
   if(owner&&owner!==current){detach();msg('网页已切换结构，已断开原 PyMOL 窗口。')}}
 launch.onclick=()=>{
   if(location.protocol==='file:')return msg('打开 PyMOL 需要本机服务。请双击「启动.command」或「Start-Windows.cmd」，然后点击顶部的「打开 PyMOL」。')
   return open().catch(e=>msg(e.message||'PyMOL 启动失败。'))
 }
 $('unlink').onclick=()=>detach()
 function syncChanged(){
   if(!session)return
   coordinateFrame=null;lastWeb={};lastRemote=null
   if(!syncing)poll()
 }
 return {open,loaded,join,detach,syncChanged,closed:id=>{if(session===id)detach(false)},refreshActivity:async()=>{
   if(syncing)await syncing
   if(session)await poll()
 },context:()=>meta}
})()
