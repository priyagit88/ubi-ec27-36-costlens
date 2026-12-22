// Number and label formatting shared by the pages.

export const ROLE_LABELS = {
  admin: 'Admin',
  finops: 'FinOps analyst',
  team_lead: 'Team lead',
  viewer: 'Viewer',
}

const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
const usdCompact = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  notation: 'compact',
  maximumFractionDigits: 1,
})

// $12,345 - for tooltips, tables and KPI tiles.
export const money = (value) => usd.format(value)

// $1.23 - for anomaly amounts, which are often only a few dollars (whole dollars would show "$1 vs $0").
const usdCents = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2 })
export const moneyCents = (value) => usdCents.format(value)

// $12.3K - for axis ticks and bar-end labels, where space is short.
export const moneyCompact = (value) => usdCompact.format(value)

// "2026-12-06T07:27:24Z" -> "Dec 6, 07:27" in the browser's time zone (a moment in time, not a calendar day).
export function dateTime(iso) {
  return new Date(iso).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

// 0.927 -> "93%"
export const percent = (ratio) => `${Math.round(ratio * 100)}%`

// "2026-11-01" -> "Nov 2026" (calendar month, no timezone shift).
export function monthName(isoDay) {
  const [year, month] = isoDay.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, 1)).toLocaleDateString('en-US', {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

// "2026-09-01" -> "Sep 1" (the date is read as a calendar day, so no timezone shift).
export function shortDate(isoDay) {
  const [year, month, day] = isoDay.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day)).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  })
}

const PROVIDER_NAMES = {
  aws: 'AWS',
  azure: 'Azure',
  gcp: 'Google Cloud',
  oracle: 'Oracle Cloud',
  alibaba: 'Alibaba Cloud',
  ibm: 'IBM Cloud',
}
export const providerName = (id) => PROVIDER_NAMES[id] ?? id

// Team ids are kebab-case ("data-platform"); "untagged" is spend without a team tag.
export function teamName(id) {
  if (id === 'untagged') return 'Untagged'
  return id
    .split('-')
    .map((word) => (word === 'ml' ? 'ML' : word.charAt(0).toUpperCase() + word.slice(1)))
    .join(' ')
}
