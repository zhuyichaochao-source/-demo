// Exercise the production app with a tiny DOM and a recording renderer. No browser, model or network.
const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm')
const script=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')
const noop=()=>{}

function fixture(){
  const controls=new Map(),labels=[],styles=new Map()
  function element(tag){
    return {tag,style:{},remove:noop,get lastChild(){return this.children.at(-1)},classList:{add:noop,toggle:noop},children:[],options:[],value:'',
      append(child){this.children.push(child)},replaceChildren(){this.children=[]},
      add(o){if(!this.options.length)this.value=o.value;this.options.push(o)},
      get selectedOptions(){return this.options.filter(o=>o.value===this.value)},
      getContext:()=>new Proxy({},{get:()=>noop}),
      querySelectorAll(name){return this.children.filter(c=>c.tag===name)},
      addEventListener:noop,setAttribute:noop,focus:noop}
  }
  const get=id=>{
    if(!controls.has(id))controls.set(id,element(id))
    return controls.get(id)
  }
  get('model').options=[{text:'first'},{text:'双链示例'}]
  const viewer={
    appearance:{surface:false,illustrative:false,outlineWidth:1},
    setQuickStyle(){this.appearance.surface=false;delete this.appearance.cxSurface},
    setAppearance({surface=false,illustrative=false,outlineWidth=1,cxSurface}){
      this.appearance={surface,illustrative,outlineWidth,...(cxSurface?{cxSurface}:{})}
    },
    treeStatus(){return {type:this.appearance.cxSurface?'chimerax-surface':this.appearance.surface?'molecular-surface':''}},
    addModel(data){
      const atoms=data.split('\n').filter(l=>l.startsWith('ATOM')).map((line,index)=>{
        const [,serial,atom,resn,chain,resi,x,y,z]=line.trim().split(/ +/)
        return {index,serial:+serial,atom,resn,chain,resi:+resi,x:+x,y:+y,z:+z}
      })
      return {selectedAtoms:()=>atoms}
    },
    setStyle(sel,style){
      if(!sel.index){this.baseStyle=style;styles.clear()}
      else for(const i of sel.index)styles.set(i,style)
    },
    removeAllLabels(){labels.length=0},addLabel(s){labels.push(s)},
    setClickable:noop,setHoverDuration:noop,setHoverable:noop,removeAllShapes:noop,
    spin:noop,render:noop,getView:()=>[],setView:noop,zoomTo:noop,zoom:noop,removeModel:noop,use:noop
  }
  const sandbox=vm.createContext({
    document:{getElementById:get,createElement:element,querySelectorAll:()=>[],
      querySelector:()=>({lastChild:element('button')}),addEventListener:noop},
    navigator:{platform:'Linux'},Option:function(text,value){this.text=text;this.value=String(value)},
    window:{addEventListener:noop},location:{protocol:'file:'},innerWidth:1024,innerHeight:768,queueMicrotask,
    performance,setInterval:noop,clearInterval,crypto:{randomUUID:()=> 'sample'},BioMol:{primary:()=>viewer}
  })
  const run=code=>vm.runInContext(code,sandbox)
  run(script('models.js'))
  run(script('app.js'))
  run('load(1)')
  const api=sandbox.window.bioSelection
  return {get,run,api,labels,styles,window:sandbox.window,call:(tool,...args)=>api.perform(tool,args).result}
}

test('normal typing, IME confirmation and Shift+Enter leave the draft intact',()=>{
  const {get,run}=fixture()
  run('globalThis.sent=[]; send=q=>sent.push(q)')
  const field=get('input')
  field.value='打开 Py'
  const press=(key,extra={})=>{
    let blocked=false
    field.onkeydown({key,...extra,preventDefault:()=>{blocked=true}})
    return blocked
  }
  for(const key of [' ','Tab','ArrowRight','Escape'])assert.equal(press(key),false)
  assert.equal(press(' ',{ctrlKey:true}),false)
  field.oncompositionstart()
  assert.equal(press('Enter'),false)
  field.oncompositionend()
  for(const flag of [{shiftKey:true},{isComposing:true},{keyCode:229}])assert.equal(press('Enter',flag),false)
  assert.equal(field.value,'打开 Py')
  assert.equal(run('sent.length'),0)
  assert.equal(press('Enter'),true)
  assert.equal(run('sent[0]'),'打开 Py')
})

