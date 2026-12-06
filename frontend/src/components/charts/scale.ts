// Round axis ticks: steps of 1, 2, 2.5 or 5 x a power of ten (0 / 5K / 10K, never 0 / 6.5K / 13K).

const NICE_STEPS = [1, 2, 2.5, 5, 10]

export function niceTicks(max: number, intervals = 4): number[] {
  if (max <= 0) return [0, 1]
  const rough = max / intervals
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = NICE_STEPS.map((s) => s * power).find((s) => s >= rough) ?? 10 * power
  const ticks = []
  for (let t = 0; t < max + step; t += step) ticks.push(t)
  return ticks
}
