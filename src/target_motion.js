// The native animation panel changes component-manager defaults, which are
// shared by every structure. Only touch the chosen representation branches.
import {StateTransforms} from 'molstar/lib/mol-plugin-state/transforms'
import {clearStructureWiggle,setStructureWiggleFromUncertainty} from 'molstar/lib/mol-plugin-state/helpers/structure-wiggle'

const representation=StateTransforms.Representation.StructureRepresentation3D
const modes=new Set(['clear','dynamics','uncertainty'])
const missing='当前结构没有可用于动画的表示。'
const unavailable='所选结构没有可区分的 B 因子或 RMSF，无法按不确定性振动。'
const unverified='未能核实目标结构的动画状态。'

function animated(cell){
  return cell.transform.transformer===representation&&cell.obj?.data?.repr?.props?.animation
}

export function createTargetMotion(plugin){
  const state=plugin.state.data
  // Read the actual representation. This also tracks edits in the state tree,
  // undo, snapshots and changes made from the native parameter editor.
  function read(structure){
    let mode
    for(const component of structure.components){
      for(const {cell} of component.representations){
        const animation=animated(cell)
        if(!animation)continue
        const layers=cell.obj.data.repr.state.wiggle?.layers.length
        const uniform=animation.wiggleAmplitude>0||animation.tumbleAmplitude>0
        const current=layers?(uniform?'mixed':'uncertainty'):(uniform?'dynamics':'clear')
        if(mode&&mode!==current)return 'mixed'
        mode=current
      }
    }
    return mode||'clear'
  }

  async function change(structures,effects,restoring){
    const hierarchy=plugin.managers.structure.hierarchy.current
    const work=[]
    for(const [index,source] of structures.entries()){
      const effect=effects[index]
      if(restoring&&effect==='mixed')continue
      if(!modes.has(effect))throw Error(unverified)
      // A preset can replace components while preserving the structure ref.
      const structure=hierarchy.refs.get(source.cell.transform.ref)
      if(!structure||structure.kind!=='structure')throw Error(missing)
      if(restoring&&read(structure)===effect)continue
      const representations=structure.components.flatMap(c=>c.representations).filter(r=>animated(r.cell))
      if(!representations.length){
        if(restoring)continue
        throw Error(missing)
      }
      if(!restoring&&effect!=='clear'&&plugin.canvas3d.props.renderer.enableAnimation===false)
        throw Error('程序动画已在渲染设置中关闭。')
      work.push({structure,effect,representations})
    }
    if(!work.length)return

    // Roll back the whole selection if a structure lacks uncertainty data.
    await plugin.dataTransaction(async()=>{
      const update=state.build(),weighted=[],plain=[]
      for(const {effect,representations} of work){
        const amplitude=effect==='dynamics'?1:0
        for(const {cell} of representations){
          update.to(cell).update(old=>{
            const animation={...animated(cell),wiggleAmplitude:amplitude,tumbleAmplitude:0}
            if(effect!=='clear')Object.assign(animation,{wiggleSpeed:7,wiggleFrequency:.2})
            old.type.params.animation=animation
          })
        }
        // Helpers require only ComponentRef.representations. Keep non-animated
        // branches, e.g. labels, out of the per-group texture update.
        const group=effect==='uncertainty'?weighted:plain
        group.push({representations})
      }
      await update.commit({doNotUpdateCurrent:true,revertOnError:true})
      if(plain.length)await clearStructureWiggle(plugin,plain)
      if(weighted.length)await setStructureWiggleFromUncertainty(plugin,weighted)
      for(const {structure,effect,representations} of work){
        if(effect==='uncertainty'&&!representations.some(r=>r.cell.obj.data.repr.renderObjects
            .some(o=>o.values.wiggleAverage?.ref.value>0)))throw Error(unavailable)
        if(read(structure)!==effect)throw Error(unverified)
      }
    },{rethrowErrors:true})
    plugin.canvas3d.requestDraw()
  }
  return {
    read,
    apply:(structures,effect)=>change(structures,structures.map(()=>effect),false),
    restore:(structures,effects)=>change(structures,effects,true)
  }
}
