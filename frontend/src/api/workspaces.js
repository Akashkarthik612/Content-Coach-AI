import axios from 'axios'
import { attachAuthHeader } from './attachAuthHeader'
import { API_BASE } from './apiBase'

const api = axios.create({ baseURL: `${API_BASE}/api/workspaces` })
attachAuthHeader(api)
const data = promise => promise.then(response => response.data)
const path = id => `/${encodeURIComponent(id)}`

export const listWorkspaces = () => data(api.get(''))
export const createWorkspace = name => data(api.post('', { name }))
export const getWorkspace = id => data(api.get(path(id)))
export const addWorkspaceMember = (id, input) => data(api.post(`${path(id)}/members`, input))
export const listTeams = id => data(api.get(`${path(id)}/teams`))
export const saveTeam = (id, body, teamId) => data(teamId ? api.put(`${path(id)}/teams/${teamId}`, body) : api.post(`${path(id)}/teams`, body))
export const getWorkspaceKnowledge = id => data(api.get(`${path(id)}/knowledge`))
export const shareWorkspaceSource = (id, input) => data(api.post(`${path(id)}/knowledge/sources`, input))
export const unshareWorkspaceSource = (id, sourceId) => api.delete(`${path(id)}/knowledge/sources/${sourceId}`)
export const syncWorkspaceSource = (id, sourceId) => data(api.post(`${path(id)}/knowledge/sources/${sourceId}/sync`))
export const listWorkspaceAgents = id => data(api.get(`${path(id)}/agents`))
export const createWorkspaceAgent = (id, input) => data(api.post(`${path(id)}/agents`, input))
export const updateWorkspaceAgent = (id, agentId, input) => data(api.put(`${path(id)}/agents/${agentId}`, input))
export const archiveWorkspaceAgent = (id, agentId) => api.delete(`${path(id)}/agents/${agentId}`)
export const previewWorkspaceAgent = (id, configuration, message) => data(api.post(`${path(id)}/agents/preview`, { configuration, message }))
export const getActivity = (id, days) => data(api.get(`${path(id)}/activity`, { params: { days } }))
export const listConversations = id => data(api.get(`${path(id)}/conversations`))
export const createConversation = (id, input) => data(api.post(`${path(id)}/conversations`, input))
export const getConversation = (id, chatId) => data(api.get(`${path(id)}/conversations/${chatId}`))
export const sendWorkspaceMessage = (id, chatId, message, outputKind = "answer") => data(api.post(`${path(id)}/conversations/${chatId}/messages`, { message, output_kind: outputKind }))
export const retryWorkspaceMessage = (id, chatId) => data(api.post(`${path(id)}/conversations/${chatId}/retry`))
export const reviewWorkspaceMessage = (id, chatId, messageId, input) => data(api.post(`${path(id)}/conversations/${chatId}/messages/${encodeURIComponent(messageId)}/review`, input))
export const listWorkflows = id => data(api.get(`${path(id)}/workflows`))
export const startWorkflow = (id, input) => data(api.post(`${path(id)}/workflows`, input))
export const getWorkflow = (id, runId) => data(api.get(`${path(id)}/workflows/${runId}`))
export const reviewWorkflow = (id, runId, input) => data(api.post(`${path(id)}/workflows/${runId}/review`, input))
export const retryWorkflow = (id, runId) => data(api.post(`${path(id)}/workflows/${runId}/retry`))

