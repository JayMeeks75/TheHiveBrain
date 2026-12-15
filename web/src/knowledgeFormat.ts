export const MB = 1024 * 1024

export function bytes(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let amount = value
  let unit = 0
  while (Math.abs(amount) >= 1024 && unit < units.length - 1) { amount /= 1024; unit++ }
  return (unit === 0 ? String(amount) : amount.toFixed(amount >= 10 ? 0 : 1)) + ' ' + units[unit]
}

export const percent = (value: number | null | undefined) =>
  value === null || value === undefined ? '—' : Math.round(value * 100) + '%'

export function age(days: number | null | undefined): string {
  if (days === null || days === undefined) return '—'
  if (days < 1 / 24) return 'under 1 h'
  if (days < 1) return Math.round(days * 24) + ' h'
  return Math.round(days) + ' d'
}

export const when = (epoch: number | null | undefined) =>
  epoch ? new Date(epoch * 1000).toLocaleString() : '—'

/** SVG polyline points for a series scaled to the box; values are clamped to 0..1. */
export function sparkline(values: number[], width = 120, height = 28): string {
  if (!values.length) return ''
  const step = values.length > 1 ? width / (values.length - 1) : 0
  return values.map((value, index) => {
    const clamped = Math.min(1, Math.max(0, value))
    return `${+(index * step).toFixed(1)},${+(height - clamped * height).toFixed(1)}`
  }).join(' ')
}

export const jobActions: Record<string, string[]> = {
  proposed: ['approve', 'reject'], approved: ['reject', 'cancel'], dispatched: ['pause', 'cancel'],
  paused: ['resume', 'cancel'], verifying: ['cancel'], review: ['cancel'], failed: ['retry'], cancelled: ['retry'],
}

export const gapLabels: Record<string, string> = {
  missing_document: 'Missing required document', stale_document: 'Outdated document',
  insufficient_depth: 'Too few matching resources', no_authoritative_source: 'No authoritative source indexed',
  sources_failed: 'All sources failed', awaiting_review: 'Awaiting manual review',
}

/** Coverage band used for colour and wording. */
export const band = (value: number) => value >= 0.999 ? 'complete' : value >= 0.6 ? 'partial' : value > 0 ? 'thin' : 'none'
