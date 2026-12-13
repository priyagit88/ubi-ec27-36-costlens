import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { BreakdownItem } from '../../api'
import { money, moneyCompact, providerName, shortDate } from '../../format'
import { AXIS_TICK, INK, SERIES_COLORS, TOOLTIP_STYLE } from './chartTheme'
import { ChartCard, DataTable } from './ChartCard'
import { niceTicks } from './scale'

type Row = { day: string } & Record<string, number | string>

// API items (day x provider) -> one row per day with a column per provider, the shape Recharts wants.
function pivot(items: BreakdownItem[]): { rows: Row[]; providers: string[] } {
  const byDay = new Map<string, Row>()
  const providers = new Set<string>()
  for (const item of items) {
    const provider = item.split ?? 'total'
    providers.add(provider)
    const row: Row = byDay.get(item.key) ?? { day: item.key }
    row[provider] = item.cost
    byDay.set(item.key, row)
  }
  return { rows: [...byDay.values()], providers: [...providers].sort() }
}

// Direct label at the end of each line ("AWS $1.2K"), so identity isn't colour-alone.
function EndLabel({ x, y, index, value, last, name }: {
  x?: number; y?: number; index?: number; value?: number; last: number; name: string
}) {
  if (index !== last || x === undefined || y === undefined || value === undefined) return null
  return (
    <text x={x + 8} y={y} dy={4} fontSize={12} fill={INK.primary}>
      {name} {moneyCompact(value)}
    </text>
  )
}

export function DailyCostChart({ items }: { items: BreakdownItem[] }) {
  const { rows, providers } = pivot(items)
  const last = rows.length - 1
  const values = rows.flatMap((r) => providers.map((p) => Number(r[p] ?? 0)))
  const ticks = niceTicks(Math.max(0, ...values))
  const yMax = ticks[ticks.length - 1]

  // End labels only when the lines end far enough apart to read; if they would overlap, the legend
  // and tooltip carry identity instead (labels are never stacked on top of each other).
  const endValues = providers.map((p) => Number(rows[last]?.[p] ?? 0))
  const endLabelsFit =
    endValues.length < 2 || Math.min(...endValues.slice(1).map((v, i) => Math.abs(v - endValues[i]))) > yMax * 0.08

  const table = (
    <DataTable
      headers={['Day', ...providers.map(providerName)]}
      rows={rows.map((r) => [r.day, ...providers.map((p) => money(Number(r[p] ?? 0)))])}
    />
  )

  return (
    <ChartCard title="Daily cost" subtitle="Cost per day, by cloud provider" table={table}>
      {rows.length === 0 ? (
        <p className="empty muted">No costs match these filters.</p>
      ) : (
        <div className="chart">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 8, right: endLabelsFit ? 96 : 16, bottom: 0, left: 8 }}>
              <CartesianGrid stroke={INK.grid} vertical={false} />
              <XAxis
                dataKey="day"
                tickFormatter={shortDate}
                tick={AXIS_TICK}
                stroke={INK.axis}
                minTickGap={24}
              />
              <YAxis ticks={ticks} domain={[0, yMax]} tickFormatter={moneyCompact} tick={AXIS_TICK}
                stroke={INK.axis} width={64} />
              <Tooltip
                formatter={(value, name) => [money(Number(value)), providerName(String(name))]}
                labelFormatter={(day) => shortDate(String(day))}
                cursor={{ stroke: INK.axis }}
                contentStyle={TOOLTIP_STYLE}
              />
              <Legend verticalAlign="top" align="left" height={28} formatter={(name) => <span style={{ color: INK.secondary }}>{providerName(String(name))}</span>} />
              {providers.map((provider) => (
                <Line
                  key={provider}
                  dataKey={provider}
                  stroke={SERIES_COLORS[provider] ?? INK.secondary}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 5, stroke: INK.surface, strokeWidth: 2 }}
                  isAnimationActive={false}
                  label={endLabelsFit ? <EndLabel last={last} name={providerName(provider)} /> : false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  )
}
