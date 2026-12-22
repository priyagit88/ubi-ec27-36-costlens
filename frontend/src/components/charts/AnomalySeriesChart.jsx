import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { moneyCents, moneyCompact, shortDate } from '../../format'
import { AXIS_TICK, INK, SINGLE_SERIES, TOOLTIP_STYLE } from './chartTheme'
import { niceTicks } from './scale'

const SPIKE_COLOR = 'var(--color-critical)' // status "critical" - marks the flagged day

// The anomaly's own series (same team, environment, service, provider) for +/- 14 days, the expected
// cost as a thin reference line, and the flagged day marked with a labelled dot.
export function AnomalySeriesChart({ series, spikeDay, actual, expected }) {
  const ticks = niceTicks(Math.max(actual, ...series.map((p) => p.cost)))
  return (
    <div className="chart--small">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={series} margin={{ top: 20, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={INK.grid} vertical={false} />
          <XAxis dataKey="day" tickFormatter={shortDate} tick={AXIS_TICK} stroke={INK.axis} minTickGap={24} />
          <YAxis
            ticks={ticks}
            domain={[0, ticks[ticks.length - 1]]}
            tickFormatter={moneyCompact}
            tick={AXIS_TICK}
            stroke={INK.axis}
            width={56}
          />
          <Tooltip
            formatter={(v) => [moneyCents(Number(v)), 'Cost']}
            labelFormatter={(d) => shortDate(String(d))}
            cursor={{ stroke: INK.axis }}
            contentStyle={TOOLTIP_STYLE}
          />
          <ReferenceLine
            y={expected}
            stroke={INK.secondary}
            strokeWidth={1}
            label={{
              value: `Expected ${moneyCompact(expected)}`,
              position: 'insideTopRight',
              fill: INK.secondary,
              fontSize: 11,
            }}
          />
          <Line
            dataKey="cost"
            stroke={SINGLE_SERIES}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
            activeDot={{ r: 5, stroke: INK.surface, strokeWidth: 2 }}
          />
          <ReferenceDot
            x={spikeDay}
            y={actual}
            r={6}
            fill={SPIKE_COLOR}
            stroke={INK.surface}
            strokeWidth={2}
            label={{
              value: `Spike ${moneyCompact(actual)}`,
              position: 'right',
              offset: 10,
              fill: INK.primary,
              fontSize: 11,
            }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
