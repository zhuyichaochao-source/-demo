let projectID=crypto.randomUUID()
const $=s=>document.getElementById(s), log=$('log'),field=$('input'),model=$('model')
const labels=['丝带','球棍','空间填充','线框'],colors={蓝:'#559eff',紫:'#ae8cff',绿:'#4adba3',粉:'#ff8cbc',红:'#fc586f',黄:'#ffc95f',橙:'#ff9544',青:'#59e3db',白:'#eeeeff'}
let current,mode=0,tint='',atoms=[],spin=false,idx=0
function msg(text,cls='reply'){const el=document.createElement('div');el.className=cls;el.textContent=text;log.append(el);log.scrollTop=log.scrollHeight}
function showCommandLatency(parent,ms){
 if(!Number.isFinite(ms)||ms<0)return
 const value=ms>=1000?(ms/1000).toFixed(2)+' 秒':ms<1?'不足 1 毫秒':Math.round(ms)+' 毫秒'
 const badge=make('small',parent,'端到端时延 '+value)
 badge.className='commandLatency';badge.setAttribute('data-ms',String(ms))
}
// One clock per submission. Include all decisions, tool calls and final UI updates.
async function timeCommand(query,action){
 const started=performance.now(),before=log.lastChild,timing={}
 try{return await action(timing)}
 finally{
  const ms=performance.now()-started
  if(timing.turn)timing.turn.elapsedMs=ms
  if(log.lastChild===before)msg(query,'me')
  showCommandLatency(log.lastChild,ms)
  log.scrollTop=log.scrollHeight
  // Publish the result and its duration together, even just before a tab switch.
  void window.deskLink?.sync?.()
 }
}
function suggestions(){
if(window.bioFlow?.enabled)return window.bioFlow.examples()
log.scrollTop=0;log.innerHTML='<h3>想怎么看这个结构？</h3><p>选择「原子」后点击结构，按住 Shift 可多选。点左下角色块染色，双击聚焦。</p><small>试试这些指令</small>'
;['切换到球棍模型','把结构染成紫色','开始自动旋转','载入双链示例并测量首个 Cα 距离'].forEach((q,i)=>{const b=document.createElement('button');b.className='card';b.innerHTML='<span>'+['◈','◉','⟳','↔'][i]+'</span>'+q;b.onclick=()=>send(q);log.append(b)})
}
suggestions()
const v=window.bioRenderer=BioMol.primary($('view'))
const ribbonHint='丝带显示需要至少 4 个 Cα 原子，当前结构可用球棍或空间填充。'
let ribbonAvailable=false
function ribbonStyle(color){
 return window.viewerLayout ? {color:color||window.viewerLayout.ribbon(),arrows:true,thickness:.38} : {color:color||'spectrum',thickness:.5}
}
// The base, dye and selection layers must use the same representation.
function modeStyle(color){
 const c=color?{color}:{colorscheme:'Jmol'}
 // A temporary ball-and-stick view makes individual atoms pickable on a
 // ribbon. Cancelling or completing a distance leaves the user's styles intact.
 switch(ruling&&mode===0?1:mode){
  case 0:return {cartoon:ribbonStyle(color)}
  case 1:return {stick:{...c,radius:.15},sphere:{...c,scale:.23}}
  case 2:return {sphere:c}
  case 3:return {line:{...c,linewidth:2}}
 }
}
let styleRevision=0
function applyQuickStyle(style,appearance){
 if(style===0&&!ribbonAvailable)return false
 // A temporary measurement view would otherwise mask a ribbon request.
 if(ruling){ruling=false;first=null;lastHit=null}
 styleRevision++
 // A model-wide component style masks every quick style. Keep local edits.
 if(overrides.size===atoms.length)overrides.clear()
 mode=style
 v.setQuickStyle?.(mode)
 if(appearance)v.setAppearance(appearance)
 paint()
 window.recommendations?.record('style')
 return true
}
// Exact action IDs shared by buttons, the quick planner and workflow view calls.
function quickStylePreset(action){
 const style=labels.indexOf(action)
 if(style!==-1)return {action,style}
 const alias=typeof action==='string'?action.replaceAll(' ','').toLowerCase():''
 if(['chimerax表面','chimerax分子表面','chimeraxsurface'].includes(alias))
   return {action:'ChimeraX 表面',style:2,appearance:{surface:true,cxSurface:'plain',illustrative:false}}
 if(['静电势','静电势表面','静电势着色','chimerax静电势','chimerax静电势着色','chimerax静电势表面','chimeraxesp'].includes(alias))
   return {action:'静电势着色',style:2,appearance:{surface:true,cxSurface:'esp',illustrative:false}}
 switch(action){
  case '分子表面':case '表面':return {action:'表面',style:2,appearance:{surface:true,cxSurface:undefined}}
  case '标准光照':return {action,appearance:{illustrative:false}}
  case '插画描边':return {action,appearance:{illustrative:true,cxSurface:undefined}}
  case '空间填充插画':case '空间填充插画描边':
   return {action:'空间填充插画描边',style:2,appearance:{surface:false,cxSurface:undefined,illustrative:true}}
 }
}
async function applyStylePreset({action,style,appearance},fromModel=false){
 const structure=current,project=projectID,activity=window.deskActivity
 const modelKey=()=>JSON.stringify([provider.value,selectedModel(),$('port').value])
 const source=fromModel&&modelKey()
 const expectedMode=style??mode
 const prior=style===undefined?v.treeStatus?.().mainType:undefined
 const look={...v.appearance,...(style===undefined?{}:{surface:false,cxSurface:undefined}),...appearance}
 if(style===undefined){
  // Lighting alone must not reset the main or local representations.
  styleRevision++
  v.setAppearance(look)
  paint()
  window.recommendations?.record('style')
 }else if(!applyQuickStyle(style,appearance&&look))throw Error(ribbonHint)
 const revision=styleRevision
 // A surface calculation can outlive the model, or a later click can replace it.
 await v.ready?.()
 if(revision!==styleRevision||structure!==current||project!==projectID||fromModel&&source!==modelKey())
   throw Error('结构、模型或样式已切换，本次显示请求已失效。')
 const actual=v.appearance||{},tree=v.treeStatus?.()
 const expectedType=look.cxSurface?'chimerax-surface':look.surface?'molecular-surface':
   prior||['cartoon','ball-and-stick','spacefill','line'][expectedMode]
 // Never accept a representation on a comparison model or a stale button
 // label as evidence of a successful change to the primary structure.
 if(tree?.mainType!==undefined&&!tree.mainType)throw Error('当前文件没有可见的表示，请先显示或恢复该结构。')
 if(tree?.mainType!==undefined&&tree.mainType!==expectedType||
    tree?.outline!==undefined&&tree.outline!==!!look.illustrative||
    mode!==expectedMode||!!actual.surface!==!!look.surface||actual.cxSurface!==look.cxSurface||
    !!actual.illustrative!==!!look.illustrative||look.cxSurface&&(tree?.mainType??tree?.type)!=='chimerax-surface')
   throw Error('当前视图与请求的样式不符，请检查显示结果。')
 const record=()=>activity?.add('view',{detail:action})
 if(fromModel&&activity?.asAgent)activity.asAgent(record)
 else record()
 return {...quickStyleState(),main_type:tree?.mainType??tree?.type,outline:tree?.outline}
}
function quickStyleState(){
 const {surface,cxSurface,illustrative=false}=v.appearance||{}
 const style=!surface?labels[mode]:cxSurface==='esp'?'静电势着色':cxSurface==='plain'?'ChimeraX 表面':'表面'
 return {style,illustrative,lighting:illustrative?'插画描边':'标准光照'}
}
function quickStyleText({style,lighting}){return style+' · '+lighting}
function paint(){
if(v.fullViewer&&window.viewerLayout)v.selectNative([...chosen])
window.bioSelection?.track()
window.geometryUI?.refresh()
v.setStyle({},modeStyle(colors[tint]))
decorate();v.render()
Array.from($('styles').children).forEach((b,i)=>{
 const {surface,cxSurface}=v.appearance||{}
 const active=cxSurface?b.id===(cxSurface==='esp'?'pv-cx-esp':'pv-cx-surface'):(surface?4:mode)===i
 b.classList.toggle('active',active)
 b.setAttribute('aria-pressed',String(active))
})
}
function rotate(on){const changed=spin!==on;spin=on;if(changed)window.recommendations?.record(on?'rotate':'stop');v.spin(on?'y':false,.6);document.querySelector('.float').lastChild.classList.toggle('active',on)}
function reset(){
 window.viewTools?.beforeReset()
 rotate(false);v.setView([0,0,0,0,0,0,0,1]);v.zoomTo()
 // Orient only the bundled example, leaving model coordinates untouched.
 if(idx===0&&window.viewerLayout){v.rotate(-35,'y');v.rotate(30,'x')}
 if(idx===1&&window.viewerLayout){
   // Face the two chains toward the camera in the built-in example.
   v.rotate(175,'x');v.rotate(-14,'y');v.rotate(-46,'z')
 }
 v.zoom(1.14);v.render();window.viewTools?.afterReset()
}
const formats={}
function load(i,advance=false){
if(typeof frameSlot!=='undefined'&&i!==frameSlot)stop()
if(!formats[i]&&!samples[i].match(/^(ATOM  |HETATM)/m))throw Error('未找到 PDB 原子记录。')
const m=window.bioData?.modelFor(i)||v.addModel(samples[i],formats[i]||'pdb'), a=m.selectedAtoms({})
if(!a.length||a.some(p=>![p.x,p.y,p.z].every(Number.isFinite))){v.removeModel(m);throw Error('坐标无效。')}
if(formats[i]==='xyz')a.forEach((p,k)=>{p.serial=k+1})
if(current&&idx!==i){projectID=crypto.randomUUID();window.links?.changed()}
const sameAtoms=advance&&idx===i&&a.length===atoms.length&&a.every((p,k)=>{
 const old=atoms[k]
 return p.serial===old.serial&&p.atom===old.atom&&p.resi===old.resi&&p.chain===old.chain&&p.resn===old.resn&&p.icode===old.icode
})
styleRevision++
if(current)v.removeModel(current);current=m
idx=i;model.selectedIndex=i;atoms=a;v.use(m,model.options[i].text,sameAtoms,model.options[i])
window.bioFlow?.syncSession?.()
if(!sameAtoms){
 let count=0
 ribbonAvailable=a.some(p=>p.atom==='CA'&&!p.hetflag&&++count===4)
 const ribbon=$('styles').children[0]
 ribbon.disabled=!ribbonAvailable
 ribbon.title=ribbonAvailable?'':ribbonHint
 mode=ribbonAvailable?0:1;tint=''
 window.deskActivity?.clear()
}
v.removeAllLabels();v.removeAllShapes();initPicking(sameAtoms);window.bioGeometry?.loaded();paint()
if(!sameAtoms)reset()
window.bioBlast?.refresh();window.bioDesktop?.loaded();window.analysisDesk?.loaded();window.bioChimeraX?.loaded()
$('name').textContent=['Crambin','双链甘氨酸示例'][i]||model.options[i].text
$('info').innerHTML=['<a href="https://www.rcsb.org/structure/1CRN" target="_blank" rel="noopener">PDB · 1CRN ↗</a>　植物蛋白','合成测试结构 · two_chains.pdb','本地 PDB 文件'][i]||('本地文件 · '+(formats[i]||'pdb').toUpperCase())
$('count').textContent=new Set(a.map(p=>p.chain)).size+' 条链　'+new Set(a.map(p=>p.chain+':'+p.resi+':'+p.icode)).size+' 个残基　'+a.length+' 个原子'
if(i!==frameSlot)window.recommendations?.record('load')
else if(window.sampleDesk?.active())window.sampleDesk.restore()
window.links?.refresh()
return sameAtoms
}
function measure(){
let [a,b]=['A','B'].map(ch=>atoms.find(p=>p.chain===ch&&p.atom==='CA'))
if(!a||!b)return '当前结构缺少 A 链或 B 链的 Cα。请切换到双链示例。'
let d=Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z).toFixed(2)+' Å'
window.deskActivity?.atom('measure',[a.index,b.index],{detail:d})
v.removeAllShapes();v.removeAllLabels();v.addLine({start:a,end:b,dashed:true,color:'yellow',linewidth:3});v.addLabel(d,{position:{x:(a.x+b.x)/2,y:(a.y+b.y)/2,z:(a.z+b.z)/2},backgroundColor:'#453879',fontSize:15});v.render();return 'A、B 两条链的首个 Cα 之间相距 '+d
}
// Only exact interface labels from a model plan or a button reach this executor.
function run(action,fromModel=false){
 const preset=quickStylePreset(action)
 if(preset){
   return applyStylePreset(preset,fromModel).then(state=>msg(quickStyleText(state)),error=>{
     msg(error.message||'未能应用所选样式。')
     return false
   })
 }
 if(action==='载入双链示例'||action==='载入1CRN'){load(action==='载入1CRN'?0:1);return msg('已'+action)}
 if(action==='重置'){load(idx);return msg('已重置')}
 if(action==='重置视角'){reset();return msg('已重置视角，保留选区和配色。')}
 if(action==='撤销上次染色')return historyColors.length?undoDye():msg('当前结构没有可撤销的染色。')
 if(action==='开始旋转'||action==='停止旋转'){rotate(action==='开始旋转');return msg('已'+action)}
 if(action==='放大'||action==='缩小'){v.zoom(action==='放大'?1.3:1/1.3);return msg('已调整缩放')}
 if(action==='测量首个 Cα 距离')return msg(measure())
 for(const key of Object.keys(colors)){
   if(action==='选区'+key+'色'){
     if(!chosen.size)return msg('选区为空，未更改配色。')
     const count=chosen.size
     dye([...chosen],colors[key]);return msg('已给 '+count+' 个原子染成'+key+'色。')
   }
 }
 const color=Object.keys(colors).find(k=>action===k+'色')
 if(!color&&action!=='默认配色')throw Error('模型返回了未知的界面动作。')
 tint=color||'';window.recommendations?.record(color?'paint':'colors')
 window.deskActivity?.color(indices(atoms).filter(i=>!dyes.has(i)),colors[color])
 paint();msg(color?'已换成'+color+'色':'已恢复默认配色')
}
labels.forEach(s=>{let b=document.createElement('button');b.textContent=s;b.onclick=()=>timeCommand(s,()=>run(s));$('styles').append(b)})
document.querySelectorAll('.float button').forEach((b,i)=>b.onclick=()=>[()=>v.zoom(1.25),()=>v.zoom(.8),reset,()=>rotate(!spin)][i]())
model.onchange=()=>{
 stop()
 if(window.sampleDesk?.owns(model.selectedIndex))return window.sampleDesk.loadDemo()
 load(model.selectedIndex)
}
$('clear').onclick=suggestions
$('go').onclick=()=>field.value.trim()?send(field.value):field.focus()
let draftComposing=false
field.oncompositionstart=()=>{draftComposing=true}
field.oncompositionend=field.onblur=()=>{draftComposing=false}
field.onkeydown=e=>{
 if(e.key!=='Enter'||e.shiftKey||e.isComposing||e.keyCode===229||draftComposing)return
 e.preventDefault()
 send(field.value)
}
$('open').onclick=()=>$('file').click()
function saveFile(blob,name){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(blob);a.download=name;a.hidden=true
 document.body.append(a);a.click();a.remove()
 setTimeout(()=>URL.revokeObjectURL(a.href),60000)
}
function previewImage(blob,web=false){
 if($('img').src)URL.revokeObjectURL($('img').src)
 $('previewTitle').textContent=web?'网页 · 当前视角':'PyMOL · 独立视角'
 $('download').download=web?'BioDesk.png':'PyMOL.png'
 $('download').href=$('img').src=URL.createObjectURL(blob)
 $('preview').showModal()
}
$('save').onclick=async()=>{
 const end=window.analysisDesk.begin('网页 · 导出 PNG')
 const fail=()=>{end('图片生成失败。',null,true);msg('无法生成当前画面，请检查 WebGL。')}
 try{
   v.render()
   await window.bioRenderer?.ready()
   const canvas=window.bioRenderer?.capture?.()||v.getCanvas(),size=canvas.width+' × '+canvas.height
   canvas.toBlob(blob=>{
     if(!blob?.size)return fail()
     end(size+' · '+Math.ceil(blob.size/1024)+' KB',()=>previewImage(blob,true))
     saveFile(blob,'BioDesk.png')
   },'image/png')
 }catch{fail()}
}
const provider=$('provider')
let nextCatalog=null
const profiles=new Map(), catalogs=new Map()
function showEndpoint(){
 const p=profiles.get('local')
 $('localPort').hidden=!!p?.configured
 $('localHint').textContent=p?.configured
   ? '已配置 · '+p.host+'　可在「接口设置」中修改'
   : '在「接口设置」中填写服务器地址，或直接连接本机端口。'
}
function cacheProfile(kind,data,ids){
 const prev=profiles.get(kind)
 if(prev&&prev.revision!==data.revision)catalogs.delete(kind)
 let host=''
 if(data.configured){
   const url=new URL(data.base)
   host=url.host
   if(kind==='local')$('port').value=url.port||(url.protocol==='https:'?'443':'80')
 }else if(kind==='local')$('port').value=saved('port')||'11434'
 profiles.set(kind,{host,configured:data.configured,revision:data.revision,model:data.model})
 if(data.configured&&data.model&&(!catalogs.has(kind)||ids)){
   const models=ids?.length?[...new Set([data.model,...ids])]:[data.model]
   catalogs.set(kind,{models,preferred:data.model})
 }
 showEndpoint()
}
if(location.protocol==='file:'){provider.value='rules';provider.disabled=true;$('ray').disabled=true}
provider.onchange=event=>{
 const p=provider.value
 const loaded=configureModels(nextCatalog)
 nextCatalog=null
 if(p==='local'&&event?.isTrusted&&!profiles.get('local')?.configured){
   $('cloudOpen').click()
 }
 $('engine').textContent=p==='rules'?'手动':''
 $('local').hidden=p!=='local'
 $('note').textContent=p==='cloud'?'云端发送输入的指令 · 请使用 HTTPS 接口':p==='local'?'本地模型 · 指令将发往配置的模型接口':provider.disabled?'请使用系统对应的启动脚本启用模型':'手动操作 · 发送指令前请选择模型'
 return loaded
}
async function post(path,body){
 const request=()=>rawPost(path,body)
 if(!window.analysisDesk)return request()
 return window.analysisDesk.tracked(path,body,request)
}
async function rawPost(path,body){
 const r=await fetch('/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
 if(!r.ok)throw Error();return r
}
async function render(){
 if(v.appearance?.surface||v.appearance?.illustrative)return msg('要保留当前分子表面和插画效果，请使用「导出当前视角 PNG」。')
 if(window.bioGeometry?.dirty)return msg('当前坐标是网页预览。请用「导出 PNG」保留画面，或导出坐标副本后重新载入，再交给桌面渲染。')
 if(formats[idx]&&formats[idx]!=='pdb')return msg('PyMOL 后台需要 PDB 格式。')
 if($('ray').disabled)return
 $('ray').disabled=true;$('ray').textContent='渲染中…'
 try{
 const img=await (await post('render',{pdb:samples[idx],mode,color:colors[tint]||'',paint:colorGroups().map(([hex,ids])=>({hex,serials:ids.map(i=>atoms[i].serial)}))})).blob()
 previewImage(img);return true
 }catch{msg('PyMOL 渲染失败，请检查本机环境和文件大小。')}
 finally{$('ray').disabled=false;$('ray').textContent='渲染 PNG'}
}
$('ray').onclick=render
async function send(q,timing){
 if(!q.trim()||$('go').disabled)return
 if(!timing)return timeCommand(q,t=>send(q,t))
 if(provider.value==='rules'||provider.disabled)return msg('当前为手动操作。发送自然语言指令前，请先连接本地模型或云端 API。')
 if(window.bioFlow?.enabled){
   return window.bioFlow.send(q,timing)
 }
 // Quick mode shares only the instruction. No workspace, selection or archive leaves the page.
 const model=selectedModel()
 if(!model)return msg('请先选择可用模型或手动输入模型 ID。')
 const source=provider.value,port=$('port').value,start=current,project=projectID
 field.value='';msg(q,'me');$('go').disabled=true
 msg('正在请求模型…');const pending=log.lastChild
 try{
   const data=await (await post('plan',{provider:source,port,model,query:q})).json()
   if(start!==current||project!==projectID||source!==provider.value||model!==selectedModel()||port!==$('port').value)
     return msg('结构或模型已切换，本次操作已取消。')
   if(data.model)$('modelStatus').textContent='本次响应 · '+data.model
   if(!data.actions?.length)return msg(data.error||'模型没有选择快捷动作。可在科研工作流中继续。')
   for(const a of data.actions){
     if(a==='PyMOL渲染')await render()
     else if(!await dispatch(a)&&await run(a,true)===false)break
   }
 }catch{msg('模型或工具调用失败，请检查服务、端口和模型名。')}
 finally{pending.remove();$('go').disabled=false}
}

// Picking and local representation overrides, indexed by the current model's atoms.
let chosen=new Set(),hiddenAtoms=new Set(),overrides=new Map(),ruling=false,first=null,lastHit=null,tip=null
const popup=$('popup'),hint=$('hint'),scope=$('scope'),seq=$('sequence')
const residueKey=a=>JSON.stringify([a.chain,a.resi,a.icode,a.resn])
const ident=a=>(a.chain||'–')+' / '+(a.resn||a.elem||'分子')+' '+(a.resi??'')+(a.icode||'').trim()+' / '+a.atom
const indices=list=>list.map(a=>a.index)
const selection=ids=>({index:[...ids]})
const make=(tag,parent,txt,fn)=>{const b=document.createElement(tag);b.textContent=txt;if(fn)b.onclick=fn;parent.append(b);return b}
function place(el,x,y){
 el.hidden=false;el.style.left=Math.max(5,Math.min(innerWidth-el.offsetWidth-6,x))+'px';el.style.top=Math.max(5,Math.min(innerHeight-el.offsetHeight-6,y))+'px'
}
function clearTips(){tip=null;hint.hidden=true;popup.hidden=true}
function clearPick(){
 if(chosen.size)window.deskActivity?.add('clear')
 chosen.clear();first=null;ruling=false;lastHit=null;clearTips();v.removeAllShapes();v.removeAllLabels();paint();window.recommendations?.record('deselect')
}
function focusOn(ids){
 rotate(false)
 if(!ids.length)return reset()
 v.zoomTo(selection(ids));v.render();window.recommendations?.record('focus')
 window.deskActivity?.atom('focus',ids)
}
function choose(ids,add=false,toggle=true,record=true){
 const all=ids.every(i=>chosen.has(i)),same=all&&chosen.size===ids.length
 if(!add)chosen.clear()
 for(const i of ids)if(toggle&&(add?all:same))chosen.delete(i);else chosen.add(i)
 paint();window.recommendations?.record(chosen.size?'select':'deselect')
 if(record&&window.deskActivity){
  if(chosen.size)window.deskActivity.atom('select',[...chosen])
  else window.deskActivity.add('clear')
 }
}
function localStyle(ids,style){
 for(const i of ids){
  if(style==='reset')overrides.delete(i)
  else{hiddenAtoms.delete(i);overrides.set(i,style)}
 }
 paint();window.recommendations?.record('style')
 window.deskActivity?.localStyle(ids,style)
}
function menu(ids,title,x,y,savedName){
 clearTips();popup.replaceChildren();make('strong',popup,title)
 const item=(s,fn)=>make('button',popup,s,()=>{popup.hidden=true;fn()})
 const hidden=ids.some(i=>hiddenAtoms.has(i))
 const visible=!hidden||ids.some(i=>!hiddenAtoms.has(i))
 if(visible)item('聚焦',()=>focusOn(ids))
 if(ids.length!==chosen.size||!ids.every(i=>chosen.has(i)))item('选中',()=>choose(ids,false,false))
 if(savedName)item('删除此选区名称',()=>window.bioSelection.perform('drop_selection',[savedName]))
 else item('保存选区…',()=>window.bioSelection.namePick(ids,x,y))
 for(const [label,style] of [['显示球棍','stick'],['显示球体','sphere'],['显示线框','line']]){
  if(hidden||ids.some(i=>overrides.get(i)!==style))item(label,()=>localStyle(ids,style))
 }
 if(visible)item('隐藏',()=>hide(ids))
 if(hidden)item('取消隐藏',()=>showAtoms(ids))
 if(!hiddenAtoms.has(ids[0]))item('标注',()=>annotate(ids))
 item('着色…',()=>palette(ids,x,y))
 if(ids.some(i=>overrides.has(i)))item('恢复默认显示',()=>localStyle(ids,'reset'))
 place(popup,x,y)
}
function palette(ids,x,y){
 popup.replaceChildren();make('strong',popup,'局部着色')
 for(const k of Object.keys(colors)){
  let b=make('button',popup,'●　'+k+'色',()=>{popup.hidden=true;dye(ids,colors[k])})
  b.style.color=colors[k]
 }
 place(popup,x,y)
}
function hide(ids){
 const changed=ids.filter(i=>!hiddenAtoms.has(i))
 if(!changed.length)return 0
 ids.forEach(i=>{hiddenAtoms.add(i);chosen.delete(i)});first=null;paint();window.recommendations?.record('hide')
 window.deskActivity?.atom('hide',changed)
 return changed.length
}
function showAtoms(ids){
 if(ids.length===atoms.length)return showAllAtoms()
 const changed=ids.filter(i=>hiddenAtoms.delete(i))
 if(!changed.length)return 0
 paint();window.recommendations?.record('show')
 window.deskActivity?.atom('show',changed)
 return changed.length
}
function showAllAtoms(){
 // BioDesk masks and native Mol* branch visibility are independent.
 const changed=[...hiddenAtoms]
 if(changed.length){
  hiddenAtoms.clear()
  paint()
  window.deskActivity?.atom('show',changed)
 }
 if(v.treeStatus?.().representations===0)v.restoreTree?.()
 else v.showTree?.()
 window.recommendations?.record('show')
 return changed.length
}
function annotate(ids){
 const a=atoms[ids[0]];if(!a)return
 v.addLabel(ident(a),{position:a,fontSize:13,backgroundColor:'#35314d',backgroundOpacity:.9});v.render()
 window.deskActivity?.atom('label',[a.index])
}
function row(label,ids,selected=false,savedName){
 if(window.viewerLayout)return window.viewerLayout.row(label,ids,selected,savedName)
 const el=make('div',$('rows'),'');el.className='obj'
 const b=make('button',el,label,e=>selected?focusOn(ids):choose(ids,e.shiftKey))
 b.title=label+' · 点击选择';if(selected)b.className='chosen'
 if(ids.every(i=>hiddenAtoms.has(i)))b.style.opacity='.4'
 const openMenu=e=>menu(ids,label,e.clientX,e.clientY,savedName)
 b.oncontextmenu=e=>{e.preventDefault();openMenu(e)}
 for(const [letter,desc,fn] of [['A','操作菜单',openMenu],['S','恢复显示',()=>localStyle(ids,'reset')],['H','隐藏',()=>hide(ids)],['L','标注首个原子',()=>annotate(ids)],['C','着色',e=>palette(ids,e.clientX,e.clientY)]]){
 const control=make('button',el,letter,fn);control.title=desc;control.setAttribute('aria-label',label+' '+desc)
 }
}
let chains,residues
function decorate(){
 for(const [color,ids] of colorGroups())v.setStyle(selection(ids),modeStyle(color))
 // Mol* renders selection separately so deselecting restores local colors.
 const groups=new Map()
 for(const [i,kind] of overrides){
   const color=dyes.get(i)||colors[tint]||'#84d4eb'
   const key=kind+color
   if(!groups.has(key))groups.set(key,{kind,color,ids:[]})
   groups.get(key).ids.push(i)
 }
 for(const {kind,color,ids} of groups.values()){
   const style=kind==='sphere'?{sphere:{color,local:true}}:kind==='line'?{line:{color,linewidth:2}}:{stick:{color,radius:.18},sphere:{color,scale:.24}}
   v.setStyle(selection(ids),style)
 }
 if(hiddenAtoms.size)v.setStyle(selection(hiddenAtoms),{})
 refreshSelection()
}
function refreshSelection(){
 $('paints').hidden=ruling||(!chosen.size&&!historyColors.length&&!dyes.size)
 $('selectedCount').textContent=chosen.size?'选中 '+chosen.size+' 个原子':'已染色 '+dyes.size+' 个原子'
 $('swatches').hidden=!chosen.size
 $('swatches').style.display=chosen.size?'flex':'none'
 $('undoColor').disabled=!historyColors.length
 $('dropColor').disabled=!dyes.size
 $('rows').replaceChildren()
 row(model.options[idx].text,indices(atoms))
 for(const [k,ids] of chains)row('　链 '+(k||'–'),ids)
 window.bioSelection?.renderRows()
 if(chosen.size)row('(sele) · '+chosen.size+' 原子',[...chosen],true)
 for(const b of seq.querySelectorAll('button'))b.classList.toggle('chosen',b.ids.some(i=>chosen.has(i)))
 $('ruler').classList.toggle('active',ruling)
 $('selection').textContent=ruling?(first?'再点一个原子':'点击第一个原子'):chosen.size?(ident(atoms[chosen.values().next().value])+(chosen.size>1?' 等 '+chosen.size+' 原子':'')):''
 hint.hidden=true
 window.viewerLayout?.refresh()
}
function distance(a,b,announce=true){
 const text=Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z).toFixed(2)+' Å'
 v.removeAllLabels();v.removeAllShapes()
 v.addCylinder({start:a,end:b,radius:.055,color:'#ffe35a',dashed:true})
 v.addLabel(text,{position:{x:(a.x+b.x)/2,y:(a.y+b.y)/2,z:(a.z+b.z)/2},fontSize:16,backgroundColor:'#453879'})
 window.deskActivity?.atom('measure',[a.index,b.index],{detail:text})
 if(announce)msg(ident(a)+' ↔ '+ident(b)+'　'+text);ruling=false;first=null;paint();window.recommendations?.record('measure');return text
}
function pick(a,viewer,e){
 rotate(false);clearTips()
 const ids=scope.value==='atom'?[a.index]:scope.value==='chain'?chains.get(a.chain):residues.get(residueKey(a))
 if(e.button===2||e.ctrlKey){
  if(!chosen.has(a.index))choose(ids,false,false)
  menu([...chosen],chosen.size>1?'已选 '+chosen.size+' 个原子':ident(a),e.clientX,e.clientY);return
 }
 if(ruling){
  if(!first){first=a;choose([a.index],false,false)}
  else if(first.index!==a.index){chosen.add(a.index);distance(first,a)}
  return
 }
 if(lastHit&&performance.now()-lastHit.time<370&&lastHit.index===a.index&&!e.shiftKey){
  focusOn(ids);lastHit=null;return
 }
 lastHit={time:performance.now(),index:a.index};choose(ids,e.shiftKey||e.metaKey)
}
function initPicking(sameAtoms=false){
 first=null;lastHit=null;ruling=false;clearTips()
 if(!sameAtoms){
  window.bioSelection?.reset()
  dyes.clear();historyColors.length=0
  chosen.clear();hiddenAtoms.clear();overrides.clear()
  chains=new Map();residues=new Map();seq.replaceChildren()
  for(const a of atoms){
   if(!chains.has(a.chain)){chains.set(a.chain,[]);make('span',seq,a.chain||'–')}
   chains.get(a.chain).push(a.index)
   const key=residueKey(a)
   if(!residues.has(key)){
    const ids=[];residues.set(key,ids)
    const b=make('button',seq,a.resn||a.elem||'MOL',e=>choose(ids,e.shiftKey||e.metaKey));b.ids=ids;b.title=ident(a)
    make('small',b,(a.resi??'')+(a.icode||'').trim())
    b.ondblclick=()=>{choose(ids,false,false);focusOn(ids)}
    b.oncontextmenu=e=>{e.preventDefault();menu(ids,b.title,e.clientX,e.clientY)}
   }
   residues.get(key).push(a.index)
  }
  seq.scrollLeft=0
  window.viewerLayout?.sequence()
 }
}
$('view').addEventListener('biodesk-native-pick',({detail})=>{
 if(!ruling||detail.button!==1||!atoms[detail.index])return
 pick(atoms[detail.index],v,{})
})
$('ruler').onclick=()=>{
 if(!ruling&&chosen.size===2){
  const [a,b]=[...chosen].map(i=>atoms[i])
  rotate(false)
  return distance(a,b)
 }
 const start=!ruling
 clearPick()
 ruling=start
 if(start)rotate(false)
 paint()
}
$('focus').onclick=()=>focusOn([...chosen])
$('selection').onclick=e=>{
 if(!chosen.size||ruling)return
 const rect=e.currentTarget?.getBoundingClientRect?.()
 menu([...chosen],'当前选区',e.detail?e.clientX:rect?.left??0,e.detail?e.clientY:rect?.bottom??0)
}
$('deselect').onclick=clearPick
scope.onchange=()=>{if(scope.value==='atom'&&mode===0)mode=1;clearPick()}
document.addEventListener('keydown',e=>{if(e.target.id==='pv-native')return
if((e.metaKey||e.ctrlKey)&&e.key==='z'&&e.target!==field&&e.target.tagName!=='INPUT'){e.preventDefault();undoDye()}
if(e.key==='Escape'&&!$('preview').open&&!document.querySelector('dialog[open]')){if(!$('blastReport').hidden)$('blastReport').hidden=true;else clearPick()}})
document.addEventListener('pointerdown',e=>{if(!popup.contains(e.target))clearTips()})
const spaces={
 PyMOL:['渲染 PNG','PDB · 选择、标注、测距。后台渲染使用整体样式与独立视角。'],
 ChimeraX:['打开 ChimeraX','PDB 或预览轨迹 · 原生 AI 面板、选区、测距、表面、离屏出图。'],
 VMD:['读取原子数','多帧 PDB 或 DCD / XTC（先载入匹配的 PDB）。轨迹预览最多 120 帧。'],
 'Open Babel':['导出 SDF','PDB / SDF / MOL2 / XYZ · 可预览结构，将当前 PDB 转成 SDF。'],
 GROMACS:['导出 GRO','XVG 曲线 / GRO 坐标 / 多帧 PDB · 将当前 PDB 导出为 GRO。'],
 OpenMM:['读取拓扑','StateDataReporter CSV / 多帧 PDB · 读取原子、键和残基数量。'],
 NAMD:['读取 PDB','日志 ETITLE / ENERGY 或多帧 PDB · 点击曲线查看数据点。'],
 CHARMM:['读取残基','日志 DYNA 或多帧 PDB · 查看能量随步数的变化。'],
 'BLAST+':['检查 pdbaa','从 PDB 链搜索本机 pdbaa，或上传标准 12 列 TSV。']
}
const software=$('software'),panel=$('workspace'),result=$('result')
for(const n of Object.keys(spaces))software.add(new Option(n,n))
let frameStarted=false,inventory={},timer=null,frames=[],frameNo=0,frameSlot,graph=null
function stop(){const active=!!timer;clearInterval(timer);timer=null;if(active){window.recommendations?.record('pause');window.deskActivity?.mainFrame('pause')}if($('play'))$('play').textContent='▶ 播放'}
function clearResult(){result.replaceChildren()}
async function check(){
 try{inventory=await (await post('tool',{tool:'status'})).json()}catch{inventory={}}
 const enabled=inventory.tools?.[software.value]
 $('native').textContent=enabled?'● 本机已接入':'文件视图'
 $('available').textContent=enabled?'可调用本机程序':'本机未检测到引擎'
 if(software.value==='BLAST+')$('available').textContent=(inventory.tools?.BLASTP?'BLASTP 已接入':'未找到 blastp')+(inventory.db?' · pdbaa 已安装':' · pdbaa 未就绪')
 if(software.value==='ChimeraX')$('available').textContent=inventory.chimeraxDesktop?(inventory.chimeraxMode==='desktop'?'原生窗口与 AI 可用':'离屏渲染可用'):'未检测到 ChimeraX'
 if(software.value==='VMD')$('available').textContent=inventory.vmdDesktop?'桌面可用':'未检测到桌面程序'
 window.bioBlast?.refresh();window.recommendations?.refresh()
}
function workspace(n){
 const changed=n!==software.value||$('workName').textContent!==n
 if(changed)clearResult()
 $('blastControls').hidden=n!=='BLAST+';$('desktop').hidden=n!=='VMD'||!!$('trackVmd')&&!$('timeline').hidden;software.value=n;$('workName').textContent=n
 $('execute').textContent=spaces[n][0];$('toolsHelp').textContent=spaces[n][1]
 window.mdStudio?.workspace(n)
 panel.hidden=false;check()
 if(changed)window.recommendations?.record('workspace')
}
software.onchange=()=>workspace(software.value)
$('collapse').onclick=()=>panel.hidden=true
$('launch').onclick=()=>window.mdStudio?window.mdStudio.show('Apps'):workspace(software.value)
$('refresh').onclick=check
$('import').onclick=()=>$('file').click()
$('execute').onclick=()=>execute(software.value)
$('desktop').onclick=()=>execute('VMD',true)
async function execute(n,desktop=false,workflow=false){
 if(window.bioGeometry?.dirty){
   const notice='网页坐标预览还未另存。请导出并载入副本，或恢复原始坐标后再调用本机工具。'
   if(workflow)throw Error(notice)
   return msg(notice)
 }
 if(n==='ChimeraX')return window.bioChimeraX.open(workflow)
 if(desktop&&n==='VMD')return window.analysisDesk.openVMD(workflow)
 workspace(n)
 if(n==='PyMOL'){panel.hidden=true;return render()}
 if(formats[idx]&&formats[idx]!=='pdb'&&!['NAMD','CHARMM','BLAST+'].includes(n))return msg('请先选择 PDB 结构。')
 const owner=software.value,inputPdb=samples[idx]
 $('execute').disabled=true
 try{
 const r=await (await post('tool',{tool:n,project:projectID,pdb:n==='BLAST+'||!['pdb',undefined].includes(formats[idx])?'':samples[idx]})).json()
 if(owner!==software.value)return
 if(r.error){if(workflow)throw Error(r.error);return msg(r.error)}
 const old=$('receipt');if(old)old.remove()
 const box=make('div',result,'');box.id='receipt';make('pre',box,r.text)
 if(!workflow)msg(n+' · '+r.text.slice(0,130))
 if(r.sdf||r.gro)make('button',box,'对比转换前后',()=>window.analysisDesk.compare(r,inputPdb))
 for(const ext of ['sdf','gro'])if(r[ext]){
 const a=make('a',box,'下载 '+ext.toUpperCase());a.download='BioDesk.'+ext;a.href=URL.createObjectURL(new Blob([r[ext]],{type:'text/plain'}))
 }
 return r.text
 }catch(error){if(workflow)throw error;msg(n+' 调用失败，请检查引擎和当前文件。')}
 finally{$('execute').disabled=false}
}
function frame(i,remote=false){
 if(!frames.length)return msg('请先在工作区打开多帧 PDB。')
 const camera=v.getView(),previous=mode,shade=tint
 const selection=new Set([...chosen].map(i=>atoms[i].serial))
 const paintById=new Map([...dyes].map(([i,c])=>[atoms[i].serial,c]))
 frameNo=(i+frames.length)%frames.length
 samples[frameSlot]=frames[frameNo]
 const sameAtoms=load(frameSlot,frameStarted)
 if(frameStarted&&!sameAtoms){
   for(const atom of atoms){
     if(selection.has(atom.serial))chosen.add(atom.index)
     if(paintById.has(atom.serial))dyes.set(atom.index,paintById.get(atom.serial))
   }
   mode=previous;tint=shade;paint();v.setView(camera)
 }
 if(!remote&&!timer&&frameStarted){window.recommendations?.record('frame');window.deskActivity?.mainFrame('frame')}
 $('seek').value=frameNo;$('timecode').textContent=(frameNo+1)+' / '+frames.length
 window.analysisDesk?.markFrame?.(frameNo)
}
function play(){
 if(!frames.length)return msg('请先打开多帧 PDB 或轨迹。')
 stop();$('play').textContent='Ⅱ 暂停';timer=setInterval(()=>frame(frameNo+1),300);window.recommendations?.record('play')
 window.deskActivity?.mainFrame('play')
}
function trajectory(list,name,reuseSlot,format='pdb'){
 if(!list.length||list.length>120||list.reduce((n,f)=>n+(f.match(/^(ATOM  |HETATM)/gm)||[]).length,0)>100000)throw Error('轨迹预览最多 120 帧或 10 万个原子坐标。')
 stop();window.analysisDesk?.disconnect()
 $('timeline').replaceChildren();$('timeline').hidden=false
 frameStarted=false;frames=list
 if(reuseSlot!==undefined){frameSlot=reuseSlot;samples[frameSlot]=list[0]}
 else{frameSlot=samples.push(list[0])-1;model.add(new Option(name))}
 if(format==='xyz')formats[frameSlot]='xyz'
 else delete formats[frameSlot]
 const row=make('div',$('timeline'),'');row.className='row'
 make('button',row,'▶ 播放',()=>window.analysisDesk.toggle()).id='play'
 const bar=make('input',row,'');bar.id='seek';bar.type='range';bar.min=0;bar.max=list.length-1;bar.setAttribute('aria-label','轨迹帧');bar.oninput=()=>{stop();frame(+bar.value)}
 make('small',row,'').id='timecode'
 make('button',row,'连接 VMD',()=>execute('VMD',true)).id='trackVmd'
 $('desktop').hidden=true
 if(window.mdStudio)make('button',row,'轨迹回放',()=>window.mdStudio.fromViewer()).className='border'
 frame(0);frameStarted=true;window.analysisDesk?.mapping();window.recommendations?.record('trajectory')
 window.deskActivity?.mainFrame('load')
}
function readCurve(txt,n,name){
 // Use the attachment reader before changing the plot. A rejected segment must
 // never be plotted by the permissive generic text reader.
 const xvg=/\.xvg$/i.test(name)
 const namd=n==='NAMD'||/^\s*ETITLE:/m.test(txt)
 if(xvg||namd||(n==='GROMACS'&&!/\.csv$/i.test(name))){
   const backend=namd&&!xvg?'namd':'gromacs'
   return window.bioTables.parseTable(name,txt,backend)
 }
 let headers=[],rows=[],legend=[]
 const split=l=>l.trim().split(/[\s,]+/).map(Number)
 for(let l of txt.split(/\r?\n/)){
 l=l.trim()
 if(!l)continue
 if(n==='CHARMM'){if(/^DYNA\s+\w+>/.test(l)&&l.includes('Step'))headers=l.split('>')[1].trim().split(/\s+/);if(!/^DYNA>/.test(l))continue;l=l.slice(5)}
 if(/^@\s+s\d+\s+legend/.test(l)){legend.push(l.split('"')[1]);continue}
 if(l.includes(',')&&/^[#"]|^[A-Za-z]/.test(l)){headers=l.replace(/[#"]/g,'').split(',');continue}
 if(/^[#@&]/.test(l))continue
 const vals=split(l);if(vals.length>1&&vals.every(Number.isFinite))rows.push(vals)
 }
 if(!rows.length)throw Error('未找到有效曲线数据。')
 const size=rows[0].length;rows=rows.filter(r=>r.length===size)
 return {header:headers,rows,legend}
}
function chart(txt,n,name='数据曲线',save=true){
 const {header:headers,rows,legend=[],units,warning}=readCurve(txt,n,name)
 const size=rows[0].length
 if(graph)window.bioCharts?.dispose(graph)
 $('curveBox').hidden=false;$('curveBox').replaceChildren()
 if(warning)make('small',$('curveBox'),warning).className='problem'
 const row=make('div',$('curveBox'),'');row.className='row'
 const pick=make('select',row,'');for(let i=1;i<size;i++)pick.add(new Option(headers[i]||legend[i-1]||'列 '+(i+1),i))
 const readout=make('small',row,''),cv=make('div',$('curveBox'),'')
 function draw(at=rows.length-1){
   const j=+pick.value,unit=units?.[j]
   readout.textContent=(headers[0]||'X')+' '+rows[at][0]+' · '+rows[at][j]+(unit?' '+unit:'')+'　共 '+rows.length+' 点'
   window.bioCharts?.plot(cv,{rows,x:r=>r[0],y:j,index:at,unit,xUnit:units?.[0],
     label:pick.selectedOptions[0].text,onPick:k=>window.analysisDesk.point(k).catch(e=>msg(e.message))})
 }
 graph=cv;pick.setAttribute('aria-label','曲线指标')
 pick.onchange=()=>{draw($('rowMatch')?.checked&&rows.length===frames.length?frameNo:undefined);window.analysisDesk.clearPoint()};draw()
 window.analysisDesk.curve({txt,n,name,rows,pick,headers,legend,draw,row,xLabel:units&&headers[0],axisUnit:units?.[0]},save)

}
function hits(txt){
 const rows=txt.split(/\r?\n/).filter(l=>l&&!l.startsWith('#')).map(l=>l.split('\t')).filter(r=>r.length>=12&&r.slice(2,12).every(s=>Number.isFinite(+s)))
 if(!rows.length)throw Error('需要标准 BLAST outfmt 6 文件。')
 const max=rows.reduce((m,r)=>Math.max(m,+r[6],+r[7]),1)
 const detail=make('pre',result,rows.length+' 条命中 · 点击行查看详情（最多显示 500 行）')
 const table=make('table',result,''),head=make('tr',table,'')
 for(const h of ['查询','命中','一致率','查询区间','E 值','得分'])make('th',head,h)
 for(const r of rows.slice(0,500)){
 const tr=make('tr',table,'')
 for(const i of [0,1,2,6,10,11]){
 const td=make('td',tr,i===6?'':r[i]+(i===2?'%':''))
 if(i===6){td.style.minWidth='108px';const b=make('div',td,'');b.style.cssText='height:7px;background:#86decf;margin-left:'+((Math.min(+r[6],+r[7])-1)/max*100)+'%;width:'+((Math.abs(r[7]-r[6])+1)/max*100)+'%'}
 }
 tr.onclick=()=>detail.textContent=r[0]+' '+r[6]+'–'+r[7]+' → '+r[1]+' '+r[8]+'–'+r[9]+' · 比对长度 '+r[3]
 }
}
async function readFile(f){
 if(window.bioData?.handlesOne(f))return window.bioData.importFiles([f])
 if(/\.(xtc|dcd)$/i.test(f.name)){
 if(f.size>20000000)throw Error('轨迹预览支持 20 MB 以内文件。')
 if(formats[idx]&&formats[idx]!=='pdb')throw Error('请先加载配套的 PDB。')
 const kind=f.name.split('.').pop().toLowerCase()
 const bytes=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=reject;r.readAsDataURL(f)})
 const res=await (await post('tool',{tool:'VMD',pdb:samples[idx],kind,bytes})).json()
 if(!res.frames?.length)throw Error('VMD 无法读取轨迹，请检查 PDB 和轨迹是否匹配。')
 clearResult();trajectory(res.frames,f.name);msg('VMD 已读取前 '+res.frames.length+' 帧。');return
 }
 if(f.size>3000000)throw Error('当前支持 3 MB 以内的文本文件。')
 const txt=await f.text(),ext=f.name.split('.').pop().toLowerCase(),n=software.value
 clearResult()
 if(['pdb','ent','sdf','mol2','xyz','gro'].includes(ext)){
 if(ext==='xyz'||(['pdb','ent'].includes(ext)&&/^(?:MODEL\b|ENDMDL\b)/m.test(txt))){
   const parsed=window.bioMath.parse(f.name,txt)
   if(parsed.frames.length>1){
     workspace('VMD')
     return trajectory(parsed.blocks,f.name,undefined,parsed.format)
   }
 }
 const i=samples.push(txt)-1;model.add(new Option(f.name));formats[i]=ext==='ent'?'pdb':ext
 try{load(i);panel.hidden=true}catch(e){samples.pop();model.remove(i);throw Error('无法识别结构。')}
 }else if(n==='BLAST+')hits(txt)
 else chart(txt,n,f.name)
 if(window.bioFlow && !['pdb','ent','mol2','gro','xyz'].includes(ext))window.bioFlow.include(f.name,txt,n)
}
$('source').onchange=async e=>{const f=e.target.files[0];e.target.value='';if(f)try{await readFile(f)}catch(e){msg(e.message)}}
async function dispatch(q){
 const n=Object.keys(spaces).find(x=>q==='打开'+x||q==='调用'+x)
 if(q==='打开ChimeraX')await window.bioChimeraX.open()
 else if(q==='打开VMD桌面'||q==='打开VMD')await execute('VMD',true)
 else if(q==='打开PyMOL')await window.bioDesktop.open()
 else if(q==='查看数据库')await execute('BLAST+')
 else if(n&&q==='调用'+n)await execute(n)
 else if(n&&q==='打开'+n)workspace(n)
 else if(q==='播放轨迹')play()
 else if(q==='暂停轨迹')window.analysisDesk.playing(false)
 else if(q==='下一帧'||q==='上一帧')frame(frameNo+(q==='下一帧'?1:-1))
 else if(q==='显示曲线'){panel.hidden=false;if(!graph)msg('请先打开曲线文件。')}
 else if(q==='隐藏曲线')panel.hidden=true
 else if(q==='显示全部')showAllAtoms()
 else if(q==='清除选择')clearPick()
 else if(['聚焦选区','隐藏选区','选区球棍','选区着色'].includes(q)){
 if(!chosen.size)msg('请先点击结构选择原子或残基。')
 else if(q==='聚焦选区')focusOn([...chosen])
 else if(q==='隐藏选区')hide([...chosen])
 else if(q==='选区球棍'){localStyle([...chosen],'stick');clearPick()}
 else palette([...chosen],innerWidth/2,180)
 }else return false
 return true
}
const dyes=new Map(),historyColors=[]
function colorGroups(){
 const groups=new Map()
 for(const [i,color] of dyes){
 if(!groups.has(color))groups.set(color,[])
 groups.get(color).push(i)
 }
 return [...groups]
}
function dye(ids,hex,keepSelection=false){
 if(!ids.length)return
 if(hex&&!new Set(dyes.values()).has(hex)&&new Set(dyes.values()).size>=256)return msg('单个结构最多使用 256 种局部颜色。')
 window.bioSelection?.track()
 historyColors.push(ids.map(i=>[i,dyes.get(i)]))
 if(historyColors.length>30)historyColors.shift()
 for(const i of ids){if(hex)dyes.set(i,hex);else dyes.delete(i)}
 window.deskActivity?.color(ids,hex)
 if(!keepSelection)chosen.clear()
 lastHit=null;paint();window.recommendations?.record('paint')
}
function undoDye(){
 const changes=historyColors.pop()
 if(!changes)return
 for(const [i,old] of changes)if(old)dyes.set(i,old);else dyes.delete(i)
 window.deskActivity?.atom('undo',changes.map(([i])=>i))
 chosen.clear();paint();window.recommendations?.record('undo')
}
// BioDesk selection API. Atom indices stay in this tab and are valid only
// while the model and atom ordering are unchanged. The agent gets summaries.
window.bioSelection=(()=>{
 const named=new Map()
 let revision=0,current=[],previous=[]
 function reset(){
   current=[];previous=[];named.clear();revision++
 }
 function track(){
   const next=[...chosen]
   if(next.length===current.length&&next.every((n,i)=>n===current[i]))return
   if(current.length)previous=current
   current=next;revision++
 }
 function numbered(key){
   return key.startsWith('#')&&key.length>1&&[...key.slice(1)].every(c=>c>='0'&&c<='9')
 }
 function ids(key){
   track()
   if(typeof key!=='string'||!key)throw Error('请指定选区、链名或全部原子。')
   // Geometry resolves serial numbers against this structure, including filtered PDB atoms.
   if(key.startsWith('serial:')&&window.bioGeometry){
     const serials=key.slice(7)
     if(!serials.split(',').every(numbered))throw Error('请按 serial:#2,#10 的格式指定原子序号。')
     return indices(window.bioGeometry.endpoints(serials))
   }
   if(numbered(key)&&window.deskActivity)return window.deskActivity.resolve(key)
   if(key==='all')return indices(atoms)
   if(key==='selected'){
     if(!current.length)throw Error('请先点选原子、残基或链。')
     return current.slice()
   }
   if(key==='previous'){
     if(!previous.length)throw Error('当前结构没有可用的上一个选区。')
     return previous.slice()
   }
   if(key.startsWith('@')){
     const pick=named.get(key.slice(1))
     if(!pick)throw Error('找不到已保存选区 '+key+'。')
     return pick.slice()
   }
   if(!chains.has(key))throw Error('指定链不存在。当前链为 '+[...chains.keys()].join('、'))
   return chains.get(key).slice()
 }
 function context(){
   track()
   const brief=list=>({count:list.length,sample:list.slice(0,4).map(i=>ident(atoms[i]).slice(0,80))})
   return {revision,current:brief(current),previous:brief(previous),
     saved:Array.from(named,([name,list])=>({name,count:list.length})),undo_color:!!historyColors.length}
 }
 function nextName(){
   if(named.size>=16)return ''
   let n=1
   while(named.has('site'+n))n++
   return 'site'+n
 }
 const words=typeof Intl.Segmenter==='function'?new Intl.Segmenter('und',{granularity:'word'}):null
 function nameChar(c){
   if(c==='_'||c==='-'||[...c.normalize('NFKC')].every(n=>n>='0'&&n<='9'))return true
   // Older embedded webviews lack the Unicode word segmenter.
   return words?words.segment(c).containing(0).isWordLike:c.toLowerCase()!==c.toUpperCase()||c>='一'&&c<='鿿'
 }
 function validName(name){
   if(typeof name!=='string'||!name)return false
   const chars=[...name]
   return chars.length<=32&&chars.every(nameChar)
 }
 function savePick(name,list){
   if(!validName(name))throw Error('名称限 1 至 32 个字母、汉字、数字、下划线或短横线。')
   if(named.has(name))throw Error('选区名称已存在，请使用其他名称。')
   if(named.size>=16)throw Error('当前结构已保存 16 个选区，请先删除不用的名称。')
   if(!list.length)throw Error('不能保存空选区。')
   named.set(name,list.slice());revision++;paint();window.recommendations?.record('saveSelection')
   window.deskActivity?.atom('save',list,{detail:'@'+name})
 }
 function namePick(list,x,y){
   clearTips();popup.replaceChildren()
   make('strong',popup,'保存选区 · '+list.length+' 个原子')
   const input=make('input',popup,''),error=make('small',popup,'')
   input.placeholder='输入选区名称';input.setAttribute('aria-label','选区名称');input.style.width='100%'
   const submit=()=>{
     try{savePick(input.value.trim(),list);popup.hidden=true}
     catch(e){error.textContent=e.message}
   }
   make('button',popup,'保存',submit)
   input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();submit()}}
   place(popup,x,y);input.focus()
 }
 function renderRows(){
   for(const [name,list] of named)row('@'+name+' · '+list.length+' 原子',list,false,name)
 }
 const styles={sticks:'stick',spheres:'sphere',lines:'line',reset:'reset'}
 function perform(tool,args){
   const [key,value]=args
   const ok=(result,text)=>({ok:true,result,text})
   if(tool==='undo_color'){
     const changes=historyColors.at(-1)
     if(!changes)throw Error('当前结构没有可撤销的染色。')
     undoDye()
     return ok({count:changes.length},'已撤销上次染色，恢复了 '+changes.length+' 个原子的配色。')
   }
   if(tool==='drop_selection'){
     if(!named.delete(key))throw Error('找不到已保存选区 @'+key+'。')
     window.deskActivity?.add('remove',{detail:'@'+key})
     revision++;paint();window.recommendations?.refresh()
     return ok({name:key},'已删除选区名称 @'+key+'，未删除原子。')
   }
   if(!['count_atoms','show_as','hide','show','label','save_selection','restore_selection'].includes(tool))return
   const list=tool==='count_atoms'&&key==='selected'&&!chosen.size?[]:ids(key)
   const result={scope:key,count:list.length}
   if(tool==='count_atoms')return ok(result,'共 '+list.length+' 个原子。')
   if(tool==='save_selection'){
     savePick(value,list)
     return ok({...result,name:value},'已保存 @'+value+'，共 '+list.length+' 个原子。')
   }
   if(tool==='restore_selection'){
     ruling=false;first=null;lastHit=null
     choose(list,false,false)
     return ok(result,'已选中 '+list.length+' 个原子。')
   }
   if(tool==='show_as'){
     if(!Object.hasOwn(styles,value))throw Error('局部样式仅支持 sticks、spheres、lines 或 reset。')
     localStyle(list,styles[value])
     const display={sticks:'球棍',spheres:'球体',lines:'线框',reset:'默认样式'}
     return ok({...result,style:value},list.length+' 个原子已切换到'+display[value]+'。')
   }
   if(tool==='label'){
     if(hiddenAtoms.has(list[0]))throw Error('首个原子已隐藏，请先取消隐藏。')
     const label=ident(atoms[list[0]])
     annotate(list)
     return ok({scope:key,count:1,label},'已标注首个原子 '+label+'。')
   }
   const hiding=tool==='hide'
   const changed=hiding?hide(list):showAtoms(list)
   return ok({...result,changed},(hiding?'已隐藏':'已取消隐藏')+' '+changed+' 个原子。')
 }
 function restore(s, valid){
   named.clear()
   for(const [name, group] of s.named.slice(0,16)){
     const ids=group.filter(valid)
     if(ids.length && validName(name))named.set(name,ids)
   }
   current=[...chosen];previous=s.previous.filter(valid);revision++
 }
 return {track,reset,ids,context,perform,namePick,renderRows,nextName,
   saveView:()=>({named:[...named],previous}),restore}
})()
$('undoColor').onclick=undoDye
$('dropColor').onclick=()=>dye(chosen.size?[...chosen]:[...dyes.keys()],null)
for(const [name,hex] of Object.entries(colors)){
 const b=make('button',$('swatches'),'',()=>dye([...chosen],hex))
 b.style.background=hex;b.title='染成'+name+'色';b.setAttribute('aria-label',b.title)
}
const custom=make('input',$('swatches'),'')
custom.type='color';custom.title='自定义颜色';custom.value='#bc89ff'
custom.onchange=()=>dye([...chosen],custom.value)
const list=$('modelList'),statusText=$('modelStatus'),modelInput=$('llm')
let autoID='',generation=0
function saved(k){try{return localStorage.getItem('biodesk.'+k)||''}catch{return ''}}
function save(k,v){try{localStorage.setItem('biodesk.'+k,v)}catch{}}
function slot(){
 const kind=provider.value
 return kind==='local'&&!profiles.get(kind)?.configured?'local.'+$('port').value:kind
}
function selectedModel(){return list.value===':auto'?autoID:list.value===':manual'?modelInput.value.trim():list.value}
function remember(){
 save(slot(),list.value);save(slot()+'.id',modelInput.value)
 modelInput.hidden=list.value!==':manual'
 statusText.textContent=list.value===':auto'?'按版本号选择 Astra · 不代表性能排名':'当前模型 · '+(selectedModel()||'请输入 ID')
 window.recommendations?.changedModel()
}
list.onchange=remember;modelInput.onchange=remember
function useProfile(kind,data,ids){
 cacheProfile(kind,data,ids)
 provider.value=kind
 save(slot(),data.model)
 save(slot()+'.id','')
 nextCatalog=catalogs.get(kind)
 provider.dispatchEvent(new Event('change',{bubbles:true}))
 statusText.textContent='已启用 · '+data.model
}
function chatModel(id){
 return !['image','embedding','audio','whisper','tts','moderation','rerank','dall-e','video'].some(s=>id.toLowerCase().includes(s))
}
function astra(ids){
 const version=id=>{
   const [base,a,b,...extra]=id.toLowerCase().split('-')
   if(base!=='gpt'||extra.length||!b||a!=='astra'&&b!=='astra')return ''
   const number=a==='astra'?b:a
   return number.split('.').every(s=>s&&[...s].every(c=>c>='0'&&c<='9'))?number:''
 }
 const candidates=ids.filter(version)
 return candidates.sort((a,b)=>version(b).localeCompare(version(a),'en',{numeric:true})||Number(b==='gpt-astra-6.3')-Number(a==='gpt-astra-6.3'))[0]||''
}
async function configureModels(preset,refresh=false){
 const token=++generation
 save('provider',provider.value)
 $('models').hidden=provider.value==='rules'
 if($('models').hidden){window.recommendations?.changedModel();return}
 const kind=provider.value
 const key=slot()
 const bucket=profiles.get(kind)?.configured?kind:key
 if(!refresh){
   modelInput.value=saved(key+'.id')
   modelInput.hidden=true;autoID=''
 }
 let data=preset||(!refresh&&catalogs.get(bucket))
 if(!data){
   // Keep the selected ID usable during a manual refresh.
   if(!refresh||!selectedModel()){
     list.replaceChildren(new Option('获取模型中…',''));list.disabled=true
   }
   statusText.textContent='正在读取接口列表…'
   window.recommendations?.changedModel()
   try{data=await (await post('models',{provider:kind,port:$('port').value})).json()}catch{data={error:'接口未连接，可手动输入 ID'}}
   if(token!==generation)return
   if(data.models?.length)catalogs.set(bucket,data)
 }
 if(token!==generation)return
 const prior=preset?.preferred || saved(key) || data.preferred || profiles.get(kind)?.model || ''
 const ids=(data.models||[]).filter(x=>provider.value==='cloud'||chatModel(x)).sort((a,b)=>b.localeCompare(a,'en',{numeric:true}))
 autoID=provider.value==='cloud'?astra(ids):''
 list.replaceChildren()
 if(autoID)list.add(new Option('自动 · '+autoID,':auto'))
 for(const id of ids)list.add(new Option(id,id))
 list.add(new Option('手动输入模型 ID',':manual'))
 if(prior&&[...list.options].some(o=>o.value===prior))list.value=prior
 else if(prior&&prior!==':auto'){list.value=':manual';modelInput.value=prior}
 else if(!autoID&&provider.value==='cloud'&&ids.length)list.value=ids.find(x=>chatModel(x))||':manual'
 list.disabled=false;modelInput.hidden=list.value!==':manual'
 statusText.textContent=data.error||(!modelInput.hidden?'手动指定模型 · 不自动切换':list.value===':auto'?'自动选择 Astra 最高版本 · '+ids.length+' 个候选':ids.length+' 个候选 · 手动选择优先')
 window.recommendations?.changedModel()
}
$('sync').onclick=()=>configureModels(null,true)
$('port').onchange=()=>{save('port',$('port').value);configureModels()}
$('port').value=saved('port')||'11434'
if(!provider.disabled&&!saved('provider'))provider.value='rules'
if(!provider.disabled&&['rules','cloud','local'].includes(saved('provider')))provider.value=saved('provider')
if(!/Mac|iPhone|iPad/.test(navigator.platform))$('help').textContent='Ctrl K　指令示例'
// Let the authenticated workspace restore its profiles before a catalog refresh.
if(location.hash?.startsWith('#workspace=')&&provider.value!=='rules'&&!provider.disabled){
 const previous=saved(slot())
 const id=previous===':manual'?saved(slot()+'.id'):previous
 nextCatalog={models:id&&!id.startsWith(':')?[id]:[],preferred:id}
}
provider.onchange()
check()
// Start with the bundled 1CRN (Crambin). Project synchronization can then
// restore an existing workspace without a network download or a forced reset.
const defaultDemoIndex=0
load(defaultDemoIndex)
