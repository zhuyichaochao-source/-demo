// Keep a bounded journal. A linked workspace shares receipts, never pending approvals.
window.createDeskSession=({scope,stamp,run,clearFollow,geometryStamp})=>{
  let key,turns=[],counter=0,pending=null,measurement=null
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
  function record(query,answer,receipts=[],status='answer'){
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
      receipts:receipts.slice(-16),frame:frameSlot===idx?frameNo+1:null})
    if(turns.length>32)turns.shift()
    $('historyBtn').textContent='历史 '+turns.length
    window.recommendations?.refresh()
  }
  function snapshot(){
    sync()
    const recent=turns.slice(-5).map(t=>({turn:t.turn,status:t.status,query:limit(t.query,180),
      answer:limit(t.answer,250),frame:t.frame,receipts:t.receipts.slice(-3).map(r=>({
        backend:r.backend,tool:r.call.tool,ok:r.ok,text:limit(r.text,130)}))}))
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
    if(!turns.length)make('p',root,'当前结构和模型下还没有对话。')
    for(const t of [...turns].reverse()){
      const item=make('details',root,'')
      make('summary',item,'第 '+t.turn+' 轮 · '+limit(t.query,100))
      if(t.query.length>100)make('p',item,t.query)
      make('p',item,t.answer)
      for(const r of t.receipts){
        const detail=make('details',item,'')
        make('summary',detail,r.backend+' / '+r.call.tool+'　'+(r.ok?'成功':'未完成'))
        make('pre',detail,JSON.stringify(r,null,2))
      }
      item.open=t===turns.at(-1)
    }
    window.deskActivity?.show(operations||!turns.length)
    $('historyPanel').showModal()
  }
  function stage(query,action,question){
    sync()
    pending={action,stamp:stamp(),scope:scope()}
    $('pendingText').textContent=action
    $('pendingAction').hidden=false
    record(query,question,[],'pending')
  }
  function resolve(yes){
    if(!pending)return
    const job=pending
    dismiss();clearFollow()
    if(!yes){
      msg('取消','me');msg('已取消，没有执行待确认操作。')
      if(job.scope===scope())record('取消','已取消，没有执行待确认操作。',[],'cancelled')
      return
    }
    if(job.scope!==scope()||job.stamp!==stamp()){
      msg('结构、模型、选区、帧或附件已变化。请核对后重新发送指令。')
      return
    }
    run(job.action)
  }
  function intercept(q){
    q=q.trim()
    const clean=q.replace(/[。！!\s，,]/g,'')
    if(pending&&/^(?:我)?(?:确认|确定|可以|同意|继续|执行|好|批准|按原计划|Approved|Confirm).*?[?？]/i.test(clean)){
      field.value='';msg(q,'me');msg('仍在等待确认，尚未执行。请点击确认或取消。');return true
    }
    if(pending&&(/^(?:我)?(?:确认|确定|同意|可以|执行|继续|好的?)(?:了|吧|执行|开始|开始执行|继续|继续执行|就这样|按原计划|开始读吧|开始读取)?$/.test(clean)||
        /^(?:Approved\.?(?:Goahead\.?)?|Confirm\.?|(?:好|可以)?按刚才(?:说的)?(?:颜色|要求|指令|计划)执行(?:只改现在选中的)?|确认了查吧|现在可以读了|可以按刚说的做)$/i.test(clean))){
      field.value='';resolve(true);return true
    }
    if(/^(?:取消|取消执行|取消操作|算了|先不做了|别执行了|不用了|不确认|cancel(?:thisrequest)?\.?)$/i.test(clean)||
        pending&&/^(?:还是)?(?:取消刚才|取消这|先取消|不要执行|先别执行了|先不做|放弃这|不批准|别动了)/.test(clean)){
      field.value=''
      if(pending)resolve(false)
      else{clearFollow();msg(q,'me');msg('未执行新的操作，已结束追问。')}
      return true
    }
    sync()
    if(/^(?:打开|查看|显示)?(?:历史记录|对话历史|操作记录|操作历史|历史回执)$/.test(clean)){
      field.value='';show(clean.includes('操作'));return true
    }
    if(/^(?:查看|重复|复述|显示|再说一次)?(?:上次|刚才|上一轮)的?(?:结果|回答|读数|回执)(?:是多少)?$/.test(clean)){
      field.value='';msg(q,'me')
      const last=turns.findLast(t=>t.status==='answer')
      msg(last?last.answer:'当前会话还没有可复述的结果。');return true
    }
    const past=clean.match(/^(?:查看|重复|复述|显示)?第(\d+)轮的?(?:结果|回答|读数|回执)$/)
    if(past){
      const entry=turns.find(t=>t.turn===Number(past[1]))
      field.value='';msg(q,'me')
      msg(entry?entry.answer+(clean.endsWith('回执')?'\n'+entry.receipts.map(r=>r.call.tool+' · '+r.text).join('\n'):''):'该轮不在当前会话中。')
      return true
    }
    const hold=/(?:请)?(?:先等我确认|等我确认(?:后再执行)?|暂停到我确认|先别执行|先不要执行|先不执行|等待确认|先确认再执行|没有我明确确认前先别查|wait for (?:my )?confirmation(?: first)?|do nothing until I confirm)/ig
    if(hold.test(q)){
      dismiss();clearFollow();field.value='';msg(q,'me')
      const action=q.replace(hold,'').replace(/先别动[。！]?|先别读取|暂不动手|我考虑/g,'').replace(/^[\s，,。；;、]+|[\s，,。；;、]+$/g,'').trim()
      if(!action||/先别|不要执行|不执行|暂不|不要操作|禁止/.test(action)){
        msg('已暂停。请在准备好后发送完整指令。');return true
      }
      const reply='已暂停，请核对待执行的指令。'
      stage(q,action,reply);msg(reply);return true
    }
    if(pending){dismiss();clearFollow();msg('已取消上一条待确认操作。')}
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
  return {sync,clear,dismiss,beforeCall,record,stage,snapshot,intercept,resume,archive:()=>turns.slice(),hasHistory:()=>key===scope()&&turns.length>0}
}
