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
  const phone = matchMedia('(max-width: 740px)')
  const compact = matchMedia('(max-width: 1060px)')
  const paths = {
    tree:'M5 5v11h5M5 9h5M2 2h6v4H2zM10 7h8v4h-8zM10 14h8v4h-8z',
    file:'M2 6V4h6l2 2h8v10H2zM2 9h16',
    apps:'M3 3h5v5H3zM12 3h5v5h-5zM3 12h5v5H3zM12 12h5v5h-5z',
    help:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0M7 8a3 3 0 1 1 4 2.7q-1 .4-1 1.3M10 15v.1',
    settings:'M2 5h3m4 0h9M2 14h9m4 0h3M5 3h4v4H5zM11 12h4v4h-4z',
    undo:'M3 4v5h5M3 9a7 7 0 1 1 1 5M10 6v5l3 1',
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

  root.classList.add('pv')
  center.classList.add('pv-center')
  right.classList.add('pv-tools')
  const rail=el('div',main,'pv-rail'), left=el('div',main,'pv-left')
  main.prepend(rail,left)
  const panels = new Map()
  function pane(id, key, title) {
    const toggle=button(rail,'pv-'+id,key,title,()=>switchPane(left.hidden||left.dataset.pane!==id?id:''))
    const panel=el('div',left,'pv-pane')
    panel.id='pv-panel-'+id
    toggle.setAttribute('aria-controls',panel.id)
    const head=el('div',panel,'pv-head')
    head.append(icon(key),title)
    button(head,'','close','收起侧栏',()=>switchPane(''))
    panels.set(id,{toggle,panel})
    return panel
  }
  function switchPane(id) {
    left.hidden=!id
    left.dataset.pane=id
    for(const [name,{toggle,panel}] of panels){
      toggle.setAttribute('aria-expanded',String(id===name))
      panel.hidden=id!==name
    }
    if(id&&compact.matches)tools(false)
  }
  function tools(on) {
    right.hidden=!on
    showTools.setAttribute('aria-expanded',String(on))
    if(on&&compact.matches)switchPane('')
  }
  function dismissDrawers() {
    if(compact.matches)switchPane('')
    if(phone.matches)tools(false)
    else if(compact.matches)tools(true)
  }

  const structure=pane('tree','tree','结构树')
  const brandName=el('small',structure.firstElementChild,'pv-wordmark','BioDesk 2.0')
  structure.firstElementChild.querySelector('button').before(brandName)
  const programs=button(rail,'pv-programs','apps','软件与任务',()=>{
    tools(true)
    external.parentElement.open=true
    external.scrollIntoView({block:'nearest'})
  })
  const examples=pane('examples','help','示例与帮助')
  const settings=pane('settings','settings','模型与接口')
  const upload=button(rail,'pv-upload','file','打开文件',()=>$('open').click())
  rail.prepend(upload)
  const brand=el('div',rail,'pv-brand')
  brand.title='BioDesk 2.0 · Mol*'
  brand.append(header.querySelector('svg'))
  rail.prepend(brand)
  structure.append($('objects'))
  $('objects').open=true
  const repr=el('div',structure,'pv-repr')
  const representation=el('button',repr,'')
  representation.title='切换显示样式'
  representation.onclick=()=>{tools(true);styles.parentElement.open=true;$('styles').querySelector('.active')?.focus()}
  const uploadRow=el('div',structure,'pv-row pv-open')
  uploadRow.append($('open'),$('file'))
  const project=group(structure,'box','当前项目',false)
  project.append($('projectMark'),$('syncViews'))
  examples.append($('sampleEntry'))
  const guidance=el('div',examples,'pv-guide')
  el('strong',guidance,'','三维视图')
  el('p',guidance,'','左键拖动旋转，滚轮缩放。按住 Ctrl 拖动平移，双击选区聚焦。')
  el('strong',guidance,'','选择与染色')
  el('p',guidance,'','点序列或结构选择残基，按住 Shift 可多选。右键打开操作菜单。')
  el('strong',guidance,'','Agent')
  el('p',guidance,'','在底部选择模型并输入指令，点对话图标展开执行记录。Ctrl K 打开指令示例。')
  settings.append(modeRow,$('providerRow'),$('local'),$('models'),$('note'),$('completionLabel'))
  header.hidden=true

  const seqHead=el('div',center,'pv-seq-head')
  el('b',seqHead,'','序列')
  const chain=el('select',seqHead,'')
  chain.id='pv-chain'
  chain.setAttribute('aria-label','序列链')
  chain.before(model)
  const seqCount=el('span',seqHead,'pv-count')
  button(seqHead,'pv-sequence','chevron','折叠或展开序列',()=>{
    seq.hidden=!seq.hidden
    $('pv-sequence').setAttribute('aria-expanded',String(!seq.hidden))
  }).setAttribute('aria-expanded','true')
  const stage=el('div',center,'pv-stage')
  const viewportActions=el('div',stage,'pv-actions')
  stage.prepend(view)
  stage.append($('geometryPanel'),$('taskPanel'),$('blastReport'))
  const [plus,minus,home,turn]=toolbar.querySelectorAll('button')
  symbol(home,'center','重置视角')
  symbol(plus,'plus','放大')
  symbol(minus,'minus','缩小')
  const rotation=()=>symbol(turn,spin?'pause':'play',spin?'停止旋转':'自动旋转')
  rotation()
  new MutationObserver(rotation).observe(turn,{attributes:true,attributeFilter:['class']})
  const full=button(viewportActions,'pv-full','expand','只显示结构',()=>focusView(!root.classList.contains('pv-focus')))
  viewportActions.prepend(home)
  button(viewportActions,'pv-camera','capture','导出当前视角 PNG',()=>$('save').click())
  const showTools=button(viewportActions,'pv-tools','tools','结构工具',()=>tools(right.hidden))
  viewportActions.append(toolbar)
  function focusView(on){
    root.classList.toggle('pv-focus',on)
    symbol(full,on?'shrink':'expand',on?'恢复面板':'只显示结构')
    full.setAttribute('aria-pressed',String(on))
  }
  window.mountViewerAxes(el('div',stage,'pv-axes'),v)
  const pickInfo=el('div',stage,'pv-ident')
  pickInfo.append($('selection'))
  const title=el('div',right,'pv-head')
  title.append(icon('tools'),'结构工具')
  button(title,'pv-close-tools','close','收起结构工具',()=>tools(false))
  const source=group(right,'molecule','结构')
  source.append(meta)
  const pickbar=$('pickbar')
  pickbar.append(scope,$('focus'),$('deselect'))
  source.append(pickbar)
  const measurePanel=group(right,'ruler','测量')
  measurePanel.append($('ruler'),$('geometryOpen'))
  const styles=group(right,'style','快速样式')
  styles.append($('styles'))
  const colour=el('div',styles,'pv-row pv-colour')
  const ribbonChoice=el('select',colour,'')
  ribbonChoice.setAttribute('aria-label','丝带配色')
  ribbonChoice.id='pv-ribbon'
  ribbonChoice.add(new Option('翡翠绿','#249c81'))
  ribbonChoice.add(new Option('彩虹色','spectrum'))
  colour.prepend('丝带配色')
  ribbonChoice.onchange=()=>{tint='';paint()}
  const component=group(right,'box','组件')
  const componentRow=el('div',component,'pv-row')
  const picked=el('button',componentRow,'pv-pick')
  picked.onclick=e=>menu(chosen.size?[...chosen]:indices(atoms),chosen.size?'当前选区':'全部原子',e.clientX,e.clientY)
  const styleName=el('span',componentRow,'pv-style')
  const showAll=button(componentRow,'pv-show','eye','隐藏全部',()=>hiddenAtoms.size?showAtoms(indices(atoms)):hide(indices(atoms)))
  button(componentRow,'pv-more','menu','组件操作',picked.onclick)
  component.append($('paints'))
  const external=group(right,'apps','软件联动',false)
  external.append($('linkMol'),$('linkVmd'),$('linkCx'),$('desktopStatus'),$('launch'),$('mdOpen'),$('tasks'))
  programs.setAttribute('aria-controls','pv-software')
  external.id='pv-software'
  const exporting=group(right,'download','导出图片',false)
  exporting.append($('save'),$('ray'))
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
  const last=el('button',statusBar,'pv-last')
  last.onclick=()=>receipts.click()
  statusBar.append(footer,$('historyBtn'),$('clear'))
  if($('sharedState'))statusBar.prepend($('sharedState'))
  const config=button(composer,'pv-config','settings','选择模型与设置接口',()=>{
    switchPane('settings')
    provider.focus()
  })
  const modelLabel=el('span',config,'')
  const attach=button(composer,'pv-attach','clip','添加工作流数据',()=>$('attach').click())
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
  new MutationObserver(syncModel).observe($('models'),{childList:true,subtree:true,attributes:true})
  new MutationObserver(syncModel).observe($('flowFiles'),{attributes:true,attributeFilter:['hidden']})
  $('llm').addEventListener('input',syncModel)
  for(const item of [provider,$('modelList'),$('llm')])item.addEventListener('change',syncModel)
  syncModel()
  symbol($('go'),'send','发送指令')
  symbol($('help'),'help','指令示例 (Ctrl K)')
  composer.prepend(config,attach)
  dock.append($('pendingAction'),composer)
  center.prepend(seqHead,seq,stage,$('workspace'),dock)
  function expand(on){
    dock.classList.toggle('pv-expanded',on)
    receipts.setAttribute('aria-expanded',String(on))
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
    last.textContent=(row.firstChild?.nodeValue||row.innerText||'查看执行步骤').trim()
    last.title=last.textContent
    if(child.matches('.me,.trace')||log.getAttribute('aria-busy')==='true')expand(true)
    if(dock.classList.contains('pv-expanded'))log.scrollTop=log.scrollHeight
  }
  new MutationObserver(messages).observe(log,{childList:true,subtree:true,characterData:true})
  messages()
  $('clear').addEventListener('click',()=>queueMicrotask(()=>expand(true)))
  const watchPanels=new MutationObserver(()=>{
    if(!$('geometryPanel').hidden||!$('workspace').hidden||!$('taskPanel').hidden)dismissDrawers()
  })
  for(const id of ['geometryPanel','workspace','taskPanel'])watchPanels.observe($(id),{attributes:true,attributeFilter:['hidden']})
  function responsive(){
    switchPane(compact.matches?'':'tree')
    tools(!phone.matches)
  }
  responsive()
  compact.addEventListener('change',responsive)
  phone.addEventListener('change',responsive)
  center.addEventListener('pointerdown',e=>{if(!e.target.closest('button,select,input,textarea'))dismissDrawers()})
  window.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||document.querySelector('dialog[open]')||!popup.hidden||!$('geometryPanel').hidden)return
    if(root.classList.contains('pv-focus'))focusView(false)
    else if(compact.matches&&(!left.hidden||phone.matches&&!right.hidden))dismissDrawers()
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
    const n=parent.childElementCount
    const item=el('div',parent,'obj')
    const allHidden=ids.length>0&&ids.every(i=>hiddenAtoms.has(i))
    const partial=!allHidden&&ids.some(i=>hiddenAtoms.has(i))
    item.classList.toggle('pv-muted',allHidden)
    if(!n){
      const fold=button(item,'pv-fold','chevron','展开或收起结构',()=>{
        fold.setAttribute('aria-expanded',String(!structure.classList.toggle('pv-folded')))
      })
      fold.setAttribute('aria-expanded',String(!structure.classList.contains('pv-folded')))
    }
    const name=selected?'选区 · '+ids.length+' 个原子':label.trim()
    const target=make('button',item,name,e=>selected?focusOn(ids):choose(ids,e.shiftKey||e.metaKey))
    target.className='pv-entity'
    target.title=name+' · '+ids.length+' 个原子'
    if(selected)target.classList.add('chosen')
    const open=e=>menu(ids,name,e.clientX,e.clientY,savedName)
    target.oncontextmenu=e=>{e.preventDefault();open(e)}
    button(item,'','menu',name+' · 操作菜单',open)
    button(item,'',allHidden?'off':'eye',name+(allHidden?' · 显示':' · 隐藏'),()=>allHidden?showAtoms(ids):hide(ids)).classList.toggle('pv-partial',partial)
  }
  function refresh(){
    picked.textContent=chosen.size?'已选 '+chosen.size+' 个原子':'全部原子'
    styleName.textContent=labels[mode]
    representation.textContent=labels[mode]+' · '+atoms.length+' 个原子'
    symbol(showAll,hiddenAtoms.size?'off':'eye',hiddenAtoms.size?'显示隐藏的原子':'隐藏全部')
    colour.hidden=mode!==0
    if(chosen.size)component.parentElement.open=true
    if(ruling)measurePanel.parentElement.open=true
  }
  window.viewerLayout={row,sequence,refresh,ribbon:()=>ribbonChoice.value}
  sequence()
  v.setBackgroundColor(0xfbfaf9,1)
  paint()
  v.resize()
  reset()
})()
