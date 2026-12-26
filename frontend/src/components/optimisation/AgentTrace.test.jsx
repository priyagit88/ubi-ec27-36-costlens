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

  it('shows what each tool found in plain words, with the raw data still available', () => {
    const id = '/subscriptions/0/resourceGroups/rg/providers/Synthetic.Containers/data-platform-prod-containers-04'
    const outputs = {
      get_anomaly: {
        team: 'data-platform',
        environment: 'prod',
        actual_cost_usd: 146.9,
        expected_cost_usd: 75.35,
        cost_drivers: [{ resource_id: id, normal_daily_cost: 20.2393, spike_day_cost: 91.505, increase: 71.2657 }],
      },
      get_resource_usage: {
        resource_id: id,
        available: true,
        size: 'D8s_v5',
        days: 14,
        cpu_avg_pct: 65.8,
        cpu_p95_max_pct: 100,
        memory_avg_pct: 46.3,
      },
      search_policy: [{ doc_id: 'rightsizing', title: 'Rightsizing Policy', section: 'When', text: 'Below 25 percent.' }],
      estimate_savings: {
        action: 'investigate',
        justified: true,
        estimated_savings: 71.55,
        savings_period: 'one-off',
        reason: 'the one-day cost above expected',
      },
    }
    const calls = Object.entries(outputs).map(([tool, output], i) => ({
      step: i + 1,
      tool,
      called_by: 'model',
      input: {},
      output,
      status: 'ok',
      ms: 5,
    }))
    render(<AgentTrace evidence={{ tool_calls: calls }} action="investigate" resourceId={id} open />)

    const steps = screen.getAllByRole('listitem')
    expect(within(steps[0]).getByText('What happened, and which resource caused it?')).toBeInTheDocument()
    expect(within(steps[0]).getByText('data-platform-prod-containers-04')).toBeInTheDocument()
    expect(within(steps[0]).getByRole('row', { name: 'containers-04 $20.24 $91.51 +$71.27' })).toBeInTheDocument()
    expect(within(steps[1]).getByRole('row', { name: /Average CPU 65.8%/ })).toBeInTheDocument()
    expect(within(steps[2]).getByText('Below 25 percent.')).toBeInTheDocument()
    expect(within(steps[3]).getByText('$71.55')).toBeInTheDocument()
    expect(screen.getAllByText('Technical details')).toHaveLength(4)

    const rules = within(screen.getByRole('region', { name: 'How the action was chosen' }))
    expect(rules.getByText(/average CPU: 65.8%/)).toBeInTheDocument()
    expect(rules.getByRole('row', { name: /Investigate the spike Yes/ })).toBeInTheDocument()
    expect(rules.getByRole('row', { name: /stop it No/ })).toBeInTheDocument()
  })

  it('says so when no trace was stored', () => {
    render(<AgentTrace evidence={{}} />)
    expect(screen.getByText(/No step trace/)).toBeInTheDocument()
  })
})
