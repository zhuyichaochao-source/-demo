window.bioBlast=(()=>{
 const display=$('blastReport'),runBtn=$('blastRun'),select=$('blastChain')
 let latest=null,running=false
 runBtn.disabled=true
 const pdbChains=()=>!formats[idx]||formats[idx]==='pdb'?[...chains.keys()].map(c=>c.trim()||'-').filter(c=>/^[A-Za-z0-9-]$/.test(c)):[]
 function refresh(){
   window.sampleDesk?.refresh?.()
   if(software.value!=='BLAST+')return
   const old=select.value
   select.replaceChildren()
   if(idx!==0)for(const chain of pdbChains())select.add(new Option('当前结构 · '+chain+' 链','current:'+chain))
   select.add(new Option('1CRN · A 链','1CRN:A'))
   if([...select.options].some(o=>o.value===old)&&select.dataset.index===String(idx))select.value=old
   select.dataset.index=String(idx)
   select.disabled=running
   runBtn.disabled=running||!inventory.tools?.BLASTP||!inventory.db
 }
 function show(data){
   const {summary:s,hits}=data
   $('taskPanel').hidden=true
   display.replaceChildren();display.hidden=false;display.scrollTop=0
   const top=make('div',display,'');top.className='row'
   make('strong',top,'BLASTP · '+s.query)
   const download=make('button',top,'导出 TSV',()=>{
     const url=URL.createObjectURL(new Blob([data.tsv],{type:'text/tab-separated-values'}))
     const a=document.createElement('a');a.href=url;a.download=s.query+'-pdbaa.tsv';a.click()
     setTimeout(()=>URL.revokeObjectURL(url),2000)
   })
   download.className='end';download.disabled=!hits.length||!data.tsv
   make('button',top,'关闭 ×',()=>display.hidden=true)
   make('p',display,'本机 pdbaa · '+s.length+' aa · '+(s.source==='CA'?'仅有坐标的 Cα，可能缺失残基':'SEQRES')+' · E ≤ '+s.evalueLimit+' · 最多 '+s.limit+' 组')
   const same=hits.filter(h=>h.exact)
   const caption=make('div',display,hits.length+' 组命中 · '+s.distinctGroups+' 组存在差异')
   caption.className='row'
   if(!hits.length){make('p',display,'当前条件下未找到匹配记录。');return}
   const label=make('label',caption,'');label.className='end'
   const check=make('input',label,'');check.type='checkbox';check.checked=true
   make('small',label,' 显示全长相同组');label.hidden=!same.length
   const detail=make('div',display,'');detail.className='pair'
   const table=make('table',display,''),head=table.createTHead().insertRow(),body=table.createTBody()
   for(const name of ['PDB 链','一致率','覆盖率','E 值','Bit score'])make('th',head,name)
   function chooseHit(hit,tr){
     for(const row of body.rows){
       row.classList.toggle('selected',row===tr)
       row.querySelector('button').setAttribute('aria-pressed',String(row===tr))
     }
     detail.replaceChildren()
     make('strong',detail,hit.id+' · '+hit.title)
     make('p',detail,'查询 '+hit.qrange.join('–')+'　目标 '+hit.srange.join('–')+'　比对长度 '+hit.length)
     const bars=Array.from(hit.queryAligned,(c,i)=>c===hit.subjectAligned[i]?'|':' ').join('')
     make('pre',detail,'Q  '+hit.queryAligned+'\n   '+bars+'\nS  '+hit.subjectAligned)
     if(hit.aliasCount>1){
       const ids=make('details',detail,'')
       make('summary',ids,'本组包含 '+hit.aliasCount+' 个链标识')
       make('p',ids,hit.aliases.join(' · ')+(hit.aliasCount>hit.aliases.length?' …':''))
     }
   }
   function draw(){
     body.replaceChildren()
     const map=new Map()
     for(const hit of hits){
       if(!check.checked&&hit.exact)continue
       const tr=body.insertRow()
       map.set(hit,tr)
       make('button',tr.insertCell(),hit.id+(hit.exact?' ＝':''))
       for(const value of [hit.identity+'%',hit.coverage+'%',hit.evalue,hit.bits])tr.insertCell().textContent=value
       tr.onclick=()=>chooseHit(hit,tr)
     }
     const first=hits.find(h=>!h.exact)||[...map.keys()][0]
     if(first)chooseHit(first,map.get(first))
     else detail.textContent='所有命中组均为全长相同。'
   }
   check.onchange=draw;draw()
 }
 async function search(target,chain,present=true){
   if(running)throw Error('正在比对，请稍候。')
   if(target==='current'&&!pdbChains().includes(chain))throw Error('未找到该 PDB 链。')
   running=true;runBtn.textContent='正在比对…';refresh()
   try{
     const data=await (await post('tool',{tool:'BLASTP',target,chain,pdb:target==='current'?samples[idx]:undefined})).json()
     if(data.error)throw Error(data.error)
     remember(data)
     if(present)show(data)
     return data
   }finally{running=false;runBtn.textContent='运行 BLASTP';refresh()}
 }
 runBtn.onclick=async()=>{try{msg((await search(...select.value.split(':'))).text)}catch(e){msg(e.message)}}
 $('blastLast').onclick=()=>{if(latest)show(latest)}
 function remember(data){latest=data;window.analysisDesk?.publishProject?.();window.recommendations?.record('result');$('blastLast').hidden=false}
 return {search,pdbChains,refresh,show,remember,get running(){return running},latest:()=>latest}
})()
