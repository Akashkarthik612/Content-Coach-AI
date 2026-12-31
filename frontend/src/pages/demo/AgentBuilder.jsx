import { useState } from 'react'
import { createWorkspaceAgent, previewWorkspaceAgent, updateWorkspaceAgent, workspaceError } from '../../api/workspaces'
import { Dialog, ErrorMessage, Sources, TextContent } from './shared'
import { RotateCcw } from 'lucide-react'
import { AgentAvatar } from './avatars'
import ToolSettings from './ToolSettings'
import Colleagues from './Colleagues'
import { agentDraftKey, readAgentDraft } from './agentDraft'

const TOOLS = ['search_knowledge', 'find_documents', 'list_documents', 'read_document']
const TEMPLATES = {
  product: { name: 'Product Agent', handle: 'product', description: 'Verified product facts, pricing and limitations.', responsibility: 'Research approved product documentation and extract source-backed facts.', system_prompt: 'Read approved product documentation. Extract product facts, features, exact pricing, limitations and unresolved contradictions. Each structured fact must cite document IDs actually returned by your tools. If a detail is missing, flag it instead of guessing. Provide a concise product summary.' },
  marketing: { name: 'Marketing Agent', handle: 'marketing', description: 'Launch announcements grounded in product facts and brand guidance.', responsibility: 'Turn verified facts into a launch announcement using company brand guidelines.', system_prompt: 'Draft a LinkedIn launch announcement from verified product facts and authorized company brand guidelines. Preserve the exact pricing and limitations. Do not invent claims, customer names, launch dates or performance numbers. Flag missing information and contradictions. Draft only.' },
  support: { name: 'Customer Support Agent', handle: 'support', description: 'Customer FAQs and unresolved support questions.', responsibility: 'Prepare source-backed FAQs from product facts and support policies.', system_prompt: 'Prepare concise customer FAQs using verified product facts and authorized company support policies. Include pricing, limitations and support terms only when documented. Clearly separate answered FAQs from unresolved questions. Flag contradictions. Do not promise unsupported capabilities or policies.' },
}
const EMPTY = { name: '', handle: '', description: '', responsibility: '', system_prompt: '', guardrails: 'Use documented facts. Flag uncertainty. Create documents only when requested. Do not publish or send messages.', workflow_role: 'custom', team_id: null, model: 'gemini-3.5-flash', source_ids: [], document_ids: [], enabled_tools: TOOLS }

