import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Recommendation } from '../../api'
import { fakeApi } from '../../test/helpers'
import { RecommendationSection } from './RecommendationSection'

const REC: Recommendation = {
  id: 7, anomaly_id: 'anom-1', team: 'payments', resource_id: 'res-1', action: 'resize', current_size: 'm5.xlarge',
  target_size: 'm5.large', estimated_savings: 42, savings_period: 'month', savings_basis: 'Oversized.',
  explanation: 'CPU is low.', status: 'pending', created_by: 'Fin Ops', decided_by: null, decision_note: null,
  executed_by: null, can_decide: true, can_execute: false,
}
const page = (items: Recommendation[]) => ({ items, total: items.length, limit: 50, offset: 0 })

describe('RecommendationSection', () => {
  it('drafts, lets the lead approve, then carries it out', async () => {
    const approved: Recommendation = { ...REC, status: 'approved', decided_by: 'Pat Lead', can_decide: false, can_execute: true }
    fakeApi((url) => {
      if (url.pathname === '/recommendations') return page([])
      if (url.pathname.endsWith('/approve')) return approved
      if (url.pathname.endsWith('/execute')) return { ...approved, status: 'executed', can_execute: false }
      return REC
    })
    render(<RecommendationSection anomalyId="anom-1" canDraft />)

    await userEvent.click(await screen.findByRole('button', { name: 'Draft a recommendation' }))
    expect(await screen.findByText('Resize from m5.xlarge to m5.large')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reject' })).toBeDisabled() // a rejection needs a reason
    expect(screen.queryByRole('button', { name: 'Carry out (simulated)' })).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Carry out (simulated)' }))
    expect(await screen.findByText('Carried out (simulated)')).toBeInTheDocument()
  })

  it('sends the rejection reason and shows a refused request', async () => {
    const api = fakeApi((url) => (url.pathname === '/recommendations'
      ? page([REC])
      : { status: 403, body: { detail: 'Only the team lead can approve' } }))
    render(<RecommendationSection anomalyId="anom-1" canDraft={false} />)

    await userEvent.type(await screen.findByRole('textbox', { name: /Reason/ }), 'load test')
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Only the team lead can approve')
    const [input, init] = api.mock.calls.at(-1)!
    expect(String(input)).toMatch(/\/recommendations\/\d+\/reject$/)
    expect(JSON.parse(String(init!.body))).toEqual({ note: 'load test' })
  })
})
