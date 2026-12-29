// The two viewports share the same offline Mol* Canvas3D implementation.
// This module never contacts a structure server. Coordinates stay in Å.
import {Canvas3D,Canvas3DContext} from 'molstar/lib/mol-canvas3d/canvas3d'
import {AssetManager} from 'molstar/lib/mol-util/assets'
import {Vec2,Vec3,Quat} from 'molstar/lib/mol-math/linear-algebra'
import {Structure,StructureElement} from 'molstar/lib/mol-model/structure'
import {OrderedSet} from 'molstar/lib/mol-data/int'
import {CIF} from 'molstar/lib/mol-io/reader/cif'
import {trajectoryFromMmCIF} from 'molstar/lib/mol-model-formats/structure/mmcif'
import {CartoonRepresentationProvider as cartoon} from 'molstar/lib/mol-repr/structure/representation/cartoon'
import {BallAndStickRepresentationProvider as ball} from 'molstar/lib/mol-repr/structure/representation/ball-and-stick'
import {SpacefillRepresentationProvider as space} from 'molstar/lib/mol-repr/structure/representation/spacefill'
import {LineRepresentationProvider as line} from 'molstar/lib/mol-repr/structure/representation/line'
import {Shape} from 'molstar/lib/mol-model/shape'
import {ShapeRepresentation} from 'molstar/lib/mol-repr/shape/representation'
import {Lines} from 'molstar/lib/mol-geo/geometry/lines/lines'
import {LinesBuilder} from 'molstar/lib/mol-geo/geometry/lines/lines-builder'
import {Spheres} from 'molstar/lib/mol-geo/geometry/spheres/spheres'
import {SpheresBuilder} from 'molstar/lib/mol-geo/geometry/spheres/spheres-builder'
import {ColorTheme} from 'molstar/lib/mol-theme/color'
import {SizeTheme} from 'molstar/lib/mol-theme/size'
import {Theme} from 'molstar/lib/mol-theme/theme'
import {RuntimeContext} from 'molstar/lib/mol-task'
import {MVSData} from 'molstar/lib/extensions/mvs/mvs-data'
import {zipSync,unzipSync,strToU8,strFromU8} from 'fflate'

