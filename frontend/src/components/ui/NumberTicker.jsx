import { animate } from 'motion/react'
import { useEffect, useRef } from 'react'
import { motionAllowed } from './cn'

// Counts up to a number when it first appears or changes. The final text is rendered from the start,
// so without animation (tests, reduced motion) the right value is always shown.
export function NumberTicker({ value, format }) {
  const ref = useRef(null)
  const shown = useRef(0)

  useEffect(() => {
    const el = ref.current
    if (!el || !motionAllowed() || !Number.isFinite(value)) {
      shown.current = value
      return undefined
    }
    const controls = animate(shown.current, value, {
      duration: 0.9,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (v) => { el.textContent = format(v) },
      onComplete: () => { el.textContent = format(value) },
    })
    shown.current = value
    return () => controls.stop()
  }, [value, format])

  return <span ref={ref}>{format(value)}</span>
}
