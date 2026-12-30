// One built-in structure for the connected programs. The optional frames are rigid rotations.
window.sampleDesk=(()=>{
 const dialog=$('sampleDesk'),grid=$('sampleGrid'),rows=new Map(),count=24
 let slot,working=false
 const owns=i=>slot!==undefined&&i===slot
 const active=()=>owns(idx)&&frameSlot===slot
 const names=[
   ['PyMOL','独立视图 · 选区和染色'],['VMD','独立视图 · 帧和原子'],
   ['ChimeraX','独立视图 · AI、选区和渲染'],
   ['Open Babel','PDB 转 SDF'],['GROMACS','PDB 转 GRO'],
   ['OpenMM','读取结构拓扑'],['NAMD','Tcl 读取原子和残基'],
   ['CHARMM','从 PDB 读取残基数'],['BLAST+','A 链对本机 pdbaa 做比对']
 ]
 function spinFrames(pdb){
   const lines=pdb.split('\n').filter(l=>/^(ATOM  |HETATM)/.test(l))
   const cx=lines.reduce((n,l)=>n+Number(l.slice(30,38)),0)/lines.length
   const cz=lines.reduce((n,l)=>n+Number(l.slice(46,54)),0)/lines.length
   const fmt=n=>n.toFixed(3).padStart(8)
   return Array.from({length:count},(_,k)=>{
     const angle=k*2*Math.PI/count,a=Math.cos(angle),b=Math.sin(angle)
     const body=lines.map(l=>{
       const x=Number(l.slice(30,38))-cx,z=Number(l.slice(46,54))-cz
       return l.slice(0,30)+fmt(cx+a*x+b*z)+l.slice(38,46)+fmt(cz-b*x+a*z)+l.slice(54)
     })
     return ['REMARK    BioDesk 1CRN rigid rotation preview, not MD',...body,'TER','END',''].join('\n')
   })
 }
 function restore(){
   slot=frameSlot
   $('name').textContent='Crambin · 1CRN'
   $('info').textContent='24 帧刚体旋转展示 · 非模拟'
   window.links?.refresh()
 }
 function loadDemo(){
   if(!active()){
     stop();workspace('VMD')
     trajectory(spinFrames(samples[0]),'1CRN · 24 帧旋转演示',slot)
     restore()
     const text='已载入 1CRN · 24 帧旋转演示。每帧旋转 15°，用于观察结构的不同朝向。'
     msg(text)
   }else{workspace('VMD');panel.hidden=false}
   update()
 }
 function update(){
   const busy=working||$('go').disabled
   $('sampleState').textContent=active()?'旋转演示 · 第 '+(frameNo+1)+' / 24 帧':idx===0?'当前为 1CRN 单帧':'当前结构保持不变'
   $('sampleLoad').textContent=active()?'查看时间轴':'载入 24 帧'
   $('sampleWarning').textContent=active()?'旋转演示保持原子间距，不是分子动力学模拟。':
      '载入演示或同时打开 PyMOL 和 VMD 会切换当前结构。下方六项检查直接读取 1CRN，保留当前视图。'
   for(const [name,row] of rows){
     row.run.disabled=busy||location.protocol==='file:'||name==='BLAST+'&&!!window.bioBlast?.running
     if(['PyMOL','VMD','ChimeraX'].includes(name)){
       const linked=(idx===0||active())&&(name==='PyMOL'?window.bioDesktop.context():name==='VMD'?window.analysisDesk.hasVMD():window.bioChimeraX?.context())
       row.run.textContent=linked?'定位':'打开'
       row.text.textContent=linked?'已连接当前项目':row.description
       row.text.classList.toggle('success',!!linked)
     }
   }
   $('sampleBoth').disabled=busy||location.protocol==='file:'
   $('sampleAll').disabled=$('sampleBoth').disabled||!!window.bioBlast?.running
   $('sampleLoad').disabled=busy
 }
 async function single(name){
   const row=rows.get(name)
   row.text.className='';row.text.textContent='运行中…'
   row.more.replaceChildren()
   try{
     const blast=name==='BLAST+'
     const data=blast?await window.bioBlast.search('1CRN','A',false):
       await (await post('tool',{tool:name,pdb:samples[0]})).json()
     if(data.error)throw Error(data.error)
     if(!data.text)throw Error('未返回结果。')
     row.text.textContent=data.text
     row.text.className='success'
     for(const type of ['gro','sdf'])if(data[type]){
       const a=make('a',row.more,'下载 '+type.toUpperCase())
       a.download='1CRN.'+type
       if(row.url)URL.revokeObjectURL(row.url)
       a.href=row.url=URL.createObjectURL(new Blob([data[type]],{type:'text/plain'}))
     }
     if(blast){
       make('button',row.more,'查看比对表',()=>{dialog.close();window.bioBlast.show(data)})
     }
     return true
   }catch(e){
     row.text.className='problem'
     row.text.textContent=e.message||'调用失败，请检查本机安装。'
     return false
   }
 }
 async function run(action){
   if(working||$('go').disabled)return
   working=true;update()
   const state=$('sampleStatus')
   try{
     if(['PyMOL','VMD','ChimeraX','both'].includes(action)){
       if(window.bioGeometry?.dirty)throw Error('请先导出或恢复已变换的坐标。')
       if(action==='both')loadDemo()
       else if(!active()&&idx!==0)load(0)
       const targets=action==='both'?['PyMOL','VMD']:[action]
       const errors=[]
       for(const name of targets){
         state.textContent='正在连接 '+name+'…'
         try{
           if(name==='PyMOL')await window.bioDesktop.open()
           else if(name==='ChimeraX'){
             dialog.close()
             // Interactive mode already displays the error or setup dialog.
             if(!await window.bioChimeraX.open()){
               state.textContent='ChimeraX · 未连接'
               return
             }
           }
           else await window.analysisDesk.openVMD(true)
         }catch(e){errors.push(name+' · '+(e.message||'未连接'))}
       }
       state.textContent=errors.join('　')||'已连接，按项目编号核对窗口。'
       if(!errors.length){
         dialog.close()
         if(action==='both')msg('已分别打开 PyMOL 和 VMD，可在各自窗口独立操作。')
       }
     }else{
       const targets=action==='all'?names.slice(3).map(r=>r[0]):[action]
       let passed=0
       for(const name of targets){
         state.textContent='正在检查 '+name+'…'
         if(await single(name))passed++
       }
       state.textContent='完成 '+passed+' / '+targets.length+' 项 · 详情见「任务与结果」'
     }
   }catch(e){state.textContent=e.message}
   finally{working=false;update()}
 }
 for(const [name,description] of names){
   const row=make('div',grid,'')
   const top=make('div',row,'');top.className='row'
   make('strong',top,name)
   const go=make('button',top,'运行',()=>run(name))
   go.className='end';go.setAttribute('aria-label','示例 · '+name)
   const text=make('small',row,description)
   rows.set(name,{description,text,run:go,more:make('div',row,'')})
 }
 function show(){update();if(!dialog.open)dialog.showModal()}
 new MutationObserver(()=>{if(dialog.open)update()}).observe($('go'),{attributes:true,attributeFilter:['disabled']})
 $('sampleLoad').onclick=()=>{
   if(!active()&&window.bioGeometry?.dirty){
     $('sampleStatus').textContent='请先导出或恢复已变换的坐标。'
     return
   }
   loadDemo();dialog.close()
 }
 $('sampleBoth').onclick=()=>run('both')
 $('sampleAll').onclick=()=>run('all')
 $('sampleClose').onclick=()=>dialog.close()
 $('sampleEntry').onclick=show
 $('samplePdb').onclick=()=>saveFile(new Blob([samples[0]],{type:'text/plain'}),'1CRN.pdb')
 return {active,owns,restore,show,loadDemo,spinFrames,refresh:()=>{if(dialog.open)update()}}
})()
