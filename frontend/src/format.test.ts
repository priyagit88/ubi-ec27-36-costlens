import { describe, expect, it } from 'vitest'
import { money, moneyCents, moneyCompact, monthName, percent, providerName, shortDate, teamName } from './format'

describe('format helpers', () => {
  it('formats money for tiles, anomalies and axis ticks', () => {
    expect(money(249469.59)).toBe('$249,470')
    expect(moneyCents(3.5)).toBe('$3.50')
    expect(moneyCompact(12345)).toBe('$12.3K')
  })

  it('formats ratios as whole percentages', () => {
    expect(percent(0.927)).toBe('93%')
    expect(percent(1.01)).toBe('101%')
  })

  it('reads ISO days as calendar days, without a timezone shift', () => {
    // Midnight UTC would be the previous day in a US time zone if parsed with new Date('2026-09-01').
    expect(shortDate('2026-09-01')).toBe('Sep 1')
    expect(monthName('2026-11-01')).toBe('Nov 2026')
  })

  it('turns team and provider ids into names', () => {
    expect(teamName('data-platform')).toBe('Data Platform')
    expect(teamName('ml-platform')).toBe('ML Platform')
    expect(teamName('untagged')).toBe('Untagged')
    expect(providerName('aws')).toBe('AWS')
    expect(providerName('gcp')).toBe('Google Cloud')     // FOCUS imports
    expect(providerName('newcloud')).toBe('newcloud') // unknown ids pass through
  })
})
