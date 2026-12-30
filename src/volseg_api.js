// Adapt the bundled CellStar CVSX example to Mol*'s v2 API. Remote entries
// still use the unmodified Mol* metadata, volumes, lattices and mesh loaders.
import {VolumeApiV2 as RemoteApi,DEFAULT_VOLSEG_SERVER} from 'molstar/lib/extensions/volumes-and-segmentations/volseg-api/api'
import {unzipSync,strFromU8} from 'fflate'
import archive from './emd-1832.cvsx'

export {DEFAULT_VOLSEG_SERVER}
export const demoServer='biodesk:emd-1832'
let example
function sample(){
  if(example)return example
  const files=unzipSync(archive)
  const read=name=>JSON.parse(strFromU8(files[name]))
  const annotations=read('annotations.json'),meta=read('metadata.json')
  const boxes=meta.volumes.volume_sampling_info.boxes
  const records=new Map(Object.values(annotations.descriptions).map(d=>[d.target_id.segment_id,d]))
  const segment_list=annotations.segment_annotations.map(s=>{
    const record=records.get(s.segment_id)
    // The six labels have the same long prefix. Show the distinguishing
    // identifier first so it stays visible in the narrow controls column.
    const name=record.name.replace(/^(.*) (MCM[0-9]+)$/,'$2 · $1')
    return {id:s.segment_id,colour:s.color,biological_annotation:{...record,name}}
  })
  const metadata={
    annotation:{name:annotations.name,segment_list},
    grid:{
      // Local data should not trigger PDBe or EMDB lookups for fitted models.
      general:{source_db_id:'local-1832'},
      volumes:{volume_downsamplings:[1],grid_dimensions:boxes[1].grid_dimensions,voxel_size:{1:boxes[1].voxel_size}},
      segmentation_lattices:{segmentation_lattice_ids:[0]},
      segmentation_meshes:{mesh_component_numbers:{segment_ids:{}}}
    }
  }
  const url=name=>URL.createObjectURL(new Blob([files[name]],{type:'application/octet-stream'}))
  // These two static resources live for the lifetime of the viewer document.
  example={metadata,volume:url('volume_0_0.bcif'),lattice:url('lattice_0_0.bcif')}
  return example
}

export class VolumeApiV2 extends RemoteApi{
  async getEntryList(max,keyword){
    // The server directory is optional. Manual IDs, other servers and the
    // bundled sample must work even on offline hosts and on HTTP 502.
    try{
      const response=await fetch(this.entryListUrl(max,keyword),{signal:AbortSignal.timeout(7000)})
      if(response.ok){
        const result=await response.json()
        return Object.fromEntries(['emdb','empiar','idr'].map(key=>[key,
          Array.isArray(result?.[key])?result[key].filter(id=>typeof id==='string'):[]]))
      }
    }catch{}
    return {}
  }
  async getMetadata(...args){
    return this.volumeServerUrl===demoServer?sample().metadata:super.getMetadata(...args)
  }
  volumeUrl(...args){return this.volumeServerUrl===demoServer?sample().volume:super.volumeUrl(...args)}
  latticeUrl(...args){return this.volumeServerUrl===demoServer?sample().lattice:super.latticeUrl(...args)}
}
