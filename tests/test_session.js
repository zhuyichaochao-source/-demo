// Run the page's session and workflow together. No browser, server or model required.
const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm')
const script=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')
const noop=()=>{}
const tick=()=>new Promise(resolve=>setImmediate(resolve))
const action='把选中的染成蓝色'
const held=action+'，等我确认'

const confirmation={type:'ask',text:'请确认是否执行。',fields:['confirmation']}
const proposal={backend:'pymol',call:{tool:'rotate',args:['all','x',90,'#238','current']}}
const rotatePrompt={...confirmation,text:'以 #238 为中心，将整个结构绕 X 轴旋转 +90°。是否执行？',proposal}
function fixture(replies=[]){
  const controls=new Map(),messages=[],requests=[]
  function element(tag){
    return Object.assign(new EventTarget(),{
      tag,children:[],value:'',classList:{add:noop},setAttribute:noop,remove:noop,
      append(child){this.children.push(child)},replaceChildren(...children){this.children=children},
      showModal(){this.open=true},close(){this.open=false}
    })
  }
  function $(id){
    if(!controls.has(id))controls.set(id,element(id))
    return controls.get(id)
  }
  const state={revision:1,point:{x:3,value:8}}
  const window={
    addEventListener:noop,
    bioSelection:{context:()=>({revision:state.revision})},
    analysisDesk:{context:()=>({curve:{point:state.point}})},
    bioBlast:{pdbChains:()=>[]}
  }
  $('provider').value='local';$('llm').value='test';$('port').value='11434'
  const page=vm.createContext({
    window,$,location:{protocol:'http:'},document:{querySelectorAll:()=>[],body:element('body'),createElement:element},
    msg:(text,role)=>messages.push({text,role}),
    make(tag,parent,textContent,onclick){
      const el=Object.assign(element(tag),{textContent,onclick})
      parent.append(el);return el
    },
    log:$('log'),field:$('field'),provider:$('provider'),list:$('modelList'),selectedModel:()=>$('llm').value,
    projectID:'demo',idx:0,frameSlot:0,frameNo:2,frames:[1,2,3,4],chosen:new Set([1]),
    timer:null,current:{},inventory:{},suggestions:noop,check:noop,
    post(endpoint,body){
      requests.push({endpoint,body})
      return {json:()=>replies.shift()||({type:'answer',text:'操作已完成'})}
    }
  })
  vm.runInContext(script('session.js'),page)
  let journal
  const create=window.createDeskSession
  window.createDeskSession=options=>(journal=create(options))
  vm.runInContext(script('workflow.js'),page)
  return {page,state,$,messages,requests,journal,flow:window.bioFlow}
}

test('retain 32 numbered turns and send only five abbreviated turns in the model context',async()=>{
  const {journal,flow,requests,$}=fixture()
  const receipts=Array.from({length:17},(_,i)=>({
    backend:'pymol',call:{tool:'color',args:['selected','蓝']},ok:true,
    text:String(i)+'染色'.repeat(80),result:{count:1}
  }))
  for(let i=1;i<=35;i++)journal.record('操作'+i+'？'.repeat(220),'结果'+i+'。'.repeat(300),receipts)
  assert.equal($('historyBtn').textContent,'历史 32')
  await flow.send('读取当前结构和选区信息')
  assert.equal(requests.length,1)
  const {archive,context}=requests[0].body
  assert.equal(context.viewer,undefined,'a host without a renderer must not invent a Mol* view')
  const numbers=Array.from({length:32},(_,i)=>i+4)
  assert.deepEqual(Array.from(archive,t=>t.turn),numbers)
  assert.deepEqual([...context.archived_turns],numbers)
  assert.deepEqual(Array.from(context.recent_turns,t=>t.turn),[31,32,33,34,35])
  const last=context.recent_turns.at(-1)
  assert.equal(last.frame,3)
  assert.equal(last.query.length,180)
  assert.equal(last.answer.length,250)
  assert.deepEqual(Array.from(last.receipts,r=>r.text.slice(0,2)),['14','15','16'])
  assert.equal(last.receipts[2].text.length,130)
  assert.equal(last.receipts[2].tool,'color')
  assert.ok(!('result' in last.receipts[2])&&!('call' in last.receipts[2]))
  assert.equal(archive.at(-1).receipts.length,16)
  assert.equal(archive.at(-1).receipts.at(-1).result.count,1)
  assert.equal(journal.archive().at(-1).turn,36)
})

