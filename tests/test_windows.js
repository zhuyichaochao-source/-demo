// Offline regression tests for the page, using the production browser scripts.
const {test}=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const crypto=require('node:crypto')
const fs=require('node:fs')
const path=require('node:path')
const code=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')
const fake=()=>({addEventListener(){},disabled:false,style:{setProperty(){}},classList:{toggle(){},add(){},remove(){}},
  setAttribute(){},replaceChildren(){},showModal(){this.open=true},close(){this.open=false}})
function environment(){
  const ids=new Map()
  const $=id=>{if(!ids.has(id))ids.set(id,fake());return ids.get(id)}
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
  const sent=[],online={pymol:false,vmd:false,chimerax:false}
  c.window.bioDesktop={context:()=>online.pymol?{}:null}
  c.window.analysisDesk={hasVMD:()=>online.vmd}
  c.window.bioChimeraX={context:()=>online.chimerax?{}:null}
  c.rawPost=async(route,body)=>{
    assert.equal(route,'links')
    sent.push(body)
    return {json:async()=>({seq:0})}
  }
  vm.runInNewContext(code('links.js'),c)
  return {c,$,sent,online,link:c.window.links}
}

test('the desktop panel has launchers and a read-only badge with no group controls',()=>{
  const {$,sent,c,link}=page()
  const html=code('index.html')
  const launcher=html.match(/<button[^>]*id="desktopApps"[^>]*>[^<]*/)?.[0]||''
  assert.match(launcher,/title="打开或定位桌面软件"/)
  assert.match(launcher,/>软件联动$/)
  const panel=html.match(/<dialog id="connections".*?<\/dialog>/s)[0]
  assert.doesNotMatch(panel,/checkbox|applySync|stopSync|syncState|syncHint/)
  assert.doesNotMatch(html,/id="cxSync"/)
  assert.equal($('projectMark').onclick,undefined)
  c.chosen.add(0)
  $('desktopApps').onclick()
  assert.equal($('connections').open,true)
  assert.equal($('badgeText').textContent,$('projectMark').textContent)
  $('closeConnections').onclick()
  assert.equal($('connections').open,false)
  assert.equal(sent.length,0)
  assert.equal(c.frameNo,2)
  assert.deepEqual([...c.chosen],[0])
  const launch=link.launch(true)
  assert.equal(launch.page,link.page)
  assert.equal(launch.frames,c.frames)
  assert.equal(launch.frame,3)
  assert.equal(launch.selected,undefined)
  assert.equal(link.launch(false).frames,undefined)
})

test('the desktop panel launches only the requested app and respects disabled launchers',()=>{
  const {$,sent}=page(),calls=[]
  for(const key of ['Mol','Vmd','Cx']){
    const launch=$('link'+key)
    launch.click=()=>calls.push(key)
    $('desktopApps').onclick()
    launch.disabled=true
    $('project'+key).onclick()
    assert.equal($('connections').open,true)
    launch.disabled=false
    $('project'+key).onclick()
    assert.equal($('connections').open,false)
  }
  assert.deepEqual(calls,['Mol','Vmd','Cx'])
  assert.equal(sent.length,0)
})

test('desktop status and project changes update the launcher labels without touching the web selection',async()=>{
  const {c,$,link,online,sent}=page()
  c.chosen.add(1)
  const labels=()=>['Mol','Vmd','Cx'].map(key=>$('project'+key).textContent)
  assert.deepEqual(labels(),['打开','打开','打开'])
  online.vmd=online.pymol=online.chimerax=true
  link.refresh()
  assert.deepEqual(labels(),['显示窗口','显示窗口','查看面板'])
  online.vmd=false
  link.refresh()
  assert.deepEqual(labels(),['显示窗口','打开','查看面板'])
  await new Promise(resolve=>setImmediate(resolve))
  assert.ok(sent.length && sent.every(s=>s.op==='status'&&!('selected' in s)&&!('frame' in s)))
  online.pymol=online.chimerax=false
  c.projectID=crypto.randomUUID()
  link.changed()
  link.refresh()
  assert.deepEqual(labels(),['打开','打开','打开'])
  assert.ok($('badgeText').textContent.endsWith(c.projectID.slice(0,6).toUpperCase()))
  assert.deepEqual([...c.chosen],[1])
  assert.equal(c.frameNo,2)
})

