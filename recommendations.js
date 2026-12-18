// All executable text stays here. A model can only reorder available command IDs.
window.recommendations=(()=>{
 const recent=[]
 let version=0,timerId,request=null,result=null,lastRequest=0,serial=0
 const autoKey=source=>'suggestAuto.'+source
 const autoFor=source=>source!=='rules'&&saved(autoKey(source))==='1'
 function record(action){
   if(action==='load'||action==='trajectory'){recent.length=0;version++}
   if(recent.at(-1)!==action)recent.push(action)
   if(recent.length>5)recent.shift()
   refresh()
 }
 function state(){
   const desk=window.analysisDesk.context(),curve=desk.curve,vm=window.analysisDesk.hasVMD()
   const count=idx===frameSlot?frames.length:0
   const playing=!!(timer||desk.vmd_playing)
   const hasTime=!!$('frameDt')&&+$('frameDt').value>0&&$('frameStart').value!==''
   const data=window.bioFlow.attachments()
   return {
     surface:'web',workspace:software.value,mode:labels[mode],selected:chosen.size,
     painted:dyes.size,hidden:hiddenAtoms.size,rotating:spin,pdb:!formats[idx]||formats[idx]==='pdb',
     pymol:!!window.bioDesktop.context(),vmd:vm,chimerax:!!window.bioChimeraX?.context(),frames:count,frame:playing?0:count?frameNo+1:0,playing,
     curve:!!curve,point:!!curve?.point,mapped:!!curve&&(!count||!!$('rowMatch')?.checked||hasTime),
     attachments:data.length,report:!!window.bioBlast.latest(),recent:[...recent]
   }
 }
 function candidates(s){
   const agent=window.bioFlow.enabled,online=location.protocol!=='file:'
   const editing=!!window.bioGeometry?.dirty
   const items=[],last=s.recent.at(-1),trajectory=s.frames>1
   const add=(id,text,group)=>{if(!items.some(i=>i.id===id))items.push({id,text,group})}
   const mol=()=>editing?null:s.pymol?add('showMol','显示 PyMOL','桌面'):add('openMol','打开 PyMOL','桌面')
   const vmd=()=>editing?null:s.vmd?add('showVmd','显示 VMD','桌面'):add('openVmd','打开 VMD','桌面')
   const scene=()=>{if(agent)add('scene','读取当前结构和选区信息','结构')}
   const focus=()=>add('focus','聚焦选区','选区')
   const view=()=>add('sticks','切换到球棍模型','显示')
   const render=()=>{if(!editing&&online&&s.pdb&&inventory.tools?.PyMOL)add('render','用 PyMOL 渲染 PNG','出图')}
   const attachments=window.bioFlow.attachments()
   const table=attachments.findLast(f=>f.kind==='table'||f.kind==='sdf')
   const peak=()=>{if(agent&&s.mapped)add('peak','定位曲线峰值','曲线')}
   const shared=()=>{if(agent)add('shared','查看共享数据','项目')}
   if(editing&&agent&&window.bioGeometry.context().undo_depth)add('undoGeometry','撤销上次坐标变换','坐标')
   const previous=agent?window.deskActivity?.archive().at(-1):null
   if(previous?.action==='color'&&previous.target&&!s.selected)add('followColor','聚焦刚才染色的原子','继续操作')
   if(previous?.action==='hide'&&previous.target)add('followHide','把刚才隐藏的原子显示出来','继续操作')
   if(previous?.source==='player'&&window.deskActivity.player())add('readPlayer','查看独立回放的当前帧','继续操作')
   if(previous?.action==='select'&&previous.source==='pymol')add('followMol','聚焦刚才在 PyMOL 选中的原子','继续操作')
   if(previous?.action==='select'&&previous.source==='vmd')add('followVmd','聚焦刚才在 VMD 点选的原子','继续操作')
   if(s.selected){
     if(s.selected===2&&agent&&last!=='measure')add('measure','测量选中原子的距离','测距')
     if(last==='measure')focus()
     add('dye','把选中的原子染成蓝色','染色')
     focus();scene()
     if(s.selected===2&&agent)add('measure','测量选中原子的距离','测距')
     add('clear','清除选择','选区')
     if(agent){
       add('localSticks','把选中的原子显示为球棍','选区')
       add('localSpheres','把选中的原子显示为球体','选区')
       add('localLines','把选中的原子显示为线框','选区')
       add('localReset','恢复选区默认样式','选区')
       add('coordinates','读取选区坐标和几何中心','坐标')
       if(s.selected===3)add('geomAngle','测量选区的三点夹角','坐标')
       if(s.selected===4)add('geomTorsion','测量选区的二面角','坐标')
       const name=window.bioSelection?.nextName?.()
       if(name)add('saveSelection','保存选区为 '+name,'选区')
     }
   }
   if(s.rotating)add('stop','停止旋转','显示')
   if(s.hidden)add('show','显示全部','显示')
   if(trajectory&&s.playing)add('pause','暂停轨迹','轨迹')
   if(last==='paint'||last==='dye'){
     if(historyColors.length)add('undo','撤销上次染色','染色')
     render()
   }
   if(s.report&&(last==='result'||s.workspace==='BLAST+'))add('reports','查看最近的比对结果','结果')
   if(s.point&&agent&&last==='point')add('point','读取当前曲线点和关联帧','曲线')
   if(s.curve&&['curve','point','trajectory'].includes(last))peak()
   if(table&&agent&&['file','attach'].includes(last))add('table','查看最近附件的概览','数据')
   if(['openMol','openVmd'].includes(last)&&s.pymol&&s.vmd)shared()
   if(trajectory){
     if(!s.vmd&&online&&s.pdb)vmd()
     if(agent&&['frame','pause','openVmd'].includes(last))add('current','当前第几帧','轨迹')
     if(!s.playing)add('play','播放轨迹','轨迹')
     if(agent){
       add('current','当前第几帧','轨迹')
       if(!s.playing&&s.frame<s.frames)add('next','跳到第 '+(s.frame+1)+' 帧','轨迹')
       if(!s.playing&&s.frame>1)add('previous','跳到第 '+(s.frame-1)+' 帧','轨迹')
     }
   }
   if(s.curve){
     if(agent&&s.point)add('point','读取当前曲线点和关联帧','曲线')
     peak()
     if(!agent)add('plot','显示曲线','曲线')
   }
   if(table&&agent)add('table','查看最近附件的概览','数据')
   if(agent&&attachments.filter(f=>f.backend==='namd').length===1&&attachments.some(f=>f.backend==='namd'&&f.hasTemp))add('temperature','查询最高温度所在步','数据')
   if(s.report)add('reports','查看最近的比对结果','结果')
   if(online&&s.pdb){
     if(!editing&&inventory.chimeraxDesktop){
       if(!s.chimerax)add('openCx','打开 ChimeraX','桌面')
       else{
         add('showCx','显示 ChimeraX','桌面')
         if(agent){
           add('cxScene','查看 ChimeraX 的结构和选区','ChimeraX')
           if(s.selected)add('cxTransfer','把网页选区发送到 ChimeraX','ChimeraX')
           add('cxSurface','在 ChimeraX 显示分子表面','ChimeraX')
           add('cxImage','渲染 ChimeraX 图片','ChimeraX')
         }
       }
     }
     if(s.workspace==='VMD'&&!s.vmd)vmd()
     if(s.workspace==='BLAST+'&&inventory.tools?.BLASTP&&inventory.db&&idx===0)add('blast','用 BLASTP 查找 1CRN A 链的相似序列','比对')
     const native={'Open Babel':'convert','GROMACS':'convert','OpenMM':'topology','NAMD':'readNam','CHARMM':'readCharm'}
     if(native[s.workspace]&&inventory.tools?.[s.workspace])add(native[s.workspace],'调用'+s.workspace,'本机工具')
     if(!s.pymol&&!s.vmd)mol()
   }
   if(historyColors.length&&(agent||s.painted||tint))add('undo','撤销上次染色','染色')
   if(s.painted||tint){
     render();add('colors','恢复默认配色','染色')
   }
   if(last==='style'||last==='focus')render()
   if(s.pymol||s.vmd||s.chimerax)shared()
   if(s.pymol||s.vmd||s.chimerax)add('syncSettings','设置视图同步','项目')
   scene()
   if(online&&s.pdb){mol();vmd()}
   if(s.mode!=='球棍')view()
   if(s.mode!=='丝带'&&residues.size>=4)add('cartoon','切换到丝带','显示')
   if(s.mode!=='线框')add('lines','切换到线框','显示')
   if(!s.selected)add('wholeColor','把结构染成紫色','染色')
   if(!s.rotating)add('rotate','开始旋转','显示')
   if(idx===1)add('demoDistance','测量首个 Cα 距离','测距')
   render()
   if(online&&inventory.tools?.BLASTP&&inventory.db&&idx===0)add('blast','用 BLASTP 查找 1CRN A 链的相似序列','比对')
   add('reset','重置视角','显示');add('zoom','放大','显示');add('unzoom','缩小','显示')
   add('examples','打开软件联用示例','示例')
   shared()
   add('geometryDesk','打开坐标与轨迹','坐标')
   if(agent&&trajectory){
     add('geomRmsd','分析当前轨迹全部原子相对第 1 帧的叠合 RMSD','轨迹')
     add('geomRmsf','计算当前轨迹全部原子相对第 1 帧的叠合 RMSF','轨迹')
     if(s.selected===2)add('geomSeries','计算当前轨迹选区的逐帧距离','轨迹')
   }
   if(previous)add('operations','查看操作记录','继续操作')
   if(agent&&window.bioFlow.hasHistory?.())add('history','查看历史记录','历史')
   return items
 }
 function snapshot(){
   const context=state(),options=candidates(context),settings=webSettings()
   const key=JSON.stringify([idx,version,context,options.map(o=>[o.id,o.text]),settings.provider,settings.model,settings.port])
   const ranked=result?.key===key?result:null
   const ids=ranked?.rank||[]
   const priority=id=>{const i=ids.indexOf(id);return i<0?ids.length:i}
   if(ids.length)options.sort((a,b)=>priority(a.id)-priority(b.id))
   return {key,context,options,settings,model:ranked?.model,notice:ranked?.notice,
      auto:autoFor(settings.provider),pending:request?.key===key,canAsk:!!settings.model&&settings.provider!=='rules'}
 }
 function describe(s){
   const parts=[s.workspace]
   if(s.selected)parts.push('已选 '+s.selected+' 个原子')
   if(s.frames>1)parts.push(s.playing?'播放中':('第 '+s.frame+' / '+s.frames+' 帧'))
   if(s.point)parts.push('已选曲线点')
   else if(s.curve)parts.push('当前曲线')
   if(parts.length===1){
     if(s.painted)parts.push('已染色 '+s.painted+' 个原子')
     else if(s.attachments)parts.push(s.attachments+' 个附件')
     else if(s.report)parts.push('已有比对结果')
     else parts.push(atoms.length+' 个原子',s.mode)
   }
   return parts.join(' · ')
 }
 function interested(){
   return !document.hidden&&($('commandPalette').open||
     (document.activeElement===field&&!field.value&&$('completionKey').value!=='off'&&!$('go').disabled))
 }
 function refresh(){
   window.commandCompletion?.refresh()
   window.commandMenu?.refresh()
   schedule()
 }
 function schedule(){
   clearTimeout(timerId)
   if(!interested()||!autoFor(provider.value))return
   const snap=snapshot()
   if(!snap.canAsk||snap.pending||result?.key===snap.key)return
   timerId=setTimeout(()=>{
     if(interested()&&autoFor(provider.value))ask(false)
   },Math.max(700,10000-(Date.now()-lastRequest)))
 }
 async function ask(manual=true){
   const s=snapshot()
   if(!s.canAsk||s.pending||(!manual&&result?.key===s.key))return
   const token=++serial
   request={key:s.key,token}
   result=null;lastRequest=Date.now();refresh()
   let data
   try{
     const response=await rawPost('recommend',{...s.settings,state:s.context,choices:s.options.map(o=>o.id)})
     data=await response.json()
   }catch{data={notice:'暂时无法连接模型，已保留即时推荐。'}}
   if(request?.token!==token)return
   request=null
   if(snapshot().key===s.key){
     const ids=new Set(s.options.map(o=>o.id))
     const rank=Array.isArray(data.rank)?data.rank.filter(id=>ids.has(id)):[]
     result={key:s.key,rank,model:rank.length?(data.model||s.settings.model):'',
        notice:rank.length?'':data.notice||'模型未返回可用指令，已保留即时推荐。'}
   }
   refresh()
 }
 function setAuto(on){
   save(autoKey(provider.value),on?'1':'0')
   if(!on){request=null;result=null}
   refresh()
 }
 function changedModel(){
   request=null;result=null;refresh()
 }
 document.addEventListener('visibilitychange',schedule)
 field.addEventListener('focus',schedule)
 field.addEventListener('input',schedule)
 return {snapshot,record,describe,ask,setAuto,refresh,schedule,changedModel}
})()
