import { useLayoutEffect, useRef, useState } from 'react'

// Segmented switch with a sliding pill ("glider" radio tabs by Pradeepsaranbishnoi on Uiverse.io, MIT),
// rebuilt as buttons with aria-pressed so screen readers and tests see ordinary toggle buttons.
// options: [{ value, label }]
export function Segmented({ options, value, onChange, label, disabled = false, className = '' }) {
  const groupRef = useRef(null)
  const [glider, setGlider] = useState(null)

  useLayoutEffect(() => {
    const group = groupRef.current
    if (!group) return undefined
    const place = () => {
      const active = group.querySelector('[aria-pressed="true"]')
      setGlider(active ? { left: active.offsetLeft, width: active.offsetWidth } : null)
    }
    place()
    if (typeof ResizeObserver !== 'function') return undefined
    const observer = new ResizeObserver(place)
    observer.observe(group)
    return () => observer.disconnect()
  }, [value, options])

  return (
    <div ref={groupRef} className={`segmented ${className}`} role="group" aria-label={label}>
      {glider && glider.width > 0 && (
        <span className="segmented__glider" aria-hidden="true"
          style={{ transform: `translateX(${glider.left}px)`, width: glider.width }} />
      )}
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} disabled={disabled}
          onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  )
}
