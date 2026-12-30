import {mountComparisonPanel} from './reference_panel'
import {mountSkillProfiles} from './skill_profiles'
import {restoreDisplayDepth} from './camera_depth'
// The two viewports share the same offline Mol* Canvas3D implementation.
// This module never contacts a structure server. Coordinates stay in Å.
import {Canvas3D,Canvas3DContext} from 'molstar/lib/mol-canvas3d/canvas3d'
import {AssetManager} from 'molstar/lib/mol-util/assets'
import {Vec3,Quat} from 'molstar/lib/mol-math/linear-algebra'
import {getSurface,drawScale} from './cx_client'
import {createStateViewer,mountBookmarks} from './state_tree'
import {mountLanguage,translateLabel} from './i18n'
import {Shape} from 'molstar/lib/mol-model/shape'
import {ShapeRepresentation} from 'molstar/lib/mol-repr/shape/representation'
import {Lines} from 'molstar/lib/mol-geo/geometry/lines/lines'
import {LinesBuilder} from 'molstar/lib/mol-geo/geometry/lines/lines-builder'
import {Spheres} from 'molstar/lib/mol-geo/geometry/spheres/spheres'
import {SpheresBuilder} from 'molstar/lib/mol-geo/geometry/spheres/spheres-builder'
import {MVSData} from 'molstar/lib/extensions/mvs/mvs-data'
import {zipSync,unzipSync,strToU8,strFromU8} from 'fflate'

