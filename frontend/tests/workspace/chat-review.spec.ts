import { test, expect, type Page } from '@playwright/test'

const agents = [
  ['support', 'Support', 'Sorts tickets, flags escalations and drafts replies.'],
  ['enghelp', 'engHelp', 'Finds the cause of an error in logs, release notes and runbooks.'],
  ['localization', 'Localization', 'Translates content with the brand guide.'],
].map(([handle, name, description]) => ({ id: handle, handle, name, description, responsibility: description, version: 1, team_id: null, can_use: true, system_prompt: 'Use the brand guide. Never guess.', source_ids: ['drive'], document_ids: [], enabled_tools: ['search_knowledge'], workflow_role: 'custom', model: 'gemini-3.5-flash' }))
const teams = [{ id: 'support', name: 'Customer Support', is_member: true }, { id: 'engineering', name: 'Engineering', is_member: false }]
const base = { status: 'ok', steps: [], sources: [], output_kind: 'answer', review: null }
const search = { event: 'tool_completed', tool_name: 'search_knowledge' }

async function open(page: Page, decide: (body: any) => { status: number, json: any } = () => ({ status: 200, json: {} }), query = 'view=chat&conversation=c1&mode=cross_team') {
  const reviews: any[] = []
  const previews: any[] = []
  const chat: any = { id: 'c1', title: 'v4.2 incident at Halden', scope: 'cross_team', teams, awaiting_review: true }
  const messages: any[] = [
    { ...base, id: 'm1', role: 'user', employee_id: 'lucas', content: '@enghelp Halden gets “Unknown app_id” since our update. Why, and how do we fix it today?', created_at: '2026-12-09T08:58:00Z' },
    { ...base, id: 'm2', role: 'assistant', employee_id: 'lucas', agent_handle: 'enghelp', steps: [search, search], sources: [{ document_id: 'd1', title: 'release_notes_v4.2' }, { document_id: 'd2', title: 'runbook_api_400_errors' }], content: 'Version 4.2 checks that each app belongs to one workspace, and Halden shares its app. **Turn on allow_shared_apps for Halden.** It works in under 5 minutes. The permanent fix, v4.2.1, ships on 10 December.', created_at: '2026-12-09T08:59:00Z' },
    { ...base, id: 'm3', role: 'user', employee_id: 'marie', content: '@support Using that answer, draft the reply to Katrin Vogel in German.', created_at: '2026-12-09T09:01:00Z' },
    { ...base, id: 'm4', role: 'assistant', employee_id: 'marie', agent_handle: 'support', output_kind: 'draft', steps: [search], sources: [{ document_id: 'd3', title: 'reply_templates' }], content: 'Guten Tag Frau Vogel,\n\nseit unserem Update v4.2 werden Anfragen Ihrer gemeinsam genutzten App abgelehnt. Wir haben für Halden eine Einstellung aktiviert, die in weniger als 5 Minuten wirkt. Die dauerhafte Korrektur folgt am 10. Dezember 2026.', created_at: '2026-12-09T09:02:00Z' },
  ]
  await page.addInitScript(() => localStorage.setItem('user_id', 'marie'))
  await page.route(url => url.pathname.startsWith('/api/workspaces'), async route => {
    const parts = new URL(route.request().url()).pathname.split('/').slice(3).filter(Boolean)
    const post = route.request().method() === 'POST'
    if (post && parts.at(-1) === 'review') {
      const body = route.request().postDataJSON()
      reviews.push({ message: parts.at(-2), ...body })
      const answer = decide(body)
      messages[3].review = { ...body, ...(answer.status === 409 ? { action: 'reject', reviewed_by: 'lucas' } : { reviewed_by: 'marie' }), created_at: '2026-12-09T09:04:00Z' }
      chat.awaiting_review = false
      return route.fulfill(answer)
    }
    if (post && parts.at(-1) === 'preview') {
      previews.push(route.request().postDataJSON())
      return route.fulfill({ json: { content: 'I don’t have access to that information.', note: null, sources: [], steps: [{ tool_name: 'search_knowledge' }] } })
    }
    const views: Record<string, any> = {
      knowledge: { sources: [{ id: 'drive', display_name: 'L’Etoile Drive', last_success_at: '2026-12-09T08:00:00Z' }], documents: [{ id: 'd1', title: 'brand_guidelines', chunk_count: 3, sync_status: 'ready' }] },
      agents, teams, workflows: [], tools: { tools: [], google_docs: { configured: false, connected: false } },
      conversations: parts[2] ? { ...chat, messages } : [chat],
    }
    const workspace = { id: 'w1', name: 'L’Etoile', role: 'admin', user_id: 'marie', members: [{ user_id: 'marie', username: 'Marie', role: 'admin' }, { user_id: 'lucas', username: 'Lucas', role: 'member' }] }
    return route.fulfill({ json: !parts.length ? [workspace] : parts[1] ? views[parts[1]] : workspace })
  })
  await page.goto(`/demo?workspace=w1&${query}`)
  return { reviews, previews }
}

