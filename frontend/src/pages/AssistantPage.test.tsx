import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { fakeApi, renderAs } from '../test/helpers'
import { AssistantPage } from './AssistantPage'

const ANSWER = {
  answered: true,
  answer: 'The team lead approves.',
  citations: [{ doc_id: 'approvals', title: 'Change Approval Policy', section: 'Who approves', text: 'Every action…' }],
}

describe('AssistantPage', () => {
  it('shows the answer with the policy section it cites', async () => {
    const api = fakeApi(() => ANSWER)
    renderAs(<AssistantPage />, { route: '/assistant' })
    await userEvent.type(screen.getByRole('textbox', { name: 'Question' }), 'Who approves?')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))

    const answer = await screen.findByRole('region', { name: 'Answer' })
    expect(within(answer).getByText('The team lead approves.')).toBeInTheDocument()
    expect(within(answer).getByText('Change Approval Policy: Who approves')).toBeInTheDocument()
    expect(JSON.parse(String(api.mock.calls[0][1]!.body))).toEqual({ question: 'Who approves?' })
  })

  it('shows a refusal without sources, and the error when the model is unavailable', async () => {
    let down = false
    fakeApi(() => (down
      ? { status: 503, body: { detail: 'The AI model is unavailable' } }
      : { answered: false, answer: "The policy documents don't cover this question.", citations: [] }))
    renderAs(<AssistantPage />, { route: '/assistant' })

    await userEvent.click(screen.getByRole('button', { name: 'Who has to approve stopping a resource?' }))
    expect(await screen.findByText("The policy documents don't cover this question.")).toBeInTheDocument()
    expect(screen.queryByText('Sources')).not.toBeInTheDocument()

    down = true
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The AI model is unavailable')
  })
})
