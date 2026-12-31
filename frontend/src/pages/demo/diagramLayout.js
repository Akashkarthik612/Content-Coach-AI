/** Places a small flow chart top to bottom. Pure: same input, same picture. */
const WIDTH = 190
const LINE = 17
const SLOT = 24
const GAP_X = 36
const GAP_Y = 58
const MARGIN = 16

export function wrap(text, limit = 24, maxLines = 4) {
  const lines = []
  for (const word of text.trim().split(/\s+/)) {
    const last = lines.at(-1)
    if (last !== undefined && `${last} ${word}`.length <= limit) lines[lines.length - 1] = `${last} ${word}`
    else lines.push(word.length > limit ? `${word.slice(0, limit - 1)}…` : word)
  }
  return lines.length > maxLines ? [...lines.slice(0, maxLines - 1), `${lines[maxLines - 1].slice(0, limit - 1)}…`] : lines
}

/** Accepts the agent's JSON, or the older {steps} list. Returns null when it is not a drawable flow. */
export function readDiagram(data) {
  const label = value => typeof value === 'string' && value.trim() !== '' && value.length <= 120
  if (Array.isArray(data.steps) && data.steps.length >= 2 && data.steps.length <= 12 && data.steps.every(label)) {
    return { nodes: data.steps.map((text, i) => ({ id: String(i), label: text })), edges: data.steps.slice(1).map((_, i) => ({ from: String(i), to: String(i + 1) })) }
  }
  if (!Array.isArray(data.nodes) || data.nodes.length < 2 || data.nodes.length > 12) return null
  const nodes = data.nodes.map(node => node && { id: String(node.id), label: node.label, kind: node.kind })
  if (!nodes.every(node => node && label(node.label))) return null
  const ids = new Set(nodes.map(node => node.id))
  if (ids.size !== nodes.length || !Array.isArray(data.edges)) return null
  const edges = data.edges.map(edge => edge && { from: String(edge.from), to: String(edge.to), label: label(edge.label) ? edge.label : '' })
  if (!edges.length || edges.length > 24 || !edges.every(edge => edge && ids.has(edge.from) && ids.has(edge.to) && edge.from !== edge.to)) return null
  return { nodes, edges }
}

export function layoutDiagram({ nodes, edges }) {
  // Edges that close a loop are drawn, but do not push their target further down.
  const out = new Map(nodes.map(node => [node.id, []]))
  edges.forEach((edge, index) => out.get(edge.from).push({ ...edge, index }))
  const state = new Map()
  const back = new Set()
  const order = []
  const visit = id => {
    state.set(id, 'open')
    for (const edge of out.get(id)) {
      if (state.get(edge.to) === 'open') back.add(edge.index)
      else if (!state.has(edge.to)) visit(edge.to)
    }
    state.set(id, 'done'); order.unshift(id)
  }
  const targets = new Set(edges.map(edge => edge.to))
  for (const node of [...nodes.filter(item => !targets.has(item.id)), ...nodes]) if (!state.has(node.id)) visit(node.id)
  const rank = new Map(nodes.map(node => [node.id, 0]))
  for (const id of order) for (const edge of out.get(id)) if (!back.has(edge.index)) rank.set(edge.to, Math.max(rank.get(edge.to), rank.get(id) + 1))

  // A line that skips rows gets a narrow slot in each row it passes, so it never runs through a box.
  const rows = []
  const add = (level, item) => (rows[level] ||= []).push(item)
  for (const node of nodes) add(rank.get(node.id), { ...node, lines: wrap(node.label), width: WIDTH })
  const links = [] // one row to the next, for ordering
  const chains = edges.map((edge, index) => {
    if (back.has(index)) return null
    const chain = [edge.from]
    for (let level = rank.get(edge.from) + 1; level < rank.get(edge.to); level += 1) {
      const id = `slot ${index} ${level}`
      add(level, { id, slot: true, width: SLOT })
      chain.push(id)
    }
    chain.push(edge.to)
    chain.slice(1).forEach((id, i) => links.push([chain[i], id]))
    return chain
  })
  // Order each row by where its parents sit, so fewer lines cross.
  const centre = new Map()
  for (const row of rows) {
    const parents = item => links.filter(link => link[1] === item.id).map(link => centre.get(link[0]))
    const keys = new Map(row.map((item, i) => { const at = parents(item); return [item.id, (at.length ? at.reduce((a, b) => a + b, 0) / at.length : 0) + i / 1000] }))
    row.sort((a, b) => keys.get(a.id) - keys.get(b.id))
    let x = -(row.reduce((sum, item) => sum + item.width, 0) + (row.length - 1) * GAP_X) / 2
    for (const item of row) { item.x = x; centre.set(item.id, x + item.width / 2); x += item.width + GAP_X }
  }
  const all = rows.flat()
  const shift = MARGIN - Math.min(...all.map(item => item.x))
  const right = Math.max(...all.map(item => item.x + item.width)) + shift
  const placed = new Map()
  let y = MARGIN + (back.size ? 24 : 0)
  for (const row of rows) {
    const height = Math.max(...row.map(item => (item.lines?.length || 1))) * LINE + 24
    for (const item of row) placed.set(item.id, { ...item, x: item.x + shift, y, height })
    y += height + GAP_Y
  }
  // Spread the ends when several lines leave or enter the same box, in the order they head off.
  const loops = [...back]
  const heading = (index, end) => back.has(index) ? Infinity : centre.get(end === 'from' ? chains[index][1] : chains[index].at(-2))
  const port = (index, end) => {
    const box = placed.get(edges[index][end])
    const same = edges.map((_, i) => i).filter(i => edges[i][end] === edges[index][end]).sort((a, b) => heading(a, end) - heading(b, end) || a - b)
    return box.x + box.width * (same.indexOf(index) + 1) / (same.length + 1)
  }
  const lines = edges.map((edge, index) => {
    const a = placed.get(edge.from)
    const b = placed.get(edge.to)
    const x1 = port(index, 'from')
    const x2 = port(index, 'to')
    const y1 = a.y + a.height
    if (back.has(index)) {
      // Back up the right side, in its own lane; sideways only between rows.
      const lane = right + 18 + loops.indexOf(index) * 12
      const out = y1 + 16
      return { ...edge, path: `M${x1},${y1} V${out} H${lane} V${b.y - 16} H${x2} V${b.y - 2}`, labelX: (x1 + lane) / 2, labelY: out + 4 }
    }
    const curve = (fromX, fromY, toX, toY) => fromX === toX ? ` V${toY}` : ` C${fromX},${(fromY + toY) / 2} ${toX},${(fromY + toY) / 2} ${toX},${toY}`
    let path = `M${x1},${y1}`
    let [x, from] = [x1, y1]
    for (const id of chains[index].slice(1, -1)) {
      const slot = placed.get(id)
      const middle = slot.x + slot.width / 2
      path += curve(x, from, middle, slot.y) + ` V${slot.y + slot.height}`
      ;[x, from] = [middle, slot.y + slot.height]
    }
    path += curve(x, from, x2, b.y - 2)
    const next = placed.get(chains[index][1])
    const nextX = next.slot ? next.x + next.width / 2 : x2
    return { ...edge, path, labelX: (x1 + nextX) / 2, labelY: (y1 + next.y) / 2 + 4 }
  })
  return {
    boxes: [...placed.values()].filter(item => !item.slot), lines,
    width: right + MARGIN + (loops.length ? 6 + loops.length * 12 : 0), height: y - GAP_Y + MARGIN + (loops.length ? 14 : 0),
  }
}
