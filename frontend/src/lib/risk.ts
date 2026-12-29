import type { Checkpoint, Level, Route } from '../api/types'

export const LEVELS: readonly Level[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

export const LEVEL_NAMES: Record<Level, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No Travel',
}

export const NO_FORECAST = 'No forecast'

/**
 * The one place risk colours are set, for the page and the map. They get darker
 * as risk rises, so the order still reads without colour vision.
 */
export const LEVEL_COLORS: Record<Level, string> = {
  low: '#4fa383',
  moderate: '#e3b12f',
  high: '#dd6b1f',
  severe: '#b3202c',
  no_travel: '#4b1236',
}
export const NO_FORECAST_COLOR = '#8a949c'

export function levelName(level: Level | null): string {
  return level ? LEVEL_NAMES[level] : NO_FORECAST
}

export function levelColor(level: Level | null): string {
  return level ? LEVEL_COLORS[level] : NO_FORECAST_COLOR
}

/** Why a checkpoint has its level, such as "Caused by wind. Raised by your load weight." */
export function describeCause(checkpoint: Checkpoint): string | null {
  if (checkpoint.causes.length === 0) return null
  const causes = new Intl.ListFormat('en-US').format(checkpoint.causes)
  return `Caused by ${causes}.${checkpoint.raised_by_load ? ' Raised by your load weight.' : ''}`
}

export interface Stretch {
  level: Level | null
  start: number
  end: number
}

/**
 * The route as stretches of one level each, in driving order. Each checkpoint
 * covers the road up to halfway to its neighbours, as in the API's totals.
 */
export function riskStretches(route: Route): Stretch[] {
  const stretches: Stretch[] = []
  route.checkpoints.forEach((checkpoint, index) => {
    const next = route.checkpoints[index + 1]
    const end = next ? (checkpoint.mile + next.mile) / 2 : route.length_miles
    const previous = stretches.at(-1)
    if (previous && previous.level === checkpoint.level) previous.end = end
    else stretches.push({ level: checkpoint.level, start: previous?.end ?? 0, end })
  })
  return stretches
}
