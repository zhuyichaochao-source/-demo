// Synthetic points only. Test the same module loaded in the browser.
const test=require('node:test'),assert=require('node:assert/strict'),path=require('node:path')
global.window={}
require('../geometry.js')
const M=window.bioMath,fs=require('node:fs')
const close=(x,y,t=1e-8)=>assert.ok(Math.abs(x-y)<t,x+' differs from '+y)
const vec=(a,b)=>a.forEach((x,i)=>close(x,b[i]))
const pts=[[1,0,0],[0,0,0],[0,1,0],[0,1,1]]
const data=()=>M.dataset([2,3,7,11].map(serial=>({serial,atom:'X',element:'X'})),
  [pts,pts.map(([x,y,z])=>[x+3,y-2,z+1]),pts.map(([x,y,z])=>[-y+3,x-2,z+1])],'xyz')
const serials=(d,k)=>M.indices(d,k)
const ix=[0,1,2,3]

test('model rotation about an origin, arbitrary pivot or selected center preserves the other points',()=>{
  const original=data(),e=M.editor(original)
  const frame=no=>e.data.frames[no-1]
  e.change('rotate',[0],['z',90,'origin'],1,'current')
  vec(frame(1)[0],[0,1,0])
  assert.deepEqual(frame(1).slice(1),pts.slice(1))
  assert.deepEqual(frame(2),original.frames[1])
  e.rollback()
  e.change('rotate',[0],['x',-90,'#7'],1,'current')
  vec(frame(1)[0],[1,1,1])
  e.rollback()
  e.change('rotate',[0],['1,1,0',180,'0,0,0'],1,'current')
  vec(frame(1)[0],[0,1,0])
  e.rollback()
  e.change('rotate',ix,['y',142,'center'],3,'all')
  for(let i=0;i<3;i++){
    vec(M.center(frame(i+1)),M.center(original.frames[i]))
    close(M.measure('rmsd',frame(i+1),original.frames[i]),0)
  }
  e.reset()
  assert.deepEqual(e.data.frames,original.frames)
  assert.deepEqual(pts[0],[1,0,0])
})

test('multi-frame edits are atomic, have independent undo and never alter source bytes',()=>{
  const original=data(),e=M.editor(original)
  const saved=JSON.stringify(original.frames)
  e.change('translate',[0,2],[1.25,-5,3],2,'all')
  vec(e.data.frames[1][0],[5.25,-7,4])
  assert.equal(JSON.stringify(original.frames),saved)
  e.change('translate',[1],[0,0,1],3,'current')
  e.rollback();e.rollback()
  assert.equal(JSON.stringify(e.data.frames),saved)
  // The second frame would exceed the coordinate bound. Reject every frame.
  assert.throws(()=>e.change('translate',[0],[999999998,0,0],1,'all'),/超出/)
  assert.equal(e.depth,0)
  assert.equal(JSON.stringify(e.data.frames),saved)
  assert.throws(()=>e.change('rotate',ix,['0,0,0',90,'center'],1,'current'),/方向/)
  assert.throws(()=>e.change('rotate',ix,['x',Infinity,'origin'],1,'current'),/角度/)
  assert.throws(()=>e.change('translate',ix,[1,NaN,3],1,'current'),/有限/)
  assert.throws(()=>e.change('rotate',ix,['z',90,'#8'],1,'current'),/没有原子/)
  assert.throws(()=>e.rollback(),/没有可撤销/)
  for(let i=0;i<14;i++)e.change('translate',[1],[2,0,0],1,'current')
  assert.equal(e.depth,12)
  for(let i=0;i<12;i++)e.rollback()
  assert.equal(e.edits,2)
  e.reset();assert.equal(e.edits,0)
  assert.deepEqual(e.data.frames,original.frames)
})

