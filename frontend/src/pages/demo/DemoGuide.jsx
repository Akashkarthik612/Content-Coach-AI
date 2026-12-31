import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { API_BASE } from '../../api/apiBase'
import { readDemoStep, saveDemoDraft, saveDemoStep } from '../../lib/demoCompany'
import './demoGuide.css'

// Changing person reloads the page, so nothing the previous person could see stays on screen.
function viewAs(person, url) {
  localStorage.setItem('user_id', person.id)
  localStorage.setItem('username', person.name)
  sessionStorage.removeItem('honne-demo-draft')
  if (url) window.location.assign(url)
}

export default function DemoGuide({ children }) {
  const [guide, setGuide] = useState(null)
  const [failed, setFailed] = useState(false)
  const [index, setIndex] = useState(readDemoStep)

  useEffect(() => {
    let live = true
    fetch(`${API_BASE}/api/demo`)
      .then(response => { if (!response.ok) throw new Error(response.status); return response.json() })
      .then(value => {
        if (!live) return
        if (!value.people.some(person => person.id === localStorage.getItem('user_id'))) viewAs(value.people[0])
        setGuide(value)
      })
      .catch(() => { if (live) setFailed(true) })
    return () => { live = false }
  }, [])

  if (failed) return <p className="honne-guide-status" role="alert">The sample company didn't load. Check that the demo is still running, then reload this page.</p>
  if (!guide) return <p className="honne-guide-status" role="status">Loading the sample company…</p>

  const me = localStorage.getItem('user_id')
  const { people, steps } = guide
  const step = steps[index] || steps[0]
  const person = id => people.find(item => item.id === id)

  function move(next) { saveDemoStep(next); setIndex(next) }
  function start() {
    const query = new URLSearchParams({ workspace: guide.workspace_id, view: step.view, mode: step.shared ? 'cross_team' : 'personal' })
    if (step.shared && step.view === 'chat') query.set('conversation', guide.conversation_id)
    viewAs(person(step.person_id))
    if (step.prompt) saveDemoDraft({ text: step.prompt, format: step.output })
    window.location.assign(`/demo?${query}`)
  }

  return <div className="honne-guide-layout">
    <section className="honne-guide" aria-label="Guided demo">
      <label>Viewing as<select value={me} onChange={event => viewAs(person(event.target.value), '/demo')}>{people.map(item => <option key={item.id} value={item.id}>{item.name}, {item.team}</option>)}</select></label>
      <div className="honne-guide-step">
        <button type="button" aria-label="Previous step" disabled={index === 0} onClick={() => move(index - 1)}><ChevronLeft size={16} /></button>
        <p aria-live="polite"><strong>{index + 1} of {steps.length}: {step.title}</strong><span>{step.look_for}</span></p>
        <button type="button" aria-label="Next step" disabled={index === steps.length - 1} onClick={() => move(index + 1)}><ChevronRight size={16} /></button>
      </div>
      <button type="button" className="honne-guide-start" onClick={start}>{step.prompt ? 'Fill in this message' : step.view === 'overview' ? 'Open the overview' : 'Open the chat'}</button>
    </section>
    {children}
  </div>
}
