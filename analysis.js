// Session-scoped tool history and a shared trajectory/plot timeline.
window.analysisDesk=(()=>{
 const jobs=[],jobsPanel=$('taskPanel'),launch=$('tasks')
 let link=null,curveData=null,cursor=null
 const now=()=>new Date().toLocaleTimeString('zh-CN',{hour12:false})
 const message=e=>e.message||'操作失败。'
 function renderJobs(){
   const active=jobs.filter(j=>!j.done).length
   launch.textContent=active?'运行中 '+active:'任务与结果'+(jobs.length?' · '+jobs.length:'')
   $('tasksClear').disabled=active===jobs.length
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
     if(j.show)make('button',box,'查看结果',()=>{closeJobs();j.show()})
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
 function closeJobs(){jobsPanel.hidden=true}
 if(typeof MutationObserver!=='undefined'){
   const syncPanel=()=>launch.setAttribute('aria-expanded',String(!jobsPanel.hidden))
   launch.setAttribute('aria-controls',jobsPanel.id)
   new MutationObserver(syncPanel).observe(jobsPanel,{attributes:true,attributeFilter:['hidden']})
   syncPanel()
 }
 launch.onclick=()=>{
   if(!jobsPanel.hidden)return closeJobs()
   $('blastReport').hidden=true
   jobsPanel.hidden=false;renderJobs()
 }
 $('tasksClose').onclick=closeJobs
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
     let slot
     make('button',row,label,()=>{
       if(slot!==undefined&&samples[slot]===content&&formats[slot]===fmt){
         if(idx!==slot)try{load(slot)}catch(e){msg(message(e))}
         return
       }
       const i=samples.push(content)-1;model.add(new Option(label+' · '+fmt));formats[i]=fmt
       try{load(i);slot=i}catch(e){model.remove(i);samples.pop();delete formats[i];msg(message(e))}
     }).className='border'
   }
   const download=make('a',row,'下载 '+kind.toUpperCase());download.download='BioDesk.'+kind
   download.href=URL.createObjectURL(new Blob([data[kind]],{type:'text/plain'}))
   window.recommendations?.record('comparison')
 }
 const hasVMD=()=>!!link
 const vmdButton=$('linkVmd'),vmdTitle=vmdButton.title
 let launching=false,detached=''
 function vmdButtons(){
   for(const id of ['linkVmd','desktop','trackVmd']){
     const button=$(id)
     if(!button)continue
     button.disabled=launching
     button.classList.toggle('linked',!!link)
     button.textContent=launching?'启动中…':link?'显示 VMD':
       id==='trackVmd'?'连接 VMD':id==='desktop'?'在 VMD 桌面打开':'打开 VMD'
   }
   vmdButton.title=link?'显示已打开的 VMD 窗口':vmdTitle
   if($('trackVmd'))$('trackVmd').title=vmdButton.title
   window.links?.refresh()
 }
 async function openVMD(fromAgent=false){
   if(!link&&window.bioGeometry?.dirty){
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
       const r=await raiseVMD()
       if(!r)return
       const text='VMD 已连接 · 第 '+r.frame+' / '+r.total+' 帧。'
       if(!fromAgent)msg(text)
       return text
     }
     const data=await (await post('tool',{tool:'VMD',desktop:true,project:projectID,
       settings:webSettings(),...window.links?.launch(false),pdb:samples[idx],frames:idx===frameSlot&&frames.length?frames:undefined})).json()
     if(data.error)throw Error(data.error)
     if(inputProject!==projectID){
       rawPost('tool',{tool:'VMD',kind:'control',id:data.id,detach:true,project:inputProject,page:window.links.page}).catch(()=>{})
       throw Error('结构已切换，已停止关联原 VMD 窗口。')
     }
     connect(data)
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
   if(tell&&link)rawPost('tool',{...link.address,detach:true}).catch(()=>{})
   if(link)detached=link.id
   link=null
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
 function address(id){
   return {tool:'VMD',kind:'control',id,project:projectID,page:window.links.page}
 }
 async function raiseVMD(){
   const original=link
   const data=await (await rawPost('tool',{...original.address,raise:true})).json()
   if(link!==original||projectID!==original.address.project)throw Error('原 VMD 窗口已断开。')
   if(data.error){disconnect(false);throw Error(data.error)}
   return data
 }
 function connect(data){
   detached=''
   link={id:data.id,address:address(data.id),slot:idx}
   window.deskActivity?.add('open',{source:'vmd'})
   vmdButtons()
 }
 async function join(id){
   if(!id||id===detached||link||launching)return
   const request=address(id)
   launching=true;vmdButtons()
   try{
     const data=await (await rawPost('tool',request)).json()
     if(data.error)throw Error(data.error)
     if(request.project===projectID&&!link)connect({id})
   }finally{launching=false;vmdButtons()}
 }
 async function jump(number){
   if(!Number.isInteger(number)||number<1||number>frames.length)throw Error('帧编号超出轨迹范围。')
   stop();frame(number-1,true)
   window.recommendations?.record('frame')
   window.deskActivity?.mainFrame('frame')
 }
 function playing(on){if(on)play();else stop()}
 function toggle(){playing(!timer)}
 function clearPoint(){
   cursor=null
   publishProject()
   if($('mapped'))$('mapped').textContent=''
   window.recommendations?.refresh()
 }
 function mapping(){
   clearPoint()
   if(!$('mapping'))return
   $('mapping').hidden=!frames.length||curveData.axisBlocked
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
   // Residue and atom plots have valid peaks but no corresponding time axis.
   if(!frames.length||d.axisBlocked)return null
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
       cursor.frame=index+1
       text+=' → 预览 第 '+(index+1)+' 帧'
       const value=motion(index)
       if(value!==null){cursor.raw_displacement_rms_A=value;text+=' · 相对首帧位移均方根 '+value+' Å（未叠合）'}
     }
     $('mapped').textContent=text
     publishProject()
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
   msg('已打开 7 帧合成示例。点击曲线可定位到主视图中的对应帧。')
 }
 // Publish the read-only project summary and model preferences only when
 // the corresponding controls change. Desktop viewers own their own scenes.
 let sent='',scheduled=false,writing=false
 function publishProject(){
   if(scheduled||location.protocol==='file:'||window.links?.resuming?.())return
   scheduled=true
   if(writing)return
   queueMicrotask(async()=>{
     writing=true
     try{
       while(scheduled){
         scheduled=false
         if(window.links?.resuming?.())return
         const data={files:window.bioFlow?.filenames?.(),point:cursor,result:window.bioBlast?.latest?.()?.text}
         const payload={project:projectID,data,settings:webSettings()}
         const next=JSON.stringify(payload)
         if(next!==sent)try{await rawPost('project',payload);sent=next}catch{}
       }
     }finally{writing=false}
   })
 }
 for(const id of ['provider','modelList','llm','port'])$(id)?.addEventListener('change',publishProject)
 if(typeof MutationObserver!=='undefined'){
   const observer=new MutationObserver(publishProject)
   for(const id of ['modelStatus','chips'])observer.observe($(id),{childList:true,subtree:true})
 }
 const context=()=>({
   curve:curveData?{file:curveData.name,metric:curveData.pick.selectedOptions[0].text,axis:curveData.axis,point:cursor}:null})
 return {tracked,begin,compare,closed:id=>{if(link?.id===id)disconnect(false)},hasVMD,publishProject,openVMD,join,disconnect,jump,playing,toggle,curve,point,peak,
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
