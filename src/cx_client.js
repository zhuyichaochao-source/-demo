// Only BioDesk's loopback service receives the atom table. No script, path,
// session data or model credentials are part of the request body.
const errors={
  input:'当前结构无法转换为 ChimeraX 表面。',
  limit:'结构超出本机表面计算限制，请载入更小的结构。',
  unavailable:'未找到本机 ChimeraX 或所需依赖。',
  busy:'ChimeraX 正在计算，请稍后重试。',
  timeout:'本机 ChimeraX 表面计算超时。',
  atom_map:'表面与原子无法可靠对应。',
  esp:'无法为此结构可靠分配电荷，未显示静电势。',
  surface:'未能生成 ChimeraX 表面，请检查结构。',
  output:'ChimeraX 未返回有效的表面网格。',
  session:'服务已更换，请从 BioDesk 启动器重新打开。'
}
function decode(buffer,mode){
  if(buffer.byteLength<12)throw Error(errors.output)
  const [signature,n,m]=new Uint32Array(buffer,0,3)
  if(signature!==0x31535843||!n||!m||12+n*31+m*12!==buffer.byteLength)throw Error(errors.output)
  let offset=12
  const take=(T,count)=>{
    const values=new T(buffer,offset,count)
    offset+=values.byteLength
    return values
  }
  return {mode,vertices:take(Float32Array,3*n),normals:take(Float32Array,3*n),
    triangles:take(Uint32Array,3*m),atomIds:take(Uint32Array,n),colors:take(Uint8Array,3*n)}
}
export async function getSurface(cif,mode,signal,retry=0){
  const body={cif,mode}
  const r=await (window.deskLink?.cxSurface?.(body,signal)??fetch('/cx-surface',{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal}))
  if(!r.ok){
    const code=r.status===403?'session':r.status===413?'limit':(await r.json().catch(()=>({}))).error
    if(code==='busy'&&retry<6&&!signal.aborted){
      await new Promise(done=>setTimeout(done,Math.min(300*2**retry,2200)))
      if(!signal.aborted)return getSurface(cif,mode,signal,retry+1)
    }
    throw Error(Object.hasOwn(errors,code)?errors[code]:errors.surface)
  }
  return decode(await r.arrayBuffer(),mode)
}

// Draw on the annotation plane so BioDesk PNGs and thumbnails carry their units.
export function drawScale(g,ratio){
  const width=Math.min(214*ratio,g.canvas.width*.52),k=width/214
  if(width<60)return
  g.save()
  g.translate(Math.min(84*ratio,(g.canvas.width-width)/2),g.canvas.height-12*ratio-54*k)
  g.scale(k,k)
  g.fillStyle='rgba(255,255,255,.94)'
  g.fillRect(0,0,214,54)
  const heat=g.createLinearGradient(10,0,204,0)
  heat.addColorStop(0,'#f00');heat.addColorStop(.5,'#fff');heat.addColorStop(1,'#00f')
  g.fillStyle=heat;g.fillRect(10,22,194,9)
  g.strokeStyle='#45474966';g.lineWidth=.6;g.strokeRect(10,22,194,9)
  g.fillStyle='#1b2932';g.font='500 12px system-ui';g.textAlign='left'
  g.fillText('ChimeraX  ·  kcal/(mol·e)',10,15)
  g.fillText('−10',10,46);g.textAlign='center';g.fillText('0',107,46)
  g.textAlign='right';g.fillText('+10',204,46);g.restore()
}
