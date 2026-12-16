// Offline tests for the same browser-only table parser used by the workflow.
const test=require('node:test')
const assert=require('node:assert/strict')
const path=require('node:path')
const fs=require('node:fs')
const vm=require('node:vm')

const window={}
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../table_actions.js'),'utf8'),{window})
const {parseTable,read}=window.bioTables

function load(backend,text){
  const name='test'
  const file={backend,name,...parseTable(name,text,backend)}
  return (tool,...args)=>{
    const receipt=read(file,tool,[name,...args])
    assert.equal(receipt.ok,true)
    assert.ok(receipt.text.includes(name))
    return JSON.parse(JSON.stringify(receipt.result))
  }
}

test('NAMD interleaved column order and incomplete segmented tail use complete records',()=>{
  const call=load('namd',`ETITLE: TS TOTAL TEMP TEMPAVG
ENERGY: 10 1.8 320.5 320.5
ENERGY: 20 1.0 310.5 315.5
ETITLE: TS TEMPAVG TEMP TOTAL
ENERGY: 30 290.5 290.5 -5.3
ENERGY: 40 1.`)
  assert.equal(call('table').rows,3)
  assert.equal(call('table').last,30)
  assert.match(call('table').warning,/最后一行不完整/)
  assert.equal(call('at_time',30,'total').value,-5.3)
  assert.equal(call('at_time',20,'TEMPAVG').unit,'K')
  assert.equal(call('at_time',20,'temp').value,310.5)
  assert.equal(call('peak_step','TEMP').x,10)
  assert.equal(call('column_stats','TOTAL').min_x,30)
  assert.throws(()=>call('lookup','TS',40,'TOTAL'),/未插值/)
})

test('missing NAMD headers, changing definitions, interior gaps and corrupt files fail',()=>{
  for(const input of [
    'ENERGY: 1 2',
    'ETITLE: TS TEMP\nENERGY: 1 2\nETITLE: TS TOTAL\nENERGY: 2 1',
    'ETITLE: TS TEMP TEMP\nENERGY: 1 2 3',
    'ETITLE: TS TEMP\nENERGY: 1 2\nENERGY: 3',
    'ETITLE: TS TEMP\nENERGY: 1 2\nETITLE: TS TEMP\nENERGY: 3\nENERGY: 4 5',
    'ETITLE: TS TEMP\nENERGY: 1 NaN',
    'ETITLE: TS TEMP\nENERGY: 1 1e400'
  ])assert.throws(()=>load('namd',input))
  assert.throws(()=>load('gromacs','# time_ps step frame temp_K density\n1 2 3 4 5\n2 4'),/列数/)
})

test('V18 staged table can be read by frame or step without supplying the time',()=>{
  const call=load('gromacs',`# time_ps step frame temp_K density
@ xaxis label "Time (ps)"
0.5 250 2 284.439 1013.15
0.6 300 3 293.848 939.813
0.7 350 7 285 955`)
  assert.deepEqual(call('table').columns,['Time (ps)','step','frame','temp_K','density'])
  assert.equal(call('lookup','frame',3,'step').value,300)
  assert.equal(call('lookup','step',250,'frame').value,2)
  assert.equal(call('lookup','frame',2,'time_ps').value,0.5)
  assert.equal(call('lookup','step',250,'Time (ps)').unit,'ps')
  assert.equal(call('lookup','frame',7,'temp').unit,'K')
  assert.equal(call('lookup','frame',7,'density').unit,'')
  assert.equal(call('peak_step','temp_K').x,0.6)
  assert.equal(call('at_time',0.2*3,'frame').value,3)
  assert.throws(()=>call('lookup','time_ps',0.2*3,'frame'),/未插值/)
  assert.throws(()=>call('lookup','step',275,'frame'),/未插值/)
  assert.throws(()=>call('lookup','volume',3,'frame'),/未找到/)
})

test('legacy XVG comments, declared time units and file order are preserved',()=>{
  const frames=load('gromacs','# time_ps saved_frame\n0.02 1\n0.04 3\n0.06 2')
  assert.equal(frames('at_time',0.04,'saved_frame').value,3)
  assert.equal(frames('lookup','saved_frame',2,'time_ps').value,0.06)
  const temp=load('gromacs','# saved_frame temperature_K\n3 300\n1 350\n2 331')
  assert.equal(temp('lookup','saved_frame',1,'temperature_K').value,350)
  assert.equal(temp('lookup','saved_frame',1,'temperature_K').unit,'K')
  assert.throws(()=>temp('at_time',1,'temperature_K'),/时间单位 ps/)
  const density=load('gromacs','# time(ps) density(kg/m3)\n0 993\n1 1025')
  assert.equal(density('at_time',1,'Density').unit,'kg/m3')
  assert.equal(density('at_time',1,'Density').value,1025)
  assert.throws(()=>load('gromacs','# time_ps A\n@ xaxis label "Time (ns)"\n1 1'),/冲突/)
  assert.throws(()=>load('gromacs','@ xaxis label "Time (ns)"\n1 2')('at_time',1,'列2'),/时间单位 ps/)
})

