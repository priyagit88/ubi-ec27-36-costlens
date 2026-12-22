import { motion, stagger, useAnimate } from 'motion/react'
import { useEffect } from 'react'
import { motionAllowed } from './cn'

// Text generate effect, from Aceternity UI (ui.aceternity.com/components/text-generate-effect), ported
// to JS: the words fade in from a blur one after another. Screen readers (and tests) get the plain text.
export function TextGenerate({ text, className = '' }) {
  const [scope, animate] = useAnimate()
  const animated = motionAllowed()
  const words = text.split(' ')

  useEffect(() => {
    if (!animated || !scope.current) return
    animate('span', { opacity: 1, filter: 'blur(0px)' }, { duration: 0.35, delay: stagger(0.035) })
  }, [text, animated, animate, scope])

  if (!animated) return <p className={className}>{text}</p>
  return (
    <p className={className}>
      <span className="visually-hidden">{text}</span>
      <span ref={scope} aria-hidden="true">
        {words.map((word, i) => (
          <motion.span key={`${word}-${i}`} style={{ opacity: 0, filter: 'blur(8px)' }}>
            {word}{' '}
          </motion.span>
        ))}
      </span>
    </p>
  )
}
