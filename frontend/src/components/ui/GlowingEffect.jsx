import { animate } from 'motion/react'
import { memo, useCallback, useEffect, useRef } from 'react'
import { cn } from './cn'

// Glowing effect, from Aceternity UI (ui.aceternity.com/components/glowing-effect), ported to JS.
// A thin gradient border that follows the pointer around a card. Colours changed to the app's palette.
// Put it inside a `position: relative` element with a border radius.
const GRADIENT = `repeating-conic-gradient(from 236.84deg at 50% 50%, #8b6a4e 0%, #c9a882 calc(50% / 5), #8b6a4e calc(100% / 5))`

export const GlowingEffect = memo(function GlowingEffect({
  blur = 0,
  inactiveZone = 0.6,
  proximity = 48,
  spread = 32,
  movementDuration = 1.6,
  borderWidth = 1.5,
  className,
}) {
  const containerRef = useRef(null)
  const lastPosition = useRef({ x: 0, y: 0 })
  const frame = useRef(0)

  const handleMove = useCallback(
    (e) => {
      if (!containerRef.current) return
      if (frame.current) cancelAnimationFrame(frame.current)
      frame.current = requestAnimationFrame(() => {
        const element = containerRef.current
        if (!element) return
        const { left, top, width, height } = element.getBoundingClientRect()
        const mouseX = e?.x ?? lastPosition.current.x
        const mouseY = e?.y ?? lastPosition.current.y
        if (e) lastPosition.current = { x: mouseX, y: mouseY }

        const center = [left + width * 0.5, top + height * 0.5]
        const distance = Math.hypot(mouseX - center[0], mouseY - center[1])
        if (distance < 0.5 * Math.min(width, height) * inactiveZone) {
          element.style.setProperty('--active', '0')
          return
        }
        const isActive = mouseX > left - proximity && mouseX < left + width + proximity
          && mouseY > top - proximity && mouseY < top + height + proximity
        element.style.setProperty('--active', isActive ? '1' : '0')
        if (!isActive) return

        const currentAngle = parseFloat(element.style.getPropertyValue('--start')) || 0
        const targetAngle = (180 * Math.atan2(mouseY - center[1], mouseX - center[0])) / Math.PI + 90
        const angleDiff = ((targetAngle - currentAngle + 180) % 360) - 180
        animate(currentAngle, currentAngle + angleDiff, {
          duration: movementDuration,
          ease: [0.16, 1, 0.3, 1],
          onUpdate: (value) => element.style.setProperty('--start', String(value)),
        })
      })
    },
    [inactiveZone, proximity, movementDuration],
  )

  useEffect(() => {
    if (typeof window.matchMedia !== 'function' || window.matchMedia('(pointer: coarse)').matches) return
    const onScroll = () => handleMove()
    const onPointer = (e) => handleMove(e)
    window.addEventListener('scroll', onScroll, { passive: true })
    document.body.addEventListener('pointermove', onPointer, { passive: true })
    return () => {
      if (frame.current) cancelAnimationFrame(frame.current)
      window.removeEventListener('scroll', onScroll)
      document.body.removeEventListener('pointermove', onPointer)
    }
  }, [handleMove])

  return (
    <div
      ref={containerRef}
      aria-hidden="true"
      style={{
        '--blur': `${blur}px`,
        '--spread': spread,
        '--start': '0',
        '--active': '0',
        '--glowingeffect-border-width': `${borderWidth}px`,
        '--gradient': GRADIENT,
      }}
      className={cn(
        'pointer-events-none absolute inset-0 rounded-[inherit] opacity-100 transition-opacity',
        blur > 0 && 'blur-[var(--blur)]',
        className,
      )}
    >
      <div
        className={cn(
          'glow rounded-[inherit]',
          'after:absolute after:inset-[calc(-1*var(--glowingeffect-border-width))] after:rounded-[inherit] after:content-[""]',
          'after:[border:var(--glowingeffect-border-width)_solid_transparent]',
          'after:[background:var(--gradient)] after:[background-attachment:fixed]',
          'after:opacity-[var(--active)] after:transition-opacity after:duration-300',
          'after:[mask-clip:padding-box,border-box] after:[mask-composite:intersect]',
          'after:[mask-image:linear-gradient(#0000,#0000),conic-gradient(from_calc((var(--start)-var(--spread))*1deg),#00000000_0deg,#fff,#00000000_calc(var(--spread)*2deg))]',
        )}
      />
    </div>
  )
})
