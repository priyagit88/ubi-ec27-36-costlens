import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ClearFiltersButton, EmptyState, ErrorBox, Loading } from './PageStates'

describe('page states', () => {
  it('announces loading with its label', () => {
    render(<Loading label="Loading costs…" />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading costs…')
  })

  it('shows the error and calls back on Retry', async () => {
    const onRetry = vi.fn()
    render(<ErrorBox title="Couldn't load costs" message="Failed to fetch" onRetry={onRetry} />)

    expect(screen.getByRole('alert')).toHaveTextContent("Couldn't load costs: Failed to fetch")
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })

  it('has no Retry button without a callback', () => {
    render(<ErrorBox title="Oops" message="x" />)
    expect(screen.queryByRole('button', { name: 'Retry' })).not.toBeInTheDocument()
  })

  it('shows an empty message with a hint and an action', async () => {
    const onClear = vi.fn()
    render(
      <EmptyState
        message="No costs match these filters."
        hint="Try fewer filters."
        action={<ClearFiltersButton onClick={onClear} />}
      />,
    )

    expect(screen.getByText('No costs match these filters.')).toBeInTheDocument()
    expect(screen.getByText('Try fewer filters.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(onClear).toHaveBeenCalledTimes(1)
  })
})
