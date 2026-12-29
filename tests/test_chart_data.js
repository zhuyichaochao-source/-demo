const test = require('node:test')
const assert = require('node:assert/strict')

test('nearest sample preserves true time and input-order tie breaking', async () => {
  const {nearest} = await import('../src/chart_data.mjs')
  const points = [[0,3],[2,2],[2,2],[10,1]]
  assert.deepEqual([-3,0,1,2,3,6,9,11].map(x=>nearest(points,true,x)),[0,0,0,1,1,1,3,3])
  assert.equal(nearest([...points].reverse(),false,2),1)
  assert.equal(nearest([[8,1]],true,888),0)
})

test('envelope keeps peaks, troughs, missing runs, endpoints and exact source rows', async () => {
  const {envelope} = await import('../src/chart_data.mjs')
  const points = Array.from({length:20000},(_,i)=>[i,11])
  points[24][1]=80
  points[26][1]=-80
  points[800][1]=null
  points[801][1]=null
  const trace = envelope(points,200)
  assert.ok(trace.length < 220)
  for(const i of [0,24,26,799,800,802,19999])assert.ok(trace.includes(points[i]))
  assert.ok(trace.every((p,i)=>!i||trace[i-1][0] < p[0]))
  assert.equal(points.length,20000)
})
