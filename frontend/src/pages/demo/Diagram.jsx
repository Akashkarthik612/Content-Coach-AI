import { useId, useRef } from 'react'
import { Download } from 'lucide-react'
import { layoutDiagram } from './diagramLayout'

const KINDS = {
  decision: ['#fff6df', '#c99a2e'], problem: ['#fdeceb', '#c9584c'], result: ['#e8f4ec', '#4a8f66'],
}
const FONT = "'Inter Variable', Inter, system-ui, sans-serif"

export default function Diagram({ title, diagram }) {
  const svg = useRef(null)
  const arrow = `arrow-${useId().replace(/[^a-z0-9]/gi, '')}`
  const { boxes, lines, width, height } = layoutDiagram(diagram)
  function download() {
    const copy = svg.current.cloneNode(true)
    copy.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
    const url = URL.createObjectURL(new Blob([copy.outerHTML], { type: 'image/svg+xml' }))
    const link = document.createElement('a')
    link.href = url
    link.download = `${title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60) || 'diagram'}.svg`
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <figure className="honne-diagram">
    <figcaption><strong>{title}</strong><button type="button" onClick={download}><Download size={15} />Download</button></figcaption>
    <div><svg ref={svg} role="img" aria-label={`${title}: ${boxes.map(box => box.label).join(', ')}`} viewBox={`0 0 ${width} ${height}`} width={width} height={height} fontFamily={FONT}>
      <defs><marker id={arrow} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L8,4 L0,8 z" fill="#74757e" /></marker></defs>
      <rect width={width} height={height} fill="#ffffff" />
      {lines.map((line, i) => <path key={i} d={line.path} fill="none" stroke="#74757e" strokeWidth="1.5" markerEnd={`url(#${arrow})`} />)}
      {boxes.map(box => {
        const [fill, stroke] = KINDS[box.kind] || ['#f4f4f7', '#b5b6bf']
        return <g key={box.id}><rect x={box.x} y={box.y} width={box.width} height={box.height} rx="10" fill={fill} stroke={stroke} />
          <text x={box.x + box.width / 2} y={box.y + box.height / 2 - (box.lines.length - 1) * 8.5 + 4.5} textAnchor="middle" fontSize="13" fontWeight="500" fill="#1c1c1f">{box.lines.map((text, i) => <tspan key={i} x={box.x + box.width / 2} dy={i ? 17 : 0}>{text}</tspan>)}</text></g>
      })}
      {lines.map((line, i) => line.label && <text key={i} x={line.labelX} y={line.labelY} textAnchor="middle" fontSize="12" fill="#3d3e45" stroke="#ffffff" strokeWidth="5" paintOrder="stroke">{line.label.length > 28 ? `${line.label.slice(0, 27)}…` : line.label}</text>)}
    </svg></div>
  </figure>
}
