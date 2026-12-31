import { X } from 'lucide-react'
import { Sources, TextContent } from './shared'

import { resultNames } from './resultFormats'
import Diagram from './Diagram'
import { readDiagram } from './diagramLayout'

function parseVisual(message) {
  if (!['chart', 'diagram'].includes(message.output_kind)) return null
  const match = /\x60\x60\x60json\s*([\s\S]*?)\x60\x60\x60/i.exec(message.content)
  let data
  try { data = JSON.parse(match ? match[1] : message.content) } catch { return null }
  if (!data || typeof data.title !== 'string' || !data.title.trim() || data.title.length > 160) return null
  const validLabel = text => typeof text === 'string' && Boolean(text.trim()) && text.length <= 120
  const explanation = match ? message.content.replace(match[0], '').trim() : ''
  if (message.output_kind === 'diagram') {
    const diagram = readDiagram(data)
    return diagram && { title: data.title, diagram, explanation }
  }
  if (!Array.isArray(data.rows) || !data.rows.length || data.rows.length > 12 || typeof data.unit !== 'string' || data.unit.length > 40) return null
  return data.rows.every(row => row && validLabel(row.label) && Number.isFinite(row.value) && row.value >= 0)
    && new Set(data.rows.map(row => row.label)).size === data.rows.length ? { ...data, explanation } : null
}

function BarChart({ rows, unit }) {
  const max = Math.max(...rows.map(row => row.value), 1)
  return <>
    <div className="honne-bars" aria-hidden="true">{rows.map(row => <div key={row.label}>
      <span>{row.label}</span><div className="honne-bar-track"><div style={{ width: `${row.value / max * 100}%` }} /></div><strong>{row.value}</strong>
    </div>)}</div>
    <table className="honne-data-table"><thead><tr><th scope="col">Category</th><th scope="col">{unit || 'Value'}</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.label}><th scope="row">{row.label}</th><td>{row.value}</td></tr>)}</tbody>
    </table>
  </>
}

/** A drawing appears in the chat, under the agent's name. */
export function DrawnMessage({ message }) {
  const visual = parseVisual(message)
  return visual ? <><TextContent content={visual.explanation} /><Diagram title={visual.title} diagram={visual.diagram} /></> : <TextContent content={message.content} />
}

export default function ResultPanel({ message, onClose }) {
  const visual = parseVisual(message)
  return <aside className="honne-result-panel" aria-label="Result preview">
    <header><strong>{resultNames[message.output_kind]}</strong><button type="button" className="demo-icon" aria-label="Close result preview" onClick={onClose}><X size={18} /></button></header>
    <div className="honne-result-body">
      {visual && <h2>{visual.title}</h2>}
      {visual?.rows && <BarChart rows={visual.rows} unit={visual.unit} />}
      <TextContent content={visual ? visual.explanation : message.content} />
      <Sources sources={message.sources} />
    </div>
  </aside>
}
