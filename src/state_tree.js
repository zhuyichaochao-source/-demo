// Track BioDesk's primary model inside the native Mol* data tree. Keep
// independent structures and representations owned by the native viewer.
import {PluginCommands} from 'molstar/lib/mol-plugin/commands'
import {StateTransforms} from 'molstar/lib/mol-plugin-state/transforms'
import {PluginStateObject as SO} from 'molstar/lib/mol-plugin-state/objects'
import {createStructureRepresentationParams} from 'molstar/lib/mol-plugin-state/helpers/structure-representation-params'
import {StructureElement} from 'molstar/lib/mol-model/structure'
import {OrderedSet} from 'molstar/lib/mol-data/int'
import {ParamDefinition as PD} from 'molstar/lib/mol-util/param-definition'
import {PostprocessingParams} from 'molstar/lib/mol-canvas3d/passes/postprocessing'
import {displayPersistence} from './display_state'
import {registerChimeraSurface} from './cx_mesh'
import {createProteinViewer} from './protein_viewer'
import {referenceControls} from './reference_controls'
import {bindStructureOrbit} from './structure_orbit'
import {ballParams} from './target_display'
export {mountBookmarks} from './camera_bookmarks'

const types={cartoon:'cartoon',ball:'ball-and-stick',space:'spacefill',line:'line',spot:'spacefill',surface:'molecular-surface'}
const transforms=StateTransforms.Representation
const defaults=PD.getDefaultValues(PostprocessingParams)
// Protein Viewer pins Mol* 4.8.0. Its Illustrative preset builds a
// spacefill representation and applies a different depth threshold than
// Stylize Current. OutlinePass itself accounts for the device pixel ratio.
function lighting(gl,on,outlineWidth,illustrated){
  const {outline,occlusion,shadow}=defaults
  gl.setProps({postprocessing:on?{
    outline:{name:'on',params:{scale:outlineWidth,color:0,threshold:illustrated ? .25 : .33,includeTransparent:true}},
    occlusion:{name:'on',params:{multiScale:{name:'off',params:{}},radius:5,bias:.8,blurKernelSize:15,
      blurDepthBias:.5,samples:32,resolutionScale:1,color:0,transparentThreshold:.4}},
    shadow:{name:'off',params:{}}
  }:{outline,occlusion,shadow}})
}
function atomLoci(root,ids){
  const elements=[]
  for(const unit of root.units){
    const indices=[],source=unit.model.atomicHierarchy.atomSourceIndex
    unit.elements.forEach((e,k)=>{if(ids.has(source.value(e)))indices.push(k)})
    if(indices.length)elements.push({unit,indices:OrderedSet.ofSortedArray(Int32Array.from(indices))})
  }
  return StructureElement.Loci(root,elements)
}
function bundle(root,ids){return StructureElement.Bundle.fromLoci(atomLoci(root,ids))}
function componentParams(root,ids){
  const all=ids.size===root.elementCount
  return {type:all?{name:'static',params:'all'}:{name:'bundle',params:bundle(root,ids)},
    label:all?'All':'Visible subset',nullIfEmpty:true}
}
function paramsFor(plugin,root,layer,look,cx){
  const {name,base}=layer
  if(cx)return createStructureRepresentationParams(plugin,root,{
    type:cx.type,color:cx.color,typeParams:{ignoreLight:look,meshVersion:cx.version}
  })
  const type=types[name],typeParams={ignoreLight:look,...ballParams(root,type)}
  if(name==='spot')typeParams.sizeFactor=.34
  let color,colorParams
  if(base==='spectrum')color='sequence-id'
  else if(base){color='uniform';colorParams={value:parseInt(base.slice(1),16)}}
  else if(name==='surface'){color='entity-id';colorParams={overrideWater:true}}
  else if(name==='space'){
    color='illustrative'
    colorParams={style:{name:'entity-id',params:{overrideWater:true}},carbonLightness:.8}
  }
  return createStructureRepresentationParams(plugin,root,{type,typeParams,color,colorParams})
}
function sameSet(a,b){
  if(!a||a.size!==b.size)return false
  for(const id of a)if(!b.has(id))return false
  return true
}
function overpaint(root,layer){
  const groups=new Map()
  for(const [id,key] of layer.colors){
    if(key===layer.base||key==='spectrum')continue
    if(!groups.has(key))groups.set(key,new Set())
    groups.get(key).add(id)
  }
  return [...groups].map(([color,ids])=>({bundle:bundle(root,ids),color:parseInt(color.slice(1),16),clear:false}))
}

