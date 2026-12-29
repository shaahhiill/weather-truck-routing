// @vitest-environment node
import { readFileSync } from 'node:fs'
import { describe, expect, it, vi } from 'vitest'
import { LEVEL_COLORS, LEVELS, NO_FORECAST_COLOR } from '../lib/risk'
import { PLAN } from '../test/plan'
import { createField, drawField, mercatorX, mercatorY, valuesAt, type Field, type View } from './field'
import { NO_FORECAST, overallLevel } from './riskRules'
import { createTimeline, TIMELINE_HOURS } from './timeline'
import { truckPosition } from './truck'

interface RiskCase {
  why: string
  wind: number | null
  rain: number | null
  snow: number | null
  load: number
  level: string | null
}

const CASES = JSON.parse(
  readFileSync('../backend/tests/fixtures/risk_cases.json', 'utf8'),
) as RiskCase[]

describe('risk rules match the Python ones', () => {
  it.each(CASES)('$why', ({ wind, rain, snow, load, level }) => {
    const expected = level === null ? NO_FORECAST : LEVELS.indexOf(level.toLowerCase() as never)
    expect(overallLevel(wind ?? NaN, rain ?? NaN, snow ?? NaN, load)).toBe(expected)
  })
})

const { heatmap, routes } = PLAN

/** The colour drawn at a place, as "#rrggbb", and its opacity from 0 to 1. */
function drawnAt(field: Field, [lat, lon]: [number, number], time: number, view: View, load: number) {
  const output = new Uint32Array(field.width * field.height)
  drawField(field, view, load, time, output)
  const [west, north] = field.corners[0]
  const [east, south] = field.corners[2]
  const across = (mercatorX(lon) - mercatorX(west)) / (mercatorX(east) - mercatorX(west))
  const down = (mercatorY(lat) - mercatorY(north)) / (mercatorY(south) - mercatorY(north))
  const index = Math.floor(down * field.height) * field.width + Math.floor(across * field.width)
  const [red, green, blue, alpha] = new Uint8Array(output.buffer, index * 4, 4)
  const hex = [red, green, blue].map((byte) => byte!.toString(16).padStart(2, '0')).join('')
  return { color: `#${hex}`, opacity: alpha! / 255 }
}

function colorOf(level: number): string {
  return level === NO_FORECAST ? NO_FORECAST_COLOR : LEVEL_COLORS[LEVELS[level]!]
}

describe('heatmap', () => {
  const field = createField(heatmap, routes)

  it.each([20_000, 35_000, 45_000])(
    'shows the checkpoint level at every place on whole hours, with %i lb',
    (load) => {
      heatmap.places.forEach((place, index) => {
        for (let hour = 0; hour < heatmap.hours; hour++) {
          const level = overallLevel(
            heatmap.wind_mph[index]![hour] ?? NaN,
            heatmap.rain_in_hr[index]![hour] ?? NaN,
            heatmap.snow_in_hr[index]![hour] ?? NaN,
            load,
          )
          expect(drawnAt(field, place, hour, 'risk', load).color).toBe(colorOf(level))
        }
      })
    },
  )

  it('uses the forecast itself on whole hours and blends only between them', () => {
    const wind = (time: number) => [...valuesAt(field.wind, field.hours, time)]
    expect(wind(0)).toEqual([10, 20])
    expect(wind(1)).toEqual([30, 20])
    expect(wind(0.5)).toEqual([20, 20])
    expect(wind(0.25)).toEqual([15, 20])
  })

  it('does not blend towards an hour that has no forecast', () => {
    expect(valuesAt(field.wind, field.hours, 1)[1]).toBe(20)
    expect(valuesAt(field.wind, field.hours, 1.5)[1]).toBeNaN()
    expect(drawnAt(field, heatmap.places[1]!, 2, 'risk', 0).color).toBe(NO_FORECAST_COLOR)
  })

  it('stays inside the forecast at either end', () => {
    expect(valuesAt(field.wind, field.hours, -1)[0]).toBe(10)
    expect(valuesAt(field.wind, field.hours, 99)[0]).toBe(50)
  })

  it('shows one condition at a time, without the load rules', () => {
    const [place] = heatmap.places
    expect(drawnAt(field, place!, 2, 'risk', 45_000).color).toBe(LEVEL_COLORS.no_travel)
    expect(drawnAt(field, place!, 2, 'wind', 45_000).color).toBe(LEVEL_COLORS.severe)
    expect(drawnAt(field, place!, 2, 'rain', 45_000).color).toBe(LEVEL_COLORS.high)
    expect(drawnAt(field, place!, 2, 'snow', 45_000).color).toBe(LEVEL_COLORS.low)
  })

  it('shades Low more strongly as it gets closer to Moderate', () => {
    const calm = drawnAt(field, heatmap.places[0]!, 0, 'wind', 0)
    const breezy = drawnAt(field, heatmap.places[1]!, 0, 'wind', 0)
    expect(calm.color).toBe(breezy.color)
    expect(breezy.opacity).toBeGreaterThan(calm.opacity)
  })

  it('gives each pixel weights that add up to one', () => {
    const perPixel = field.weights.length / field.pixels.length
    for (let pixel = 0; pixel < field.pixels.length; pixel += 97) {
      const weights = field.weights.slice(pixel * perPixel, (pixel + 1) * perPixel)
      expect(weights.reduce((sum, weight) => sum + weight, 0)).toBeCloseTo(1, 5)
    }
  })

  it('leaves the map clear far from the routes', () => {
    expect(field.pixels.length).toBeLessThan(field.width * field.height)
  })
})

describe('truck', () => {
  // 40 miles in 40 minutes along latitude 41, from -90 to -90.8.
  const route = {
    ...routes[0]!,
    checkpoints: [0, 20, 40].map((mile) => ({
      ...routes[0]!.checkpoints[0]!,
      mile,
      eta: new Date(Date.UTC(2027, 0, 4, 12, mile)).toISOString(),
    })),
  }
  const at = (minutes: number) => truckPosition(route, PLAN.departure, minutes / 60)

  it('follows the route by time', () => {
    expect(at(0)).toMatchObject({ lon: -90, mile: 0, hasArrived: false })
    expect(at(10).lon).toBeCloseTo(-90.2)
    expect(at(10).mile).toBeCloseTo(10)
    expect(at(30).lon).toBeCloseTo(-90.6)
    expect(at(30).mile).toBeCloseTo(30)
  })

  it('stays at the destination after it arrives', () => {
    expect(at(40)).toMatchObject({ lon: -90.8, mile: 40, hasArrived: true })
    expect(at(2880)).toMatchObject({ lon: -90.8, mile: 40, hasArrived: true })
  })
})

describe('timeline', () => {
  it('stays between departure and 48 hours, and tells its listeners', () => {
    const timeline = createTimeline()
    const listener = vi.fn()
    const unsubscribe = timeline.subscribe(listener)

    timeline.set(50)
    expect(timeline.get()).toBe(TIMELINE_HOURS)
    timeline.set(-1)
    expect(timeline.get()).toBe(0)
    expect(listener).toHaveBeenCalledTimes(2)

    unsubscribe()
    timeline.set(5)
    expect(listener).toHaveBeenCalledTimes(2)
  })
})
