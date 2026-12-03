import { useEffect, useRef, useState } from 'react'
import { ArrowUp, FileText } from 'lucide-react'
import { createConversation, getConversation, retryWorkspaceMessage, sendWorkspaceMessage, workspaceError } from '../../api/workspaces'
import { ErrorMessage, Sources, TextContent } from './shared'
import { timeLabel } from './time'
import GeneratedDocuments from './GeneratedDocuments'
import ResultPanel from './ResultPanel'
import { resultNames } from './resultFormats'

function outputFor(text, selection) {
  if (selection !== 'auto') return selection
  const match = /\b(chart|bar chart|diagram|report|draft)\b/i.exec(text)
  return match ? match[1].toLowerCase().replace('bar chart', 'chart') : 'answer'
}

export default function SharedConversation({ workspaceId, members, agents, teams, mode, conversationId, onSelect, onRefresh, initialAgent, initialTeam, autoPreview }) {
  const [chat, setChat] = useState(null)
  const [draft, setDraft] = useState('')
  const [format, setFormat] = useState('auto')
  const [agentHandle, setAgentHandle] = useState(initialAgent || '')
  const ownTeams = teams.filter(team => team.is_member)
  const [homeTeam, setHomeTeam] = useState(ownTeams.find(team => team.id === initialTeam)?.id || ownTeams[0]?.id || '')
  const [sharedTeams, setSharedTeams] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [pollError, setPollError] = useState('')
  const [reload, setReload] = useState(0)
  const [previewId, setPreviewId] = useState(null)
  const newest = chat?.messages.at(-1)
  const newestId = newest?.id
  const newestStatus = newest?.status
  const newestKind = newest?.output_kind
  const running = newestStatus === 'running'
  const seen = useRef(autoPreview)
  const [createdChatId, setCreatedChatId] = useState(null)
  const autoOpened = useRef(null)
  const bottom = useRef(null)
  const prompt = useRef(null)
  const lastAgent = chat?.messages.findLast(message => message.role === 'assistant')?.agent_handle
  const selected = agents.find(agent => agent.handle === (agentHandle || lastAgent)) || agents[0]
  const preview = chat?.messages.find(message => message.id === previewId)

  useEffect(() => {
    let live = true
    let timer
    if (!conversationId) return undefined
    async function refresh() {
      try {
        const value = await getConversation(workspaceId, conversationId)
        if (live) { setChat(value); setPollError('') }
      } catch (err) {
        if (!live) return
        setPollError(workspaceError(err))
        if ([401, 403, 404].includes(err.response?.status)) { setChat(null); return }
      }
      if (live) timer = setTimeout(refresh, 2500)
    }
    refresh()
    return () => { live = false; clearTimeout(timer) }
  }, [workspaceId, conversationId, reload])

  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }) }, [newestId, newestStatus])
  useEffect(() => {
    if (!newestId || newestStatus !== 'ok' || !newestKind || newestKind === 'answer' || autoOpened.current === newestId || !seen.current) return
    autoOpened.current = newestId
    const id = setTimeout(() => setPreviewId(newestId), 0)
    return () => clearTimeout(id)
  }, [newestId, newestStatus, newestKind])
  useEffect(() => {
    if (newestStatus === 'running') seen.current = true
  }, [newestStatus])

  async function send(event) {
    event.preventDefault()
    const text = draft.trim()
    if (busy || running || !text || !selected) return
    setBusy(true)
    setError('')
    try {
      const id = conversationId || createdChatId || (await createConversation(workspaceId, {
        title: text.replace(/\s+/g, ' ').slice(0, 100),
        scope: mode,
        team_ids: mode === 'cross_team' ? [homeTeam, ...sharedTeams] : [],
      })).id
      setCreatedChatId(id)
      const kind = outputFor(text, format)
      await sendWorkspaceMessage(workspaceId, id, text.startsWith('@') ? text : `@${selected.handle} ${text}`, kind)
      seen.current = true
      setDraft('')
      if (!conversationId) onSelect(id, kind !== 'answer')
      else setReload(value => value + 1)
      await onRefresh()
    } catch (err) { setError(workspaceError(err)) }
    finally { setBusy(false) }
  }
  async function retry() {
    setBusy(true); setError('')
    try { await retryWorkspaceMessage(workspaceId, conversationId); setReload(value => value + 1) }
    catch (err) { setError(workspaceError(err)) }
    finally { setBusy(false) }
  }
  const audience = chat?.scope === 'legacy' ? 'Workspace history' : chat?.teams?.map(team => team.name).join(' · ') || (mode === 'personal' ? 'Only you' : '')
  const eligible = conversationId ? !!chat : createdChatId || mode === 'personal' || (homeTeam && !!sharedTeams.length)
  const employee = id => { const value = members.find(member => member.user_id === id); return value?.username || value?.email || 'Former employee' }
  return <div className={preview ? 'honne-chat-layout has-preview' : 'honne-chat-layout'}>
    <section className="honne-chat">
      <div className="honne-message-list" aria-live="polite" aria-relevant="additions text">
        {!conversationId && <div className="honne-chat-intro">
          <h1>{mode === 'personal' ? 'Start a personal chat' : 'Start a cross-team chat'}</h1>
          {mode === 'cross_team' && <div className="demo-form">
            <label>Home team<select disabled={!!createdChatId || busy} value={homeTeam} onChange={event => { setHomeTeam(event.target.value); setSharedTeams(previous => previous.filter(id => id !== event.target.value)) }}><option value="">Choose your team</option>{ownTeams.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}</select></label>
            <fieldset><legend>Share this conversation with</legend>{teams.filter(team => team.id !== homeTeam).map(team => <label className="demo-check" key={team.id}>
              <input type="checkbox" disabled={!!createdChatId || busy} checked={sharedTeams.includes(team.id)} onChange={event => { const checked = event.target.checked; setSharedTeams(previous => checked ? [...previous, team.id] : previous.filter(id => id !== team.id)) }} />{team.name}
            </label>)}</fieldset>
            {!ownTeams.length && <p className="demo-muted">Ask a workspace admin to add you to a team.</p>}
          </div>}
        </div>}
        {conversationId && !chat && !pollError && <p role="status">Loading conversation…</p>}
        {chat?.messages.map(message => {
          const result = message.role === 'assistant' && message.output_kind && message.output_kind !== 'answer' && message.status === 'ok'
          return <article className="honne-message" key={message.id}>
            <header><strong>{message.role === 'user' ? employee(message.employee_id) : `@${message.agent_handle}`}</strong><span>{timeLabel(message.created_at)}</span></header>
            {result ? <button className="honne-result-card" type="button" onClick={() => setPreviewId(message.id)}><FileText size={18} />Open {resultNames[message.output_kind].toLowerCase()}</button> : <TextContent content={message.content} />}
            <GeneratedDocuments workspaceId={workspaceId} artifacts={message.artifacts || []} onRefresh={() => setReload(value => value + 1)} />
            {message.status === 'running' && <p role="status">Agent is working…</p>}
            {message.status === 'failed' && <div><ErrorMessage>{workspaceError({ response: { data: { detail: { reason: message.error_code } } } })}</ErrorMessage>{message.id === newest?.id && <button type="button" onClick={retry} disabled={busy}>Retry this turn</button>}</div>}
            {message.role === 'assistant' && message.status === 'ok' && <Sources sources={message.sources} />}
            {!!message.steps?.length && <details className="demo-small demo-muted"><summary>Execution details</summary>{message.steps.map((step, index) => <p key={index}>{step.event.replaceAll('_', ' ')}{step.tool_name ? ` · ${step.tool_name}` : ''}{step.error_code ? ` · ${step.error_code}` : ''}</p>)}</details>}
          </article>
        })}<div ref={bottom} />
      </div>
      <div className="honne-composer-region">
        <ErrorMessage>{error || pollError}</ErrorMessage>
        <form className="honne-composer" onSubmit={send}>
          <label className="demo-sr-only" htmlFor="shared-message">Message an agent</label>
          <textarea ref={prompt} id="shared-message" rows={2} value={draft} maxLength={7900} onChange={event => setDraft(event.target.value)} placeholder={selected ? 'Ask your agent…' : 'Create an agent to get started'} disabled={running} />
          <div className="honne-composer-tools">
            <select aria-label="Agent" value={selected?.handle || ''} onChange={event => { setAgentHandle(event.target.value); prompt.current?.focus() }} disabled={running || !agents.length}><option value="" disabled>Choose agent</option>{agents.map(agent => <option key={agent.id} value={agent.handle}>{agent.name}</option>)}</select>
            <select aria-label="Result format" value={format} onChange={event => setFormat(event.target.value)}><option value="auto">Auto</option>{Object.entries(resultNames).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select>
            <button className="demo-primary" type="submit" aria-label="Send message" disabled={!eligible || !selected || busy || running || !draft.trim()}><ArrowUp size={17} /></button>
          </div>
        </form>
        {audience && <p className="demo-small demo-muted honne-audience">{audience}</p>}
      </div>
    </section>
    {preview && <ResultPanel message={preview} onClose={() => setPreviewId(null)} />}
  </div>
}
