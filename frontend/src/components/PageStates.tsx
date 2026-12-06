import type { ReactNode } from 'react'

// The three non-data states every view shares (Step F.3, decisions.md D-049): loading, error with Retry,
// and empty. One look everywhere, so a reviewer (and a user) always knows what the screen is doing.

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return (
    <p role="status" className="flex items-center justify-center gap-3 py-20 text-sm text-slate-500">
      <span aria-hidden="true"
        className="size-4 animate-spin rounded-full border-2 border-slate-300 border-t-teal-700" />
      {label}
    </p>
  )
}

export function ErrorBox({ title, message, onRetry }: { title: string; message: string; onRetry?: () => void }) {
  return (
    <div role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <span><span className="font-medium">{title}:</span> {message}</span>
      {onRetry && (
        <button type="button" onClick={onRetry}
          className="rounded-lg border border-red-300 bg-white px-3 py-1 font-medium text-red-800 hover:bg-red-100">
          Retry
        </button>
      )}
    </div>
  )
}

// "Nothing to show" + an optional way out (usually "Clear filters").
export function EmptyState({ message, hint, action }: { message: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="px-5 py-16 text-center text-sm">
      <p className="font-medium text-slate-700">{message}</p>
      {hint && <p className="mt-1 text-slate-500">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

// Button used as the EmptyState action.
export function ClearFiltersButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick}
      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-100">
      Clear filters
    </button>
  )
}
