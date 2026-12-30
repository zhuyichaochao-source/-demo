// A display transform per representation keeps both unit and complex visuals
// (including surface meshes) visible. No camera or atom coordinates are edited.
import {StateTree} from 'molstar/lib/mol-state'
import {PluginStateObject as SO} from 'molstar/lib/mol-plugin-state/objects'
import {Mat4,Vec3} from 'molstar/lib/mol-math/linear-algebra'

const axis=Vec3.create(0,1,0)
const fullTurn=2*Math.PI

export function createTargetSpin(plugin){
  const state=plugin.state.data,gl=plugin.canvas3d
  const active=new Map()
  let frame,previous

  function visit(track,fn){
    const root=state.tree.transforms.get(track.cell.transform.ref)
    if(!root||state.cells.get(root.ref)!==track.cell)return false
    StateTree.doPreOrder(state.tree,root,null,t=>{
      const cell=state.cells.get(t.ref)
      if(SO.Molecule.Structure.Representation3D.is(cell?.obj)){
        fn(cell.obj.data.repr,cell)
        return false
      }
    })
    return true
  }
  function set(repr,transform){
    const update={transform}
    if(repr.state.unitTransforms)update.unitTransforms=repr.state.unitTransforms
    repr.setState(update)
    gl.update(repr,true)
  }
  function restore(track){
    visit(track,repr=>{
      const record=track.poses.get(repr)
      // A new alignment or a surface refresh can have replaced our matrix.
      if(record&&Mat4.areEqual(repr.state.transform,record.last,1e-8))
        set(repr,record.base)
    })
    track.rotation=undefined
    track.poses=new WeakMap()
  }
  function render(track){
    const ref=track.cell.transform.ref
    if(state.cells.get(ref)!==track.cell)return false
    const leaf=StateTree.getDecoratorRoot(state.tree,ref)
    const center=state.cells.get(leaf)?.obj?.data?.boundary?.sphere?.center
    if(!center)return false
    // Use the center *after* comparison offsets and compose the original
    // representation transform once. Never rotate an already rotated frame.
    const rotation=Mat4.fromRotation(Mat4(),track.angle,axis)
    const delta=Vec3.transformMat4(Vec3(),center,rotation)
    Mat4.setTranslation(rotation,Vec3.sub(delta,center,delta))
    track.rotation=rotation
    return visit(track,(repr,cell)=>{
      if(cell.state.isHidden||!repr.state.visible)return
      const current=repr.state.transform
      let pose=track.poses.get(repr)
      if(!pose||!Mat4.areEqual(current,pose.last,1e-8)){
        pose={base:Mat4.clone(current),last:Mat4()}
        track.poses.set(repr,pose)
      }
      set(repr,Mat4.mul(pose.last,rotation,pose.base))
    })
  }
  function schedule(){
    if(!active.size){
      if(frame!==undefined)cancelAnimationFrame(frame)
      frame=previous=undefined
    }else if(frame===undefined)frame=requestAnimationFrame(advance)
  }
  function advance(time){
    frame=undefined
    if(plugin.disposed){active.clear();return}
    const dt=Math.max(0,Math.min(time-(previous??time),100))
    previous=time
    if(!state.inUpdate){
      for(const [ref,track] of active){
        if(track.paused)continue
        track.angle=(track.angle+fullTurn*dt/12000)%fullTurn
        if(!render(track))active.delete(ref)
      }
    }
    schedule()
  }

  function read(s){return active.get(s.cell.transform.ref)?.cell===s.cell}
  function start(structures){
    for(const s of structures){
      const ref=s.cell.transform.ref
      if(read(s)||state.cells.get(ref)!==s.cell)continue
      active.set(ref,{cell:s.cell,angle:0,paused:0,poses:new WeakMap()})
    }
    schedule()
  }
  function stop(structures){
    for(const s of structures){
      if(!read(s))continue
      const ref=s.cell.transform.ref
      restore(active.get(ref))
      active.delete(ref)
    }
    schedule()
  }
  function stopAll(){stop([...active.values()])}

  // Pause only the affected objects during an async representation rebuild.
  // An explicit stop or a deleted structure must not be restarted on release.
  function suspend(structures){
    const held=new Set()
    for(const s of structures)if(read(s))held.add(active.get(s.cell.transform.ref))
    for(const track of held){
      if(!track.paused)restore(track)
      track.paused++
    }
    return ()=>{
      for(const track of held){
        const ref=track.cell.transform.ref
        track.paused--
        if(!track.paused&&active.get(ref)===track&&!render(track))active.delete(ref)
      }
      held.clear()
      schedule()
    }
  }
  // Overlay labels use the same world-space rotation after their usual offset.
  const matrix=ref=>active.get(ref)?.rotation
  // Reuse the same display-only path while the pointer moves. Commit the
  // final rigid transform once on release, not on every animation frame.
  function preview(structures){
    const poses=[]
    for(const s of structures)visit(s,(repr,cell)=>{
      if(!cell.state.isHidden&&repr.state.visible)
        poses.push({repr,cell,base:Mat4.clone(repr.state.transform),last:Mat4()})
    })
    return transform=>{
      for(const {repr,cell,base,last} of poses){
        if(cell.obj?.data?.repr!==repr)continue
        if(transform)set(repr,Mat4.mul(last,transform,base))
        else if(Mat4.areEqual(repr.state.transform,last,1e-8))set(repr,base)
      }
      gl.requestDraw()
    }
  }
  return {start,stop,stopAll,read,suspend,matrix,preview}
}
