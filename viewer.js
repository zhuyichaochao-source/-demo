// Normalize wheel, pinch and right drag for the shared Mol* camera.
window.viewTools=(()=>{
 const surface=$('view'),distance=()=>v.CAMERA_Z-v.getView()[3]
 let base=distance(),pending=0,raf=0,drag=null
 const percent=()=>{if(base>0)$('zoomPct').textContent=Math.round(base/distance()*100)+'%'}
 v.setViewChangeCallback(percent)
 function beforeReset(){
   if(raf)cancelAnimationFrame(raf)
   raf=0;pending=0;drag=null;v.setZoomLimits(1,1e8)
 }
 function afterReset(){
   base=distance()
   v.setZoomLimits(Math.max(1,base/12),base*5);percent()
 }
 function accumulate(change){
   if(!Number.isFinite(change))return
   pending+=change
   if(!raf)raf=requestAnimationFrame(()=>{
     const step=Math.max(-.32,Math.min(.32,pending))
     pending=0;raf=0
     if(step)v.zoom(Math.exp(step))
   })
 }
 surface.addEventListener('wheel',e=>{
   e.preventDefault();e.stopImmediatePropagation()
   const unit=e.deltaMode===1?22:e.deltaMode===2?surface.clientHeight:1
   accumulate(-e.deltaY*unit*(e.ctrlKey ? .009 : .00165))
 },{passive:false,capture:true})
 surface.addEventListener('mousedown',e=>{
   if(e.button===2&&!e.ctrlKey)drag={y:e.clientY}
 },true)
 window.addEventListener('mousemove',e=>{
   if(!drag)return
   if(!(e.buttons&2)){drag=null;return}
   e.stopImmediatePropagation();e.preventDefault()
   accumulate((e.clientY-drag.y)*.005)
   drag.y=e.clientY
 },true)
 window.addEventListener('mouseup',()=>{drag=null},true)
 window.addEventListener('blur',()=>{drag=null})
 let pinch=1
 surface.addEventListener('gesturestart',e=>{e.preventDefault();pinch=1},{passive:false})
 surface.addEventListener('gesturechange',e=>{
   e.preventDefault()
   if(e.scale>0){accumulate(Math.log(e.scale/pinch));pinch=e.scale}
 },{passive:false})
 afterReset()
 return {beforeReset,afterReset,base:()=>base}
})()

// The header and drop target use the same file router. Load topology before trajectory.
;(()=>{
 const input=$('file'),drop=$('dropTarget')
 let uploading=false
 async function importFiles(items){
   if(uploading||$('go').disabled)return msg('请等待当前操作完成后再上传。')
   const files=[...items].sort((a,b)=>Number(/\.(xtc|dcd)$/i.test(a.name))-Number(/\.(xtc|dcd)$/i.test(b.name)))
   if(!files.length)return
   if(window.mdStudio?.handles(files))return window.mdStudio.importFiles(files)
   uploading=true;$('open').disabled=true;$('open').textContent='读取中…'
   $('blastReport').hidden=true
   let failedPdb=false
   try{
     for(const f of files){
       const ext=f.name.toLowerCase().split('.').pop()
       try{
         if(ext==='mvsx'){
           if(f.size>64*1024**2)throw Error('场景超过 64 MiB。')
           await window.bioScene.open(new Uint8Array(await f.arrayBuffer()));continue
         }
         if(window.bioData?.handlesOne(f)){
           await window.bioData.importFiles([f]);continue
         }
         if(f.size>3000000&&!['xtc','dcd'].includes(ext))throw Error('文本文件上限为 3 MB。')
         const engine={xtc:'VMD',dcd:'VMD',gro:'GROMACS',xvg:'GROMACS',tsv:'BLAST+',m8:'BLAST+',sdf:'Open Babel',mol2:'Open Babel',xyz:'Open Babel',csv:'OpenMM'}[ext]
         if(['crd','xml'].includes(ext)){
           if(!window.bioFlow.enabled)$('flowMode').click()
           if(!window.bioFlow.enabled)throw Error('请启动本机服务以读取此附件。')
           window.bioFlow.include(f.name,await f.text())
         }else{
           if(engine){
             if(engine==='VMD'&&failedPdb)throw Error('本次 PDB 未能载入，已跳过轨迹。')
             workspace(engine)
           }else if(['pdb','ent'].includes(ext)){
             const count=(await f.text()).split(/^ENDMDL.*$/m).filter(s=>/^(ATOM  |HETATM)/m.test(s)).length
             workspace(count>1?'VMD':'PyMOL')
           }else if(['log','txt','out'].includes(ext)){
             const text=await f.text()
             if(/^\s*ETITLE:/m.test(text))workspace('NAMD')
             else if(/^\s*DYNA>/m.test(text))workspace('CHARMM')
             else if(text.split(/\r?\n/).some(l=>l.split('\t').length===12))workspace('BLAST+')
             else throw Error('未识别日志或表格，请检查表头。')
           }else throw Error('请上传结构、轨迹、日志或数据表。')
           await readFile(f)
         }
         msg('已导入 '+f.name)
       }catch(e){if(['pdb','ent'].includes(ext))failedPdb=true;msg(f.name+' · '+e.message)}
     }
   }finally{uploading=false;$('open').disabled=false;$('open').textContent='↑ 上传文件'}
 }
 input.onchange=()=>{const files=[...input.files];input.value='';importFiles(files)}
 $('open').title='点击或拖放结构、模拟输入、轨迹、结果包或数据表'
 window.addEventListener('dragover',e=>{
   if(!e.dataTransfer.types.includes('Files'))return
   e.preventDefault();drop.hidden=false
 })
 window.addEventListener('dragleave',e=>{if(!e.relatedTarget)drop.hidden=true})
 window.addEventListener('drop',e=>{e.preventDefault();drop.hidden=true;importFiles(e.dataTransfer.files)})
})()
// Keep the model and the color controls accessible above a timeline or tool result.
;(()=>{
 const rack=$('workspace'),view=$('view'),paints=$('paints')
 function placePalette(){
   if(window.viewerLayout)return
   const next=rack.hidden?$('sequence'):$('toolsHelp')
   if(paints.nextElementSibling!==next)next.before(paints)
 }
 new MutationObserver(placePalette).observe(rack,{attributes:true,attributeFilter:['hidden']})
 placePalette()
 new ResizeObserver(()=>{
   view.style.setProperty('--panel-height',rack.offsetHeight+'px')
 }).observe(rack)
 let width=0,height=0
 new ResizeObserver(([entry])=>{
   const r=entry.contentRect
   if(!r.width||!r.height||r.width===width&&r.height===height)return
   width=r.width;height=r.height
   v.resize()
 }).observe(view)
})()

// Only resolved IDs and local port numbers cross into the desktop settings.
function webSettings(){
 return {provider:provider.value,model:provider.value==='rules'?'':selectedModel(),
         port:provider.value==='local'?$('port').value:'11434',shortcut:$('completionKey').value}
}
