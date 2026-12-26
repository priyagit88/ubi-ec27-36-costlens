// The bar between two side-by-side panels: drag it, or focus it and use the arrow keys, to resize the right one.
// Sizes are percentages of the parent's width, so the split still fits when the window changes (decisions.md D-064).

const STEP = 5 // one arrow key press

export function ResizeHandle({ label, value, min, max, initial, onChange }) {
  const set = (percent) => onChange(Math.round(Math.min(max, Math.max(min, percent))))

  function move(event) {
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) return // only while dragging
    const split = event.currentTarget.closest('.split').getBoundingClientRect()
    set(((split.right - event.clientX) / split.width) * 100)
  }

  function key(event) {
    const next = { ArrowLeft: value + STEP, ArrowRight: value - STEP, Home: min, End: max }[event.key]
    if (next === undefined) return
    event.preventDefault() // don't scroll the page
    set(next)
  }

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={value}
      aria-valuemin={min}
      aria-valuemax={max}
      tabIndex={0}
      title="Drag to resize. Double-click to reset."
      className="resize-handle"
      onPointerDown={(e) => {
        // Captured: the drag goes on even when the pointer leaves the narrow bar.
        e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onPointerMove={move}
      onDoubleClick={() => onChange(initial)}
      onKeyDown={key}
    />
  )
}
