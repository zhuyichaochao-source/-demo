// Exercise the actual viewer geometry and bundled structure, with only drawing stubbed.
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function viewer() {
  const noop = () => {}
  const page = vm.createContext({
    window: {}, idx: 0, frameSlot: -1, frames: [], formats: ['pdb'], timer: 0,
    v: {getView: () => [], setView: noop, removeAllShapes: noop, removeAllLabels: noop},
    model: {options: [{text: '1CRN'}]}, clearTips: noop, paint: noop
  })
  function load(name) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '..', name), 'utf8'), page, {filename: name})
  }
  load('models.js')
  load('geometry.js')
  const math = page.window.bioMath
  const pdb = math.parse('1CRN.pdb', vm.runInContext('samples[0]', page))
  page.atoms = Array.from(pdb.atoms, (a, i) => {
    const [x, y, z] = pdb.frames[0][i]
    return {...a, x, y, z}
  })
  const pivot = math.index(pdb, 238)
  page.chosen = new Set([pivot])
  load('geometry_view.js')
  const api = page.window.bioGeometry
  const run = (tool, args) => api.perform(new Map(), 'pymol', {tool, args})
  const xyz = () => page.atoms.map(({x, y, z}) => [x, y, z])
  return {page, api, run, pivot, xyz}
}

test('1CRN: rotate the whole preview around the X axis through selected atom #238, then undo', () => {
  const {api, run, pivot, xyz} = viewer()
  const original = xyz()
  assert.equal(original.length, 327)
  assert.deepEqual(Array.from(api.context().selected_serials), [238])
  const result = run('rotate', ['all', 'x', 90, '#238', 'current'])
  assert.equal(result.ok, true)
  assert.equal(result.result.atoms, 327)
  assert.equal(result.result.frames, 1)
  assert.equal(result.result.scope, 'all')
  const rotated = xyz()
  const [, cy, cz] = original[pivot]
  assert.deepEqual(rotated[pivot], original[pivot])
  let changed = 0
  for (let i = 0; i < original.length; i++) {
    const [x, y, z] = original[i]
    const [rx, ry, rz] = rotated[i]
    assert.ok(Math.abs(rx - x) < 1e-10)
    assert.ok(Math.abs(ry - (cy - (z - cz))) < 1e-10)
    assert.ok(Math.abs(rz - (cz + (y - cy))) < 1e-10)
    if (Math.hypot(ry - y, rz - z) > 1e-10) changed++
  }
  assert.equal(changed, 326)
  assert.equal(run('undo_transform', []).ok, true)
  assert.deepEqual(xyz(), original)
  assert.equal(api.dirty, false)
})

test('1CRN: invalid pivots leave coordinates unchanged and an open desktop does not block a valid edit', () => {
  const {page, api, run, xyz} = viewer()
  const original = xyz()
  assert.throws(() => run('rotate', ['all', 'x', 90, '#999', 'current']), e => e.message.includes('没有原子'))
  assert.equal(api.dirty, false)
  assert.deepEqual(xyz(), original)
  page.window.analysisDesk = {hasVMD: () => true}
  page.window.bioDesktop = {context: () => ({atoms: 327})}
  assert.equal(run('rotate', ['all', 'x', 90, '#238', 'current']).ok, true)
  assert.notDeepEqual(xyz(), original)
  assert.equal(run('undo_transform', []).ok, true)
  assert.deepEqual(xyz(), original)
})

test('1CRN: ordered serials, oblique axes and decimal pivots are validated independently', () => {
  const {api, run, xyz} = viewer()
  const original = xyz()
  for (const args of [
    ['#2,,#10', 'x', 45, 'origin', 'current'],
    ['#2,#02', 'x', 45, 'origin', 'current'],
    ['#2,1e1', 'x', 45, 'origin', 'current'],
    ['all', '0,0,0', 45, 'origin', 'current'],
    ['all', '0x10,1,0', 45, 'origin', 'current'],
    ['all', 'x', 45, '#2,#10', 'current'],
    ['all', 'x', 45, '#2.0', 'current'],
    ['all', 'x', 45, '1,,3', 'current'],
    ['all', 'x', 45, '1,2,1e500', 'current']
  ]) assert.throws(() => run('rotate', args))
  assert.equal(api.dirty, false)
  assert.deepEqual(xyz(), original)
  const result = run('rotate', ['#10， 2', '1，1，0', 180, '.5, -1, +2e-3', 'current'])
  assert.equal(result.result.atoms, 2)
  const moved = xyz()
  original.forEach(([x, y, z], i) => {
    if (i === 1 || i === 9) {
      // A half-turn about (1,1,0) swaps x and y offsets and negates z.
      const [rx, ry, rz] = moved[i]
      assert.ok(Math.abs(rx - (y + 1.5)) < 1e-10)
      assert.ok(Math.abs(ry - (x - 1.5)) < 1e-10)
      assert.ok(Math.abs(rz - (0.004 - z)) < 1e-10)
    } else assert.deepEqual(moved[i], original[i])
  })
})