test('first, last, extrema, mean and elapsed use only actual inclusive samples',()=>{
  const call=load('gromacs',`# values from the teaching trajectory
@ xaxis label "time (ps)"
@ yaxis label "temperature (K)"
0 298
0.5 300
1 312
1.5 300
2 318`)
  assert.deepEqual(call('range_stats','temperature',0.5,1.5),{
    file:'test',axis:'time (ps)',column:'temperature',unit:'K',axis_unit:'ps',
    count:3,first:300,last:300,delta:0,min:300,min_x:0.5,max:312,max_x:1,
    mean:304,first_x:0.5,last_x:1.5,elapsed:1
  })
  assert.equal(call('column_stats','temperature').delta,20)
  assert.equal(call('range_stats','temperature',0.1,0.8).mean,300)
  assert.equal(call('range_stats','temperature',2,2).elapsed,0)
  assert.throws(()=>call('range_stats','temperature',2,1),/从小到大/)
  assert.throws(()=>call('range_stats','temperature',2.1,3),/未插值/)
})

test('refuse ambiguous matches and keep adjacent large integer step numbers distinct',()=>{
  const call=load('namd','ETITLE: TS TEMP\nENERGY: 1000000000 305\nENERGY: 1000000001 305')
  assert.equal(call('at_time',1000000000,'TEMP').value,305)
  assert.throws(()=>call('lookup','TEMP',305,'TS'),/不唯一/)
  assert.equal(call('peak_step','TEMP').x,1000000000)
  assert.throws(()=>call('lookup','TEMP',NaN,'TS'),/有限/)
  assert.throws(()=>call('unknown','TEMP'),/不支持/)
  assert.throws(()=>read({kind:'xml'},'table',['test']),/不匹配/)
})

test('CSV and CHARMM retain the table protocol',()=>{
  const csv=load('openmm','\ufeff#"Step","Energy (kJ/mol)","Time (ps)"\n0,-17,0\n10,-15,1')
  assert.equal(csv('at_time',10,'Energy (kJ/mol)').unit,'kJ/mol')
  assert.equal(csv('lookup','Time',1,'Step').value,10)
  assert.equal(csv('column_stats','Energy').delta,2)
  assert.throws(()=>load('openmm','Step,Energy\n0,'),/无效/)
  assert.throws(()=>load('openmm','Step,E,E\n0,1,2'),/重名/)
  const log=load('charmm','DYNA DYN> Step Time Energy\nDYNA> 0 1.00 -1.0e+1\nDYNA> 1 1.50 -5')
  assert.equal(log('column_stats','Energy').mean,-7.5)
  assert.equal(log('lookup','time',1.5,'Energy').value,-5)
})

test('NAMD scalar calls respect field names, peak_step arity and incomplete log warnings',()=>{
  const name='run.log',backend='namd'
  const txt='ETITLE: STEP TEMPAVG TEMP TOTAL\nENERGY: 20 305 310 -10\n'+
    'ETITLE: STEP TOTAL TEMP TEMPAVG\nENERGY: 40 -13.0625 309 311\nENERGY: 60 -14'
  const file={name,backend,...parseTable(name,txt,backend)}
  const call=(tool,...args)=>read(file,tool,[name,...args])
  for(const [tool,args,expected] of [
    ['last_step',[],40],['peak_step',[],20],['min_total_step',[],40],
    ['last_temp_kelvin',[],309],['delta_total_kcal_mol',[],-3.062],
    ['value_at_step',[40,'TEMPAVG'],311],['total_at_step',[40],-13.062]
  ]){
    const {ok,result,text}=call(tool,...args)
    assert.equal(ok,true)
    assert.equal(result,expected,tool)
    assert.ok(text.includes(name)&&text.includes(String(result)),tool)
    assert.match(text,/最后一行不完整/)
  }
  assert.match(call('delta_total_kcal_mol').text,/TOTAL.*kcal\/mol/)
  assert.equal(call('peak_step','TEMPAVG').result.x,40)
  assert.equal(call('peak_step','TEMPAVG').result.value,311)
  assert.equal(call('at_time',40,'TOTAL').result.value,-13.0625)
  assert.throws(()=>call('value_at_step',40),/参数数量/)
  assert.throws(()=>call('total_at_step',60),/未插值/)
  assert.throws(()=>call('average_kelvin'),/不匹配/)
})

