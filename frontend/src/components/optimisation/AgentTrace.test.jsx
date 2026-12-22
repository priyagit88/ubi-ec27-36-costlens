import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { EVIDENCE } from '../../test/agent'
import { AgentTrace } from './AgentTrace'

describe('AgentTrace', () => {
  it('lists every step with tool inputs, who called them, failures and why the run stopped', () => {
    render(<AgentTrace evidence={EVIDENCE} open />)
    expect(screen.getByText('2 model turns')).toBeInTheDocument()
    expect(screen.getByText('3 tool calls, 2 by the model')).toBeInTheDocument()
    expect(screen.getByText('1 failed')).toBeInTheDocument()
    const steps = screen.getAllByRole('listitem')
    expect(steps).toHaveLength(7)
    expect(within(steps[0]).getByText(/asked for get_anomaly, get_resource_usage/)).toBeInTheDocument()
    expect(within(steps[1]).getByText('get_anomaly(id: anom-1)')).toBeInTheDocument()
    expect(within(steps[2]).getByText(/cost drivers/)).toBeInTheDocument()
    expect(within(steps[4]).getByText('the model said it had enough evidence')).toBeInTheDocument()
    expect(within(steps[5]).getByText('Tool, by the agent')).toBeInTheDocument()
    expect(screen.getByText(/Idle Resource Policy, Stopping/)).toBeInTheDocument()
    expect(screen.getByText(/5 model turns, 8 tool calls, 150 s/)).toBeInTheDocument()
  })

  it('shows recommendations drafted before the step trace, whose tool calls have no input or status', () => {
    const old = {
      tool_calls: [
        { tool: 'get_cost_drivers', called_by: 'model' },
        { tool: 'search_policy', called_by: 'model' },
      ],
    }
    render(<AgentTrace evidence={old} open />)
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(screen.getByText('get_cost_drivers()')).toBeInTheDocument()
    expect(screen.getByText('search_policy()')).toBeInTheDocument()
  })

  it('says so when no trace was stored', () => {
    render(<AgentTrace evidence={{}} />)
    expect(screen.getByText(/No step trace/)).toBeInTheDocument()
  })
})
