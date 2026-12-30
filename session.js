// Keep a bounded journal. A linked workspace shares receipts, never pending approvals.
window.createDeskSession=({scope,stamp,run,clearFollow,geometryStamp})=>{
  let key,turns=[],counter=0,pending=null,measurement=null
  // A tab may close between a successful edit and its next model request.
  // This temporary record is for human review only. Never merge it with
  // another structure's prompt, restore an approval, or replay an action.
  const progressKey='biodesk.tool-progress.v2',recoveryKey='biodesk.interrupted.v2'
  let recovered
  try{
    const store=window.sessionStorage
    const last=store.getItem(progressKey)||store.getItem(recoveryKey)
    if(last){
      const snapshot=JSON.parse(last)
      if(Array.isArray(snapshot.receipts)){
        recovered=snapshot
        store.setItem(recoveryKey,last)
      }
      store.removeItem(progressKey)
    }
  }catch{}
  function checkpoint(query,receipts,pending){
    const snapshot={query,receipts:receipts.slice(-16),pending}
    try{window.sessionStorage.setItem(progressKey,JSON.stringify(snapshot))}catch{}
  }
  function settle(){
    try{window.sessionStorage.removeItem(progressKey)}catch{}
  }
  function forgetRecovery(){
    recovered=null
    try{window.sessionStorage.removeItem(recoveryKey)}catch{}
  }
  const reads=new Set(['trajectory_stats','atom_rmsf','frame_xyz','peak_x_frame','max_x_index'])
  const readStamps=new WeakMap()
  function beforeCall(call,source){
    // A model can ask for a read and then an edit in a single turn. Bind
    // the read to its input state, not to the state at the time of the answer.
    if(geometryStamp&&reads.has(call.tool))readStamps.set(call,geometryStamp(call,source))
  }
  const limit=(v,n)=>String(v??'').length>n?String(v).slice(0,n-1)+'…':String(v??'')
  function dismiss(){
    pending=null
    $('pendingAction').hidden=true
    $('pendingText').textContent=''
  }
  function clear(){
    turns=[];counter=0;key=scope();measurement=null
    dismiss();clearFollow()
    $('historyList').replaceChildren()
    $('historyBtn').textContent='历史'
  }
  function sync(){if(key!==scope())clear()}
  function record(query,answer,receipts=[],status='answer',timing,inference){
    sync()
    // A single read-only measurement can be a basis for the next request.
    // Never retain editing operations as follow-up commands.
    measurement=null
    if(geometryStamp&&status==='answer'){
      const read=receipts.findLast(r=>r.ok&&reads.has(r.call.tool))
      if(read){
        const identity=readStamps.has(read.call)?readStamps.get(read.call):geometryStamp(read.call)
        if(identity!=null){
          const lookup=receipts.findLast(r=>r.backend==='gromacs'&&['temp_at_frame','density_at_frame'].includes(r.call.tool))
          measurement={identity,call:read.call,value:Number.isSafeInteger(read.result)?read.result:undefined,
            column:read.call.tool==='peak_x_frame'&&lookup?.call.args[1]===read.result?lookup.call.tool:undefined}
        }
      }
    }
    turns.push({turn:++counter,query:limit(query,2000),status,answer:limit(answer,2000),
      receipts:receipts.slice(-16),frame:frameSlot===idx?frameNo+1:null,...(inference?{inference}:{})})
    if(timing)timing.turn=turns.at(-1)
    if(turns.length>32)turns.shift()
    $('historyBtn').textContent='历史 '+turns.length
    window.recommendations?.refresh()
  }
  function snapshot(){
    sync()
    const recent=turns.slice(-5).map(t=>({turn:t.turn,status:t.status,query:limit(t.query,180),
      answer:limit(t.answer,250),frame:t.frame,receipts:t.receipts.slice(-3).map(r=>({
        backend:r.backend,tool:r.call.tool,executor:r.executor,ok:r.ok,text:limit(r.text,130)}))}))
    const state={recent_turns:recent,archived_turns:turns.map(t=>t.turn)}
    if(measurement){
      const {identity,call,value,column}=measurement
      state.previous_geometry=identity===geometryStamp(call)?{tool:call.tool,args:call.args.slice(),value,column}:{stale:true}
    }
    return state
  }
  function show(operations=false){
    sync()
    const root=$('historyList')
    root.replaceChildren()
    if(recovered){
      const item=make('details',root,'')
      make('summary',item,'上次页面中断 · 仅供核对')
      make('p',item,'以下记录来自刷新前的页面，可能属于其他结构。系统不会重复执行。')
      if(recovered.pending)make('p',item,'最后一个调用未收到回执，请先检查目标软件状态。')
      make('pre',item,JSON.stringify(recovered,null,2))
      make('button',item,'移除此记录',()=>{
        forgetRecovery();item.remove()
        if(!turns.length)make('p',root,'当前结构和模型下还没有对话。')
      })
    }
    if(!turns.length&&!recovered)make('p',root,'当前结构和模型下还没有对话。')
    for(const t of [...turns].reverse()){
      const item=make('details',root,'')
      make('summary',item,'第 '+t.turn+' 轮 · '+limit(t.query,100))
      if(Number.isFinite(t.elapsedMs))showCommandLatency(item,t.elapsedMs)
      if(t.query.length>100)make('p',item,t.query)
      make('p',item,t.answer)
      if(t.inference){
        const detail=make('details',item,''),m=t.inference
        const count=m.usage_complete?m.usage.total_tokens+' tokens':'用量未完整提供'
        make('summary',detail,(m.protocol==='native'?'原生工具':'JSON')+' · '+m.requests+' 次推理 · '+count)
        make('pre',detail,JSON.stringify(m,null,2))
      }
      for(const r of t.receipts){
        const detail=make('details',item,'')
        make('summary',detail,(r.executor?r.executor.surface+' · '+r.executor.engine:r.backend)+' / '+r.call.tool+'　'+(r.ok?'成功':'未完成'))
        make('pre',detail,JSON.stringify(r,null,2))
      }
      item.open=t===turns.at(-1)
    }
    window.deskActivity?.show(!recovered&&(operations||!turns.length))
    $('historyPanel').showModal()
  }
  function present(job){
    pending=job
    $('pendingText').textContent=job.text
    $('pendingAction').hidden=false
  }
  function stage(query,question,receipts,timing,proposal,inference){
    sync()
    let text=query
    if(proposal){
      const {backend,call}=proposal
      text=backend+' · '+call.tool+' '+JSON.stringify(call.args)+' — '+question
    }
    present({stamp:stamp(),scope:scope(),text})
    record(query,question,receipts,'pending',timing,inference)
  }
  // A request may fail before it can reach the viewer. Restoring the panel
  // never resends a request or restores an affirmative click.
  function suspend(){
    const job=pending
    dismiss()
    return job
  }
  function restore(job){
    if(!job||pending||job.scope!==scope()||job.stamp!==stamp())return false
    present(job)
    return true
  }
  function resolve(yes,timing){
    if(!pending)return
    if(!timing&&typeof timeCommand==='function')return timeCommand(yes?'确认执行':'取消',t=>resolve(yes,t))
    const job=pending
    if(!yes){
      dismiss()
      clearFollow()
      msg('取消','me');msg('已取消，没有执行待确认操作。')
      if(job.scope===scope())record('取消','已取消，没有执行待确认操作。',[],'cancelled',timing)
      return
    }
    if(valid())return run('确认执行',timing,true)
  }
  function valid(){
    if(!pending||(pending.scope===scope()&&pending.stamp===stamp()))return true
    dismiss();clearFollow()
    msg('结构、模型、选区、帧或附件已变化。请核对后重新发送指令。')
    return false
  }
  $('historyBtn').onclick=()=>show(!!window.deskActivity?.archive().length)
  $('historyClose').onclick=()=>$('historyPanel').close()
  $('confirmAction').onclick=()=>resolve(true)
  $('cancelAction').onclick=()=>resolve(false)
  function resume(archive){
    // A pending confirmation belongs to its original UI and is never replayed.
    clear()
    turns=archive.slice(-32).filter(t=>Number.isSafeInteger(t.turn)&&Array.isArray(t.receipts))
    counter=turns.at(-1)?.turn||0
    $('historyBtn').textContent='历史'+(turns.length?' '+turns.length:'')
  }
  // Provider telemetry and UI timings stay out of future model contexts.
  const archive=(withTiming=false)=>withTiming?turns.slice():turns.map(({elapsedMs,inference,...turn})=>turn)
  return {checkpoint,settle,forgetRecovery,sync,clear,show,dismiss,suspend,restore,beforeCall,record,stage,snapshot,valid,resume,archive,hasHistory:()=>key===scope()&&turns.length>0}
}
