import { test, expect, type Page } from '@playwright/test'
import { fixture } from './fixtures'
import { layoutDiagram, readDiagram, wrap } from '../../src/pages/demo/diagramLayout.js'

const at = '2026-12-09T09:00:00Z'
const answered = (handle: string, name: string, content: string) => ({ event: 'colleague_answered', handle, name, task: `Task for ${name}`, content, note: null, sources: [{ document_id: `doc-${handle}`, title: `notes_${handle}` }], tokens: 10, duration_ms: 900 })
const flow = { title: 'Unknown app', nodes: [{ id: 'a', label: 'Request arrives' }, { id: 'b', label: 'Same workspace?', kind: 'decision' }, { id: 'c', label: 'Stored', kind: 'result' }, { id: 'd', label: 'Error 400', kind: 'problem' }], edges: [{ from: 'a', to: 'b' }, { from: 'b', to: 'c', label: 'Yes' }, { from: 'b', to: 'd', label: 'No' }, { from: 'd', to: 'a', label: 'Retry' }] }

async function chat(page: Page, reply: object) {
  const data = fixture()
  await page.addInitScript(user => localStorage.setItem('user_id', user), data.workspace.user_id)
  const messages = [
    { id: 'm1', role: 'user', employee_id: data.workspace.user_id, status: 'ok', content: 'Prepare the call', output_kind: 'answer', steps: [], sources: [], created_at: at },
    { id: 'm2', role: 'assistant', agent_handle: 'chief', status: 'ok', output_kind: 'answer', content: 'The brief', steps: [], sources: [], created_at: at, ...reply },
  ]
  await page.route(url => url.pathname === '/api/workspaces' || url.pathname.startsWith('/api/workspaces/'), route => {
    const tail = new URL(route.request().url()).pathname.replace(/^\/api\/workspaces\/?/, '').split('/').filter(Boolean)
    const room = { id: 'chat-1', title: 'Call', scope: 'personal', teams: [], updated_at: at }
    const body = !tail.length ? [data.workspace] : tail.length === 1 ? data.workspace
      : tail[1] === 'knowledge' ? { sources: [], documents: [] }
      : tail[1] === 'tools' ? { tools: [], google_docs: {} }
      : tail[1] === 'agents' ? data.agents
      : tail[1] === 'conversations' ? (tail[2] ? { ...room, messages } : [room]) : []
    return route.fulfill({ json: body })
  })
  await page.goto(`/demo?workspace=${data.workspace.id}&view=chat&conversation=chat-1&mode=personal`)
}

test('each agent that helped can be opened to see its part', async ({ page }) => {
  await chat(page, { steps: [
    { event: 'colleague_started', handle: 'support', name: 'Support', task: 'Task for Support' },
    { event: 'colleague_started', handle: 'sales', name: 'Sales', task: 'Task for Sales' },
    answered('support', 'Support', 'Three tickets are open.'),
    { event: 'colleague_failed', handle: 'sales', name: 'Sales', task: 'Task for Sales', error_code: 'agent_execution_failed' },
  ] })
  const team = page.getByRole('region', { name: 'Agents that helped' })
  await expect(team.getByText('Worked with 1 agent', { exact: true })).toBeVisible()
  await expect(team.getByText('Could not answer')).toBeVisible()
  await expect(team.getByText('Three tickets are open.')).toBeHidden()
  await team.getByText('Support', { exact: true }).click()
  await expect(team.getByText('Three tickets are open.')).toBeVisible()
  await expect(team.locator('.honne-source-chips')).toContainText('notes_support')
})

test('while the lead waits, it shows who is still working', async ({ page }) => {
  await chat(page, { status: 'running', content: '', steps: [
    { event: 'colleague_started', handle: 'support', name: 'Support', task: 'Task for Support' },
    { event: 'colleague_started', handle: 'sales', name: 'Sales', task: 'Task for Sales' },
    answered('support', 'Support', 'Three tickets are open.'),
  ] })
  const team = page.getByRole('region', { name: 'Agents that helped' })
  await expect(team.getByText('Asking 2 agents')).toBeVisible()
  await expect(team.getByRole('status')).toHaveText('Working…')
})

test('a drawing appears in the chat and can be downloaded', async ({ page }) => {
  await chat(page, { output_kind: 'diagram', content: `The check is new.\n\n\`\`\`json\n${JSON.stringify(flow)}\n\`\`\`` })
  await expect(page.getByRole('img', { name: /Unknown app: Request arrives/ })).toBeVisible()
  await expect(page.getByText('The check is new.')).toBeVisible()
  await expect(page.getByText('"nodes"')).toHaveCount(0)
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download', exact: true }).click()
  expect((await download).suggestedFilename()).toBe('unknown-app.svg')
})

test('a drawing that cannot be read falls back to the text', async ({ page }) => {
  await chat(page, { output_kind: 'diagram', content: 'The sources do not describe this process.' })
  await expect(page.getByText('The sources do not describe this process.')).toBeVisible()
  await expect(page.locator('.honne-diagram')).toHaveCount(0)
})

test('the layout keeps boxes apart, and loops do not break it', () => {
  const { boxes, lines, width, height } = layoutDiagram(readDiagram(flow)!)
  const box = Object.fromEntries(boxes.map((item: any) => [item.id, item]))
  expect(box.a.y).toBeLessThan(box.b.y)
  expect(box.b.y).toBeLessThan(box.c.y)
  expect(box.c.y).toBe(box.d.y)
  for (const one of boxes) {
    expect(one.x + one.width).toBeLessThanOrEqual(width)
    expect(one.y + one.height).toBeLessThanOrEqual(height)
    for (const two of boxes) if (one !== two) expect(one.x + one.width <= two.x || two.x + two.width <= one.x || one.y + one.height <= two.y || two.y + two.height <= one.y).toBe(true)
  }
  expect(lines).toHaveLength(4)
  // A line that skips a row goes around the box in between.
  const skip = layoutDiagram({ nodes: ['a', 'b', 'c'].map(id => ({ id, label: id })), edges: [{ from: 'a', to: 'b' }, { from: 'b', to: 'c' }, { from: 'a', to: 'c' }] })
  const middle = skip.boxes.find((item: any) => item.id === 'b')
  const straight = Number(/ V[\d.]+/.exec(skip.lines[2].path) && /([\d.]+),[\d.]+ V/.exec(skip.lines[2].path)![1])
  expect(straight < middle.x || straight > middle.x + middle.width).toBe(true)
  expect(readDiagram({ steps: ['One', 'Two'] })!.edges).toEqual([{ from: '0', to: '1' }])
  expect(readDiagram({ nodes: flow.nodes, edges: [{ from: 'a', to: 'missing' }] })).toBeNull()
  expect(wrap('one two three four five six seven eight nine ten eleven twelve', 10, 2)).toHaveLength(2)
})
