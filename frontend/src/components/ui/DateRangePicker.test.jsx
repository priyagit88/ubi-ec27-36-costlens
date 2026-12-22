import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { DateRangePicker } from './DateRangePicker'

const BOUNDS = { min: '2026-09-01', max: '2026-11-29' }

function setup(props = {}) {
  const onChange = vi.fn()
  render(<DateRangePicker start="" end="" {...BOUNDS} onChange={onChange} {...props} />)
  return onChange
}

describe('DateRangePicker', () => {
  it('shows the chosen range on the button', () => {
    setup({ start: '2026-11-04', end: '2026-11-13' })
    expect(screen.getByRole('button', { name: 'Nov 4 – Nov 13' })).toBeInTheDocument()
  })

  it('offers presets counted back from the latest day with data', async () => {
    const onChange = setup()
    await userEvent.click(screen.getByRole('button', { name: 'All dates' }))
    expect(screen.getByRole('dialog', { name: 'Choose dates' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Latest 7 days' }))
    expect(onChange).toHaveBeenCalledWith('2026-11-23', '2026-11-29')
  })

  it('picks a range with two clicks, opening on the month of the latest data', async () => {
    const onChange = setup()
    await userEvent.click(screen.getByRole('button', { name: 'All dates' }))
    expect(screen.getByText('November 2026')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'November 30, 2026' })).toBeDisabled() // after the last day

    await userEvent.click(screen.getByRole('button', { name: 'November 4, 2026' }))
    expect(screen.getByText('Now pick the last day')).toBeInTheDocument()
    expect(onChange).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('button', { name: 'November 13, 2026' }))
    expect(onChange).toHaveBeenCalledWith('2026-11-04', '2026-11-13')
  })

  it('starts again when the second click is before the first', async () => {
    const onChange = setup()
    await userEvent.click(screen.getByRole('button', { name: 'All dates' }))
    await userEvent.click(screen.getByRole('button', { name: 'November 13, 2026' }))
    await userEvent.click(screen.getByRole('button', { name: 'November 4, 2026' }))
    expect(onChange).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'November 20, 2026' }))
    expect(onChange).toHaveBeenCalledWith('2026-11-04', '2026-11-20')
  })

  it('moves between months but not past the data', async () => {
    setup()
    await userEvent.click(screen.getByRole('button', { name: 'All dates' }))
    expect(screen.getByRole('button', { name: 'Next month' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    await userEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    expect(screen.getByText('September 2026')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Previous month' })).toBeDisabled()
  })

  it('clears the range with "All dates"', async () => {
    const onChange = setup({ start: '2026-11-04', end: '2026-11-13' })
    await userEvent.click(screen.getByRole('button', { name: 'Nov 4 – Nov 13' }))
    await userEvent.click(screen.getByRole('button', { name: 'All dates' }))
    expect(onChange).toHaveBeenCalledWith('', '')
  })
})
