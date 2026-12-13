import type { BreakdownItem } from '../../api'
import { money } from '../../format'
import { ChartCard, DataTable } from './ChartCard'

// Horizontal bars, largest first (the API sorts them): name, bar and value on one compact line each.
export function RankedBars({
  title,
  subtitle,
  items,
  label,
  columnName,
}: {
  title: string
  subtitle: string
  items: BreakdownItem[]
  label: (key: string) => string
  columnName: string
}) {
  const data = items.map((i) => ({ name: label(i.key), cost: i.cost }))
  const max = Math.max(0, ...data.map((d) => d.cost))
  const table = <DataTable headers={[columnName, 'Cost']} rows={data.map((d) => [d.name, money(d.cost)])} />

  return (
    <ChartCard title={title} subtitle={subtitle} table={table}>
      {data.length === 0 ? (
        <p className="empty muted">No costs match these filters.</p>
      ) : (
        <ul className="ranked">
          {data.map((d) => (
            <li key={d.name}>
              <span className="ranked__name" title={d.name}>{d.name}</span>
              <span aria-hidden="true">
                <span className="ranked__bar" style={{ width: `${max ? (d.cost / max) * 100 : 0}%` }} />
              </span>
              <span className="ranked__value">{money(d.cost)}</span>
            </li>
          ))}
        </ul>
      )}
    </ChartCard>
  )
}