test('select by click, retain the previous pick across dye, then undo only the color',()=>{
  const {call,api,run}=fixture()
  assert.equal(call('count_atoms','selected').count,0)
  assert.equal(call('count_atoms','A').count,8)
  assert.equal(call('count_atoms','B').count,4)
  assert.equal(call('count_atoms','all').count,12)
  assert.throws(()=>call('restore_selection','previous'),/没有可用/)
  run("scope.value='atom';pick(atoms[1],v,{});pick(atoms[9],v,{shiftKey:true})")
  const snap=api.context()
  assert.equal(snap.current.count,2)
  assert.equal(snap.previous.count,1)
  assert.match(snap.current.sample[1],/B \/ GLY 1 \/ CA/)
  run("dye(window.bioSelection.ids('selected'),colors.蓝)")
  const after=api.context()
  assert.ok(after.revision>snap.revision)
  assert.equal(after.current.count,0)
  assert.equal(after.previous.count,2)
  assert.equal(after.undo_color,true)
  assert.equal(call('undo_color').count,2)
  assert.equal(run('dyes.size'),0)
  assert.throws(()=>call('undo_color'),/没有可撤销/)
  assert.equal(call('restore_selection','previous').count,2)
  assert.deepEqual([...api.ids('selected')],[1,9])
})

test('named scopes are snapshots tied to this structure, including direct UI save and delete',()=>{
  const {call,api,run,get}=fixture()
  run('choose([1,2]);menu([...chosen],"当前选区",10,10)')
  const action=text=>get('popup').children.find(b=>b.textContent===text).onclick()
  action('保存选区…')
  const field=get('popup').children.find(e=>e.tag==='input')
  field.value='地点_1'
  action('保存')
  run('choose([9])')
  assert.deepEqual([...api.ids('@地点_1')],[1,2])
  api.ids('@地点_1').pop()
  assert.equal(call('count_atoms','@地点_1').count,2)
  assert.throws(()=>call('save_selection','A','地点_1'),/已存在/)
  for(const name of ['','@test','a b','<tag>','a'.repeat(33)])assert.throws(()=>call('save_selection','B',name),/名称限/)
  const row=()=>get('rows').children.find(r=>r.children[0].textContent.startsWith('@地点_1'))
  row().children[0].onclick({})
  assert.deepEqual([...api.ids('selected')],[1,2])
  row().children[1].onclick({clientX:10,clientY:10})
  action('删除此选区名称')
  assert.throws(()=>call('count_atoms','@地点_1'),/找不到/)
  assert.equal(call('count_atoms','selected').count,2)
  call('save_selection','A','original')
  run('load(1,true)')
  assert.equal(api.context().saved[0].count,8)
  run('load(0)')
  assert.equal(api.context().saved.length,0)
  assert.equal(api.context().previous.count,0)
  assert.throws(()=>call('restore_selection','@original'),/找不到/)
})

test('save suggestions skip occupied names and disappear at capacity',()=>{
  const {call,api}=fixture()
  for(let i=1;i<=16;i++){
    assert.equal(api.nextName(),'site'+i)
    call('save_selection','A',api.nextName())
  }
  assert.equal(api.nextName(),'')
  call('drop_selection','site3')
  assert.equal(api.nextName(),'site3')
})

function curveFixture(){
  const {get,run,window}=fixture()
  run(script('analysis.js'))
  run(script('table_actions.js'))
  const chart=(text,engine,name)=>run('chart(...'+JSON.stringify([text,engine,name,false])+')')
  const pick=()=>get('curveBox').children.find(e=>e.className==='row').children[0]
  return {chart,get,run,pick,desk:window.analysisDesk}
}

test('the plot and data cursor align reordered NAMD columns, exclude a truncated tail and retain the last valid curve on failure',async()=>{
  const {chart,get,pick,desk}=curveFixture()
  chart('ETITLE: TS TEMP TOTAL\nENERGY: 1 310 -2\nETITLE: TS TOTAL TEMP\nENERGY: 2 -1 300\nENERGY: 3 -5','NAMD','run.log')
  assert.ok(get('curveBox').children.some(e=>e.textContent.includes('最后一行不完整')))
  assert.deepEqual(pick().options.map(o=>o.text),['TEMP','TOTAL'])
  const max=(await desk.peak()).result
  assert.deepEqual([max.axis,max.metric,max.x,max.value],['TS','TEMP',1,310])
  assert.match(get('curveBox').children.find(e=>e.className==='row').children[1].textContent,/310 K/)
  pick().value='2';pick().onchange()
  assert.equal((await desk.peak()).result.value,-1)
  const previous=desk.context().curve
  assert.throws(()=>chart('ETITLE: TS TEMP\nENERGY: 1 10\nETITLE: TS TOTAL\nENERGY: 2 11','NAMD','bad.log'),/无法对齐/)
  assert.deepEqual(desk.context().curve,previous)
})

