// Run the real form handlers with a delayed or disconnected extension host.
const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const path=require('node:path')
const vm=require('node:vm')

const source=fs.readFileSync(path.join(__dirname,'..','cloud_settings.js'),'utf8')
const next=()=>new Promise(resolve=>setImmediate(resolve))
const root='https://provider.invalid/v1'
const status={base:'https://existing.invalid',configured:true,model:'initial',revision:'first'}

function fixture(){
  const elements=new Map(),requests=[],timers=new Set()
  const document={activeElement:null}
  function $(id){
    if(!elements.has(id)){
      const node=Object.assign(new EventTarget(),{
        id,value:'',hidden:false,disabled:false,dataset:{},options:[],
        setAttribute(){},removeAttribute(){},replaceChildren(){},select(){this.selected=true},
        focus(){document.activeElement=this},
        showModal(){this.open=true},
        close(){this.open=false;this.dispatchEvent(new Event('close'))}
      })
      elements.set(id,node)
    }
    return elements.get(id)
  }
  const window={bioDeskEditor:true,deskLink:{
    cloudSettings(body){
      return new Promise((resolve,reject)=>requests.push({
        data:{...body},reject,reply:value=>resolve({ok:true,json:async()=>value})
      }))
    }
  }}
  vm.runInNewContext(source,{
    $,window,document,location:{protocol:'https:'},provider:{value:'rules'},list:$('models'),
    setTimeout(fn){timers.add(fn);return fn},clearTimeout(fn){timers.delete(fn)}
  })
  function type(id,value){
    const node=$(id)
    assert.equal(node.disabled,false)
    node.focus()
    node.value=value
    node.dispatchEvent(new Event('input'))
  }
  function fill(){
    type('cloudBase',root)
    type('cloudKey','placeholder')
    type('cloudModel','中文模型')
  }
  function check(){
    assert.equal($('cloudBase').value,root)
    assert.equal($('cloudKey').value,'placeholder')
    assert.equal($('cloudModel').value,'中文模型')
    assert.equal(document.activeElement,$('cloudModel'))
  }
  $('cloudOpen').onclick()
  return {$,requests,fill,check,type,timeout:()=>[...timers].forEach(fn=>fn())}
}

test('typing while opening wins over a late model and address, without stealing focus',async()=>{
  const {requests,fill,check,$}=fixture()
  fill()
  requests[0].reply(status)
  await next()
  check()
  assert.equal($('cloudSave').disabled,false)
  $('cloudCancel').onclick()
  assert.equal($('cloudKey').value,'')
  assert.equal($('cloudKey').type,'password')
})

test('disconnected editor allows editing and retry never submits the draft',async()=>{
  const {requests,fill,check,$}=fixture()
  requests[0].reject(new Error('Unsupported route'))
  await next()
  fill()
  assert.equal($('cloudSave').disabled,true)
  assert.equal($('cloudTest').textContent,'重新连接')
  $('cloudTest').onclick()
  assert.equal(requests[1].data.op,'status')
  assert.equal('key' in requests[1].data,false)
  requests[1].reply(status)
  await next()
  check()
  assert.equal(requests.length,2)
  assert.equal($('cloudSave').disabled,false)
})

test('timeout and stale responses cannot alter new inputs or activate saving',async()=>{
  const {requests,fill,check,timeout,$}=fixture()
  fill()
  timeout()
  await next()
  requests[0].reply(status)
  await next()
  check()
  assert.equal($('cloudSave').disabled,true)
  assert.equal($('cloudTest').disabled,false)
})

test('a changed destination invalidates a pending list and clears the bound key',async()=>{
  const {requests,fill,type,$}=fixture()
  requests[0].reply(status)
  await next()
  fill()
  $('cloudTest').onclick()
  assert.equal(requests[1].data.op,'test')
  type('cloudBase',root+'/other')
  requests[1].reply({base:root,models:['stale']})
  await next()
  assert.equal($('cloudBase').value,root+'/other')
  assert.equal($('cloudKey').value,'')
  assert.equal($('cloudModel').value,'中文模型')
  assert.equal($('cloudOptions').hidden,true)
  assert.equal($('cloudTest').disabled,false)
})
