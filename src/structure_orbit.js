import {Mat4,Vec3} from 'molstar/lib/mol-math/linear-algebra'
import {ButtonsType,ModifiersKeys} from 'molstar/lib/mol-util/input/input-observer'
import {DefaultFocusLociBindings,NoPrimaryFocusLociBindings,FocusLoci} from 'molstar/lib/mol-plugin/behavior/dynamic/camera'

// Keep the native trackball's axes and angular speed. With a partial scope
// convert its change of view into a rigid turn of just the chosen structures.
export function bindStructureOrbit(plugin,input,references){
  const gl=plugin.canvas3d, camera=gl.camera
  let molecules=false,orbit,pending
  plugin.managers.structure.hierarchy.behaviors.selection.subscribe(({hierarchy})=>{
    const next=hierarchy.structures.length>0
    if(next===molecules)return
    molecules=next
    // A click can highlight a residue without making it the camera pivot.
    // Keep explicit focus, selection and non-molecular views intact.
    const bindings=next?NoPrimaryFocusLociBindings:DefaultFocusLociBindings
    void plugin.state.updateBehavior(FocusLoci,p=>{
      p.bindings.clickCenterFocus=bindings.clickCenterFocus
      p.bindings.clickResetCameraOnEmpty=next?bindings.clickResetCameraOnEmptySelectMode:bindings.clickResetCameraOnEmpty
    })
  })

  const matrix=Mat4(),shift=Vec3()
  function begin(){
    const panel=window.viewerLayout?.comparison?.snapshot()
    const scope=!panel?.busy&&!references.pendingOrbit()&&references.orbitScope(panel?.target||'all')
    if(camera.transition.inTransition)camera.transition.finish(camera.getSnapshot())
    const {position,target,up}=camera
    if(!scope)return {pose:camera.getSnapshot()} // hidden or busy target
    if(scope.turn){
      const world=Mat4.targetTo(Mat4(),position,target,up)
      return {...scope,world,pose:camera.getSnapshot(),rotation:Mat4.identity()}
    }
    // Preserve the center in camera space, including its depth and pan.
    Mat4.lookAt(matrix,position,target,up)
    return {center:scope.center,point:Vec3.transformMat4(Vec3(),scope.center,matrix)}
  }
  function apply(drag){
    const {position,target,up}=camera
    const {center,point,pose,turn,world,rotation}=drag
    if(!pose){
      Mat4.targetTo(matrix,position,target,up)
      Vec3.transformMat4(shift,point,matrix)
      Vec3.sub(shift,center,shift)
      Vec3.add(position,position,shift)
      Vec3.add(target,target,shift)
      return
    }
    if(turn){
      Mat4.lookAt(matrix,position,target,up)
      Mat4.mul(matrix,world,matrix)
      Mat4.setTranslation(matrix,Vec3.zero())
      Vec3.transformMat4(shift,center,matrix)
      Mat4.setTranslation(matrix,Vec3.sub(shift,center,shift))
      Mat4.mul(rotation,matrix,rotation)
      turn(rotation)
    }
    Vec3.copy(position,pose.position)
    Vec3.copy(target,pose.target)
    Vec3.copy(up,pose.up)
  }
  input.drag.subscribe(e=>{
    if(e.isStart)orbit=undefined
    if(!molecules||e.buttons!==ButtonsType.Flag.Primary||!ModifiersKeys.areNone(e.modifiers)||e.useDelta||input.pointerLock)return
    if(e.isStart){
      if(!gl.props.trackball.flyMode)orbit=begin()
    }else pending=orbit
  })
  input.interactionEnd.subscribe(()=>{
    if(!orbit)return
    orbit.ended=true
    if(pending!==orbit)orbit.finish?.()
    orbit=undefined
  })
  // Canvas3D updates the trackball immediately before building the view
  // matrix. Consume the last motion here even if mouseup preceded this frame.
  const update=camera.update.bind(camera)
  camera.update=()=>{
    const drag=pending
    if(drag){
      pending=undefined
      apply(drag)
      if(drag.ended&&drag.finish)queueMicrotask(drag.finish)
    }
    return update()
  }
}