test('button and text confirmation each return to the model with the original request',async()=>{
  for(const confirm of ['button','我确认执行。']){
    const {flow,$,requests,journal}=fixture([confirmation])
    await flow.send(held)
    assert.equal(requests.length,1)
    assert.equal($('pendingAction').hidden,false)
    assert.equal($('pendingText').textContent,held)
    assert.equal(journal.archive()[0].status,'pending')
    if(confirm==='button')$('confirmAction').onclick()
    else await flow.send(confirm)
    await tick()
    $('confirmAction').onclick()
    await tick()
    assert.equal($('pendingAction').hidden,true)
    assert.deepEqual(requests.map(r=>r.body.query),[held,confirm==='button'?'确认执行':confirm])
    assert.equal(requests[1].body.previous.query,held)
    assert.equal(requests[1].body.previous.confirmed,confirm==='button'?true:undefined)
    assert.equal(journal.archive().at(-1).status,'answer')
  }
})

test('propagate original request, clarification messages, proposal and an explicit button click exactly once',async()=>{
  const original='以我现在选中的原子为中心按照x轴旋转九十度'
  const choose={type:'ask',fields:['geo_scope'],text:'要旋转的对象是？'}
  const {flow,requests,$}=fixture([choose,rotatePrompt,confirmation])
  await flow.send(original)
  await flow.send('整个蛋白质')
  assert.ok($('pendingText').textContent.includes('rotate'))
  assert.ok($('pendingText').textContent.includes(JSON.stringify(proposal.call.args)))
  await $('confirmAction').onclick()
  const {previous,query}=requests[2].body
  assert.equal(query,'确认执行')
  assert.equal(previous.confirmed,true)
  assert.deepEqual(previous.proposal,proposal)
  assert.equal(previous.query,'整个蛋白质')
  assert.equal(previous.asked,rotatePrompt.text)
  assert.deepEqual([...previous.earlier],[original])
  assert.deepEqual(JSON.parse(JSON.stringify(previous.dialogue)),[{query:original,asked:choose.text,fields:choose.fields}])
  await flow.send('确认执行')
  const next=requests[3].body.previous
  assert.equal(next.confirmed,undefined)
  assert.equal(next.proposal,undefined)
  assert.equal(next.dialogue.length,2)
  assert.equal(next.dialogue[1].proposal,undefined)
  assert.equal(next.dialogue[1].confirmed,undefined)
  assert.equal(next.dialogue[1].asked,rotatePrompt.text)
})

test('keep initial and latest turns within the previous_question budget',async()=>{
  const prompts=Array.from({length:15},(_,i)=>'问题'+i+'问'.repeat(650))
  const {flow,requests,$}=fixture(prompts.map((q,i)=>({...confirmation,text:'追问'+i+'补'.repeat(500)})))
  for(const prompt of prompts)await flow.send(prompt)
  await $('confirmAction').onclick()
  const previous=requests.at(-1).body.previous
  assert.ok(JSON.stringify(previous).length<=12000)
  assert.equal(previous.dialogue[0].query,prompts[0])
  assert.equal(previous.dialogue.at(-1).query,prompts.at(-2))
  assert.equal(previous.query,prompts.at(-1))
  assert.equal(previous.confirmed,true)
  assert.deepEqual([...previous.earlier],prompts.slice(-4,-1))
})

