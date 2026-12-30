import {Vec3} from 'molstar/lib/mol-math/linear-algebra'

// An in-flight Mol* focus transition can otherwise keep interpolating after
// a zero-duration reset, moving the two models as the next style is applied.
export function setPose(gl,snapshot){
  const camera=gl.camera
  if(camera.transition.inTransition)camera.transition.finish(camera.getSnapshot())
  gl.requestCameraReset({snapshot,durationMs:0})
}

// A focus on one atom leaves the near/far planes a few angstroms apart.
// Cover the rendered bounds about the *current* pivot so that a subsequent
// orbit cannot cut through an off-centre surface. Don't reframe the view.
export function restoreDisplayDepth(gl,padding=0){
  const {camera,boundingSphereVisible:visible,boundingSphere:scene}=gl
  if(!(visible.radius>0&&scene.radius>0))return
  const depth=visible.radius+Vec3.distance(camera.state.target,visible.center)+padding
  // A running focus can otherwise put the old, narrow radius back on the
  // next frame, even when this frame still covers the entire structure.
  if(camera.transition.inTransition&&camera.transition.target.radius<depth)
    camera.transition.finish(camera.getSnapshot())
  if(!Number.isFinite(depth)||camera.state.radius>=depth-1e-4)return
  if(camera.transition.inTransition)camera.transition.finish(camera.getSnapshot())
  // Canvas3D reapplies the scene limit on every representation commit.
  const factor=Math.min(10,depth/scene.radius)
  if(factor>gl.props.sceneRadiusFactor)gl.setProps({sceneRadiusFactor:factor})
  camera.setState({radius:depth,radiusMax:Math.max(depth,camera.state.radiusMax)},0)
  gl.requestDraw()
}
