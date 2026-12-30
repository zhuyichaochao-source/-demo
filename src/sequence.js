// Saguaro provides the zoomable sequence overview. The residue buttons remain
// reachable by keyboard and retain their right-click menu and insertion codes.
// J. Segura et al., Bioinformatics (2020), doi:10.1093/bioinformatics/btaa1012.
import {Create as RcsbFv} from '@rcsb/rcsb-saguaro/build/rcsb-saguaro.js'

const types = {
  h:['螺旋', '#258675'], s:['折叠', '#cb803b'], c:['线圈', '#9aafba'],
  other:['其他', '#9ea2b6']
}

export function mountSequence() {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountSequence, {once:true})
    return
  }
  const seq = document.getElementById('sequence')
  if (!seq) return
  const strip = document.createElement('div')
  strip.id = 'bd-sequence'
  strip.dataset.engine = 'RCSB Saguaro'
  strip.title = '点击选择整段，右键拖动选择范围，Shift 多选，滚轮缩放'
  const guide = document.createElement('button')
  guide.type = 'button'
  guide.title = '切换残基列表和可缩放序列'
  guide.setAttribute('aria-label',guide.title)
  guide.setAttribute('aria-pressed','false')
  let expanded = false
  guide.onclick = () => {
    expanded = !expanded
    guide.setAttribute('aria-pressed',String(expanded))
    strip.classList.toggle('bd-expanded',expanded)
    width = 0
    schedule()
  }
  const host = document.createElement('div')
  host.id = 'bd-sequence-track'
  // Saguaro spaces letters across a single SVG text node. A click in a
  // gap lands on the background pane. Delegate it to the row's own handler
  // so Saguaro still applies its zoomed scale and modifier-key semantics.
  host.addEventListener('click', event => {
    if (!expanded || event.button !== 0 || event.defaultPrevented || !event.target.matches('rect.rcsbPane')) return
    const label = event.target.ownerSVGElement?.querySelector('text')
    if (!label) return
    const rect = label.getBoundingClientRect()
    if (event.clientX < rect.left || event.clientX > rect.right) return
    event.stopPropagation()
    label.dispatchEvent(new MouseEvent('click', {
      clientX:event.clientX, clientY:event.clientY, view:window,
      shiftKey:event.shiftKey, ctrlKey:event.ctrlKey, metaKey:event.metaKey
    }))
  }, true)
  strip.append(guide, host)
  seq.after(strip)

  let board, nodes = [], current = 0, pending = false, width = 0
  function sync() {
    if (!board) return
    const elements = []
    for (const [index, node] of nodes.entries()) {
      if (!node.classList.contains('chosen')) continue
      const last = elements.at(-1)
      if (last && last.end === index) last.end++
      else elements.push({begin:index+1,end:index+1})
    }
    board.setSelection({mode:'select', elements})
    host.dataset.ranges = elements.map(p => p.begin + '-' + p.end).join(',')
  }

  function build() {
    pending = false
    const buttons = [...seq.querySelectorAll('button:not([hidden])')]
    strip.hidden = !buttons.length || seq.hidden || !seq.clientWidth
    const nextWidth = host.clientWidth
    if (strip.hidden || !nextWidth) return
    if (buttons.length === nodes.length && buttons.every((b,k) => b === nodes[k]) && width === nextWidth) return
    width = nextWidth
    nodes = buttons
    const generation = ++current
    board?.unmount()
    const blocks = []
    for (const [i, node] of nodes.entries()) {
      const atom = atoms[node.ids[0]]
      const type = Object.hasOwn(types, atom.ss) ? atom.ss : 'other'
      const last = blocks.at(-1)
      if (last && last.chain === atom.chain && last.type === type) last.end++
      else blocks.push({begin:i+1, end:i+1, type, chain:atom.chain, color:types[type][1]})
    }
    const summary = blocks.some(b=>b.type==='h' || b.type==='s') ? '二级结构' : '区段'
    guide.textContent = summary
    const enter = d => {
      if (!d || generation !== current) return
      const aa = i => {
        const a = atoms[nodes[i-1].ids[0]]
        return (a.resn || a.elem || '') + (a.resi ?? '') + (a.icode || '').trim()
      }
      guide.textContent = types[d.type]?.[0] || (d.label ? '残基' : summary)
      const a = nodes[d.begin-1]
      if (!a) return
      strip.title = (atoms[a.ids[0]].chain || '–') + ' · ' + guide.textContent + ' · ' + aa(d.begin) +
        (d.end == null || d.end === d.begin ? '' : ' – ' + aa(d.end)) + ' · 右键拖动选择范围'
    }
    const select = (range, event) => {
      if (generation !== current || !seq.contains(nodes[0]) || window.bioFlow?.busy) return
      const begin = Math.max(1, range?.begin), end = Math.min(nodes.length, range?.end ?? begin)
      if (Number.isInteger(begin) && Number.isInteger(end) && end >= begin) {
        const ids = nodes.slice(begin - 1, end).flatMap(b => b.ids)
        choose(ids, !!(event?.shiftKey || event?.metaKey || event?.ctrlKey))
        const btn = nodes[begin - 1]
        if (seq.scrollHeight > seq.clientHeight) seq.scrollTop = btn.getBoundingClientRect().top - seq.getBoundingClientRect().top + seq.scrollTop - 14
      }
      // Saguaro applies a default highlight after its click handler. Reflect
      // the final BioDesk state including a toggled-off or partial selection.
      queueMicrotask(sync)
    }
    const row = {
      trackId:'secondary-structure', displayType:'block', trackData:blocks, overlap:true,
      trackHeight:18, trackColor:'#f8f7f4', rowTitle:'', borderWidth:0,
      elementClickCallback:select, elementEnterCallback:enter,
      elementLeaveCallback:()=>{guide.textContent = summary}
    }
    const config = {
      range:{min:1, max:nodes.length}, rowTitleWidth:0, trackWidth:Math.max(20, width-4),
      hideRowGlow:true, hideTrackFrameGlow:true, disableMenu:true,
      includeTooltip:false, includeAxis:false, borderWidth:0,
      elementClickCallback:select
    }
    const rows = [row]
    if (expanded) {
      const letters = {ALA:'A',ARG:'R',ASN:'N',ASP:'D',CYS:'C',GLN:'Q',GLU:'E',GLY:'G',HIS:'H',ILE:'I',LEU:'L',LYS:'K',MET:'M',PHE:'F',PRO:'P',SER:'S',THR:'T',TRP:'W',TYR:'Y',VAL:'V',SEC:'U',PYL:'O',MSE:'M',DA:'A',DC:'C',DG:'G',DT:'T',DU:'U'}
      const label = nodes.map(b => {
        const name = atoms[b.ids[0]].resn
        return Object.hasOwn(letters,name) ? letters[name] : name?.length===1 ? name : 'X'
      }).join('')
      rows.unshift({...row,trackId:'sequence', displayType:'sequence',trackHeight:23,
        trackData:[{begin:1,label}],nonEmptyDisplay:true,displayColor:'#234f46'})
    }
    board = new RcsbFv({elementId:host, rowConfigData:rows, boardConfigData:config})
    board.then(() => {
      if (generation !== current) return
      if (expanded && nodes.length > width/12) {
        const first = Math.max(0,nodes.findIndex(b=>b.classList.contains('chosen'))-3)
        board.setDomain([first + .5,Math.min(nodes.length + .5,first + Math.floor(width/12) + .5)])
      }
      sync()
    })
  }

  function schedule() {
    if (!pending) requestAnimationFrame(build)
    pending = true
  }
  new MutationObserver(changes => {
    if (changes.some(e => e.type === 'childList' || e.attributeName === 'hidden')) schedule()
    else sync()
  }).observe(seq, {childList:true, subtree:true, attributes:true, attributeFilter:['hidden','class']})
  new ResizeObserver(schedule).observe(seq)
  window.bioSequence = {
    selection:() => board?.getSelection('select').map(r=>r.rcsbFvTrackDataElement) || [],
    tracks:() => board?.getTrackIds() || []
  }
  schedule()
}

