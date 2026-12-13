import type { ReactNode } from 'react'

// The three non-data states every view shares (Step F.3, decisions.md D-049): loading, error with Retry,
// and empty. One look everywhere, so a reviewer (and a user) always knows what the screen is doing.

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return (
    <div role="status" className="loading">
      <span>{label}</span>
      <span aria-hidden="true" className="skeleton" />
      <span aria-hidden="true" className="skeleton" />
      <span aria-hidden="true" className="skeleton" />
    </div>
  )
}

export function ErrorBox({ title, message, onRetry }: { title: string; message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="alert">
      <span><span className="strong">{title}:</span> {message}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn">
          Retry
        </button>
      )}
    </div>
  )
}

// "Nothing to show" + an optional way out (usually "Clear filters").
export function EmptyState({ message, hint, action }: { message: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <p className="strong">{message}</p>
      {hint && <p className="muted">{hint}</p>}
      {action && <div className="empty__action">{action}</div>}
    </div>
  )
}

// Button used as the EmptyState action.
export function ClearFiltersButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="btn">
      Clear filters
    </button>
  )
}
