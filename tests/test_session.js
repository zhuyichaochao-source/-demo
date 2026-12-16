// Run the page's session and workflow together. No browser, server or model required.
const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm')
const script=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8')
const noop=()=>{}
const tick=()=>new Promise(resolve=>setImmediate(resolve))
const action='把选中的染成蓝色'
const held=action+'，等我确认'

function fixture(){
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
    window,$,location:{protocol:'http:'},document:{querySelectorAll:()=>[]},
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
      return {json:()=>({type:'answer',text:'操作已完成'})}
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

test('button and text confirmation each submit exactly the staged action once',async()=>{
  for(const confirm of ['button','我确认执行。']){
    const {flow,$,requests,journal}=fixture()
    await flow.send(held)
    assert.equal(requests.length,0)
    assert.equal($('pendingAction').hidden,false)
    assert.equal($('pendingText').textContent,action)
    assert.equal(journal.archive()[0].status,'pending')
    if(confirm==='button')$('confirmAction').onclick()
    else await flow.send(confirm)
    await tick()
    $('confirmAction').onclick()
    await tick()
    assert.equal($('pendingAction').hidden,true)
    assert.deepEqual(requests.map(r=>r.body.query),[action])
    assert.equal(journal.archive().at(-1).status,'answer')
  }
})

test('cancellation and a replacement instruction invalidate a pending action',async()=>{
  for(const cancel of ['button','取消执行','不确认']){
    const {flow,$,requests,journal}=fixture()
    await flow.send(held)
    if(cancel==='button')$('cancelAction').onclick()
    else await flow.send(cancel)
    $('confirmAction').onclick()
    await tick()
    assert.equal(requests.length,0)
    assert.equal($('pendingAction').hidden,true)
    assert.equal(journal.archive().at(-1).status,'cancelled')
  }
  const {flow,$,requests}=fixture()
  await flow.send(held)
  await flow.send('读取当前结构和选区信息')
  $('confirmAction').onclick()
  await tick()
  assert.deepEqual(requests.map(r=>r.body.query),['读取当前结构和选区信息'])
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
    const f=fixture()
    await f.flow.send(held)
    change(f)
    await f.flow.send('确认')
    await tick()
    assert.equal(f.requests.length,0,name)
    assert.equal(f.$('pendingAction').hidden,true,name)
    assert.match(f.messages.at(-1).text,/已变化/,name)
  }
})

test('repeating the last answer and opening its receipts do not rerun the operation',async()=>{
  const {flow,requests,journal,messages,$}=fixture()
  await flow.send('查看上次结果')
  assert.match(messages.at(-1).text,/没有可复述/)
  journal.record(action,'已染色 1 个原子。',[{backend:'pymol',call:{tool:'color'},ok:true,text:'已染色'}])
  journal.record('继续','请指定选区。',[],'ask')
  journal.record('检查','未连接。',[],'error')
  await flow.send(held)
  await flow.send('复述上一轮的回答')
  assert.equal(messages.at(-1).text,'已染色 1 个原子。')
  await flow.send('查看历史记录')
  assert.equal($('historyPanel').open,true)
  const rows=$('historyList').children
  assert.equal(rows.length,4)
  assert.equal(rows[0].open,true)
  assert.match(rows.at(-1).children.at(-1).children.at(-1).textContent,/"tool": "color"/)
  $('historyClose').onclick()
  assert.equal($('historyPanel').open,false)
  assert.equal($('pendingAction').hidden,false)
  assert.equal(journal.archive().length,4)
  assert.equal(requests.length,0)
})

test('clearing history or switching models removes pending work and old receipts',async()=>{
  for(const id of ['clear','llm']){
    const {flow,requests,journal,$}=fixture()
    journal.record('读取结构','旧结果')
    await flow.send(held)
    if(id==='llm')$('llm').value='another'
    $(id).dispatchEvent(new Event(id==='clear'?'click':'change'))
    $('confirmAction').onclick()
    await tick()
    assert.equal(flow.hasHistory(),false)
    assert.equal(requests.length,0)
    await flow.send('读取结构')
    assert.equal(requests[0].body.archive.length,0)
    assert.equal(requests[0].body.context.recent_turns.length,0)
    assert.equal(journal.archive()[0].turn,1)
  }
})

test('a question is not consent, and training confirmation wording can be cancelled or approved',async()=>{
  const {flow,requests,$}=fixture()
  await flow.send(action+'，请先等我确认')
  assert.equal($('pendingText').textContent,action)
  for(const query of ['确认？','可以?']){
    await flow.send(query)
    assert.equal($('pendingAction').hidden,false)
    assert.equal(requests.length,0)
  }
  await flow.send('还是取消刚才的配色吧，先保留当前状态。')
  assert.equal($('pendingAction').hidden,true)
  assert.equal(requests.length,0)
  await flow.send('没有我明确确认前先别查，用 phase-78.log，帮我找瞬时温度最高的那个步号。')
  await flow.send('确认，开始读吧。')
  await tick()
  assert.deepEqual(requests.map(r=>r.body.query),['用 phase-78.log，帮我找瞬时温度最高的那个步号'])
})

test('read a specific prior receipt without running the underlying action',async()=>{
  const {flow,requests,journal,messages}=fixture()
  journal.record('第一轮','上一次结果',[{backend:'pymol',call:{tool:'count_atoms'},ok:true,text:'4 个原子'}])
  journal.record('新操作','其他结果')
  await flow.send('查看第 1 轮的回执')
  assert.match(messages.at(-1).text,/count_atoms.*4 个原子/)
  assert.equal(requests.length,0)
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
