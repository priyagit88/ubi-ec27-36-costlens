import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { BreakdownItem } from '../../api'
import { money, moneyCompact } from '../../format'
import { AXIS_TICK, INK, SINGLE_SERIES } from './chartTheme'
import { ChartCard, DataTable } from './ChartCard'
import { niceTicks } from './scale'

const BAR_SIZE = 20 // thin bars (<= 24px) with room between them
const ROW_HEIGHT = 36

// Horizontal bars, largest first (the API sorts them), value at the bar tip.
export function RankedBars({
  title,
  subtitle,
  items,
  label,
  columnName,
  labelWidth = 120,
}: {
  title: string
  subtitle: string
  items: BreakdownItem[]
  label: (key: string) => string
  columnName: string
  labelWidth?: number // room for the category names (long service names need more)
}) {
  const data = items.map((i) => ({ name: label(i.key), cost: i.cost }))
  const ticks = niceTicks(Math.max(0, ...data.map((d) => d.cost)))
  const table = <DataTable headers={[columnName, 'Cost']} rows={data.map((d) => [d.name, money(d.cost)])} />

  return (
    <ChartCard title={title} subtitle={subtitle} table={table}>
      {data.length === 0 ? (
        <p className="py-16 text-center text-sm text-slate-500">No costs match these filters.</p>
      ) : (
        // Height grows with the number of bars, so labels never get squeezed or cut off.
        <div style={{ height: data.length * ROW_HEIGHT + 32 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} layout="vertical" margin={{ top: 0, right: 64, bottom: 0, left: 8 }}>
              <CartesianGrid stroke={INK.grid} horizontal={false} />
              <XAxis type="number" ticks={ticks} domain={[0, ticks[ticks.length - 1]]}
                tickFormatter={moneyCompact} tick={AXIS_TICK} stroke={INK.axis} />
              <YAxis type="category" dataKey="name" tick={AXIS_TICK} stroke={INK.axis} width={labelWidth} />
              <Tooltip formatter={(value) => [money(Number(value)), 'Cost']} cursor={{ fill: '#f1f5f9' }} />
              <Bar
                dataKey="cost"
                fill={SINGLE_SERIES}
                barSize={BAR_SIZE}
                radius={[0, 4, 4, 0]}
                isAnimationActive={false}
              >
                <LabelList dataKey="cost" position="right" formatter={(v) => moneyCompact(Number(v))}
                  fill={INK.primary} fontSize={12} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  )
}
