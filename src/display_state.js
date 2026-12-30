// Keep the native snapshot for Mol* readers. BioDesk only replays this small
// declarative display model against its own freshly parsed structure.
import {PLUGIN_VERSION} from 'molstar/lib/mol-plugin/version'
import {StateTransforms} from 'molstar/lib/mol-plugin-state/transforms'
import {ParamDefinition as PD} from 'molstar/lib/mol-util/param-definition'

const representation=StateTransforms.Representation.StructureRepresentation3D
const local={
  type:new Set('chimerax-surface cartoon backbone ball-and-stick carbohydrate ellipsoid gaussian-surface label line molecular-surface orientation plane point putty spacefill polyhedron'.split(' ')),
  colorTheme:new Set('chimerax-vertex atom-id carbohydrate-symbol cartoon chain-id element-index element-symbol entity-id entity-source formal-charge hydrophobicity illustrative model-index molecule-type occupancy operator-hkl operator-name partial-charge polymer-id polymer-index residue-charge residue-name secondary-structure sequence-id structure-index trajectory-index uncertainty unit-index uniform'.split(' ')),
  sizeTheme:new Set(['physical','uniform','uncertainty'])
}
const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x)
const color=x=>Number.isInteger(x)&&x>=0&&x<=0xffffff
const limited=x=>Number.isFinite(x)&&Math.abs(x)<=1e6
const choice=(schema,v)=>schema.options.some(([key])=>key===v)
const maxExtra=12

// Walk the locally registered schema, never imported keys or transform IDs.
// Never accept text, scripts, URLs, files, references or opaque PD.Value data.
function fields(schema,input,skip){
  const result=PD.getDefaultValues(schema)
  if(!record(input)){skip();return result}
  for(const key of Object.keys(schema)){
    if(!Object.hasOwn(input,key))continue
    const p=schema[key],v=input[key]
    if(v===undefined)continue
    const value=parameter(p,v,skip)
    if(value!==undefined)result[key]=value
    else if(v!==p.defaultValue)skip()
  }
  return result
}
function parameter(p,v,skip){
  switch(p.type){
    case 'boolean':return typeof v==='boolean'?v:undefined
    case 'number':return limited(v)&&v>=(p.min??-1e6)&&v<=(p.max??1e6)?v:undefined
    case 'color':return color(v)?v:undefined
    case 'select':return choice(p,v)?v:undefined
    case 'multi-select':
      if(Array.isArray(v)&&v.length<=p.options.length&&v.every(x=>choice(p,x)))return [...new Set(v)]
      break
    case 'group':return fields(p.params,v,skip)
    case 'mapped':
      if(record(v)&&choice(p.select,v.name)){
        const option=p.map(v.name)
        if(option.type==='group')return {name:v.name,params:fields(option.params,v.params,skip)}
      }
      break
    case 'interval':case 'vec3':case 'mat4':
      if(Array.isArray(v)&&v.length===p.defaultValue.length&&v.every(limited))return v.slice()
      break
    case 'color-list':
      if(record(v)&&['set','interpolate'].includes(v.kind)&&Array.isArray(v.colors)&&
        v.colors.length>0&&v.colors.length<=256&&v.colors.every(x=>color(x)||
          Array.isArray(x)&&x.length===2&&color(x[0])&&Number.isFinite(x[1])&&x[1]>=0&&x[1]<=1)){
        return {kind:v.kind,colors:v.colors.map(x=>Array.isArray(x)?x.slice():x)}
      }
      break
    case 'object-list':
      if(Array.isArray(v)&&v.length<=8){
        const rows=v.map(row=>fields(p.element,row,skip))
        if(!p.element.stride||rows.every(r=>Number.isInteger(r.stride)&&r.stride>0))return rows
      }
  }
}
function localParams(plugin,parent,input,skip){
  if(!record(input)||!parent?.obj)return
  const schema=representation.definition.params(parent.obj,plugin),out={}
  for(const key of Object.keys(local)){
    const v=input[key]
    if(!record(v)||!local[key].has(v.name)||!choice(schema[key].select,v.name))return
    out[key]=parameter(schema[key],v,skip)
    if(!out[key])return
  }
  return out
}

// Standalone Mol* has no ChimeraX provider. Keep its session portable without
// modifying the running tree. BioDesk stores the requested mode separately.
export function portableSurface(snapshot){
  const transforms=snapshot?.data?.tree?.transforms
  if(!transforms?.some(t=>t.params?.type?.name==='chimerax-surface'))return snapshot
  snapshot.data={...snapshot.data,tree:{...snapshot.data.tree,transforms:transforms.map(t=>{
    if(t.params?.type?.name!=='chimerax-surface')return t
    return {...t,params:{...t.params,type:{name:'molecular-surface',params:{}},
      colorTheme:{name:'uniform',params:{value:0x86b8dd}},sizeTheme:{name:'physical',params:{}}}}
  })}}
  return snapshot
}

