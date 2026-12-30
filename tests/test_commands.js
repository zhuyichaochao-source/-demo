// Offline checks for the production input handlers and desktop button. Run with node --test.
const test=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const fs=require('node:fs')
const path=require('node:path')
const script=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')
const html=script('index.html')

function composer(storage={}){
  const field=new EventTarget()
  const controls={commandPalette:{open:false},curveBox:{hidden:true},go:{disabled:false}}
  const type=value=>{field.value=value;field.dispatchEvent(new Event('input'))}
  type('')
  const context={
    field,Event,document:{addEventListener(){},activeElement:field,createElement:()=>({})},$:id=>controls[id],
    saved:key=>storage[key]||'',save:(key,value)=>{storage[key]=value},
    location:{protocol:'http:'},formats:{},idx:0,frameSlot:undefined,frames:[],chosen:new Set(),
    inventory:{tools:{}},labels:['丝带','球棍','空间填充','线框'],mode:0,software:{value:'PyMOL'},
    provider:{value:'rules'},webSettings:()=>({provider:context.provider.value,model:'test',port:'11434'}),
    frameNo:0,timer:null,spin:false,dyes:new Map(),historyColors:[],hiddenAtoms:new Set(),tint:'',
    residues:{size:46},atoms:{length:327},setTimeout,clearTimeout,
    window:{bioFlow:{enabled:true,attachments:()=>[]},bioDesktop:{context:()=>null},bioBlast:{latest:()=>null},
      analysisDesk:{context:()=>({}),hasVMD:()=>false}},
  }
  vm.runInNewContext(script('recommendations.js'),context)
  return {field,type,context,controls}
}

test('typing leaves the draft alone and only the open command palette requests a ranking',()=>{
  const {context:c,controls,field,type}=composer({completionKey:'Tab','completionKey.v2':'Space'})
  assert.doesNotMatch(html,/completionHint|completionLabel|completionKey|completion[.]js|aria-autocomplete="inline"/)
  let scheduled=0
  c.setTimeout=()=>++scheduled
  c.provider.value='cloud'
  const r=c.window.recommendations
  r.setAuto(true)
  field.dispatchEvent(new Event('focus'))
  type('打开 Py')
  r.record('select')
  assert.equal(scheduled,0)
  assert.equal(field.value,'打开 Py')
  controls.commandPalette.open=true
  r.schedule()
  assert.equal(scheduled,1)
})

test('command suggestions describe molecular surface independently of its spacefill base mode',()=>{
  const {context:c}=composer()
  c.mode=2
  c.inventory.tools.PyMOL=true
  c.window.bioRenderer={appearance:{surface:true}}
  for(const style of ['表面','ChimeraX 表面','静电势着色']){
    c.quickStyleState=()=>({style,illustrative:false,lighting:'标准光照'})
    const {context,options}=c.window.recommendations.snapshot()
    assert.equal(context.mode,style)
    assert.ok(!options.some(o=>o.id==='render'))
  }
  c.window.bioRenderer.appearance.surface=false
  c.quickStyleState=()=>({style:'空间填充',illustrative:false,lighting:'标准光照'})
  assert.ok(c.window.recommendations.snapshot().options.some(o=>o.id==='render'))
})

test('PyMOL opens without a model, raises its own window and reconnects by address only',async()=>{
  assert.match(html.match(/<header hidden>.*?<\/header>/s)[0],/id="open".*id="linkMol"[^>]*>打开 PyMOL/s)
  const controls={linkMol:{classList:{add(){},remove(){}}},desktopStatus:{},desktopText:{},unlink:{}}
  const calls=[],address={project:'project',page:'page',id:'session'}
  const data={id:address.id,summary:{atoms:1,selected:0,objects:['BioDesk'],selections:[]}}
  const settings={provider:'cloud',model:'',shortcut:'off'}
  const context={
    window:{links:{page:address.page,launch:()=>({page:address.page}),refresh(){}}},$:id=>controls[id],
    location:{protocol:'http:'},chosen:new Set([0]),formats:{},idx:0,samples:['structure'],
    projectID:address.project,webSettings:()=>settings,msg(){},
    post:async(route,body)=>{
      calls.push({route,...body})
      return {json:async()=>data}
    }
  }
  vm.runInNewContext(script('desktop.js'),context)
  await controls.linkMol.onclick()
  assert.equal(controls.linkMol.textContent,'显示 PyMOL')
  assert.deepEqual(calls,[{route:'desktop',op:'open',project:'project',page:'page',pdb:'structure',settings}])
  await controls.linkMol.onclick()
  assert.deepEqual(calls[1],{route:'desktop',op:'raise',...address})
  assert.equal(controls.linkMol.disabled,false)
  assert.deepEqual([...context.chosen],[0])
  const desk=context.window.bioDesktop
  desk.closed(address.id)
  assert.equal(desk.context(),null)
  await desk.join(address.id)
  assert.equal(calls.length,2,'a late response cannot reopen a closed session')
  const next={...address,id:'other'}
  data.id=next.id
  await desk.join(next.id)
  assert.deepEqual(calls[2],{route:'desktop',op:'status',...next})
  assert.equal(desk.context().atoms,1)
  controls.unlink.onclick()
  assert.deepEqual(calls[3],{route:'desktop',op:'detach',...next})
  assert.equal(desk.context(),null)
})