test('an error before dispatch restores only an unapproved prompt and never auto-retries',async()=>{
  for(const error of ['transport','server']){
    const {flow,page,$,requests}=fixture([rotatePrompt,{type:'error',text:'模型接口返回 HTTP 401'}])
    await flow.send('以 #238 为中心旋转')
    const before=$('pendingText').textContent
    const post=page.post
    if(error==='transport')page.post=async()=>{throw Error('离线')}
    await $('confirmAction').onclick()
    await tick()
    assert.equal(requests.length,error==='transport'?1:2)
    assert.equal($('pendingAction').hidden,false)
    assert.equal($('pendingText').textContent,before)
    page.post=post
    await flow.send('确认执行')
    assert.equal(requests.at(-1).body.previous.confirmed,undefined)
    assert.deepEqual(requests.at(-1).body.previous.proposal,proposal)
    $('cancelAction').onclick()
    await flow.send('新的任务')
    assert.equal(requests.at(-1).body.previous,null)
  }
})

test('no restored confirmation after state changes, cancellation, or dispatch with a missing receipt response',async()=>{
  for(const mode of ['changed','cancelled','dispatched','cleared']){
    const {flow,page,state,$}=fixture([rotatePrompt])
    await flow.send('绕 X 轴旋转')
    const post=page.post
    let calls=0
    page.window.bioGeometry={context:()=>({api:1}),perform:()=>{calls++;return {ok:true,text:'已完成变换'}}}
    page.post=async(endpoint,body)=>{
      if(body.cancel)return {json:()=>({})}
      if(mode==='changed')state.revision++
      if(mode==='cancelled')$('abortFlow').onclick()
      if(mode==='cleared')$('clear').dispatchEvent(new Event('click'))
      if(mode==='dispatched'&&!body.receipt)return {json:()=>({type:'call',id:'rotation',seq:1,...proposal})}
      throw Error('离线')
    }
    await $('confirmAction').onclick()
    assert.equal($('pendingAction').hidden,true,mode)
    assert.equal(calls,mode==='dispatched'?1:0,mode)
    page.post=post
    await $('confirmAction').onclick()
    assert.equal(calls,mode==='dispatched'?1:0,mode)
  }
})

test('only the dedicated simulation review dialog can submit the displayed engine and parameters',async()=>{
  for(const mode of ['approve','cancel','escape','closed','timeout','unsupported','changed']){
    const approve=mode==='approve'
    const run={id:'job',seq:1,type:'call',backend:'gromacs',call:{tool:'run_simulation',args:[1000,110]}}
    const status={...run,call:{tool:'simulation_status',args:[]}}
    const {flow,page,requests,state}=fixture([run,null,status,null])
    const submitted=[]
    let timeout
    page.window.setTimeout=(fn,delay)=>{assert.equal(delay,90000);timeout=fn;return 1}
    page.window.clearTimeout=()=>{timeout=null}
    const job={state:'running',stage:'运行',steps:1000,completed:1,temperature:110}
    page.window.mdStudio={start:async(...args)=>{submitted.push(args);return job},latest:async()=>job}
    if(mode==='unsupported')page.document.createElement=()=>({})
    const pending=flow.send('氩系统任务')
    await tick()
    assert.equal(requests[0].body.context.simulation_review,1)
    assert.equal(submitted.length,0)
    if(mode!=='unsupported'){
      const dialog=page.document.body.children[0]
      assert.equal(dialog.tag,'dialog')
      assert.equal(dialog.open,true)
      const content=dialog.children.map(node=>node.textContent).join(' ')
      for(const value of ['GROMACS','1000','110 K'])assert.ok(content.includes(value))
      const [no,yes]=dialog.children.at(-1).children
      if(mode==='changed')state.revision++
      if(mode==='cancel')no.onclick()
      else if(mode==='escape')dialog.oncancel()
      else if(mode==='closed')dialog.onclose()
      else if(mode==='timeout')timeout()
      else yes.onclick()
      await pending
      assert.equal(timeout,null)
      assert.equal(dialog.open,false)
    }else await pending
    assert.equal(requests[1].body.receipt.ok,approve)
    if(!approve)assert.match(requests[1].body.receipt.error,/未提交/)
    await flow.send('查看模拟状态')
    assert.equal(requests[3].body.receipt.ok,true)
    assert.equal(page.document.body.children.length,mode==='unsupported'?0:1)
    assert.deepEqual(submitted,approve?[['GROMACS',1000,110,true]]:[])
  }
})

