export function timeLabel(value) {
  return value ? new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''
}

export function dayLabel(value) {
  if (!value) return ''
  const date = new Date(value)
  return date.toDateString() === new Date().toDateString() ? timeLabel(value) : date.toLocaleDateString([], { day: 'numeric', month: 'short' })
}