export function createStateViewer(host,context){
  const watchers=new Set()
  let current,openingRaw,frame=0,draw,lit=false
  // Presets replace the primary component. Track exactly those Mol* branches,
  // so switching back to a BioDesk style never overlays two surfaces or
  // removes later annotations, independent structures or manual components.
  const presetBranches=new Set()
  function onPreset(targets,preset,style){
    const primary=targets.some(ref=>current?.path.includes(ref))
    let type
    if(primary&&current?.structure.data){
      presetBranches.clear()
      for(const ref of state.tree.children.get(references.mainLeaf())||[]){
        const cell=state.cells.get(ref)
        if(cell?.transform.transformer!==StateTransforms.Model.StructureComponent)continue
        // A target-only update can reuse BioDesk's live component.
        // It must remain available for later painting and file exports.
        if(![...entries.values()].some(entry=>entry.component===ref))presetBranches.add(ref)
        for(const rep of state.tree.children.get(ref)||[]){
          type??=state.cells.get(rep)?.params?.values?.type?.name
        }
      }
    }
    const entry=entries.get('main')
    if(primary&&entry&&state.cells.has(entry.repr)){
      type=state.cells.get(entry.repr).params?.values.type.name
      entry.name=({'ball-and-stick':'ball',spacefill:'space',line:'line','molecular-surface':'surface'})[type]||'cartoon'
      entry.meshVersion=undefined
    }
    lit=style==='illustrative'
    host.dispatchEvent(new CustomEvent('biodesk-preset',{detail:{primary,type,lit}}))
    invalidate()
  }
  async function relight(on,width=1){
    // The lighting pass is global. Set only ignoreLight so per-model
    // animation parameters are not reset by Mol* component defaults.
    const update=state.build()
    for(const [ref,cell] of state.cells){
      if(cell.transform.transformer!==transforms.StructureRepresentation3D)continue
      if(cell.params?.values.type.params.ignoreLight!==on)
        update.to(ref).update(old=>{old.type.params.ignoreLight=on})
    }
    if(update.editInfo.count)await update.commit({revertOnError:true,doNotUpdateCurrent:true})
    lighting(gl,on,width,status().mainType==='spacefill')
    onPreset([],null,on?'illustrative':'default')
    gl.requestDraw()
  }
  const viewer=createProteinViewer(context,relight)
  const {plugin,ready,mountViewer}=viewer
  const bindSurface=registerChimeraSurface(plugin)
  const state=plugin.state.data, gl=plugin.canvas3d
  const references=referenceControls(plugin,()=>current,()=>openingRaw,invalidate,onPreset)
  bindStructureOrbit(plugin,context.input,references)
  const activeStructure=()=>current?.structure.data&&state.cells.get(references.mainLeaf())?.obj?.data
  const entries=new Map(),masked=new Set()
  // Forward the native atom hit, before residue/chain selection expansion.
  // Exclude comparison structures, non-atomic helpers and detached models.
  gl.interaction.click.subscribe(({current:hit,button,modifiers})=>{
    const root=activeStructure(),loci=hit.loci
    if(!root||pendingSelection||loci.structure?.root!==root.root)return
    let unit,element
    if(loci.kind==='bond-loci'){
      const bond=loci.bonds[0]
      if(!bond)return
      unit=bond.aUnit; element=unit.elements[bond.aIndex]
    }else if(StructureElement.Loci.is(loci)){
      const loc=StructureElement.Loci.getFirstLocation(loci)
      if(!loc)return
      unit=loc.unit; element=loc.element
    }
    if(!unit?.model.atomicHierarchy||element===undefined)return
    const index=unit.model.atomicHierarchy.atomSourceIndex.value(element)
    if(Number.isInteger(index)&&index>=0&&index<root.elementCount)
      host.dispatchEvent(new CustomEvent('biodesk-native-pick',{detail:{index,button,modifiers}}))
  })
  let syncing=false,pendingSelection
  plugin.managers.structure.selection.events.changed.subscribe(()=>{
    if(!syncing&&!pendingSelection&&current?.structure.data)
      host.dispatchEvent(new CustomEvent('biodesk-native-selection',{detail:selection()}))
  })
  function selection(){
    const root=activeStructure()
    if(!root)return []
    const loci=plugin.managers.structure.selection.getLoci(root)
    const ids=[]
    if(StructureElement.Loci.is(loci)){
      for(const {unit,indices} of loci.elements){
        const source=unit.model.atomicHierarchy.atomSourceIndex
        OrderedSet.forEach(indices,i=>ids.push(source.value(unit.elements[i])))
      }
    }
    return ids
  }
  function select(ids,version){
    const root=activeStructure()
    // A scene import can set its selection synchronously before the target
    // model has finished parsing. Never apply it to the previous structure.
    if(!root||version!==current.version){
      pendingSelection={ids:[...ids],version}
      return
    }
    pendingSelection=undefined
    const old=selection()
    const keys=new Set(ids)
    if(keys.size===old.length&&old.every(id=>keys.has(id)))return
    syncing=true
    try{plugin.managers.structure.selection.fromLoci('set',atomLoci(root,keys),false)}
    finally{syncing=false}
    invalidate()
  }
  function status(){
    const reps=[...state.cells.values()].filter(c=>SO.Molecule.Structure.Representation3D.is(c.obj))
    let main=state.cells.get(entries.get('main')?.repr)
    if(!main)for(const component of presetBranches){
      main=reps.find(c=>c.transform.parent===component&&!c.state.isHidden)
      if(main)break
    }
    // Read the committed representation and actual postprocessing pass. Both
    // can be edited outside BioDesk by the built-in Mol* controls.
    const mainParams=main&&!main.state.isHidden&&SO.Molecule.Structure.Representation3D.is(main.obj)?main.params?.values.type:null
    return {count:current?.structure.data?.elementCount||0,representations:reps.length,
      visible:reps.some(c=>!c.state.isHidden),empty:!state.tree.children.get(state.tree.root.ref).size,
      mainType:mainParams?.name||'',outline:gl.props.postprocessing.outline.name==='on',
      ignoreLight:mainParams?.params?.ignoreLight,
      type:reps.length===1?reps[0].params?.values.type.name:''}
  }
  function invalidate(){
    if(frame)return
    frame=requestAnimationFrame(()=>{
      frame=0
      draw?.()
      if(watchers.size){
        const next=status()
        for(const notify of watchers)notify(next)
      }
    })
  }
  plugin.events.canvas3d.settingsUpdated.subscribe(invalidate)
  state.events.changed.subscribe(invalidate)
  state.events.cell.stateUpdated.subscribe(invalidate)
  PluginCommands.Interactivity.Object.Highlight.subscribe(plugin,invalidate)
  PluginCommands.Interactivity.ClearHighlights.subscribe(plugin,invalidate)

  async function open(text,label,version){
    // Replacing the primary input must leave native comparison structures alone.
    if(current&&state.cells.has(current.raw.ref)){
      const previous=current
      current=undefined
      await state.build().delete(previous.raw.ref).commit()
    }
    presetBranches.clear()
    bindSurface(null,null)
    entries.clear()
    const b=plugin.builders.structure
    const raw=await plugin.builders.data.rawData({data:text,label},{state:{isGhost:true}})
    openingRaw=raw.ref
    try{
      const trajectory=await b.parseTrajectory(raw,'mmcif')
      const sourceModel=await b.createModel(trajectory)
      const model=await b.insertModelProperties(sourceModel)
      const sourceStructure=await b.createStructure(model,{name:'model',params:{}})
      const structure=await b.insertStructureProperties(sourceStructure)
      const path=[raw.ref,trajectory.cell.transform.parent,trajectory.ref,sourceModel.ref,model.ref,sourceStructure.ref,structure.ref]
      current={text,version,sourceStructure,structure,raw,path}
    }finally{openingRaw=undefined}
    masked.clear()
    state.setCurrent(state.tree.root.ref)
  }
  async function update({text,label,version,layers,force,look,applyAppearance,outlineWidth=1,illustrated=false,cxMesh}){
    await ready
    if(!current||current.version!==version||force&&!current.structure.data){
      await open(text,label,version)
    }else if(current.text!==text&&current.structure.data){
      // New coordinates in this model must not discard manually edited
      // representations or the user's expanded nodes.
      const source=state.build()
      source.to(current.raw).update({data:text,label})
      await source.commit({revertOnError:true,doNotUpdateCurrent:true})
      current.text=text
    }
    const root=activeStructure()
    if(!root)return // A tree deletion persists across hover, selection and repaint.
    const restore=references.preserveMotion()
    const surface=bindSurface(root,cxMesh)
    const change=state.build(),next=new Map()
    if(force&&presetBranches.size){
      for(const ref of presetBranches)if(state.cells.has(ref))change.delete(ref)
      presetBranches.clear()
    }
    const relight=applyAppearance||force||lit!==look
    if(relight){
      // Apply lighting to native additions too. Changing just this field
      // preserves per-node colors, materials, clipping and geometry.
      for(const [ref,cell] of state.cells){
        if(cell.transform.transformer!==transforms.StructureRepresentation3D||!change.currentTree.transforms.has(ref))continue
        const params=cell.transform.params?.type?.params
        if(params&&params.ignoreLight!==look)change.to(ref).update(old=>{old.type.params.ignoreLight=look})
      }
    }
    async function commit(){
      if(change.editInfo.count)await change.commit({revertOnError:true,doNotUpdateCurrent:true})
      if(surface)references.alignSurface()
      if(restore)await restore()
      references.syncInputLabel()
      if(relight){lighting(gl,look,outlineWidth,illustrated);lit=look}
      if(pendingSelection?.version===version)select(pendingSelection.ids,version)
      else if(pendingSelection&&pendingSelection.version<version)pendingSelection=undefined
    }
    // Hide-all must not delete branches or reset their advanced parameters.
    if(!layers.length){
      await commit()
      for(const [ref,cell] of state.cells){
        if(!cell.state.isHidden&&SO.Molecule.Structure.Representation3D.is(cell.obj)&&cell.obj.data.sourceData?.root===root.root){
          masked.add(ref)
          state.updateCellState(ref,{isHidden:true})
        }
      }
      invalidate()
      return
    }
    for(const ref of masked)if(state.cells.has(ref))state.updateCellState(ref,{isHidden:false})
    masked.clear()
    for(const layer of layers){
      const {key,ids,name,base}=layer
      const cx=key==='main'&&name==='surface'?surface:undefined
      const prev=entries.get(key)
      const meshChanged=prev?.meshVersion!==cx?.version
      const existing=prev&&state.cells.get(prev.component)
      const repr=prev&&state.cells.get(prev.repr)
      if(prev&&!force&&(!existing||!repr)){
        next.set(key,prev)
        continue
      }
      let component=prev?.component
      if(!existing){
        component=change.to(current.structure).apply(StateTransforms.Model.StructureComponent,
          componentParams(root,ids),{tags:'biodesk-component-'+key}).ref
      }else if(!sameSet(prev.ids,ids)){
        change.to(component).update(componentParams(root,ids))
      }
      let ref=prev?.repr
      if(!repr||force||meshChanged||prev.name!==name||(!cx&&prev.base!==base)){
        const params=paramsFor(plugin,root,layer,look,cx)
        if(!repr)ref=change.to(component).apply(transforms.StructureRepresentation3D,params,{tags:'biodesk-style-'+key}).ref
        else if(!force&&!meshChanged&&prev.name===name){
          // Preserve fine-grained changes made in the native parameter editor.
          change.to(ref).update(old=>{old.colorTheme=params.colorTheme})
        }else change.to(ref).update(params)
      }
      const colors=cx&&cxMesh.mode==='esp'?[]:overpaint(root,layer)
      let paint=prev?.paint
      if(colors.length){
        if(paint&&state.cells.has(paint))change.to(paint).update({layers:colors})
        else paint=change.to(ref).apply(transforms.OverpaintStructureRepresentation3DFromBundle,
          {layers:colors},{state:{isGhost:true}}).ref
      }else if(paint){
        if(state.cells.has(paint))change.delete(paint)
        paint=undefined
      }
      next.set(key,{component,repr:ref,paint,ids,name,base,meshVersion:cx?.version})
    }
    for(const [key,old] of entries){
      if(!next.has(key)&&state.cells.has(old.component))change.delete(old.component)
    }
    await commit()
    entries.clear()
    for(const [k,v] of next)entries.set(k,v)
    invalidate()
  }
  function watchTree(onUpdate){
    watchers.add(onUpdate)
    invalidate()
    return ()=>watchers.delete(onUpdate)
  }
  return {gl,ready,watchTree,mountViewer,openTab:viewer.openTab,tabVisible:viewer.tabVisible,showVolseg:viewer.showVolseg,addReference:viewer.addReference,selection,select,
    referenceState:references.referenceState,controlStructure:references.controlStructure,
    useInput:references.useInput,inputName:references.inputName,restoreInputName:references.restoreInputName,
    renameStructure:references.renameStructure,structureRef:references.structureRef,
    mainMatrix:version=>version===current?.version?references.mainMatrix():undefined,
    pendingOrbit:references.pendingOrbit,
    mainVisible:references.mainVisible,mainRotation:references.mainRotation,
    setStructureTarget:references.setStructureTarget,onStructureTarget:references.onStructureTarget,
    get mounted(){return viewer.mounted},resize:viewer.resize,drawNow:viewer.drawNow,
    update,status,bind:fn=>{draw=fn},
    ...displayPersistence(plugin,entries,masked,()=>current,invalidate,references),
    clear:()=>PluginCommands.State.RemoveObject(plugin,{state,ref:state.tree.root.ref}),
    show:()=>{for(const [ref,c] of state.cells)if(c.state.isHidden)state.updateCellState(ref,{isHidden:false})}}
}
