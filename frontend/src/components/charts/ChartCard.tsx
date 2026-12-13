import { useState, type ReactNode } from 'react'

// A chart panel with a title and a "Table" toggle. Every chart has a table view, so values are never
// readable only by hovering (accessibility, and the low-contrast orange series needs it).
export function ChartCard({
  title,
  subtitle,
  table,
  children,
}: {
  title: string
  subtitle?: string
  table: ReactNode
  children: ReactNode
}) {
  const [showTable, setShowTable] = useState(false)
  return (
    <section className="panel">
      <div className="panel__head">
        <div className="panel__title">
          <h2>{title}</h2>
          {subtitle && <p className="muted small">{subtitle}</p>}
        </div>
        <button type="button" onClick={() => setShowTable(!showTable)} aria-pressed={showTable} className="btn">
          {showTable ? 'Chart' : 'Table'}
        </button>
      </div>
      {showTable ? <div className="scroll">{table}</div> : children}
    </section>
  )
}

// Simple two-or-more column table used as the chart's table view.
export function DataTable({ headers, rows }: { headers: string[]; rows: (string | number)[][] }) {
  return (
    <table className="table table--narrow">
      <thead>
        <tr>
          {headers.map((h, i) => (
            <th key={h} className={i > 0 ? 'r' : undefined}>{h}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={String(row[0])}>
            {row.map((cell, i) => (
              <td key={i} className={i > 0 ? 'r' : undefined}>{cell}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
