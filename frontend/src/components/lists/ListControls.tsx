import { useEffect, useState } from 'react'

// Shared pieces of the list pages (Costs, Anomalies; decisions.md D-047): dropdown filter, search box, pager.

export const FIELD = 'input'

export function FilterSelect({ label, value, options, format, onChange, allLabel = 'All' }: {
  label: string
  value: string | undefined
  options: string[]
  format?: (v: string) => string
  onChange: (v: string) => void
  allLabel?: string
}) {
  return (
    <label className="field">
      {label}
      <select value={value ?? ''} onChange={(e) => onChange(e.target.value)} className={FIELD}>
        {allLabel && <option value="">{allLabel}</option>}
        {options.map((o) => <option key={o} value={o}>{format ? format(o) : o}</option>)}
      </select>
    </label>
  )
}

const SEARCH_DELAY_MS = 300

// Text search that waits until the user stops typing, so the API isn't called on every key press.
export function SearchBox({ label, placeholder, value, onSearch }: {
  label: string
  placeholder: string
  value: string
  onSearch: (q: string) => void
}) {
  const [draft, setDraft] = useState(value)
  const [sent, setSent] = useState(value)
  // The value changed from outside (e.g. "Reset filters"): show it instead of the old draft.
  if (value !== sent) {
    setSent(value)
    setDraft(value)
  }

  useEffect(() => {
    if (draft === sent) return
    const timer = setTimeout(() => {
      setSent(draft)
      onSearch(draft.trim())
    }, SEARCH_DELAY_MS)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only a new draft should restart the timer
  }, [draft])

  return (
    <label className="field field--search">
      {label}
      <input type="search" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={placeholder}
        maxLength={100} className={FIELD} />
    </label>
  )
}

// "Showing 51–100 of 312" + Previous / Next. Hidden when everything fits on one page.
export function Pager({ total, limit, offset, onOffset }: {
  total: number
  limit: number
  offset: number
  onOffset: (offset: number) => void
}) {
  if (total <= limit && offset === 0) return null
  const last = Math.min(offset + limit, total)
  const button = 'btn'
  return (
    <nav aria-label="Pages" className="pager">
      <span>
        Showing {total === 0 ? 0 : offset + 1}–{last} of {total.toLocaleString('en-US')}
      </span>
      <span>
        <button type="button" className={button} disabled={offset === 0}
          onClick={() => onOffset(Math.max(0, offset - limit))}>← Previous</button>
        <button type="button" className={button} disabled={last >= total}
          onClick={() => onOffset(offset + limit)}>Next →</button>
      </span>
    </nav>
  )
}
