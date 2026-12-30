// Mol* sphere geometry uses the coordinates of the selected frame, without interpolation.
window.mdPlayer=(()=>{
  let data=null,i=0,timer=null,yaw=.51,pitch=-.29,zoom=1,drag,center,extent,radius
  let version=0
  function context(){
    if(!data)return null
    const [step,time_ps,temperature_K,potential_kcal_mol,kinetic_kcal_mol,total_kcal_mol]=data.rows[i]
    const engine=['NAMD','OpenMM','GROMACS','CHARMM','PDB','XYZ','DCD','XTC'].includes(data.engine)?data.engine:'轨迹'
    return {engine,version,frame:data.window?data.window.first+i:data.initial?i:i+1,total:data.window?.total??(data.rows.length-Number(!!data.initial)),
      initial:!!data.initial,playing:timer!==null,step,time_ps,temperature_K,potential_kcal_mol,kinetic_kcal_mol,total_kcal_mol}
  }
  const record=action=>window.deskActivity?.replay(action,context())
  const scene=$('mdScene'),finite=Number.isFinite,fmt=n=>finite(n)?n.toFixed(2):'—'
  const ps=n=>Number(n.toFixed(6))+' ps'
  const mint='#87e7d0',blue='#98c3ff'
  let renderer
  function fit(){
    const lo=[Infinity,Infinity,Infinity],hi=lo.map(()=>-Infinity)
    const {coords,cell}=data
    for(let k=0;k<coords.length;k++){
      const a=k%3
      if(coords[k]<lo[a])lo[a]=coords[k]
      if(coords[k]>hi[a])hi[a]=coords[k]
    }
    center=lo.map((x,a)=>cell?0:(x+hi[a])/2)
    extent=cell||Math.max(1,...lo.map((x,a)=>hi[a]-x))
    radius=cell?1.29:Math.min(1.3,extent*.07,extent*.4/Math.cbrt(data.atoms))
  }
  function render(){
    if(!data||!scene.clientWidth)return
    renderer ||= window.bioTrajectoryRenderer=BioMol.player(scene)
    renderer.show({data,i,center,extent,radius,yaw,pitch,zoom})
  }
  function chart(id,col,color){
    const thermal=col===2
    window.bioCharts.plot($(id),{rows:data.rows,x:(r,k)=>data.timed?r[1]:k+(data.window?.first??1),y:col,
      index:i,color,target:thermal?data.target:null,integer:!data.timed,
      label:thermal?'温度':$('mdQ').selectedOptions[0].text,
      xUnit:data.timed?'ps':'帧',unit:thermal?'K':'kcal/mol',onPick:k=>jump(k)})
  }
  function draw(){
    if(!data||!scene.clientWidth)return
    render()
    if(data.thermal)chart('mdTC',2,mint)
    if(data.energy)chart('mdEC',+$('mdQ').value,blue)
  }
  function update(n){
    if(!data)return
    const last=data.rows.length-1
    i=Math.max(0,Math.min(last,Math.round(n)))
    const row=data.rows[i]
    const first=data.window?.first??1,number=first+i,total=data.window?.total??(last+1)
    $('mdSeek').value=i;$('mdPrev').disabled=number===1;$('mdNext').disabled=number===total
    $('mdTime').textContent=data.timed?ps(row[1]):'第 '+number+' 帧'
    $('mdStep').textContent=finite(row[0])?'第 '+row[0].toLocaleString('en-US')+' 步':''
    $('mdFrame').textContent=data.initial&&!i?'初始结构':'第 '+(data.initial?i:number)+' / '+(data.initial?last:total)+' 帧'
    $('mdK').textContent=fmt(row[2]);$('mdE').textContent=fmt(row[+$('mdQ').value])
    draw()
  }
  function pause(){
    if(timer!==null){clearInterval(timer);timer=null;record('pause')}
    $('mdPlay').textContent='▶ 播放'
  }
  function goFrame(n,play=false){
    window.bioData.seek(n,play).catch(e=>{
      if($('dataPbcResult'))$('dataPbcResult').textContent=e.message
    })
  }
  function step(delta){
    if(data?.window){
      const n=data.window.first+i+delta
      if(n>=1&&n<=data.window.total)goFrame(n)
    }else jump(i+delta)
  }
  function play(){
    if(!data||(data.window?.total??data.rows.length)<2)return
    pause()
    if(data.window?.first>1 && data.window.first+i===data.window.total)return goFrame(1,true)
    if(i===data.rows.length-1&&!(data.window?.last<data.window?.total))update(0)
    $('mdPlay').textContent='Ⅱ 暂停'
    timer=setInterval(()=>{
      if(i===data.rows.length-1&&data.window&&window.bioData?.advance(data)){pause();return}
      if(i===data.rows.length-1)update(0)
      else update(i+1)
      if(i===data.rows.length-1&&!(data.window?.last<data.window?.total)&&$('mdLoop').getAttribute('aria-pressed')!=='true')pause()
    },1000/Number($('mdSpeed').value))
    record('play')
  }
  function jump(k,action='frame'){pause();update(k);record(action)}
  function reset(){yaw=.51;pitch=-.29;zoom=1;render()}
  function set(d,at=d.rows.length-1){
    const continuing=window.bioData?.sameSource(data,d)
    pause();data=d;version++
    const last=d.rows.length-1,frames=d.rows.length-Number(!!d.initial)
    $('mdEmptyReplay').hidden=true;$('mdPlayback').hidden=false
    $('mdTitle').textContent=d.title
    $('mdSummary').textContent=[d.atoms.toLocaleString('en-US')+' 个原子',(d.window?.total??frames)+' 帧',d.timed?ps(d.rows[0][1])+' – '+ps(d.rows[last][1]):'按帧查看',
      d.target?'目标温度 '+d.target+' K':''].filter(Boolean).join(' · ')
    $('mdSeek').max=last
    $('mdSeek').disabled=!last
    const single=(d.window?.total??(last+1))<2
    for(const id of ['mdPlay','mdLoop','mdSpeed'])$(id).disabled=single
    $('mdFrom').textContent=d.timed?ps(d.rows[0][1]):String(d.window?.first??1)
    $('mdTo').textContent=d.timed?ps(d.rows[last][1]):String(d.window?.last??(last+1))
    $('mdThermal').hidden=!d.thermal;$('mdEnergy').hidden=!d.energy;$('mdNoMetrics').hidden=d.energy||d.thermal
    const temps=d.rows.slice(d.initial?1:0).map(r=>r[2]).filter(finite)
    $('mdAverage').textContent=temps.length?'平均 '+fmt(temps.reduce((a,b)=>a+b)/temps.length)+' K':''
    for(const option of $('mdQ').options)option.disabled=!d.rows.some(r=>finite(r[+option.value]))
    $('mdQ').value=[...$('mdQ').options].find(o=>!o.disabled)?.value||'5'
    $('mdCaption').textContent=[d.warning,d.initial?'第 0 步为初始结构，均温按之后的采样计算。':'',
      d.cell?'按周期边界显示，球体大小仅用于观察。':'球体显示原子位置，未绘制化学键。',
      !d.pdb?'载入主视图或桌面需配套 PDB。':'','空格播放或暂停，方向键逐帧查看。'].filter(Boolean).join(' ')
    const limited=last>=120||d.rows.length*d.atoms>100000
    for(const id of ['mdToMain','mdToVmd','mdToCx']){
      $(id).disabled=!d.pdb||limited
      $(id).title=!d.pdb?'需要配套 PDB':limited?'主视图最多载入 120 帧且总坐标不超过 10 万':id==='mdToMain'?'在主视图中打开轨迹':id==='mdToCx'?'载入主视图并从当前帧打开 ChimeraX':'载入主视图并打开 VMD'
    }
    if(!continuing){yaw=.51;pitch=-.29;zoom=1}
    fit();update(at)
    record('load')
  }
  function extreme(col,dir){
    let best=-1
    data.rows.forEach((r,k)=>{if(finite(r[col])&&(best<0||dir*(r[col]-data.rows[best][col])>0))best=k})
    if(best>=0)jump(best,col===2?'peak':'low')
  }
  $('mdPeak').onclick=()=>extreme(2,1);$('mdLow').onclick=()=>extreme(+$('mdQ').value,-1)
  $('mdPlay').onclick=()=>timer===null?play():pause()
  $('mdSeek').oninput=e=>jump(+e.target.value)
  $('mdPrev').onclick=()=>step(-1);$('mdNext').onclick=()=>step(1)
  $('mdReset').onclick=reset;$('mdQ').onchange=()=>update(i)
  $('mdLoop').onclick=e=>e.currentTarget.setAttribute('aria-pressed',String(e.currentTarget.getAttribute('aria-pressed')!=='true'))
  $('mdSpeed').onchange=()=>{if(timer!==null)play()}
  scene.onpointerdown=e=>{scene.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,yaw,pitch]}
  scene.onpointermove=e=>{
    if(drag&&scene.hasPointerCapture(e.pointerId)){
      yaw=drag[2]+(e.clientX-drag[0])*.009;pitch=drag[3]+(e.clientY-drag[1])*.009;render()
    }
  }
  scene.onlostpointercapture=()=>drag=null
  scene.addEventListener('wheel',e=>{
    e.preventDefault();zoom=Math.max(.45,Math.min(5,zoom*Math.exp(-e.deltaY*.0015)));render()
  },{passive:false})
  $('mdStudio').addEventListener('keydown',e=>{
    if(e.altKey||e.ctrlKey||e.metaKey||!data||!scene.clientWidth||['SELECT','INPUT'].includes(e.target.tagName))return
    if(e.code==='Space'&&e.target.tagName!=='BUTTON'){e.preventDefault();$('mdPlay').click()}
    if(e.code==='ArrowRight'||e.code==='ArrowLeft'){e.preventDefault();step(e.code==='ArrowRight'?1:-1)}
  })
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()})
  new ResizeObserver(draw).observe(scene)
  return {set,pause,play,draw,jump,context,current:()=>data,index:()=>i}
})()