const REASONS = {
  google_docs_not_configured: 'Google Docs is not available yet. Ask your workspace administrator to finish setup.',
  google_docs_not_connected: 'Connect your Google Docs account to create this document.',
  google_docs_reconnect_required: 'Reconnect your Google Docs account and retry.',
  google_docs_connection_failed: 'Google Docs could not connect. Start the connection again.',
  docs_scope_not_granted: 'Allow document creation when connecting Google Docs.',
  consent_denied: 'The Google connection was cancelled. You can connect again.',
  invalid_state: 'This connection request expired or was already used. Start a new connection.',
  document_owner_required: 'Only the person who requested this document can retry creating it.',
  document_tool_not_enabled: 'This agent no longer has permission to create Google documents.',
  document_sources_no_longer_permitted: 'Some report sources are no longer available to this agent.',
  document_busy: 'This document is already being created. Its status will update shortly.',

  team_not_found: 'That team is no longer available in this workspace.',
  team_member_not_in_workspace: 'Choose members who already belong to this workspace.',
  home_team_membership_required: 'Choose a home team you belong to.',
  conversation_not_found: 'This conversation is unavailable or has not been shared with you.',
  agent_not_found: 'That agent is unavailable to you. Choose another agent.',
  team_agent_requires_scoped_chat: 'Use this agent in a personal or cross-team chat.',
  workspace_not_found: 'You do not have access to this workspace.',
  workspace_admin_required: 'A workspace admin manages members, sharing and agents.',
  registered_employee_not_found: 'No registered employee has that email. Ask them to sign in to Honne first.',
  employee_already_member: 'This employee already belongs to the workspace.',
  agent_handle_taken: 'This handle is already in use. Choose another.',
  workspace_configuration_conflict: 'Another update changed this record. Refresh and try again.',
  agent_version_conflict: 'This agent was edited by someone else. Close the builder and open the latest version.',
  agent_source_not_shared: 'One of the selected sources is no longer shared with this workspace.',
  agent_document_not_shared: 'One of the selected documents is no longer shared with this workspace.',
  agent_unavailable: 'An agent in this run has been archived or is unavailable.',
  start_with_agent_mention: 'Start your first message with an @agent handle.',
  conversation_busy: 'Another employee is waiting for an answer in this conversation. Try again when it finishes.',
  message_already_reviewed: 'A colleague has already decided on this draft.',
  message_not_reviewable: 'Only a finished draft or report can be approved.',
  message_not_found: 'This message is no longer available.',
  knowledge_tools_disabled: 'Enable KNOWLEDGE_TOOLS_ENABLED on the backend to run workspace agents.',
  workspace_workflow_unavailable: 'Workspace workflows are unavailable. Check backend knowledge and checkpoint setup.',
  workflow_review_conflict: 'This result has already been reviewed or changed. Refresh to see its current status.',
  workflow_revision_limit: 'This run has reached its three-revision limit. Start a new run for further changes.',
  stale_job: 'Execution stopped before completing. Retry to continue from saved context.',
  agent_timeout: 'The agent reached its time limit. You can retry this execution.',
  invalid_model_output: 'The model returned an invalid answer. Retry the execution.',
  agent_execution_failed: 'The agent could not complete. Check the backend configuration and retry.',
}

export function workspaceError(error) {
  const detail = error?.response?.data?.detail
  const reason = detail?.reason
  if (REASONS[reason]) return REASONS[reason]
  if (/^select_one_(product|marketing|support)_agent$/.test(reason ?? '')) return 'Choose one Product, Marketing and Support specialist before running the workflow.'
  if (/^configure_.*_knowledge$/.test(reason ?? '')) return 'Give every specialist access to shared knowledge with a reading tool, or enable web search.'
  if (Array.isArray(detail)) return detail.map(item => `${item.loc?.slice(1).join('.')}: ${item.msg}`).join(' · ')
  if (error?.response?.status === 401) return 'Your session has expired. Sign in again.'
  return reason ? `Request failed (${reason}).` : 'Could not reach the server. Try again.'
}

export const statusLabel = value => (value ?? '').replaceAll('_', ' ')

export const getToolCatalog = id => data(api.get(`${path(id)}/tools`))
export const connectGoogleDocs = id => data(api.get(`${path(id)}/google-docs/connect`))
export const completeGoogleDocs = (id, input) => data(api.post(`${path(id)}/google-docs/complete`, input))
export const disconnectGoogleDocs = id => data(api.delete(`${path(id)}/google-docs/connection`))
export const retryGeneratedDocument = (id, reportId) => data(api.post(`${path(id)}/documents/generated/${encodeURIComponent(reportId)}/retry`))
