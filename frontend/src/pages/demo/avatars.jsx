import { Bot, ChartColumn, Handshake, Headset, Languages, Megaphone, Package, Wrench } from 'lucide-react'

const LOOKS = [
  [/support|help-?desk|ticket/, Headset, '#ffd2a8', '#7a3d06'],
  [/eng|dev|tech|incident/, Wrench, '#cfe0ff', '#1f3f86'],
  [/local|transl/, Languages, '#d9ccfb', '#4a2a96'],
  [/sales|account|lead/, Handshake, '#f9cfe0', '#8a1f4f'],
  [/analy|data|kpi/, ChartColumn, '#c4ecdc', '#0f5a41'],
  [/market|brand|launch/, Megaphone, '#f6e0a3', '#6b4a00'],
  [/product/, Package, '#c7e8ef', '#14505e'],
]
const PEOPLE = [['#ffb9b4', '#7d1f1a'], ['#b7e3f4', '#124e66'], ['#e3c6f3', '#5b1f80'], ['#ffd9a0', '#6b3a05'], ['#c9e8c3', '#235a1b']]

export function AgentAvatar({ handle = '', size = 28 }) {
  const [, Icon, background, color] = LOOKS.find(([pattern]) => pattern.test(handle)) || [null, Bot, '#e2e3e8', '#3d3e45']
  return <span className="honne-agent-avatar" aria-hidden="true" style={{ width: size, height: size, borderRadius: size * 0.32, background, color }}><Icon size={size * 0.58} strokeWidth={2} /></span>
}

export function PersonAvatar({ name = '?', id = name, size = 28 }) {
  const [background, color] = PEOPLE[[...String(id)].reduce((sum, letter) => (sum * 31 + letter.charCodeAt(0)) % 9973, 7) % PEOPLE.length]
  return <span className="honne-person-avatar" aria-hidden="true" title={name} style={{ width: size, height: size, fontSize: size * 0.42, background, color }}>{(name[0] || '?').toUpperCase()}</span>
}