test('the VMD header opens the current PDB or frames once without sending a prompt, then raises it',async()=>{
  assert.match(html.match(/<header hidden>.*?<\/header>/s)[0],/id="linkMol".*id="linkVmd"[^>]*>打开 VMD/s)
  for(const total of [1,7]){
    const el=()=>({classList:{toggle(){}},replaceChildren(){}})
    const controls=Object.fromEntries(['linkVmd','tasks','taskPanel','tasksClose','tasksClear','desktop','trackVmd','play'].map(k=>[k,el()]))
    const calls=[],events=[]
    let frame=1
    const context={
      window:{recommendations:{refresh(){},record:a=>events.push(a)},links:{page:'page',launch:()=>({page:'page'}),refresh(){}}},$:id=>controls[id],
      location:{protocol:'http:'},formats:{},idx:0,chosen:new Set(),atoms:[],samples:['current'],projectID:'project',
      timer:null,frameNo:total===1?0:3,frameSlot:total===1?undefined:0,frames:total===1?[]:Array(total).fill('frame'),
      webSettings:()=>({provider:'cloud',model:'',shortcut:'off'}),msg(){},stop(){},
      setInterval:()=>1,clearInterval(){},setTimeout,
      post:async (route,body)=>{
        calls.push({route,...body})
        if(body.frame)frame=body.frame
        return {json:async()=>({id:'session',text:'ready',frame,total,playing:false})}
      }
    }
    context.rawPost=context.post
    vm.runInNewContext(script('analysis.js'),context)
    const button=controls.linkVmd
    await Promise.all([button.onclick(),button.onclick()])
    assert.equal(button.textContent,'显示 VMD')
    assert.equal(button.disabled,false)
    assert.equal(calls[0].desktop,true)
    assert.equal(calls[0].pdb,'current')
    assert.equal(calls[0].frames?.length,total===1?undefined:total)
    assert.equal(calls.length,1)
    assert.equal(calls[0].selected,undefined)
    assert.equal(calls[0].settings.provider,'cloud')
    await button.onclick()
    assert.equal(calls.length,2)
    assert.ok(calls.every(c=>c.route==='tool'&&c.tool==='VMD'&&!c.query))
    assert.deepEqual(calls[1],{route:'tool',tool:'VMD',kind:'control',id:'session',page:'page',project:'project',raise:true})
    assert.equal(context.frameNo,total===1?0:3)
    assert.deepEqual(events,['openVmd'])
  }
})

test('immediate recommendations follow selection, measurement, coloring and playback',()=>{
  const {context:c,type,field}=composer()
  const r=c.window.recommendations
  const top=()=>r.snapshot().options[0].id
  c.chosen=new Set([1,2]);r.record('select')
  assert.equal(top(),'measure')
  assert.equal(r.snapshot().options[0].text,'测量选中原子的距离')
  r.record('measure');assert.equal(top(),'focus')
  c.chosen.clear();c.dyes.set(1,'red');c.historyColors.push([]);r.record('paint')
  assert.equal(top(),'undo')
  c.frameSlot=0;c.frames=Array(7).fill('raw xyz');c.software.value='VMD';r.record('trajectory')
  assert.equal(top(),'openVmd')
  c.timer=1;r.record('play');assert.equal(top(),'pause')
  c.timer=null;c.window.analysisDesk.hasVMD=()=>true;c.frameNo=3;r.record('pause')
  assert.equal(top(),'current')
  type('跳到');r.refresh();assert.equal(field.value,'跳到')
  assert.ok(r.snapshot().options.some(o=>o.text==='跳到第 5 帧'))
  c.window.analysisDesk.context=()=>({curve:{file:'secret',point:{x:12.3}}});r.record('point')
  assert.equal(top(),'point')
  c.window.bioFlow.attachments=()=>[{backend:'namd',kind:'table',hasTemp:true}]
  r.record('attach');assert.equal(top(),'table')
  assert.ok(r.snapshot().options.some(o=>o.id==='temperature'))
  c.window.bioFlow.attachments=()=>[];r.record('file')
  assert.ok(!r.snapshot().options.some(o=>o.id==='temperature'))
})

