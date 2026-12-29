// Offline regression tests for the page, using the production browser scripts.
const {test}=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const crypto=require('node:crypto')
const fs=require('node:fs')
const path=require('node:path')
const code=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')
const fake=()=>({checked:false,disabled:false,style:{setProperty(){}},classList:{toggle(){},add(){},remove(){}},
  setAttribute(){},replaceChildren(){},showModal(){this.open=true},close(){this.open=false}})
function environment(){
  const ids=new Map()
  const $=id=>{if(!ids.has(id))ids.set(id,fake());return ids.get(id)}
  for(const [id,name] of [['syncWeb','web'],['syncMol','pymol'],['syncVmd','vmd']])$(id).value=name
  return {$,crypto,URL,MutationObserver:class {observe(){}},queueMicrotask,
    setTimeout:()=>1,clearTimeout(){},performance:{getEntriesByType:()=>[]},history:{replaceState(){}},
    location:{protocol:'http:',href:'http://127.0.0.1/'},document:{querySelector:()=>null,addEventListener(){}},
    window:{addEventListener(){},sampleDesk:{active:()=>false,refresh(){}}},
    idx:0,projectID:crypto.randomUUID(),chosen:new Set(),atoms:[{serial:7},{serial:9}],
    frames:['one','two','three','four'],frameSlot:0,frameNo:2,formats:{},samples:['three'],
    webSettings:()=>({provider:'rules'}),setInterval:()=>1,clearInterval(){},msg(){},timer:null,stop(){}}
}

function page(){
  const c=environment(),{$}=c
  let current=[],version=0,reply,online={vmd:true,pymol:true}
  const sent=[],changes=[]
  c.window.bioDesktop={context:()=>online.pymol?{}:null,syncChanged:()=>changes.push('pymol')}
  c.window.analysisDesk={hasVMD:()=>online.vmd,refreshStatus(){},syncChanged:()=>changes.push('vmd')}
  c.rawPost=async(route,body)=>{
    assert.equal(route,'links')
    sent.push(body)
    if(body.op==='sync'){current=body.members;version++}
    return {json:async()=>reply||{sync:current,version,seq:0}}
  }
  vm.runInNewContext(code('links.js'),c)
  const link=c.window.links
  function check(...names){
    for(const key of ['syncWeb','syncMol','syncVmd']){
      const box=$(key);box.checked=names.includes(box.value);box.onchange()
    }
  }
  return {c,$,sent,changes,online,link,check,apply:()=>$('applySync').onclick(),ignoreLate:d=>{reply=d}}
}

test('opening and drafting a sync group does not mutate any view',async()=>{
  const {link,$,check,sent,changes,apply}=page()
  assert.equal($('syncViews').textContent,'视图同步 · 关')
  $('syncViews').onclick()
  assert.equal($('connections').open,true)
  assert.ok(['syncWeb','syncMol','syncVmd'].every(id=>!$(id).checked))
  check('web')
  assert.equal($('applySync').disabled,true)
  check('web','pymol')
  assert.equal($('applySync').disabled,false)
  $('closeConnections').onclick()
  assert.equal(sent.length,0)
  assert.equal(link.enabled('pymol'),false)
  $('projectMark').onclick()
  assert.equal($('syncMol').checked,false)
  check('web','pymol')
  await apply()
  assert.equal(link.enabled('pymol'),true)
  assert.equal(link.enabled('vmd'),false)
  assert.deepEqual(changes,['pymol'])
  assert.equal($('applySync').disabled,true)
  assert.equal($('syncViews').textContent,'同步中 · 2 窗')
})

test('all opt-in combinations and stop have distinct web and desktop membership',async()=>{
  const {c,$,link,check,apply,ignoreLate}=page()
  for(const names of [['web','pymol'],['web','vmd'],['pymol','vmd'],['web','pymol','vmd']]){
    check(...names);await apply()
    for(const id of ['vmd','pymol']){
      assert.equal(link.participates(id),names.includes(id))
      assert.equal(link.enabled(id),names.includes(id)&&names.includes('web'))
    }
  }
  const version=link.stamp().version
  await $('stopSync').onclick()
  assert.equal($('syncViews').textContent,'视图同步 · 关')
  ignoreLate({sync:['web','pymol','vmd'],version})
  await link.poll()
  assert.equal(link.enabled('pymol'),false)
  assert.equal(link.enabled('vmd'),false)
  c.projectID=crypto.randomUUID();link.changed();link.refresh()
  assert.equal(link.stamp().version,-1)
  assert.equal($('stopSync').disabled,true)
})

test('a desktop that disappears and comes back never rejoins by itself',async()=>{
  const {link,$,online,check,apply}=page()
  check('web','pymol','vmd');await apply()
  online.vmd=false;link.refresh()
  assert.ok($('syncVmd').disabled)
  assert.equal(link.enabled('vmd'),false)
  assert.equal(link.enabled('pymol'),true)
  online.pymol=false;link.refresh()
  assert.equal($('syncViews').textContent,'视图同步 · 关')
  online.pymol=online.vmd=true;link.refresh()
  assert.equal(link.enabled('pymol'),false)
  assert.equal(link.enabled('vmd'),false)
})

