import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { fakeApi, pickOption, renderAs } from '../test/helpers'
import { AssistantPage } from './AssistantPage'

const TOPICS = [
  { id: 'budgets', title: 'Budget and Forecast Policy' },
  { id: 'tagging', title: 'Resource Tagging Policy' },
]

const ANSWER = {
  answered: true,
  answer: 'The team lead approves.',
  citations: [{ doc_id: 'approvals', title: 'Change Approval Policy', section: 'Who approves', text: 'Every action…' }],
}

describe('AssistantPage', () => {
  it('shows the answer with the policy section it cites', async () => {
    const api = fakeApi((url) => (url.pathname.endsWith('/topics') ? TOPICS : ANSWER))
    renderAs(<AssistantPage />, { route: '/assistant' })
    await userEvent.type(screen.getByRole('textbox', { name: 'Question' }), 'Who approves?')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))

    const answer = await screen.findByRole('region', { name: 'Answer' })
    expect(within(answer).getByText('The team lead approves.')).toBeInTheDocument()
    expect(within(answer).getByText('Change Approval Policy: Who approves')).toBeInTheDocument()
    const ask = api.mock.calls.find(([input]) => String(input).endsWith('/chat'))
    expect(JSON.parse(String(ask[1].body))).toEqual({ question: 'Who approves?' }) // no topic = all policies
  })

  it('limits the search to the chosen policy document', async () => {
    const api = fakeApi((url) => (url.pathname.endsWith('/topics') ? TOPICS : ANSWER))
    renderAs(<AssistantPage />, { route: '/assistant' })
    expect(screen.getByRole('button', { name: 'Policy: All policies' })).toBeInTheDocument() // the default
    await waitFor(() => expect(api.mock.calls.some(([input]) => String(input).endsWith('/topics'))).toBe(true))

    await pickOption('Policy', 'Budget and Forecast Policy')
    expect(screen.getByRole('button', { name: 'Policy: Budget and Forecast Policy' })).toBeInTheDocument()
    await userEvent.type(screen.getByRole('textbox', { name: 'Question' }), 'What if we overspend?')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    await screen.findByRole('region', { name: 'Answer' })
    const ask = api.mock.calls.find(([input]) => String(input).endsWith('/chat'))
    expect(JSON.parse(String(ask[1].body))).toEqual({ question: 'What if we overspend?', topic: 'budgets' })
  })

  it('still works with all policies when the topic list cannot be loaded', async () => {
    fakeApi((url) => (url.pathname.endsWith('/topics') ? { status: 500, body: { detail: 'boom' } } : ANSWER))
    renderAs(<AssistantPage />, { route: '/assistant' })
    await userEvent.type(screen.getByRole('textbox', { name: 'Question' }), 'Who approves?')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('The team lead approves.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Policy: All policies' }))
    expect(screen.getAllByRole('option')).toHaveLength(1) // only "All policies"
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows a refusal without sources, and the error when the model is unavailable', async () => {
    let down = false
    fakeApi((url) =>
      url.pathname.endsWith('/topics')
        ? TOPICS
        : down
          ? { status: 503, body: { detail: 'The AI model is unavailable' } }
          : { answered: false, answer: 'Not found in the available sources.', citations: [] },
    )
    renderAs(<AssistantPage />, { route: '/assistant' })

    await userEvent.click(screen.getByRole('button', { name: 'Who has to approve stopping a resource?' }))
    expect(await screen.findByText('Not found in the available sources.')).toBeInTheDocument()
    expect(screen.queryByText('Sources')).not.toBeInTheDocument()

    down = true
    await userEvent.click(screen.getByRole('button', { name: 'Who has to approve stopping a resource?' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The AI model is unavailable')
  })
})