export function displayPersistence(plugin,entries,masked,getCurrent,invalidate,references){
  const state=plugin.state.data
  function captureState(){
    const snapshot=plugin.state.getSnapshot({
      data:true,camera:true,canvas3d:true,canvas3dContext:false,behavior:false,animation:false,
      startAnimation:false,componentManager:false,interactivity:false,structureSelection:false,
      image:false,cameraTransition:{name:'instant',params:{}}
    })
    const current=getCurrent()
    const display={version:1,partial:false,path:[],layers:[],extra:[]}
    display.inputName=references.inputName()
    const skip=()=>{display.partial=true}
    const seen=new Set([state.tree.root.ref])
    let count=0
    function flags(ref){
      const cell=state.cells.get(ref)
      if(!cell)return null
      seen.add(ref)
      return {hidden:!!cell.state.isHidden&&!masked.has(ref),collapsed:!!cell.state.isCollapsed}
    }
    function read(ref){
      const cell=state.cells.get(ref)
      if(!cell)return null
      const parent=state.cells.get(cell.transform.parent)
      const params=localParams(plugin,parent,cell.params?.values,skip)
      if(!params){skip();return undefined}
      return {...flags(ref),params}
    }
    function extras(parent,primary){
      const list=[]
      for(const ref of state.tree.children.get(parent)||[]){
        if(ref===primary||state.cells.get(ref)?.transform.transformer!==representation)continue
        if(count>=maxExtra){skip();break}
        const value=read(ref)
        if(value){list.push(value);count++}
      }
      return list
    }
    for(const ref of current?.path||[]){
      const value=flags(ref)
      if(!value)break
      display.path.push(value)
    }
    if(current&&display.path.length===current.path.length){
      display.extra=extras(current.structure.ref)
      for(const [key,item] of entries){
        const component=flags(item.component),repr=read(item.repr)
        if(item.paint)seen.add(item.paint)
        display.layers.push({key,component,repr,extra:extras(item.component,item.repr)})
      }
    }
    const emptyGroups=new Set()
    for(const [ref,cell] of state.cells){
      if(seen.has(ref))continue
      if(cell.transform.tags?.includes('measurement-group')&&!state.tree.children.get(ref)?.size){
        emptyGroups.add(ref)
        continue
      }
      skip()
    }
    if(emptyGroups.size&&snapshot.data?.tree?.transforms)
      snapshot.data.tree.transforms=snapshot.data.tree.transforms.filter(t=>!emptyGroups.has(t.ref))
    portableSurface(snapshot)
    return {version:PLUGIN_VERSION,snapshot,display}
  }

  async function restoreState(display){
    const current=getCurrent()
    if(!current||!record(display)||display.version!==1||!Array.isArray(display.path)||
      display.path.length>current.path.length||!Array.isArray(display.layers)||display.layers.length>8)return false
    let complete=!display.partial,count=0
    const skip=()=>{complete=false}
    const change=state.build(),flags=[]
    const remember=(ref,item)=>{
      if(!record(item)||typeof item.hidden!=='boolean'||typeof item.collapsed!=='boolean'){skip();return}
      flags.push([ref,item.hidden,item.collapsed])
    }
    function write(parent,item,ref){
      const params=localParams(plugin,state.cells.get(parent),item?.params,skip)
      if(!params){skip();return}
      if(params.type.name==='chimerax-surface'||params.colorTheme.name==='chimerax-vertex'){
        const live=state.cells.get(ref)?.params?.values
        if(!live||live.type.name!=='chimerax-surface'||params.type.name!==live.type.name){skip();return}
        params.type.params.meshVersion=live.type.params.meshVersion
      }
      if(ref)change.to(ref).update(params)
      else ref=change.to(parent).apply(representation,params,{tags:'biodesk-restored-extra'}).ref
      remember(ref,item)
    }
    function extras(parent,list){
      if(!Array.isArray(list)||list.length>maxExtra-count){skip();return}
      for(const ref of state.tree.children.get(parent)||[]){
        if(state.cells.get(ref)?.transform.tags?.includes('biodesk-restored-extra'))change.delete(ref)
      }
      count+=list.length
      for(const item of list)write(parent,item)
    }
    display.path.forEach((item,i)=>remember(current.path[i],item))
    if(display.path.length<current.path.length){
      // Removing a trajectory, model or structure removes its subtree.
      change.delete(current.path[display.path.length])
    }else{
      extras(current.structure.ref,display.extra)
      const used=new Set()
      for(const item of display.layers){
        const entry=entries.get(item?.key)
        if(!entry||used.has(item.key)){skip();continue}
        used.add(item.key)
        if(item.component===null){change.delete(entry.component);continue}
        if(!state.cells.has(entry.component)){skip();continue}
        remember(entry.component,item.component)
        if(item.repr===null)change.delete(entry.repr)
        else if(state.cells.has(entry.repr))write(entry.component,item.repr,entry.repr)
        else skip()
        extras(entry.component,item.extra)
      }
      if(used.size!==entries.size)skip()
    }
    if(change.editInfo.count)await change.commit({revertOnError:true,doNotUpdateCurrent:true})
    if(getCurrent()!==current)return false
    if(typeof display.inputName==='string'){
      try{references.restoreInputName(display.inputName)}catch{skip()}
    }
    for(const [ref,hidden,collapsed] of flags){
      const cell=state.cells.get(ref)
      if(!cell||cell.status!=='ok'){skip();continue}
      if(hidden)masked.delete(ref)
      state.updateCellState(ref,{isHidden:hidden||masked.has(ref),isCollapsed:collapsed})
    }
    invalidate()
    return complete
  }
  return {captureState,restoreState}
}