export default function AgentBuilder({ workspaceId, agent, template, knowledge, teams, onClose, onSaved }) {
  const [form, setForm] = useState(() => ({ ...EMPTY, ...(template ? { ...TEMPLATES[template], workflow_role: template } : {}), ...(agent ?? {}), ...(readAgentDraft(workspaceId)?.form || {}) }))
  const [message, setMessage] = useState('')
  const [preview, setPreview] = useState(null)
  const [asked, setAsked] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [testError, setTestError] = useState('')
  // A test answer belongs to the settings that produced it.
  const clearTest = () => { setAsked(''); setPreview(null); setTestError('') }
  const set = (key, value) => { setForm(previous => ({ ...previous, [key]: value })); clearTest() }
  const toggle = (key, value) => set(key, form[key].includes(value) ? form[key].filter(item => item !== value) : [...form[key], value])
  const configuration = () => Object.fromEntries(Object.keys(EMPTY).map(key => [key, form[key] ?? EMPTY[key]]))

  function buildConfiguration() {
      const config = configuration()
      const handle = config.handle || config.name.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 30)
      return { ...config, handle: handle.length < 2 ? `${handle || 'agent'}-ai` : handle,
        description: config.description || config.name, responsibility: config.responsibility || config.system_prompt.slice(0, 1000) }
  }

  async function save(event) {
    event.preventDefault()
    setError(''); setBusy('save')
    try {
      const values = buildConfiguration()
      const saved = agent ? await updateWorkspaceAgent(workspaceId, agent.id, { ...values, expected_version: agent.version }) : await createWorkspaceAgent(workspaceId, values)
      const team = teams.find(item => item.id === saved.team_id)
      await onSaved(agent ? null : { ...saved, can_use: !team || team.is_member })
      sessionStorage.removeItem(agentDraftKey(workspaceId))
      onClose()
    } catch (err) { setError(workspaceError(err)) }
    finally { setBusy('') }
  }
  async function tryAgent() {
    setBusy('preview'); setTestError(''); setPreview(null); setAsked(message.trim())
    try { setPreview(await previewWorkspaceAgent(workspaceId, buildConfiguration(), message.trim())) }
    catch (err) { setTestError(workspaceError(err)) }
    finally { setBusy('') }
  }
  return <Dialog title={agent ? `Edit @${agent.handle} · version ${agent.version}` : 'Create a company agent'} onClose={onClose} split>
    <form onSubmit={save} className="honne-builder">
      <div className="honne-builder-settings">
      <label>Name<input required maxLength={100} value={form.name} onChange={e => set('name', e.target.value)} /></label>
      <label>Instructions<textarea required rows={5} maxLength={8000} value={form.system_prompt} onChange={e => set('system_prompt', e.target.value)} /></label>
      <label>Team<select value={form.team_id || ''} onChange={e => set('team_id', e.target.value || null)}><option value="">Entire workspace</option>{teams.map(team => <option value={team.id} key={team.id}>{team.name}</option>)}</select></label>
      <fieldset><legend>Knowledge permissions</legend><p className="demo-muted demo-small">Select whole shared sources or individual documents. New documents in a selected source become available after synchronization.</p>
        {!knowledge.sources.length && <p>No shared knowledge yet. Connect Drive to use company documents, or choose web search and document creation below.</p>}
        {knowledge.sources.map(source => <label className="demo-check" key={source.id}><input type="checkbox" checked={form.source_ids.includes(source.id)} onChange={() => toggle('source_ids', source.id)} />All shared documents in {source.display_name}</label>)}
        <details><summary>Select individual documents</summary>{knowledge.documents.map(doc => <label className="demo-check" key={doc.id}><input type="checkbox" checked={form.document_ids.includes(doc.id)} onChange={() => toggle('document_ids', doc.id)} />{doc.title}</label>)}</details>
      </fieldset>
      <details className="honne-advanced" open={readAgentDraft(workspaceId) ? true : undefined}><summary>Advanced</summary>
        <label>@handle<input maxLength={30} pattern="[a-z0-9][a-z0-9-]{1,29}" value={form.handle} placeholder="Generated from the name" onChange={e => set('handle', e.target.value.toLowerCase().replace(/^@/, ''))} /></label>
        <label>Description<input maxLength={500} value={form.description} onChange={e => set('description', e.target.value)} /></label>
        <label>Responsibility<input maxLength={1000} value={form.responsibility} onChange={e => set('responsibility', e.target.value)} /></label>
        <label>Workflow specialty<select value={form.workflow_role} onChange={e => set('workflow_role', e.target.value)}><option value="custom">General</option><option value="product">Product</option><option value="marketing">Marketing</option><option value="support">Support</option></select></label>
        <label>Model<select value={form.model} onChange={e => set('model', e.target.value)}><option value="gemini-3.5-flash">Gemini 3.5 Flash</option></select></label>
        <label>Guardrails<textarea rows={2} maxLength={2000} value={form.guardrails ?? ''} onChange={e => set('guardrails', e.target.value)} /></label>
      <ToolSettings workspaceId={workspaceId} enabled={form.enabled_tools} onToggle={tool => toggle('enabled_tools', tool)} beforeConnect={() => sessionStorage.setItem(agentDraftKey(workspaceId), JSON.stringify({ form, agent, template }))} />
      </details>
      <ErrorMessage>{error}</ErrorMessage>
      <footer><button type="button" onClick={onClose}>Cancel</button><button className="demo-primary" disabled={!!busy} type="submit">{busy === 'save' ? 'Saving…' : agent ? 'Save changes' : 'Create & chat'}</button></footer>
      </div>
      <section className="honne-test" aria-label="Test">
        <header><h3>Test</h3><span className="demo-small demo-muted">Uses your unsaved changes</span>{asked && <button type="button" className="demo-icon" aria-label="Clear test" disabled={!!busy} onClick={clearTest}><RotateCcw size={16} /></button>}</header>
        <div className="honne-test-chat" aria-live="polite">
          {!asked && <p className="demo-muted">Ask a question to see how this agent answers, and what it can’t read, before you save it.</p>}
          {asked && <div className="honne-message honne-message-user"><div className="honne-bubble">{asked}</div></div>}
          {asked && <header><AgentAvatar handle={buildConfiguration().handle} size={26} /><strong>{form.name || 'New agent'}</strong></header>}
          {busy === 'preview' && <p role="status">Agent is answering…</p>}
          <ErrorMessage>{testError}</ErrorMessage>
          {asked && preview && <><Colleagues steps={preview.colleagues} /><TextContent content={preview.content} />{preview.note && <TextContent content={preview.note} />}<Sources sources={preview.sources} />
            {preview.steps.length > 0 && <p className="demo-small demo-muted">Tools: {preview.steps.map(step => step.tool_name.replaceAll('_', ' ')).join(', ')}</p>}</>}
        </div>
        <label>Test message<textarea rows={2} maxLength={8000} value={message} onChange={e => setMessage(e.target.value)} placeholder={form.name ? `Ask ${form.name} something` : 'Ask this agent something'} /></label>
        <button type="button" onClick={tryAgent} disabled={!!busy || !message.trim() || !form.name.trim() || !form.system_prompt.trim()}>{busy === 'preview' ? 'Agent is answering…' : 'Try agent'}</button>
      </section>
    </form>
  </Dialog>
}
