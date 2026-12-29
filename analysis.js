// Session-scoped tool history and a shared trajectory/plot timeline.
window.analysisDesk=(()=>{
 const jobs=[],jobsPanel=$('taskPanel'),launch=$('tasks')
 let link=null,polling=null,curveData=null,cursor=null,dragSerial=0
 const now=()=>new Date().toLocaleTimeString('zh-CN',{hour12:false})
 const message=e=>e.message||'操作失败。'
 function renderJobs(){
   const active=jobs.filter(j=>!j.done).length
   launch.textContent=active?'运行中 '+active:'任务与结果'+(jobs.length?' · '+jobs.length:'')
   if(jobsPanel.hidden)return
   const container=$('jobs');container.replaceChildren()
   if(!jobs.length)make('p',container,'运行桌面工具、导入曲线或完成比对后，结果会出现在这里。')
   for(const j of jobs){
     const box=make('details',container,'');box.open=!!j.open
     box.ontoggle=()=>j.open=box.open
     const head=make('summary',box,'')
     make('span',head,j.title)
     make('small',head,j.done?(j.cancelled?'已取消':j.failed?'失败':'已完成')+' · '+j.elapsed+' s':'运行中').className=j.failed?'problem':''
     if(!j.done){
       const bar=make('progress',box,'')
       if(j.total){bar.max=j.total;bar.value=j.step}
       else bar.removeAttribute('value')
     }
     make('pre',box,j.log.join('\n'))
     if(j.show)make('button',box,'查看结果',()=>{jobsPanel.hidden=true;j.show()})
   }
 }
 function begin(title){
   const j={title,log:[now()+'　开始 '+title],start:performance.now(),open:true}
   jobs.unshift(j)
   if(jobs.length>30){
     const i=jobs.map(j=>j.done).lastIndexOf(true)
     if(i>=0)jobs.splice(i,1)
   }
   renderJobs()
   const end=(text,show,failed=false,cancelled=false)=>{
     j.cancelled=cancelled
     j.elapsed=((performance.now()-j.start)/1000).toFixed(2);j.done=true;j.failed=failed
     j.log.push(now()+'　'+text);j.show=show;j.open=failed;renderJobs()
   }
   end.progress=(step,total,stage)=>{
     j.step=step;j.total=total;j.log[1]=stage+' · '+step+' / '+total+' 步';renderJobs()
   }
   return end
 }
 launch.onclick=()=>{jobsPanel.hidden=!jobsPanel.hidden;renderJobs()}
 $('tasksClose').onclick=()=>jobsPanel.hidden=true
 $('tasksClear').onclick=()=>{for(let i=jobs.length-1;i>=0;i--)if(jobs[i].done)jobs.splice(i,1);renderJobs()}
 function inspect(text){
   panel.hidden=false
   $('receipt')?.remove()
   const item=make('div',result,'');item.id='receipt'
   make('pre',item,text)
   item.scrollIntoView({block:'nearest'})
 }
 async function tracked(path,body,request){
   let title
   if(path==='tool'&&body.tool!=='status'&&body.kind!=='control')
     title=body.tool+(body.desktop?' · 打开桌面':body.kind==='open'?' · 启动引擎':body.kind?' · 读取轨迹':body.tool==='BLASTP'?' · pdbaa 比对':' · '+(spaces[body.tool]?.[0]||'执行'))
   if(path==='chimerax'&&body.op==='open')title='ChimeraX · 打开结构'
   if(path==='desktop'&&body.op==='open')title='PyMOL · 连接桌面'
   if(path==='render')title='PyMOL · 渲染 PNG'
   if(!title)return request()
   const end=begin(title)
   try{
     const response=await request()
     if(path==='render'){
       const blob=await response.clone().blob()
       end('PNG · '+Math.ceil(blob.size/1024)+' KB',()=>previewImage(blob))
     }else{
       const data=await response.clone().json()
       const text=data.text||data.error||(data.frames?'载入 '+data.frames.length+' 帧':'桌面已载入 '+data.summary?.atoms+' 个原子')
       let show=()=>inspect(text)
       if(data.hits)show=()=>window.bioBlast.show(data)
       if(data.frames)show=()=>{workspace('VMD');trajectory(data.frames,'VMD · '+data.frames.length+' 帧')}
       if(data.sdf||data.gro)show=()=>compare(data,body.pdb)
       end(text,data.error?null:show,!!data.error)
     }
     return response
   }catch(e){end(message(e),null,true);throw e}
 }
 function compare(data,pdb){
   const kind=data.sdf?'sdf':'gro'
   const before=(pdb.match(/^(ATOM  |HETATM)/gm)||[]).length
   const after=Number(data[kind].split(/\r?\n/)[kind==='sdf'?3:1]?.trim().split(/\s+/)[0])
   panel.hidden=false;$('receipt')?.remove()
   const box=make('div',result,'');box.id='receipt'
   make('pre',box,'转换前 PDB · '+before+' 个原子  →  '+kind.toUpperCase()+' · '+(after||'—')+' 个原子')
   const row=make('div',box,'');row.className='row'
   for(const [label,content,fmt] of [['查看原结构',pdb,'pdb'],['查看转换后结构',data[kind],kind]]){
     make('button',row,label,()=>{
       const i=samples.push(content)-1;model.add(new Option(label+' · '+fmt));formats[i]=fmt
       try{load(i)}catch(e){model.remove(i);samples.pop();delete formats[i];msg(message(e))}
     }).className='border'
   }
   const download=make('a',row,'下载 '+kind.toUpperCase());download.download='BioDesk.'+kind
   download.href=URL.createObjectURL(new Blob([data[kind]],{type:'text/plain'}))
   window.recommendations?.record('comparison')
 }
 const hasVMD=()=>!!link
 const synced=()=>hasVMD()&&!!window.links?.enabled('vmd')
 const vmdButton=$('linkVmd'),vmdTitle=vmdButton.title
 let launching=false
 function vmdButtons(){
   const trackLabel=synced()?'VMD 同步中':window.links?.participates?.('vmd')?'VMD ↔ PyMOL':'VMD 独立'
   for(const id of ['linkVmd','desktop','trackVmd']){
     const button=$(id)
     if(!button)continue
     button.disabled=launching
     button.classList.toggle('linked',!!link)
     button.textContent=launching?'启动中…':link?(id==='trackVmd'?trackLabel:'显示 VMD'):
       id==='trackVmd'?'连接 VMD':id==='desktop'?'在 VMD 桌面打开':'打开 VMD'
   }
   vmdButton.title=link?'显示已连接的 VMD 窗口 · 第 '+link.frame+' / '+link.total+' 帧':vmdTitle
   if($('trackVmd'))$('trackVmd').title=vmdButton.title
   window.commandCompletion?.refresh();window.links?.refresh()
 }
 async function openVMD(fromAgent=false){
   if(window.bioGeometry?.dirty){
     const note='网页坐标预览未传至 VMD。请先恢复原始坐标，或导出并载入副本。'
     if(fromAgent)throw Error(note)
     return msg(note)
   }
   if(launching){
     if(fromAgent)throw Error('VMD 正在启动，请稍候。')
     return
   }
   const inputProject=projectID
   launching=true;vmdButtons()
   try{
     if(location.protocol==='file:')throw Error('请先用「启动.command」或「Start-Windows.cmd」打开本机工作台。')
     if(formats[idx]&&formats[idx]!=='pdb')throw Error('请先导入 PDB 结构或配套轨迹。')
     if(link){
       const r=await control({raise:true})
       if(!r)return
       const text='VMD 已连接 · 第 '+r.frame+' / '+r.total+' 帧。'
       if(!fromAgent)msg(text)
       return text
     }
     const data=await (await post('tool',{tool:'VMD',desktop:true,project:projectID,
       settings:webSettings(),...window.links?.launch(false),pdb:samples[idx],frames:idx===frameSlot&&frames.length?frames:undefined})).json()
     if(data.error)throw Error(data.error)
     if(inputProject!==projectID){
       rawPost('tool',{tool:'VMD',kind:'control',id:data.id,detach:true,...window.links?.stamp()}).catch(()=>{})
       throw Error('结构已切换，已停止关联原 VMD 窗口。')
     }
     await connect(data)
     if(!link||link.id!==data.id)throw Error('结构已切换，请重新打开 VMD。')
     window.recommendations?.record('openVmd')
     if(!fromAgent)msg(data.text)
     return data.text
   }catch(error){
     if(fromAgent)throw error
     msg(error.message||'无法打开 VMD，请检查本机程序。')
   }finally{launching=false;vmdButtons()}
 }
 vmdButton.onclick=()=>openVMD()
 function disconnect(tell=true){
   if(tell&&link)rawPost('tool',{tool:'VMD',kind:'control',id:link.id,detach:true,...window.links?.stamp()}).catch(()=>{})
   clearInterval(polling);polling=null;link=null;dragSerial++
   vmdButtons();window.recommendations?.refresh()
   if($('play'))$('play').textContent=timer?'Ⅱ 暂停':'▶ 播放'
 }
 function loaded(){
   if(link&&link.slot!==idx)disconnect()
   if(frameSlot!==undefined&&idx!==frameSlot){
     stop();frames=[];frameSlot=undefined;frameNo=0;frameStarted=false
     clearPoint();curveData=null;if(graph)window.bioCharts?.dispose(graph);graph=null
     for(const id of ['timeline','curveBox']){$(id).hidden=true;$(id).replaceChildren()}
   }
   if(idx!==frameSlot&&software.value==='VMD'&&(!formats[idx]||formats[idx]==='pdb')){
     workspace('PyMOL')
     panel.hidden=true
   }
 }
 async function control(change={}){
   const currentLink=link
   if(!currentLink)return
   const revision=window.links?.revision()
   const moving='frame' in change||'playing' in change
   if(moving&&!synced())return
   if(moving)currentLink.intent=(currentLink.intent||0)+1
   const intent=currentLink.intent
   if(!Object.keys(change).length&&currentLink.pending)return
   while(currentLink.pending&&link===currentLink)await currentLink.pending
   if(link!==currentLink)return
   // Only the latest scrub is relevant. Don't replay a drag after the user
   // has switched groups, even if VMD was subsequently added back.
   if(moving&&(!synced()||revision!==window.links?.revision()||intent!==currentLink.intent))return
   const seq=++dragSerial
   let release
   currentLink.pending=new Promise(done=>{release=done})
   try{
     const active=synced()
     const ids=active?[...chosen].map(i=>atoms[i].serial):[]
     const signature=ids.join(',')
     const selected=!active||signature===currentLink.sent?undefined:ids
     const r=await (await post('tool',{tool:'VMD',kind:'control',id:currentLink.id,selected,...window.links?.stamp(),...change})).json()
     if(seq!==dragSerial||link!==currentLink)return
     if(r.error)throw Error(r.error)
     if(r.total!==currentLink.total)throw Error('VMD 轨迹已变化，请重新连接。')
     if(revision!==window.links?.revision()||intent!==currentLink.intent)return r
     window.deskActivity?.desktopVmd(r,currentLink,change)
     const wasPlaying=link.playing,previous=link.frame
     if(active)currentLink.sent=signature
     if(active&&r.pick&&r.pick!==currentLink.pick){
       const id=atoms.findIndex(a=>a.serial===r.atom)
       if(id>=0&&currentLink.acceptPicks)choose([id],false,false,false)
     }
     Object.assign(link,r,{acceptPicks:active})
     if(active&&frameSlot===idx&&frames.length){
       if(r.frame!==frameNo+1)frame(r.frame-1,true)
       $('play').textContent=r.playing?'Ⅱ 暂停':'▶ 播放'
       $('trackVmd').textContent='VMD 同步中'
     }
     if(!launching&&(previous!==r.frame||wasPlaying!==r.playing)){
       vmdButtons()
       if(!active)return r
       if(wasPlaying!==r.playing)window.recommendations?.record(r.playing?'play':'pause')
       else if(!r.playing)window.recommendations?.record('frame')
     }
     return r
   }catch(e){
     if(link===currentLink){disconnect();if(!launching)msg(message(e))}
     throw e
   }finally{currentLink.pending=null;release()}
 }
 async function connect(r){
   disconnect()
   const current=link={...r,slot:idx}
   await control()
   if(link!==current)return
   let idle=0
   polling=setInterval(()=>{
     if(link&&!link.pending&&(synced()||link.playing||++idle>=10)){
       idle=0;control().catch(()=>{})
     }
   },420)
   window.deskActivity?.add('open',{source:'vmd',frame:current.frame})
   vmdButtons()
 }
 async function join(id){
   if(!id||link||launching)return
   const group=projectID
   launching=true
   try{
     const r=await (await rawPost('tool',{tool:'VMD',kind:'control',id})).json()
     if(r.error)throw Error(r.error)
     if(group===projectID&&!link)await connect({...r,id})
   }finally{launching=false;vmdButtons()}
 }
 function seek(number){
   if(synced())control({frame:number,playing:false}).catch(()=>{})
 }
 async function jump(number){
   if(!Number.isInteger(number)||number<1||number>frames.length)throw Error('帧编号超出轨迹范围。')
   stop()
   if(synced()&&idx===frameSlot){
     const r=await control({frame:number,playing:false})
     if(r?.frame!==number)throw Error('未能确认 VMD 目标帧。')
   }else{frame(number-1,true);window.recommendations?.record('frame')}
   window.deskActivity?.mainFrame('frame')
 }
 async function playing(on){
   if(synced())return control({playing:on})
   if(on)play();else stop()
 }
 function toggle(){playing(!(synced()?link.playing:timer)).catch(()=>{})}
 function clearPoint(){
   cursor=null
   if($('mapped'))$('mapped').textContent=''
   window.recommendations?.refresh()
 }
 function mapping(){
   clearPoint()
   if(!$('mapping'))return
   $('mapping').hidden=!frames.length
   $('rowMatch').disabled=curveData.rows.length!==frames.length
   $('rowMatch').checked=false
   $('frameStart').disabled=$('frameDt').disabled=false
   $('frameStart').value='';$('frameDt').value=''
 }
 function markFrame(index){
   if(!curveData||!$('rowMatch')?.checked||curveData.rows.length!==frames.length)return
   curveData.draw(index)
   if(cursor&&cursor.x!==curveData.rows[index][0])clearPoint()
 }
 function clearCurve(){
   curveData=null;if(graph)window.bioCharts?.dispose(graph);graph=null;clearPoint()
   $('curveBox').replaceChildren();$('curveBox').hidden=true
 }
 function curve(data,save=true){
   curveData=data
   const {txt,n,name,row,rows,headers,pick}=data
   const label=data.xLabel||txt.match(/^@\s*xaxis\s+label\s+"([^"]+)"/im)?.[1]||headers[0]||'X'
   data.axis=label
   const unit=data.axisUnit||label.match(/\b(fs|ps|ns)\b/i)?.[1].toLowerCase()
   data.toPs=({fs:.001,ps:1,ns:1000})[unit]
   data.steps=/^(step|ts)$/i.test(label)
   data.axisBlocked=/resid|atom|残基|原子/i.test(label)
   if(!headers[1]&&!data.legend[0]){
     const yLabel=txt.match(/^@\s*yaxis\s+label\s+"([^"]+)"/im)?.[1]
     if(yLabel)pick.options[0].text=yLabel
   }
   if(!headers[0])headers[0]=label
   make('button',row,'定位峰值',()=>peak().catch(e=>msg(e.message))).className='border'
   const line=make('div',$('curveBox'),'');line.id='mapping';line.className='row'
   const labelRow=make('label',line,'')
   const direct=make('input',labelRow,'');direct.type='checkbox';direct.id='rowMatch'
   make('small',labelRow,' 每行一帧')
   for(const [id,label] of [['frameStart','首帧 ps'],['frameDt','帧间隔 ps']]){
     const labelEl=make('label',line,'');make('small',labelEl,label+' ');const input=make('input',labelEl,'');input.type='number';input.step='any';input.id=id;input.placeholder=label;input.setAttribute('aria-label',label)
     input.onchange=clearPoint
   }
   direct.onchange=()=>{clearPoint();$('frameStart').disabled=$('frameDt').disabled=direct.checked}
   make('small',$('curveBox'),'').id='mapped'
   mapping();data.draw(0);window.recommendations?.record('curve')
   if(save)begin(n+' · '+name)(rows.length+' 个数据点 · '+label,()=>{workspace(n);chart(txt,n,name,false)})
 }
 function timeIndex(i){
   const d=curveData
   if(!frames.length)return null
   if(d.axisBlocked)throw Error('这是残基或原子曲线，不能按时间定位轨迹。')
   if($('rowMatch').checked&&d.rows.length===frames.length)return i
   const start=$('frameStart').value,period=Number($('frameDt').value)
   const conversion=d.steps?Number($('stepPs').value):d.toPs
   if(!conversion||!Number.isFinite(period)||period<=0||start===''||!Number.isFinite(+start))
     throw Error('请确认横轴时间单位，并填写首帧时间和帧间隔。步号曲线还需设置步长。若行和帧逐一对应，可勾选每行一帧。')
   const index=(d.rows[i][0]*conversion-Number(start))/period
   if(Math.abs(index-Math.round(index))>1e-5||index<-.00001||index>frames.length-1+.00001)
     throw Error('该时间没有精确对应的轨迹帧，未移动。')
   return Math.round(index)
 }
 function motion(index){
   if(!index)return null
   const active=window.bioGeometry?.displacement(index)
   if(active!=null)return active
   const read=txt=>txt.split(/\r?\n/).filter(l=>/^(ATOM  |HETATM)/.test(l))
   const ref=read(frames[0]),other=read(frames[index])
   if(!ref.length||ref.length!==other.length||ref.some((l,i)=>l.slice(6,27)!==other[i].slice(6,27)))return null
   let sum=0
   for(let i=0;i<ref.length;i++)for(const k of [30,38,46])sum+=(Number(ref[i].slice(k,k+8))-Number(other[i].slice(k,k+8)))**2
   return Number.isFinite(sum)?+Math.sqrt(sum/ref.length).toFixed(3):null
 }
 async function point(i){
   const d=curveData
   if(!d)throw Error('请先上传曲线。')
   d.draw(i);panel.hidden=false
   const col=+d.pick.value
   const hit=cursor={file:d.name,metric:d.pick.selectedOptions[0].text,axis:d.axis,x:d.rows[i][0],value:d.rows[i][col]}
   let text=cursor.metric+' · '+cursor.value+' ＠ '+d.axis+' '+cursor.x
   try{
     const index=timeIndex(i)
     if(index!==null){
       await jump(index+1)
       if(cursor!==hit)throw Error('已切换数据点。')
       cursor.frame=index+1;cursor.vmd=synced()
       text+=' → '+(synced()?'VMD':'预览')+' 第 '+(index+1)+' 帧'
       const value=motion(index)
       if(value!==null){cursor.raw_displacement_rms_A=value;text+=' · 相对首帧位移均方根 '+value+' Å（未叠合）'}
     }
     $('mapped').textContent=text
     window.deskActivity?.add('point',{frame:cursor.frame,metric:cursor.metric,value:cursor.value,
       detail:cursor.metric+' '+cursor.value+' · '+d.axis+' '+cursor.x})
     window.recommendations?.record('point')
     return {ok:true,text,result:{...cursor}}
   }catch(e){if(cursor===hit)$('mapped').textContent=message(e);throw e}
 }
 function peak(){
   if(!curveData)return Promise.reject(Error('请先上传曲线。'))
   const {rows,pick}=curveData,k=+pick.value
   return point(rows.reduce((prev,row,i)=>row[k]>rows[prev][k]?i:prev,0))
 }
 function demo(){
   stop();workspace('VMD')
   const values=[0,.5,1.1,2,1.2,.6,.2]
   const list=values.map(d=>samples[1].split('\n').map(l=>l.startsWith('ATOM  ')&&l[21]==='B'?
     l.slice(0,38)+(Number(l.slice(38,46))+d).toFixed(3).padStart(8)+l.slice(46):l).join('\n'))
   trajectory(list,'双链位移 · 合成轨迹')
   const txt='@ xaxis label "Time (ps)"\n@ s0 legend "Cα 距离 (Å)"\n'+values.map((d,i)=>i+' '+(5+d)).join('\n')
   chart(txt,'VMD','双链距离 · 合成示例')
   $('frameStart').value='0';$('frameDt').value='1';window.recommendations?.refresh()
   msg('已打开 7 帧合成示例。点击曲线可定位网页帧。要让 VMD 跟随，请先打开 VMD，再在「视图同步」里勾选网页和 VMD。')
 }
 let sent=''
 setInterval(async()=>{
   if(location.protocol==='file:')return
   if(window.links?.resuming())return
   const data={files:window.bioFlow?.filenames(),point:cursor,result:window.bioBlast.latest()?.text}
   const payload={project:projectID,data,settings:webSettings()}
   const current=JSON.stringify(payload)
   if(current!==sent){
     try{await rawPost('project',payload);sent=current}catch{}
   }
 },500)
 async function syncChanged(){
   if(!link)return
   link.sent=undefined;link.acceptPicks=false
   if(synced()){
     const running=!!timer
     stop()
     await control({frame:frameSlot===idx?frameNo+1:1,playing:running})
   }else if($('play'))$('play').textContent=timer?'Ⅱ 暂停':'▶ 播放'
   vmdButtons()
 }
 const context=()=>({vmd_frame:synced()?link.frame:null,vmd_playing:synced()&&link.playing||false,
   curve:curveData?{file:curveData.name,metric:curveData.pick.selectedOptions[0].text,axis:curveData.axis,point:cursor}:null})
 return {tracked,begin,compare,closed:id=>{if(link?.id===id)disconnect(false)},hasVMD,synced,syncChanged,refreshStatus:vmdButtons,openVMD,join,disconnect,control,seek,jump,playing,toggle,curve,point,peak,
   sharedTasks:()=>jobs.filter(j=>j.done).map(({title,log,elapsed,failed,cancelled})=>({title,log,elapsed,failed,cancelled})),
   resumeTasks:rows=>{
     const pending=jobs.filter(j=>!j.done)
     const complete=rows.slice(0,30).map(j=>jobs.find(old=>old.done&&old.title===j.title&&old.log[0]===j.log[0])||
       {title:j.title,log:j.log.slice(0,64),elapsed:j.elapsed,failed:j.failed,cancelled:j.cancelled,done:true,
        show:()=>inspect(j.log.join('\n'))})
     jobs.splice(0,jobs.length,...pending,...complete);renderJobs()
   },
   clearPoint,clearCurve,markFrame,loaded,mapping,demo,context}
})()
