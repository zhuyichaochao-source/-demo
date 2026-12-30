// Names are presentation data. Tool calls, selections and motion tracks keep
// using the immutable structure ID, even if a user changes the name.
const reserved=new Set(['main','all','全部','全部结构','all structures','主结构','primary structure','对照','reference'])
const key=value=>value.normalize('NFKC').trim().toLowerCase()
export function checkName(value,others){
  const name=typeof value==='string'?value.trim():''
  if(!name||Array.from(name).length>48||/\p{C}/u.test(name))throw Error('请输入 1 至 48 个可见字符。')
  const normalized=key(name)
  if(reserved.has(normalized)||/^(ref|结构|structure|对照|reference)\s*[0-9]+$/.test(normalized)||
     /^(全部结构|all structures)\s*\(\d+\)$/.test(normalized))throw Error('这是系统保留名称，请换一个名称。')
  if(others.some(n=>key(n)===normalized))throw Error('已有同名结构，请换一个名称。')
  return name
}

export function structureName(id,alias){
  const index=id==='main'?1:Number(id.slice(3))+1
  return alias||((document.documentElement.lang==='en'?'Structure ':'结构 ')+index)
}

// Mol* restores its own tree references. Keep display names with that tree,
// independent of file order, and accept only names for live structure nodes.
export function bindSnapshotNames(state,rows,apply,invalidate){
  const capture=state.getSnapshot.bind(state),restore=state.setSnapshot.bind(state)
  state.getSnapshot=options=>{
    const snapshot=capture(options)
    if(snapshot.data)snapshot.bioDeskNames=rows().filter(r=>r.info.custom).map(r=>[r.ref,r.info.name])
    return snapshot
  }
  state.setSnapshot=async snapshot=>{
    const result=await restore(snapshot)
    if(snapshot.data&&Array.isArray(snapshot.bioDeskNames)){
      const entries=new Map(snapshot.bioDeskNames.filter(e=>Array.isArray(e)&&e.length===2))
      const used=[]
      for(const {ref,s} of rows()){
        let value=''
        if(entries.has(ref)){
          try{value=checkName(entries.get(ref),used);used.push(value)}
          catch{/* Ignore invalid or ambiguous aliases in an imported file. */}
        }
        apply(s,value)
      }
      invalidate()
    }
    return result
  }
}