test('ordered geometry, signed torsions, undefined angles and non-contiguous serials',()=>{
  close(M.measure('distance',pts.slice(0,2)),1)
  close(M.measure('angle',pts.slice(0,3)),90)
  close(M.measure('dihedral',pts),-90)
  close(M.measure('dihedral',[...pts.slice(0,3),[0,1,-1]]),90)
  close(M.measure('rg',[[-1,0,0],[1,0,0]]),1)
  assert.throws(()=>M.measure('distance',pts),/2 个/)
  assert.throws(()=>M.measure('angle',[[0,0,0],[0,0,0],[0,1,0]]),/无定义/)
  assert.throws(()=>M.measure('dihedral',[[1,0,0],[0,0,0],[2,0,0],[0,1,0]]),/无定义/)
  assert.deepEqual(serials(data(),'#11,#2,#3'),[3,0,1])
  for(const name of ['#2,#2','#0','#8','%object and chain "A"'])assert.throws(()=>serials(data(),name))
})

test('equal-weight rigid-fit RMSD removes only translation and proper rotations',()=>{
  const track=data()
  const raw=M.series(track,'raw_rmsd',ix,1,0,1)
  close(raw.values[1],Math.sqrt(14),1e-6)
  assert.deepEqual(M.series(track,'rmsd',ix,1,0,2).values,[0,0,0])
  assert.ok(M.measure('rmsd',pts,pts.map(([x,y,z])=>[-x,y,z]))>.1)
  close(M.measure('rmsd',pts,pts.map(([x,y,z])=>[x,-y,-z])),0)
  close(M.measure('rmsd',[[2,3,4]],[[8,1,0]]),0)
  close(M.measure('rmsd',[[0,0,0],[0,2,0]],[[0,0,0],[4,0,0]]),1)
  assert.throws(()=>M.series(track,'rmsd',ix,1,0,4),/帧号/)
  assert.throws(()=>M.series(track,'rg',ix,3,2,1),/起始帧/)
  assert.throws(()=>M.series(track,'distance',[0,1],0,2,1),/帧号/)
})

test('inclusive windows, first ties and circular means across the ±180 boundary',()=>{
  const track=data()
  const r=M.series(track,'x',[0],2,0,1)
  assert.deepEqual(r.values,[4,3]);assert.equal(r.min_frame,3);assert.equal(r.max_frame,2)
  const tied=M.series(track,'distance',[0,1],1,0,1)
  assert.equal(tied.min_frame,1);assert.equal(tied.max_frame,1)
  track.frames=[-1,1].map(z=>[...pts.slice(0,3),[-1,1,z*.01]])
  const angle=M.series(track,'dihedral',ix,1,0,1)
  assert.equal(Math.abs(angle.circular_mean),180)
  assert.ok(!('mean' in angle))
  track.frames=[-1,1].map(z=>[...pts.slice(0,3),[0,1,z]])
  assert.equal(M.series(track,'dihedral',ix,1,0,1).circular_mean,null)
})

const a='ATOM      2  CA  GLY A   1       0.000   0.000   0.000  1.00 10.00           C'
const b='ATOM     10  CA  GLY B   1       0.000   5.000   0.000  1.00 10.00           C'
const pdb=[a,b,'END'].join('\n')
test('PDB and XYZ exports survive a round trip with explicit atom identities',()=>{
  const text='MODEL 1\n'+pdb+'\nENDMDL\nMODEL 2\n'+pdb+'\nENDMDL\nEND\n'
  const track=M.parse('track.pdb',text),e=M.editor(track)
  e.change('translate',[1],[1.123456,0,-3],2,'current')
  const round=M.parse('export.pdb',M.toPDB(e.data,track.blocks))
  assert.equal(round.atoms[1].serial,10)
  vec(round.frames[0][1],[0,5,0]);vec(round.frames[1][1],[1.123,5,-3])
  const preview=M.legacy(e.data,'preview_translate',['current',10,'y',5],2)
  assert.deepEqual(preview.result,[1.123456,10,-3])
  assert.equal(M.legacy(e.data,'pdb_distance',['current',2,10,1]).result,5)
  const xyz=M.parse('export.xyz',M.toXYZ(e.data))
  vec(xyz.frames[1][1],[1.123456,5,-3])
  e.change('translate',[0],[100000,0,0],1,'current')
  assert.throws(()=>M.toPDB(e.data,track.blocks),/定宽/)
  assert.throws(()=>M.parse('bad.pdb',text.replace(b,a)),/身份|重复/)
  assert.throws(()=>M.parse('bad.pdb','MODEL 1\n'+pdb),/ENDMDL/)
  assert.throws(()=>M.parse('bad.xyz','2\nf1\nX 1 2 3\nX 0 1'),/不完整/)
  assert.throws(()=>M.parse('bad.xyz','1\nf1\nC 1 2 3\n1\nf2\nO 4 5 6'),/顺序/)
  assert.throws(()=>M.parse('bad.xyz','1\nf1\nX 1 2 NaN'),/无效/)
  assert.throws(()=>M.parse('bad.xyz','1\nf1\nX 0 0 0\n'.repeat(121)),/120/)
  assert.throws(()=>M.parse('bad.crd','1\n1 2'),/不完整/)
})

