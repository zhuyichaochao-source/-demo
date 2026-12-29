// BioDesk numeric attachment reader. Raw rows stay in this tab.
window.bioTables = (() => {
  const fail = message => { throw Error(message) }
  const split = line => line.includes(',') ? line.split(',').map(x=>x.trim()) : line.trim().split(/\s+/)
  const norm = s => s.trim().toLowerCase()
  const decimal = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i
  const explicitUnit = s => s.match(/[([]([^()[\]]+)[)\]]\s*$/)?.[1]?.trim() ||
    s.match(/_(ps|fs|ns|K)$/i)?.[1] || ''
  const baseName = s => norm(s).replace(/(?:\s*[([][^()[\]]+[)\]]|_(?:ps|fs|ns|k))$/,'')
  function unitFor(name,backend){
    if(backend==='namd' && /^(TEMP|TEMPAVG)$/i.test(name))return 'K'
    const unit=explicitUnit(name)
    if(/^k$/i.test(unit))return 'K'
    if(/^(ps|fs|ns)$/i.test(unit))return unit.toLowerCase()
    return unit
  }

  function namesOf(header){
    const names=header.map(norm)
    if(names.some(x=>!x)||new Set(names).size!==names.length)fail('表头含空白或重名列，请确认列名唯一。')
    return names
  }

  function parseTable(name,txt,backend){
    const rows=[],lineNumbers=[],legends=new Map()
    let header=[],order=null,sections=0,warning='',comment=[],xLabel='',yLabel=''
    const lines=txt.split(/\r?\n/).map(x=>x.trim())
    while(lines.length&&!lines.at(-1))lines.pop()
    function setHeader(cols){
      const names=namesOf(cols)
      if(backend==='namd'&&!/^(ts|step)$/.test(names[0]))fail('NAMD 日志首列必须是步号 TS 或 STEP。')
      if(!header.length)header=cols
      // A restarted log can reorder fields. Never bind a value by its former offset.
      const pos=new Map(names.map((n,i)=>[n,i]))
      order=header.map(n=>pos.get(norm(n)))
      if(header.length!==cols.length||order.includes(undefined)||order[0]!==0)
        fail('日志中途更改了列定义，无法对齐各段。')
      sections++
    }

    for(const [index,line] of lines.entries()){
      if(!line)continue
      let values
      if(backend==='namd'){
        if(line.startsWith('ETITLE:'))setHeader(split(line.slice(7).trim()))
        if(!line.startsWith('ENERGY:'))continue
        values=split(line.slice(7).trim())
      }else if(backend==='charmm'){
        if(/^DYNA\s+\w+>/.test(line)&&/step/i.test(line))setHeader(split(line.split('>')[1].trim()))
        if(!/^DYNA>/.test(line))continue
        values=split(line.slice(5).trim())
      }else if(backend==='gromacs'){
        const legend=line.match(/^@\s+s(\d+)\s+legend\s+"([^"]+)"/i)
        if(legend)legends.set(+legend[1],legend[2].trim())
        if(/^@\s+xaxis\s+label/i.test(line))xLabel=(line.split('"')[1]||'').trim()
        if(/^@\s+yaxis\s+label/i.test(line))yLabel=(line.split('"')[1]||'').trim()
        // Earlier exports often use only "# time_ps step frame temp_K density".
        // Restrict comment headers to known index names, never arbitrary prose.
        if(!rows.length&&/^#\s*(?:time(?:_(?:ps|ns|fs)|\((?:ps|ns|fs)\))?|step|ts|(?:saved_)?frame)(?:\s|,)/i.test(line))
          comment=split(line.slice(1).trim())
        if(line.startsWith('&')&&rows.length)fail('请导入单个数据集的 XVG 文件。')
        if(/^[#@&]/.test(line))continue
        values=split(line)
      }else{
        if(!header.length&&line.includes(',')&&/^[#"\p{L}]/u.test(line)){
          setHeader(split(line.replace(/^#\s*/,'').replace(/"/g,'')))
          continue
        }
        if(line.startsWith('#'))continue
        values=split(line)
      }
      if(backend!=='gromacs'&&!order)fail(name+' 数据行缺少列名。')
      if(values.some(v=>!decimal.test(v)||!Number.isFinite(+v)))fail(name+' 存在空白或无效数值。')
      if(backend==='namd'&&sections>1&&index===lines.length-1&&values.length<header.length){
        warning='分段日志的最后一行不完整，已排除，仅统计完整记录。'
        break
      }
      const width=order?header.length:rows[0]?.length
      if(width!==undefined&&values.length!==width)fail(name+' 列数不一致。')
      rows.push(order?order.map(i=>+values[i]):values.map(Number))
      lineNumbers.push(index+1)
    }
    if(!rows.length||rows[0].length<2)fail(name+' 没有可读取的数值行。')
    if(backend==='gromacs'){
      if(comment.length!==rows[0].length)comment=[]
      if(xLabel&&comment.length&&explicitUnit(xLabel)&&explicitUnit(comment[0])&&
         unitFor(xLabel)!==unitFor(comment[0]))fail('XVG 横坐标的时间单位互相冲突。')
      xLabel=xLabel||comment[0]||'X'
      header=rows[0].map((_,i)=>i ? legends.get(i-1)||comment[i]||
        (i===1&&yLabel.split('(')[0].trim())||'列'+(i+1) : xLabel)
      namesOf(header)
    }
    const units=header.map(col=>unitFor(col,backend))
    if(backend==='gromacs'&&header.length===2&&!units[1])units[1]=unitFor(yLabel,backend)
    return {header,rows,lineNumbers,unit:units[1],units,xLabel,warning}
  }

  function column(f,name){
    if(typeof name!=='string'||!name.trim())fail('请指定列名。')
    const key=norm(name),index=f.header.findIndex(col=>norm(col)===key)
    if(index>=0)return index
    // Resolve a unit-free name, or a spelling such as time_ps for Time (ps).
    const unit=unitFor(name,f.backend)
    const matches=f.header.map((_,i)=>i).filter(i=>baseName(f.header[i])===baseName(name)&&
      (!unit||unit===f.units[i]))
    if(matches.length===1)return matches[0]
    fail((matches.length?'列名不唯一，':'未找到 '+name+' 列，')+'可用列为 '+f.header.join('、'))
  }

  function unique(rows,i,key,converted=false){
    if(!Number.isFinite(key))fail('请提供有限的数值。')
    // A few ULPs cover ps/step multiplication; never let large adjacent
    // integer step/frame identifiers collide via a relative tolerance.
    const matches=rows.filter(r=>r[i]===key||(converted&&!Number.isInteger(key)&&
      Math.abs(r[i]-key)<=4*Number.EPSILON*Math.abs(key)))
    if(matches.length!==1)fail('数值 '+key+' 的记录不唯一或不存在，未插值。')
    return matches[0]
  }

  function stats(rows,i){
    const first=rows[0],last=rows.at(-1)
    let low=first,high=first,sum=0,correction=0
    for(const row of rows){
      if(row[i]<low[i])low=row
      if(row[i]>high[i])high=row
      const term=row[i]-correction,total=sum+term
      correction=(total-sum)-term
      sum=total
    }
    const result={count:rows.length,first:first[i],last:last[i],delta:last[i]-first[i],
      min:low[i],min_x:low[0],max:high[i],max_x:high[0],mean:sum/rows.length,
      first_x:first[0],last_x:last[0],elapsed:last[0]-first[0]}
    if(!Object.values(result).every(Number.isFinite))fail('数值超出统计范围。')
    return result
  }

  const peak=(rows,i)=>rows.reduce((a,b)=>b[i]>a[i]?b:a)
  function requirePs(f){
    if(f.units[0]!=='ps')fail('请确认 XVG 的横坐标已声明时间单位 ps，不自动猜测单位。')
  }

  // V18 returns a number for each of these calls. The two-argument
  // peak_step(file, column) still returns the full web receipt below.
  const scalars={
    last_complete_step:['namd',1],frame_at_time:['gromacs',2],interval_mean_kelvin:['gromacs',3],
    last_step:['namd',1],peak_step:['namd',1],min_total_step:['namd',1],
    last_temp_kelvin:['namd',1],delta_total_kcal_mol:['namd',1],
    value_at_step:['namd',3],total_at_step:['namd',2],
    average_kelvin:['gromacs',1],peak_kelvin:['gromacs',1],elapsed_ps:['gromacs',1],
    peak_frame:['gromacs',1],frame_at_step:['gromacs',2],step_at_frame:['gromacs',2],
    temp_at_frame:['gromacs',2],density_at_frame:['gromacs',2]
  }

  function scalar(f,tool,args,ok){
    const [backend,count]=scalars[tool], [file,key,field]=args
    if(f.backend!==backend)fail('文件类型与操作不匹配。')
    if(args.length!==count)fail('参数数量不匹配。')
    if(count>1&&!['frame_at_time','interval_mean_kelvin'].includes(tool)&&!Number.isSafeInteger(key))fail('请提供整数步号或保存帧号。')
    const {rows,header,units}=f
    const report=(label,value,unit='')=>{
      if(!Number.isFinite(value))fail('数值超出统计范围。')
      // Python round(x, 3) uses ties to even. Exact binary halfway cases
      // are odd multiples of 1/16. At (4k+1)/16 the nearer even is below.
      const result=Math.abs(value*16)%4===1?Math.trunc(value*1000)/1000:+value.toFixed(3)
      return ok(result,file+' · '+label+' '+result+(unit?' '+unit:''))
    }
    const temp=()=>{
      const i=column(f,header.some(h=>baseName(h)==='temp')?'temp':'temperature')
      if(units[i]!=='K')fail('请确认温度列已声明单位 K。')
      return i
    }
    const frame=()=>column(f,header.some(h=>baseName(h)==='frame')?'frame':'saved_frame')
    const step=()=>column(f,'step')
    switch(tool){
      case 'frame_at_time':
        requirePs(f)
        return report(key+' ps 对应保存帧',unique(rows,0,key,true)[frame()])
      case 'interval_mean_kelvin':{
        requirePs(f)
        if(!Number.isFinite(key)||!Number.isFinite(field)||key>field)fail('请指定递增的时间区间。')
        const subset=rows.filter(row=>row[0]>=key&&row[0]<=field)
        if(!subset.length)fail('区间内没有采样点，未插值。')
        return report('区间平均温度',stats(subset,temp()).mean,'K')
      }
      case 'last_complete_step':
      case 'last_step':return report('末步',rows.at(-1)[0])
      case 'peak_step':return report('TEMP 最大值对应步号',peak(rows,temp())[0])
      case 'min_total_step':return report('TOTAL 最小值对应步号',stats(rows,column(f,'TOTAL')).min_x)
      case 'last_temp_kelvin':return report('末条 TEMP',rows.at(-1)[temp()],'K')
      case 'delta_total_kcal_mol':{
        const i=column(f,'TOTAL')
        if(units[i]&&norm(units[i])!=='kcal/mol')fail('TOTAL 的单位与 kcal/mol 不匹配。')
        return report('TOTAL 末减首',stats(rows,i).delta,'kcal/mol')
      }
      case 'value_at_step':
      case 'total_at_step':{
        const i=column(f,tool==='value_at_step'?field:'TOTAL')
        return report('第 '+key+' 步，'+header[i],unique(rows,0,key)[i],units[i])
      }
      case 'average_kelvin':return report('平均温度',stats(rows,temp()).mean,'K')
      case 'peak_kelvin':{
        const i=temp()
        return report('最高温度',peak(rows,i)[i],'K')
      }
      case 'elapsed_ps':
        requirePs(f)
        return report('首末时间差',rows.at(-1)[0]-rows[0][0],'ps')
      case 'peak_frame':return report('最高温度对应保存帧',peak(rows,temp())[frame()])
      case 'frame_at_step':return report('第 '+key+' 步，保存帧',unique(rows,step(),key)[frame()])
      case 'step_at_frame':
      case 'temp_at_frame':
      case 'density_at_frame':{
        const i=tool==='step_at_frame'?step():tool==='temp_at_frame'?temp():column(f,'density')
        return report('保存帧 '+key+'，'+header[i],unique(rows,frame(),key)[i],units[i])
      }
    }
  }

  function read(f,tool,args){
    if(!f.rows)fail('文件类型与操作不匹配。')
    const {rows,header,units,backend,warning}=f
    const [file,key,field,target]=args
    const ok=(result,text)=>{
      if(warning){
        if(typeof result==='object')result.warning=warning
        text+='。'+warning
      }
      return {ok:true,result,text}
    }
    if(Object.hasOwn(scalars,tool)&&!(tool==='peak_step'&&args.length===2))return scalar(f,tool,args,ok)
    if(tool==='table')return ok({file,columns:header,rows:rows.length,first:rows[0][0],last:rows.at(-1)[0]},
      file+' · '+rows.length+' 行 · '+header.join(' / '))
    const i=column(f,tool==='at_time'?field:tool==='lookup'?target:key)
    const info={file,axis:header[0],column:header[i],unit:units[i]}
    const print=n=>Number.isInteger(n)?String(n):String(+n.toPrecision(12))
    const show=n=>print(n)+(info.unit?' '+info.unit:'')
    if(tool==='column_stats'||tool==='range_stats'){
      let subset=rows
      if(tool==='range_stats'){
        if(!Number.isFinite(field)||!Number.isFinite(target)||field>target)fail('请按从小到大的顺序给出横坐标范围。')
        subset=rows.filter(r=>r[0]>=field&&r[0]<=target)
        if(!subset.length)fail('区间内没有采样点，未插值。')
      }
      const s=stats(subset,i)
      return ok({...info,axis_unit:units[0],...s},
        file+' · '+info.column+' · '+s.count+' 行，首值 '+show(s.first)+'，末值 '+show(s.last)+
        '，最小 '+show(s.min)+'（'+info.axis+' '+s.min_x+'），最大 '+show(s.max)+'（'+info.axis+' '+s.max_x+
        '），均值 '+show(s.mean)+'，末减首 '+show(s.delta)+'，首末横坐标之差 '+print(s.elapsed)+(units[0]?' '+units[0]:''))
    }
    let row
    if(tool==='lookup'){
      const j=column(f,key)
      row=unique(rows,j,field)
      info.match_column=header[j]
      info.match_value=row[j]
    }else if(tool==='peak_step'){
      if(!i)fail('请指定首列之外的峰值列。')
      row=peak(rows,i)
    }else if(tool==='at_time'){
      if(backend==='gromacs')requirePs(f)
      row=unique(rows,0,key,backend==='gromacs')
    }else fail('不支持这项表格操作。')
    const x=backend==='namd'?'第 '+row[0]+' 步':backend==='gromacs'&&units[0]==='ps'?row[0]+' ps':info.axis+' '+row[0]
    const match=tool==='lookup'&&info.match_column!==info.axis?'，'+info.match_column+' '+info.match_value:''
    return ok({...info,x:row[0],value:row[i]},file+' · '+x+match+'，'+info.column+' '+show(row[i]))
  }
  return {parseTable,read}
})()
