// Exercise the production app with a tiny DOM and a recording renderer. No browser, model or network.
const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm')
const script=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')
const noop=()=>{}

function fixture(){
  const controls=new Map(),labels=[],styles=new Map()
  function element(tag){
    return {tag,style:{},remove:noop,get lastChild(){return this.children.at(-1)},classList:{toggle:noop},children:[],options:[],value:'',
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
    addModel(data){
      const atoms=data.split('\n').filter(l=>l.startsWith('ATOM')).map((line,index)=>{
        const [,serial,atom,resn,chain,resi,x,y,z]=line.trim().split(/ +/)
        return {index,serial:+serial,atom,resn,chain,resi:+resi,x:+x,y:+y,z:+z}
      })
      return {selectedAtoms:()=>atoms}
    },
    setStyle(sel,style){
      if(!sel.index)styles.clear()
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
    window:{},location:{protocol:'file:'},innerWidth:1024,innerHeight:768,
    performance,setInterval:noop,clearInterval,crypto:{randomUUID:()=> 'sample'},BioMol:{primary:()=>viewer}
  })
  const run=code=>vm.runInContext(code,sandbox)
  run(script('models.js'))
  run(script('app.js'))
  run('load(1)')
  const api=sandbox.window.bioSelection
  return {get,run,api,labels,styles,window:sandbox.window,call:(tool,...args)=>api.perform(tool,args).result}
}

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
