const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const path=require('node:path')
const window={}
new Function('window',fs.readFileSync(path.join(__dirname,'..','md_files.js'),'utf8'))(window)
const api=window.mdFiles

function fixture(){
  const parts=[]
  function record(data){
    const len=Buffer.alloc(4)
    len.writeInt32LE(data.length)
    parts.push(len,data,len)
  }
  const header=Buffer.alloc(84)
  header.write('CORD')
  for(const [index,value] of [[4,2],[8,100],[12,100],[16,200],[44,1],[80,24]])header.writeInt32LE(value,index)
  header.writeFloatLE(.040909659,40)
  record(header);record(Buffer.alloc(84));record(Buffer.from([2,0,0,0]))
  for(const n of [0,1]){
    record(Buffer.alloc(48))
    for(const k of [1,2,3]){
      const data=Buffer.alloc(8);data.writeFloatLE(n+k,0);data.writeFloatLE(n+k+3,4);record(data)
    }
  }
  return Uint8Array.from(Buffer.concat(parts)).buffer
}
test('DCD clock starts at its first sampled step; positions are interleaved by atom',()=>{
  const data=api.validate(api.dcd(fixture(),'demo'))
  assert.deepEqual([...data.coords],[1,2,3,4,5,6,2,3,4,5,6,7])
  assert.deepEqual(data.rows.map(row=>row[0]),[100,200])
  assert(Math.abs(data.rows[1][1]-.4)<1e-6)
  assert.throws(()=>api.dcd(fixture().slice(0,-2),'truncated'),/DCD/)
  assert.throws(()=>api.validate(api.dcd(fixture(),'wrong','ATOM      1')),/原子数/)
})

test('XTC reads embedded step and time even when VMD reports zeros',()=>{
  const bytes=new ArrayBuffer(136),v=new DataView(bytes)
  for(const [offset,i] of [[0,0],[68,1]]){
    v.setInt32(offset,1995);v.setInt32(offset+4,1);v.setInt32(offset+8,i*250)
    v.setFloat32(offset+12,i*.5);v.setInt32(offset+52,1)
  }
  assert.deepEqual(api.xtcClock(bytes).rows.map(r=>r.slice(0,2)),[[0,0],[250,.5]])
  assert.throws(()=>api.xtcClock(bytes.slice(0,-1)),/截断/)
})

test('NAMD does not shift temperature by the extra step-zero row',()=>{
  const data=api.dcd(fixture(),'NAMD')
  const rows=api.measurements('ETITLE: TS TEMP TOTAL KINETIC POTENTIAL\nENERGY: 0 300 3 2 1\nENERGY: 100 110 4 3 1\nENERGY: 200 102 8 6 2')
  api.align(data,rows)
  assert.deepEqual(data.rows.map(r=>r.slice(2)),[[110,1,3,4],[102,2,6,8]])
  const loaded=api.unpack(JSON.parse(api.pack(data)))
  assert.deepEqual(loaded.rows,data.rows)
  assert.deepEqual(loaded.coords,data.coords)
  assert.throws(()=>api.align(data,rows.concat([rows[1]])),/重复/)
  assert.throws(()=>api.align(data,[[200,9,100,0,0,0]]),/时间不同/)
})

test('GROMACS XVG converts ns to ps and kJ/mol to kcal/mol',()=>{
  const text='@ xaxis label "Time (ns)"\n@ s0 legend "Potential"\n@ s1 legend "Total Energy"\n@ s2 legend "Temperature"\n0.1 4.184 8.368 98'
  assert.deepEqual(api.measurements(text),[[null,100,98,1,null,2]])
})
test('CSV and CHARMM logs use the same normalized fields',()=>{
  const csv='step,time_ps,temperature_K,potential_kcal_mol,kinetic_kcal_mol,total_kcal_mol\n10,0.02,101,-7,4,-3'
  assert.deepEqual(api.measurements(csv),api.measurements('DYNA> 10 0.02 -3 4 -7 101'))
})
test('input packages never accept a changed command or missing parameter file',async()=>{
  const example={format:'BioDesk-input-1',engine:'NAMD',preset:'argon500',temperature:100,steps:1000,files:{'argon.namd':'run 1000','argon.prm':'fixed'}}
  const input=files=>[{name:'simulation.bdrun',size:200,text:async()=>JSON.stringify({...example,files})}]
  const params=await api.parameters(input(example.files),async()=>example)
  assert.deepEqual(params,{engine:'NAMD',steps:1000,temperature:100})
  await assert.rejects(api.parameters(input({...example.files,'argon.namd':'changed'}),async()=>example),/不一致/)
  await assert.rejects(api.parameters(input({'argon.namd':'run 1000'}),async()=>example),/缺少/)
})


test('numeric recording exports a DCD that excludes the PDB initial frame',()=>{
  const rows=[0,5,10].map(n=>[n,n*.001,null,null,null,null])
  const coords=Float32Array.from({length:18},(_,i)=>i/2)
  const data={atoms:2,rows,coords,initial:true}
  for(const cell of [null,24]){
    const next=api.dcd(api.toDCD({...data,cell}),'saved')
    assert.deepEqual(next.coords,coords.slice(6))
    assert.deepEqual(next.rows.map(r=>r[0]),[5,10])
    assert(Math.abs(next.rows[1][1]-.01)<1e-6)
  }
  rows[2][1]=.055
  assert.throws(()=>api.toDCD(data),/时间/)
  rows[2][1]=null
  assert.equal(api.dcdClock(data),null)
})
