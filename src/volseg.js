import {PluginCommands} from 'molstar/lib/mol-plugin/commands'
import {PluginSpec} from 'molstar/lib/mol-plugin/spec'
import {ParamDefinition as PD} from 'molstar/lib/mol-util/param-definition'
import {StateAction} from 'molstar/lib/mol-state'
import {Volseg,VolsegVolumeServerConfig,LoadVolseg} from 'molstar/lib/extensions/volumes-and-segmentations'
import {Task} from 'molstar/lib/mol-task'
import {VolsegEntry} from 'molstar/lib/extensions/volumes-and-segmentations/entry-root'
import {DEFAULT_VOLSEG_SERVER,demoServer} from './volseg_api'

// Mol* 5 still ships this extension, but no longer enables it in ExtensionMap.
export function addVolseg(spec){
  spec.behaviors.push(PluginSpec.Behavior(Volseg))
  spec.config.push([VolsegVolumeServerConfig.DefaultServer,DEFAULT_VOLSEG_SERVER])
}

// Keep the upstream action, including its transaction, State Tree nodes,
// renderer and segment controls. Add one explicit local source to the form.
const native=LoadVolseg.definition
const withSample=StateAction.create({
  ...native,
  params(a,plugin){
    const {source,serverUrl}=native.params(a,plugin)
    return {
      source:PD.Mapped('example',[['example','EMD-1832 · Offline'],...source.select.options],
        key=>key==='example'?PD.EmptyGroup():source.map(key)),
      serverUrl:{...serverUrl,hideIf:p=>p.source.name==='example'}
    }
  },
  run(input,ctx){
    if(input.params.source.name!=='example')return native.run(input,ctx)
    return Task.create('EMD-1832',async task=>{
      const params={serverUrl:demoServer,source:{name:'emdb',params:{entryId:'emd-1832'}}}
      await native.run({...input,params},ctx).runInContext(task)
      // Frame the labeled regions, not the much larger empty volume box.
      const entry=input.state.selectQ(q=>q.ofType(VolsegEntry)).at(-1)?.obj?.data
      if(entry?.api.volumeServerUrl!==demoServer)return
      const visual=entry.findNodesByTags('lattice-segment-visual')[0]
      ctx.managers.camera.focusRenderObjects(visual?.obj?.data.repr.renderObjects)
      requestAnimationFrame(()=>{
        const panel=ctx.layout.root.querySelector('.msp-layout-right .msp-scrollable-container')
        if(panel)panel.scrollTop=panel.scrollHeight
      })
    })
  }
})
export function enableVolsegSample(plugin){
  plugin.state.data.actions.remove(LoadVolseg)
  plugin.state.data.actions.add(withSample)
}

// Open the requested panel without loading the example or changing 1CRN.
export async function showVolsegPanel(plugin,root){
  plugin.behaviors.layout.leftPanelTabName.next('root')
  await PluginCommands.Layout.Update(plugin,{state:{showControls:true,regionState:{...plugin.layout.state.regionState,left:'full'}}})
  const state=plugin.state.data
  const index=state.actions.fromCell(state.cells.get(state.tree.root.ref),plugin).indexOf(withSample)
  // Look up the action by identity, independent of the interface language.
  await new Promise(requestAnimationFrame)
  const button=root.querySelectorAll('.msp-layout-left .msp-state-actions .msp-transform-header button')[index]
  const form=button?.closest('.msp-transform-wrapper')
  if(form?.classList.contains('msp-transform-wrapper-collapsed'))button.click()
  await new Promise(requestAnimationFrame)
  if(!form?.querySelector('.msp-transform-apply-wrap')?.getClientRects().length)throw Error('未能打开体数据与分割面板。')
  form.scrollIntoView({block:'nearest'})
}
