// Operations in this panel address rendered structures, never source atom coordinates.
import {translateLabel as t} from './i18n'

export function mountComparisonPanel(host, renderer, stopSpin){
  function el(parent,tag,id,text=''){
    const node=document.createElement(tag)
    if(id)node.id=id
    node.textContent=text
    parent.append(node)
    return node
  }
  const button=(parent,id,text,run)=>{
    const b=el(parent,'button',id,text)
    b.type='button';b.onclick=run
    return b
  }
  const config=el(host,'label','pv-auto-compare')
  const auto=el(config,'input','pv-auto-separate')
  auto.type='checkbox';auto.checked=true
  el(config,'span','','添加后自动并排')
  const notice=el(host,'div','pv-reference-notice')
  notice.setAttribute('role','status')
  const box=el(host,'div','pv-comparison')
  box.hidden=true
  const bar=el(box,'div','pv-layout-buttons')
  const separate=button(bar,'pv-separate','全部并排',()=>manual('separate',[],'all'))
  const targetLabel=el(box,'label','pv-target-label','作用范围')
  const target=el(box,'select','pv-structure-target')
  targetLabel.htmlFor=target.id
  target.translate=false
  const actions=el(box,'div','pv-target-actions')
  const focus=button(actions,'pv-ref-focus','聚焦',()=>manual('focus'))
  const toggle=button(actions,'pv-ref-visible','隐藏',()=>manual(toggle.dataset.action))
  const reset=button(actions,'pv-ref-reset','原位',()=>manual('reset'))
  const distance=el(box,'label','pv-step-label')
  el(distance,'span','','移动步长')
  const step=el(distance,'input','pv-move-step')
  step.type='number';step.min='0.01';step.max='10000';step.value='5';step.step='any'
  el(distance,'span','','Å')
  const axes=el(box,'div','pv-move-axes')
  for(const [i,key] of ['X','Y','Z'].entries()){
    const group=el(axes,'div')
    for(const sign of [-1,1]){
      const b=button(group,'pv-move-'+key.toLowerCase()+(sign>0?'-plus':'-minus'),key+(sign>0?'＋':'−'),()=>{
        if(!step.value||!step.checkValidity()){step.reportValidity();return}
        const vector=[0,0,0]
        vector[i]=step.valueAsNumber*sign
        manual('move',vector)
      })
      b.title=key+(sign>0?' +':' −')+' (Å)'
    }
  }
  const drag=button(box,'pv-ref-drag','拖动目标',()=>setDrag(!overlay))
  const info=el(box,'div','pv-ref-offset')
  const note=el(box,'small','pv-drag-help','仅改变显示位置，原文件坐标不变。')
  let busy=false,lastMenu='',overlay,gesture
  const listeners=new Set()
  let snapshot={rows:[],options:[],selected:[],target:'',busy:false,error:''}
  let activeKey='',snapshotKey=''
  function publish(rows,selected){
    const id=target.value
    const key=JSON.stringify([id,rows.map(r=>r.id)])
    if(key!==activeKey&&!busy){
      activeKey=key
      if(id)renderer.setStructureTarget(id)
    }
    const error=notice.classList.contains('pv-ref-error')?notice.textContent:''
    const next=JSON.stringify([id,rows,busy,error,renderer.treeStatus().outline,renderer.appearance.outlineWidth,renderer.appearance.cxSurface,window.viewerLayout?.surfaceBusy?.(),document.documentElement.lang])
    if(snapshotKey===next)return
    snapshotKey=next
    snapshot={rows,selected,target:id,busy,error,options:Array.from(target.options,opt=>({value:opt.value,text:opt.text}))}
    for(const fn of listeners)fn()
  }
  const structures=()=>renderer.referenceState().structures
  function names(row){
    return row.custom||row.label===row.name?row.name:row.name+' · '+row.label
  }
  // Only internal IDs form a scope. User names may contain commas.
  function inScope(rows,id){
    if(id==='all')return rows
    const ids=new Set(id.split(','))
    return rows.filter(r=>ids.has(r.id))
  }
  function refresh(preferred){
    const rows=structures()
    const compare=rows.length>1
    box.hidden=!compare&&!rows.some(r=>r.offset.some(x=>Math.abs(x)>.0001))
    if(box.hidden||host.hidden)setDrag(false)
    let selected=inScope(rows,typeof preferred==='string'?preferred:target.value)
    if(!selected.length&&rows.length)selected=[rows[1]||rows[0]]
    const id=compare&&selected.length===rows.length?'all':selected.map(r=>r.id).join(',')
    const group=selected.length>1&&id!=='all'
    const en=document.documentElement.lang==='en'
    const key=JSON.stringify([en,group&&id,rows.map(r=>[r.id,r.name,r.label])])
    if(key!==lastMenu){
      target.replaceChildren(...rows.map(r=>Object.assign(new Option(names(r),r.id),{title:r.label})))
      if(compare){
        const count=en?' ('+rows.length+')':'（'+rows.length+'）'
        target.add(new Option(t('全部结构')+count,'all'))
      }
      if(group){
        const label=en?selected.length+' structures':'已选 '+selected.length+' 个结构'
        target.add(Object.assign(new Option(label,id),{title:selected.map(names).join(en?', ':'、')}))
      }
      lastMenu=key
    }
    if(target.value!==id)target.value=id
    publish(rows,selected)
    if(box.hidden)return
    const visible=selected.some(r=>r.visible)
    const allVisible=selected.every(r=>r.visible)
    if(!visible)setDrag(false)
    for(const item of box.querySelectorAll('button,input,select'))item.disabled=busy
    bar.hidden=!compare
    reset.textContent=target.value==='all'?'全部回原位':'原位'
    toggle.dataset.action=allVisible?'hide':'show'
    toggle.textContent=allVisible?'隐藏':'显示'
    focus.disabled=drag.disabled=busy||!visible
    info.textContent=selected.length===1?t('位置偏移')+'  ('+selected[0].offset.map(x=>Number(x.toFixed(2))).join(', ')+') Å'
      :t('整体移动，保持相对位置。')
    target.title=target.selectedOptions[0]?.title||target.selectedOptions[0]?.text||''
  }
  function notify(text='',error=false){
    notice.textContent=text
    notice.classList.toggle('pv-ref-error',error)
  }
  async function run(id,action,args=[]){
    if(busy||gesture)throw Error('请等待上一次移动结束。')
    busy=true
    if(notice.classList.contains('pv-ref-error'))notify()
    try{
      if(overlay&&action!=='move')setDrag(false)
      refresh()
      if(!['style','color','animation'].includes(action)||action==='animation'&&args[0]==='spin')stopSpin()
      const result=await renderer.controlStructure(id,action,args)
      notify(({style:'已切换显示方式。',animation:'已更新动画。',color:'已更新配色。',move:'已移动目标。',reset:'已恢复原位。',separate:'已重新并排。',show:'已显示目标。',hide:'已隐藏目标。',focus:'已聚焦目标。'})[action])
      return result
    }finally{busy=false;refresh()}
  }
  async function manual(action,args=[],id=target.value){
    try{await run(id,action,args)}
    catch(error){notify(error.message,true);refresh()}
  }
  // A drag is one operation. The arrow previews a screen-space displacement.
  // Release converts it to a world-space vector at the target's depth.
  function setDrag(on){
    if(!!overlay===on)return
    gesture=undefined
    overlay?.remove();overlay=undefined
    drag.setAttribute('aria-pressed',String(on))
    note.textContent=on?'在画布上拖出箭头，松开移动目标。按 Esc 退出。':'仅改变显示位置，原文件坐标不变。'
    if(!on)return
    stopSpin()
    const canvas=renderer.getCanvas()
    const layer=overlay=document.createElement('div')
    layer.style.cssText='position:absolute;inset:0;z-index:3;cursor:move;touch-action:none;user-select:none'
    canvas.parentElement.append(layer)
    const line=el(layer,'div')
    line.style.cssText='position:absolute;height:3px;transform-origin:0 50%;background:#10755e;box-shadow:0 0 0 1px white;pointer-events:none'
    line.hidden=true
    const arrow=el(line,'div')
    arrow.style.cssText='position:absolute;right:-5px;top:-5px;border-left:11px solid #10755e;border-block:6px solid transparent'
    // The target-drag overlay covers the canvas. Let Mol* start its normal
    // middle-button pan here too. It already tracks move/up on the window.
    layer.onmousedown=e=>{
      if(e.button!==1||gesture)return
      e.preventDefault()
      canvas.dispatchEvent(new MouseEvent('mousedown',e))
    }
    layer.onpointerdown=e=>{
      if(busy||gesture||e.button!==0)return
      e.preventDefault();e.stopPropagation()
      const rect=layer.getBoundingClientRect()
      gesture={id:e.pointerId,x:e.clientX,y:e.clientY,target:target.value,
        key:JSON.stringify(structures().map(r=>[r.id,r.center,r.visible]))}
      line.style.left=(e.clientX-rect.left)+'px';line.style.top=(e.clientY-rect.top)+'px'
      layer.setPointerCapture(e.pointerId)
    }
    layer.onpointermove=e=>{
      if(gesture?.id!==e.pointerId)return
      const dx=e.clientX-gesture.x,dy=e.clientY-gesture.y
      line.hidden=Math.hypot(dx,dy)<3
      line.style.width=Math.hypot(dx,dy)+'px'
      line.style.transform='rotate('+Math.atan2(dy,dx)+'rad)'
    }
    layer.onpointerup=e=>{
      if(gesture?.id!==e.pointerId)return
      const start=gesture
      gesture=undefined;line.hidden=true
      if(start.key!==JSON.stringify(structures().map(r=>[r.id,r.center,r.visible])))return notify('结构已变化，请重新操作。',true)
      const dx=e.clientX-start.x,dy=e.clientY-start.y
      if(Math.hypot(dx,dy)<3)return
      const rows=inScope(structures(),start.target).filter(r=>r.visible)
      if(!rows.length)return
      const center=[0,1,2].map(i=>rows.reduce((sum,r)=>sum+r.center[i],0)/rows.length)
      manual('move',renderer.dragVector(center,dx,dy),start.target)
    }
    layer.onlostpointercapture=layer.onpointercancel=()=>{gesture=undefined;line.hidden=true}
  }
  drag.setAttribute('aria-pressed','false')
  window.addEventListener('keydown',e=>{
    if(overlay&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();setDrag(false)}
  },true)
  function choose(id){
    if(busy)return
    setDrag(false)
    if(notice.classList.contains('pv-ref-error'))notify()
    refresh(id)
  }
  target.onchange=()=>choose(target.value)
  renderer.onStructureTarget(id=>{if(!busy&&id&&id!==target.value)choose(id)})
  new MutationObserver(()=>refresh()).observe(document.documentElement,{attributes:true,attributeFilter:['lang']})
  new MutationObserver(()=>refresh()).observe(host,{attributes:true,attributeFilter:['hidden']})
  renderer.watchTree(()=>refresh())
  function rename(id,name,ref){
    if(busy||gesture)throw Error('请等待上一次移动结束。')
    if(!ref||id!==target.value)throw Error('结构已变化，请重新操作。')
    renderer.renameStructure(id,name,ref)
    notify()
    refresh(id)
    window.dispatchEvent(new Event('biodesk-state'))
  }
  return {run,manual,notify,refresh,choose,rename,get target(){return target.value},
    subscribe(fn){listeners.add(fn);return ()=>listeners.delete(fn)},
    snapshot:()=>snapshot,
    async added(previous){
      const rows=structures()
      const current=rows.find(r=>!previous.has(r.id))
      refresh(current?.id)
      if(auto.checked&&rows.length>1){
        try{await run('all','separate');notify('已添加并分开显示。')}
        catch(error){notify(error.message,true)}
      }else notify('已添加结构。')
    }}
}
