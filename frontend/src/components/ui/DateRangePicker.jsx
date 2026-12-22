import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { cn } from './cn'
import { usePopover } from './usePopover'

// iOS-style date range picker: one pill button, a popover with quick presets and a month calendar.
// Dates are ISO strings (YYYY-MM-DD) handled in UTC so a time zone never shifts a day.

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December']
const WEEKDAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S']

const pad = (n) => String(n).padStart(2, '0')
const iso = (y, m, d) => `${y}-${pad(m + 1)}-${pad(d)}`
const parts = (s) => {
  const [y, m, d] = s.split('-').map(Number)
  return { y, m: m - 1, d }
}
function addDays(s, n) {
  const { y, m, d } = parts(s)
  const t = new Date(Date.UTC(y, m, d + n))
  return iso(t.getUTCFullYear(), t.getUTCMonth(), t.getUTCDate())
}
// Month the calendar opens on when there is no range and no data yet (read once, not on every render).
const NOW = new Date()
const THIS_MONTH = iso(NOW.getUTCFullYear(), NOW.getUTCMonth(), 1)

const short = (s) => {
  const { m, d } = parts(s)
  return `${MONTHS[m].slice(0, 3)} ${d}`
}

function label(start, end) {
  if (!start && !end) return 'All dates'
  if (start && end) return start === end ? short(start) : `${short(start)} – ${short(end)}`
  return start ? `From ${short(start)}` : `Until ${short(end)}`
}

// Presets count back from the latest day with data (`max`), not from today, so they never land on an empty range.
function presets(max) {
  if (!max) return []
  const { y, m } = parts(max)
  const prevMonth = new Date(Date.UTC(y, m, 0))
  return [
    { label: 'All dates', start: '', end: '' },
    { label: 'Latest 7 days', start: addDays(max, -6), end: max },
    { label: 'Latest 30 days', start: addDays(max, -29), end: max },
    { label: 'Latest 90 days', start: addDays(max, -89), end: max },
    { label: MONTHS[m], start: iso(y, m, 1), end: max },
    {
      label: MONTHS[prevMonth.getUTCMonth()],
      start: iso(prevMonth.getUTCFullYear(), prevMonth.getUTCMonth(), 1),
      end: iso(prevMonth.getUTCFullYear(), prevMonth.getUTCMonth(), prevMonth.getUTCDate()),
    },
  ]
}

function Calendar({ view, setView, draft, hover, setHover, min, max, onPick }) {
  const { y, m } = view
  const first = new Date(Date.UTC(y, m, 1)).getUTCDay()
  const days = new Date(Date.UTC(y, m + 1, 0)).getUTCDate()
  const cells = [...Array(first).fill(null), ...Array.from({ length: days }, (_, i) => iso(y, m, i + 1))]
  const end = draft.end || (draft.start && hover && hover > draft.start ? hover : '')
  const step = (n) => {
    const t = new Date(Date.UTC(y, m + n, 1))
    setView({ y: t.getUTCFullYear(), m: t.getUTCMonth() })
  }
  const canBack = !min || iso(y, m, 1) > min
  const canNext = !max || iso(y, m, days) < max

  return (
    <div className="cal">
      <div className="cal__head">
        <span className="cal__title">
          {MONTHS[m]} {y}
        </span>
        <span className="cal__nav">
          <button type="button" aria-label="Previous month" disabled={!canBack} onClick={() => step(-1)}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"
              strokeLinecap="round" strokeLinejoin="round"><path d="M15 5l-7 7 7 7" /></svg>
          </button>
          <button type="button" aria-label="Next month" disabled={!canNext} onClick={() => step(1)}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"
              strokeLinecap="round" strokeLinejoin="round"><path d="M9 5l7 7-7 7" /></svg>
          </button>
        </span>
      </div>
      <div className="cal__grid" role="grid" aria-label={`${MONTHS[m]} ${y}`} onMouseLeave={() => setHover('')}>
        {WEEKDAYS.map((w, i) => (
          <span key={i} className="cal__wd" aria-hidden="true">{w}</span>
        ))}
        {cells.map((day, i) => {
          if (!day) return <span key={`e${i}`} />
          const disabled = (min && day < min) || (max && day > max)
          const isStart = day === draft.start
          const isEnd = day === end
          const inRange = draft.start && end && day > draft.start && day < end
          return (
            <span
              key={day}
              className={cn('cal__cell', inRange && 'is-in', isStart && end && 'is-from', isEnd && draft.start && 'is-to')}
            >
              <button
                type="button"
                disabled={disabled}
                aria-pressed={isStart || isEnd}
                aria-label={`${MONTHS[parts(day).m]} ${parts(day).d}, ${parts(day).y}`}
                className={cn('cal__day', (isStart || isEnd) && 'is-picked')}
                onMouseEnter={() => setHover(day)}
                onClick={() => onPick(day)}
              >
                {parts(day).d}
              </button>
            </span>
          )
        })}
      </div>
    </div>
  )
}

export function DateRangePicker({ start = '', end = '', min, max, onChange }) {
  const { open, setOpen, ref, triggerRef } = usePopover()
  const [draft, setDraft] = useState({ start, end })
  const [hover, setHover] = useState('')
  const anchor = end || start || max || THIS_MONTH
  const [view, setView] = useState(() => ({ y: parts(anchor).y, m: parts(anchor).m }))
  const active = Boolean(start || end)

  function toggle() {
    if (!open) {
      setDraft({ start, end })
      setView({ y: parts(anchor).y, m: parts(anchor).m })
    }
    setOpen(!open)
  }

  function commit(s, e) {
    onChange(s, e)
    setOpen(false)
  }

  function pick(day) {
    if (!draft.start || draft.end || day < draft.start) {
      setDraft({ start: day, end: '' })
    } else {
      commit(draft.start, day)
    }
  }

  return (
    <div className="popover-anchor" ref={ref}>
      <button
        ref={triggerRef}
        type="button"
        className={cn('pill-select', active && 'is-set')}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={toggle}
      >
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
          strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="3.5" y="5" width="17" height="15.5" rx="3" /><path d="M3.5 10h17M8 3v4M16 3v4" />
        </svg>
        <span className="pill-select__value">{label(start, end)}</span>
        <Chevron />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            key="backdrop"
            className="sheet-backdrop"
            aria-hidden="true"
            onClick={() => setOpen(false)}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          />
        )}
        {open && (
          <motion.div
            key="panel"
            role="dialog"
            aria-label="Choose dates"
            className="popover popover--dates"
            initial={{ opacity: 0, y: -6, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={{ duration: 0.16, ease: [0.2, 0.8, 0.2, 1] }}
          >
            <ul className="presets">
              {presets(max).map((p) => (
                <li key={p.label}>
                  <button
                    type="button"
                    aria-pressed={p.start === start && p.end === end}
                    onClick={() => commit(p.start, p.end)}
                  >
                    {p.label}
                  </button>
                </li>
              ))}
            </ul>
            <div className="popover__main">
              <Calendar view={view} setView={setView} draft={draft} hover={hover} setHover={setHover} min={min}
                max={max} onPick={pick} />
              <p className="cal__hint">{draft.start && !draft.end ? 'Now pick the last day' : 'Pick the first day'}</p>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

export function Chevron() {
  return (
    <svg className="pill-select__chevron" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 9l6 6 6-6" />
    </svg>
  )
}
