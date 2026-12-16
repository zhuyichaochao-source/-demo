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
  const controls={completionKey:pick,completionHint:hint,curveBox:{hidden:true},go:{disabled:false}}
  const write=(text,start=text.length,end=start)=>{
    Object.assign(field,{value:text,selectionStart:start,selectionEnd:end})
  }
  write('')
  field.setRangeText=next=>write(next)
  const fire=(type,props={})=>!field.dispatchEvent(Object.assign(new Event(type,{cancelable:true}),props))
  const press=(key=' ',props={})=>fire('keydown',{key,...props})
  const type=(...args)=>{write(...args);fire('input')}
  const context={
    field,Event,document:{activeElement:field,createElement:()=>({})},$:id=>controls[id],
    saved:key=>storage[key]||'',save:(key,value)=>{storage[key]=value},
    location:{protocol:'http:'},formats:{},idx:0,frameSlot:undefined,frames:[],chosen:new Set(),
    window:{bioFlow:{enabled:true},bioDesktop:{context:()=>null}},
  }
  vm.runInNewContext(script('completion.js'),context)
  return {field,hint,pick,press,fire,type,context}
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