test('XVG scalar calls map actual frame IDs, use declared units and round only the final result',()=>{
  const call=load('gromacs','# time_ps step frame temp_K density\n0.2 10 7 311.125 992\n0.5 25 2 311 1010')
  assert.equal(call('frame_at_step',10),7)
  assert.equal(call('step_at_frame',2),25)
  assert.equal(call('temp_at_frame',2),311)
  assert.equal(call('density_at_frame',7),992)
  assert.equal(call('peak_frame'),7)
  assert.equal(call('peak_kelvin'),311.125)
  assert.equal(call('average_kelvin'),311.062)
  assert.equal(call('elapsed_ps'),0.3)
  assert.throws(()=>call('peak_step'),/不匹配/)
  assert.equal(call('peak_step','temp_K').x,0.2)
  assert.throws(()=>call('frame_at_step',10.5),/整数/)
  assert.throws(()=>call('step_at_frame',1),/未插值/)
  const other=load('gromacs','# time_ns step saved_frame temperature_K\n1 100 1 299\n2 200 1 301')
  assert.throws(()=>other('elapsed_ps'),/时间单位 ps/)
  assert.throws(()=>other('step_at_frame',1),/不唯一/)
  assert.equal(other('average_kelvin'),300)
  assert.throws(()=>load('gromacs','# time_ps temp\n0 100\n1 102')('peak_kelvin'),/单位 K/)
  assert.throws(()=>load('namd','ETITLE: TS TOTAL(kJ/mol)\nENERGY: 0 1')('delta_total_kcal_mol'),/单位/)
})

// Optional integration check for the local training workspace. The standalone
// app ships no raw training files and needs no network or Python installation.
const cases=process.env.BIODESK_V18_CASES
test('V18 attachment replay against archived scalar answers',{
  skip:!cases?'V18 training fixtures not installed':false
},async t=>{
  const input=fs.createReadStream(cases).pipe(require('node:zlib').createGunzip())
  const lines=require('node:readline').createInterface({input})
  const operations=new Set()
  let checked=0,missing=0,malformed=0
  for await(const line of lines){
    const record=JSON.parse(line)
    for(const {backend,operation,arguments:args,receipt} of record.measurements){
      if(!['namd','gromacs'].includes(backend))continue
      operations.add(operation)
      const [name]=args
      const run=()=>{
        const file={name,backend,...parseTable(name,record.attachments[name],backend)}
        return read(file,operation,args)
      }
      const label=record.id+' '+operation
      if(receipt.ok){
        const {text,...actual}=run()
        assert.deepEqual(actual,receipt,label)
        assert.ok(text.includes(name)&&text.includes(String(receipt.result)),label)
        checked++
      }else{
        assert.throws(run,error=>{
          const code=/列数不一致/.test(error.message)?'invalid_format':
            /未插值/.test(error.message)?'missing_record':null
          if(!code)return false
          assert.deepEqual({ok:false,error:code,file:name},receipt,label)
          if(code==='invalid_format')malformed++
          else missing++
          return true
        },label)
      }
    }
  }
  t.diagnostic(operations.size+' operations, '+checked+' matched, '+missing+' missing keys, '+malformed+' malformed tables')
  assert.equal(operations.size,15)
  assert.deepEqual({checked,missing,malformed},{checked:6515,missing:125,malformed:329})
})

test('time, interval and complete-step compatibility signatures fail on missing evidence',()=>{
  const frames=load('gromacs','# time_ps saved_frame temperature_K\n0.1 3 310\n0.2 5 302\n0.3 2 305')
  assert.equal(frames('frame_at_time',0.2),5)
  assert.equal(frames('interval_mean_kelvin',0.1,0.2),306)
  assert.throws(()=>frames('frame_at_time',0.15),/未插值/)
  assert.throws(()=>frames('interval_mean_kelvin',0.12,0.15),/未插值/)
  assert.throws(()=>load('gromacs','# time_ns frame\n1 2')('frame_at_time',1),/单位 ps/)
  const complete=load('namd','ETITLE: TS TEMP\nENERGY: 0 310\nETITLE: TS TEMP\nENERGY: 10 311\nENERGY: 20')
  assert.equal(complete('last_complete_step'),10)
})
