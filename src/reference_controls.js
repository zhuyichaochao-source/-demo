// Each comparison offset is a Mol* decorator above the visual components.
// Keep source coordinates and any previous native alignment untouched.
import {createTargetMotion} from './target_motion'
import {createTargetSpin} from './target_spin'
import {setPose,restoreDisplayDepth} from './camera_depth'
import {structureName,checkName,bindSnapshotNames} from './structure_names'
import {displayStatus,targetDisplay} from './target_display'
import {StateTree} from 'molstar/lib/mol-state'
import {StateTransforms} from 'molstar/lib/mol-plugin-state/transforms'
import {PluginStateObject as SO} from 'molstar/lib/mol-plugin-state/objects'
import {Mat4,Vec3} from 'molstar/lib/mol-math/linear-algebra'

const offsetTag='biodesk-reference-offset'
const transform=StateTransforms.Model.TransformStructureConformation
const moved=delta=>Mat4.fromTranslation(Mat4(),delta)

export function referenceControls(plugin,getMain,getOpeningRaw,invalidate,onPreset){
  const state=plugin.state.data,gl=plugin.canvas3d
  const hierarchy=plugin.managers.structure.hierarchy
  const motion=createTargetMotion(plugin),spin=createTargetSpin(plugin)
  const ids=new Map()
  // The file selector owns the input's identity across frame changes and
  // reloads. Additional structures have distinct cells even for identical files.
  const aliases=new WeakMap(),originalLabels=new WeakMap()
  let input={}
  function useInput(key){
    input=key||{}
    if(inputName()){
      try{checkName(inputName(),rows().filter(r=>r.info.id!=='main').map(r=>r.info.name))}
      catch{aliases.delete(input)}
    }
  }
  function inputName(){return aliases.get(input)||''}
  function nameKey(s){return s.cell.transform.ref===mainRef()?input:s.cell}
  function syncLabel(s,alias){
    // The tree collapses decorator chains. Label the visible leaf, not the
    // hidden source structure or the original model/filename.
    const ref=leaf(s.cell.transform.ref),cell=state.cells.get(ref)
    const obj=cell?.obj
    if(!obj)return
    if(alias&&!originalLabels.has(obj))originalLabels.set(obj,obj.label)
    if(!originalLabels.has(obj))return
    const label=alias||originalLabels.get(obj)
    if(!alias)originalLabels.delete(obj)
    if(obj.label===label)return
    obj.label=label
    state.events.cell.stateUpdated.next({state,ref,cell})
  }
  let index=0
  const mainRef=()=>getMain()?.sourceStructure.ref
  const leaf=ref=>state.cells.has(ref)?StateTree.getDecoratorRoot(state.tree,ref):undefined
  function displacement(ref){
    let node=state.tree.transforms.get(leaf(ref))
    while(node&&node.ref!==ref){
      if(node.transformer===transform&&node.tags?.includes(offsetTag)){
        const t=node.params?.transform
        if(t?.name==='matrix'&&!t.params.transpose){
          // A turn around a non-zero pivot also has a translation column.
          // Report displacement of the structure center, not that column.
          const matrix=t.params.data
          const origin=state.cells.get(node.parent)?.obj?.data?.boundary?.sphere?.center
          if(!origin)break
          const center=Vec3.transformMat4(Vec3(),origin,matrix)
          return {offset:Array.from(Vec3.sub(Vec3(),center,origin)),node,matrix,center}
        }
      }
      node=state.tree.transforms.get(node.parent)
    }
    return {offset:[0,0,0]}
  }
  function visible(ref){
    let shown=false
    StateTree.doPreOrder(state.tree,state.tree.transforms.get(ref),null,t=>{
      const cell=state.cells.get(t.ref)
      if(!cell?.state.isHidden&&SO.Molecule.Structure.Representation3D.is(cell?.obj))shown=true
      return !shown
    })
    return shown
  }
  function rows(){
    const result=[]
    for(const ref of ids.keys())if(!state.cells.has(ref))ids.delete(ref)
    for(const s of hierarchy.current.structures){
      const ref=s.cell.transform.ref
      // Opening a large main file spans several Mol* commits. Notifications
      // between those commits must not give that same structure a refN ID.
      if(getOpeningRaw()){
        let ancestor=s.cell.transform
        while(ancestor&&ancestor.ref!==getOpeningRaw()&&ancestor.ref!==ancestor.parent)
          ancestor=state.tree.transforms.get(ancestor.parent)
        if(ancestor?.ref===getOpeningRaw())continue
      }
      const data=state.cells.get(leaf(ref))?.obj?.data
      if(!data?.elementCount)continue
      const primary=ref===mainRef()
      if(!primary&&!ids.has(ref))ids.set(ref,'ref'+(++index))
      const id=primary?'main':ids.get(ref)
      const model=s.model?.cell.obj?.data
      const label=(primary&&getMain().raw.cell?.obj?.label)||model?.entryId||data.label||s.cell.obj.label||id
      const sphere=data.boundary.sphere
      const {offset,node,matrix,center}=displacement(ref)
      const alias=aliases.get(nameKey(s))||''
      const info={id,label:String(label),name:structureName(id,alias),custom:!!alias,visible:visible(ref),count:data.elementCount,
        ...displayStatus(s),animation:motion.read(s),spinning:spin.read(s),
        center:Array.from(center||sphere.center),radius:sphere.radius,offset}
      const row={s,ref,node,matrix,info,leaf:leaf(ref)}
      if(primary)result.unshift(row)
      else result.push(row)
    }
    return result
  }
  function referenceState(){
    return {structures:rows().map(r=>r.info)}
  }
  function renameStructure(id,value,expectedRef){
    const current=rows(),row=current.find(r=>r.info.id===id)
    if(!row||expectedRef&&row.ref!==expectedRef)throw Error('结构已变化，请重新操作。')
    const alias=value===null?'':checkName(value,current.filter(r=>r!==row).map(r=>r.info.name))
    if(alias)aliases.set(nameKey(row.s),alias)
    else aliases.delete(nameKey(row.s))
    syncLabel(row.s,alias)
    invalidate()
  }
  function restoreInputName(value){
    const others=rows().filter(r=>r.info.id!=='main').map(r=>r.info.name)
    if(value)aliases.set(input,checkName(value,others))
    else aliases.delete(input)
    syncInputLabel()
    invalidate()
  }
  function syncInputLabel(){
    const s=hierarchy.current.refs.get(mainRef())
    if(s)syncLabel(s,inputName())
  }
  bindSnapshotNames(plugin.state,rows,(s,alias)=>{
    if(alias)aliases.set(nameKey(s),alias)
    else aliases.delete(nameKey(s))
    syncLabel(s,alias)
  },invalidate)
  function place(change,{node,ref,matrix},data){
    if(Mat4.areEqual(matrix||Mat4.identity(),data,1e-9))return
    const params={transform:{name:'matrix',params:{data,transpose:false}}}
    if(node)change.to(node.ref).update(params)
    else change.to(leaf(ref)).insert(transform,params,{tags:offsetTag})
  }
  function translate(change,row,offset){
    const delta=Vec3.sub(Vec3(),offset,row.info.offset)
    const shift=moved(delta)
    place(change,row,row.matrix?Mat4.mul(shift,shift,row.matrix):shift)
  }
  function select(items,target){
    if(target==='all')return items
    if(typeof target!=='string')return []
    const keys=new Set(target.split(','))
    const result=items.filter(r=>keys.has(r.info.id))
    return keys.size===result.length?result:[]
  }
  function frame(items,front){
    const visible=items.filter(item=>item.visible)
    if(!visible.length)return
    const center=[0,1,2].map(k=>{
      let min=Infinity,max=-Infinity
      for(const s of visible){
        min=Math.min(min,s.center[k]-s.radius)
        max=Math.max(max,s.center[k]+s.radius)
      }
      return (min+max)/2
    })
    let radius=0
    for(const s of visible)radius=Math.max(radius,Vec3.distance(center,s.center)+s.radius)
    radius=Math.max(5,radius+4)
    // A previous edge-on view would superimpose the world-X arrangement.
    const snapshot=front?gl.camera.getInvariantFocus(center,radius,[0,1,0],[0,0,-1])
      :gl.camera.getFocus(center,radius)
    const {width,height}=gl.camera.viewport
    if(front&&width>0&&height>0){
      // Fit each sphere against the four side planes rather than fitting
      // the entire horizontal row inside the viewport's shorter dimension.
      // Retain the full scene radius for near/far clipping and later orbits.
      const perspective=snapshot.mode==='perspective'
      const tan=Math.tan(snapshot.fov/2)
      const xSlope=tan*width/height*.88,ySlope=tan*.84
      function fit(delta,r,slope){
        const edge=perspective?Math.hypot(1,slope):1
        return (Math.abs(delta)+r*edge)/slope
      }
      let distance=0
      for(const s of visible){
        const [x,y,z]=Vec3.sub(Vec3(),s.center,center)
        const r=Math.max(s.radius,2.5)
        distance=Math.max(distance,z+r+snapshot.minNear+1,(perspective?z:0)+
          Math.max(fit(x,r,xSlope),fit(y,r,ySlope)))
      }
      snapshot.position[2]=center[2]+distance
    }
    setPose(gl,snapshot)
  }
  function mainMatrix(){return displacement(mainRef()).matrix}
  function mainLeaf(){return leaf(mainRef())}
  // Unlike atomic representations, the external mesh is already in file
  // coordinates. Apply the same translation once at its rendering boundary.
  function alignSurface(){
    const ref=mainRef()
    if(!state.cells.has(ref))return
    const matrix=mainMatrix()||Mat4.identity()
    StateTree.doPreOrder(state.tree,state.tree.transforms.get(ref),null,t=>{
      if(t.params?.type?.name!=='chimerax-surface')return
      const repr=state.cells.get(t.ref)?.obj?.data?.repr
      if(!repr||Mat4.areEqual(repr.state.transform,matrix,1e-8))return
      repr.setState({transform:matrix})
      gl.update(repr)
    })
  }
  let previewMatrix,committing
  function orbitScope(target){
    const all=rows()
    const selected=select(all,target)
    if(!selected.length||!selected.some(r=>r.info.visible))return
    const center=[0,1,2].map(k=>selected.reduce((sum,r)=>sum+r.info.center[k],0)/selected.length)
    // Only a whole-scene turn may move the camera. Otherwise even hidden
    // structures outside the group must retain their own orientation.
    if(selected.length===all.length)return {center}
    const structures=selected.map(r=>r.s)
    let resume,preview,rotation
    return {center,
      turn(matrix){
        if(!preview){
          resume=spin.suspend(structures)
          preview=spin.preview(structures)
        }
        rotation=matrix
        if(selected.some(r=>r.info.id==='main'))previewMatrix=matrix
        preview(matrix)
      },
      finish(){
        if(!preview)return
        previewMatrix=undefined
        preview()
        const apply=async()=>{
          const change=state.build()
          for(const row of selected){
            if(state.cells.get(row.ref)!==row.s.cell||row.leaf!==leaf(row.ref))return
            place(change,row,row.matrix?Mat4.mul(Mat4(),rotation,row.matrix):rotation)
          }
          if(!change.editInfo.count)return
          const pose=gl.camera.getSnapshot()
          await change.commit({revertOnError:true,doNotUpdateCurrent:true})
          alignSurface()
          setPose(gl,pose)
          gl.commit(true)
          restoreDisplayDepth(gl)
          invalidate()
        }
        committing=apply().catch(err=>plugin.log.error(String(err))).finally(()=>{
          committing=undefined
          resume()
          gl.requestDraw()
          window.dispatchEvent(new Event('biodesk-state'))
        })
      }
    }
  }
  async function controlStructure(target,action,args=[]){
    if(committing)await committing
    const display=['animation','style','color'].includes(action)
    if(display){
      if(!Array.isArray(args)||args.length!==1||typeof args[0]!=='string')throw Error('显示参数无效。')
    }else if(!Array.isArray(args)||args.length!==(action==='move'?3:0)||
       !args.every(v=>Number.isFinite(v)&&Math.abs(v)<=10000))
      throw Error('移动需要三个有限数值，单轴位移最多 10000 Å。其他操作不接受位移参数。')
    const all=rows()
    const selected=select(all,target)
    if(!selected.length)throw Error('目标结构已移除或尚未载入。')
    const structures=selected.map(r=>r.s)
    const resume=spin.suspend(structures)
    try{
      await apply(selected,structures,all,target,action,args,display)
    }finally{
      resume()
      gl.commit(true)
      gl.requestDraw()
      invalidate()
    }
    // Animation edits rebuild render objects too. A rapid click can happen
    // during the last frame of an atom focus, so finish the transition before
    // expanding the depth. Keep the clip planes outside the moving vertices.
    if(display||action==='show'||action==='move')restoreDisplayDepth(gl,action==='animation'?2:0)
    for(const {ref} of selected){
      const s=hierarchy.current.refs.get(ref)
      if(s)syncLabel(s,aliases.get(nameKey(s)))
    }
    return referenceState()
  }
  async function apply(selected,structures,all,target,action,args,display){
    if(display){
      const [value]=args
      if(action==='animation'){
        const pose=gl.camera.getSnapshot()
        if(value==='spin'){
          if(!selected.every(row=>row.info.type))throw Error('当前结构没有可用于动画的表示。')
          spin.start(structures)
        }else if(value==='stop-spin')spin.stop(structures)
        else{
          await motion.apply(structures,value)
          if(value==='clear')spin.stop(structures)
        }
        setPose(gl,pose)
        return
      }
      const camera=gl.camera.getSnapshot()
      const current=()=>selected.map(row=>hierarchy.current.refs.get(row.ref))
      await targetDisplay(plugin,selected,action,value)
      if(action==='style'){
        const updated=current()
        if(updated.some(s=>!s))throw Error('结构已变化，请重新操作。')
        const hidden=updated.filter((s,i)=>!selected[i].info.visible&&visible(s.cell.transform.ref))
        if(hidden.length)hierarchy.toggleVisibility(hidden,'hide')
        onPreset(selected.map(row=>row.ref),value,gl.props.postprocessing.outline.name==='on'?'illustrative':'default')
        await motion.restore(updated,selected.map(row=>row.info.animation))
        setPose(gl,camera)
      }
      return
    }
    if(action==='show'||action==='hide'){
      hierarchy.toggleVisibility(selected.map(r=>r.s),action)
    }else if(action==='focus'){
      if(!selected.some(r=>r.info.visible))throw Error('请先显示要聚焦的结构。')
      frame(selected.map(r=>r.info),false)
    }else{
      const pose=action==='move'?gl.camera.getSnapshot():null
      const change=state.build()
      if(action==='separate'){
        if(target!=='all'||all.length<2)throw Error('请载入至少两个结构后选择全部分开。')
        const first=all[0].info
        let x=first.center[0]+first.radius
        for(const row of all.slice(1)){
          const {center,radius,offset}=row.info
          x+=8+radius
          const goal=[x,first.center[1],first.center[2]]
          translate(change,row,offset.map((v,k)=>v+goal[k]-center[k]))
          x+=radius
        }
      }else if(action==='move'||action==='reset'){
        for(const row of selected){
          if(action==='reset')place(change,row,Mat4.identity())
          else translate(change,row,row.info.offset.map((v,k)=>v+args[k]))
        }
      }else throw Error('不支持的结构操作。')
      if(change.editInfo.count)await change.commit({revertOnError:true,doNotUpdateCurrent:true})
      alignSurface()
      // A drag must not trigger Mol*'s automatic camera refit.
      if(pose)setPose(gl,pose)
      else frame(referenceState().structures,action==='separate')
    }
  }
  const mainVisible=()=>state.cells.has(mainRef())&&visible(mainRef())
  let selecting=false
  function setStructureTarget(id){
    const all=rows()
    const desired=select(all,id)
    if(!desired.length)return
    const selected=hierarchy.selection.structures
    const has=row=>selected.some(s=>s.cell===row.s.cell)
    const add=desired.filter(row=>!has(row))
    const remove=all.filter(row=>has(row)&&!desired.includes(row))
    selecting=true
    try{
      if(add.length)hierarchy.updateCurrent(add.map(row=>row.s),'add')
      if(remove.length)hierarchy.updateCurrent(remove.map(row=>row.s),'remove')
    }finally{selecting=false}
  }
  function onStructureTarget(notify){
    // Ignore routine state commits, including commits partway through a load.
    let prior
    hierarchy.behaviors.selection.subscribe(({hierarchy:tree,structures})=>{
      const manual=tree===prior
      prior=tree
      if(selecting||!manual||getOpeningRaw()||state.inUpdate)return
      const selected=rows().filter(row=>structures.some(s=>row.s.cell===s.cell))
      if(selected.length)notify(selected.length>1&&selected.length===tree.structures.length?'all':selected.map(row=>row.info.id).join(','))
    })
  }
  function preserveMotion(){
    const main=hierarchy.current.refs.get(mainRef())
    if(!main)return
    const mode=motion.read(main)
    if(mode!=='clear')return ()=>motion.restore([main],[mode])
  }
  return {referenceState,controlStructure,mainMatrix,mainLeaf,mainVisible,alignSurface,preserveMotion,orbitScope,
    pendingOrbit:()=>committing,
    useInput,inputName,restoreInputName,syncInputLabel,renameStructure,
    structureRef:id=>rows().find(row=>row.info.id===id)?.ref,
    setStructureTarget,onStructureTarget,mainRotation:()=>previewMatrix||spin.matrix(mainRef())}
}
