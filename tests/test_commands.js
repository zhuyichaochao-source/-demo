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
  const hint={dataset:{},replaceChildren(){this.children=[]},append(...items){this.children=items}}
  const options=[...html.matchAll(/<option value="([^"]+)">([^<]+)<\/option>/g)].map(([,value,text])=>({value,text}))
  const pick={options,get selectedOptions(){return [options.find(o=>o.value===this.value)]}}
  const controls={commandPalette:{open:false},completionKey:pick,completionHint:hint,curveBox:{hidden:true},go:{disabled:false}}
  const write=(text,start=text.length,end=start)=>{
    Object.assign(field,{value:text,selectionStart:start,selectionEnd:end})
  }
  write('')
  field.setRangeText=next=>write(next)
  const fire=(type,props={})=>!field.dispatchEvent(Object.assign(new Event(type,{cancelable:true}),props))
  const press=(key=' ',props={})=>fire('keydown',{key,...props})
  const type=(...args)=>{write(...args);fire('input')}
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
  vm.runInNewContext(script('completion.js'),context)
  return {field,hint,pick,press,fire,type,context,controls}
}

test('empty and partial drafts fill the visible suggestion only',()=>{
  const {field,hint,pick,press,type,context}=composer()
  assert.equal(pick.value,'Space')
  assert.equal(hint.children[0].textContent,'空格')
  assert.equal(hint.children[1],'打开 PyMOL')
  assert.equal(press(),true)
  assert.equal(field.value,'打开 PyMOL')
  assert.equal(press(),false)
  for(const s of ['打开','打开 py','Py','ＰｙＭＯＬ']){
    type(s);assert.equal(press(),true);assert.equal(field.value,'打开 PyMOL')
  }
  type('读取');assert.equal(press(),true);assert.equal(field.value,'读取当前结构和选区信息')
  type('');context.chosen.add(1)
  assert.equal(press(),false,'never accept a stale suggestion when selection changed')
  context.window.commandCompletion.refresh()
  assert.equal(press(),true);assert.equal(field.value,'把选中的原子染成蓝色')
})

test('let the input method, ordinary spaces, selection and navigation work',()=>{
  const {field,hint,press,fire,type}=composer()
  type('打开')
  fire('compositionstart')
  assert.equal(hint.hidden,true)
  assert.equal(press(),false)
  fire('compositionend')
  for(const props of [{isComposing:true},{keyCode:229},{ctrlKey:true},{shiftKey:true},{altKey:true},{repeat:true}]){
    assert.equal(press(' ',props),false)
  }
  assert.equal(press('Tab'),false)
  assert.equal(press('Escape'),true)
  assert.equal(press(),false)
  assert.equal(field.value,'打开')
  for(const args of [['hello'],['读取',1],['读取',0,2],['打开 '],['打\n开']]){
    type(...args);assert.equal(press(),false);assert.equal(field.value,args[0])
  }
})

test('legacy Tab migrates once and explicit choices survive reload',()=>{
  const storage={completionKey:'Tab'}
  const {pick,press,type}=composer(storage)
  assert.equal(pick.value,'Space')
  for(const [key,physical,props] of [['Tab','Tab'],['ArrowRight','ArrowRight'],['CtrlSpace',' ',{ctrlKey:true}]]){
    pick.value=key;pick.onchange()
    assert.equal(composer(storage).pick.value,key)
    type('打开')
    assert.equal(press(),false)
    assert.equal(press(physical,props),true)
  }
  pick.value='off';pick.onchange()
  type('打开');assert.equal(press(),false)
  assert.equal(composer(storage).hint.hidden,true)
})

test('the header opens PyMOL without a model, then raises the same window even during sync',async()=>{
  assert.match(html.match(/<header>.*?<\/header>/s)[0],/id="open".*id="linkMol"[^>]*>打开 PyMOL/s)
  const controls={linkMol:{classList:{add(){},remove(){}}},desktopStatus:{},desktopText:{},unlink:{}}
  const called=[]
  let tick,resume
  const data={id:'session',summary:{atoms:1,selected:0,objects:['BioDesk'],selections:[]}}
  const context={
    window:{viewTools:{base:()=>50}},$:id=>controls[id],
    location:{protocol:'http:'},chosen:new Set(),formats:{},idx:0,samples:['structure'],current:{},
    frameNo:0,frameSlot:undefined,projectID:'project',atoms:[],mode:0,tint:'',spin:false,
    v:{CAMERA_Z:50,getView:()=>[0,0,0,0,0,0,0,1]},colorGroups:()=>[],
    webSettings:()=>({provider:'cloud',model:'',shortcut:'Space'}),msg(){},
    setInterval:callback=>{tick=callback;return 1},clearInterval(){},
    post:async (route,body)=>{
      called.push([route,body.op,body.patch?.raise])
      if(called.length===2)await new Promise(done=>{resume=done})
      return {json:async()=>data}
    }
  }
  vm.runInNewContext(script('desktop.js'),context)
  await controls.linkMol.onclick()
  assert.equal(controls.linkMol.textContent,'显示 PyMOL')
  const polling=tick()
  const refocus=controls.linkMol.onclick()
  resume()
  await Promise.all([polling,refocus])
  assert.deepEqual(called,[['desktop','open',undefined],['desktop','sync',undefined],['desktop','sync',true]])
  assert.equal(controls.linkMol.disabled,false)
})

