import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { cn } from './cn'

// Stateful button, from Aceternity UI (ui.aceternity.com/components/stateful-button), ported to JS and
// reworked to follow the real request: a spinner while `onClick`'s promise runs, a tick when it succeeds.
// The label never changes, so the button keeps its accessible name.
export function StatefulButton({ onClick, children, className, disabled, busy = false, ...props }) {
  const [state, setState] = useState('idle')
  const mounted = useRef(true)
  useEffect(() => () => { mounted.current = false }, [])

  async function handleClick(event) {
    setState('loading')
    try {
      await onClick?.(event)
      if (!mounted.current) return
      setState('done')
      setTimeout(() => mounted.current && setState('idle'), 1600)
    } catch {
      // The caller shows its own error message; the button just goes back to normal.
      if (mounted.current) setState('idle')
    }
  }

  const loading = busy || state === 'loading'
  return (
    <button
      type="button"
      {...props}
      disabled={disabled || loading}
      aria-busy={loading}
      onClick={handleClick}
      className={cn('btn btn--primary btn--stateful', className)}
    >
      <AnimatePresence initial={false} mode="popLayout">
        {loading && (
          <motion.svg key="spin" className="btn__icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="2" strokeLinecap="round" aria-hidden="true"
            initial={{ scale: 0, opacity: 0 }} animate={{ scale: 1, opacity: 1, rotate: 360 }} exit={{ scale: 0, opacity: 0 }}
            transition={{ rotate: { duration: 0.8, repeat: Infinity, ease: 'linear' }, default: { duration: 0.15 } }}>
            <path d="M12 3a9 9 0 1 0 9 9" />
          </motion.svg>
        )}
        {!loading && state === 'done' && (
          <motion.svg key="done" className="btn__icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
            initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0 }} transition={{ duration: 0.18 }}>
            <path d="M5 12.5l4.5 4.5L19 7.5" />
          </motion.svg>
        )}
      </AnimatePresence>
      <span>{children}</span>
    </button>
  )
}
