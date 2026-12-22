import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

// Joins class names and lets a later Tailwind class override an earlier one (the helper Aceternity UI
// components expect as `cn`).
export function cn(...inputs) {
  return twMerge(clsx(inputs))
}

// True when animations should run: a real browser that hasn't asked for reduced motion.
// jsdom has no matchMedia, so tests always see the final state.
export function motionAllowed() {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
}
