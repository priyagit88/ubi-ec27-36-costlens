import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { fakeApi } from '../../test/helpers'
import { SlackPreview } from './SlackPreview'

const PREVIEW = {
  channel: '#finops-payments',
  text: 'Critical cost anomaly',
  blocks: [
    { type: 'header', text: { type: 'plain_text', text: 'Critical cost anomaly: SQL Database (payments)' } },
    {
      type: 'section',
      text: { type: 'mrkdwn', text: ':rotating_light: *SQL Database* cost *$64.70*' },
      fields: [{ type: 'mrkdwn', text: '*Team*\npayments' }],
    },
    {
      type: 'actions',
      elements: [
        { type: 'button', text: { type: 'plain_text', text: 'Open in CostLens' }, url: 'x', style: 'primary' },
      ],
    },
    { type: 'context', elements: [{ type: 'mrkdwn', text: 'CostLens · anom-1' }] },
  ],
}

describe('SlackPreview', () => {
  it('loads the Block Kit message when opened and renders it like Slack', async () => {
    const api = fakeApi(() => PREVIEW)
    render(<SlackPreview anomalyId="anom-1" />)
    expect(api).not.toHaveBeenCalled() // nothing is loaded until it is opened
    await userEvent.click(screen.getByText('Slack notification preview'))
    expect(await screen.findByText('Critical cost anomaly: SQL Database (payments)')).toBeInTheDocument()
    expect(screen.getByText('#finops-payments')).toBeInTheDocument()
    expect(screen.getByText('$64.70').tagName).toBe('STRONG')
    expect(screen.getByText('Open in CostLens')).toBeInTheDocument()
    expect(screen.getByText('CostLens · anom-1')).toBeInTheDocument()
    expect(String(api.mock.calls[0][0])).toMatch(/\/anomalies\/anom-1\/notification$/)
  })

  it('shows an error', async () => {
    fakeApi(() => ({ status: 404, body: { detail: 'Anomaly not found' } }))
    render(<SlackPreview anomalyId="x" />)
    await userEvent.click(screen.getByText('Slack notification preview'))
    expect(await screen.findByRole('alert')).toHaveTextContent('Anomaly not found')
  })
})
