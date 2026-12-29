/**
 * The risk rules, as in backend/planner/risk.py. Both are tested against the same
 * cases in backend/tests/fixtures/risk_cases.json, so they cannot drift apart.
 *
 * Levels are plain numbers here (0 Low to 4 No Travel) because the heatmap works
 * them out for every pixel of every frame. Missing values are NaN.
 */

export const LOW = 0
export const MODERATE = 1
export const HIGH = 2
export const SEVERE = 3
export const NO_TRAVEL = 4
export const NO_FORECAST = -1

/** Where Moderate begins for each condition. */
export const LOW_LIMITS = { wind: 25, rain: 0.1, snow: 0.5 } as const

export function windLevel(mph: number, loadLb = 0): number {
  if (Number.isNaN(mph)) return NO_FORECAST
  if (mph >= 55) return NO_TRAVEL
  if (mph >= 45) return loadLb > 30_000 ? NO_TRAVEL : SEVERE
  if (mph >= 35) return loadLb > 40_000 ? SEVERE : HIGH
  return mph >= 25 ? MODERATE : LOW
}

/** A limit shared by two bands belongs to the higher one, except the last. */
export function rainLevel(inchesPerHour: number): number {
  if (Number.isNaN(inchesPerHour)) return NO_FORECAST
  if (inchesPerHour > 1) return NO_TRAVEL
  if (inchesPerHour >= 0.5) return SEVERE
  if (inchesPerHour >= 0.25) return HIGH
  return inchesPerHour >= 0.1 ? MODERATE : LOW
}

export function snowLevel(inchesPerHour: number): number {
  if (Number.isNaN(inchesPerHour)) return NO_FORECAST
  if (inchesPerHour > 3) return NO_TRAVEL
  if (inchesPerHour >= 2) return SEVERE
  if (inchesPerHour >= 1) return HIGH
  return inchesPerHour >= 0.5 ? MODERATE : LOW
}

/** The worst condition. Any missing value means "No forecast", unless it is already No Travel. */
export function overallLevel(wind: number, rain: number, snow: number, loadLb: number): number {
  const fromWind = windLevel(wind, loadLb)
  const fromRain = rainLevel(rain)
  const fromSnow = snowLevel(snow)
  const worst = Math.max(fromWind, fromRain, fromSnow)
  const isMissing = Math.min(fromWind, fromRain, fromSnow) === NO_FORECAST
  return isMissing && worst !== NO_TRAVEL ? NO_FORECAST : worst
}
