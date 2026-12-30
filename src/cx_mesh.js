// ChimeraX supplies coordinates, normals, connectivity and one sRGB triplet
// per vertex. Mol* owns the draw call, picking and all representation states.
import {Mesh} from 'molstar/lib/mol-geo/geometry/mesh/mesh'
import {createTextureColor} from 'molstar/lib/mol-geo/geometry/color-data'
import {createTextureImage} from 'molstar/lib/mol-gl/renderable/util'
import {ComplexRepresentation,StructureRepresentationProvider} from 'molstar/lib/mol-repr/structure/representation'
import {ComplexMeshParams,ComplexMeshVisual} from 'molstar/lib/mol-repr/structure/complex-visual'
import {ElementIterator,getSerialElementLoci,eachSerialElement} from 'molstar/lib/mol-repr/structure/visual/util/element'
import {ParamDefinition as PD} from 'molstar/lib/mol-util/param-definition'
import {ValueCell} from 'molstar/lib/mol-util'

const type='chimerax-surface',color='chimerax-vertex',label='ChimeraX Surface'
const params={
  ...ComplexMeshParams,
  meshVersion:PD.Numeric(0,{min:0,max:1000000,step:1},{isHidden:true}),
  material:PD.Group(ComplexMeshParams.material.params,{customDefault:{metalness:0,roughness:.38,bumpiness:0}})
}
const defaults=PD.getDefaultValues(params)

// Source indices follow the original file. A component's picking groups
// instead follow Mol*'s current serial order, including any hidden atoms.
function atomGroups(structure,atomIds){
  const serial=new Map()
  for(const unit of structure.units){
    const source=unit.model.atomicHierarchy.atomSourceIndex
    for(const element of unit.elements)serial.set(source.value(element),serial.size)
  }
  const groups=new Float32Array(atomIds.length)
  for(let i=0;i<atomIds.length;i++)groups[i]=serial.get(atomIds[i])??-1
  return groups
}
function visibleTriangles(indices,groups){
  if(!groups.includes(-1))return indices
  // Omit faces that touch a hidden atom rather than assigning the exposed
  // edge to an unrelated atom or painting over the hole.
  const visible=new Uint32Array(indices.length)
  let n=0
  for(let i=0;i<indices.length;i+=3){
    const a=indices[i],b=indices[i+1],c=indices[i+2]
    if(groups[a]<0||groups[b]<0||groups[c]<0)continue
    visible[n++]=a;visible[n++]=b;visible[n++]=c
  }
  for(let i=0;i<groups.length;i++)if(groups[i]<0)groups[i]=0
  return visible.subarray(0,n)
}
function geometry(ctx,structure,data,previous){
  if(!data)return Mesh.createEmpty(previous)
  const {vertices,normals,triangles,atomIds,colors}=data
  const groups=atomGroups(structure,atomIds)
  const indices=visibleTriangles(triangles,groups)
  const mesh=Mesh.create(vertices,indices,normals,groups,atomIds.length,indices.length/3,previous)
  const flatPicking=!!ctx.webgl?.isWebGL2
  ValueCell.updateIfChanged(mesh.varyingGroup,flatPicking)
  mesh.meta.cxColors=colors
  if(!flatPicking&&indices.length){
    // WebGL 1 cannot flat-interpolate a picking ID. Mol* duplicates only
    // mixed-group triangles in this mode, preserving their original order.
    Mesh.uniformTriangleGroup(mesh,false)
    if(mesh.vertexCount>atomIds.length){
      const expanded=new Uint8Array(mesh.vertexCount*3),newIndices=mesh.indexBuffer.ref.value
      expanded.set(colors)
      for(let i=0;i<indices.length;i++){
        if(newIndices[i]===indices[i])continue
        const src=3*indices[i],dst=3*newIndices[i]
        expanded[dst]=colors[src];expanded[dst+1]=colors[src+1];expanded[dst+2]=colors[src+2]
      }
      mesh.meta.cxColors=expanded
    }
  }
  return mesh
}

function vertexTheme(ctx,props){
  // Other representation types lack this vertex buffer. A neutral fallback
  // keeps Mol*'s generic theme previews and type changes valid.
  return {factory:vertexTheme,props,granularity:'uniform',color:()=>0xb4dfff}
}
function uploadColors(values,mesh,props,theme){
  if(theme.color.factory!==vertexTheme||!mesh.vertexCount)return
  // Upload the actual indexed vertex colors, independent of picking groups.
  // Mol* interpolates these across the face in the standard mesh shader.
  const tex=createTextureImage(mesh.vertexCount,3,Uint8Array,values.tColor.ref.value.array)
  tex.array.set(mesh.meta.cxColors)
  createTextureColor(tex,'vertex',values)
}

export function registerChimeraSurface(plugin){
  let active,owner,version=0
  const available=s=>!!active&&s?.root===owner
  const {registry,themes}=plugin.representation.structure
  themes.colorThemeRegistry.add({
    name:color,label:'ChimeraX Vertex Colors',category:'Miscellaneous',
    factory:vertexTheme,getParams:()=>({}),defaultValues:{},
    isApplicable:ctx=>available(ctx.structure)
  })
  function visual(materialId){
    let displayed
    return ComplexMeshVisual({
      defaultProps:defaults,
      createGeometry(ctx,structure,theme,props,mesh){
        displayed=available(structure)?active:undefined
        return geometry(ctx,structure,displayed,mesh)
      },
      setUpdateState(state,next,prev,nextTheme,prevTheme,structure,oldStructure){
        if(next.meshVersion!==prev.meshVersion||displayed!==active||structure!==oldStructure)state.createGeometry=true
        if(structure!==oldStructure)state.updateTransform=true
      },
      createLocationIterator:ElementIterator.fromStructure,
      getLoci:getSerialElementLoci,eachLocation:eachSerialElement,
      processValues:uploadColors
    },materialId)
  }
  registry.add(StructureRepresentationProvider({
    name:type,label,description:'Surface mesh with ChimeraX vertex colors.',
    factory:(ctx,getParams)=>ComplexRepresentation(label,ctx,getParams,visual),
    getParams:()=>params,defaultValues:defaults,isApplicable:available,
    defaultColorTheme:{name:color},defaultSizeTheme:{name:'physical'}
  }))
  // Only the current local mesh can supply geometry. Saved parameters never
  // select a file, URL or another structure's buffer.
  return (structure,data)=>{
    if(data!==active||structure?.root!==owner){
      owner=structure?.root
      active=data
      version=version%1000000+1
    }
    if(active)return {type,color,version}
  }
}