test('read log headers, coordinate cards and V2000 rows as file records',async()=>{
  const {flow,page,requests}=fixture([{id:'job',seq:1,type:'call',backend:'charmm',call:{tool:'card_atom',args:['ref.crd',18]}}])
  page.window.bioTables={parseTable:()=>({header:['step','temp']})}
  flow.include('traj.log','notes\r\n   ETITLE: TS TEMP\r\nENERGY: 0 296')
  flow.include('md.log',' * header\n\tDYNA>    0  3.75')
  flow.include('ref.crd','* card\r\n1\r\n   18   1 \t AR   AR  2 3 4  SEG1  18\r\n')
  const record='name\r\n\r\n\r\n  3  2  0  0  0  0  V2000\r\nM  END\r\n'
  flow.include('sample.sdf',record+'$$$$\r\n'+record+'$$$$\r\n')
  assert.equal(flow.latestSummary(),'sample.sdf · 2 条，首条 3 个原子、2 个键')
  await flow.send('查坐标卡')
  assert.deepEqual(Array.from(requests[0].body.context.files,f=>f.backend),['namd','charmm','charmm','openbabel'])
  assert.equal(requests[1].body.receipt.result.segment,'SEG1')
})

test('OpenMM XML mass must be a finite nonnegative decimal, and DTDs are rejected before parsing',async()=>{
  for(const [value,ok] of [['+.5E+2',true],['0',true],['-1',false],['-0',false],['1e309',false],['0x30',false],['DTDoc',false]]){
    const {flow,page,requests}=fixture([{id:'job',seq:1,type:'call',backend:'openmm',call:{tool:'mass',args:['sample.xml',0]}}])
    let parsed=false
    page.DOMParser=class{
      parseFromString(){parsed=true;return {documentElement:{nodeName:'System'},querySelectorAll:()=>[{getAttribute:()=>value}]}}
    }
    flow.include('sample.xml',value==='DTDoc'?'<!DoCtyPE System><System/>':'<System/>')
    await flow.send('读质量')
    assert.equal(parsed,value!=='DTDoc')
    assert.equal(requests[1].body.receipt.ok,ok,value)
    if(ok)assert.equal(requests[1].body.receipt.result.mass_Da,Number(value))
  }
})

test('cancellation and a replacement instruction invalidate a pending action',async()=>{
  for(const cancel of ['button','取消执行','不确认']){
    const {flow,$,requests,journal}=fixture([confirmation])
    await flow.send(held)
    if(cancel==='button')$('cancelAction').onclick()
    else await flow.send(cancel)
    $('confirmAction').onclick()
    await tick()
    assert.deepEqual(requests.map(r=>r.body.query),cancel==='button'?[held]:[held,cancel])
    assert.equal($('pendingAction').hidden,true)
    assert.equal(journal.archive().at(-1).status,cancel==='button'?'cancelled':'answer')
  }
  const {flow,$,requests}=fixture([confirmation])
  await flow.send(held)
  await flow.send('读取当前结构和选区信息')
  $('confirmAction').onclick()
  await tick()
  assert.deepEqual(requests.map(r=>r.body.query),[held,'读取当前结构和选区信息'])
})

test('confirmation is invalid after a change in workspace context',async()=>{
  const changes={
    structure:({page})=>page.idx++,
    provider:({$})=>$('provider').value='rules',
    model:({$})=>$('llm').value='another',
    port:({$})=>$('port').value='11435',
    selection:({state})=>state.revision++,
    frame:({page})=>page.frameNo++,
    step:({$})=>$('stepPs').value='0.002',
    point:({state})=>state.point.x++,
    attachment:({flow})=>flow.include('data.xml','<data/>')
  }
  for(const [name,change] of Object.entries(changes)){
    const f=fixture([confirmation])
    await f.flow.send(held)
    change(f)
    await f.flow.send('确认')
    await tick()
    assert.equal(f.requests.length,1,name)
    assert.equal(f.$('pendingAction').hidden,true,name)
    assert.match(f.messages.at(-1).text,/已变化/,name)
  }
})

