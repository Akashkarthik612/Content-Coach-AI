import { useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { reviewWorkspaceMessage, workspaceError } from '../../api/workspaces'
import { ErrorMessage } from './shared'
import { timeLabel } from './time'

const DECISIONS = { approve: 'Approved', reject: 'Rejected', request_changes: 'Changes requested' }

export function ReviewDecision({ review, name }) {
  return <p className={`honne-decision honne-decision-${review.action}`}><strong>{DECISIONS[review.action]} by {name}</strong><span>{timeLabel(review.created_at)}</span>{review.feedback && <q>{review.feedback}</q>}</p>
}

export default function ReviewCard({ workspaceId, conversationId, message, disabled, onReviewed }) {
  const [writing, setWriting] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function decide(action) {
    setBusy(true); setError('')
    try {
      await reviewWorkspaceMessage(workspaceId, conversationId, message.id, { action, feedback: action === 'request_changes' ? feedback.trim() : '' })
      await onReviewed()
    } catch (err) {
      setError(workspaceError(err))
      // A colleague may have decided first: show their decision instead of a dead card.
      if (err.response?.status === 409) await onReviewed()
    } finally { setBusy(false) }
  }
  return <section className="honne-review-card" aria-label="Approval">
    {writing ? <form onSubmit={event => { event.preventDefault(); decide('request_changes') }}>
      <label htmlFor="review-feedback">What should @{message.agent_handle} change?</label>
      <div><input id="review-feedback" autoFocus maxLength={4000} value={feedback} onChange={event => setFeedback(event.target.value)} />
        <button type="button" className="honne-ghost" disabled={busy} onClick={() => setWriting(false)}>Back</button>
        <button type="submit" className="demo-primary" disabled={busy || disabled || !feedback.trim()}>{busy ? 'Sending…' : 'Send feedback'}</button></div>
    </form> : <div className="honne-review-row">
      <span className="honne-review-icon"><ShieldCheck size={18} /></span>
      <div><strong>Approve this {message.output_kind}?</strong><small>Honne records your decision. Nothing is sent or published.</small></div>
      <div className="honne-review-actions">
        <button type="button" className="honne-ghost" disabled={busy} onClick={() => decide('reject')}>Reject</button>
        <button type="button" className="honne-ghost" disabled={busy || disabled} onClick={() => setWriting(true)}>Reject with feedback</button>
        <button type="button" className="demo-primary" disabled={busy} onClick={() => decide('approve')}>Approve</button>
      </div>
    </div>}
    <ErrorMessage>{error}</ErrorMessage>
  </section>
}