const themes={colorThemeRegistry:ColorTheme.createRegistry(),sizeThemeRegistry:SizeTheme.createRegistry()}
const providers={cartoon,ball,space,line}
const xyz=p=>[p.x,p.y,p.z]
const hex=c=>parseInt(c.slice(1),16)
const flip=a=>a.map(n=>-n)
const angle=(axis,degrees)=>Quat.setAxisAngle(Quat(),axis,degrees*Math.PI/180)
const axisVec={x:[1,0,0],y:[0,1,0],z:[0,0,1]}
const mult=(a,b)=>Quat.normalize(Quat(),Quat.multiply(Quat(),a,b))
const qval=(v,d='.')=>{
  const s=String(v??'').trim()
  if(!s)return d
  if(/[\r\n]/.test(s)||s.includes("'")&&s.includes('"'))throw Error('无法编码原子标识')
  return s.includes("'")?'"'+s+'"':"'"+s+"'"
}
// Re-index the exported atom_site table in display order. Keep both label and
// author identifiers. Source serials are explicitly stored in the scene manifest.
function cif(points){
  const rows=['data_BioDesk\n#\nloop_']
  for(const column of 'group_PDB id type_symbol label_atom_id label_alt_id label_comp_id label_asym_id label_entity_id label_seq_id pdbx_PDB_ins_code Cartn_x Cartn_y Cartn_z occupancy B_iso_or_equiv auth_seq_id auth_comp_id auth_asym_id auth_atom_id pdbx_PDB_model_num'.split(' '))rows.push('_atom_site.'+column)
  const chains=new Map(),residues=new Map()
  for(const [i,a] of points.entries()){
    const s=a.site||{},poly=!a.hetflag,chain=s.labelChain||a.chain||'A',res=s.labelComp||a.resn||'UNK'
    const an=s.labelAtom||a.atom||a.elem||'C',asym=poly?chain:chain+'_'+res
    if(!chains.has(asym))chains.set(asym,chains.size+1)
    const rid=JSON.stringify([chain,a.resi,a.icode])
    if(!residues.has(rid))residues.set(rid,residues.size+1)
    rows.push([poly?'ATOM':'HETATM',i+1,qval(a.elem,'C'),qval(an),qval(a.altLoc),qval(res),
      qval(asym),chains.get(asym),poly?qval(s.labelSeq||residues.get(rid)):'.',qval(a.icode,'?'),
      ...xyz(a),1,Number(a.b)||0,qval(s.authSeq||a.resi||i+1),qval(a.resn||res),
      qval(a.chain||chain),qval(a.atom||an),1].join(' '))
  }
  return rows.join('\n')+'\n#\n'
}
async function structure(text){
  const read=await CIF.parse(text).run()
  if(read.isError)throw Error(read.toString())
  const t=await trajectoryFromMmCIF(read.result.blocks[0]).run()
  return Structure.ofModel(t.representative)
}
function source(u,e){return u.model.atomicHierarchy.atomSourceIndex.value(e)}
function subset(root,ids){
  if(!ids)return root
  const elements=[]
  for(const unit of root.units){
    const indices=[]
    unit.elements.forEach((e,k)=>{if(ids.has(source(unit,e)))indices.push(k)})
    if(indices.length)elements.push({unit,indices:OrderedSet.ofSortedArray(Int32Array.from(indices))})
  }
  return StructureElement.Loci.toStructure(StructureElement.Loci(root,elements))
}
function viewport(canvas,bg){
  const assets=new AssetManager()
  const context=Canvas3DContext.fromCanvas(canvas,assets,{preserveDrawingBuffer:true})
  const gl=Canvas3D.create(context)
  gl.setProps({camera:{manualReset:true,mode:'orthographic'},cameraFog:{name:'off',params:{}},
    renderer:{backgroundColor:bg},cameraResetDurationMs:0})
  function size(){
    const w=Math.round(canvas.clientWidth*context.webgl.pixelRatio),h=Math.round(canvas.clientHeight*context.webgl.pixelRatio)
    if(!w||!h)return false
    if(w!==canvas.width||h!==canvas.height){canvas.width=w;canvas.height=h;gl.handleResize()}
    return true
  }
  function draw(view,radius){
    if(!size())return
    const target=flip(view.slice(0,3)),q=Quat.invert(Quat(),view.slice(4))
    const vec=v=>Vec3.transformQuat(Vec3(),v,q)
    const aspect=canvas.clientWidth/Math.max(1,canvas.clientHeight)
    const distance=(150-view[3])/Math.min(1,aspect)
    const position=Vec3.add(Vec3(),target,vec([0,0,distance]))
    const up=vec([0,1,0])
    gl.commit(true)
    gl.camera.setState({position,target,up,radius,radiusMax:Math.max(radius*2,1),fov:Math.PI/4,mode:'orthographic'},0)
    gl.requestDraw()
    gl.tick(performance.now(),{isSynchronous:true,updateControls:false})
  }
  return {gl,context,assets,draw,size}
}
function primary(host){
  const canvas=document.createElement('canvas'),notes=document.createElement('canvas')
  canvas.className='bd-molecule';notes.className='bd-notes'
  host.append(canvas,notes)
  const {gl,context,assets,draw}=viewport(canvas,0xfbfaf9)
  let view=[0,0,0,0,0,0,0,1],radius=100,lo=1,hi=1e8,spinId=null
  let main=null,points=[],styles=[],cache=null,pending=false,task=null,error=null,active=[],dirty=false
  let clickable,hover,leave,timer,drag
  let tags=[],lines=[]
  function renderNotes(){
    if(notes.width!==canvas.width||notes.height!==canvas.height){notes.width=canvas.width;notes.height=canvas.height}
    const g=notes.getContext('2d')
    g.clearRect(0,0,notes.width,notes.height)
    if(!tags.length&&!lines.length)return
    const at=p=>{const [x,y]=gl.camera.project(Vec3(),xyz(p));return [x,canvas.height-y]}
    const r=context.webgl.pixelRatio
    for(const l of lines){
      g.beginPath();g.moveTo(...at(l.start));g.lineTo(...at(l.end))
      g.setLineDash([6*r,4*r]);g.strokeStyle='#da9020';g.lineWidth=3*r;g.stroke()
    }
    for(const t of tags){
      const [x,y]=at(t.position)
      g.font=(t.fontSize||14)*r+'px system-ui';g.textAlign='center'
      const w=g.measureText(t.text).width+14*r
      g.fillStyle='#423975';g.fillRect(x-w/2,y-16*r,w,23*r);g.fillStyle='white';g.fillText(t.text,x,y)
    }
  }
  function redraw(){
    draw(view,radius)
    renderNotes()
  }
  function changed(){
    redraw()
    api.viewChangeCallback?.(view.slice())
    window.dispatchEvent(new Event('biodesk-state'))
  }
  function layers(){
    const groups=new Map()
    function add(name,i,style){
      const g=groups.get(name)||{name,ids:new Set(),colors:new Map()}
      g.ids.add(i)
      if(typeof style.color==='string')g.colors.set(i,style.color)
      groups.set(name,g)
    }
    for(let i=0;i<styles.length;i++){
      const s=styles[i]||{}
      if(s.cartoon)add('cartoon',i,s.cartoon)
      if(s.stick)add('ball',i,s.stick)
      else if(s.line)add('line',i,s.line)
      else if(s.sphere)add(s.sphere.scale&&s.sphere.scale<.6?'spot':'space',i,s.sphere)
    }
    return [...groups.values()]
  }
  async function refresh(){
    const text=cif(points),items=layers()
    if(!cache||cache.text!==text)cache={text,root:await structure(text)}
    const {root}=cache
    const next=[]
    for(const item of items){
      const {name,ids,colors}=item
      const sub=subset(root,ids.size===root.elementCount?null:ids)
      const prov=providers[name]||space
      if(!sub.elementCount)continue
      const rep=prov.factory({webgl:context.webgl,...themes},prov.getParams)
      if(prov.ensureCustomProperties)await prov.ensureCustomProperties.attach({runtime:RuntimeContext.Synchronous,assetManager:assets},sub)
      const theme=Theme.create(themes,{structure:sub},{colorTheme:prov.defaultColorTheme,sizeTheme:prov.defaultSizeTheme})
      const base=theme.color
      theme.color={...base,granularity:'group',color(loc,secondary){
        const atom=loc.kind==='bond-location'?source(loc.aUnit,loc.aUnit.elements[loc.aIndex]):loc.unit?source(loc.unit,loc.element):-1
        const color=colors.get(atom)
        if(color==='spectrum')return hex(rainbow(atom,root.elementCount))
        return color?hex(color):base.color(loc,secondary)
      }}
      rep.setTheme(theme)
      await rep.createOrUpdate({...prov.defaultValues,...(name==='spot'?{sizeFactor:.34}:{}),quality:'auto'},sub).run()
      next.push(rep)
    }
    for(const old of active){gl.remove(old);old.destroy()}
    active=next
    for(const rep of active)gl.add(rep)
    redraw()
    error=null
  }
  function schedule(){
    pending=true
    if(task)return
    task=Promise.resolve().then(async()=>{
      while(pending){
        pending=false
        try{await refresh()}catch(e){error=e;console.error('Mol*',e);host.dataset.renderError=String(e)}
      }
    }).finally(()=>{task=null;if(pending)schedule()})
  }
  const api={
    engine:'Mol*',CAMERA_Z:150,
    async ready(){while(task)await task;if(error)throw error},
    getCanvas:()=>canvas,capture(){
      redraw()
      const out=document.createElement('canvas')
      out.width=canvas.width;out.height=canvas.height
      const g=out.getContext('2d');g.drawImage(canvas,0,0);g.drawImage(notes,0,0)
      return out
    },
    getView:()=>view.slice(),
    setView(a){view=a.slice(0,8);changed()},
    setZoomLimits(a,b){lo=a;hi=b},
    setViewChangeCallback(fn){api.viewChangeCallback=fn},
    setBackgroundColor(color){gl.setProps({renderer:{backgroundColor:color}});redraw()},
    resize:redraw,
    zoom(f){view[3]=150-Math.min(hi,Math.max(lo,(150-view[3])/f));changed()},
    zoomTo(sel){
      const list=sel?.index?.length?sel.index.map(i=>points[i]):points
      const center=[0,0,0]
      for(const a of list)xyz(a).forEach((x,i)=>center[i]+=x/list.length)
      const dist=(p,c)=>Math.hypot(p.x-c[0],p.y-c[1],p.z-c[2])
      const d=list.reduce((n,a)=>Math.max(n,dist(a,center)),3.2)
      radius=points.reduce((n,a)=>Math.max(n,dist(a,center)),10)*1.7
      const fit=d*2.81
      view.splice(0,4,...flip(center),150-Math.min(hi,Math.max(lo,fit)))
      changed()
    },
    rotate(deg,axis){const a=typeof axis==='string'?axisVec[axis]:Array.isArray(axis)?axis:xyz(axis);view.splice(4,4,...mult(angle(a,deg),view.slice(4)));changed()},
    spin(axis,speed){clearInterval(spinId);if(axis)spinId=setInterval(()=>api.rotate(speed,axis),32)},
    addModel(data,format){
      // Retain the legacy file readers only for PDB/SDF/MOL2/XYZ compatibility.
      const m=new window.$3Dmol.GLModel(0,{})
      if(data)m.addMolData(data,format,{})
      return m
    },
    removeModel(m){if(m===main)main=null},
    use(m){main=m;points=m.selectedAtoms({});styles=new Array(points.length);dirty=true},
    setStyle(sel,style){
      if(sel.index)for(const i of sel.index)styles[i]=style
      else styles.fill(style)
      dirty=true
    },
    render(){if(dirty){dirty=false;schedule()}else redraw()},
    setClickable(sel,on,fn){clickable=fn},
    setHoverDuration(){},
    setHoverable(sel,on,fn,end){hover=fn;leave=end},
    addLabel(text,opt){const l={text,...opt};tags.push(l);return l},
    addLine(opt){lines.push(opt);return opt},
    addCylinder(opt){return api.addLine(opt)},
    removeAllLabels(){tags=[]},
    removeAllShapes(){lines=[]},
    removeShape(l){lines=lines.filter(x=>x!==l)},
    removeLabel(l){tags=tags.filter(x=>x!==l)},
    scene:()=>({text:cif(points),layers:layers(),camera:gl.camera.getSnapshot()}),
    get count(){return cache?.root.elementCount||0},
    get representations(){return active.length}
  }
  function find(e){
    const rect=canvas.getBoundingClientRect()
    const p=gl.identify(Vec2.create(e.clientX-rect.left,e.clientY-rect.top))
    if(!p)return
    const {loci}=gl.getLoci(p.id)
    if(loci.kind==='bond-loci'){
      const b=loci.bonds[0]
      if(b)return points[source(b.aUnit,b.aUnit.elements[b.aIndex])]
    }
    if(!StructureElement.Loci.is(loci))return
    const loc=StructureElement.Loci.getFirstLocation(loci)
    if(loc)return points[source(loc.unit,loc.element)]
  }
  const touches=new Map()
  let span=0
  function separation(){
    const [a,b]=[...touches.values()]
    return Math.hypot(a[0]-b[0],a[1]-b[1])
  }
  host.addEventListener('pointerdown',e=>{
    clearTimeout(timer)
    if(e.pointerType==='touch'){
      touches.set(e.pointerId,[e.clientX,e.clientY])
      if(touches.size>=2){span=separation();drag=null;return}
    }
    host.setPointerCapture(e.pointerId)
    drag=[e.clientX,e.clientY,view.slice(),e.button]
  })
  host.addEventListener('pointermove',e=>{
    clearTimeout(timer)
    if(touches.has(e.pointerId)){
      touches.set(e.pointerId,[e.clientX,e.clientY])
      if(touches.size>=2){
        const next=separation()
        if(span>0&&next>0)api.zoom(next/span)
        span=next
        return
      }
    }
    if(!drag){timer=setTimeout(()=>{const a=find(e);if(a)hover?.(a,api,e);else leave?.()},105);return}
    const [x,y,start,button]=drag,dx=e.clientX-x,dy=e.clientY-y
    if(button===2)return
    if(button===1||e.ctrlKey||e.shiftKey){
      const scale=(150-start[3])*.828/Math.max(Math.min(host.clientWidth,host.clientHeight),1)
      const delta=Vec3.transformQuat(Vec3(),[dx*scale,-dy*scale,0],Quat.invert(Quat(),start.slice(4)))
      view.splice(0,3,...delta.map((n,i)=>start[i]+n))
    }else view.splice(4,4,...mult(mult(angle(axisVec.y,dx*.5),angle(axisVec.x,dy*.5)),start.slice(4)))
    changed()
  })
  host.addEventListener('pointerup',e=>{
    touches.delete(e.pointerId)
    const last=drag;drag=null
    if(last&&Math.hypot(e.clientX-last[0],e.clientY-last[1])<3){
      const a=find(e)
      if(a)clickable?.(a,api,e)
    }
  })
  host.addEventListener('pointercancel',e=>{drag=null;touches.delete(e.pointerId)})
  host.addEventListener('pointerleave',()=>clearTimeout(timer))
  new ResizeObserver(redraw).observe(host)
  return api
}
function rainbow(i,n){
  const t=i/Math.max(n,1)
  const part=x=>Math.round(120+100*Math.cos(2*Math.PI*(t*.8+x))).toString(16).padStart(2,'0')
  return '#'+part(.33)+part(.66)+part(0)
}
function player(canvas){
  const {gl,draw}=viewport(canvas,0x101828)
  const repr=ShapeRepresentation((ctx,{coords,n,offset,radius},props,prior)=>{
    const builder=SpheresBuilder.create(n,1024,prior?.geometry)
    for(let j=0,k=offset;j<n;j++,k+=3)builder.add(coords[k],coords[k+1],coords[k+2],j)
    return Shape.create('Trajectory',{offset},builder.getSpheres(),()=>0x68bfdd,()=>radius,id=>'#'+(id+1))
  },Spheres.Utils)
  const cage=ShapeRepresentation((ctx,corners,props,prior)=>{
    const builder=LinesBuilder.create(12,12,prior?.geometry)
    corners.forEach((point,k)=>{
      for(const step of [1,2,4])if(!(k&step))builder.addVec(point,corners[k+step],0)
    })
    return Shape.create('Periodic box',{},builder.getLines(),()=>0x729fb9,()=>1,()=>'周期盒')
  },Lines.Utils)
  function unitCell(data,index){
    const d=data.cell
    const cell=data.boxes?.[index]||(d?[d,d,d,90,90,90]:null)
    if(!cell||cell.length!==6||cell.some(n=>!Number.isFinite(n)||n<=0))return
    const [a,b,c]=cell
    const [alpha,beta,gamma]=cell.slice(3).map(n=>n*Math.PI/180)
    const sin=Math.sin(gamma)
    if(Math.abs(sin)<1e-8)return
    const x=c*Math.cos(beta),y=c*(Math.cos(alpha)-Math.cos(beta)*Math.cos(gamma))/sin
    const z2=c*c-x*x-y*y
    if(z2<=0)return
    const basis=[[a,0,0],[b*Math.cos(gamma),b*sin,0],[x,y,Math.sqrt(z2)]]
    // Centered simulation examples have a known origin. For imported boxes
    // use the conventional fractional corner at zero without wrapping atoms.
    return Array.from({length:8},(_,k)=>basis.reduce((p,v,j)=>
      Vec3.scaleAndAdd(p,p,v,Number(!!(k&(1<<j)))-(d ? .5 : 0)),Vec3()))
  }
  let task,queue,frame=-1,boxVisible=false
  async function run(){
    while(queue){
      const {data,i,center,radius,extent,yaw,pitch,zoom}=queue;queue=null
      const n=data.atoms
      await repr.createOrUpdate({sizeFactor:1},{coords:data.coords,n,offset:i*n*3,radius}).run()
      gl.add(repr)
      const corners=unitCell(data,i)
      if(corners){
        await cage.createOrUpdate({sizeFactor:1.25,alpha:.62},corners).run()
        gl.add(cage);boxVisible=true
      }else if(boxVisible){gl.remove(cage);boxVisible=false}
      const q=mult(angle(axisVec.x,pitch*180/Math.PI),angle(axisVec.y,yaw*180/Math.PI))
      draw([...flip(center),150-extent*1.9/zoom,...q],extent*3)
      frame=i
      canvas.dataset.frame=String(i)
    }
  }
  return {engine:'Mol*',get frame(){return frame},ready:()=>task,show(options){
    queue=options
    if(!task)task=run().finally(()=>task=null)
  }}
}
window.BioMol={primary,player,cif,MVSData,zipSync,unzipSync,strToU8,strFromU8,rainbow}
