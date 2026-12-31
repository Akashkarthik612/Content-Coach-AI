import { ChevronRight, LoaderCircle } from 'lucide-react'
import { AgentAvatar } from './avatars'
import { Sources, TextContent } from './shared'

/** What each agent a lead asked was told to do, and what it answered. */
export default function Colleagues({ steps = [], running = false }) {
  const byAgent = new Map()
  for (const step of steps) if (step.event?.startsWith('colleague_')) byAgent.set(step.handle, { ...byAgent.get(step.handle), ...step })
  const asked = [...byAgent.values()]
  if (!asked.length) return null
  const answered = asked.filter(item => item.event === 'colleague_answered').length
  return <section className="honne-colleagues" aria-label="Agents that helped">
    <p>{running && answered < asked.length ? `Asking ${asked.length} ${asked.length === 1 ? 'agent' : 'agents'}` : `Worked with ${answered} ${answered === 1 ? 'agent' : 'agents'}`}</p>
    {asked.map(item => item.event === 'colleague_answered'
      ? <details key={item.handle}><summary><AgentAvatar handle={item.handle} size={24} /><strong>{item.name}</strong><span>{item.task}</span><ChevronRight size={16} /></summary>
        <div><p className="demo-small demo-muted">Asked: {item.task}</p><TextContent content={item.content} />{item.note && <TextContent content={item.note} />}<Sources sources={item.sources} chips /></div></details>
      : <div key={item.handle} className="honne-colleague-row"><AgentAvatar handle={item.handle} size={24} /><strong>{item.name}</strong>{item.event === 'colleague_failed' || !running ? <span>Could not answer</span> : <span role="status"><LoaderCircle size={14} className="honne-spin" />Working…</span>}</div>)}
  </section>
}