test('XVG plot uses numbered legends and comment columns, with exact time mapping and no fallback for bad units',async()=>{
  const {chart,get,run,pick,desk}=curveFixture()
  chart('# time_ps step frame temp_K\n@ s2 legend "Temperature"\n@ s0 legend "Step"\n0 0 1 300\n1 2 3 310','GROMACS','stages.xvg')
  assert.deepEqual(pick().options.map(o=>o.text),['Step','frame','Temperature'])
  assert.equal(desk.context().curve.axis,'time_ps')
  run('frames=[samples[1],samples[1],samples[1]];frameSlot=1;frameStarted=true')
  get('frameStart').value='0';get('frameDt').value='0.5'
  pick().value='3';pick().onchange()
  const hit=(await desk.peak()).result
  assert.deepEqual([hit.metric,hit.x,hit.value,hit.frame],['Temperature',1,310,3])
  assert.throws(()=>chart('# time_ps x\n@ xaxis label "Time (ns)"\n0 1','GROMACS','bad.xvg'),/单位互相冲突/)
  assert.equal(desk.context().curve.file,'stages.xvg')
})

test('CSV, CHARMM and generated VMD demo data still plot using their own labels',async()=>{
  const {chart,desk}=curveFixture()
  for(const [engine,text,name,metric] of [
    ['OpenMM','#"Step","Energy"\n0,4\n1,5','e.csv','Energy'],
    ['CHARMM','DYNA ENERGY> Step Total\nDYNA> 0 4\nDYNA> 1 5','e.log','Total'],
    ['VMD','@ s0 legend "Distance"\n0 4\n1 5','demo','Distance']
  ]){
    chart(text,engine,name)
    const hit=(await desk.peak()).result
    assert.deepEqual([hit.file,hit.metric,hit.x,hit.value],[name,metric,1,5])
  }
})

// Native selection is a Mol* marker, independent of the representation's colors.
function nativeSelectionFixture(model){
  const f=fixture()
  if(model===0)f.run('load(0)')
  const renderer=f.window.bioRenderer
  renderer.fullViewer=true
  renderer.selectNative=ids=>{renderer.selected=[...ids]}
  f.window.viewerLayout={ribbon:()=>'#249c81',row:noop,refresh:noop}
  return {...f,renderer}
}

test('quick styles preserve the native selection without replacing dyed atom colors',async()=>{
  const {get,styles,run,renderer}=nativeSelectionFixture(0)
  run('dye([1],colors.绿);choose(indices(atoms))')
  const buttons=get('styles').children
  const expected=[['cartoon'],['stick','sphere'],['sphere'],['line']]
  for(const [i,keys] of expected.entries()){
    await buttons[i].onclick()
    assert.equal(run('mode'),i)
    assert.deepEqual(renderer.selected,Array.from({length:327},(_,k)=>k))
    assert.deepEqual(Object.keys(renderer.baseStyle),keys)
    assert.deepEqual([...styles.keys()],[1])
    assert.deepEqual(Object.keys(styles.get(1)),keys)
    for(const key of keys)assert.equal(styles.get(1)[key].color,run('colors.绿'))
  }
  run('clearPick()')
  assert.deepEqual(renderer.selected,[])
  assert.equal(styles.get(1).line.color,run('colors.绿'))
  run("run('丝带')")
  assert.deepEqual(Object.keys(styles.get(1)),['cartoon'])
  assert.equal(styles.get(1).cartoon.color,run('colors.绿'))
})

test('quick styles replace model-wide overrides, preserve partial edits and reapply the same style',async()=>{
  const {get,call,styles,run,window}=fixture()
  const applied=[]
  window.bioRenderer.setQuickStyle=i=>applied.push(i)
  call('show_as','all','spheres')
  await get('styles').children[3].onclick()
  assert.equal(run('overrides.size'),0)
  assert.equal(styles.size,0)
  call('show_as','B','sticks')
  run("dye([9],colors.绿);hide([0]);run('空间填充');run('空间填充')")
  assert.deepEqual(applied,[3,2,2])
  assert.equal(run('overrides.size'),4)
  assert.equal(styles.get(9).stick.color,run('colors.绿'))
  assert.deepEqual(Object.keys(styles.get(0)),[])
})

