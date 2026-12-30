// Structure-local display changes. Camera, lighting and the component manager's
// global defaults must not change when a user edits a single model.
import {createStructureRepresentationParams,createStructureColorThemeParams} from 'molstar/lib/mol-plugin-state/helpers/structure-representation-params'
import {StateTransforms} from 'molstar/lib/mol-plugin-state/transforms'
import {PluginConfig} from 'molstar/lib/mol-plugin/config'
import {PresetStructureRepresentations} from 'molstar/lib/mol-plugin-state/builder/structure/representation-preset'

const ribbons=['cartoon','ribbon','tube','backbone','putty']
const styles=[...ribbons,'spacefill','surface','ball-and-stick','line','default']
const palette={green:0x249c81,blue:0x3488da,orange:0xd47727,red:0xcc414a,purple:0x9461c8}
const themes=['chain-id','sequence-id','secondary-structure','structure-index']
const reps=s=>s.components.flatMap(c=>c.representations)
const params=r=>r.cell.params?.values
const kind=r=>params(r)?.type?.name
// The usual atom size fits a bond cylinder, but leaves only specks on a
// lattice of disconnected atoms. Change the visual radius, never the bonds.
const isolated=data=>data?.elementCount>0&&!data.polymerResidueCount&&data.bondCount===0
export function ballParams(data,type){
  return type==='ball-and-stick'&&isolated(data)?{sizeFactor:.42}:{}
}
function styleName(r){
  const type=params(r)?.type
  if(type?.name==='cartoon'){
    if(type.params.tubularHelices)return 'tube'
    if(type.params.helixProfile==='square')return 'ribbon'
  }
  return type?.name==='molecular-surface'?'surface':type?.name||''
}
function themeName(r){
  const theme=params(r)?.colorTheme
  if(theme?.name==='uniform'){
    return Object.keys(palette).find(k=>palette[k]===theme.params.value)||'uniform'
  }
  return theme?.name||''
}
function paint(theme){
  return Object.hasOwn(palette,theme)?{color:'uniform',colorParams:{value:palette[theme]}}:{color:theme}
}
export function displayStatus(s){
  const list=reps(s)
  const r=list.find(item=>item.cell.transform.tags?.includes('biodesk-style-main'))||
    list.find(item=>kind(item)==='cartoon')||list[0]
  const polymer=s.cell.obj?.data?.polymerResidueCount>0
  const type=r?styleName(r):''
  return {type,color:r?themeName(r):'',polymer,isolated:type==='ball-and-stick'&&isolated(s.cell.obj?.data)}
}

// Native import and "Default" both build their own representations.
export async function finishPreset(plugin,structures,ignoreLight){
  const update=plugin.state.data.build()
  for(const s of structures){
    for(const r of reps(s)){
      const props=ballParams(s.cell.obj?.data,kind(r))
      if(ignoreLight!==undefined)props.ignoreLight=ignoreLight
      if(Object.keys(props).some(k=>params(r)?.type.params[k]!==props[k]))
        update.to(r.cell).update(old=>{Object.assign(old.type.params,props)})
    }
  }
  if(update.editInfo.count)await update.commit({revertOnError:true,doNotUpdateCurrent:true})
}

function representation(data,style,old,ignoreLight){
  const type=style==='surface'?'molecular-surface':['ribbon','tube'].includes(style)?'cartoon':style
  const typeParams={ignoreLight,...ballParams(data,type)}
  if(style==='ribbon')Object.assign(typeParams,{helixProfile:'square',nucleicProfile:'square',sizeFactor:.14,aspectRatio:8})
  if(style==='tube')Object.assign(typeParams,{tubularHelices:true,roundCap:true,aspectRatio:4,sizeFactor:.22})
  const result={type,typeParams}
  const prior=old?.color
  if(Object.hasOwn(palette,prior)||themes.includes(prior))Object.assign(result,paint(prior))
  else if(type==='spacefill')Object.assign(result,{color:'illustrative',colorParams:{style:{name:'entity-id',params:{overrideWater:true}}}})
  else if(type==='molecular-surface')Object.assign(result,{color:'entity-id',colorParams:{overrideWater:true}})
  else if(data.polymerResidueCount>0&&ribbons.includes(style))result.color='structure-index'
  return result
}

export async function targetDisplay(plugin,targets,action,value){
  const state=plugin.state.data
  const ignoreLight=plugin.canvas3d.props.postprocessing.outline.name==='on'
  if(action==='color'){
    if(!Object.hasOwn(palette,value)&&!themes.includes(value))throw Error('不支持的结构配色。')
    const update=state.build()
    for(const {s} of targets){
      const list=reps(s)
      if(!list.length||list.some(r=>kind(r)==='chimerax-surface'))throw Error('请先选择普通分子表示再配色。')
      const {color,colorParams}=paint(value)
      for(const r of list){
        const theme=createStructureColorThemeParams(plugin,r.component.cell.obj.data,kind(r),color,colorParams)
        update.to(r.cell).update(old=>{old.colorTheme=theme})
      }
    }
    await update.commit({revertOnError:true,doNotUpdateCurrent:true})
    return
  }
  if(!styles.includes(value))throw Error('不支持的结构样式。')
  if(ribbons.includes(value)&&targets.some(r=>!r.info.polymer))throw Error('所选结构中有不含聚合物的对象，请选择球棍或空间填充。')
  if(value==='default'){
    const builder=plugin.builders.structure.representation
    const preset=plugin.config.get(PluginConfig.Structure.DefaultRepresentationPreset)||PresetStructureRepresentations.auto.id
    await plugin.managers.structure.component.applyPreset(targets.map(r=>r.s),builder.resolveProvider(preset))
    const current=targets.map(({ref})=>plugin.managers.structure.hierarchy.current.refs.get(ref))
    if(current.some(s=>!s||!reps(s).length))throw Error('未能应用默认显示方式。')
    await finishPreset(plugin,current,ignoreLight)
    return
  }
  const update=state.build()
  for(const {s,info,leaf} of targets){
    const root=state.cells.get(leaf).obj.data
    const spec=representation(root,value,info,ignoreLight)
    // Update an existing single representation in place. The primary model's
    // subset, overpaint, annotations and local overrides keep their references.
    const list=reps(s)
    const existing=list.find(r=>r.cell.transform.tags?.includes('biodesk-style-main'))||
      (list.length===1&&list[0].component.cell.obj.data.elementCount===root.elementCount?list[0]:undefined)
    if(existing){
      const p=createStructureRepresentationParams(plugin,existing.component.cell.obj.data,spec)
      update.to(existing.cell).update(p)
    }else{
      // Like a native whole-structure preset, replace the target's previous
      // component groups. Build and remove in the same reversible state commit.
      const component=update.to(leaf).apply(StateTransforms.Model.StructureComponent,
        {type:{name:'static',params:'all'},label:'All',nullIfEmpty:true},{tags:'biodesk-visual-all'})
      component.apply(StateTransforms.Representation.StructureRepresentation3D,
        createStructureRepresentationParams(plugin,root,spec),{tags:'biodesk-visual-style'})
      for(const c of s.components)update.delete(c.cell)
    }
  }
  await update.commit({revertOnError:true,doNotUpdateCurrent:true,canUndo:'Representation'})
}
