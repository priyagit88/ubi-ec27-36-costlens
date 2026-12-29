// Runs before every test file (vite.config.ts → test.setupFiles).
import '@testing-library/jest-dom/vitest' // adds toBeInTheDocument(), toBeDisabled(), …
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

afterEach(() => {
  cleanup() // remove what the test rendered
  vi.unstubAllGlobals() // undo a faked fetch()
  vi.useRealTimers()
  sessionStorage.clear() // forget a saved login token
})

// jsdom has no ResizeObserver; Recharts' ResponsiveContainer needs one. The charts then render at
// size 0, which is fine: tests check the text, tables and buttons around them, not the drawing.
class NoResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal('ResizeObserver', NoResizeObserver)

// jsdom has no pointer capture, which ResizeHandle uses while dragging.
Element.prototype.setPointerCapture ??= () => {}
Element.prototype.hasPointerCapture ??= () => false
