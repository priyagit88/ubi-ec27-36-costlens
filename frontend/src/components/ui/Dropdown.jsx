import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useId, useRef, useState } from 'react'
import { Chevron } from './DateRangePicker'
import { cn } from './cn'
import { usePopover } from './usePopover'

// Pill filter with an iOS-style menu: "Provider  All ⌄" opens a rounded list with a check on the choice.
// Keyboard: ↑/↓ move, Enter or Space picks, Escape closes; the menu is a proper listbox for screen readers.
export function Dropdown({ label, value, options, onChange, placeholder = 'All' }) {
  const { open, setOpen, ref, triggerRef } = usePopover()
  const [active, setActive] = useState(0)
  const listRef = useRef(null)
  const uid = useId()
  const current = options.find((o) => o.value === value)
  const isSet = Boolean(value) && options[0]?.value !== value

  // Opening highlights the current choice; the effect below only moves focus into the list (a DOM change).
  function openMenu() {
    setActive(Math.max(0, options.findIndex((o) => o.value === value)))
    setOpen(true)
  }

  useEffect(() => {
    if (open) listRef.current?.focus()
  }, [open])

  useEffect(() => {
    listRef.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView?.({ block: 'nearest' })
  }, [active])

  function choose(o) {
    onChange(o.value)
    setOpen(false)
    triggerRef.current?.focus()
  }

  function onKeyDown(e) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => Math.min(options.length - 1, a + 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => Math.max(0, a - 1))
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      if (options[active]) choose(options[active])
    } else if (e.key === 'Tab') {
      setOpen(false)
    }
  }

  return (
    <div className="popover-anchor" ref={ref}>
      <button
        ref={triggerRef}
        type="button"
        className={cn('pill-select', isSet && 'is-set')}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`${label}: ${current?.label ?? placeholder}`}
        onClick={() => (open ? setOpen(false) : openMenu())}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' && !open) {
            e.preventDefault()
            openMenu()
          }
        }}
      >
        <span className="pill-select__label">{label}</span>
        <span className="pill-select__value">{current?.label ?? placeholder}</span>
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
          <motion.ul
            key="panel"
            ref={listRef}
            role="listbox"
            aria-label={label}
            tabIndex={-1}
            aria-activedescendant={`${uid}-opt-${active}`}
            className="popover menu-list"
            onKeyDown={onKeyDown}
            initial={{ opacity: 0, y: -6, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={{ duration: 0.14, ease: [0.2, 0.8, 0.2, 1] }}
          >
            {options.map((o, i) => (
              <li
                key={o.value}
                id={`${uid}-opt-${i}`}
                data-index={i}
                role="option"
                aria-selected={o.value === value}
                className={cn('menu-list__item', i === active && 'is-active')}
                onMouseEnter={() => setActive(i)}
                onClick={() => choose(o)}
              >
                <span>{o.label}</span>
                {o.value === value && (
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6"
                    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
                )}
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  )
}
