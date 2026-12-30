// The native Mol* Plugin owns the viewport, trackball, tools and data tree.
import {createElement as h,Fragment,Children,cloneElement} from 'react'
import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'
import {map,mergeMap} from 'rxjs'
import {ButtonsType,ModifiersKeys} from 'molstar/lib/mol-util/input/input-observer'
import {ViewerLeftPanel} from './viewer_help'
import {createViewerSpec} from 'molstar/lib/apps/viewer/plugin-spec'
import {ViewerAutoPreset} from 'molstar/lib/apps/viewer/presets'
import {PluginCommands} from 'molstar/lib/mol-plugin/commands'
import {PluginUIContext} from 'molstar/lib/mol-plugin-ui/context'
import {Plugin} from 'molstar/lib/mol-plugin-ui/plugin'
import {addVolseg,enableVolsegSample,showVolsegPanel} from './volseg'
import {finishPreset} from './target_display'
import {portableSurface} from './display_state'
import {TargetHeader,StructureShortcuts,createTargetPanels,targetSkin} from './target_controls'
import {loadPdb,loadAlphaFoldDb,loadFiles} from 'molstar/lib/extensions/plugin/loaders'
import {DefaultStructureTools} from 'molstar/lib/mol-plugin-ui/controls'
import skin from 'molstar/build/viewer/theme/light.css'

const callbacks=new WeakMap()
const targetPanels=createTargetPanels((plugin,on,width)=>callbacks.get(plugin)?.(on,width))
class StructureTools extends DefaultStructureTools{
  render(){
    const tools=super.render()
    return h(Fragment,null,h(TargetHeader),h(StructureShortcuts),
      cloneElement(tools,{},targetPanels(Children.toArray(tools.props.children))))
  }
}

function shadowHover(context){
  const {input,canvas}=context
  // The observer listens on window. Mouse targets crossing a shadow boundary
  // are retargeted to its host, so recover the real hover target here.
  input.move=input.move.pipe(map(e=>{
    if(!e.inside||e.onElement)return e
    const root=canvas.getRootNode()
    return {...e,onElement:root.elementFromPoint?.(e.pageX-window.scrollX,e.pageY-window.scrollY)===canvas}
  }))
}

function anchorMiddlePan({canvas,input}){
  // Mol* marks the first mousemove as the drag origin. Seed only middle
  // drags at the actual press so even one mousemove pans the full distance.
  // InputObserver reports dx/dy as fractions of the CSS canvas dimensions.
  input.drag=input.drag.pipe(mergeMap(e=>{
    if(!e.isStart||e.buttons!==ButtonsType.Flag.Auxilary||!ModifiersKeys.areNone(e.modifiers)||e.useDelta)return [e]
    const dx=e.dx*canvas.clientWidth,dy=e.dy*canvas.clientHeight
    const press={...e,x:e.x-dx,y:e.y-dy,pageX:e.pageX-dx,pageY:e.pageY-dy,dx:0,dy:0}
    return [press,{...e,isStart:false}]
  }))
}