test('quick plans keep selections, color and stroke width across surface, lighting and illustrated spacefill',async()=>{
  const {run,window,get,styles,renderer}=nativeSelectionFixture(1)
  run(`provider.disabled=false;provider.value='local';list.value='stub'
    run('紫色');dye([1],colors.绿);choose([2]);hide([3]);localStyle([9],'stick')
    v.setAppearance({...v.appearance,outlineWidth:3})
    post=async(path,body)=>({json:()=>({actions:[window.action]})})`)
  const apply=async(action,style,illustrative,cxSurface)=>{
    window.action=action
    await run("send('同一条输入')")
    assert.equal(run('quickStyleState().style'),style)
    assert.equal(get('log').lastChild.textContent,style+' · '+(illustrative?'插画描边':'标准光照'))
    assert.deepEqual(window.bioRenderer.appearance,{surface:style==='表面'||!!cxSurface,illustrative,outlineWidth:3,
      ...(cxSurface?{cxSurface}:{})})
    assert.equal(run("tint==='紫' && chosen.has(2) && hiddenAtoms.has(3) && overrides.get(9)==='stick'"),true)
    assert.equal(styles.get(1).sphere.color,run('colors.绿'))
    assert.deepEqual(renderer.selected,[2])
    assert.equal(styles.has(2),false)
    assert.equal(renderer.baseStyle.sphere.color,run('colors.紫'))
  }
  await apply('分子表面','表面',false)
  await apply('插画描边','表面',true)
  await apply('标准光照','表面',false)
  await apply('空间填充插画描边','空间填充',true)
  await apply('表面','表面',true)
  await apply('空间填充插画','空间填充',true)
  await apply('ChimeraX表面','ChimeraX 表面',false,'plain')
  await apply('标准光照','ChimeraX 表面',false,'plain')
  await apply('静电势','静电势着色',false,'esp')
  await apply('标准光照','静电势着色',false,'esp')
  await apply('表面','表面',false)
  await apply('ChimeraX 静电势','静电势着色',false,'esp')
  await apply('插画描边','表面',true)
  await apply('ChimeraX 表面','ChimeraX 表面',false,'plain')
  await apply('空间填充','空间填充',false)
  await apply('静电势着色','静电势着色',false,'esp')
  await apply('空间填充插画描边','空间填充',true)
  assert.throws(()=>run("run('请切换到表面')"),/未知的界面动作/)
})

async function styleWorkflow(steps){
  const page=fixture(),{run,window}=page
  run(`location.protocol='http:';provider.disabled=false;provider.value='local';list.value='stub'
    check=async()=>{};window.analysisDesk={context:()=>({}),loaded(){}}
    window.bioBlast={pdbChains:()=>[],refresh(){}};choose([1])
    window.sent=[];post=async(route,body)=>{window.sent.push(body);return {json:()=>window.replies.shift()}}`)
  await run("run('表面')")
  for(const file of ['activity.js','session.js','workflow.js'])run(script(file))
  window.replies=steps.map((key,i)=>({type:'call',backend:'pymol',id:'demo',seq:i+1,
    call:key?{tool:'view',args:[key]}:{tool:'scene',args:[]}}))
  window.replies.push({type:'answer',text:'done'})
  return page
}