const cases=process.env.BIODESK_V18_CASES
test('legacy trajectory and coordinate-card replay using the original calls',{
  skip:!cases?'optional V18 cases not installed':false
},async t=>{
  const input=fs.createReadStream(cases).pipe(require('node:zlib').createGunzip())
  const lines=require('node:readline').createInterface({input})
  const operations=new Set()
  let matched=0,rejected=0
  for await(const line of lines){
    const r=JSON.parse(line)
    for(const {backend,operation,arguments:args,receipt} of r.measurements){
      if(!['charmm','vmd'].includes(backend))continue
      const name=args[0],read=()=>M.parse(name,r.attachments[name])
      assert.ok(M.classic[backend].includes(operation))
      operations.add(operation)
      if(receipt.ok){
        const {text,...actual}=M.legacy(read(),operation,args)
        assert.deepEqual(actual,receipt)
        assert.ok(text.includes(name));matched++
      }else{
        assert.equal(receipt.error,'invalid_format')
        assert.throws(read,/不完整/);rejected++
      }
    }
  }
  t.diagnostic(operations.size+' operations, '+matched+' matched, '+rejected+' rejected')
  assert.deepEqual([operations.size,matched,rejected],[13,6235,296])
})

test('center and fit edit only requested atoms and frames, with reversible edits',()=>{
  const original=data(),ed=M.editor(original),d=ed.data
  ed.change('center_coordinates',[0,1,2],[3,-1,2],2,'all')
  for(let j=0;j<3;j++){
    vec(M.center(d.frames[j].slice(0,3)),[3,-1,2])
    vec(d.frames[j][3],original.frames[j][3])
  }
  ed.rollback()
  ed.change('align_coordinates',ix,[1],3,'current')
  d.frames[2].forEach((p,i)=>vec(p,pts[i]))
  assert.deepEqual(d.frames[1],original.frames[1])
  ed.change('align_coordinates',[0,1,2],[1],2,'all')
  d.frames.forEach(f=>f.slice(0,3).forEach((p,i)=>vec(p,pts[i])))
  vec(d.frames[1][3],original.frames[1][3])
  ed.reset()
  assert.deepEqual(d.frames,original.frames)
  assert.throws(()=>ed.change('align_coordinates',[0,1],[1],3,'current'),/不唯一/)
  const line=pts.map((p,i)=>[0,i,0])
  const deg=M.editor(M.dataset(original.atoms,[pts,line,pts],'xyz'))
  assert.throws(()=>deg.change('align_coordinates',ix,[1],1,'all'),/不唯一/)
  assert.deepEqual(deg.data.frames,[pts,line,pts])
  assert.equal(deg.edits,0)
})

test('per-atom RMSF uses a temporal mean, optional proper fit and stable serial order',()=>{
  const d=data()
  const fit=M.fluctuations(d,ix,1,0,2)
  assert.deepEqual(fit.atoms.map(a=>a.value),[0,0,0,0])
  assert.equal(fit.max_serial,2)
  assert.equal(fit.min_serial,2)
  const raw=M.fluctuations(d,[3,0],1,2,0)
  assert.deepEqual(raw.atoms.map(a=>a.serial),[11,2])
  close(raw.min,Math.sqrt(14)/2,1e-6)
  assert.equal(raw.max_serial,11)
  assert.equal(raw.frames,2)
  d.frames[1][2]=[0,1,0]
  assert.equal(M.fluctuations(d,[2],1,2,0).mean,0)
  assert.throws(()=>M.fluctuations(d,[1],1,2,1),/不唯一/)
  assert.throws(()=>M.fluctuations(d,ix,1,1,0),/至少/)
  assert.throws(()=>M.fluctuations(d,ix,1,3,4),/帧号/)
})