export function createProteinViewer(context,light){
  const {canvas}=context
  let mounted=false,viewRoot
  shadowHover(context)
  anchorMiddlePan(context)
  const spec=createViewerSpec({
    layoutIsExpanded:false,layoutShowRemoteState:false,
    viewportShowExpand:false,viewportShowToggleFullscreen:false
  })
  addVolseg(spec)
  spec.components.controls={...spec.components.controls,left:ViewerLeftPanel}
  spec.components.structureTools=StructureTools
  const plugin=new PluginUIContext(spec)
  callbacks.set(plugin,light)
  // The upstream Save panel serializes its own entries, independently of
  // BioDesk snapshots. Convert only the outgoing copy for external readers.
  const snapshots=plugin.managers.snapshot
  const exportState=snapshots.getStateSnapshot.bind(snapshots)
  snapshots.getStateSnapshot=async options=>{
    const data=await exportState(options)
    return {...data,entries:data.entries.map(item=>({...item,snapshot:portableSurface({...item.snapshot})}))}
  }
  // Keep the last valid framebuffer while the workspace is hidden. Reassigning
  // canvas.width at the same size also clears the drawing buffer.
  plugin.handleResize=()=>{
    const parent=plugin.layout.root
    if(!parent?.clientWidth||!parent.clientHeight)return false
    context.syncPixelScale()
    const w=Math.round(parent.clientWidth*context.webgl.pixelRatio)
    const h=Math.round(parent.clientHeight*context.webgl.pixelRatio)
    if(canvas.width!==w||canvas.height!==h){
      canvas.width=w;canvas.height=h
      plugin.canvas3d.handleResize()
    }
    return true
  }
  const initialized=plugin.init().then(()=>{
    enableVolsegSample(plugin)
    plugin.builders.structure.representation.registerPreset(ViewerAutoPreset)
  })
  // A model may be opened before React mounts the native viewport. Initialize
  // the PluginContainer once and let Viewport.mountAsync attach it later.
  const viewer=plugin.initContainerAsync({canvas3dContext:context})
  const gl=plugin.canvas3d
  // Move Mol*'s middle drag to camera pan. Wheel zoom has its own binding.
  const bindings=gl.attribs.trackball.bindings
  const {dragPan,dragFocusZoom}=bindings
  gl.setAttribs({trackball:{bindings:{...bindings,
    dragPan:{...dragPan,triggers:[...dragPan.triggers,...dragFocusZoom.triggers]},
    dragFocusZoom:{...dragFocusZoom,triggers:[]}
  }}})
  canvas.addEventListener('mousedown',e=>{if(e.button===1)e.preventDefault()})
  plugin.layout.root.append(canvas.parentElement)
  const ready=Promise.all([initialized,viewer]).then(([,ok])=>{
    if(!ok)throw Error('Mol* 画布初始化失败')
  })

  function mountViewer(node,onCamera){
    if(mounted)return
    mounted=true
    const shadow=viewRoot=node.attachShadow({mode:'open'})
    const css=document.createElement('style'),container=document.createElement('div')
    css.textContent=skin+targetSkin+`
      .msp-plugin{min-width:0;text-align:left;color:#332b1f}
      .msp-plugin .bd-native-shortcuts{margin-bottom:6px;gap:2px}
      .msp-plugin .bd-native-shortcuts button{font-weight:600;color:#155d51}
      .msp-plugin .bd-native-shortcuts button[aria-pressed=true]{background:#d8ede5;box-shadow:inset 0 -2px #127960}
      .msp-layout-right button:has(>div[title]){min-width:0}
      .msp-layout-right button>div[title]{max-width:100%!important}
      .msp-viewport .bd-molecule,.msp-viewport .bd-notes{position:absolute;inset:0;width:100%;height:100%;display:block}
      .msp-viewport .bd-molecule{touch-action:none}
      .msp-viewport .bd-notes{pointer-events:none}
    `
    shadow.append(css,container)
    const root=createRoot(container)
    gl.camera.changed.subscribe(()=>onCamera(gl.camera.getSnapshot()))
    const observer=new ResizeObserver(plugin.handleResize)
    observer.observe(plugin.layout.root)
    // Native drag-and-drop handles its own overlay. Keep events inside the
    // viewer so the BioDesk file router does not import the same file twice.
    for(const type of ['dragenter','dragover','dragleave','drop']){
      shadow.addEventListener(type,e=>{
        // A fast drop can reach the canvas before React paints its overlay.
        if(type==='drop'&&!e.defaultPrevented&&e.dataTransfer?.files.length){
          void plugin.managers.dragAndDrop.handle(Array.from(e.dataTransfer.files)).catch(err=>plugin.log.error(String(err)))
        }
        if(type==='dragover'||type==='drop')e.preventDefault()
        e.stopPropagation()
      })
    }
    function render(){
      flushSync(()=>root.render(h(Plugin,{plugin})))
      if(new URLSearchParams(location.search).get('panel')==='volseg')showVolsegPanel(plugin,shadow)
      plugin.handleResize()
      gl.requestDraw()
    }
    node.addEventListener('biodesk-volseg',()=>ready.then(()=>showVolsegPanel(plugin,shadow)))
    if(plugin.isInitialized)render()
    else ready.then(render)
  }
  function drawNow(){
    if(!plugin.handleResize())return
    gl.requestDraw()
    // Use the same time as the active Mol* animation. Wall-clock timestamps
    // would fast-forward an in-progress transition on every screenshot.
    gl.tick(plugin.animationLoop.properTimeT,{isSynchronous:true,updateControls:false})
  }
  async function addReference(input){
    await ready
    const hierarchy=plugin.managers.structure.hierarchy
    const before=new Set(hierarchy.current.structures.map(s=>s.cell.transform.ref))
    if(Array.isArray(input))await loadFiles(plugin,input)
    else if(/^[1-9][A-Za-z0-9]{3}$/.test(input))await loadPdb(plugin,input.toLowerCase())
    else if(/^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$/.test(input))await loadAlphaFoldDb(plugin,input)
    else throw Error('请输入有效的 PDB 或 UniProt 编号。')
    const added=hierarchy.current.structures.filter(s=>!before.has(s.cell.transform.ref))
    await finishPreset(plugin,added)
    return added.length
  }
  // Native tab names remain stable when the interface language changes.
  const tabs={viewer_home:'root',state_tree:'data',viewer_snapshots:'states',viewer_settings:'settings',viewer_help:'help'}
  function tabVisible(id){
    const el=viewRoot?.querySelector('.msp-left-panel-controls')
    return Object.hasOwn(tabs,id)&&plugin.behaviors.layout.leftPanelTabName.value===tabs[id]&&
      plugin.layout.state.regionState.left==='full'&&!!el?.getClientRects().length
  }
  async function openTab(id){
    if(!Object.hasOwn(tabs,id))throw Error('未提供该面板。')
    await ready
    plugin.behaviors.layout.leftPanelTabName.next(tabs[id])
    await PluginCommands.Layout.Update(plugin,{state:{showControls:true,regionState:{...plugin.layout.state.regionState,left:'full'}}})
    await new Promise(requestAnimationFrame)
    if(!tabVisible(id))throw Error('未能打开面板。')
  }
  return {plugin,ready,mountViewer,openTab,tabVisible,showVolseg:async()=>{await ready;return showVolsegPanel(plugin,viewRoot)},addReference,resize:plugin.handleResize,drawNow,get mounted(){return mounted}}
}
