// Web shell. Reparent live controls so the editor, web app and desktop bridge
// keep the same selection, history, file routing and workflow implementations.
;(() => {
  'use strict'
  const root = document.body
  const main = document.querySelector('main')
  const center = main.querySelector('section')
  const right = main.querySelector('aside')
  const header = document.querySelector('header')
  const view = $('view')
  const toolbar = center.querySelector('.float')
  const composer = right.querySelector('.composer')
  const modeRow = $('flowMode').closest('.row')
  const footer = center.querySelector('footer')
  const meta = center.querySelector('.label')
  const paths = {
    save:'M3 2h11l4 4v12H2V2h1M6 2v6h7V2M6 18v-6h8v6',
    tree:'M5 5v11h5M5 9h5M2 2h6v4H2zM10 7h8v4h-8zM10 14h8v4h-8z',
    file:'M2 6V4h6l2 2h8v10H2zM2 9h16',
    apps:'M3 3h5v5H3zM12 3h5v5h-5zM3 12h5v5H3zM12 12h5v5h-5z',
    help:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0M7 8a3 3 0 1 1 4 2.7q-1 .4-1 1.3M10 15v.1',
    settings:'M2 5h3m4 0h9M2 14h9m4 0h3M5 3h4v4H5zM11 12h4v4h-4z',
    undo:'M3 4v5h5M3 9a7 7 0 1 1 1 5M10 6v5l3 1',
    trash:'M3 5h14M7 5V2h6v3M5 5v12h10V5M8 8v6m4-6v6',
    close:'M5 5l10 10M15 5L5 15', chevron:'M8 5l5 5-5 5',
    eye:'M1 10Q10-2 19 10Q10 22 1 10M13 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    off:'M2 2l16 16M4 6Q2 7 1 10Q6 17 13 15M7 5Q14 3 19 10l-2 3M8 8a3 3 0 0 0 4 4',
    menu:'M4 10h.5M10 10h.5M16 10h.5',
    tools:'M6 2l2.5 3-3 3L2 5a5 5 0 0 0 6 6l6.5 6.5 3-3L11 8a5 5 0 0 0-5-6',
    molecule:'M6 4.5h8M4 7l-2 4M16 7l2 4M5 14l3 2m4 0 3-2M6 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0M18 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0M5 13a2 2 0 1 1-4 0 2 2 0 1 1 4 0M19 13a2 2 0 1 1-4 0 2 2 0 1 1 4 0M12 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    ruler:'M2 13L13 2l5 5L7 18zM6 9l2 2m1-5 2 2m1-5 2 2',
    style:'M2 16l11-11 3 3L5 19zM10 8l3 3M6 1v5M3.5 3.5h5M16 12v5m-2.5-2.5h5',
    box:'M2 6l8-4 8 4v8l-8 4-8-4zM2 6l8 4 8-4M10 10v8',
    download:'M10 2v10m-4-4 4 4 4-4M3 13v4h14v-4',
    expand:'M3 8V3h5m4 0h5v5M3 12v5h5m4 0h5v-5',
    shrink:'M8 3v5H3m14 0h-5V3M8 17v-5H3m14 0h-5v5',
    play:'M5 3l11 7-11 7z', pause:'M6 4v12M14 4v12',
    center:'M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0M10 1v5m0 8v5M1 10h5m8 0h5',
    capture:'M2 6h4l1-2h6l1 2h4v10H2zM13 11a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    send:'M3 10h14m-6-6 6 6-6 6', plus:'M3 10h14M10 3v14', minus:'M3 10h14',
    chat:'M2 3h16v11H8l-5 4v-4H2zM6 7h8M6 10h5',
    clip:'M15 10l-6 6a4.3 4.3 0 0 1-6-6l8-8a3.2 3.2 0 0 1 4.5 4.5L8 14a1.8 1.8 0 0 1-2.5-2.5L12 5',
    arrow:'M4 12l6-6 6 6'
  }
  const el = (tag, parent, cls, text='') => {
    const node = make(tag, parent, text)
    node.className = cls
    return node
  }
  function icon(key) {
    const ns='http://www.w3.org/2000/svg'
    const svg=document.createElementNS(ns,'svg'), path=document.createElementNS(ns,'path')
    svg.setAttribute('viewBox','0 0 20 20')
    svg.setAttribute('aria-hidden','true')
    svg.setAttribute('class','pv-icon pv-glyph-'+key)
    path.setAttribute('d',paths[key])
    svg.append(path)
    return svg
  }
  function symbol(node, key, title) {
    node.replaceChildren(icon(key))
    node.title=title
    node.setAttribute('aria-label',title)
    return node
  }
  function button(parent, id, key, title, onClick) {
    const b=symbol(make('button',parent,'',onClick),key,title)
    if(id)b.id=id
    return b
  }
  function group(parent, key, title, expanded=true) {
    const box=el('details',parent,'pv-group')
    const h=el('summary',box,'',title)
    h.prepend(icon(key));h.append(icon('chevron'))
    box.open=expanded
    return el('div',box,'pv-body')
  }

  center.classList.add('pv-center')
  right.classList.add('pv-tools')
  const left=el('div',main,'pv-left')
  const toolsMenu=el('div',center,'pv-commands')
  const panels=new Map()
  function pane(id,key,title){
    const panel=el('div',left,'pv-pane')
    panel.id='pv-panel-'+id
    const head=el('div',panel,'pv-head')
    head.append(icon(key),title)
    button(head,'','close','收起侧栏',()=>switchPane(''))
    panels.set(id,panel)
    return panel
  }
  function switchPane(id){
    left.hidden=!panels.has(id)
    left.dataset.pane=id
    for(const [name,panel] of panels)panel.hidden=id!==name
    right.hidden=id!=='tools'
    for(const b of center.querySelectorAll('button[data-pane]'))b.setAttribute('aria-expanded',String(id===b.dataset.pane))
    $('pv-config')?.setAttribute('aria-expanded',String(id==='settings'))
    if(id==='tools')refreshSelection()
  }
  function togglePane(id){switchPane(left.dataset.pane===id?'':id)}
  const snapshots=pane('snapshots','save','保存与快照')
  const references=pane('reference','molecule','添加结构')
  const settings=pane('settings','settings','模型与接口')
  const examples=group(right,'help','示例与帮助',false)
  const quickPick=group(right,'molecule','链与选区',false)
  quickPick.parentElement.id='pv-selections'
  quickPick.append($('objects'))
  $('objects').open=true
  const bookmarks=group(snapshots,'capture','视角书签',false)
  bookmarks.id='pv-bookmarks'
  const refreshBookmarks=BioMol.mountBookmarks(bookmarks,{
    get modelKey(){return model.options[idx]},getView:v.getView,setView:v.setView,
    stopSpin:()=>rotate(false),ready:v.ready,capture:v.capture
  })
  const uploadRow=el('div',toolsMenu,'pv-open')
  header.append($('open'),$('file'))
  examples.append($('sampleEntry'))
  const guidance=el('div',examples,'pv-guide')
  el('strong',guidance,'','三维视图')
  el('p',guidance,'','左键拖动旋转，滚轮缩放。按住 Ctrl 拖动平移，双击选区聚焦。')
  el('strong',guidance,'','状态树')
  el('p',guidance,'','点击名称编辑参数，展开「应用操作」添加表示。眼睛控制整个分支，删除只影响当前场景。')
  el('strong',guidance,'','快速样式')
  el('p',guidance,'','第一行切换结构表示，第二行调整光照与描边。选择双链示例，先点「空间填充」，再点「插画描边」，可查看带黑色轮廓的双色结构。')
  el('strong',guidance,'','选择与染色')
  el('p',guidance,'','点序列或结构选择残基，按住 Shift 可多选。右键打开操作菜单。')
  el('strong',guidance,'','Agent')
  el('p',guidance,'','在底部选择模型并输入指令，点对话图标展开执行记录。Ctrl K 打开指令示例。')
  settings.append(modeRow,$('providerRow'),$('local'),$('models'),$('note'))
  window.bioSkills=BioMol.mountSkillProfiles(settings)

  const track=group(right,'molecule','二级结构',false)
  const seqHead=el('div',track,'pv-seq-head')
  el('b',seqHead,'','序列')
  const chain=el('select',seqHead,'')
  chain.id='pv-chain'
  chain.setAttribute('aria-label','序列链')
  track.append(seq)
  const seqCount=el('span',seqHead,'pv-count')
  button(seqHead,'pv-sequence','chevron','折叠或展开序列',()=>{
    seq.hidden=!seq.hidden
    $('pv-sequence').setAttribute('aria-expanded',String(!seq.hidden))
  }).setAttribute('aria-expanded','true')
  const stage=el('div',center,'pv-stage')
  stage.prepend(view)
  stage.append($('geometryPanel'),$('taskPanel'),$('blastReport'))
  const [plus,minus,home,turn]=toolbar.querySelectorAll('button')
  symbol(home,'center','重置视角').append('复位')
  symbol(plus,'plus','放大')
  symbol(minus,'minus','缩小')
  const rotation=()=>{
    const selected=window.viewerLayout?.comparison?.snapshot()?.selected||[]
    const rotating=spin||selected.length>0&&selected.every(row=>row.spinning)
    symbol(turn,rotating?'pause':'play',rotating?'停止旋转':'自动旋转')
    turn.append(rotating?'停止':'旋转')
    turn.setAttribute('aria-pressed',String(rotating))
  }
  rotation()
  new MutationObserver(rotation).observe(turn,{attributes:true,attributeFilter:['class']})
  home.id='pv-home';plus.id='pv-zoom-in';minus.id='pv-zoom-out';turn.id='pv-spin'
  const title=el('div',right,'pv-head')
  title.append(icon('tools'),'BioDesk')
  button(title,'pv-close-tools','close','收起结构工具',()=>switchPane(''))
  const source=group(right,'molecule','结构')
  source.append(meta)
  const pickbar=$('pickbar')
  pickbar.append(scope)
  source.append(pickbar)
  toolbar.className='float pv-camera'
  toolbar.prepend(minus,$('zoomPct'),plus)
  $('ruler').replaceChildren(icon('ruler'),'测距')
  const treeRecovery=el('div',source,'pv-row pv-recovery')
  const restoreTree=make('button',treeRecovery,'恢复当前结构',showAllAtoms)
  const unhide=make('button',treeRecovery,'显示全部',showAllAtoms)
  treeRecovery.hidden=true
  const measurePanel=group(right,'ruler','测量')
  measurePanel.append($('geometryOpen'))
  const styles=group(right,'style','快速样式')
  styles.append($('styles'))
  const surface=make('button',$('styles'),'表面',()=>run('表面'))
  surface.id='pv-surface'
  surface.title='分子表面'
  const cxRow=el('div',styles,'pv-row pv-appearance')
  const cxPlain=make('button',cxRow,'ChimeraX 表面',()=>run('ChimeraX 表面'))
  const cxEsp=make('button',cxRow,'静电势着色',()=>run('静电势着色'))
  cxPlain.id='pv-cx-surface';cxEsp.id='pv-cx-esp'
  cxPlain.title='用本机 ChimeraX 计算当前文件的分子表面'
  cxEsp.title='用本机 ChimeraX 计算库仑静电势，红负蓝正'
  const cxInfo=el('div',stage,'pv-cx-note')
  cxInfo.setAttribute('role','status')
  cxInfo.hidden=true
  view.addEventListener('biodesk-cx-surface',e=>{
    const {busy,error}=e.detail
    cxInfo.dataset.busy=busy||''
    const locked=window.viewerLayout?.comparison?.target
    cxPlain.disabled=!!(locked&&locked!=='main')||busy==='plain';cxEsp.disabled=!!(locked&&locked!=='main')||busy==='esp'
    const actions=nativePanel.shadowRoot?.querySelectorAll('.bd-native-shortcuts button')
    if(actions?.length===2){actions[0].disabled=cxPlain.disabled;actions[1].disabled=cxEsp.disabled}
    cxInfo.hidden=!busy&&!error
    cxInfo.classList.toggle('pv-cx-failure',!!error)
    cxInfo.textContent=error||(busy==='esp'?'正在计算静电势…':busy?'正在生成 ChimeraX 表面…':'')
  })
  const appearance=el('div',styles,'pv-row pv-appearance')
  const normal=make('button',appearance,'标准光照',()=>run('标准光照'))
  normal.id='pv-normal'
  const outline=make('button',appearance,'插画描边',()=>run('插画描边'))
  outline.id='pv-outline'
  outline.title='添加黑色轮廓、平光和接触阴影。ChimeraX 表面或静电势会切回普通表面。'
  const weight=el('label',styles,'pv-outline-width')
  el('span',weight,'','描边粗细')
  const width=el('input',weight,'')
  width.id='pv-outline-width'
  width.type='range';width.min='1';width.max='4';width.step='1'
  const indicator=el('output',weight,'')
  indicator.setAttribute('for',width.id)
  width.oninput=()=>{
    indicator.textContent=width.value
    v.setAppearance({...v.appearance,outlineWidth:Number(width.value)})
    v.render()
  }
  const retry=make('button',styles,'',()=>{
    const ids=[...overrides.keys()]
    overrides.clear()
    paint()
    window.deskActivity?.localStyle(ids,'reset')
  })
  retry.id='pv-reset-overrides'
  retry.title='仅移除局部显示方式，保留已染颜色和选区'
  const colour=el('div',styles,'pv-row pv-colour')
  const ribbonChoice=el('select',colour,'')
  ribbonChoice.setAttribute('aria-label','丝带配色')
  ribbonChoice.id='pv-ribbon'
  ribbonChoice.add(new Option('翡翠绿','#249c81'))
  ribbonChoice.add(new Option('彩虹色','spectrum'))
  colour.prepend('丝带配色')
  const customTint=new Option('自定义颜色','custom')
  customTint.disabled=true
  ribbonChoice.add(customTint)
  let ribbonColor=ribbonChoice.value
  ribbonChoice.onchange=()=>{ribbonColor=ribbonChoice.value;tint='';paint()}
  // Selection and color belong together. The tree owns branch visibility.
  const showAll=make('button',source,'显示全部',showAllAtoms)
  showAll.id='pv-show'
  showAll.title='显示隐藏的原子'
  source.append($('paints'))
  const external=group(right,'apps','软件联动')
  external.id='pv-software'
  // The three launch handlers and the editor's Run command stay in header.
  // The desktop launcher owns app shortcuts, and App center includes Run and Replay.
  external.append($('projectMark'),$('launch'),$('tasks'))
  $('launch').title='软件中心、模拟与回放'
  const exporting=group(snapshots,'download','PyMOL · 独立视角',false)
  exporting.append($('ray'))
  right.prepend(title,source.parentElement,styles.parentElement,measurePanel.parentElement)
  right.append(examples.parentElement)
  const related=group(right,'file','数据与附件',false)
  related.append($('flowFiles'))
  const chips=$('chips')
  new MutationObserver(()=>{if(chips.childElementCount)related.parentElement.open=true}).observe(chips,{childList:true})
  center.querySelector('nav').remove()
  const dock=el('div',center,'pv-dock')
  const feed=el('div',dock,'pv-feed')
  feed.append(log)
  const statusBar=el('div',dock,'pv-status')
  const receipts=button(statusBar,'pv-chat','chat','展开对话与回执',()=>expand(!dock.classList.contains('pv-expanded')))
  const last=el('span',receipts,'pv-last')
  statusBar.append(footer,$('selection'),$('historyBtn'),$('clear'))
  if($('sharedState'))statusBar.prepend($('sharedState'))
  const config=button(composer,'pv-config','settings','选择模型与设置接口',()=>{
    togglePane('settings')
    if(!settings.hidden)provider.focus()
  })
  const modelLabel=el('span',config,'')
  const attach=symbol($('attach'),'clip','添加工作流数据')
  field.addEventListener('input',()=>{
    field.style.height=''
    if(field.value)field.style.height=Math.min(102,field.scrollHeight+2)+'px'
  })
  field.placeholder='输入操作指令…'
  const syncModel=()=>{
    modelLabel.textContent=provider.value==='rules'?'手动操作':selectedModel()||provider.selectedOptions[0]?.text
    config.title=modelLabel.textContent+' · 选择模型与设置接口'
    attach.hidden=$('flowFiles').hidden
    if(!field.value)field.style.height=''
  }
  new MutationObserver(syncModel).observe($('flowMode'),{attributes:true,attributeFilter:['aria-pressed']})
  new MutationObserver(syncModel).observe($('models'),{childList:true,subtree:true,attributes:true})
  new MutationObserver(syncModel).observe($('flowFiles'),{attributes:true,attributeFilter:['hidden']})
  $('llm').addEventListener('input',syncModel)
  for(const item of [provider,$('modelList'),$('llm')])item.addEventListener('change',syncModel)
  syncModel()
  symbol($('go'),'send','发送指令')
  symbol($('help'),'help','指令示例 (Ctrl K)')
  composer.prepend(config,attach)
  dock.append($('pendingAction'),composer)
  center.prepend(stage,$('workspace'),dock)
  function expand(on){
    dock.classList.toggle('pv-expanded',on)
    receipts.setAttribute('aria-expanded',String(on))
    receipts.setAttribute('aria-label',on?'收起对话与回执':'展开对话与回执')
    receipts.title=on?'收起对话与回执':'展开对话与回执'
    log.scrollTop=last.hidden?0:log.scrollHeight
  }
  function messages(){
    if(!field.value)field.style.height=''
    const child=log.lastElementChild
    const isIntro=!child||child.matches('.flowIntro,.card')
    last.hidden=isIntro
    footer.hidden=!isIntro
    if(isIntro){expand(false);return}
    const row=child.querySelector('.readout:last-of-type')||child
    last.translate=!child.matches('.me,.trace')
    last.textContent=(row.firstChild?.nodeValue||row.innerText||'查看执行步骤').trim()
    last.title=last.textContent
    if(child.matches('.me,.trace')||log.getAttribute('aria-busy')==='true')expand(true)
    if(dock.classList.contains('pv-expanded'))log.scrollTop=log.scrollHeight
  }
  new MutationObserver(messages).observe(log,{childList:true,subtree:true,characterData:true})
  messages()
  $('clear').addEventListener('click',()=>queueMicrotask(()=>expand(true)))
  const watchPanels=new MutationObserver(()=>{
    if(!$('geometryPanel').hidden||!$('workspace').hidden||!$('taskPanel').hidden)switchPane('')
  })
  for(const id of ['geometryPanel','workspace','taskPanel'])watchPanels.observe($(id),{attributes:true,attributeFilter:['hidden']})
  document.addEventListener('pointerdown',e=>{
    if(left.hidden&&right.hidden||document.querySelector('dialog[open]'))return
    if(!references.hidden&&e.composedPath().includes(nativePanel)&&$('pv-ref-drag').getAttribute('aria-pressed')==='true')return
    if(!e.target.closest('.pv-left,.pv-tools,.pv-native-bar,#pv-config,#popup,#selection'))switchPane('')
  },true)
  window.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||document.querySelector('dialog[open]')||!popup.hidden||!$('geometryPanel').hidden)return
    if(!references.hidden&&$('pv-ref-drag').getAttribute('aria-pressed')==='true')return
    if(!left.hidden||!right.hidden)switchPane('')
    else if(dock.classList.contains('pv-expanded'))expand(false)
    else return
    e.stopPropagation()
  },true)

  const letters={ALA:'A',ARG:'R',ASN:'N',ASP:'D',CYS:'C',GLN:'Q',GLU:'E',GLY:'G',HIS:'H',ILE:'I',LEU:'L',LYS:'K',MET:'M',PHE:'F',PRO:'P',SER:'S',THR:'T',TRP:'W',TYR:'Y',VAL:'V',SEC:'U',PYL:'O',MSE:'M',DA:'A',DC:'C',DG:'G',DT:'T',DU:'U'}
  function filterSequence(){
    const key=chain.selectedIndex-1
    let count=0
    for(const node of seq.children){
      node.hidden=key>=0&&Number(node.dataset.chain)!==key
      if(!node.hidden&&node.tagName==='BUTTON')count++
    }
    seqCount.textContent=count+' 个残基'
    seq.scrollTop=0
  }
  function sequence(){
    const keys=[...chains.keys()]
    const map=new Map(keys.map((k,i)=>[k,i]))
    chain.replaceChildren(new Option('所有链'))
    keys.forEach(k=>chain.add(new Option('链 '+(k||'–'))))
    let index=-1,firstInChain=false
    for(const node of seq.children){
      if(!node.ids){
        index++;firstInChain=true
        node.dataset.chain=index
        node.classList.toggle('pv-single',keys.length===1)
        continue
      }
      const atom=atoms[node.ids[0]], name=atom.resn||atom.elem||'?'
      node.dataset.chain=map.get(atom.chain)
      node.firstChild.nodeValue=letters[name]||name
      node.setAttribute('aria-label',node.title)
      node.onmouseenter=()=>{
        if(!chosen.size&&!ruling)$('selection').textContent=node.title
      }
      node.onmouseleave=()=>{
        if(!chosen.size&&!ruling)$('selection').textContent=''
      }
      node.classList.toggle('pv-number',Number(atom.resi)%10===0||firstInChain)
      firstInChain=false
    }
    chain.selectedIndex=keys.length===1?1:0
    chain.onchange=filterSequence
    filterSequence()
  }
  function row(label,ids,selected,savedName){
    const parent=$('rows')
    const item=el('div',parent,'obj')
    const allHidden=ids.length>0&&ids.every(i=>hiddenAtoms.has(i))
    const partial=!allHidden&&ids.some(i=>hiddenAtoms.has(i))
    item.classList.toggle('pv-muted',allHidden)
    const name=selected?'选区 · '+ids.length+' 个原子':label.trim()
    const target=make('button',item,name,e=>selected?focusOn(ids):choose(ids,e.shiftKey||e.metaKey))
    target.className='pv-entity'
    if(savedName||parent.childElementCount===1&&idx>1)target.translate=false
    target.title=name+' · '+ids.length+' 个原子'
    if(selected)target.classList.add('chosen')
    const open=e=>menu(ids,name,e.clientX,e.clientY,savedName)
    target.oncontextmenu=e=>{e.preventDefault();open(e)}
    button(item,'','menu',name+' · 操作菜单',open)
    button(item,'',allHidden?'off':'eye',name+(allHidden?' · 显示':' · 隐藏'),()=>allHidden?showAtoms(ids):hide(ids)).classList.toggle('pv-partial',partial)
  }
  function updateClear(){
    $('deselect').disabled=!chosen.size&&!ruling&&!v.hasNotes
  }
  view.addEventListener('biodesk-annotations',updateClear)
  function refresh(){
    updateClear()
    $('focus').disabled=!chosen.size
    $('focus').title=chosen.size?'聚焦到选区':'请先选中原子或残基'
    $('selection').disabled=!chosen.size||ruling
    $('selection').title=chosen.size&&!ruling?'打开选区菜单':''
    $('ruler').setAttribute('aria-pressed',String(ruling))
    $('ruler').title=ruling?'取消测距':chosen.size===2?'测量所选两个原子的距离':'依次点选两个原子测距'
    $('dropColor').disabled=!dyes.size||!!chosen.size&&![...chosen].some(i=>dyes.has(i))
    $('dropColor').title=chosen.size?'恢复选区原色':'恢复全部原色'
    const look=v.appearance
    normal.setAttribute('aria-pressed',String(!look.illustrative))
    outline.setAttribute('aria-pressed',String(look.illustrative))
    weight.hidden=!look.illustrative
    width.value=String(look.outlineWidth)
    if(indicator.textContent!==width.value)indicator.textContent=width.value
    retry.hidden=!overrides.size
    retry.textContent='清除局部样式 · '+overrides.size+' 个原子'
    if(!isMulti()&&ribbonChoice.value!=='custom')ribbonColor=ribbonChoice.value
    customTint.hidden=!tint
    ribbonChoice.value=tint?'custom':ribbonColor
    if(lastModel!==model.options[idx]){
      lastModel=model.options[idx]
      refreshBookmarks()
    }
    showAll.hidden=!hiddenAtoms.size
    colour.hidden=mode!==0
    if(chosen.size||hiddenAtoms.size)source.parentElement.open=true
    if(ruling)measurePanel.parentElement.open=true
    if(isMulti())reflectTarget()
  }
  let lastModel
  v.watchTree(status=>{
    normal.setAttribute('aria-pressed',String(!status.outline))
    outline.setAttribute('aria-pressed',String(status.outline))
    weight.hidden=!status.outline
    const kind=status.mainType??status.type
    for(const [b,key] of [[cxPlain,'plain'],[cxEsp,'esp']]){
      const on=status.visible&&kind==='chimerax-surface'&&v.appearance.cxSurface===key
      b.classList.toggle('active',on)
      b.setAttribute('aria-pressed',String(on))
      const native=nativePanel.shadowRoot?.querySelectorAll('.bd-native-shortcuts button')[key==='plain'?0:1]
      native?.setAttribute('aria-pressed',String(on))
    }
    $('save').disabled=!status.visible
    treeRecovery.hidden=status.visible
    unhide.hidden=!status.representations
    restoreTree.hidden=!!status.representations
    for(const [i,b] of Array.from($('styles').children).entries()){
      const on=status.visible&&['cartoon','ball-and-stick','spacefill','line','molecular-surface'][i]===kind
      b.classList.toggle('active',on)
      b.setAttribute('aria-pressed',String(on))
    }
  })
  function openPane(id){
    if(!['tools','snapshots','reference'].includes(id))throw Error('未提供该面板。')
    switchPane(id)
    const target=id==='tools'?right:panels.get(id)
    if(!target.getClientRects().length)throw Error('未能打开面板。')
  }
  window.viewerLayout={row,sequence,refresh,closePane:()=>switchPane(''),openPane,ribbon:()=>isMulti()||ribbonChoice.value==='custom'?ribbonColor:ribbonChoice.value}
  const nativePanel=el('div',stage,'pv-native-panel')
  nativePanel.id='pv-native'
  const top=el('div',center,'pv-native-bar')
  stage.before(top)
  el('strong',top,'','BioDesk')
  el('span',top,'pv-host-label','源文件')
  const openMaster=button(top,'pv-native-open','file','打开结构文件',()=>$('open').click())
  openMaster.before(model)
  openMaster.append('打开')
  const add=make('button',top,'添加结构',()=>{
    togglePane('reference')
    if(!references.hidden)accession.focus()
  })
  add.id='pv-compare';add.dataset.pane='reference'
  add.setAttribute('aria-controls',references.id)
  const viewActions=el('div',top,'pv-view-actions')
  viewActions.setAttribute('role','group')
  viewActions.setAttribute('aria-label','视角与测量')
  viewActions.append(toolbar,$('ruler'),$('focus'),$('deselect'))
  const reference=el('form',references,'pv-reference')
  const accession=el('input',reference,'')
  accession.id='pv-accession'
  accession.autocomplete='off';accession.spellcheck=false;accession.maxLength=12
  accession.placeholder='PDB / UniProt'
  accession.setAttribute('aria-label','按 PDB 或 UniProt 编号添加结构')
  const compare=make('button',reference,'添加')
  compare.type='submit'
  compare.title='从 PDB 或 AlphaFold DB 加载结构'
  const referenceFiles=el('div',references,'pv-row')
  const fileInput=el('input',referenceFiles,'')
  fileInput.type='file';fileInput.hidden=true;fileInput.multiple=true
  fileInput.accept='.pdb,.cif,.bcif,.mmcif,.mcif,.ent,.brk,.pqr,.xyz,.sdf,.sd,.gro,.mol2,.mol'
  const localFile=make('button',referenceFiles,'添加文件',()=>fileInput.click())
  localFile.id='pv-ref-file'
  const folderInput=el('input',referenceFiles,'')
  folderInput.type='file';folderInput.hidden=true;folderInput.multiple=true
  folderInput.setAttribute('webkitdirectory','')
  const folder=make('button',referenceFiles,'添加文件夹',()=>folderInput.click())
  folder.title='将文件夹内的结构添加至当前场景'
  folder.id='pv-folder'
  const comparison=BioMol.mountComparisonPanel(references,v,()=>rotate(false))
  window.viewerLayout.comparison=comparison
  const toolsTarget=el('label',styles,'pv-row pv-colour','作用范围')
  styles.prepend(toolsTarget)
  const selectTarget=el('select',toolsTarget,'')
  selectTarget.id='pv-tools-target'
  selectTarget.translate=false
  selectTarget.onchange=()=>comparison.choose(selectTarget.value)
  const shapeNames=['cartoon','ball-and-stick','spacefill','line','surface']
  const isMulti=()=>{
    const {rows}=comparison.snapshot()
    return rows.length>1||rows.length===1&&rows[0].id!=='main'
  }
  const oldSpin=turn.onclick
  turn.onclick=e=>{
    const {selected}=comparison.snapshot()
    if(spin||!isMulti()&&!selected.some(r=>r.spinning))return oldSpin(e)
    comparison.manual('animation',[selected.every(r=>r.spinning)?'stop-spin':'spin'])
  }
  for(const [i,button] of Array.from($('styles').children).entries()){
    const primaryClick=button.onclick
    button.onclick=e=>isMulti()?comparison.manual('style',[shapeNames[i]]):primaryClick(e)
  }
  const primaryRibbon=ribbonChoice.onchange
  ribbonChoice.onchange=e=>isMulti()?comparison.manual('color',[ribbonChoice.value==='spectrum'?'sequence-id':'green']):primaryRibbon(e)
  let optionsKey=''
  function reflectTarget(){
    const {target,options,selected,busy}=comparison.snapshot()
    rotation()
    toolsTarget.hidden=!isMulti()
    selectTarget.disabled=turn.disabled=busy
    const k=JSON.stringify(options)
    if(optionsKey!==k){
      optionsKey=k
      selectTarget.replaceChildren(...options.map(o=>new Option(o.text,o.value)))
    }
    selectTarget.value=target
    const restrict=target&&target!=='main'
    for(const [b,kind] of [[cxPlain,'plain'],[cxEsp,'esp']]){
      b.disabled=!!restrict||busy||cxInfo.dataset.busy===kind
      const native=nativePanel.shadowRoot?.querySelectorAll('.bd-native-shortcuts button')[kind==='plain'?0:1]
      if(native)native.disabled=b.disabled
    }
    for(const [i,b] of Array.from($('styles').children).entries()){
      b.disabled=busy||i===0&&(isMulti()?selected.some(r=>!r.polymer):!ribbonAvailable)
      if(!isMulti())continue
      const on=selected.every(r=>r.type===shapeNames[i])
      b.classList.toggle('active',on)
      b.setAttribute('aria-pressed',String(on))
    }
    if(isMulti()){
      colour.hidden=!selected.every(r=>['cartoon','backbone','ribbon','tube','putty'].includes(r.type))
      ribbonChoice.value=selected.every(r=>r.color==='green')?'#249c81':selected.every(r=>r.color==='sequence-id')?'spectrum':'custom'
      customTint.hidden=ribbonChoice.value!=='custom'
    }
  }
  comparison.subscribe(reflectTarget)
  v.watchTree(reflectTarget)
  reflectTarget()
  async function addReference(input){
    if(compare.disabled)return
    folder.disabled=compare.disabled=localFile.disabled=true
    let added=0
    try{
      comparison.notify('正在添加结构…')
      await v.ready()
      const before=new Set(v.referenceState().structures.map(r=>r.id))
      // The built-in example is available even when PDB downloads are offline.
      if(input==='1CRN')input=[new File([samples[0]],'1CRN.pdb',{type:'text/plain'})]
      added=await v.addReference(input)
      if(!added)throw Error('未载入结构，请检查文件、编号或网络。')
      accession.value=''
      await comparison.added(before)
      msg('已添加结构 · '+added)
    }catch(e){
      const text=e.message||'未载入结构，请检查文件、编号或网络。'
      comparison.notify(text,true);msg(text)
    }finally{folder.disabled=compare.disabled=localFile.disabled=false}
    return added
  }
  reference.onsubmit=e=>{e.preventDefault();if(!compare.disabled)addReference(accession.value.trim().toUpperCase())}
  fileInput.onchange=folderInput.onchange=e=>{
    const files=[...e.target.files].filter(f=>/\.(?:pdb|cif|bcif|mmcif|mcif|ent|brk|pqr|xyz|sdf|sd|gro|mol2|mol)$/i.test(f.name))
    e.target.value=''
    if(!files.length)return comparison.notify('没有支持的结构文件。',true)
    if(files.length>80||files.reduce((sum,f)=>sum+f.size,0)>100*1024**2)return comparison.notify('请分批打开，每批最多 80 个文件、100 MiB。',true)
    addReference(files)
  }
  // Like the editor's ESMFold command, this is a user-initiated external
  // submission. Never take a sequence from the project, agent or clipboard.
  if(!window.bioDeskEditor){
    const fold=el('dialog',root,'pv-fold')
    fold.setAttribute('aria-labelledby','pv-fold-title')
    el('strong',fold,'','ESMFold').id='pv-fold-title'
    el('p',fold,'','仅将下方手动输入的序列发送至 api.esmatlas.com。请勿提交保密序列。')
    const input=el('textarea',fold,'')
    input.autocomplete='off';input.spellcheck=false;input.rows=5
    input.placeholder='氨基酸单字母序列'
    input.setAttribute('aria-label',input.placeholder)
    input.maxLength=1200
    const note=el('p',fold,'')
    note.setAttribute('role','status')
    const row=el('div',fold,'pv-row')
    let task
    make('button',row,'关闭',()=>fold.close())
    const submit=make('button',row,'发送并预测',async()=>{
      const sequence=input.value.replace(/\s+/g,'').toUpperCase()
      if(!/^[ACDEFGHIKLMNPQRSTVWY]{1,400}$/.test(sequence)){
        note.textContent='请输入 1 至 400 个标准氨基酸字母。'
        return
      }
      if(task)return
      const job=task=new AbortController()
      const timer=setTimeout(()=>job.abort(),90000)
      submit.disabled=input.disabled=true
      note.textContent='正在等待 ESMFold…'
      try{
        const r=await fetch('https://api.esmatlas.com/foldSequence/v1/pdb/',{
          method:'POST',body:sequence,credentials:'omit',referrerPolicy:'no-referrer',
          redirect:'error',signal:job.signal,headers:{'Content-Type':'text/plain'}})
        if(!r.ok||!r.body||Number(r.headers.get('Content-Length'))>4000000)throw Error()
        const reader=r.body.getReader(),chunks=[]
        let size=0
        while(true){
          const next=await reader.read()
          if(next.done)break
          size+=next.value.byteLength
          if(size>4000000){await reader.cancel();throw Error()}
          chunks.push(next.value)
        }
        const file=new File(chunks,'ESMFold.pdb',{type:'text/plain'})
        if(!/^ATOM  /m.test(await file.text()))throw Error()
        if(task!==job||!fold.open)return
        if(!(await addReference([file])))throw Error()
        if(task===job){msg('已将 ESMFold 结果添加为新结构。');fold.close()}
      }catch{
        if(task===job)note.textContent='ESMFold 未返回有效结构，请检查外部服务或手动导入 PDB。'
      }finally{
        clearTimeout(timer)
        if(task===job){task=undefined;submit.disabled=input.disabled=false}
      }
    })
    submit.id='pv-fold-submit'
    const launch=make('button',referenceFiles,'ESMFold',()=>{switchPane('');fold.showModal()})
    launch.id='pv-fold-open'
    fold.onclose=()=>{
      task?.abort();task=undefined
      input.value=note.textContent=''
      submit.disabled=input.disabled=false
    }
  }
  top.append(toolsMenu)
  const menuButton=(id,label,target)=>{
    const b=make('button',toolsMenu,label,()=>togglePane(target))
    b.id=id;b.dataset.pane=target
    b.setAttribute('aria-controls',target==='tools'?'pv-extra-tools':'pv-panel-'+target)
    return b
  }
  right.id='pv-extra-tools'
  menuButton('pv-tools','工具','tools')
  toolsMenu.append(uploadRow,$('desktopApps'))
  menuButton('pv-snapshots','保存','snapshots').prepend(icon('save'))
  $('save').replaceChildren(icon('capture'),'导出 PNG')
  toolsMenu.append($('save'))
  const language=el('button',top,'')
  language.id='pv-language'
  switchPane('')
  v.mountViewer(nativePanel)
  view.addEventListener('biodesk-native-selection',({detail})=>{
    if(!v.fullViewer||detail.some(i=>i<0||i>=atoms.length))return
    if(chosen.size===detail.length&&detail.every(i=>chosen.has(i)))return
    chosen.clear()
    for(const id of detail)chosen.add(id)
    window.bioSelection?.track()
    refreshSelection()
    window.dispatchEvent(new Event('biodesk-state'))
  })
  view.addEventListener('biodesk-preset',({detail})=>{
    if(detail.primary){
      styleRevision++
      mode=({'spacefill':2,'molecular-surface':2,'cartoon':0,'ball-and-stick':1,'line':3})[detail.type]??(ribbonAvailable?0:1)
    }
    refresh()
  })
  window.addEventListener('biodesk-native-style',e=>{
    if(v.fullViewer&&comparison.target==='main'&&['ChimeraX 表面','静电势着色'].includes(e.detail))run(e.detail)
  })
  BioMol.mountLanguage(language,nativePanel.shadowRoot)
  sequence()
  v.setBackgroundColor(0xfcfbf9,1)
  paint()
  v.resize()
  reset()

  // Reveal the finished toolbar and the native viewport in the same paint.
  // A slow or failed resource must never expose the pre-mount controls.
  const boot=document.getElementById('bd-start')
  if(boot)v.ready().then(()=>{
    boot.remove()
    document.documentElement.removeAttribute('data-bd-start')
  },error=>{
    console.error('BioDesk startup',error)
    boot.querySelector('small').textContent='视图加载失败，请检查 WebGL 并刷新页面。 / Viewer failed to load. Check WebGL and reload.'
    document.documentElement.dataset.bdStart='failed'
  })
})()
