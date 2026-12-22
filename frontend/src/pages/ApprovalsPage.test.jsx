import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { PENDING_REC } from '../test/agent'
import { CHECKOUT_VIEWER, fakeApi, PAYMENTS_LEAD, renderAs } from '../test/helpers'
import { ApprovalsPage } from './ApprovalsPage'

const page = (items) => ({ items, total: items.length, limit: 50, offset: 0 })

describe('ApprovalsPage', () => {
  it('lets the team lead approve a pending recommendation, with its agent trace', async () => {
    let decided = false
    const api = fakeApi((url) => {
      if (url.pathname.endsWith('/approve')) {
        decided = true
        return { ...PENDING_REC, status: 'approved' }
      }
      if (url.searchParams.get('status') === 'pending') return page(decided ? [] : [PENDING_REC])
      return page(decided ? [{ ...PENDING_REC, status: 'approved', decided_by: 'Pay Lead' }] : [PENDING_REC])
    })
    renderAs(<ApprovalsPage />, { user: PAYMENTS_LEAD })

    expect(await screen.findByText('Waiting for you (1)')).toBeInTheDocument()
    expect(screen.getByText('Stop the idle resource')).toBeInTheDocument()
    expect(screen.getByText('Agent step trace')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reject' })).toBeDisabled() // needs a reason

    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    expect(await screen.findByText('Nothing to approve.')).toBeInTheDocument()
    expect(screen.getByText('Recently decided')).toBeInTheDocument()
    expect(api.mock.calls.some(([u]) => String(u).endsWith('/recommendations/7/approve'))).toBe(true)
  })

  it('shows a refusal from the server', async () => {
    fakeApi((url) =>
      url.pathname.endsWith('/reject')
        ? { status: 403, body: { detail: 'Only the team lead of the owning team can approve or reject' } }
        : page([PENDING_REC]),
    )
    renderAs(<ApprovalsPage />, { user: PAYMENTS_LEAD })
    await userEvent.type(await screen.findByRole('textbox', { name: /Reason/ }), 'still needed')
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Only the team lead')
  })

  it('is not an approval screen for other roles', () => {
    const api = fakeApi(() => page([]))
    renderAs(<ApprovalsPage />, { user: CHECKOUT_VIEWER })
    expect(screen.getByText('Only team leads approve recommendations.')).toBeInTheDocument()
    expect(api).not.toHaveBeenCalled()
  })
})