test('web scrubbing and playback stay local while a VMD window is attached',async()=>{
  const c=environment(),sent=[],moves=[]
  c.window.links={refresh(){},page:'owner',launch:()=>({page:'owner'})}
  c.frame=i=>{moves.push(i+1);c.frameNo=i}
  c.play=()=>{c.timer=1}
  c.stop=()=>{c.timer=null}
  c.post=c.rawPost=async(route,data)=>{
    sent.push({route,...data})
    return {json:async()=>({id:'vm',frame:1,total:4,playing:false,atom:9,pick:1})}
  }
  vm.runInNewContext(code('analysis.js'),c)
  const desk=c.window.analysisDesk
  c.chosen.add(0)
  await desk.openVMD()
  assert.equal(desk.hasVMD(),true)
  assert.equal(c.frameNo,2)
  await desk.jump(4)
  desk.playing(true)
  assert.equal(c.timer,1)
  desk.toggle()
  assert.equal(c.timer,null)
  await assert.rejects(desk.jump(5),/帧编号/)
  assert.deepEqual(moves,[4])
  assert.equal(sent.length,1)
  await desk.openVMD()
  assert.equal(sent.length,2)
  assert.deepEqual(sent.at(-1),{route:'tool',tool:'VMD',kind:'control',id:'vm',project:c.projectID,page:'owner',raise:true})
  assert.equal(c.frameNo,3)
  assert.deepEqual([...c.chosen],[0])
  desk.disconnect()
  assert.equal(desk.hasVMD(),false)
  assert.equal(sent.at(-1).detach,true)
})

test('shared model preferences exclude live selections, camera and playback state',async()=>{
  const c=environment(),sent=[]
  c.window.bioBlast={latest:()=>null}
  c.window.links={resuming:()=>false}
  c.rawPost=async(route,body)=>sent.push({route,...body})
  c.webSettings=()=>({provider:'local',model:'example',port:'11434'})
  c.chosen.add(1)
  vm.runInNewContext(code('analysis.js'),c)
  const publish=c.window.analysisDesk.publishProject
  publish()
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(sent.length,1)
  assert.equal(sent[0].route,'project')
  assert.equal(sent[0].project,c.projectID)
  assert.deepEqual(sent[0].settings,c.webSettings())
  for(const key of ['selected','camera','paint','frame','playing']){
    assert.ok(!(key in sent[0])&&!(key in sent[0].data))
  }
  c.chosen.clear();c.frameNo=0
  publish()
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(sent.length,1)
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
test('a desktop requests the current selection once without publishing it to idle waiters',async()=>{
  const c=environment(),sent=[],waiting=[]
  let serial=1,lookup=false
  c.window.bioDesktop={context:()=>({})}
  c.window.analysisDesk={hasVMD:()=>false}
  c.rawPost=async(route,body)=>{
    assert.equal(route,'links')
    sent.push(body)
    if(body.op==='wait')await new Promise(resolve=>waiting.push(resolve))
    return {json:async()=>({event:serial,seq:0,
      ...(lookup&&body.op==='status'?{lookup:{kind:'cx_selection',request:'now'}}:{})})}
  }
  c.chosen.add(0)
  vm.runInNewContext(code('links.js'),c)
  const settled=()=>new Promise(resolve=>setImmediate(resolve))
  await settled()
  assert.deepEqual(sent.map(s=>s.op),['status','wait'])
  assert.equal(sent[1].after,1)
  c.window.links.openSettings()
  await settled()
  assert.equal(sent.at(-1).op,'status')
  assert.equal(waiting.length,1)
  c.chosen.clear();c.chosen.add(1)
  serial=2;lookup=true;waiting.shift()()
  await settled()
  assert.deepEqual(sent.slice(-3).map(s=>s.op),['status','atoms','wait'])
  assert.deepEqual([...sent.at(-2).ids],[9])
  assert.equal(sent.at(-2).request,'now')
  assert.equal(sent.at(-1).after,2)
  assert.ok(sent.every(body=>!('selected' in body)&&!('frame' in body)))
  assert.equal(sent.filter(body=>'ids' in body).length,1)
})
