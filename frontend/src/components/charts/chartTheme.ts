// Chart colours and ink, in one place. Categorical slots 1-2 of the validated reference palette
// (blue, orange: CVD and normal-vision separation checked with the palette validator, decisions.md D-039).
// Colour follows the entity: AWS is always blue and Azure always orange, whatever the filters.

export const SERIES_COLORS: Record<string, string> = {
  aws: '#257de0',
  azure: '#f47230',
}

// Single-series charts (cost by team / by category) use slot 1 for every bar - no rainbow.
export const SINGLE_SERIES = '#257de0'

export const INK = {
  primary: '#191919',
  secondary: '#666666', // axis ticks, legend, subtitles
  grid: '#e7e7e7', // solid hairline gridlines
  axis: '#c2c2c2',
}

export const AXIS_TICK = { fill: INK.secondary, fontSize: 12 }