test('the VMD header opens the current PDB or frames once without sending a prompt, then raises it',async()=>{
  assert.match(html.match(/<header>.*?<\/header>/s)[0],/id="linkMol".*id="linkVmd"[^>]*>打开 VMD/s)
  for(const total of [1,7]){
    const el=()=>({classList:{toggle(){}},replaceChildren(){}})
    const controls=Object.fromEntries(['linkVmd','tasks','taskPanel','tasksClose','tasksClear','desktop','trackVmd','play'].map(k=>[k,el()]))
    const calls=[],events=[]
    let frame=1
    const context={
      window:{recommendations:{refresh(){},record:a=>events.push(a)}},$:id=>controls[id],
      location:{protocol:'http:'},formats:{},idx:0,chosen:new Set(),atoms:[],samples:['current'],projectID:'project',
      timer:null,frameNo:total===1?0:3,frameSlot:total===1?undefined:0,frames:total===1?[]:Array(total).fill('frame'),
      webSettings:()=>({provider:'cloud',model:'',shortcut:'Space'}),msg(){},stop(){},
      setInterval:()=>1,clearInterval(){},setTimeout,
      post:async (route,body)=>{
        calls.push({route,...body})
        if(body.frame)frame=body.frame
        return {json:async()=>({id:'session',text:'ready',frame,total,playing:false})}
      }
    }
    vm.runInNewContext(script('analysis.js'),context)
    const button=controls.linkVmd
    await Promise.all([button.onclick(),button.onclick()])
    assert.equal(button.textContent,'显示 VMD')
    assert.equal(button.disabled,false)
    assert.equal(calls[0].desktop,true)
    assert.equal(calls[0].pdb,'current')
    assert.equal(calls[0].frames?.length,total===1?undefined:total)
    assert.equal(calls[1].frame,undefined,'opening must not seek VMD without opt-in')
    assert.equal(calls[1].selected,undefined)
    await button.onclick()
    assert.equal(calls.length,3)
    assert.ok(calls.every(c=>c.route==='tool'&&c.tool==='VMD'&&!c.query))
    assert.equal(calls[2].raise,true)
    assert.equal(calls[2].playing,undefined)
    assert.equal(calls[2].frame,undefined)
    assert.deepEqual(events,['openVmd'])
  }
})

test('immediate recommendations follow selection, measurement, coloring and playback',()=>{
  const {context:c,hint,press,type,field}=composer()
  const r=c.window.recommendations
  const top=()=>r.snapshot().options[0].id
  c.chosen=new Set([1,2]);r.record('select')
  assert.equal(top(),'measure')
  assert.equal(hint.children[1],'测量选中原子的距离')
  r.record('measure');assert.equal(top(),'focus')
  c.chosen.clear();c.dyes.set(1,'red');c.historyColors.push([]);r.record('paint')
  assert.equal(top(),'undo')
  c.frameSlot=0;c.frames=Array(7).fill('raw xyz');c.software.value='VMD';r.record('trajectory')
  assert.equal(top(),'openVmd')
  c.timer=1;r.record('play');assert.equal(top(),'pause')
  c.timer=null;c.window.analysisDesk.hasVMD=()=>true;c.frameNo=3;r.record('pause')
  assert.equal(top(),'current')
  type('跳到');assert.equal(press(),true);assert.equal(field.value,'跳到第 5 帧')
  c.window.analysisDesk.context=()=>({curve:{file:'secret',point:{x:12.3}}});r.record('point')
  assert.equal(top(),'point')
  c.window.bioFlow.attachments=()=>[{backend:'namd',kind:'table',hasTemp:true}]
  r.record('attach');assert.equal(top(),'table')
  assert.ok(r.snapshot().options.some(o=>o.id==='temperature'))
  c.window.bioFlow.attachments=()=>[];r.record('file')
  assert.ok(!r.snapshot().options.some(o=>o.id==='temperature'))
})

test('agent selection, undo and history suggestions respect mode, capacity and local data',async()=>{
  const {context:c,type,press,field}=composer()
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
  assert.equal(press(),false,'a displayed but now occupied name cannot be accepted')
  r.refresh()
  assert.equal(press(),true)
  assert.equal(field.value,'保存选区为 site3')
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