test('model decides on history requests while explicit history button stays local',async()=>{
  const {flow,requests,journal,messages,$}=fixture([null,null,null,confirmation])
  await flow.send('查看上次结果')
  assert.equal(requests[0].body.query,'查看上次结果')
  journal.record(action,'已染色 1 个原子。',[{backend:'pymol',call:{tool:'color'},ok:true,text:'已染色'}])
  journal.record('继续','请指定选区。',[],'ask')
  journal.record('检查','未连接。',[],'error')
  await flow.send('复述上一轮的回答')
  assert.equal(messages.at(-1).text,'模型回答 · 操作已完成')
  await flow.send('查看历史记录')
  assert.deepEqual(requests.map(r=>r.body.query),['查看上次结果','复述上一轮的回答','查看历史记录'])
  assert.notEqual($('historyPanel').open,true)
  await flow.send(held)
  $('historyBtn').onclick()
  assert.equal($('historyPanel').open,true)
  const rows=$('historyList').children
  assert.equal(rows.length,7)
  assert.equal(rows[0].open,true)
  assert.match(rows.at(-2).children.at(-1).children.at(-1).textContent,/"tool": "color"/)
  $('historyClose').onclick()
  assert.equal($('historyPanel').open,false)
  assert.equal($('pendingAction').hidden,false)
  assert.equal(journal.archive().length,7)
  assert.equal(requests.length,4)
})

test('clearing history or switching models removes pending work and old receipts',async()=>{
  for(const id of ['clear','llm']){
    const {flow,requests,journal,$}=fixture([confirmation])
    journal.record('读取结构','旧结果')
    await flow.send(held)
    if(id==='llm')$('llm').value='another'
    $(id).dispatchEvent(new Event(id==='clear'?'click':'change'))
    $('confirmAction').onclick()
    await tick()
    assert.equal(flow.hasHistory(),false)
    assert.equal(requests.length,1)
    await flow.send('读取结构')
    assert.equal(requests[1].body.archive.length,0)
    assert.equal(requests[1].body.context.recent_turns.length,0)
    assert.equal(journal.archive()[0].turn,1)
  }
})

test('a question is not consent, and training confirmation wording can be cancelled or approved',async()=>{
  const {flow,requests,$}=fixture([confirmation,confirmation,confirmation,null,confirmation])
  const prompt=action+'，请先等我确认'
  await flow.send(prompt)
  assert.equal($('pendingText').textContent,prompt)
  for(const query of ['确认？','可以?']){
    await flow.send(query)
    assert.equal($('pendingAction').hidden,false)
    assert.equal(requests.at(-1).body.query,query)
  }
  await flow.send('还是取消刚才的配色吧，先保留当前状态。')
  assert.equal($('pendingAction').hidden,true)
  const lookup='没有我明确确认前先别查，用 phase-78.log，帮我找瞬时温度最高的那个步号。'
  await flow.send(lookup)
  await flow.send('确认，开始读吧。')
  await tick()
  assert.equal(requests.at(-1).body.query,'确认，开始读吧。')
  assert.equal(requests.at(-1).body.previous.query,lookup)
})

test('read a specific prior receipt without running the underlying action',async()=>{
  const {flow,requests,journal,messages}=fixture()
  journal.record('第一轮','上一次结果',[{backend:'pymol',call:{tool:'count_atoms'},ok:true,text:'4 个原子'}])
  journal.record('新操作','其他结果')
  await flow.send('查看第 1 轮的回执')
  assert.equal(requests.length,1)
  assert.equal(requests[0].body.query,'查看第 1 轮的回执')
  assert.equal(requests[0].body.archive[0].receipts[0].text,'4 个原子')
  assert.doesNotMatch(messages.at(-1).text,/count_atoms/)
})

