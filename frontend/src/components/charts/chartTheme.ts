// Chart colours and ink, in one place. Categorical slots 1-2 of the validated reference palette
// (blue, orange: CVD and normal-vision separation checked with the palette validator, decisions.md D-039).
// Colour follows the entity: AWS is always blue and Azure always orange, whatever the filters.

export const SERIES_COLORS: Record<string, string> = {
  aws: 'var(--color-series-1)',
  azure: 'var(--color-series-2)',
  oracle: 'var(--color-series-3)', // FOCUS imports: slots 3-4, fixed per provider (validated, adjacent pairs)
  gcp: 'var(--color-series-4)',
}

// Single-series charts (cost by team / by category) use slot 1 for every bar - no rainbow.
export const SINGLE_SERIES = 'var(--color-series-1)'

export const INK = {
  primary: 'var(--color-ink)',
  secondary: 'var(--color-muted)', // axis ticks, legend, subtitles
  grid: 'var(--color-rule)', // solid hairline gridlines
  axis: 'var(--color-rule-2)',
  surface: 'var(--color-cotton)', // ring around the active and flagged dots
}

export const TOOLTIP_STYLE = {
  background: INK.surface, border: `1px solid ${INK.axis}`, borderRadius: 6, padding: '6px 10px',
}

export const AXIS_TICK = { fill: INK.secondary, fontSize: 12 }
