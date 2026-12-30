// The examples are a view of available commands. Opening them never mutates the conversation.
window.commandMenu=(()=>{
 const panel=$('commandPalette'),trigger=$('help'),input=$('commandQuery'),list=$('commandResults')
 const once=$('suggestOnce'),automatic=$('suggestAuto'),note=$('suggestNote')
 const recommendations=window.recommendations
 const label=text=>window.BioMol?.translateLabel?.(text)??text
 const normalize=s=>s.normalize('NFKC').toLowerCase().replace(/\s+/g,'')
 let matches=[],cursor=0,anchor='',signature='',composing=false
 function highlight(i,byKeyboard=true){
   if(!matches.length)return
   cursor=(i+matches.length)%matches.length
   anchor=byKeyboard?matches[cursor].id:''
   Array.from(list.children).forEach((row,j)=>row.setAttribute('aria-selected',String(j===cursor)))
   const active=list.children[cursor]
   input.setAttribute('aria-activedescendant',active.id)
   if(byKeyboard)active.scrollIntoView({block:'nearest'})
 }
 function insert(option){
   if(!option)return
   const current=recommendations.snapshot().options.find(o=>o.id===option.id&&o.text===option.text)
   if(!current){refresh();return}
   close()
   field.setRangeText(label(current.text),0,field.value.length,'end')
   field.dispatchEvent(new Event('input',{bubbles:true}))
 }
 function refresh(){
   if(!panel.open)return
   const s=recommendations.snapshot()
   const q=normalize(input.value)
   $('commandScene').textContent=recommendations.describe(s.context)
   $('commandSource').textContent=s.pending?'正在推荐…':s.model?'模型推荐':'即时推荐'
   $('commandSource').title=s.model||''
   once.disabled=s.pending||!s.canAsk
   once.textContent=s.pending?'推荐中…':s.model?'重新推荐':'用模型推荐'
   automatic.disabled=!s.canAsk
   automatic.checked=s.auto
   const local=s.settings.provider==='local'
   const source=s.settings.provider==='rules'?'手动操作':local?'本地模型':'云端模型'
   note.textContent=s.notice||(s.canAsk?
     (s.model?'已由 '+s.model+' 排序。':'')+source+'只接收操作类型、数量和候选指令。'+(local?'':'调用可能计费。'):
     source==='手动操作'?'当前使用即时推荐。选择云端或本地模型后可用模型排序。':'请先在工作台选择模型。即时推荐仍可使用。')
   const next=s.options.filter(o=>normalize(o.text+o.group).includes(q)||
     normalize(label(o.text)+label(o.group)).includes(q))
   const key=JSON.stringify([q,next])
   if(signature===key)return
   signature=key
   matches=next
   list.replaceChildren()
   if(!matches.length){
     make('p',list,'没有匹配的指令，试试「选区」「显示」或「打开」。')
     input.removeAttribute('aria-activedescendant')
     return
   }
   for(const option of matches){
     const row=make('button',list,'',()=>insert(option))
     row.type='button';row.id='suggestion-'+option.id;row.tabIndex=-1
     row.setAttribute('role','option')
     make('small',row,option.group)
     make('span',row,option.text)
     make('span',row,'↵').setAttribute('aria-hidden','true')
   }
   const current=matches.findIndex(o=>o.id===anchor)
   if(current<0)list.scrollTop=0
   highlight(Math.max(0,current),current>=0)
 }
 function close(){
   if(!panel.open)return
   panel.close()
   trigger.setAttribute('aria-expanded','false')
   field.focus({preventScroll:true})
 }
 function toggle(){
   if(panel.open)return close()
   if(document.querySelector('dialog[open]'))return
   anchor='';signature='';composing=false;input.value=''
   panel.showModal()
   trigger.setAttribute('aria-expanded','true')
   refresh();input.focus({preventScroll:true})
   recommendations.schedule()
 }
 trigger.onclick=toggle
 $('commandClose').onclick=close
 once.onclick=()=>recommendations.ask()
 automatic.onchange=()=>recommendations.setAuto(automatic.checked)
 input.oninput=()=>{anchor='';refresh()}
 input.oncompositionstart=()=>{composing=true}
 input.oncompositionend=()=>{composing=false;refresh()}
 panel.addEventListener('cancel',e=>{e.preventDefault();close()})
 panel.onclick=e=>{
   if(e.target!==panel)return
   const r=panel.getBoundingClientRect()
   if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close()
 }
 window.addEventListener('keydown',e=>{
   if(composing||e.isComposing||e.keyCode===229||draftComposing)return
   const shortcut=(e.metaKey||e.ctrlKey)&&!e.shiftKey&&!e.altKey&&(e.code==='KeyK'||e.key.toLowerCase()==='k')
   if(shortcut){
     e.preventDefault();e.stopPropagation()
     if(!e.repeat)toggle()
     return
   }
   if(!panel.open)return
   if(e.key==='Escape'){
     e.preventDefault();e.stopPropagation();close();return
   }
   if(e.target!==input||e.altKey||e.metaKey||e.ctrlKey)return
   if(['ArrowDown','ArrowUp','Enter'].includes(e.key)){
     e.preventDefault();e.stopPropagation()
     if(e.key==='Enter'){if(!e.repeat)insert(matches[cursor])}
     else highlight(cursor+(e.key==='ArrowDown'?1:-1))
   }
 },true)
 return {refresh}
})()