test('agent selection, undo and history suggestions respect mode, capacity and local data',async()=>{
  const {context:c,type,field}=composer()
  const r=c.window.recommendations
  const ids=()=>r.snapshot().options.map(o=>o.id)
  const local=['localSticks','localSpheres','localLines','localReset','saveSelection']
  let name='site2'
  c.window.bioSelection={nextName:()=>name,context:()=>({saved:[{name:'private-pick'}]})}
  c.window.bioFlow.hasHistory=()=>false
  assert.ok(!ids().some(id=>[...local,'undo','history'].includes(id)))
  c.chosen.add(1);c.chosen.add(2);r.record('select')
  assert.deepEqual([...ids().slice(0,5)],['measure','dye','focus','scene','clear'])
  assert.ok(local.every(id=>ids().includes(id)))
  type('保存选区')
  name='site3'
  r.refresh()
  assert.equal(r.snapshot().options.find(o=>o.id==='saveSelection').text,'保存选区为 site3')
  assert.equal(field.value,'保存选区')
  c.historyColors.push([]);c.window.bioFlow.hasHistory=()=>true
  assert.equal(ids().filter(id=>id==='undo').length,1)
  assert.ok(ids().includes('history'))
  c.provider.value='cloud'
  let payload
  c.rawPost=async(route,body)=>{
    payload=body
    return {json:async()=>({rank:['saveSelection','localSticks','history']})}
  }
  await r.ask()
  assert.ok(payload.choices.includes('saveSelection'))
  assert.doesNotMatch(JSON.stringify(payload),/site3|private-pick|保存选区/)
  assert.equal(ids()[0],'saveSelection')
  name=''
  assert.ok(!ids().includes('saveSelection'))
  c.window.bioFlow.enabled=false
  assert.ok(!ids().some(id=>[...local,'history'].includes(id)))
  c.dyes.set(1,'red');r.record('paint')
  assert.ok(ids().includes('undo'),'quick-mode color undo remains available')
})

test('a pending model rank cannot overwrite a new context or edit the draft',async()=>{
  const {context:c,type,field}=composer()
  const r=c.window.recommendations
  let finish
  c.provider.value='local'
  c.window.analysisDesk.context=()=>({curve:{file:'sensitive.csv',point:{x:14}}})
  c.window.bioFlow.attachments=()=>[{name:'sensitive.csv',backend:'openmm',kind:'table'}]
  type('private-draft')
  c.rawPost=(route,body)=>{
    assert.equal(route,'recommend')
    assert.equal(body.provider,'local')
    assert.doesNotMatch(JSON.stringify(body),/sensitive|private-draft/)
    return new Promise(done=>{finish=rank=>done({json:async()=>({rank})})})
  }
  const old=r.ask()
  assert.equal(r.snapshot().pending,true)
  c.chosen.add(77);r.record('select')
  finish(['openVmd']);await old
  assert.equal(r.snapshot().options[0].id,'dye')
  const live=r.ask()
  finish(['malicious-id','focus','measure']);await live
  assert.equal(r.snapshot().options[0].id,'focus')
  assert.equal(field.value,'private-draft')
  c.provider.value='cloud';r.changedModel()
  assert.equal(r.snapshot().options[0].id,'dye')
  assert.equal(r.snapshot().auto,false)
  r.setAuto(true)
  c.provider.value='local';r.changedModel()
  assert.equal(r.snapshot().auto,false)
  c.rawPost=async()=>{throw Error('down')}
  await r.ask()
  assert.equal(r.snapshot().options[0].id,'dye')
  assert.match(r.snapshot().notice,/即时推荐/)
})
