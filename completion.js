// Recommendations are local. Accepting one only edits the draft.
window.commandCompletion=(()=>{
 const pick=$('completionKey'),hint=$('completionHint')
 // Earlier releases also saved Tab when testing the old default. Migrate it once.
 const prior=saved('completionKey')
 const choice=saved('completionKey.v2')||(prior==='Tab'?'Space':prior)
 pick.value=[...pick.options].some(o=>o.value===choice)?choice:'Space'
 let composing=false,dismissed=false,shown=''
 const normalize=s=>s.normalize('NFKC').toLowerCase().replace(/\s/g,'')
 function commands(){
   const items=[]
   const online=location.protocol!=='file:',agent=window.bioFlow?.enabled
   const pdb=!formats[idx]||formats[idx]==='pdb'
   const trajectory=idx===frameSlot&&frames.length>1
   if(chosen.size){
     items.push('把选中的原子染成蓝色','聚焦选区','清除选择')
     if(chosen.size===2&&agent)items.push('测量选中原子的距离')
   }
   if(online){
     if(trajectory){
       if(agent)items.push('当前第几帧')
       items.push('播放轨迹','暂停轨迹','打开 VMD')
       if(agent)items.push('跳到第 '+Math.min(4,frames.length)+' 帧')
       if(!$('curveBox').hidden&&agent)items.push('定位曲线峰值')
     }
     if(pdb&&!window.bioDesktop.context())items.push('打开 PyMOL')
     if(agent)items.push('读取当前结构和选区信息','查看共享数据','用 BLASTP 查找 1CRN A 链的相似序列')
     if(pdb&&window.bioDesktop.context())items.push('打开 PyMOL')
   }
   items.push('切换到球棍模型','切换到丝带','把结构染成紫色','开始旋转','停止旋转','重置视角','默认配色')
   return items
 }
 function recommend(){
   if(document.activeElement!==field||pick.value==='off'||composing||dismissed||field.disabled||$('go').disabled)return ''
   const text=field.value
   if(field.selectionEnd!==text.length||field.selectionStart!==field.selectionEnd||/[\r\n]|\s$/.test(text))return ''
   const q=normalize(text),items=commands()
   if(!q)return items[0]
   const match=items.find(s=>normalize(s).startsWith(q)&&normalize(s)!==q)
   if(match)return match
   if(/^py(?:m(?:o(?:l)?)?)?$/.test(q)&&items.includes('打开 PyMOL'))return '打开 PyMOL'
   if(/^(?:vm|vmd)$/.test(q)&&items.includes('打开 VMD'))return '打开 VMD'
   return ''
 }
 const keyLabel=()=>pick.selectedOptions[0].text
 function update(){
   const text=recommend()
   if(shown===text&&hint.hidden===!text&&hint.dataset.key===pick.value)return
   shown=text;hint.hidden=!text;hint.dataset.key=pick.value
   hint.replaceChildren()
   if(!text)return
   const key=document.createElement('kbd'),action=document.createElement('span')
   key.textContent=keyLabel();action.textContent='补全'
   hint.append(key,text,action)
 }
 function accept(){
   if(!shown||hint.hidden||shown!==recommend())return false
   field.setRangeText(shown,0,field.value.length,'end')
   field.dispatchEvent(new Event('input',{bubbles:true}))
   return true
 }
 pick.onchange=()=>{save('completionKey.v2',pick.value);dismissed=false;update()}
 hint.onpointerdown=e=>e.preventDefault()
 hint.onmousedown=e=>e.preventDefault()
 hint.onclick=accept
 field.addEventListener('compositionstart',()=>{composing=true;update()})
 field.addEventListener('compositionend',()=>{composing=false;dismissed=false;update()})
 field.addEventListener('input',()=>{dismissed=false;update()})
 field.addEventListener('focus',()=>{dismissed=false;update()})
 field.addEventListener('blur',()=>{composing=false;update()})
 for(const name of ['click','keyup','select','selectionchange'])field.addEventListener(name,update)
 field.addEventListener('keydown',e=>{
   if(composing||e.isComposing||e.keyCode===229||e.shiftKey||e.altKey||e.metaKey||e.repeat)return
   if(e.key==='Escape'&&shown&&!e.ctrlKey){
     dismissed=true;update();e.preventDefault();e.stopPropagation();return
   }
   const space=e.key===' '||e.key==='Spacebar'||e.key==='Space'||e.code==='Space'
   const key=space?(e.ctrlKey?'CtrlSpace':'Space'):e.ctrlKey?'':e.key
   if(pick.value===key&&accept())e.preventDefault()
 })
 update()
 return {get composing(){return composing},refresh:update}
})()
