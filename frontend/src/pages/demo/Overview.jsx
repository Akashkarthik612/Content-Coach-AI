import { ArrowRight, BookOpen, Bot, MessageSquare, SquarePen, Users, Workflow } from 'lucide-react'
import { statusLabel } from '../../api/workspaces'
import { AgentAvatar } from './avatars'
import { dayLabel } from './time'

const greeting = hour => hour < 5 || hour >= 18 ? 'Good evening' : hour < 12 ? 'Good morning' : 'Good afternoon'

function Work({ items, empty }) {
  if (!items.length) return <p className="demo-muted">{empty}</p>
  return <ul className="honne-work">{items.map(({ key, Icon, title, note, waiting, open }) => <li key={key}><button type="button" onClick={open}><Icon size={17} /><span>{title}</span><small className={waiting ? 'honne-waiting' : undefined}>{note}</small></button></li>)}</ul>
}

/** First screen after sign-in. Every figure is a count of what the workspace already loaded. */
export default function Overview({ data, name, admin, onChat, onWorkflow, onAgent, onNewChat, onOpen }) {
  const { workspace, knowledge, agents, conversations, workflows, teams } = data
  const usable = agents.filter(agent => agent.can_use !== false)
  const chatItem = item => ({
    key: item.id, Icon: MessageSquare, title: item.title, waiting: item.awaiting_review, at: item.updated_at,
    note: item.awaiting_review ? 'Waiting for approval' : dayLabel(item.updated_at), open: () => onChat(item),
  })
  const runItem = item => ({
    key: item.id, Icon: Workflow, title: item.title || item.request, waiting: item.status === 'awaiting_review', at: item.created_at,
    note: item.status === 'awaiting_review' ? 'Waiting for approval' : `Workflow ${statusLabel(item.status)}`, open: () => onWorkflow(item.id),
  })
  const work = [...conversations.map(chatItem), ...workflows.map(runItem)].sort((a, b) => new Date(b.at || 0) - new Date(a.at || 0))
  const waiting = work.filter(item => item.waiting)
  const recent = work.filter(item => !item.waiting).slice(0, 6)
  const steps = !admin ? [] : [
    !knowledge.documents.length && ['documents', BookOpen, 'Share company documents', 'Agents answer from the documents you share here.'],
    !agents.length && ['agents', Bot, 'Create your first agent', 'Give it instructions and choose what it can read.'],
    !teams.length && ['teams', Users, 'Create a team', 'Teams decide who sees which chats and agents.'],
  ].filter(Boolean)
  const facts = [
    ['Waiting for a decision', waiting.length, 'review'], ['Agents', agents.length, 'agents'],
    ['Shared documents', knowledge.documents.length, 'documents'], ['Teams', teams.length, 'teams'],
  ]
  return <div className="honne-overview"><div>
    <header><div><h1>{greeting(new Date().getHours())}, {name}</h1><p>Here is what is happening in {workspace.name}.</p></div>
      <button type="button" className="demo-primary" onClick={onNewChat}><SquarePen size={16} />Ask an agent</button></header>
    <ul className="honne-facts">{facts.map(([label, value, key]) => <li key={key}><button type="button" onClick={() => onOpen(key)}><span>{label}</span><strong>{value}</strong></button></li>)}</ul>
    {steps.length > 0 && <section aria-labelledby="overview-setup"><h2 id="overview-setup">Finish setting up</h2><ul className="honne-work">{steps.map(([key, Icon, title, text]) => <li key={key}><button type="button" onClick={() => onOpen(key)}><Icon size={17} /><span>{title}<em>{text}</em></span><ArrowRight size={16} /></button></li>)}</ul></section>}
    <div className="honne-overview-columns">
      <section aria-labelledby="overview-waiting"><h2 id="overview-waiting">Waiting for a decision</h2><Work items={waiting} empty="Nothing is waiting for a decision." /></section>
      <section aria-labelledby="overview-recent"><h2 id="overview-recent">Recent work</h2><Work items={recent} empty="Chats and workflows will appear here." /></section>
    </div>
    {usable.length > 0 && <section aria-labelledby="overview-agents"><h2 id="overview-agents">Your agents</h2><ul className="honne-agent-cards">{usable.slice(0, 6).map(agent => <li key={agent.id}><button type="button" onClick={() => onAgent(agent)}><span><AgentAvatar handle={agent.handle} size={26} />{agent.name}</span><small>{agent.description}</small></button></li>)}</ul></section>}
  </div></div>
}
