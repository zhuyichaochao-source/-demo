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
     make('small',head,j.done?(j.failed?'失败':'已完成')+' · '+j.elapsed+' s':'运行中').className=j.failed?'problem':''
     if(!j.done)make('progress',box,'').removeAttribute('value')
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
   return (text,show,failed=false)=>{
     j.elapsed=((performance.now()-j.start)/1000).toFixed(2);j.done=true;j.failed=failed
     j.log.push(now()+'　'+text);j.show=show;j.open=failed;renderJobs()
   }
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
     title=body.tool+(body.desktop?' · 打开桌面':body.kind?' · 读取轨迹':body.tool==='BLASTP'?' · pdbaa 比对':' · '+(spaces[body.tool]?.[0]||'执行'))
   if(path==='desktop'&&body.op==='open')title='PyMOL · 连接桌面'
   if(path==='render')title='PyMOL · 渲染 PNG'
   if(!title)return request()
   const end=begin(title)
   try{
     const response=await request()
     if(path==='render'){
       const blob=await response.clone().blob()
       end('PNG · '+Math.ceil(blob.size/1024)+' KB',()=>{
         if($('img').src)URL.revokeObjectURL($('img').src)
         $('download').href=$('img').src=URL.createObjectURL(blob);$('preview').showModal()
       })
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
 }
 const hasVMD=()=>!!link
 function disconnect(){
   if(link)rawPost('tool',{tool:'VMD',kind:'control',id:link.id,detach:true}).catch(()=>{})
   clearInterval(polling);polling=null;link=null;dragSerial++
   if($('trackVmd'))$('trackVmd').textContent='连接 VMD'
   if($('play'))$('play').textContent='▶ 播放'
 }
 function loaded(){
   if(link&&link.slot!==idx)disconnect()
   if(frameSlot!==undefined&&idx!==frameSlot){
     stop();frames=[];frameSlot=undefined;frameNo=0;frameStarted=false
     clearPoint();curveData=null;graph=null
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
   if(!Object.keys(change).length&&currentLink.pending)return
   if(currentLink.pending&&Object.keys(change).length){
     while(currentLink.pending&&link===currentLink)await new Promise(resolve=>setTimeout(resolve,30))
     if(link!==currentLink)return
   }
   const seq=++dragSerial
   currentLink.pending=true
   try{
     const r=await (await post('tool',{tool:'VMD',kind:'control',id:currentLink.id,...change})).json()
     if(seq!==dragSerial||link!==currentLink)return
     if(r.error)throw Error(r.error)
     if(r.total!==currentLink.total)throw Error('VMD 轨迹已变化，请重新连接。')
     Object.assign(link,r)
     if(frameSlot===idx&&frames.length){
       if(r.frame!==frameNo+1)frame(r.frame-1,true)
       $('play').textContent=r.playing?'Ⅱ 暂停':'▶ 播放'
       $('trackVmd').textContent='VMD 已连接'
     }
     return r
   }catch(e){
     if(link===currentLink){disconnect();msg(message(e))}
     throw e
   }finally{if(seq===dragSerial)currentLink.pending=false}
 }
 async function connect(r){
   stop();disconnect()
   link={...r,slot:idx}
   await control({frame:frameSlot===idx&&frames.length?frameNo+1:1,playing:false})
   polling=setInterval(()=>{if(link&&!link.pending)control().catch(()=>{})},420)
 }
 function describe(){
   return control().then(()=>link?'VMD 已连接 · 第 '+link.frame+' / '+link.total+' 帧。':'VMD 已断开。')
 }
 function seek(number){
   if(link)control({frame:number,playing:false}).catch(()=>{})
 }
 async function jump(number){
   if(!Number.isInteger(number)||number<1||number>frames.length)throw Error('帧编号超出轨迹范围。')
   stop()
   if(link&&idx===frameSlot){
     const r=await control({frame:number,playing:false})
     if(r?.frame!==number)throw Error('未能确认 VMD 目标帧。')
   }else frame(number-1,true)
 }
 async function playing(on){
   if(link)return control({playing:on})
   if(on)play();else stop()
 }
 function toggle(){playing(!(link?.playing||timer)).catch(()=>{})}
 function clearPoint(){
   cursor=null
   if($('mapped'))$('mapped').textContent=''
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
 function curve(data,save=true){
   curveData=data
   const {txt,n,name,row,rows,headers,pick}=data
   const label=txt.match(/^@\s*xaxis\s+label\s+"([^"]+)"/im)?.[1]||headers[0]||'X'
   data.axis=label
   const unit=label.match(/\b(fs|ps|ns)\b/i)?.[1].toLowerCase()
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
   mapping();data.draw(0)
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
       cursor.frame=index+1;cursor.vmd=!!link
       text+=' → '+(link?'VMD':'预览')+' 第 '+(index+1)+' 帧'
       const value=motion(index)
       if(value!==null){cursor.raw_displacement_rms_A=value;text+=' · 相对首帧位移均方根 '+value+' Å（未叠合）'}
     }
     $('mapped').textContent=text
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
   $('frameStart').value='0';$('frameDt').value='1'
   msg('已打开 7 帧合成示例。可点击曲线、定位峰值，或连接 VMD 桌面。')
 }
 let sent=''
 setInterval(async()=>{
   if(location.protocol==='file:')return
   const data={files:window.bioFlow?.filenames(),point:cursor,result:window.bioBlast.latest()?.text}
   const payload={project:projectID,data,settings:webSettings()}
   const current=JSON.stringify(payload)
   if(current!==sent){
     try{await rawPost('project',payload);sent=current}catch{}
   }
 },500)
 const context=()=>({vmd_frame:link?.frame||null,vmd_playing:link?.playing||false,
   curve:curveData?{file:curveData.name,metric:curveData.pick.selectedOptions[0].text,axis:curveData.axis,point:cursor}:null})
 return {tracked,begin,compare,hasVMD,connect,disconnect,control,seek,jump,playing,toggle,describe,curve,point,peak,
   clearPoint,loaded,mapping,demo,context}
})()
