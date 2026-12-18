// Orthographic projection of the recorded coordinates. No interpolation between snapshots.
window.mdPlayer=(()=>{
  let data=null,i=0,timer=null,yaw=.51,pitch=-.29,zoom=1,drag,center,extent,radius
  let version=0
  function context(){
    if(!data)return null
    const [step,time_ps,temperature_K,potential_kcal_mol,kinetic_kcal_mol,total_kcal_mol]=data.rows[i]
    const engine=['NAMD','OpenMM','GROMACS','CHARMM','PDB','XYZ','DCD','XTC'].includes(data.engine)?data.engine:'轨迹'
    return {engine,version,frame:data.initial?i:i+1,total:data.rows.length-Number(!!data.initial),
      initial:!!data.initial,playing:timer!==null,step,time_ps,temperature_K,potential_kcal_mol,kinetic_kcal_mol,total_kcal_mol}
  }
  const record=action=>window.deskActivity?.replay(action,context())
  const scene=$('mdScene'),finite=Number.isFinite,fmt=n=>finite(n)?n.toFixed(2):'—'
  const ps=n=>Number(n.toFixed(6))+' ps'
  const mint='#87e7d0',blue='#98c3ff'
  function canvas(el){
    const {width:w,height:h}=el.getBoundingClientRect(),r=Math.min(2,window.devicePixelRatio||1)
    if(el.width!==Math.round(w*r)||el.height!==Math.round(h*r)){el.width=Math.round(w*r);el.height=Math.round(h*r)}
    const g=el.getContext('2d')
    g.setTransform(r,0,0,r,0,0);g.clearRect(0,0,w,h)
    return [g,w,h]
  }
  const dot=document.createElement('canvas')
  dot.width=dot.height=96
  {
    const g=dot.getContext('2d'),shade=g.createRadialGradient(32,28,2,47,45,50)
    for(const [a,c] of [[0,'#f1ffff'],[.19,'#b1ebfa'],[.5,'#64bce0'],[.86,'#327ba7'],[1,'#1a4c73']])shade.addColorStop(a,c)
    g.fillStyle=shade;g.beginPath();g.arc(48,48,47,0,Math.PI*2);g.fill()
  }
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
    const [g,w,h]=canvas(scene),s=zoom*Math.min(w,h)/(extent*(data.cell?1.69:1.55)),cy=Math.cos(yaw),
      sy=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch)
    function project(x,y,z){
      const a=x*cy+z*sy,b=-x*sy+z*cy
      return [w/2+s*a,h/2-s*(y*cp-b*sp),y*sp+b*cp]
    }
    function box(front){
      if(!data.cell)return
      const corners=Array.from({length:8},(_,k)=>project(...[1,2,4].map(v=>(k&v?1:-1)*data.cell/2)))
      g.lineWidth=1;g.strokeStyle=front?'#9ddef176':'#97cde141';g.beginPath()
      corners.forEach((v,k)=>{
        for(const n of [1,2,4])if(!(k&n)){
          const u=corners[k|n]
          if((u[2]+v[2]>=0)===front){g.moveTo(v[0],v[1]);g.lineTo(u[0],u[1])}
        }
      });g.stroke()
    }
    const points=[],{coords:c,atoms:n}=data,r=Math.max(.85,radius*s)
    for(let k=i*n*3;k<(i+1)*n*3;k+=3)
      points.push(project(c[k]-center[0],c[k+1]-center[1],c[k+2]-center[2]))
    box(false)
    points.sort((a,b)=>a[2]-b[2])
    for(const [x,y,z] of points){
      g.globalAlpha=Math.max(.33,Math.min(1,.8+z*.32/extent))
      g.drawImage(dot,x-r,y-r,2*r,2*r)
    }
    g.globalAlpha=1;box(true)
  }
  const position=k=>{
    const last=data.rows.length-1
    if(!last)return .5
    if(!data.timed)return k/last
    const first=data.rows[0][1]
    return (data.rows[k][1]-first)/(data.rows[last][1]-first)
  }
  function chart(id,col,color){
    const el=$(id)
    if(!el.clientWidth)return
    const [g,w,h]=canvas(el),values=data.rows.map(r=>r[col]),actual=values.filter(finite)
    if(!actual.length)return
    if(col===2&&finite(data.target))actual.push(data.target)
    const min=Math.min(...actual),max=Math.max(...actual),unit=(max-min||Math.abs(min)*.05||1)/4
    const order=10**Math.floor(Math.log10(unit)),tick=([1,2,2.5,5,10].find(v=>v*order>=unit)||10)*order
    const lo=Math.floor(min/tick)*tick-(max===min?tick:0),hi=Math.ceil(max/tick)*tick+(max===min?tick:0)
    const left=48,right=24,width=Math.max(1,w-left-right),top=14,base=h-27
    const x=k=>left+width*position(k),y=a=>top+(base-top)*(hi-a)/(hi-lo)
    function line(a,b,c,d,stroke,dash=[]){
      g.beginPath();g.strokeStyle=stroke;g.lineWidth=1;g.setLineDash(dash);g.moveTo(a,b);g.lineTo(c,d);g.stroke();g.setLineDash([])
    }
    g.font='11px -apple-system,system-ui,sans-serif';g.textAlign='right';g.textBaseline='middle';g.fillStyle='#a1b3ca'
    for(let j=0;j<=Math.round((hi-lo)/tick);j++){
      const a=+(lo+tick*j).toPrecision(8)
      line(left,y(a),left+width,y(a),'#354055')
      g.fillText(String(a),left-7,y(a),left-7)
    }
    g.textAlign='center'
    const last=values.length-1,marks=Math.min(w<300?2:4,last)
    for(let j=0;j<=marks;j++){
      const t=marks?j/marks:.5,num=data.timed?data.rows[0][1]+t*(data.rows[last][1]-data.rows[0][1]):1+Math.round(last*t)
      g.fillText(String(+num.toPrecision(5))+(j===marks?(data.timed?' ps':' 帧'):''),left+width*t,h-9,60)
    }
    if(col===2&&finite(data.target))line(left,y(data.target),left+width,y(data.target),color+'91',[4,4])
    g.beginPath();g.strokeStyle=color;g.lineWidth=1.8;g.lineJoin='round'
    values.forEach((v,k)=>{
      if(!finite(v))return
      if(!finite(values[k-1]))g.moveTo(x(k),y(v))
      else g.lineTo(x(k),y(v))
      if(!finite(values[k-1])&&!finite(values[k+1]))g.fillRect(x(k)-1.5,y(v)-1.5,3,3)
    });g.stroke()
    if(actual.length>=values.length&&values.every(finite)){
      g.lineTo(x(last),base);g.lineTo(x(0),base);g.closePath()
      const grad=g.createLinearGradient(0,top,0,base);grad.addColorStop(0,color+'2f');grad.addColorStop(1,color+'00')
      g.fillStyle=grad;g.fill()
    }
    line(x(i),top,x(i),base,color+'aa',[4,3])
    if(finite(values[i])){
      g.fillStyle=color;g.strokeStyle='#152037';g.lineWidth=2;g.beginPath()
      g.arc(x(i),y(values[i]),4.6,0,Math.PI*2);g.fill();g.stroke()
    }
    el.onpointerdown=e=>{el.setPointerCapture(e.pointerId);seek(e)}
    el.onpointermove=e=>{if(el.hasPointerCapture(e.pointerId))seek(e)}
    function seek(e){
      const at=e.clientX-el.getBoundingClientRect().left
      let nearest=0
      for(let k=1;k<=last;k++)if(Math.abs(x(k)-at)<Math.abs(x(nearest)-at))nearest=k
      jump(nearest)
    }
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
    $('mdSeek').value=i;$('mdPrev').disabled=i===0;$('mdNext').disabled=i===last
    $('mdTime').textContent=data.timed?ps(row[1]):'第 '+(i+1)+' 帧'
    $('mdStep').textContent=finite(row[0])?'第 '+row[0].toLocaleString('en-US')+' 步':''
    $('mdFrame').textContent=data.initial&&!i?'初始结构':'第 '+(data.initial?i:i+1)+' / '+(data.initial?last:last+1)+' 帧'
    $('mdK').textContent=fmt(row[2]);$('mdE').textContent=fmt(row[+$('mdQ').value])
    draw()
  }
  function pause(){
    if(timer!==null){clearInterval(timer);record('pause')}
    timer=null;$('mdPlay').textContent='▶ 播放'
  }
  function play(){
    if(!data||data.rows.length<2)return
    pause()
    if(i===data.rows.length-1)update(0)
    record('play')
    $('mdPlay').textContent='Ⅱ 暂停'
    timer=setInterval(()=>{
      if(i===data.rows.length-1)update(0)
      else update(i+1)
      if(i===data.rows.length-1&&$('mdLoop').getAttribute('aria-pressed')!=='true')pause()
    },1000/Number($('mdSpeed').value))
  }
  function jump(k,action='frame'){pause();update(k);record(action)}
  function reset(){yaw=.51;pitch=-.29;zoom=1;render()}
  function set(d,at=d.rows.length-1){
    pause();data=d;version++
    const last=d.rows.length-1,frames=d.rows.length-Number(!!d.initial)
    $('mdEmptyReplay').hidden=true;$('mdPlayback').hidden=false
    $('mdTitle').textContent=d.title
    $('mdSummary').textContent=[d.atoms.toLocaleString('en-US')+' 个原子',frames+' 帧',d.timed?ps(d.rows[0][1])+' – '+ps(d.rows[last][1]):'按帧查看',
      d.target?'目标温度 '+d.target+' K':''].filter(Boolean).join(' · ')
    $('mdSeek').max=last;$('mdPlay').disabled=!last
    $('mdFrom').textContent=d.timed?ps(d.rows[0][1]):'1'
    $('mdTo').textContent=d.timed?ps(d.rows[last][1]):String(last+1)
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
      $(id).title=!d.pdb?'需要配套 PDB':limited?'联动限 120 帧且总坐标不超过 10 万':id==='mdToMain'?'在主视图中打开轨迹':id==='mdToCx'?'载入主视图并从当前帧打开 ChimeraX':'载入主视图并打开 VMD'
    }
    yaw=.51;pitch=-.29;zoom=1;fit();update(at)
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
  $('mdPrev').onclick=()=>jump(i-1);$('mdNext').onclick=()=>jump(i+1)
  $('mdReset').onclick=reset;$('mdQ').onchange=()=>update(i)
  $('mdLoop').onclick=e=>e.target.setAttribute('aria-pressed',String(e.target.getAttribute('aria-pressed')!=='true'))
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
    if(e.altKey||e.ctrlKey||e.metaKey||!data||!scene.clientWidth||e.target.tagName==='SELECT')return
    if(e.code==='Space'&&e.target.tagName!=='BUTTON'){e.preventDefault();$('mdPlay').click()}
    if(e.code==='ArrowRight'||e.code==='ArrowLeft'){e.preventDefault();jump(i+(e.code==='ArrowRight'?1:-1))}
  })
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()})
  new ResizeObserver(draw).observe(scene)
  return {set,pause,play,draw,jump,context,current:()=>data,index:()=>i}
})()
