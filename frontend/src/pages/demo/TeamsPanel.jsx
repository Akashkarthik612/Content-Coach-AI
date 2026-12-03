import { useState } from 'react'
import { saveTeam, workspaceError } from '../../api/workspaces'
import { ErrorMessage } from './shared'

function TeamForm({ workspaceId, members, team, onSaved, onCancel }) {
  const [name, setName] = useState(team.name || '')
  const [ids, setIds] = useState(team.member_ids || [])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await saveTeam(workspaceId, { name: name.trim(), member_ids: ids }, team.id)
      await onSaved()
    } catch (err) {
      setError(workspaceError(err))
    } finally {
      setBusy(false)
    }
  }
  return <form className="demo-form" onSubmit={submit}>
    <label>Team name<input autoFocus required maxLength={100} value={name} onChange={event => setName(event.target.value)} /></label>
    <fieldset><legend>Members</legend>{members.map(member => <label className="demo-check" key={member.user_id}>
      <input type="checkbox" checked={ids.includes(member.user_id)} onChange={event => {
        const checked = event.target.checked
        setIds(previous => checked ? [...previous, member.user_id] : previous.filter(id => id !== member.user_id))
      }} />{member.username || member.email}
    </label>)}</fieldset>
    <ErrorMessage>{error}</ErrorMessage>
    <footer><button type="button" onClick={onCancel}>Cancel</button><button type="submit" className="demo-primary" disabled={busy || !name.trim() || !ids.length}>{busy ? 'Saving…' : 'Save team'}</button></footer>
  </form>
}

export default function TeamsPanel({ workspaceId, teams, members, admin, userId, onRefresh }) {
  const [editing, setEditing] = useState(null)
  if (editing) return <TeamForm workspaceId={workspaceId} members={members} team={editing} onCancel={() => setEditing(null)} onSaved={async () => { await onRefresh(); setEditing(null) }} />
  return <div className="demo-form">
    {admin && <div><button className="demo-primary" type="button" onClick={() => setEditing({ member_ids: [userId] })}>New team</button></div>}
    <ul className="demo-members">{teams.map(team => <li key={team.id}>
      <div><strong>{team.name}</strong>{team.is_member && <small>Member</small>}</div>
      {admin && <button type="button" onClick={() => setEditing(team)}>Edit</button>}
    </li>)}</ul>
    {!teams.length && <p className="demo-muted">No teams yet.</p>}
  </div>
}
