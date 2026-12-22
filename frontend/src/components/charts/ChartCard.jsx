import { useState } from 'react'
import { Pager } from '../lists/ListControls'
import { usePaged } from '../lists/usePaged'
import { GlowingEffect } from '../ui/GlowingEffect'
import { InfoTip } from '../ui/InfoTip'

// A chart card with a title and a "Table" toggle. Every chart has a table view, so values are never
// readable only by hovering (accessibility, and the low-contrast orange series needs it).
// `info` is an optional explanation, shown in a tooltip rather than as text on the page.
export function ChartCard({ title, info, table, children, actions }) {
  const [showTable, setShowTable] = useState(false)
  return (
    <section className="panel">
      <GlowingEffect />
      <div className="panel__head">
        <div className="panel__title">
          <h2>{title}</h2>
          {info && <InfoTip label={`About ${title.toLowerCase()}`}>{info}</InfoTip>}
        </div>
        <div className="rec__actions">
          {actions}
          <button type="button" onClick={() => setShowTable(!showTable)} aria-pressed={showTable} className="btn">
            {showTable ? 'Chart' : 'Table'}
          </button>
        </div>
      </div>
      {showTable ? <div className="scroll">{table}</div> : children}
    </section>
  )
}

// Simple two-or-more column table used as the chart's table view.
export function DataTable({ headers, rows }) {
  const { pageItems, pager } = usePaged(rows, 10)
  return (
    <>
    <table className="table table--narrow">
      <thead>
        <tr>
          {headers.map((h, i) => (
            <th key={h} className={i > 0 ? 'r' : undefined}>
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {pageItems.map((row) => (
          <tr key={String(row[0])}>
            {row.map((cell, i) => (
              <td key={i} className={i > 0 ? 'r' : undefined}>
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
    <Pager {...pager} />
    </>
  )
}
