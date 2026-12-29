// Numerical geometry shared by the viewer, attachment reader and offline replay.
// Coordinates are in Å. Frames and serials exposed by the API are one-based.
window.bioMath=(()=>{
  const fail=s=>{throw Error(s)}
  const axes=['x','y','z']
  const labels={distance:'两点距离',angle:'三点夹角',dihedral:'有向二面角',x:'X 坐标',y:'Y 坐标',z:'Z 坐标',
    center_x:'几何中心 X',center_y:'几何中心 Y',center_z:'几何中心 Z',rg:'等权回转半径',
    raw_rmsd:'未叠合 RMSD',rmsd:'刚体叠合 RMSD'}
  const precision=n=>+n.toFixed(6)
  const display=p=>'('+p.map(precision).join(', ')+')'
  const finite=n=>Number.isFinite(n)&&Math.abs(n)<=1e9
  const number=s=>{
    if(typeof s!=='string'||!/^[-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?$/.test(s.trim())||!finite(+s))
      fail('坐标缺失、无效或超出可用范围。')
    return +s
  }
  function integer(s){
    if(!/^\d+$/.test(s)||!Number.isSafeInteger(+s)||+s<1)fail('编号、帧号和数量须为正整数。')
    return +s
  }
  function verify(points){
    if(!points.length||points.some(p=>p.length!==3||!p.every(finite)))fail('坐标无效或超出可用范围。')
  }
  const xyz=a=>[a.x,a.y,a.z]
  function dataset(atoms,frames,format){
    if(!frames.length||frames.length>120||!atoms.length||atoms.length*frames.length>100000)
      fail('必须有坐标，且最多 120 帧、共 10 万个原子坐标。')
    const byId=new Map()
    atoms.forEach(({serial},i)=>{
      if(!Number.isSafeInteger(serial)||serial<=0||byId.has(serial))fail('原子序号重复或无效，无法唯一匹配。')
      byId.set(serial,i)
    })
    for(const points of frames){
      if(points.length!==atoms.length)fail('轨迹各帧原子数量不一致。')
      verify(points)
    }
    return {atoms,frames,format,byId}
  }

  // Strict readers never infer missing coordinates or match a changing atom order.
  function parseXYZ(text){
    const lines=text.replace(/^\uFEFF/,'').split(/\r?\n/),frames=[],blocks=[]
    let atoms=[],pos=0
    while(pos<lines.length){
      if(!lines[pos].trim()){pos++;continue}
      const start=pos,n=integer(lines[pos++].trim())
      if(n>100000||frames.length>=120||n*(frames.length+1)>100000)fail('XYZ 最多 120 帧、共 10 万个原子坐标。')
      if(frames.length&&n!==atoms.length)fail('XYZ 的帧间原子数量不一致。')
      pos++ // comment line, possibly empty
      const points=[]
      for(let i=0;i<n;i++){
        const fields=(lines[pos++]||'').trim().split(/\s+/)
        if(fields.length<4||!/^[A-Za-z0-9_+-]{1,12}$/.test(fields[0]))fail('XYZ 数据行不完整或标记无效。')
        const label=fields[0]
        if(!frames.length)atoms.push({serial:i+1,element:label,atom:label})
        else if(atoms[i].element!==label)fail('XYZ 的帧间标记顺序不一致。')
        points.push(fields.slice(1,4).map(number))
      }
      blocks.push(lines.slice(start,pos).join('\n')+'\n')
      frames.push(points)
    }
    return {...dataset(atoms,frames,'xyz'),blocks}
  }
  function parsePDB(text){
    const atoms=[],frames=[],blocks=[]
    let points=[],body=[],model=false,hasModels=false
    function finish(){
      if(!points.length)fail('PDB 有空帧。')
      if(points.length!==atoms.length)fail('PDB 帧间原子数量不一致。')
      if(frames.length>=120||(frames.length+1)*points.length>100000)fail('PDB 轨迹超过网页预览上限。')
      frames.push(points);blocks.push(body.join('\n')+'\n')
      body=[];points=[]
    }
    for(const line of text.split(/\r?\n/)){
      if(/^MODEL\b/.test(line)){
        if(model||points.length)fail('PDB 帧边界不完整。')
        model=hasModels=true
      }else if(/^ENDMDL\b/.test(line)){
        if(hasModels&&!model)fail('PDB 帧边界重复。')
        finish();model=false
      }else if(/^(ATOM  |HETATM)/.test(line)){
        if(hasModels&&!model)fail('PDB 原子记录在帧范围外。')
        const serial=integer(line.slice(6,11).trim()),atom=line.slice(12,16).trim()
        const identity=line.slice(0,27)+line.slice(76,78).trim()
        if(!frames.length)atoms.push({serial,identity,atom,chain:line.slice(21,22).trim(),
          element:line.slice(76,78).trim()||atom.replace(/[^A-Za-z]/g,'')[0]||'X'})
        else if(atoms[points.length]?.identity!==identity)fail('PDB 帧间原子身份或顺序不一致。')
        points.push([30,38,46].map(k=>number(line.slice(k,k+8))))
        body.push(line)
      }else if(/^(?:TER\b|CONECT)/.test(line))body.push(line)
    }
    if(model)fail('PDB 最后一帧缺少 ENDMDL。')
    if(points.length)finish()
    return {...dataset(atoms,frames,'pdb'),blocks}
  }
  function parseCard(text){
    const rows=text.split(/\r?\n/).map(s=>s.trim()).filter(l=>l&&!l.startsWith('*'))
    const n=integer((rows.shift()||'').split(/\s+/)[0])
    if(rows.length!==n)fail('CRD 原子数量与声明不一致。')
    const atoms=[],points=[]
    for(const row of rows){
      const a=row.split(/\s+/)
      if(a.length<9)fail('CRD 坐标行不完整。')
      atoms.push({serial:integer(a[0]),atom:a[3],chain:a[7]})
      points.push(a.slice(4,7).map(number))
    }
    return dataset(atoms,[points],'crd')
  }
  function parse(name,text){
    const ext=name.toLowerCase().split('.').pop()
    if(ext==='xyz')return parseXYZ(text)
    if(ext==='pdb'||ext==='ent')return parsePDB(text)
    if(ext==='crd')return parseCard(text)
    fail('坐标附件仅支持 PDB、XYZ 和 CRD。')
  }
  function index(data,id){
    if(!data.byId.has(id))fail('没有原子 #'+id+'，请核对文件和编号。')
    return data.byId.get(id)
  }
  function atomSerial(text){
    const digits=text.startsWith('#')?text.slice(1):text
    if(!digits||[...digits].some(c=>c<'0'||c>'9')||!Number.isSafeInteger(+digits)||+digits<1)
      fail('原子序号须为正整数。')
    return +digits
  }
  function indices(data,key,resolve){
    if(typeof key!=='string'||!key.trim())fail('请指定范围或原子序号。')
    let ids
    if(key==='all')ids=data.atoms.map((_,i)=>i)
    else if(key.startsWith('#'))
      ids=key.replaceAll('，',',').split(',').map(part=>index(data,atomSerial(part.trim())))
    else if(resolve)ids=resolve(key)
    else fail('附件需指定 all 或该文件中的原子序号，例如 #1,#2。')
    if(!ids?.length||ids.some(i=>!Number.isInteger(i)||!data.atoms[i]))fail('范围为空或索引已失效。')
    if(new Set(ids).size!==ids.length)fail('原子序号不能重复。')
    return ids
  }
  function frameAt(data,no){
    if(!Number.isInteger(no)||no<1||no>data.frames.length)fail('帧号须为 1 至 '+data.frames.length+' 的整数。')
    return data.frames[no-1]
  }
  const plus=(a,b)=>a.map((n,i)=>n+b[i])
  const sub=(a,b)=>a.map((n,i)=>n-b[i])
  const scale=(a,k)=>a.map(n=>k*n)
  const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
  const norm=a=>Math.hypot(...a)
  function unit(a){
    const n=norm(a)
    if(n<1e-12)fail('向量长度为零或点共线，方向或角度无定义。')
    return scale(a,1/n)
  }
  function center(points){
    if(!points.length)fail('没有可计算的点。')
    const sum=[0,0,0]
    for(const p of points)for(let i=0;i<3;i++)sum[i]+=p[i]
    return scale(sum,1/points.length)
  }
  function triple(text){
    const a=String(text).replaceAll('，',',').split(',')
    if(a.length!==3)fail('请按 x,y,z 给出三个数。')
    return a.map(part=>{
      const value=part.trim()
      if(!value||[...value].some(c=>!'0123456789.+-eE'.includes(c))||!finite(+value))
        fail('坐标缺失、无效或超出可用范围。')
      return +value
    })
  }
  function rotation(axis,degrees,pivot,points,selected,data){
    if(!Number.isFinite(degrees)||Math.abs(degrees)>360000)fail('旋转角度无效或过大。')
    const k=axes.indexOf(String(axis).toLowerCase())
    const u=unit(k<0?triple(axis):axes.map((_,i)=>+(i===k)))
    const c=pivot==='center'?center(selected):pivot==='origin'?[0,0,0]:
      typeof pivot==='string'&&pivot.startsWith('#')?points[index(data,atomSerial(pivot))]:triple(pivot)
    const theta=(degrees%360)*Math.PI/180,cos=Math.cos(theta),sin=Math.sin(theta)
    return p=>{
      const r=sub(p,c)
      return plus(c,plus(plus(scale(r,cos),scale(cross(u,r),sin)),scale(u,dot(u,r)*(1-cos))))
    }
  }
  function editor(source){
    // Copy on write. All selected frames must validate before a commit is visible.
    const data={...source,frames:source.frames.slice()},undo=[]
    let edits=0
    function change(tool,ids,params,frame,range){
      if(!ids.length)fail('请先选择要变换的原子。')
      frameAt(data,frame)
      if(!['current','all'].includes(range))fail('帧范围仅支持 current 或 all。')
      if(!['rotate','translate','center_coordinates','align_coordinates'].includes(tool))fail('未知变换。')
      if(['translate','center_coordinates'].includes(tool)&&(params.length!==3||!params.every(finite)))
        fail('需要三个有限数值，单位 Å。')
      const ref=tool==='align_coordinates'?frameAt(data,params[0]):null
      const selected=range==='all'?data.frames.map((_,i)=>i):[frame-1]
      const changes=selected.map(i=>{
        const before=data.frames[i],after=before.slice()
        const points=ids.map(id=>before[id])
        let move
        if(tool==='rotate')move=rotation(...params,before,points,data)
        else if(ref){
          const alignment=fit(points,ids.map(id=>ref[id]),true)
          move=before===ref?p=>p:alignment
        }else{
          const delta=tool==='translate'?params:sub(params,center(points))
          move=p=>plus(p,delta)
        }
        for(const id of ids)after[id]=move(before[id])
        verify(after)
        return {i,before,after}
      })
      undo.push(changes.map(({i,before})=>({i,before})))
      if(undo.length>12)undo.shift()
      for(const {i,after} of changes)data.frames[i]=after
      edits++
      return selected.length
    }
    function rollback(){
      if(!undo.length)fail('没有可撤销的坐标变换。')
      for(const {i,before} of undo.pop())data.frames[i]=before
      edits--
    }
    function reset(){
      data.frames=source.frames.slice()
      edits=undo.length=0
    }
    function restore(frames){
      if(!Array.isArray(frames)||frames.length!==source.frames.length)fail('共享坐标的帧数不一致。')
      for(const frame of frames){
        if(!Array.isArray(frame)||frame.length!==source.atoms.length)fail('共享坐标的原子数不一致。')
        verify(frame)
      }
      reset();undo.push(data.frames.map((before,i)=>({i,before})))
      data.frames=frames;edits=1
    }
    return {data,change,rollback,reset,restore,get edits(){return edits},get depth(){return undo.length}}
  }

  // Horn's proper-rotation fit. Jacobi diagonalization also handles rotations
  // through 180 degrees where a single-start power iteration can miss a mode.
  function fit(mobile,reference,requireUnique=false){
    const p=center(mobile),q=center(reference),S=Array.from({length:3},()=>[0,0,0])
    for(let i=0;i<mobile.length;i++){
      const a=sub(mobile[i],p),b=sub(reference[i],q)
      for(let j=0;j<3;j++)for(let k=0;k<3;k++)S[j][k]+=a[j]*b[k]
    }
    const [[xx,xy,xz],[yx,yy,yz],[zx,zy,zz]]=S
    const H=[[xx+yy+zz,yz-zy,zx-xz,xy-yx],[yz-zy,xx-yy-zz,xy+yx,xz+zx],
      [zx-xz,xy+yx,-xx+yy-zz,yz+zy],[xy-yx,xz+zx,yz+zy,-xx-yy+zz]]
    const V=H.map((row,i)=>row.map((_,j)=>+(i===j)))
    const tol=Math.max(...H.flat().map(Math.abs))*1e-14
    for(let it=0;it<80;it++){
      let a=0,b=1
      for(let j=0;j<4;j++)for(let k=j+1;k<4;k++)if(Math.abs(H[j][k])>Math.abs(H[a][b])){a=j;b=k}
      if(Math.abs(H[a][b])<=tol)break
      const theta=Math.atan2(2*H[a][b],H[b][b]-H[a][a])/2,c=Math.cos(theta),s=Math.sin(theta)
      const rotate=(x,y)=>[x*c-y*s,x*s+y*c]
      for(const M of [H,V])for(const row of M)[row[a],row[b]]=rotate(row[a],row[b])
      for(let j=0;j<4;j++)[H[a][j],H[b][j]]=rotate(H[a][j],H[b][j])
    }
    const k=[0,1,2,3].reduce((i,j)=>H[i][i]>=H[j][j]?i:j)
    // Distances can still be measured when the optimal orientation is
    // ambiguous. Refuse to edit coordinates or map fluctuations in that case.
    if(requireUnique&&(mobile.length<3||[0,1,2,3].some(j=>j!==k&&H[k][k]-H[j][j]<=tol*100)))
      fail('叠合方向不唯一，请选择至少 3 个不共线的原子。')
    const [w,...u]=V.map(row=>row[k])
    return point=>{
      const a=sub(point,p),t=scale(cross(u,a),2)
      return plus(q,plus(a,plus(scale(t,w),cross(u,t))))
    }
  }

  function fittedRmsd(mobile,reference){
    const move=fit(mobile,reference)
    let sum=0
    for(let i=0;i<mobile.length;i++){
      const d=sub(move(mobile[i]),reference[i])
      sum+=dot(d,d)
    }
    return Math.sqrt(sum/mobile.length)
  }

  function fluctuations(data,ids,start,end,ref){
    if(end===0)end=data.frames.length
    frameAt(data,start);frameAt(data,end)
    if(start>=end)fail('RMSF 需要至少两个连续帧。')
    const reference=ref===0?null:frameAt(data,ref)
    const target=reference&&ids.map(i=>reference[i])
    const mean=ids.map(()=>[0,0,0]),sums=ids.map(()=>0)
    // Online vector variance about each atom's own temporal mean.
    for(let no=start;no<=end;no++){
      const frame=frameAt(data,no),count=no-start+1
      let move
      if(target){
        try{move=fit(ids.map(i=>frame[i]),target,true)}
        catch(e){fail('第 '+no+' 帧 · '+e.message)}
      }
      for(let j=0;j<ids.length;j++){
        let p=frame[ids[j]]
        if(move)p=move(p)
        const delta=sub(p,mean[j])
        mean[j]=plus(mean[j],scale(delta,1/count))
        sums[j]+=dot(delta,sub(p,mean[j]))
      }
    }
    const frames=end-start+1
    const atoms=ids.map((id,i)=>({serial:data.atoms[id].serial,value:precision(Math.sqrt(Math.max(0,sums[i]/frames)))}))
    let min=atoms[0],max=atoms[0],sum=0
    for(const a of atoms){
      if(a.value<min.value)min=a
      if(a.value>max.value)max=a
      sum+=a.value
    }
    return {metric:target?'rmsf':'raw_rmsf',unit:'Å',start,end,frames,reference:ref,aligned:!!target,
      count:atoms.length,atoms,mean:precision(sum/atoms.length),min:min.value,max:max.value,min_serial:min.serial,max_serial:max.serial}
  }

  function measure(metric,points,reference){
    if(!Object.hasOwn(labels,metric)||!points.length)fail('请指定可用的几何指标及非空范围。')
    const count=({distance:2,angle:3,dihedral:4,x:1,y:1,z:1})[metric]
    if(count&&points.length!==count)fail(labels[metric]+'需要按顺序指定 '+count+' 个不同的原子。')
    const [a,b,c,d]=points
    if(metric==='distance')return norm(sub(a,b))
    if(metric==='angle'){
      const u=unit(sub(a,b)),v=unit(sub(c,b))
      return Math.atan2(norm(cross(u,v)),dot(u,v))*180/Math.PI
    }
    if(metric==='dihedral'){
      const axis=unit(sub(c,b)),first=sub(a,b),last=sub(d,c)
      const v=unit(sub(first,scale(axis,dot(first,axis))))
      const w=unit(sub(last,scale(axis,dot(last,axis))))
      return Math.atan2(dot(cross(axis,v),w),dot(v,w))*180/Math.PI
    }
    if(axes.includes(metric))return a[axes.indexOf(metric)]
    if(metric.startsWith('center_'))return center(points)[axes.indexOf(metric.at(-1))]
    if(metric==='rg'){
      const mid=center(points)
      return Math.sqrt(points.reduce((sum,p)=>{const r=sub(p,mid);return sum+dot(r,r)},0)/points.length)
    }
    if(!reference||reference.length!==points.length)fail('参考帧缺失或原子不匹配。')
    if(metric==='rmsd')return fittedRmsd(points,reference)
    return Math.sqrt(points.reduce((sum,p,i)=>{const d=sub(p,reference[i]);return sum+dot(d,d)},0)/points.length)
  }
  const unitOf=metric=>metric==='angle'||metric==='dihedral'?'°':'Å'
  function series(data,metric,ids,start,end,ref){
    if(end===0)end=data.frames.length
    frameAt(data,start);frameAt(data,end)
    if(start>end)fail('起始帧不能大于终止帧。')
    const relative=metric==='rmsd'||metric==='raw_rmsd'
    const reference=relative?frameAt(data,ref):null
    const values=[]
    let low=0,high=0
    for(let no=start;no<=end;no++){
      const frame=frameAt(data,no)
      let value
      try{value=measure(metric,ids.map(i=>frame[i]),reference&&ids.map(i=>reference[i]))}
      catch(e){fail('第 '+no+' 帧 · '+e.message)}
      if(!Number.isFinite(value))fail('几何计算未得到有限数值。')
      values.push(precision(value))
      const k=values.length-1
      if(values[k]<values[low])low=k
      if(values[k]>values[high])high=k
    }
    const result={metric,unit:unitOf(metric),atoms:ids.length,start,end,count:values.length,
      ...(relative?{reference:ref,aligned:metric==='rmsd'}:{}),
      first:values[0],last:values.at(-1),min:values[low],min_frame:start+low,max:values[high],max_frame:start+high,
      mean:precision(values.reduce((a,b)=>a+b,0)/values.length),values}
    if(metric==='dihedral'){
      const radians=values.map(n=>n*Math.PI/180)
      const sin=radians.reduce((s,n)=>s+Math.sin(n),0),cos=radians.reduce((s,n)=>s+Math.cos(n),0)
      result.circular_mean=Math.hypot(sin,cos)<1e-12?null:precision(Math.atan2(sin,cos)*180/Math.PI)
      delete result.mean
    }
    return result
  }
  function summary(result){
    const r=result,value=n=>n+' '+r.unit
    const metric=labels[r.metric]+(r.reference?'（参考第 '+r.reference+' 帧）':'')
    const average=r.metric==='dihedral'?(r.circular_mean==null?'圆均值无定义':'圆均值 '+value(r.circular_mean)):'均值 '+value(r.mean)
    return r.count===1?metric+' · 第 '+r.start+' 帧 '+value(r.first):
      metric+' · 第 '+r.start+'–'+r.end+' 帧　最小 '+value(r.min)+'（第 '+r.min_frame+' 帧），最大 '+value(r.max)+'（第 '+r.max_frame+' 帧），'+average
  }
  function toXYZ(data){
    return data.frames.map((f,no)=>[String(f.length),'BioDesk frame '+(no+1)+' [angstrom]',
      ...f.map((p,i)=>(data.atoms[i].element||'X')+' '+p.map(precision).join(' '))].join('\n')+'\n').join('')
  }
  function toPDB(data,originals){
    const field=n=>{
      const s=n.toFixed(3)
      if(s.length>8)fail('坐标超出 PDB 定宽字段，请导出 XYZ。')
      return s.padStart(8)
    }
    if(originals.length!==data.frames.length)fail('原始 PDB 帧数与预览不一致。')
    return data.frames.map((f,i)=>{
      const written=new Set(),multi=data.frames.length>1
      const lines=originals[i].split(/\r?\n/).filter(l=>l&&!/^(?:MODEL\b|ENDMDL\b|END\s*$|ANISOU)/.test(l))
      const body=lines.map(l=>{
        if(!/^(ATOM  |HETATM)/.test(l))return l
        const id=integer(l.slice(6,11).trim())
        if(!data.byId.has(id))return l
        if(written.has(id))fail('PDB 原子序号重复，无法导出。')
        written.add(id)
        return l.slice(0,30)+f[index(data,id)].map(field).join('')+l.slice(54)
      })
      if(written.size!==data.atoms.length)fail('无法将全部预览原子匹配到原始 PDB。')
      if(multi)body.unshift('MODEL     '+String(i+1).padStart(4))
      if(multi)body.push('ENDMDL')
      return body.join('\n')
    }).join('\n')+'\nEND\n'
  }
  // Legacy interfaces use scalar results rounded to three decimals.
  const classic={
    vmd:['frames','span_last_angstrom','first_to_last_dx_angstrom','distance','peak_x_frame','rightmost_marker','frame_xyz'],
    pymol:['atom_xyz','atom_pair_distance','preview_translate','pdb_distance'],
    charmm:['atom_count','x_at_index','y_at_index','z_at_index','max_x_index','centroid_x_angstrom','centroid_y_angstrom','centroid_z_angstrom','card_distance']
  }
  function legacy(data,tool,[source,a,b,c],active=1){
    const frames=data.frames,atoms=data.atoms
    const coord=(id,no=active)=>frameAt(data,no)[index(data,id)]
    const scalar=(value,label,unit='')=>{
      const result=Math.abs(value*16)%4===1?Math.trunc(value*1000)/1000:+value.toFixed(3)
      return {ok:true,result,text:source+' · '+label+' '+result+(unit?' '+unit:'')}
    }
    function pair(p,q,no){
      if(p===q)fail('请选择两个不同的原子。')
      return scalar(norm(sub(coord(p,no),coord(q,no))),'第 '+no+' 帧 #'+p+' 与 #'+q+' 间距','Å')
    }
    switch(tool){
      case 'frames':return scalar(frames.length,'帧数')
      case 'atom_count':return scalar(atoms.length,'原子数')
      case 'card_distance':
      case 'atom_pair_distance':return pair(a,b,active)
      case 'pdb_distance':return pair(a,b,c)
      case 'span_last_angstrom':
      case 'distance':
        if(atoms.length<2)fail('该文件没有两个原子。')
        return pair(atoms[0].serial,atoms[1].serial,tool==='distance'?a:frames.length)
      case 'first_to_last_dx_angstrom':
        return scalar(frames.at(-1)[0][0]-frames[0][0][0],'首个原子 X 末减首','Å')
      case 'peak_x_frame':{
        const i=index(data,a)
        const peak=frames.reduce((k,frame,j)=>frame[i][0]>frames[k][i][0]?j:k,0)
        return scalar(peak+1,'#'+a+' 的 X 最大值所在帧')
      }
      case 'max_x_index':
      case 'rightmost_marker':{
        const points=frameAt(data,tool==='max_x_index'?1:a)
        const k=points.reduce((k,p,j)=>p[0]>points[k][0]?j:k,0)
        return scalar(atoms[k].serial,'X 最大的原子序号')
      }
      case 'x_at_index':case 'y_at_index':case 'z_at_index':
        return scalar(coord(a)[axes.indexOf(tool[0])],'#'+a+' '+tool[0].toUpperCase(),'Å')
      case 'centroid_x_angstrom':case 'centroid_y_angstrom':case 'centroid_z_angstrom':
        return scalar(center(frames[0])[axes.indexOf(tool[9])],'几何中心 '+tool[9].toUpperCase(),'Å')
      case 'atom_xyz':case 'preview_translate':case 'frame_xyz':{
        const no=tool==='frame_xyz'?a:active,id=tool==='frame_xyz'?b:a
        const p=coord(id,no).slice()
        if(tool==='preview_translate'){
          const i=axes.indexOf(String(b).toLowerCase())
          if(i<0||!finite(c))fail('请指定 x、y 或 z 轴和有限位移。')
          p[i]+=c;verify([p])
        }
        return {ok:true,result:p.map(precision),text:source+' · 第 '+no+' 帧 #'+id+' '+display(p)+' Å'+(tool==='preview_translate'?'（试算，未改动坐标）':'')}
      }
      default:fail('未知几何操作。')
    }
  }
  return {parse,dataset,xyz,index,indices,frameAt,editor,precision,center,display,labels,measure,unitOf,series,fluctuations,summary,toXYZ,toPDB,classic,legacy}
})()
