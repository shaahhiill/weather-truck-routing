// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PLAN } from '../test/plan'
import { formatDepth, formatDuration, formatMiles, formatRoads, formatWind } from './format'
import { describeCause, riskStretches } from './risk'
import { placeLabels } from '../map/labels'
import { emptyDraft, exampleDraft, readDraft } from './trip'

describe('format', () => {
  it('writes values the way a driver reads them', () => {
    expect(formatMiles(1016.1)).toBe('1,016')
    expect(formatMiles(7.5)).toBe('7.5')
    expect(formatDuration(56_609)).toBe('15 h 43 min')
    expect(formatDuration(3599)).toBe('1 h 0 min')
    expect(formatDuration(1500)).toBe('25 min')
    expect(formatRoads(['I 80', 'US 6', 'IL 110'])).toBe('I-80, US 6, and IL 110')
  })

  it('does not round a value over a risk limit', () => {
    expect(formatWind(34.9)).toBe('34.9')
    expect(formatDepth(0)).toBe('0')
    expect(formatDepth(0.098)).toBe('0.098')
    expect(formatDepth(0.1)).toBe('0.10')
    expect(formatDepth(1.004)).toBe('1.004')
  })

  it('shows a missing value as missing', () => {
    expect(formatWind(null)).toBe('–')
    expect(formatDepth(null)).toBe('–')
  })
})

describe('risk', () => {
  const [calm, stormy] = PLAN.routes

  it('joins neighbouring checkpoints with the same level', () => {
    expect(riskStretches(calm!)).toEqual([{ level: 'low', start: 0, end: 40 }])
  })

  it('changes level halfway between checkpoints, as the API does', () => {
    expect(riskStretches(stormy!)).toEqual([
      { level: 'low', start: 0, end: 12.5 },
      { level: 'severe', start: 12.5, end: 32.5 },
      { level: null, start: 32.5, end: 40 },
    ])
  })

  it('explains the cause and the load', () => {
    expect(describeCause(stormy!.checkpoints[1]!)).toBe(
      'Caused by wind. Raised by your load weight.',
    )
    expect(describeCause(calm!.checkpoints[0]!)).toBeNull()
  })
})

describe('trip form', () => {
  beforeEach(() => void vi.useFakeTimers({ now: new Date(2027, 0, 4, 9, 20) }))
  afterEach(() => void vi.useRealTimers())

  it('starts at the next full hour in local time', () => {
    expect(emptyDraft().departure).toBe('2027-01-04T10:00')
  })

  it('turns the example into a request in UTC', () => {
    const result = readDraft(exampleDraft())
    expect(result).toMatchObject({
      trip: { departure: new Date(2027, 0, 4, 10).toISOString(), load_lb: 42_000 },
    })
  })

  it('names every field that is missing', () => {
    const result = readDraft({ ...emptyDraft(), departure: '' })
    expect(Object.keys('errors' in result ? result.errors : {})).toEqual([
      'origin',
      'destination',
      'departure',
      'load_lb',
    ])
  })

  it.each([
    ['0', true],
    ['80000', true],
    ['80001', false],
    ['-1', false],
    ['100.5', false],
    ['', false],
  ])('checks a load of "%s"', (load, isValid) => {
    expect('trip' in readDraft({ ...exampleDraft(), load })).toBe(isValid)
  })

  it('refuses a departure in the past', () => {
    const result = readDraft({ ...exampleDraft(), departure: '2027-01-04T09:00' })
    expect('errors' in result && result.errors.departure).toMatch(/not in the past/)
  })
})

describe('map labels', () => {
  const [base] = PLAN.routes

  it('puts the name where the route is on its own', () => {
    // Both routes start and end together. Only the second bends north, at -90.4.
    const straight = { ...base!, line: line(() => 41) }
    const bend = { ...base!, line: line((lon) => 41 + Math.max(0, 0.2 - Math.abs(lon + 90.4))) }

    const [lon, lat] = placeLabels([bend, straight])[0]!.position
    expect(lon).toBeCloseTo(-90.4, 1)
    expect(lat).toBeGreaterThan(41.15)
  })

  it('still has a place when there is only one route', () => {
    expect(placeLabels([base!])[0]!.position[1]).toBe(41)
  })

  it('keeps names apart when routes run side by side', () => {
    const upper = { ...base!, line: line(() => 41.1) }
    const lower = { ...base!, line: line(() => 41) }

    const [first, second] = placeLabels([upper, lower])
    expect(Math.abs(first!.position[0] - second!.position[0])).toBeGreaterThan(0.25)
    expect([first!.isBelow, second!.isBelow]).toEqual([false, true])
  })

  function line(latAt: (lon: number) => number): [number, number, number][] {
    return Array.from({ length: 81 }, (_, i) => [-90 - i / 100, latAt(-90 - i / 100), i])
  }
})
