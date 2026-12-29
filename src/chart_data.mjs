// The visual trace can be reduced. Every readout, frame jump and export uses
// the complete original row, including nonuniform time and repeated abscissae.
export function nearest(points, sorted, x) {
  if (!sorted) {
    let best = 0
    for (let k = 1; k < points.length; k++)
      if (Math.abs(points[k][0] - x) < Math.abs(points[best][0] - x)) best = k
    return best
  }
  let lo = 0, hi = points.length
  while (lo < hi) {
    const mid = Math.floor((hi + lo) / 2)
    if (points[mid][0] < x) lo = mid + 1
    else hi = mid
  }
  if (lo > 0 && (lo === points.length || x - points[lo - 1][0] <= points[lo][0] - x)) {
    lo--
    while (lo > 0 && points[lo - 1][0] === points[lo][0]) lo--
  }
  return lo
}

// Keep extrema in chronological order and preserve gaps. A null sample is
// meaningful, e.g. a trajectory's initial frame may have no temperature.
export function envelope(points, limit = 4096) {
  if (points.length <= limit) return points
  const stride = Math.ceil(points.length * 2 / limit), out = []
  let begin = 0
  while (begin < points.length) {
    if (!Number.isFinite(points[begin][1])) {
      out.push(points[begin++])
      while (begin < points.length && !Number.isFinite(points[begin][1])) begin++
      continue
    }
    let end = begin + 1, low = begin, high = begin
    while (end < points.length && end < begin + stride && Number.isFinite(points[end][1])) {
      if (points[end][1] < points[low][1]) low = end
      if (points[end][1] > points[high][1]) high = end
      end++
    }
    const ids = new Set([low, high])
    if (!begin || !Number.isFinite(points[begin - 1][1])) ids.add(begin)
    if (end === points.length || !Number.isFinite(points[end][1])) ids.add(end - 1)
    for (const id of [...ids].sort((a, b) => a - b)) out.push(points[id])
    begin = end
  }
  return out
}