async function shot(page: Page, name: string) {
  if (process.env.UI_SHOTS) { await page.evaluate(() => document.fonts.ready); await page.screenshot({ path: `${process.env.UI_SHOTS}/${name}.png` }) }
}

test.use({ viewport: { width: 1440, height: 900 } })

test('a draft is approved in the chat and the decision replaces the card', async ({ page }) => {
  const { reviews } = await open(page)
  const card = page.getByRole('region', { name: 'Approval' })
  await expect(card).toContainText('Nothing is sent or published')
  await expect(page.getByText('Waiting for approval')).toBeVisible()
  await expect(page.locator('.honne-draft')).toContainText('Guten Tag Frau Vogel')
  await shot(page, 'chat')
  await card.getByRole('button', { name: 'Approve', exact: true }).click()
  await expect(card).toHaveCount(0)
  await expect(page.locator('.honne-decision')).toContainText('Approved by Marie')
  await expect(page.getByText('Waiting for approval')).toHaveCount(0)
  expect(reviews).toEqual([{ message: 'm4', action: 'approve', feedback: '' }])
  await shot(page, 'chat-approved')
})

test('feedback is required before a revision is requested', async ({ page }) => {
  const { reviews } = await open(page)
  await page.getByRole('button', { name: 'Reject with feedback' }).click()
  await expect(page.getByRole('button', { name: 'Send feedback' })).toBeDisabled()
  await page.getByLabel('What should @support change?').fill('Say that no data was lost.')
  await page.getByRole('button', { name: 'Send feedback' }).click()
  await expect(page.locator('.honne-decision')).toContainText('Changes requested by Marie')
  expect(reviews).toEqual([{ message: 'm4', action: 'request_changes', feedback: 'Say that no data was lost.' }])
})

test('a colleague who decided first is shown instead of an error', async ({ page }) => {
  await open(page, () => ({ status: 409, json: { detail: { reason: 'message_already_reviewed' } } }))
  await page.getByRole('button', { name: 'Approve', exact: true }).click()
  await expect(page.locator('.honne-decision')).toContainText('Rejected by Lucas')
  await expect(page.getByRole('region', { name: 'Approval' })).toHaveCount(0)
})

test('the review list opens the waiting chat from the first screen', async ({ page }) => {
  await open(page, undefined, 'view=chat')
  await expect(page.getByRole('heading', { name: 'What do you need, Marie?' })).toBeVisible()
  await shot(page, 'home')
  await page.getByRole('button', { name: 'To review, 1 waiting' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'v4.2 incident at Halden' }).click()
  await expect(page.getByRole('region', { name: 'Approval' })).toBeVisible()
})

test('the test panel is open beside the settings and clears when they change', async ({ page }) => {
  const { previews } = await open(page, undefined, 'view=chat')
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await page.getByRole('button', { name: 'Edit / Try' }).last().click()
  const panel = page.getByRole('region', { name: 'Test' })
  await panel.getByLabel('Test message').fill('What is Halden’s ARR and when do they renew?')
  await panel.getByRole('button', { name: 'Try agent' }).click()
  await expect(panel).toContainText('I don’t have access to that information.')
  expect(previews[0]).toMatchObject({ message: 'What is Halden’s ARR and when do they renew?', configuration: { handle: 'localization' } })
  await shot(page, 'builder')
  await page.getByRole('textbox', { name: 'Instructions' }).fill('New rules')
  await expect(panel).not.toContainText('I don’t have access')
})

test('the chat fits a phone without sideways scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page)
  await expect(page.getByRole('region', { name: 'Approval' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await shot(page, 'phone')
})
