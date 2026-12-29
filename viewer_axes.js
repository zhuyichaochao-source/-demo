// The viewport and this orientation key share the Mol* camera rotation, but not pan or zoom.
window.mountViewerAxes = function mountViewerAxes(host, viewer) {
  function add(parent, tag, attrs) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag)
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value)
    parent.append(node)
    return node
  }

  const svg = add(host, 'svg', {
    viewBox: '-39 -39 78 78', width: '100%', height: '100%',
    'aria-hidden': 'true', 'pointer-events': 'none'
  })
  const planes = add(svg, 'path', {fill: '#847f75', opacity: 0.17})
  const rods = add(svg, 'g', {'stroke-width': 3.5, 'stroke-linecap': 'round'})
  const labels = add(svg, 'g', {
    'font-family': 'system-ui, sans-serif', 'font-size': 10, 'font-weight': 600,
    'text-anchor': 'middle', 'dominant-baseline': 'central'
  })
  const axes = ['#d34b43', '#23975d', '#3874d6'].map((color, i) => {
    const line = add(rods, 'line', {stroke: color})
    const label = add(labels, 'text', {fill: color})
    label.textContent = 'XYZ'[i]
    return {line, label}
  })

  let last
  function update(view) {
    if (last && [4, 5, 6, 7].every(i => last[i] === view[i])) return
    last = view.slice()
    const [, , , , x, y, z, w] = view
    // Columns of the quaternion rotation matrix. SVG's vertical axis points down.
    const vectors = [
      [1 - 2*(y*y + z*z), -2*(x*y + z*w), 2*(x*z - y*w)],
      [2*(x*y - z*w), 2*(x*x + z*z) - 1, 2*(y*z + x*w)],
      [2*(x*z + y*w), -2*(y*z - x*w), 1 - 2*(x*x + y*y)]
    ]
    planes.setAttribute('d', vectors.map(([u, v], i) => {
      const [a, b] = vectors[(i + 1) % 3]
      return `M0 0l${10*u} ${10*v}l${10*a} ${10*b}L${10*a} ${10*b}Z`
    }).join(''))
    const placed = []
    for (const i of [0, 1, 2].sort((a, b) => vectors[a][2] - vectors[b][2])) {
      const [u, v, depth] = vectors[i], {line, label} = axes[i]
      line.setAttribute('x2', 23*u)
      line.setAttribute('y2', 23*v)
      line.setAttribute('opacity', 0.84 + 0.16*depth)
      rods.append(line)
      // Offset end-on labels and separate axes that overlap in projection.
      let a = 32*u, b = 32*v
      if (Math.hypot(a, b) < 9) { a = -8; b = 8 }
      if (placed.some(([p, q]) => Math.hypot(p-a, q-b) < 11)) {
        const scale = 12 / Math.hypot(a, b)
        ;[a, b] = [a - b*scale, b + a*scale]
      }
      placed.push([a, b])
      label.setAttribute('x', a)
      label.setAttribute('y', b)
    }
  }

  // viewer.js already uses this single listener slot for the zoom percentage.
  const previous = viewer.viewChangeCallback
  function changed(view) {
    previous?.call(this, view)
    update(view)
  }
  update(viewer.getView())
  viewer.setViewChangeCallback(changed)
  return () => {
    if (viewer.viewChangeCallback === changed) viewer.setViewChangeCallback(previous)
    svg.remove()
  }
}