test('workflow view, scene, session receipts and operation history agree on representation and lighting',async()=>{
  const steps=['插画描边','标准光照','分子表面','空间填充插画',null,'请切换到表面']
  const {run,window,get}=await styleWorkflow(steps)
  await run("send('按计划切换样式')")
  const [start,...responses]=window.sent
  assert.equal(responses.length,steps.length,get('log').lastChild.textContent)
  assert.equal(start.context.quick_style.style,'表面')
  assert.equal(start.context.quick_style.illustrative,false)
  const receipts=responses.map(r=>r.receipt)
  for(const [i,r] of receipts.slice(0,5).entries()){
    assert.equal(r.ok,true,r.error)
    const style=i<3?'表面':'空间填充',illustrative=i===0||i>=3
    assert.equal(r.result.style,style)
    assert.equal(r.result.illustrative,illustrative)
    assert.equal(r.result.lighting,illustrative?'插画描边':'标准光照')
    assert.ok(r.text.endsWith(style+' · '+r.result.lighting))
  }
  assert.equal(receipts[4].result.selected,1)
  assert.equal(receipts[5].ok,false)
  assert.match(receipts[5].error,/不支持的视图操作/)
  const operations=window.deskActivity.archive()
  assert.deepEqual(Array.from(operations,e=>e.detail),['插画描边','标准光照','表面','空间填充插画描边'])
  assert.ok(operations.every(e=>e.action==='view'&&e.by==='agent'))
  const archived=window.bioFlow.turns().at(-1).receipts
  assert.equal(archived[3].result.action,'空间填充插画描边')
  assert.equal(archived[3].result.illustrative,true)
})

test('Skill C receives the main Mol* selection, representation and a fresh copy of the camera on each scene read',async()=>{
  const {run,window}=await styleWorkflow([null])
  const {bioRenderer:v,sent}=window
  v.engine='Mol*'
  const camera=[1,2,3,10,0,0,0,1]
  v.getView=()=>camera
  v.treeStatus=()=>({mainType:'molecular-surface',type:'',representations:3})
  v.ready=async()=>{camera[3]=20}
  await run("send('查看当前场景')")
  const first=sent[0].context,scene=sent[1].receipt.result
  assert.equal(first.renderer,'Mol*')
  assert.deepEqual(JSON.parse(JSON.stringify(first.viewer)),{
    layout:'full',main_structure:'双链示例',main_type:'molecular-surface',selected:1,camera:[1,2,3,10,0,0,0,1]})
  assert.equal(scene.viewer.main_structure,scene.structure)
  assert.equal(scene.viewer.main_type,'molecular-surface')
  assert.equal(scene.viewer.selected,scene.selection.current.count)
  assert.deepEqual([...scene.viewer.camera],camera)
})

test('ChimeraX web styles wait for the renderer, with matching scene receipts and no desktop calls',async()=>{
  const {window,run}=await styleWorkflow(['ChimeraX表面',null,'ChimeraX 静电势',null])
  const {bioRenderer:v,deskActivity:history,sent}=window
  let finish
  const pending=new Promise(resolve=>{finish=resolve})
  v.ready=()=>pending
  const done=run("send('在工作台切换样式')")
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(sent.length,1)
  assert.equal(history.archive().length,0)
  finish()
  await done
  assert.equal(sent.length,5)
  for(const [i,{receipt:r}] of sent.slice(1).entries()){
    assert.equal(r.ok,true,r.error)
    assert.equal(r.executor.surface,'web')
    assert.equal(r.result.style,i<2?'ChimeraX 表面':'静电势着色')
    assert.equal(r.result.illustrative,false)
    if(i%2===0)assert.equal(r.result.action,r.result.style)
    else {
      assert.equal(r.result.selected,1)
      assert.equal(r.result.viewer.main_type,'chimerax-surface')
    }
  }
  assert.deepEqual(Array.from(history.archive(),item=>item.detail),['ChimeraX 表面','静电势着色'])
})

test('failed or replaced surfaces cannot produce a successful workflow receipt or activity entry',async()=>{
  for(const reason of ['error','wrong tree','wrong surface','new style','new structure']){
    const {window,run}=await styleWorkflow(['静电势着色'])
    const {bioRenderer:v,deskActivity:history,sent}=window
    let finish
    const pending=new Promise(resolve=>{finish=resolve})
    v.ready=()=>pending
    const done=run("send('显示静电势')")
    await new Promise(resolve=>setImmediate(resolve))
    assert.equal(sent.length,1)
    v.ready=()=>{}
    if(reason==='error')finish(Promise.reject(Error('模拟计算失败')))
    if(reason==='wrong tree')v.treeStatus=()=>({type:'molecular-surface'})
    if(reason==='wrong surface')v.appearance.cxSurface='plain'
    if(reason==='new style')await run("run('球棍')")
    if(reason==='new structure')run('load(1)')
    finish()
    await done
    const receipt=sent[1]?.receipt
    assert.equal(receipt?.ok,false,reason)
    assert.match(receipt.error,/模拟计算失败|样式不符|已切换/)
    assert.ok(!history.archive().some(e=>e.detail==='静电势着色'))
  }
})

