// Launchers, job controls and file routing for the existing BioDesk page.
window.mdStudio=(()=>{
  const dialog=$('mdStudio'),files=window.mdFiles,player=window.mdPlayer
  const engines=['NAMD','GROMACS','OpenMM','CHARMM']
  const desktopNames=['PyMOL','VMD','ChimeraX'], names=[...desktopNames,'Open Babel','BLAST+',...engines]
  const descriptions=['选区、测距和结构出图','轨迹播放与逐帧查看','原生 AI 面板与离屏出图','结构预览与格式转换','本机数据库与比对表',
    '动力学模拟与能量日志','动力学模拟与 XTC 轨迹','Python 模拟与状态记录','动力学模拟与坐标卡']
  const stateText={queued:'排队中',running:'计算中',cancelling:'停止中',cancelled:'已取消',failed:'失败',succeeded:'已完成'}
  const active=j=>['queued','running','cancelling'].includes(j.state)
  const isServer=location.protocol!=='file:'
  const owned=new Map()
  let engine='NAMD',jobs=[],selected=null,tab='Run',poll=0,revision=0,reveal=null,viewer=null,opening=false,readSerial=0
  const needs={
    NAMD:'PSF + PDB + PRM / PAR，可加 .namd 或 .conf',
    GROMACS:'单个 TPR，或 MDP + TOP + GRO / PDB 及配套 ITP',
    OpenMM:'System XML + PDB，可加运行参数 JSON',
    CHARMM:'PSF + PDB / CRD + PRM，可加 RTF 和 .inp'
  }
  const usage={
    NAMD:'支持单段 run 或 numsteps、简单 set 变量和常用控温参数。省略配置时使用 Langevin，晶胞取自 PDB。',
    GROMACS:'请同时选中引用到的 ITP 和可选 NDX。TPR 的步数和输出间隔已编译，需包含完整轨迹和能量。',
    OpenMM:'请用序列化的 System XML，支持常用标准力场。状态 XML 和 Python 脚本不能代替 System。JSON 可指定 steps、temperature、timestep_fs 和 friction。',
    CHARMM:'支持单段 LEAP Langevin 和 VSWITCH，数字原子类型需附 RTF。省略脚本时使用 PSF、坐标与参数生成单段计算。'
  }
  let custom=true, packet=null, inspected=null, validating=false, importID=0, failed='', presetOK=true
  const nativeFields=['mdNativeSteps','mdNativeDt','mdNativeTemp']
  function notify(text='',error=false){
    $('mdNotice').hidden=!text;$('mdNotice').classList.toggle('error',error)
    $('mdNotice').textContent=text
  }
  function report(e){
    const text=e?.message||'本机服务未响应，请检查 BioDesk 是否正在运行。'
    if(dialog.open)notify(text,true)
    else msg(text)
  }
  async function rpc(op,params={}){
    if(!isServer)throw Error('请通过启动脚本打开 BioDesk 本机服务。')
    const response=await rawPost('simulation',{op,...params})
    if(['download','dcd'].includes(op)&&!response.headers.get('Content-Type')?.includes('json'))return response.blob()
    const result=await response.json()
    if(result.error)throw Error(result.error)
    return result
  }
  const timestamp=j=>new Date(j.created*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false})
  const duration=j=>+(j.steps*(j.timestepFs??2)/1000).toPrecision(9)
  const filename=j=>j.engine+'-'+(j.custom?'MD-'+j.id.slice(0,6):'Ar')+'-'+j.steps+'steps'+(j.temperature!=null?'-'+j.temperature+'K':'')
  async function download(j){
    const blob=await rpc('download',{id:j.id})
    if(!(blob instanceof Blob))throw Error('未能下载结果。')
    saveFile(blob,filename(j)+'.zip')
  }
  async function nativeRequest(op,settings={}){
    if(!isServer)throw Error('请先启动 BioDesk 本机服务。')
    if(!packet?.length)throw Error('请先选择输入文件。')
    const r=await rawPost('simulation/files',{op,engine,settings,files:packet})
    const data=await r.json()
    if(data.error)throw Error(data.error)
    return data
  }
  function setSource(own){
    custom=own
    $('mdCustom').setAttribute('aria-pressed',String(own))
    $('mdDemo').setAttribute('aria-pressed',String(!own))
    for(const id of ['mdPreset','mdPresetParams','mdDemoHelp'])$(id).hidden=own
    for(const id of ['mdUploadBox','mdNativeHelp'])$(id).hidden=!own
    $('mdSteps').disabled=$('mdTemp').disabled=own
    configure(engine)
  }
  function clearNative(){
    importID++;inspected=packet=null;validating=false;failed=''
    $('mdFileNames').textContent=''
    for(const id of nativeFields)$(id).value=''
    configure(engine)
  }
  function estimate(){
    if(!inspected)return validating?'正在检查输入…':failed?'请检查输入文件':'可多选或拖入一套文件'
    const steps=$('mdNativeSteps').valueAsNumber,dt=$('mdNativeDt').valueAsNumber
    if(!(steps>=1&&steps<=1000000&&Number.isInteger(steps)&&dt>=.001&&dt<=10))return '请核对运行参数'
    let frames=inspected.locked?steps/inspected.stride:Math.min(100,Math.floor(1700000/inspected.atoms)-1)
    while(frames>1&&steps%frames)frames--
    if(!inspected.locked&&frames<10&&steps<=Math.min(1000,Math.floor(1700000/inspected.atoms)-1))frames=steps
    return +(steps*dt/1000).toPrecision(9)+' ps · '+frames+' 帧 + 初始结构'
  }
  function engineFor(list){
    const has=re=>list.some(f=>re.test(f.name))
    if(has(/\.(mdp|top|itp|tpr|ndx|gro)$/i))return 'GROMACS'
    if(has(/\.(namd|conf)$/i))return 'NAMD'
    if(has(/\.(xml|json)$/i))return 'OpenMM'
    if(has(/\.(rtf|crd|inp)$/i))return 'CHARMM'
    return ['NAMD','CHARMM'].includes(engine)?engine:'NAMD'
  }
  async function inspectNative(list=null,auto=false){
    if(opening)return
    const id=++importID
    reveal=null;readSerial++;inspected=null;failed='';validating=true
    if(list){
      packet=null
      if(auto)engine=engineFor(list)
      $('mdFileNames').textContent=list.map(f=>f.name).join(' · ')
    }
    setSource(true);show('Run')
    try{
      if(list){
        if(!list.length||list.length>40||list.reduce((n,f)=>n+f.size,0)>24000000)
          throw Error('请选择最多 40 个输入文件，合计不超过 24 MB。')
        const encoded=await Promise.all(list.map(async f=>({name:f.name,data:files.b64(await f.arrayBuffer())})))
        if(id!==importID)return
        packet=encoded
      }
      const meta=await nativeRequest('inspect')
      if(id!==importID)return
      inspected=meta
      $('mdNativeSteps').value=meta.steps
      $('mdNativeDt').value=meta.timestepFs
      $('mdNativeTemp').value=meta.temperature??''
      if(custom&&dialog.open&&tab==='Run')notify('已载入 '+engine+' 输入，核对参数后点「运行 '+engine+'」。')
    }catch(error){
      if(id!==importID)return
      failed=error.message||'校验失败，请检查本机服务。'
      if(custom&&dialog.open&&tab==='Run')notify(failed,true)
    }finally{
      if(id===importID){validating=false;configure(engine)}
    }
  }
  function nativeSettings(){
    if(!inspected||inspected.engine!==engine)throw Error('请先核对输入文件。')
    if(inspected.locked)return {}
    const settings={steps:$('mdNativeSteps').valueAsNumber,timestepFs:$('mdNativeDt').valueAsNumber}
    if(inspected.temperature!=null)settings.temperature=$('mdNativeTemp').valueAsNumber
    return settings
  }
  function show(page='Run'){
    if(!dialog.open){$('taskPanel').hidden=true;dialog.showModal()}
    tab=page;notify();dialog.scrollTop=0
    for(const name of ['Apps','Run','Replay']){
      $('md'+name).hidden=name!==page
      $('md'+name+'Tab').setAttribute('aria-pressed',String(name===page))
    }
    if(page!=='Replay')player.pause()
    if(page==='Apps'){displayApps();check().then(displayApps)}
    if(page==='Run'){configure(engine);renderJobs();refresh()}
    if(page==='Replay')player.draw()
  }
  function configure(name){
    if(engines.includes(name)&&name!==engine){
      engine=name
      if(custom&&packet&&!opening){inspectNative();return}
      if(inspected?.engine!==engine)inspected=null
    }
    for(const el of $('mdEngines').children){
      el.setAttribute('aria-pressed',String(el.textContent===engine))
      el.disabled=opening||validating
    }
    for(const id of ['mdCustom','mdDemo','mdPickFiles','mdClearFiles'])$(id).disabled=opening
    $('mdRequired').textContent=needs[engine]
    $('mdNativeNote').textContent=inspected?.notes||usage[engine]
    $('mdFileList').hidden=!packet&&!validating&&!failed
    $('mdUploadBox').classList.toggle('filled',!$('mdFileList').hidden)
    $('mdPickLabel').textContent=packet?'↑ 重新选择':'↑ 选择输入文件'
    $('mdDetected').textContent=validating?'检查文件中…':failed?'未通过校验':inspected?
      inspected.atoms.toLocaleString('zh-CN')+' 个原子 · '+inspected.mode+(inspected.locked?' · 参数已锁定':''):''
    $('mdDetected').classList.toggle('error',!!failed)
    $('mdNativeParams').hidden=!custom||!inspected
    for(const id of nativeFields)$(id).disabled=!custom||!inspected||!!inspected.locked||
      id==='mdNativeTemp'&&inspected.temperature==null
    $('mdStart').textContent='运行 '+engine
    $('mdEstimate').textContent=custom?estimate():'100 帧 · 每 '+(+($('mdSteps').value)/50000)+' ps 采样'
    $('mdStart').disabled=opening||!isServer||inventory.tools?.[engine]===false||
      (custom?validating||inspected?.engine!==engine:!presetOK)
    if(inventory.tools?.[engine]===false)$('mdEstimate').textContent='本机未检测到 '+engine
    if(!isServer)$('mdEstimate').textContent='需要本机服务'
  }
  function setup(name){configure(name);show('Run')}
  function workspaceButtons(n){
    $('mdSetup').hidden=!engines.includes(n)
    $('mdLaunch').textContent=n==='PyMOL'?'打开 PyMOL':'启动 '+n
    $('mdLaunch').hidden=n==='VMD'
  }
  function displayApps(){
    const list=$('mdAppList');list.replaceChildren()
    for(const [k,n] of names.entries()){
      const card=make('div',list,'');card.className='mdApp'
      const head=make('div',card,'');head.className='mdFlex'
      make('h3',head,n)
      const available=n==='PyMOL'?inventory.pymolDesktop:n==='VMD'?inventory.vmdDesktop:inventory.tools?.[n]
      const tag=make('small',head,available?(n==='ChimeraX'&&inventory.chimeraxMode==='offscreen'?'离屏可用':'已接入'):available===false?'未检测到':'检测中')
      if(available)tag.className='mdAvail'
      make('p',card,descriptions[k])
      const row=make('div',card,'');row.className='mdActions'
      const button=make('button',row,desktopNames.includes(n)?(n==='ChimeraX'?'打开面板':'打开窗口'):'启动',()=>launch(n).catch(report))
      button.dataset.engine=n;button.className='mdLine';button.disabled=available===false&&n!=='ChimeraX'
      if(engines.includes(n)){
        const run=make('button',row,'模拟',()=>setup(n));run.className='mdPrimary';run.disabled=available===false
      }else if(!desktopNames.includes(n)){
        make('button',row,'工作区',()=>{dialog.close();workspace(n)}).className='mdLine'
      }
    }
  }
  async function launch(n){
    if(opening)return
    opening=true
    const clicked=[...$('mdAppList').querySelectorAll('[data-engine]')].find(el=>el.dataset.engine===n)
    if(clicked){clicked.disabled=true;clicked.textContent='启动中…'}
    try{
      if(n==='ChimeraX'){
        if(dialog.open)dialog.close()
        return await window.bioChimeraX.open()
      }
      if(n==='PyMOL'||n==='VMD'){
        const text=n==='PyMOL'?(await window.bioDesktop.open(true)).text:await window.analysisDesk.openVMD(true)
        if(dialog.open)dialog.close()
        msg(text)
        return text
      }
      const resultData=await (await post('tool',{tool:n,kind:'open'})).json()
      if(resultData.error)throw Error(resultData.error)
      if(dialog.open)dialog.close()
      workspace(n);$('receipt')?.remove()
      const receipt=make('div',result,'');receipt.id='receipt'
      make('pre',receipt,resultData.text)
      msg(n+' · '+resultData.text)
      return resultData.text
    }finally{
      opening=false;configure(engine)
      if(clicked){clicked.disabled=false;clicked.textContent=n==='ChimeraX'?'打开面板':['PyMOL','VMD'].includes(n)?'打开窗口':'启动'}
    }
  }
  function renderJobs(){
    const pending=jobs.filter(active)
    $('mdOpen').classList.toggle('active',pending.length>0)
    $('mdCounts').textContent=pending.length?pending.length+' 项待完成':jobs.length?'最近 '+jobs.length+' 项':''
    if(!dialog.open||tab!=='Run')return
    const container=$('mdJobs')
    const previous=container.scrollTop
    $('mdEmptyJobs').hidden=!!jobs.length
    const handle=document.activeElement?.dataset?.key
    container.replaceChildren()
    for(const j of jobs){
      const box=make('div',container,'');box.className='mdJob';box.dataset.state=j.state;box.dataset.id=j.id
      const head=make('div',box,'');head.className='mdFlex'
      make('strong',head,j.engine+' · '+duration(j)+' ps'+(j.temperature!=null?' · '+j.temperature+' K':''))
      make('span',head,stateText[j.state]||'未知').className='mdState'
      if(j.custom)make('div',box,j.system+' · '+j.atoms.toLocaleString('zh-CN')+' 个原子').className='mdSystemName'
      if(active(j)){
        const progress=make('progress',box,'');progress.max=j.steps;progress.value=j.completed
        progress.setAttribute('aria-label',j.engine+' 模拟进度')
        make('small',box,j.stage+' · '+j.completed.toLocaleString('en-US')+' / '+j.steps.toLocaleString('en-US')+' 步')
      }else if(j.summary){
        make('small',box,(j.original?'首次示例 · ':'')+timestamp(j)+' · '+j.summary.frames+' 帧 · 末温 '+j.summary.lastK.toFixed(2)+' K')
      }else make('small',box,timestamp(j)+' · '+j.stage)
      const buttons=make('div',box,'');buttons.className='mdActions'
      function add(text,fn,style='mdLine'){
        const button=make('button',buttons,text,async()=>{
          button.disabled=true
          try{await fn()}catch(e){report(e)}finally{button.disabled=false}
        })
        button.className=style;button.dataset.key=j.id+text
        if(button.dataset.key===handle)button.focus({preventScroll:true})
      }
      if(j.state==='succeeded'){
        add('播放',()=>replay(j,true),'mdPrimary')
        add('下载',()=>download(j))
      }else if(['queued','running'].includes(j.state)){
        add(j.state==='queued'?'取消':'停止',async()=>{
          if(reveal===j.id)reveal=null
          await rpc('cancel',{id:j.id});await refresh()
        },'mdCancel')
      }
      if(!active(j)&&j.custom)add('选择新文件',()=>{
        notify();clearNative();setSource(true);configure(j.engine);$('mdUserFiles').click()
      })
      if(!active(j)&&!j.custom)add('复用参数',()=>{
        presetOK=true;setSource(false)
        $('mdSteps').value=j.steps;$('mdTemp').value=j.temperature;configure(j.engine)
        notify('已载入 '+j.engine+' 的运行参数。');$('mdStart').focus()
      })
      add('日志',async()=>{
        const {text}=await rpc('log',{id:j.id})
        $('mdLogName').textContent=j.engine+' · '+timestamp(j)+' · 日志末尾'
        $('mdLogText').textContent=text;$('mdLog').hidden=false;$('mdLog').open=true
        $('mdLogText').scrollTop=$('mdLogText').scrollHeight
        $('mdLog').scrollIntoView({block:'nearest'})
      },'')
    }
    container.scrollTop=previous
  }
  function observe(job,scope){
    const end=window.analysisDesk.begin(job.engine+' · '+(job.custom?job.atoms+' 个原子':'氩原子模拟')+' · '+duration(job)+' ps')
    end.memoryScope=scope
    if(window.deskActivity&&scope===window.deskActivity.epoch())
      window.deskActivity.add('start',{source:'simulation',engine:job.engine,detail:job.engine+' · '+job.steps+' 步'})
    owned.set(job.id,end)
  }
  async function refresh(){
    if(!isServer)return
    const rev=++revision;clearTimeout(poll)
    try{
      const data=await rpc('list')
      if(rev!==revision)return
      jobs=data.jobs;renderJobs()
      for(const j of jobs){
        const end=owned.get(j.id)
        if(!end)continue
        if(active(j)){end.progress?.(j.completed,j.steps,j.stage);continue}
        owned.delete(j.id)
        const ok=j.state==='succeeded'
        if(window.deskActivity&&end.memoryScope===window.deskActivity.epoch())
          window.deskActivity.add('finish',{source:'simulation',engine:j.engine,detail:j.engine+' · '+stateText[j.state]+(ok?' · '+j.summary.frames+' 帧':'')})
        const text=ok?j.engine+' · '+j.summary.frames+' 帧 · '+j.summary.durationPs+' ps · 末温 '+j.summary.lastK.toFixed(2)+' K':j.stage
        end(text,ok?()=>replay(j).catch(report):null,!ok,j.state==='cancelled')
        if(!dialog.open)msg(text)
        if(j.id===reveal){
          reveal=null
          if(ok&&dialog.open&&tab==='Run')replay(j).catch(report)
        }
      }
    }catch(error){
      if(dialog.open&&tab==='Run')report(error)
    }finally{
      if(rev===revision&&(jobs.some(active)||owned.size||dialog.open&&tab==='Run'))
        poll=setTimeout(refresh,jobs.some(active)||owned.size?700:5500)
    }
  }
  async function start(name,steps=10000,temperature=100,fromAgent=false,own=false){
    if(opening)throw Error('另一项启动操作尚未完成。')
    if(own&&(!inspected||name!==inspected.engine))throw Error('请先选择并核对本次模拟的文件。')
    if(!own&&fromAgent&&custom&&packet)throw Error('已选择自己的输入文件。请在「模拟与回放」中确认参数并运行，或明确切换到氩原子示例。')
    opening=true;configure(engine);notify()
    try{
      const scope=window.deskActivity?.epoch()
      const job=own?await nativeRequest('start',nativeSettings()):await rpc('start',{engine:name,steps,temperature})
      observe(job,scope)
      if(!fromAgent)reveal=job.id
      await refresh()
      $('mdJobs').scrollTop=0
      return job
    }finally{opening=false;configure(engine)}
  }
  function display(data,job=null,at){
    selected=job;reveal=null
    show('Replay')
    $('mdZip').hidden=!job
    $('mdDcd').hidden=!job&&!files.dcdClock(data)
    $('mdDcd').title=job?'下载已校验的 DCD 轨迹':'将回放采样点导出为 DCD 坐标，不含原生附加数据'
    $('mdPdb').hidden=!data.pdb
    player.set(data,at)
    if(job&&data.pdb&&$('mdToVmd').disabled){
      $('mdToVmd').disabled=false
      $('mdToVmd').title='在独立 VMD 窗口直接读取完整 DCD，保留主视图'
    }
  }
  async function replay(job,autoplay=false){
    const serial=++readSerial
    const result=await rpc('result',{id:job.id})
    if(serial!==readSerial)return
    const data=files.unpack(result)
    display(data,job)
    if(autoplay)player.play()
    return data
  }
  async function latest(name,play=false){
    await refresh()
    const job=jobs.find(j=>(!name||j.engine===name)&&(play?j.state==='succeeded':true))
    if(!job)throw Error('尚无匹配的本机模拟任务。')
    if(play)await replay(job,true)
    return job
  }
  function handles(list){
    return list.some(f=>files.isInput(f)||/\.(bdsim|zip|xtc|dcd|psf|prm|par|rtf|itp|conf|ndx|top|tpr)$/i.test(f.name))||
      list.length>1&&list.some(f=>/\.(xml|json)$/i.test(f.name))
  }
  async function importFiles(items){
    const list=Array.from(items)
    if(!list.length)return
    const serial=++readSerial
    const input=list.some(f=>/\.bdrun$/i.test(f.name))||
      list.some(f=>f.name==='argon-openmm.json')&&!list.some(f=>/\.xml$/i.test(f.name))
    if(!input&&list.some(f=>/\.(namd|inp|mdp|top|psf|prm|par|rtf|conf|itp|ndx|tpr|gro|xml|json|crd)$/i.test(f.name)))
      return inspectNative(list,true)
    if(input){presetOK=false;setSource(false)}
    show(input?'Run':'Replay');notify('正在校验文件…')
    try{
      if(input){
        const config=await files.parameters(list,params=>rpc('inputs',params))
        if(serial!==readSerial)return
        $('mdSteps').value=config.steps;$('mdTemp').value=config.temperature
        presetOK=true;configure(config.engine)
        notify('已载入 '+config.engine+' 输入，核对参数后点「运行 '+config.engine+'」。')
        return
      }
      const data=await files.load(list,async payload=>(await rawPost('tool',payload)).json(),
        idx>=2&&(!formats[idx]||formats[idx]==='pdb')?samples[idx]:'')
      if(serial!==readSerial)return
      display(data)
    }catch(error){
      if(serial!==readSerial)return
      notify(error instanceof SyntaxError?'文件内容无法解析，请检查格式。':error.message||'文件读取失败。',true)
    }
  }

  function fromViewer(){
    stop()
    try{
      if(viewer&&viewer.list===frames)display(viewer.data,viewer.job,frameNo)
      else display(files.validate(files.pdbTrajectory(frames,model.options[idx].text)),null,frameNo)
    }catch(error){report(error)}
  }
  async function toViewer(target){
    const vmd=target==='vmd'
    try{
      player.pause()
      const d=player.current(),at=player.index()
      if(vmd&&selected&&(d.rows.length*d.atoms>100000||d.rows.length>120)){
        const job=selected
        $('mdToVmd').disabled=true;notify('正在 VMD 中打开完整轨迹…')
        try{
          const opened=await rpc('vmd',{id:job.id,settings:webSettings()})
          if(job===selected)notify(opened.text)
        }finally{if(job===selected)$('mdToVmd').disabled=false}
        return
      }
      if(viewer?.data!==d||viewer.list!==frames){
        const list=files.toPDB(d)
        workspace('VMD');window.analysisDesk.clearCurve()
        trajectory(list,d.title)
        viewer={list,data:d,job:selected}
        if(d.pdb.includes(' AR  ')||d.pdb.includes(' NE  ')){mode=2;tint='青';paint();v.zoom(.85);v.render()}
        if((d.thermal||d.energy)&&d.rows.every(r=>r.slice(2).every(Number.isFinite))){
          const txt=['time_ps,temperature_K,potential_kcal_mol,kinetic_kcal_mol,total_kcal_mol',
            ...d.rows.map((r,k)=>[r[1]??k+1,...r.slice(2)].join(','))].join('\n')
          chart(txt,'VMD',d.engine+'-energy.csv',false)
          $('rowMatch').checked=true;$('rowMatch').onchange()
        }
      }
      frame(at)
      panel.hidden=false
      dialog.close()
      if(target==='chimerax')await window.bioChimeraX.open()
      else if(vmd)msg(await window.analysisDesk.openVMD(true))
      else msg('已将 '+d.title+' 载入主视图。可在时间轴上切换帧。')
    }catch(error){report(error)}
  }
  const compact=s=>s.toLowerCase().replace(/\s+/g,'')
  function command(q,short){
    const text=compact(short).replace(/^(请帮我|帮我|请|给我)/,'')
    const name=names.find(n=>compact(n)===text.replace(/^(打开|启动|唤起)(我的|本地|本机)?/,''))
    const sim=engines.find(n=>text.includes(compact(n)))
    let action
    if(/^(打开|查看)?软件中心$/.test(text))action=()=>show('Apps')
    else if(/^(打开|查看)?(模拟与回放|运行模拟|模拟任务|模拟面板|模拟记录)$/.test(text))action=()=>show('Run')
    else if(/^(打开|查看)?(轨迹回放|模拟回放)$/.test(text))action=()=>showReplay()
    else if(name&&!desktopNames.includes(name)&&/^(打开|启动|唤起)/.test(text))action=()=>launch(name)
    else if(/^(播放|回放|查看)(最近|最新|上次|刚才|上一条)?(的)?(namd|gromacs|openmm|charmm)?(模拟|模拟结果|模拟轨迹)$/.test(text))
      action=()=>latest(sim,true)
    else if(sim&&/^(打开)?(namd|gromacs|openmm|charmm)模拟(面板)?$/.test(text))action=()=>setup(sim)
    else if(/(上传|自己的|我的|已选|当前|自定义).*(文件|输入|体系)/.test(text)&&/(运行|模拟|启动|跑)/.test(text))
      action=()=>{
        setSource(true);setup(sim||engine)
        if(!packet)notify('请选择同一套输入文件，网页会先核对体系和运行参数。')
      }
    else if(sim&&/^(启动|打开|使用|用|运行|开始|跑)?(namd|gromacs|openmm|charmm)(并|来)?(运行|进行|启动|开始|跑)?(一次|一个)?(氩原子|氩气|示例)?(动力学|分子动力学)?模拟(示例)?$/.test(text))
      action=async()=>{
        if(custom&&(packet||failed)&&!/(氩原子|氩气|示例)/.test(text)){
          setup(sim)
          if(inspected?.engine===sim&&$('mdForm').reportValidity())await start(sim,undefined,undefined,false,true)
          else notify('请检查输入文件后再运行。')
          return
        }
        presetOK=true;setSource(false)
        setup(sim);$('mdSteps').value='10000';$('mdTemp').value='100';configure(sim)
        await start(sim)
        msg('已提交 '+sim+' 氩原子示例 · 10,000 步 · 100 K，完成后可在「模拟与回放」中查看。')
      }
    if(!action)return false
    field.value='';msg(q,'me')
    Promise.resolve().then(action).catch(report)
    return true
  }
  async function showReplay(){
    show('Replay')
    if(!player.current()&&isServer){
      await refresh()
      const recent=jobs.find(j=>j.state==='succeeded')
      if(recent&&tab==='Replay'&&dialog.open&&!player.current())await replay(recent)
    }
  }
  async function restoreJob(id){
    const job=await rpc('status',{id})
    if(job.state==='succeeded')await replay(job)
  }
  for(const name of engines){
    const b=make('button',$('mdEngines'),name,()=>{notify();configure(name)})
    b.setAttribute('aria-pressed',String(name===engine))
  }
  $('mdForm').onsubmit=e=>{
    e.preventDefault()
    if(!$('mdStart').disabled)start(engine,+$('mdSteps').value,$('mdTemp').valueAsNumber,false,custom).catch(report)
  }
  $('mdCustom').onclick=()=>{
    notify();setSource(true)
    if(packet&&!validating&&inspected?.engine!==engine)inspectNative()
  }
  $('mdDemo').onclick=()=>{notify();presetOK=true;setSource(false)}
  $('mdPickFiles').onclick=()=>$('mdUserFiles').click()
  $('mdClearFiles').onclick=()=>{notify();clearNative()}
  $('mdUserFiles').onchange=e=>{
    const list=Array.from(e.target.files);e.target.value=''
    if(list.length)inspectNative(list)
  }
  for(const id of nativeFields)$(id).oninput=()=>{$('mdEstimate').textContent=estimate()}
  $('mdSteps').onchange=()=>configure(engine)
  $('mdLaunch').onclick=()=>launch(software.value).catch(report)
  $('mdSetup').onclick=()=>setup(software.value)
  $('mdOpen').onclick=()=>setup(software.value)
  $('mdAllJobs').onclick=()=>show('Run')
  $('mdClose').onclick=()=>dialog.close()
  $('mdAppsTab').onclick=()=>show('Apps')
  $('mdRunTab').onclick=()=>show('Run')
  $('mdReplayTab').onclick=()=>showReplay().catch(report)
  $('mdReturn').onclick=()=>{dialog.close();workspace(software.value)}
  $('mdRefresh').onclick=()=>check().then(displayApps)
  $('mdPickHistory').onclick=()=>show('Run')
  for(const id of ['mdChoose','mdFirstImport','mdAddPair','mdImport'])$(id).onclick=()=>$('mdInput').click()
  $('mdInput').onchange=e=>{
    const list=Array.from(e.target.files);e.target.value=''
    importFiles(list)
  }
  $('mdZip').onclick=()=>download(selected).catch(report)
  $('mdDcd').onclick=async()=>{
    const job=selected, current=player.current()
    try{
      const blob=job?await rpc('dcd',{id:job.id}):new Blob([files.toDCD(current)],{type:'application/octet-stream'})
      if(!(blob instanceof Blob))throw Error('未能下载 DCD。')
      saveFile(blob,(job?filename(job):'BioDesk')+'.dcd')
    }catch(error){report(error)}
  }
  $('mdPdb').onclick=()=>saveFile(new Blob([player.current().pdb],{type:'text/plain'}),(selected?filename(selected):'BioDesk')+'.pdb')
  $('mdPortable').onclick=()=>{
    const d=player.current()
    saveFile(new Blob([files.pack(d)],{type:'application/json'}),(selected?filename(selected):'BioDesk')+'.bdsim')
  }
  $('mdSaveInput').onclick=async()=>{
    if(!$('mdForm').reportValidity())return
    try{
      const data=await rpc('inputs',{engine,steps:+$('mdSteps').value,temperature:$('mdTemp').valueAsNumber})
      saveFile(new Blob([JSON.stringify(data)],{type:'application/json'}),filename(data)+'.bdrun')
    }catch(e){report(e)}
  }
  $('mdToMain').onclick=()=>toViewer('web')
  $('mdToVmd').onclick=()=>toViewer('vmd')
  $('mdToCx').onclick=()=>toViewer('chimerax')
  dialog.ondragover=e=>{if(e.dataTransfer.types.includes('Files')){e.preventDefault();e.stopPropagation();$('mdDrop').hidden=false}}
  dialog.ondragleave=e=>{if(!dialog.contains(e.relatedTarget))$('mdDrop').hidden=true}
  dialog.ondrop=e=>{e.preventDefault();e.stopPropagation();$('mdDrop').hidden=true;$('dropTarget').hidden=true;importFiles(e.dataTransfer.files)}
  dialog.onclose=()=>{player.pause();reveal=null;readSerial++;$('mdDrop').hidden=true}
  setSource(true);workspaceButtons(software.value)
  if(new URLSearchParams(location.search).get('panel')==='simulation'&&!location.hash&&!window.links?.resuming())show('Run')
  return {show,launch,workspace:workspaceButtons,importFiles,handles,command,fromViewer,start,latest,restoreJob}
})()
