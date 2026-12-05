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
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="font-semibold text-slate-900">{title}</h2>
          {subtitle && <p className="text-sm text-slate-500">{subtitle}</p>}
        </div>
        <button
          type="button"
          onClick={() => setShowTable(!showTable)}
          aria-pressed={showTable}
          className="rounded-lg border border-slate-300 px-3 py-1 text-sm text-slate-700 hover:bg-slate-100"
        >
          {showTable ? 'Chart' : 'Table'}
        </button>
      </div>
      <div className="mt-4">{showTable ? <div className="max-h-80 overflow-auto">{table}</div> : children}</div>
    </section>
  )
}

// Simple two-or-more column table used as the chart's table view.
export function DataTable({ headers, rows }: { headers: string[]; rows: (string | number)[][] }) {
  return (
    <table className="w-full text-sm">
      <thead className="sticky top-0 bg-white text-left text-slate-500">
        <tr>
          {headers.map((h, i) => (
            <th key={h} className={`py-2 font-medium ${i > 0 ? 'text-right' : ''}`}>{h}</th>
          ))}
        </tr>
      </thead>
      <tbody className="tabular-nums text-slate-800">
        {rows.map((row) => (
          <tr key={String(row[0])} className="border-t border-slate-100">
            {row.map((cell, i) => (
              <td key={i} className={`py-1.5 ${i > 0 ? 'text-right' : ''}`}>{cell}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
