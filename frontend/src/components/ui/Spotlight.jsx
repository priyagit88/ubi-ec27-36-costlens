import { motion } from 'motion/react'

// Spotlight, from Aceternity UI (ui.aceternity.com/components/spotlight-new), ported to JS: two soft
// beams that drift slowly from the top corners. Tinted for a light page.
const FIRST = 'radial-gradient(68.54% 68.72% at 55.02% 31.46%, hsla(30, 30%, 55%, .12) 0, hsla(30, 30%, 50%, .04) 50%, hsla(30, 30%, 45%, 0) 80%)'
const SECOND = 'radial-gradient(50% 50% at 50% 50%, hsla(35, 40%, 60%, .08) 0, hsla(35, 40%, 55%, .02) 80%, transparent 100%)'
const THIRD = 'radial-gradient(50% 50% at 50% 50%, hsla(25, 20%, 55%, .06) 0, hsla(25, 20%, 50%, .02) 80%, transparent 100%)'

function Beam({ side, xOffset, duration }) {
  const rotate = side === 'left' ? -45 : 45
  const origin = side === 'left' ? 'origin-top-left' : 'origin-top-right'
  const edge = side === 'left' ? 'left-0' : 'right-0'
  return (
    <motion.div
      animate={{ x: [0, xOffset, 0] }}
      transition={{ duration, repeat: Infinity, repeatType: 'reverse', ease: 'easeInOut' }}
      className={`pointer-events-none absolute top-0 ${edge} h-screen w-screen`}
    >
      <div style={{ transform: `translateY(-350px) rotate(${rotate}deg)`, background: FIRST, width: 560, height: 1380 }}
        className={`absolute top-0 ${edge}`} />
      <div style={{ transform: `rotate(${rotate}deg) translate(${side === 'left' ? '5%' : '-5%'}, -50%)`, background: SECOND, width: 240, height: 1380 }}
        className={`absolute top-0 ${edge} ${origin}`} />
      <div style={{ transform: `rotate(${rotate}deg) translate(${side === 'left' ? '-180%' : '180%'}, -70%)`, background: THIRD, width: 240, height: 1380 }}
        className={`absolute top-0 ${edge} ${origin}`} />
    </motion.div>
  )
}

export function Spotlight({ duration = 7, xOffset = 100 }) {
  return (
    <motion.div aria-hidden="true" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 1.5 }}
      className="pointer-events-none fixed inset-0 overflow-hidden">
      <Beam side="left" xOffset={xOffset} duration={duration} />
      <Beam side="right" xOffset={-xOffset} duration={duration} />
    </motion.div>
  )
}