const xyz=p=>[p.x,p.y,p.z]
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
function cif(points,label='BioDesk'){
  const entry=qval(label.replace(/[\r\n'"]/g,' ').trim()||'BioDesk')
  const rows=['data_BioDesk\n_entry.id '+entry+'\n#\nloop_']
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
function viewport(canvas,bg,host){
  const assets=new AssetManager()
  let tree
  const context=Canvas3DContext.fromCanvas(canvas,assets,{preserveDrawingBuffer:true,handleResize:()=>tree?.resize()})
  if(host)tree=createStateViewer(host,context)
  const gl=tree?tree.gl:Canvas3D.create(context)
  // Only the separate trajectory player needs a fixed orthographic camera.
  if(!tree)gl.setProps({camera:{manualReset:true,mode:'orthographic',helper:{axes:{name:'off',params:{}}}},
    cameraFog:{name:'off',params:{}},renderer:{backgroundColor:bg},cameraResetDurationMs:0})
  function size(){
    if(tree)return tree.resize()
    const w=Math.round(canvas.clientWidth*context.webgl.pixelRatio),h=Math.round(canvas.clientHeight*context.webgl.pixelRatio)
    if(!w||!h)return false
    if(w!==canvas.width||h!==canvas.height){canvas.width=w;canvas.height=h;gl.handleResize()}
    return true
  }
  function draw(view,radius){
    if(!size())return false
    const target=flip(view.slice(0,3)),q=Quat.invert(Quat(),view.slice(4))
    // Shared views round quaternion components. Restore unit length before
    // rotating, otherwise importing the same pose changes the zoom and sends
    // a spurious local edit back to the other window.
    Quat.normalize(q,q)
    const vec=v=>Vec3.transformQuat(Vec3(),v,q)
    const aspect=canvas.clientWidth/Math.max(1,canvas.clientHeight)
    const distance=(150-view[3])/Math.min(1,aspect)*Math.tan(Math.PI/8)/Math.tan(gl.camera.state.fov/2)
    const position=Vec3.add(Vec3(),target,vec([0,0,distance]))
    const up=vec([0,1,0])
    gl.commit(true)
    // BioDesk bookmarks and explicit zoom/rotate commands use an eight-value
    // view. Leave projection, FOV, fog and all native camera settings intact.
    if(gl.camera.transition.inTransition)gl.camera.transition.finish(gl.camera.getSnapshot())
    gl.camera.setState({position,target,up,radius,radiusMax:Math.max(radius*2,1)},0)
    gl.requestDraw()
    if(!tree)gl.tick(performance.now(),{isSynchronous:true,updateControls:false})
    return true
  }
  return {gl,context,tree,draw}
}
function primary(host){
  const canvas=document.createElement('canvas'),notes=document.createElement('canvas')
  canvas.className='bd-molecule';notes.className='bd-notes'
  // InputObserver observes the canvas parent from creation. Keep it stable
  // inside the native viewport along with the BioDesk annotation overlay.
  const drawing=document.createElement('div')
  drawing.style.cssText='position:absolute;inset:0'
  drawing.append(canvas,notes)
  const {gl,context,tree,draw}=viewport(canvas,0xfcfbf9,host)
  let view=[0,0,0,0,0,0,0,1],radius=100,lo=1,hi=1e8,queuedView=false
  let main=null,points=[],styles=[],pending=false,task=null,error=null,dirty=false
  let label='BioDesk',version=0,force=false,look=false,outlineWidth=1,applyAppearance=false,surface=false,baseStyle={}
  let cxSurface,loadedCif,request,shownMesh,surfaceError
  const meshes=new Map()
  let controls=Promise.resolve()
  const surfaceEvent=(detail={})=>host.dispatchEvent(new CustomEvent('biodesk-cx-surface',{detail}))
  function cancelSurface(){
    if(request){request.controller.abort();request=null;surfaceEvent()}
  }
  host.addEventListener('biodesk-preset',({detail})=>{
    look=detail.lit
    if(!detail.primary)return
    cancelSurface()
    cxSurface=shownMesh=undefined
    surface=detail.type==='molecular-surface'
    surfaceEvent()
  })
  let tags=[],lines=[],hadNotes=false
  function renderNotes(){
    if(hadNotes!==api.hasNotes){
      hadNotes=api.hasNotes
      host.dispatchEvent(new Event('biodesk-annotations'))
    }
    if(notes.width!==canvas.width||notes.height!==canvas.height){notes.width=canvas.width;notes.height=canvas.height}
    const g=notes.getContext('2d')
    g.clearRect(0,0,notes.width,notes.height)
    const status=tree.status()
    if(shownMesh?.mode==='esp'&&status.mainType==='chimerax-surface')drawScale(g,context.webgl.pixelRatio)
    if((!tags.length&&!lines.length)||!status.visible||!tree.mainVisible())return
    const pose=tree.mainMatrix(version),matrix=tree.mainRotation()
    const at=p=>{
      const world=xyz(p)
      if(pose)Vec3.transformMat4(world,world,pose)
      if(matrix)Vec3.transformMat4(world,world,matrix)
      const [x,y,z,w]=gl.camera.project([0,0,0,0],world)
      return w>0&&z>=0&&z<=1?[x,canvas.height-y]:null
    }
    const r=context.webgl.pixelRatio
    for(const l of lines){
      const start=at(l.start),end=at(l.end)
      if(!start||!end)continue
      g.beginPath();g.moveTo(...start);g.lineTo(...end)
      g.setLineDash([6*r,4*r]);g.strokeStyle='#da9020';g.lineWidth=3*r;g.stroke()
    }
    for(const t of tags){
      const projected=at(t.position)
      if(!projected)continue
      const [x,y]=projected
      g.font=(t.fontSize||14)*r+'px system-ui';g.textAlign='center'
      const w=g.measureText(t.text).width+14*r
      g.fillStyle='#423975';g.fillRect(x-w/2,y-16*r,w,23*r);g.fillStyle='white';g.fillText(t.text,x,y)
    }
  }
  gl.didDraw.subscribe(()=>{if((tags.length||lines.length)&&tree.mainRotation())renderNotes()})
  const illustrated=()=>!!(look&&!surface&&baseStyle.sphere&&!baseStyle.stick)
  function redraw(){
    gl.requestDraw()
    renderNotes()
  }
  // A load can precede React mounting, or coincide with a scene/bookmark
  // restore. Apply the final requested pose after Mol* has framed the model.
  function flushView(){
    if(queuedView&&draw(view,radius))queuedView=false
  }
  function changed(){
    queuedView=true
    if(!task)flushView()
    api.viewChangeCallback?.(view.slice())
    window.dispatchEvent(new Event('biodesk-state'))
  }
  // Native atom focus changes both the pivot and clipping radius. A manual
  // clipping adjustment changes only the radius and should survive zooming.
  let focusDistance
  gl.camera.stateChanged.subscribe(patch=>{
    if(patch.radius===undefined)return
    focusDistance=patch.position&&patch.target&&patch.radius<gl.boundingSphereVisible.radius
      ?Vec3.distance(patch.position,patch.target):undefined
  })
  function nativeCamera(snapshot){
    if(queuedView||!canvas.clientHeight)return
    const {position,target,up,fov}=snapshot
    if(focusDistance&&!gl.camera.transition.inTransition&&Vec3.distance(position,target)>focusDistance*1.01){
      focusDistance=undefined
      restoreDisplayDepth(gl)
      radius=gl.camera.state.radius
    }
    const z=Vec3.normalize(Vec3(),Vec3.sub(Vec3(),position,target))
    const x=Vec3.normalize(Vec3(),Vec3.cross(Vec3(),up,z))
    const y=Vec3.cross(Vec3(),z,x)
    const q=Quat.invert(Quat(),Quat.fromBasis(Quat(),x,y,z))
    const distance=Vec3.distance(position,target)*Math.min(1,canvas.clientWidth/canvas.clientHeight)
      *Math.tan(fov/2)/Math.tan(Math.PI/8)
    if(!Number.isFinite(distance)||distance<=0)return
    // Clipping updates also emit camera.changed. Rebuilding a quaternion from
    // its basis can round its last bit, making identical saved poses look edited.
    const next=[...flip(target),150-distance,...q]
    if(next.every((n,i)=>Math.abs(n-view[i])<(i<4?1e-12:1e-6))){
      renderNotes()
      return
    }
    view=next
    renderNotes()
    api.viewChangeCallback?.(view.slice())
    window.dispatchEvent(new Event('biodesk-state'))
  }
  tree.bind(redraw)
  function layers(){
    const groups=new Map()
    const kind=s=>s.cartoon?'cartoon':s.stick?'ball':s.line?'line':s.sphere?s.sphere.scale<.6?'spot':'space':null
    const base=kind(baseStyle)
    const primaryColor=(baseStyle.cartoon||baseStyle.stick||baseStyle.line||baseStyle.sphere)?.color
    for(let i=0;i<styles.length;i++){
      const s=styles[i]||{},type=kind(s)
      if(!type)continue
      const localSphere=surface&&type==='space'&&s.sphere.local
      const key=type===base&&!localSphere?'main':type
      const name=surface&&type==='space'&&key==='main'?'surface':type
      let g=groups.get(key)
      if(!g){
        g={key,name,ids:new Set(),colors:new Map(),base:key==='main'?primaryColor:undefined}
        groups.set(key,g)
      }
      g.ids.add(i)
      const color=(s.cartoon||s.stick||s.line||s.sphere).color
      if(typeof color==='string')g.colors.set(i,color)
    }
    return [...groups.values()]
  }
  async function refresh(){
    const mode=cxSurface
    let mesh,failure
    if(mode){
      const text=cif(points)
      if(loadedCif!==text){meshes.clear();loadedCif=text}
      mesh=meshes.get(mode)
      if(!mesh){
        const job=request={mode,controller:new AbortController()}
        surfaceEvent({busy:mode})
        try{
          mesh=await getSurface(text,mode,job.controller.signal)
          if(job!==request||mode!==cxSurface)return
          if(text!==cif(points)){pending=true;return}
          if(mesh.vertices.buffer.byteLength>32*1024**2)meshes.clear()
          meshes.set(mode,mesh)
        }catch(e){
          if(job!==request||mode!==cxSurface)return
          failure=e
          cxSurface=undefined
          force=true
        }finally{
          if(job===request)request=null
        }
      }
    }
    const data={text:cif(points,label),label,version,layers:layers(),force,look,applyAppearance,outlineWidth,illustrated:illustrated(),cxMesh:mesh}
    force=false;applyAppearance=false
    try{
      await tree.update(data)
    }catch(e){
      if(!mesh||cxSurface!==mode){surfaceEvent();throw e}
      failure=Error('ChimeraX 未返回有效的表面网格。')
      cxSurface=mesh=undefined
      await tree.update({...data,force:true,cxMesh:undefined})
    }
    shownMesh=mesh
    if(!pending)flushView()
    if(data.force||data.applyAppearance){
      gl.commit(true)
      restoreDisplayDepth(gl)
      radius=gl.camera.state.radius||radius
    }
    redraw()
    error=null
    surfaceError=failure
    if(failure||mode)surfaceEvent({error:failure?.message,mode:mesh?.mode})
    else surfaceEvent()
    delete host.dataset.renderError
  }
  function schedule(){
    if(request&&request.mode!==cxSurface)cancelSurface()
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
    async ready(){
      await tree.ready
      if(tree.pendingOrbit())await tree.pendingOrbit()
      while(task)await task
      if(error)throw error
      if(surfaceError){const problem=surfaceError;surfaceError=undefined;throw problem}
      flushView()
      tree.drawNow()
      renderNotes()
    },
    getCanvas:()=>canvas,capture(){
      flushView()
      tree.drawNow()
      renderNotes()
      const out=document.createElement('canvas')
      out.width=canvas.width;out.height=canvas.height
      const g=out.getContext('2d');g.drawImage(canvas,0,0);g.drawImage(notes,0,0)
      return out
    },
    dragVector(center,dx,dy){
      const [x,y,z]=gl.camera.project([0,0,0,0],center)
      const end=gl.camera.unproject(Vec3(),[x+dx*canvas.width/canvas.clientWidth,y-dy*canvas.height/canvas.clientHeight,z])
      return [0,1,2].map(i=>end[i]-center[i])
    },
    getView:()=>view.slice(),
    setView(a){view=a.slice(0,8);changed()},
    setZoomLimits(a,b){lo=a;hi=b},
    setViewChangeCallback(fn){api.viewChangeCallback=fn},
    setBackgroundColor(color){gl.setProps({renderer:{backgroundColor:color}});redraw()},
    resize(){tree.resize();redraw()},
    zoom(f){view[3]=150-Math.min(hi,Math.max(lo,(150-view[3])/f));changed()},
    zoomTo(sel){
      const list=sel?.index?.length?sel.index.map(i=>points[i]):points
      const center=[0,0,0]
      for(const a of list)xyz(a).forEach((x,i)=>center[i]+=x/list.length)
      const dist=(p,c)=>Math.hypot(p.x-c[0],p.y-c[1],p.z-c[2])
      const d=list.reduce((n,a)=>Math.max(n,dist(a,center)),3.2)
      radius=points.reduce((n,a)=>Math.max(n,dist(a,center)),10)*1.7
      // Include an atom's van der Waals radius when framing small structures.
      const fit=(d+1.85)*2.81
      const matrix=tree.mainMatrix(version)
      if(matrix)Vec3.transformMat4(center,center,matrix)
      view.splice(0,4,...flip(center),150-Math.min(hi,Math.max(lo,fit)))
      changed()
    },
    rotate(deg,axis){const a=typeof axis==='string'?axisVec[axis]:Array.isArray(axis)?axis:xyz(axis);view.splice(4,4,...mult(angle(a,deg),view.slice(4)));changed()},
    spin(axis,speed=.6){
      // Convert degrees per 32 ms to native trackball rotations per second.
      const animate=axis?{name:'spin',params:{axis:flip(axisVec[axis]||axisVec.y),speed:speed*1000/(360*32)}}:{name:'off',params:{}}
      gl.setProps({trackball:{animate}})
      gl.requestDraw()
    },
    addModel(data,format){
      // Retain the legacy file readers only for PDB/SDF/MOL2/XYZ compatibility.
      const m=new window.$3Dmol.GLModel(0,{})
      if(data)m.addMolData(data,format,{})
      return m
    },
    removeModel(m){if(m===main)main=null},
    use(m,name='BioDesk',sameAtoms=false,input){
      if(!sameAtoms)tree.useInput(input)
      main=m;points=m.selectedAtoms({});styles=new Array(points.length);dirty=true
      label=name
      cancelSurface()
      if(!sameAtoms){version++;surface=false;look=false;outlineWidth=1;meshes.clear();loadedCif=undefined}
      // Do not launch a new process for each frame in trajectory playback.
      if(sameAtoms&&cxSurface)force=true
      cxSurface=undefined
    },
    selectNative:ids=>tree.select(ids,version),nativeSelection:tree.selection,addReference:tree.addReference,
    setStructureTarget:tree.setStructureTarget,onStructureTarget:tree.onStructureTarget,
    referenceState:tree.referenceState,
    renameStructure:tree.renameStructure,structureRef:tree.structureRef,
    inputName:tree.inputName,restoreInputName:tree.restoreInputName,
    referenceCameraTarget:()=>Array.from(gl.camera.state.target),
    controlStructure(target,action,args=[]){
      // Serialise rapid drag increments so both moves use the committed pose.
      const source=version,values=Array.isArray(args)?args.slice():args
      const task=controls.then(async()=>{
        await api.ready()
        if(source!==version)throw Error('已切换文件，请重新选择目标。')
        const next=await tree.controlStructure(target,action,values)
        tree.drawNow()
        if(gl.camera.state.radius>0)radius=gl.camera.state.radius
        renderNotes()
        return next
      })
      controls=task.catch(()=>{})
      return task
    },
    mountViewer:node=>tree.mountViewer(node,nativeCamera),
    get fullViewer(){return tree.mounted},
    watchTree:tree.watchTree,treeStatus:tree.status,showTree:tree.show,openTab:tree.openTab,tabVisible:tree.tabVisible,showVolseg:tree.showVolseg,
    captureState:tree.captureState,
    async restoreState(display){
      const complete=await tree.restoreState(display)
      redraw()
      return complete
    },
    annotations:()=>({
      labels:tags.map(t=>[t.text,xyz(t.position),t.fontSize||14]),
      lines:lines.map(l=>[xyz(l.start),xyz(l.end)])
    }),
    async clearTree(){await api.ready();await tree.clear();redraw()},
    restoreTree(){
      // Restore a deleted representation in its existing component when
      // possible. Reopen the file only if its structure was removed too.
      if(tree.status().count)force=true
      else version++
      dirty=true;api.render()
    },
    setQuickStyle(){force=true;surface=false;cxSurface=undefined;dirty=true},
    setOutlineWidth(value){
      const outline=gl.props.postprocessing.outline
      if(outline.name!=='on'||![1,2,3,4].includes(value))return
      outlineWidth=value
      gl.setProps({postprocessing:{outline:{name:'on',params:{...outline.params,scale:value}}}})
      window.dispatchEvent(new Event('biodesk-state'))
    },
    setAppearance(options){
      look=options?.illustrative===true
      outlineWidth=[1,2,3,4].includes(options?.outlineWidth)?options.outlineWidth:1
      surface=options?.surface===true
      cxSurface=surface&&!look&&['plain','esp'].includes(options?.cxSurface)?options.cxSurface:undefined
      // Repeated clicks also relight representations added in the state tree.
      applyAppearance=true
      dirty=true
    },
    get hasNotes(){return tags.length>0||lines.length>0},
    get appearance(){return {illustrative:look,surface,outlineWidth,...(cxSurface?{cxSurface}:{})}},

    setStyle(sel,style){
      if(sel.index)for(const i of sel.index)styles[i]=style
      else {
        baseStyle=style
        if(!style.sphere||style.stick){surface=false;cxSurface=undefined}
        styles.fill(style)
      }
      dirty=true
    },
    render(){if(dirty){dirty=false;schedule()}else redraw()},
    addLabel(text,opt){const l={text,...opt};tags.push(l);return l},
    addLine(opt){lines.push(opt);return opt},
    addCylinder(opt){return api.addLine(opt)},
    removeAllLabels(){tags=[]},
    removeAllShapes(){lines=[]},
    removeShape(l){lines=lines.filter(x=>x!==l)},
    removeLabel(l){tags=tags.filter(x=>x!==l)},
    scene:()=>({text:cif(points),layers:layers(),camera:gl.camera.getSnapshot()}),
    get count(){return tree.status().count},
    get representations(){return tree.status().representations}
  }
  gl.resized.subscribe(()=>{
    if(!task&&queuedView)flushView()
    renderNotes()
  })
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
window.BioMol={primary,mountComparisonPanel,mountBookmarks,mountLanguage,mountSkillProfiles,translateLabel,player,cif,MVSData,zipSync,unzipSync,strToU8,strFromU8,rainbow}
