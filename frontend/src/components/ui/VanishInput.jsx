import { AnimatePresence, motion } from 'motion/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { cn, motionAllowed } from './cn'

// Placeholders and vanish input, from Aceternity UI
// (ui.aceternity.com/components/placeholders-and-vanish-input), ported to JS. The placeholder cycles
// through example questions; on submit the typed text breaks into particles. `onSubmit(text)` gets the
// question. Labelled for screen readers; the animation is skipped where motion is unwanted.
export function VanishInput({ placeholders, onSubmit, label, disabled = false, minLength = 3, maxLength = 300 }) {
  const [current, setCurrent] = useState(0)
  const [value, setValue] = useState('')
  const [animating, setAnimating] = useState(false)
  const canvasRef = useRef(null)
  const inputRef = useRef(null)
  const particles = useRef([])

  useEffect(() => {
    if (placeholders.length < 2) return undefined
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') setCurrent((p) => (p + 1) % placeholders.length)
    }, 3000)
    return () => clearInterval(timer)
  }, [placeholders])

  const draw = useCallback(() => {
    const input = inputRef.current
    const canvas = canvasRef.current
    const ctx = canvas?.getContext?.('2d')
    if (!input || !ctx) return
    canvas.width = 800
    canvas.height = 800
    ctx.clearRect(0, 0, 800, 800)
    const styles = getComputedStyle(input)
    ctx.font = `${parseFloat(styles.getPropertyValue('font-size')) * 2}px ${styles.fontFamily}`
    ctx.fillStyle = '#FFF'
    ctx.fillText(value, 16, 40)
    const data = ctx.getImageData(0, 0, 800, 800).data
    const found = []
    for (let y = 0; y < 800; y++) {
      for (let x = 0; x < 800; x++) {
        const e = 4 * (y * 800 + x)
        if (data[e] !== 0 && data[e + 1] !== 0 && data[e + 2] !== 0) {
          found.push({ x, y, r: 1, color: `rgba(${data[e]}, ${data[e + 1]}, ${data[e + 2]}, ${data[e + 3]})` })
        }
      }
    }
    particles.current = found
  }, [value])

  function vanish(start) {
    const frame = (pos) => {
      requestAnimationFrame(() => {
        const next = []
        for (const p of particles.current) {
          if (p.x < pos) next.push(p)
          else if (p.r > 0) {
            p.x += Math.random() > 0.5 ? 1 : -1
            p.y += Math.random() > 0.5 ? 1 : -1
            p.r -= 0.05 * Math.random()
            next.push(p)
          }
        }
        particles.current = next
        const ctx = canvasRef.current?.getContext?.('2d')
        if (ctx) {
          ctx.clearRect(pos, 0, 800, 800)
          for (const p of particles.current) {
            if (p.x > pos) {
              ctx.beginPath()
              ctx.rect(p.x, p.y, p.r, p.r)
              ctx.fillStyle = p.color
              ctx.strokeStyle = p.color
              ctx.stroke()
            }
          }
        }
        if (particles.current.length > 0) frame(pos - 8)
        else {
          setValue('')
          setAnimating(false)
        }
      })
    }
    frame(start)
  }

  function handleSubmit(event) {
    event.preventDefault()
    const text = value.trim()
    if (text.length < minLength || disabled || animating) return
    onSubmit(text)
    if (!motionAllowed()) return
    setAnimating(true)
    draw()
    vanish(particles.current.reduce((max, p) => (p.x > max ? p.x : max), 0))
  }

  return (
    <form onSubmit={handleSubmit} className={cn('vanish', value && 'vanish--filled')}>
      <canvas ref={canvasRef} aria-hidden="true" className={cn('vanish__canvas', animating && 'is-on')} />
      <input
        ref={inputRef}
        aria-label={label}
        value={value}
        maxLength={maxLength}
        disabled={disabled}
        onChange={(e) => !animating && setValue(e.target.value)}
        className={cn('vanish__input', animating && 'is-vanishing')}
      />
      <button type="submit" aria-label="Ask" disabled={!value.trim() || disabled} className="vanish__send">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2"
          strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <motion.path d="M5 12l14 0" initial={{ strokeDasharray: '50%', strokeDashoffset: '50%' }}
            animate={{ strokeDashoffset: value ? 0 : '50%' }} transition={{ duration: 0.3, ease: 'linear' }} />
          <path d="M13 18l6 -6" />
          <path d="M13 6l6 6" />
        </svg>
      </button>
      <div className="vanish__placeholder" aria-hidden="true">
        <AnimatePresence mode="wait">
          {!value && (
            <motion.p key={current} initial={{ y: 5, opacity: 0 }} animate={{ y: 0, opacity: 1 }}
              exit={{ y: -15, opacity: 0 }} transition={{ duration: 0.3, ease: 'linear' }}>
              {placeholders[current]}
            </motion.p>
          )}
        </AnimatePresence>
      </div>
    </form>
  )
}
