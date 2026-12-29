import { motion } from 'motion/react'

// Three bouncing dots: LoaderOne from Aceternity UI (ui.aceternity.com/components/loader), ported to JS.
export function DotsLoader({ label }) {
  const transition = (i) => ({ duration: 1, repeat: Infinity, repeatType: 'loop', delay: i * 0.2, ease: 'easeInOut' })
  return (
    <div role="status" className="dots-loader">
      <span className="dots-loader__dots" aria-hidden="true">
        {[0, 1, 2].map((i) => (
          <motion.span key={i} className="dots-loader__dot" animate={{ y: [0, 8, 0] }} transition={transition(i)} />
        ))}
      </span>
      {label && <span>{label}</span>}
    </div>
  )
}

// Pulsing placeholder rows while a page loads (skeleton loader by Deri-Kurniawan on Uiverse.io, MIT).
export function Skeleton({ rows = 3, label = 'Loading' }) {
  return (
    <div role="status" aria-label={label} className="skeleton-block">
      {Array.from({ length: rows }, (_, i) => (
        <span key={i} aria-hidden="true" className="skeleton" style={{ width: `${100 - i * 14}%` }} />
      ))}
    </div>
  )
}