test('quick plans stop on failed or superseded surface requests before executing later actions',async()=>{
  for(const reason of ['error','model','same style again']){
    const {window,run,get}=fixture()
    run(`provider.disabled=false;provider.value='local';list.value='stub'
      post=async()=>({json:()=>({actions:['ChimeraX 表面','紫色']})})`)
    let finish
    const pending=new Promise(resolve=>{finish=resolve})
    window.bioRenderer.ready=()=>pending
    const done=run("send('显示表面')")
    await new Promise(resolve=>setImmediate(resolve))
    assert.equal(get('go').disabled,true)
    assert.equal(run('tint'),'')
    if(reason==='model')run("list.value='different'")
    if(reason==='same style again'){
      window.bioRenderer.ready=()=>{}
      await run("run('ChimeraX 表面')")
    }
    finish(reason==='error'?Promise.reject(Error('模拟计算失败')):undefined)
    await done
    assert.equal(get('go').disabled,false)
    assert.equal(run('tint'),'')
    assert.match(get('log').lastChild.textContent,/模拟计算失败|已切换/)
  }
})

test('the ribbon button reflects model compatibility and a rejected request leaves styles intact',()=>{
  const {get,call,run,window}=fixture()
  const ribbon=get('styles').children[0],loads=[]
  window.bioRenderer.use=(_model,label,sameAtoms)=>loads.push([label,sameAtoms])
  assert.equal(ribbon.disabled,true)
  assert.match(ribbon.title,/Cα/)
  call('show_as','all','spheres')
  run("run('丝带')")
  assert.equal(run('mode'),1)
  assert.equal(run('overrides.size'),12)
  run('load(0);load(0,true)')
  assert.equal(ribbon.disabled,false)
  assert.equal(ribbon.title,'')
  assert.deepEqual(loads,[['first',false],['first',true]])
})

test('local style masks only the requested scope and survives recoloring, hiding and showing',()=>{
  const {call,api,styles,labels,run}=fixture()
  call('restore_selection','B')
  call('save_selection','selected','edge')
  assert.equal(call('show_as','selected','lines').count,4)
  assert.ok(styles.get(9).line)
  assert.equal(styles.get(1),undefined)
  run("dye(window.bioSelection.ids('@edge'),colors.绿)")
  assert.equal(styles.get(9).line.color,run('colors.绿'))
  call('show_as','previous','spheres')
  assert.equal(styles.get(9).sphere.color,run('colors.绿'))
  assert.equal(call('hide','@edge').changed,4)
  assert.equal(Object.keys(styles.get(9)).length,0)
  assert.throws(()=>call('label','B'),/隐藏/)
  assert.equal(call('show','@edge').changed,4)
  assert.equal(styles.get(9).sphere.color,run('colors.绿'))
  assert.equal(call('show','B').changed,0)
  assert.equal(call('label','B').count,1)
  assert.equal(labels[0],'B / GLY 1 / N')
  call('show_as','B','sticks')
  assert.ok(styles.get(9).stick)
  assert.throws(()=>call('show_as','B','toString'),/样式/)
  assert.throws(()=>call('hide','C'),/链不存在/)
  assert.throws(()=>call('label','selected'),/点选/)
  call('show_as','B','reset')
  assert.equal(run('overrides.size'),0)
  assert.equal(run('dyes.size'),4)
  assert.equal(api.perform('scene',[]),undefined)
})

test('workflow and quick mode both use the model for typed instructions',async()=>{
  const {run,window}=fixture(),calls=[]
  run("dye([1],colors.蓝); provider.disabled=false; provider.value='local'; list.value='stub'")
  window.bioFlow={enabled:true,send:q=>calls.push(q)}
  await run("send('打开 PyMOL')")
  await run("send('撤销上次染色')")
  assert.deepEqual(calls,['打开 PyMOL','撤销上次染色'])
  assert.equal(run('dyes.size'),1)
  window.bioFlow.enabled=false
  window.requests=[]
  run("post=async(path,body)=>{window.requests.push({path,body});return {json:async()=>({actions:['撤销上次染色']})}}")
  await run("send('撤销上次染色')")
  assert.equal(window.requests[0].path,'plan')
  assert.deepEqual(Object.keys(window.requests[0].body).sort(),['model','port','provider','query'])
  assert.equal(run('dyes.size'),0)
})
