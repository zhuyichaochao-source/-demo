// Non-modal controls share the exact same actor as the Agent.
window.geometryUI=(()=>{
  const desk=window.bioGeometry,M=window.bioMath,root=$('geometryPanel')
  const select=$('geoScope'),metric=$('geoMetric'),origin=$('geoSource'),status=$('geoStatus')
  const tabs=['geomTransform','geomMeasure','geomSeries']
  const rmsfLabels={rmsf:'叠合后 RMSF',raw_rmsf:'未叠合 RMSF'}
  let marks=[],label,measured,readFrame=null,coordinatePage=0
  let tab=0,chart=null,manual=false,key='',lastPick='',previousWorkspace=false
  const fmt=n=>String(+n.toPrecision(6))
  const at=()=>idx===frameSlot?frameNo+1:1
  const source=()=>tab===2&&origin.value?origin.value:'current'
  function message(text='',problem=false){
    status.hidden=!text;status.textContent=text;status.classList.toggle('problem',problem)
    if(text)root.scrollTop=root.scrollHeight
  }
  function run(fn){
    try{
      if(window.bioFlow?.busy)throw Error('请先等待本轮 Agent 完成。')
      return fn()
    }catch(e){message(e.message,true)}
  }
  function value(id){
    const field=$(id)
    if(!field.value.trim()||!Number.isFinite(field.valueAsNumber)||!field.validity.valid)throw Error('请补全数值，检查帧号和输入范围。')
    return field.valueAsNumber
  }
  function option(el,text,id){el.add(new Option(text,id))}
  function removeMarks(){
    for(const line of marks)v.removeShape(line)
    if(label)v.removeLabel(label)
    marks=[];label=measured=null
  }
  function annotate(r){
    removeMarks()
    if(r.source&&r.source!=='current'||!['distance','angle','dihedral'].includes(r.metric))return
    const frame=at()
    if(r.values&&(frame<r.start||frame>r.end))return
    const points=desk.endpoints(r.scope),value=r.values?r.values[frame-r.start]:r.value
    if(points.length!==({distance:2,angle:3,dihedral:4})[r.metric])return
    const pos=a=>({x:a.x,y:a.y,z:a.z})
    for(let i=1;i<points.length;i++)marks.push(v.addCylinder({start:pos(points[i-1]),end:pos(points[i]),
      radius:.046,color:'#8df4e1',dashed:true}))
    const center=M.center(points.map(M.xyz))
    label=v.addLabel(fmt(value)+' '+r.unit,{position:{x:center[0],y:center[1],z:center[2]},fontSize:14,
      backgroundColor:'#174f50',backgroundOpacity:.93,fontColor:'#e1fff7'})
    measured=current
    v.render()
  }
  function resetChart(){
    if(marks.length){removeMarks();v.render()}
    chart=null;readFrame=null;coordinatePage=0
    $('geoPages').hidden=true;$('geoPlot').hidden=true;message()
  }
  function choices(){
    const list=window.bioFlow?.geometrySources?.()||[]
    const old=origin.value
    origin.replaceChildren();option(origin,'当前网页 · '+(idx===frameSlot?frames.length:1)+' 帧','current')
    for(const item of list)option(origin,item.name+' · '+item.frames+' 帧',item.name)
    origin.value=list.find(f=>f.name===old)?.name||'current'
    $('geoSourceLine').hidden=tab!==2||!list.length
    return list
  }
  function bounds(){
    const list=choices(),file=list.find(f=>f.name===source())
    const n=file?.frames||desk.context().frames
    for(const id of ['geoStart','geoEnd','geoRef'])$(id).max=n
    $('geoStart').value=$('geoRef').value=1;$('geoEnd').value=n
    $('geoFitRef').max=desk.context().frames
    if(+$('geoFitRef').value>+$('geoFitRef').max)$('geoFitRef').value=1
  }
  function scope(){
    if(select.value!=='custom')return select.value
    const raw=$('geoIds').value.trim()
    if(!/^#?\d+(?:\s*[,，]\s*#?\d+)*$/.test(raw))throw Error('请按顺序填写原子序号，例如 2,10。')
    return raw.match(/\d+/g).map(n=>'#'+n).join(',')
  }
  function updateFields(){
    const tool=$('geoMethod').value
    $('geoRotation').hidden=tool!=='rotate';$('geoShift').hidden=tool!=='translate'
    $('geoCenter').hidden=tool!=='center_coordinates';$('geoFit').hidden=tool!=='align_coordinates'
    $('geoVector').hidden=$('geoAxis').value!=='vector'
    $('geoOrigin').hidden=$('geoPivot').value!=='custom'
    $('geoIds').hidden=select.value!=='custom'
    const ref=tab===2&&['raw_rmsd','rmsd','rmsf'].includes(metric.value)
    $('geoRefLine').hidden=!ref
    const help={
      distance:'按顺序选择 2 个原子，读取直线距离。',
      angle:'按顺序选择 3 个原子，第二个点为顶点。',
      dihedral:'按顺序选择 4 个原子，正方向沿第二点到第三点。结果在 −180° 至 180° 之间。',
      coordinates:'显示几何中心和模型坐标（Å），每页 12 个原子。',
      rmsd:'每帧先拟合到参考帧，再计算等权 RMSD。只去除整体平移和旋转，不改动坐标。',
      rmsf:'先刚体叠合到参考帧，再逐原子计算相对各自时间平均位置的均方根波动。至少 3 个不共线的原子。',
      raw_rmsf:'逐原子计算相对各自时间平均位置的均方根波动，包含整体运动。',
      raw_rmsd:'逐点与参考帧直接比较，包含整体平移和旋转。',
      rg:'以几何中心为基准，等权计算回转半径。'
    }
    $('geoHint').textContent=(help[metric.value]||(metric.value.startsWith('center_')?'所有指定原子等权。':'只选择 1 个原子。'))+
      (tab===2?' 使用当前加载的帧，不作周期边界修正。':'')
  }
  function refresh(force=false){
    $('geometryOpen').classList.toggle('dirty',desk.dirty)
    $('geometryOpen').textContent=desk.dirty?'坐标':'坐标与轨迹'
    if(root.hidden)return
    const ctx=desk.context()
    const file=source()!=='current'
    const group=window.bioSelection.context()
    const stamp=JSON.stringify([group.revision,ctx.atoms,group.saved,source(),tab])
    if(force||key!==stamp){
      key=stamp
      const prior=select.value
      select.replaceChildren()
      if(!file)option(select,'当前选区 · '+chosen.size+' 个原子','selected')
      option(select,'全部原子','all')
      option(select,'按原子序号指定','custom')
      if(!file){
        if(group.previous.count)option(select,'上一选区 · '+group.previous.count,'previous')
        for(const name of chains.keys())if(name)option(select,'链 '+name,name)
        for(const item of group.saved)option(select,'@'+item.name+' · '+item.count,'@'+item.name)
      }
      const fallback=!file&&chosen.size?'selected':'all'
      select.value=manual&&[...select.options].some(o=>o.value===prior)?prior:fallback
      updateFields()
    }
    const picked=ctx.selected_serials.map(n=>'#'+n).join(' → ')
    if(readFrame!==null&&(readFrame!==at()||lastPick!==group.revision)||
        lastPick!==group.revision&&chart&&(['selected','previous'].includes(chart.scope)||chart.scope.startsWith('@')))resetChart()
    lastPick=group.revision
    $('geomPosition').textContent=file?'只读附件':(ctx.frames>1?'第 '+ctx.frame+' / '+ctx.frames+' 帧':ctx.atoms+' 个原子')
    $('geoSelected').textContent=file?'附件坐标独立读取，原子序号从文件确定。':
      select.value==='selected'?(picked+(chosen.size>8?' …':'')||'在视图中点选，按住 Shift 多选。'):
      select.value==='custom'?'使用 # 后的原子序号。XYZ 按行从 1 起算。':''
    $('geoRangeLine').hidden=ctx.frames===1
    $('geoUndo').disabled=!ctx.undo_depth;$('geoReset').disabled=!ctx.edited
    $('geoPDB').hidden=ctx.format!=='pdb'
    $('geoDemo').hidden=tab!==2||file||ctx.frames>1
    if(chart&&chart.source==='current'&&!chart.serials){
      if(at()>=chart.start&&at()<=chart.end)cursor(at())
      if(measured!==current&&['distance','angle','dihedral'].includes(chart.metric))annotate(chart)
    }
    place()
  }
  function setTab(next){
    tab=next
    for(const [i,id] of tabs.entries())$(id).setAttribute('aria-pressed',String(i===tab))
    $('geoEditBox').hidden=tab!==0;$('geoReadBox').hidden=tab===0
    $('geoSpan').hidden=tab!==2
    $('geoCalculate').textContent=tab===2?'计算逐帧曲线':'读取几何量'
    metric.replaceChildren()
    if(tab===1)option(metric,'坐标与几何中心','coordinates')
    for(const [id,label] of Object.entries(M.labels)){
      if(tab!==2&&['rmsd','raw_rmsd'].includes(id))continue
      option(metric,label,id)
    }
    if(tab===2){
      for(const [id,label] of Object.entries(rmsfLabels))option(metric,label,id)
      metric.value=chosen.size===2?'distance':'rg'
    }
    resetChart();bounds();updateFields();refresh(true)
  }
  function place(){
    if(root.hidden)return
    const h=root.parentElement.clientHeight,w=root.parentElement.clientWidth
    const top=Math.round($('pickbar').offsetTop+$('pickbar').offsetHeight+10)
    // On small screens the close button stays inside the scrollable panel.
    const start=h<520?8:Math.min(top,h-315)
    root.style.top=start+'px'
    root.style.maxHeight=Math.max(140,h-start-(h>=600?101:9))+'px'
    const view=$('view'),fit=w>=690
    const inset=fit?(start-15)+'px 350px 102px 0px':'0px'
    if(view.style.inset!==inset){view.style.inset=inset;v.resize()}
  }
  function open(next=0){
    if(root.hidden){
      v.setBackgroundColor(0x101421,1)
      previousWorkspace=!panel.hidden
      panel.hidden=true;root.hidden=false
      manual=false;origin.value='current'
      $('geometryOpen').setAttribute('aria-expanded','true')
    }
    setTab(next);root.scrollTop=0
  }
  function close(){
    resetChart();root.hidden=true;$('geometryOpen').setAttribute('aria-expanded','false')
    $('view').style.inset='';v.setBackgroundColor(0xffffff,0);v.resize()
    if(previousWorkspace)panel.hidden=false
    $('geometryOpen').focus()
  }
  function changed(reset){
    resetChart()
    if(reset){
      key='';manual=false;origin.value='current';$('geoRange').value='current';$('geoFitRef').value=1
      $('geoIds').value='';$('geoOrigin').value=''
      if(!root.hidden){bounds();refresh(true)}
    }
    refresh()
  }
  function removed(name){
    if(root.hidden)return
    if(origin.value===name||chart?.source===name){origin.value='current';resetChart();bounds()}
    choices();refresh(true)
  }
  function call(tool,args){
    const reply=desk.perform(new Map(),'pymol',{tool,args})
    if(tool==='measure_geometry')annotate(reply.result)
    if(tool==='measure_geometry'||tool==='coordinates')readFrame=at()
    if(tool==='coordinates'){
      coordinatePage=args[1]
      $('geoPages').hidden=reply.result.count<=12
      $('geoPrev').disabled=!coordinatePage
      $('geoNext').disabled=reply.result.next_offset===null
    }
    message(reply.text);refresh()
  }
  $('geometryOpen').onclick=()=>root.hidden?open():close()
  $('geomClose').onclick=close
  tabs.forEach((id,i)=>$(id).onclick=()=>setTab(i))
  root.addEventListener('keydown',e=>{if(e.key==='Escape'){e.stopPropagation();close()}})
  for(const id of ['geoMethod','geoAxis','geoPivot','geoMetric','geoRange','geoStart','geoEnd','geoRef','geoIds'])
    $(id).onchange=()=>{resetChart();updateFields()}
  select.onchange=()=>{manual=true;resetChart();updateFields();refresh()}
  origin.onchange=()=>{manual=false;resetChart();bounds();refresh(true)}
  for(const [id,step] of [['geoPrev',-12],['geoNext',12]])
    $(id).onclick=()=>run(()=>call('coordinates',[scope(),coordinatePage+step]))
  $('geoApply').onclick=()=>run(()=>{
    const tool=$('geoMethod').value
    const args=tool==='rotate'?[
      $('geoAxis').value==='vector'?$('geoVector').value.trim():$('geoAxis').value,value('geoAngle'),
      $('geoPivot').value==='custom'?$('geoOrigin').value.trim():$('geoPivot').value
    ]:tool==='align_coordinates'?[value('geoFitRef')]:
      (tool==='center_coordinates'?['geoTargetX','geoTargetY','geoTargetZ']:['geoX','geoY','geoZ']).map(value)
    call(tool,[scope(),...args,$('geoRange').value])
  })
  $('geoUndo').onclick=()=>run(()=>call('undo_transform',[]))
  $('geoReset').onclick=()=>run(()=>call('reset_coordinates',[]))
  $('geoPDB').onclick=()=>run(()=>desk.download('pdb'))
  $('geoXYZ').onclick=()=>run(()=>desk.download('xyz'))
  $('geoCalculate').onclick=()=>run(()=>{
    resetChart()
    const key=scope()
    if(tab===1)return metric.value==='coordinates'?call('coordinates',[key,0]):call('measure_geometry',[metric.value,key])
    if(Object.hasOwn(rmsfLabels,metric.value)){
      return render(window.bioFlow.geometryRmsf([source(),key,value('geoStart'),value('geoEnd'),metric.value==='rmsf'?value('geoRef'):0]))
    }
    const args=[source(),metric.value,key,value('geoStart'),value('geoEnd'),$('geoRefLine').hidden?1:value('geoRef')]
    const r=window.bioFlow.geometrySeries(args)
    render(r.result)
  })
  $('geoDemo').onclick=()=>run(()=>{
    if(desk.dirty)throw Error('请先导出或恢复已变换的坐标。')
    window.analysisDesk.demo();v.zoom(.60)
    previousWorkspace=true;panel.hidden=true;setTab(2)
    metric.value='distance';manual=true;select.value='custom';$('geoIds').value='2,10'
    updateFields();refresh();$('geoCalculate').click()
  })
  const graph=$('geoChart')
  function svg(shape,attrs){
    const el=document.createElementNS('http://www.w3.org/2000/svg',shape)
    for(const [key,val] of Object.entries(attrs))el.setAttribute(key,val)
    graph.append(el);return el
  }
  const xPos=i=>chart.count===1?177:48+i*258/(chart.count-1)
  const yPos=v=>chart.min===chart.max?51:88-73*(v-chart.min)/(chart.max-chart.min)
  function render(r){
    const atomAxis=Object.hasOwn(rmsfLabels,r.metric)
    if(atomAxis){
      const serials=r.atoms.map(a=>a.serial)
      r={...r,start:1,end:r.count,serials,values:r.atoms.map(a=>a.value),
        min_frame:serials.indexOf(r.min_serial)+1,max_frame:serials.indexOf(r.max_serial)+1}
    }
    chart=r;message();$('geoPlot').hidden=false
    annotate(r)
    $('geoPlotTitle').textContent=(rmsfLabels[r.metric]||M.labels[r.metric])+' · '+r.unit
    graph.setAttribute('aria-label',atomAxis?'按范围内原子次序显示 RMSF':'几何指标随帧号的变化')
    graph.replaceChildren()
    // Keep both extrema in each pixel group. The cursor and download
    // retain the full, ordered measurements even on large atom sets.
    const pts=[]
    const stride=Math.ceil(r.count/512)
    for(let i=0;i<r.count;i+=stride){
      let lo=i,hi=i
      for(let j=i+1;j<Math.min(i+stride,r.count);j++){
        if(r.values[j]<r.values[lo])lo=j
        if(r.values[j]>r.values[hi])hi=j
      }
      for(const k of [...new Set([lo,hi])].sort((a,b)=>a-b))pts.push(xPos(k)+','+yPos(r.values[k]))
    }
    for(const t of [0,.5,1]){
      const y=15+73*t
      svg('line',{x1:48,x2:306,y1:y,y2:y,stroke:'#303447','stroke-dasharray':'3 4'})
      if(r.max!==r.min||t===.5)svg('text',{x:43,y:y+3,'text-anchor':'end',fill:'#a6acc9','font-size':9}).textContent=Number((r.max-(r.max-r.min)*t).toPrecision(4))
    }
    for(const i of new Set([0,Math.floor((r.count-1)/2),r.count-1]))
      svg('text',{x:xPos(i),y:107,'text-anchor':'middle',fill:'#acb2ca','font-size':10}).textContent=atomAxis?'#'+r.serials[i]:r.start+i
    svg('polygon',{points:[xPos(0)+',88',...pts,xPos(r.count-1)+',88'].join(' '),fill:'#72dac623'})
    svg('polyline',{points:pts.join(' '),fill:'none',stroke:'#8ae5d1','stroke-linejoin':'round','stroke-width':2})
    if(r.count<=30)r.values.forEach((v,i)=>svg('circle',{cx:xPos(i),cy:yPos(v),r:2.2,fill:'#8ae5d1'}))
    svg('line',{id:'geoLine',y1:8,y2:90,stroke:'#cec2ff','stroke-dasharray':'3 3'})
    svg('circle',{id:'geoDot',r:4,fill:'#d3c5ff',stroke:'#171923','stroke-width':1.3})
    const cell=(id,name,val,no)=>{
      const el=$(id);el.replaceChildren()
      make('small',el,name+(no?atomAxis?' · #'+r.serials[no-1]:' · 帧 '+no:''));make('strong',el,val==null?'无定义':fmt(val))
      if(no)el.onclick=()=>goto(no)
    }
    cell('geoMinimum','最小',r.min,r.min_frame);cell('geoMaximum','最大',r.max,r.max_frame)
    if(r.metric==='dihedral')cell('geoAverage','圆均值',r.circular_mean)
    else cell('geoAverage','均值',r.mean)
    const slider=$('geoSlider')
    slider.min=r.start;slider.max=r.end
    cursor(!atomAxis&&r.source==='current'&&at()>=r.start&&at()<=r.end?at():r.start)
    slider.setAttribute('aria-label',atomAxis?'按原子次序查看 RMSF':'查看分析帧')
    $('geoChartHint').textContent=atomAxis?'横轴按选定的原子次序排列。拖动滑块查看各原子的波动。':r.source==='current'?'点击曲线或极值可跳转到对应帧。':'附件只读。点击曲线查看对应数值，不移动网页帧。'
    root.scrollTop=root.scrollHeight
  }
  function cursor(no){
    if(!chart)return
    const i=no-chart.start,v=chart.values[i],x=xPos(i)
    $('geoSlider').value=no;$('geoCursor').textContent=(chart.serials?'#'+chart.serials[i]:'第 '+no+' 帧')+' · '+fmt(v)+' '+chart.unit
    $('geoLine').setAttribute('x1',x);$('geoLine').setAttribute('x2',x)
    $('geoDot').setAttribute('cx',x);$('geoDot').setAttribute('cy',yPos(v))
  }
  async function goto(no){
    if(!chart||window.bioFlow?.busy)return
    cursor(no)
    if(!chart.serials&&chart.source==='current'&&idx===frameSlot){
      try{await window.analysisDesk.jump(no)}
      catch(e){message(e.message,true)}
    }
  }
  $('geoSlider').oninput=e=>cursor(+e.target.value)
  $('geoSlider').onchange=e=>goto(+e.target.value)
  graph.onclick=e=>{
    const rect=graph.getBoundingClientRect()
    const t=Math.max(0,Math.min(1,((e.clientX-rect.left)/rect.width*320-48)/258))
    goto(chart.start+Math.round(t*(chart.count-1)))
  }
  $('geoCSV').onclick=()=>{
    if(!chart)return
    const r=chart
    const rows=[(r.serials?'serial,':'frame,')+r.metric+'_'+(r.unit==='°'?'deg':'angstrom')+(r.reference?',reference_frame':'')]
    r.values.forEach((v,i)=>rows.push((r.serials?r.serials[i]:r.start+i)+','+v+(r.reference?','+r.reference:'')))
    saveFile(new Blob([rows.join('\n')+'\n'],{type:'text/csv'}),'BioDesk-'+r.metric+'.csv')
  }
  function plot(r){
    open(2);origin.value=r.source;bounds()
    metric.value=r.metric;manual=true;select.value=r.scope.startsWith('#')?'custom':r.scope
    if(r.scope.startsWith('#'))$('geoIds').value=r.scope
    $('geoStart').value=r.start;$('geoEnd').value=r.end;$('geoRef').value=r.reference||1
    refresh(true);updateFields();render(r)
  }
  window.addEventListener('resize',place)
  return {open,refresh,changed,removed,plot,choices}
})()
