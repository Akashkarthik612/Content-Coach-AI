import { test, expect, type Page } from '@playwright/test'
import { fixture } from './fixtures'

async function open(page: Page, { empty = false, none = false, role = 'admin' } = {}) {
  const data = fixture()
  data.workspace.role = role
  const other = { id: 'workspace-2', name: 'Second workspace', role }
  await page.addInitScript(user => localStorage.setItem('user_id', user), data.workspace.user_id)
  await page.route(url => url.pathname === '/api/workspaces' || url.pathname.startsWith('/api/workspaces/'), route => {
    const tail = new URL(route.request().url()).pathname.replace(/^\/api\/workspaces\/?/, '').split('/').filter(Boolean)
    const documents = [{ id: 'doc-1', title: 'Guide', sync_status: 'ready', chunk_count: 2 }]
    const body = !tail.length ? (none ? [] : [{ id: data.workspace.id, name: data.workspace.name, role }, other])
      : tail.length === 1 ? { ...data.workspace, id: tail[0], name: tail[0] === other.id ? other.name : data.workspace.name }
      : tail[1] === 'knowledge' ? { sources: [], documents: empty ? [] : documents }
      : tail[1] === 'tools' ? { tools: [], google_docs: { configured: false, connected: false } }
      : tail[1] === 'agents' ? (empty ? [] : data.agents)
      : tail[1] === 'teams' ? (empty ? [] : [{ id: 'marketing', name: 'Marketing', is_member: true }])
      : tail[1] === 'workflows' ? (empty ? [] : data.runs)
      : tail[2] ? { id: tail[2], scope: 'personal', teams: [], messages: [] }
      : empty ? [] : [
        { id: 'chat-1', title: 'Questions sur les entretiens', scope: 'personal', updated_at: '2026-11-18T10:00:00Z' },
        { id: 'chat-2', title: 'Reply to the customer', scope: 'cross_team', awaiting_review: true, updated_at: '2026-11-18T11:00:00Z' },
      ]
    return route.fulfill({ json: body })
  })
  await page.goto('/home')
}

test('home opens the overview with the real counts and leads to the work', async ({ page }) => {
  await open(page)
  const main = page.getByRole('main')
  await expect(main.getByRole('heading', { level: 1 })).toContainText('Camille')
  await expect(page.getByRole('button', { name: 'Overview' })).toHaveAttribute('aria-current', 'page')
  await expect(main.getByRole('button', { name: 'Waiting for a decision 2' })).toBeVisible()
  await expect(main.getByRole('button', { name: 'Agents 3' })).toBeVisible()
  await expect(main.getByText('Finish setting up')).toHaveCount(0)
  await main.getByRole('button', { name: /Reply to the customer/ }).click()
  await expect(page).toHaveURL(/\/home\?.*view=chat.*conversation=chat-2.*mode=cross_team/)
  await page.getByRole('link', { name: 'Honne home' }).click()
  await main.getByRole('button', { name: /Préparer une synthèse/ }).click()
  await expect(page).toHaveURL(/view=workflow&run=run-1/)
})

test('an empty workspace shows an admin what to set up, and a member nothing they cannot do', async ({ page }) => {
  await open(page, { empty: true })
  await page.getByRole('main').getByRole('button', { name: /Share company documents/ }).click()
  await expect(page.getByRole('dialog', { name: 'Documents' })).toBeVisible()
  await page.unrouteAll()
  await open(page, { empty: true, role: 'member' })
  await expect(page.getByRole('main').getByText('Nothing is waiting for a decision.')).toBeVisible()
  await expect(page.getByText('Finish setting up')).toHaveCount(0)
})

test('home reopens the last workspace, and the post studio stays one click away', async ({ page }) => {
  await open(page)
  await page.getByLabel('Selected workspace').selectOption('workspace-2')
  await expect(page.getByText('Here is what is happening in Second workspace.')).toBeVisible()
  await page.goto('/home')
  await expect(page).toHaveURL(/workspace=workspace-2&view=overview/)
  await page.getByRole('link', { name: 'Post studio' }).click()
  await expect(page).toHaveURL(/\/studio$/)
  await page.getByRole('button', { name: 'Team workspace', exact: true }).click()
  await expect(page).toHaveURL(/\/home\?/)
})

test('someone without a workspace can create one or write a post', async ({ page }) => {
  await open(page, { none: true })
  await expect(page.getByRole('button', { name: 'Create your first workspace' })).toBeVisible()
  await page.getByRole('link', { name: 'Write a post instead' }).click()
  await expect(page).toHaveURL(/\/studio$/)
})