test('previous geometry is one read-only result and expires on changed scope, coordinates or attachment',()=>{
  const {journal,page,flow,state}=fixture()
  page.window.bioGeometry={revision:7}
  const measure={backend:'vmd',ok:true,call:{tool:'atom_rmsf',args:['current','selected',2,5,1,0]}}
  journal.record('波动','已读',[measure])
  assert.deepEqual(Array.from(journal.snapshot().previous_geometry.args),measure.call.args)
  state.revision++
  assert.equal(journal.snapshot().previous_geometry.stale,true)
  journal.record('波动','已读',[measure])
  page.window.bioGeometry.revision++
  assert.equal(journal.snapshot().previous_geometry.stale,true)
  journal.beforeCall(measure.call)
  page.window.bioGeometry.revision++
  journal.record('先计算，再编辑','已完成',[measure,{backend:'pymol',ok:true,call:{tool:'translate',args:['selected',1,2,3,'current']}}])
  assert.equal(journal.snapshot().previous_geometry.stale,true)
  assert.equal(Object.keys(measure).includes('identity'),false)
  journal.record('编辑','完成',[{backend:'pymol',ok:true,call:{tool:'translate',args:['selected',1,2,3,'current']}}])
  assert.equal(journal.snapshot().previous_geometry,undefined)
  journal.record('波动','失败',[{...measure,ok:false}])
  assert.equal(journal.snapshot().previous_geometry,undefined)
  page.window.bioMath={parse:()=>({atoms:[{}],frames:[[]]})}
  flow.include('track.xyz','one')
  const peak={backend:'vmd',ok:true,result:2,call:{tool:'peak_x_frame',args:['track.xyz',10]}}
  journal.record('x','已读',[peak])
  assert.equal(journal.snapshot().previous_geometry.value,2)
  page.$('chips').children[0].children[1].onclick()
  flow.include('track.xyz','different')
  assert.equal(journal.snapshot().previous_geometry.stale,true)
  journal.clear()
  assert.equal(journal.snapshot().previous_geometry,undefined)
})

test('transport retries use one nonce and never repeat an already executed call',async()=>{
  const {flow,page,journal}=fixture()
  let mutations=0
  const submissions=[]
  page.window.crypto={randomUUID:()=> '01234567-89ab-cdef-a123-000000000000'}
  page.window.bioGeometry={context:()=>({api:1}),perform:()=>{
    mutations++
    return {ok:true,text:'完成变换'}
  }}
  page.post=async(_,body)=>{
    if(body.cancel)return {json:()=>({type:'cancelled'})}
    if(!body.id)return {json:()=>({type:'call',id:'job',seq:1,call_id:'first',...proposal})}
    submissions.push(body)
    if(submissions.length===1)throw Error('连接中断')
    return {json:()=>({type:'call',id:'job',seq:2,call_id:'first',...proposal})}
  }
  await flow.send('按上述参数旋转')
  assert.equal(mutations,1)
  assert.equal(submissions.length,2)
  assert.equal(submissions[0].request_id,submissions[1].request_id)
  assert.equal(submissions[0].call_id,'first')
  const turn=journal.archive().at(-1)
  assert.equal(turn.status,'interrupted')
  assert.equal(turn.receipts.length,1)
  assert.equal(turn.receipts[0].executor.surface,'web')
  assert.equal(turn.receipts[0].ok,true)
})

test('interrupted records are read-only in a refreshed tab and excluded from the new conversation',()=>{
  const {page,journal,$}=fixture()
  const values=new Map()
  page.window.sessionStorage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)}
  journal.checkpoint('旧页面的旋转',[],{...proposal,call_id:'old'})
  const restored=page.window.createDeskSession({scope:()=>1,stamp:()=>2,clearFollow:noop,run:()=>assert.fail('replayed')})
  restored.show()
  assert.equal(restored.archive().length,0)
  assert.equal(restored.snapshot().recent_turns.length,0)
  assert.match($('historyList').children[0].children[0].textContent,/中断/)
  assert.match($('historyList').children[0].children[2].textContent,/未收到回执/)
  assert.equal($('pendingAction').hidden,true)
  restored.forgetRecovery()
  assert.equal(values.size,0)
})