function vmdDesk(){
  const c=environment(),sent=[],moves=[]
  let active=false,version=0,busy=false,resolve,pick=0,frame=1
  c.window.links={enabled:()=>active,participates:()=>active,refresh(){},launch:()=>({}),
    stamp:()=>({version}),revision:()=>version}
  c.frame=i=>{moves.push(i+1);c.frameNo=i}
  c.choose=ids=>{c.chosen=new Set(ids)}
  c.post=async(route,data)=>{
    sent.push(data)
    const report={id:'vm',frame:data.frame||frame,total:4,pick,playing:false,atom:9}
    if(busy){busy=false;await new Promise(done=>{resolve=done})}
    frame=report.frame
    return {json:async()=>report}
  }
  vm.runInNewContext(code('analysis.js'),c)
  const desk=c.window.analysisDesk
  return {c,desk,sent,moves,block:()=>{busy=true},release:()=>resolve(),pick:()=>pick++,
    set:on=>{active=on;version++;return desk.syncChanged()}}
}

test('independent VMD picks and before-opt-in picks are not applied to the browser',async()=>{
  const {c,desk,set,pick,sent}=vmdDesk()
  c.chosen.add(0)
  await desk.openVMD()
  pick();await desk.control()
  assert.equal(c.frameNo,2)
  assert.deepEqual([...c.chosen],[0])
  assert.equal(sent.at(-1).selected,undefined)
  await set(true)
  assert.equal(sent.at(-1).frame,3)
  assert.deepEqual([...sent.at(-1).selected],[7])
  assert.deepEqual([...c.chosen],[0])
  pick();await desk.control()
  assert.deepEqual([...c.chosen],[1])
  await set(false)
  await desk.jump(4)
  assert.equal(c.frameNo,3)
  assert.equal(sent.at(-1).frame,undefined)
})

test('new scrub supersedes an older poll and older drag without flicker',async()=>{
  const {c,desk,sent,moves,block,release,set}=vmdDesk()
  await desk.openVMD();await set(true)
  sent.length=0;block()
  const first=desk.control({frame:1})
  const second=desk.control({frame:2})
  const third=desk.control({frame:4})
  release()
  await Promise.all([first,second,third])
  assert.deepEqual(sent.map(d=>d.frame),[1,4])
  assert.deepEqual(moves,[4])
  assert.equal(c.frameNo,3)
})

test('stop during a pending poll cancels queued playback and old frame writes',async()=>{
  const {c,desk,sent,moves,block,release,set}=vmdDesk()
  await desk.openVMD();await set(true)
  sent.length=0;block()
  const first=desk.control({frame:1})
  const second=desk.control({frame:4,playing:true})
  await set(false);release()
  await Promise.all([first,second])
  assert.deepEqual(sent.map(d=>d.frame),[1])
  assert.deepEqual(moves,[])
  assert.equal(c.frameNo,2)
})

test('24-frame sample preserves atom identities, first frame and rigid distances',()=>{
  const c=environment()
  c.make=fake
  vm.runInNewContext(code('sample.js'),c)
  const pdb=JSON.parse(code('models.js').split(/=(.*)/s)[1])[0]
  const frames=c.window.sampleDesk.spinFrames(pdb)
  const rows=source=>source.split('\n').filter(l=>/^(ATOM  |HETATM)/.test(l))
  const original=rows(pdb)
  const xyz=l=>[30,38,46].map(i=>+l.slice(i,i+8))
  const distance=lines=>Math.hypot(...xyz(lines[0]).map((x,i)=>x-xyz(lines[100])[i]))
  assert.equal(frames.length,24)
  assert.equal(original.length,327)
  assert.deepEqual(rows(frames[0]).map(xyz),original.map(xyz))
  for(const frame of frames){
    const lines=rows(frame)
    assert.deepEqual(lines.map(l=>l.slice(0,27)),original.map(l=>l.slice(0,27)))
    assert.ok(Math.abs(distance(lines)-distance(original))<.002)
  }
})
test('versioned desktop waits publish fresh state on wake and never block owner interaction',async()=>{
  const c=environment(),sent=[],waiting=[]
  let serial=1,lookup=false
  c.window.bioDesktop={context:()=>({}),syncChanged(){}}
  c.window.analysisDesk={hasVMD:()=>false,refreshStatus(){},syncChanged(){}}
  c.rawPost=async(route,body)=>{
    assert.equal(route,'links')
    sent.push(body)
    if(body.op==='wait')await new Promise(resolve=>waiting.push(resolve))
    return {json:async()=>({version:0,event:serial,seq:0,sync:[],
      ...(lookup&&body.op==='poll'?{lookup:{kind:'cx_selection',request:'now'}}:{})})}
  }
  vm.runInNewContext(code('links.js'),c)
  const settled=()=>new Promise(resolve=>setImmediate(resolve))
  await settled()
  assert.deepEqual(sent.map(s=>s.op),['poll','wait'])
  assert.equal(sent[1].after,1)
  assert.ok(!('selected' in sent[1]))
  c.chosen.add(0)
  await c.window.links.poll()
  assert.deepEqual([...sent.at(-1).selected],[7])
  assert.equal(waiting.length,1)
  c.chosen.clear();c.chosen.add(1)
  serial=2;lookup=true;waiting.shift()()
  await settled()
  assert.deepEqual(sent.slice(-3).map(s=>s.op),['poll','atoms','wait'])
  assert.deepEqual([...sent.at(-2).ids],[9])
  assert.equal(sent.at(-1).after,2)
})
