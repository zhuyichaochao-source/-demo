// Completion and prefix matching run locally. A model can reorder the candidates.
window.commandCompletion=(()=>{
 const pick=$('completionKey'),hint=$('completionHint')
 // Earlier releases also saved Tab when testing the old default. Migrate it once.
 const prior=saved('completionKey')
 const choice=saved('completionKey.v2')||(prior==='Tab'?'Space':prior)
 pick.value=[...pick.options].some(o=>o.value===choice)?choice:'Space'
 let composing=false,dismissed=false,shown=''
 const normalize=s=>[...s.normalize('NFKC').toLowerCase()].filter(ch=>ch.trim()).join('')
 function recommend(){
   if((document.activeElement!==field&&field.value)||pick.value==='off'||composing||dismissed||field.disabled||$('go').disabled)return ''
   const text=field.value
   if(field.selectionEnd!==text.length||field.selectionStart!==field.selectionEnd||text.includes('\r')||text.includes('\n')||text.trimEnd()!==text)return ''
   const q=normalize(text),items=window.recommendations.snapshot().options.map(o=>o.text)
   if(!q)return items[0]
   const match=items.find(s=>normalize(s).startsWith(q)&&normalize(s)!==q)
   if(match)return match
   // Match the displayed application's name for keyboard completion only.
   const prefix=q.startsWith('打开')?q.slice(2):q
   if(prefix.length>=2){
     for(const name of ['PyMOL','VMD','ChimeraX']){
       if(!normalize(name).startsWith(prefix))continue
       return items.find(s=>['打开 '+name,'显示 '+name].includes(s)&&normalize(s)!==q)||''
     }
   }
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
   field.focus?.({preventScroll:true})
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
