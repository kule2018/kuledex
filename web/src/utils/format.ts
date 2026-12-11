export function formatNumber(value: number): string {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`
  return String(value)
}

export function formatMoney(value: number): string {
  return `¥${value.toFixed(2)}`
}

export function formatTime(value: string): string {
  return value ? value.replace('T', ' ').slice(0, 19) : '-'
}

export function percent(used: number, limit: number): number {
  if (limit <= 0) return 0
  return Math.min(100, Math.round((used / limit) * 1000) / 10)
}
