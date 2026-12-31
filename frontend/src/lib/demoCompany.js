// The sample company (backend/demo). Only the demo build sets this flag; its
// API is a separate app that lets you choose a person instead of signing in.
export const IS_DEMO_COMPANY = import.meta.env.VITE_DEMO_COMPANY === 'true'

const DRAFT = 'honne-demo-draft'
const STEP = 'honne-demo-step'

export function readDemoDraft() {
  try { return JSON.parse(sessionStorage.getItem(DRAFT)) || {} } catch { return {} }
}
export const saveDemoDraft = draft => sessionStorage.setItem(DRAFT, JSON.stringify(draft))
export const clearDemoDraft = () => sessionStorage.removeItem(DRAFT)

export const readDemoStep = () => Number(sessionStorage.getItem(STEP)) || 0
export const saveDemoStep = index => sessionStorage.setItem(STEP, String(index))
