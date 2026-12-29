import {init, use, version} from 'echarts/core'
import {LineChart} from 'echarts/charts'
import {GridComponent, MarkLineComponent} from 'echarts/components'
import {SVGRenderer} from 'echarts/renderers'
import {nearest, envelope} from './chart_data.mjs'
import {mountSequence} from './sequence.js'

use([LineChart, GridComponent, MarkLineComponent, SVGRenderer])

const charts = new WeakMap()
const number = v => String(Number(v.toPrecision(5)))
const create = (parent, name) => {
  const e = document.createElement('div')
  e.className = name
  parent.append(e)
  return e
}

class Trace {
  constructor(host) {
    this.host = host
    host.classList.add('bd-trace')
    host.dataset.engine = 'ECharts'
    host.tabIndex = 0
    host.title = '点击查看数据点，方向键逐项移动，Alt + 滚轮缩放，双击还原'
    host.setAttribute('role', 'slider')
    const plot = create(host, 'bd-plot')
    // Inactive tabs and dialog contents can start with zero dimensions.
    this.chart = init(plot, null, {renderer:'svg', width:host.clientWidth || 320, height:host.clientHeight || 135})
    this.cursor = create(host, 'bd-cursor')
    this.dot = create(this.cursor, 'bd-point')
    this.hint = create(host, 'bd-trace-hint')
    this.hint.hidden = true
    host.onkeydown = event => {
      const k = {ArrowLeft:this.index - 1, ArrowRight:this.index + 1, Home:0, End:this.points.length - 1}[event.key]
      if (k === undefined) return
      event.stopPropagation()
      event.preventDefault()
      this.onPick(Math.max(0, Math.min(k, this.points.length - 1)))
    }
    const pixel = e => e.clientX - host.getBoundingClientRect().left
    const value = e => this.chart.convertFromPixel({xAxisIndex:0}, pixel(e))
    const seek = e => nearest(this.points, this.sorted, value(e))
    host.onpointerdown = e => {
      if (e.button !== 0) return
      host.setPointerCapture(e.pointerId)
      this.onPick(seek(e))
    }
    host.onpointermove = e => {
      const i = seek(e)
      if (host.hasPointerCapture(e.pointerId) && i !== this.index) this.onPick(i)
      this.hint.textContent = this.text(i)
      this.hint.hidden = false
      const x = pixel(e)
      this.hint.style.left = Math.max(0, Math.min(x + 10, host.clientWidth - this.hint.offsetWidth)) + 'px'
    }
    host.onpointerleave = () => {this.hint.hidden = true}
    host.ondblclick = () => {this.render()}
    host.addEventListener('wheel', e => {
      if (!e.altKey || !this.sorted || this.points.length < 4) return
      e.preventDefault()
      const start = this.first, span = this.last - start
      const size = Math.min(this.points.length - 1, Math.max(2, Math.round(span * (e.deltaY < 0 ? .6 : 1.6))))
      const pos = Math.max(0, Math.min(span, seek(e) - start))
      const a = Math.max(0, Math.min(this.points.length - size - 1, Math.round(start + pos - size * pos / span)))
      this.render(a, a + size)
    }, {passive:false})
    this.observer = new ResizeObserver(() => {
      if (!host.isConnected) return this.dispose()
      if (!host.clientWidth || !host.clientHeight) return
      this.chart.resize({width:host.clientWidth, height:host.clientHeight, silent:true})
      this.move(this.index)
    })
    this.observer.observe(host)
  }

  dispose() {
    this.observer.disconnect()
    this.chart.dispose()
    charts.delete(this.host)
  }

  draw(options) {
    const {rows, x, y, index, onPick, label, xUnit, unit, target, color, xLabel} = options
    this.onPick = onPick
    if (this.rows !== rows || this.column !== y || this.label !== label) {
      this.rows = rows
      this.column = y
      this.minInterval = options.integer ? 1 : undefined
      this.label = label
      this.color = color || '#70dcc8'
      this.target = target
      this.points = rows.map((row, k) => [x(row, k), y == null ? row : row[y]])
      this.sorted = this.points.every((p,k) => k === 0 || p[0] >= this.points[k - 1][0])
      this.xLabel = xLabel || number
      this.text = k => {
        const [a,b] = this.points[k]
        return [this.xLabel(a), xUnit, '·', Number.isFinite(b) ? b : '—', unit].filter(Boolean).join(' ')
      }
      this.host.setAttribute('aria-label', label)
      this.host.setAttribute('aria-valuemin', 1)
      this.host.setAttribute('aria-valuemax', rows.length)
      this.render()
    }
    this.move(index, true)
  }

  render(begin = 0, end = this.points.length - 1) {
    this.first = begin
    this.last = end
    const data = envelope(this.points.slice(begin, end + 1))
    const base = {type:'value', scale:true, splitNumber:3, axisTick:{show:false},
      axisLabel:{color:'#becbdd', fontSize:10, hideOverlap:true}, axisLine:{show:false}}
    const guide = Number.isFinite(this.target) ? {silent:true, symbol:'none',
      label:{show:false}, lineStyle:{color:this.color, opacity:.6, type:'dashed'}, data:[{yAxis:this.target}]} : undefined
    const yAxis = {...base, axisLabel:{...base.axisLabel, formatter:number},
      splitLine:{lineStyle:{color:'#344357', type:'dashed'}}}
    if (guide) {
      yAxis.min = a => Math.min(a.min, this.target)
      yAxis.max = a => Math.max(a.max, this.target)
    }
    this.chart.setOption({
      animation:false,
      grid:{left:60, right:22, top:18, bottom:24, outerBoundsMode:'none'},
      xAxis:{...base, splitLine:{show:false}, axisLabel:{...base.axisLabel, formatter:this.xLabel},
        min:data.length > 1 ? 'dataMin' : undefined, max:data.length > 1 ? 'dataMax' : undefined, minInterval:this.minInterval},
      yAxis,
      series:[{type:'line', data, silent:true, showSymbol:data.length <= 24, symbol:'circle',
        symbolSize:5, clip:true, connectNulls:false, lineStyle:{color:this.color,width:1.8},
        areaStyle:{color:this.color,opacity:.09}, itemStyle:{color:this.color}, markLine:guide}]
    }, {notMerge:true, silent:true})
    this.hint.hidden = true
    if (this.index != null) this.move(this.index)
  }

  move(index, follow = false) {
    if (index == null || !this.points[index]) return
    this.index = index
    if (follow && (index < this.first || index > this.last)) {
      const span = this.last - this.first
      const a = Math.max(0, Math.min(this.points.length - 1 - span, index - Math.floor(span / 2)))
      this.render(a, a + span)
    }
    this.host.setAttribute('aria-valuenow', index + 1)
    this.host.setAttribute('aria-valuetext', this.text(index))
    this.host.dataset.row = String(index + 1)
    this.cursor.hidden = index < this.first || index > this.last
    const [x,y] = this.points[index]
    this.cursor.style.left = this.chart.convertToPixel({xAxisIndex:0}, x) + 'px'
    this.dot.hidden = !Number.isFinite(y)
    if (!this.dot.hidden) this.dot.style.top = this.chart.convertToPixel({yAxisIndex:0}, y) - 18 + 'px'
  }
}

function plot(host, options) {
  if (!host || !options.rows?.length) return
  if (!charts.has(host)) charts.set(host, new Trace(host))
  charts.get(host).draw(options)
}

window.bioCharts = {
  version, plot,
  move:(host, index) => charts.get(host)?.move(index, true),
  dispose:host => charts.get(host)?.dispose()
}
mountSequence()

