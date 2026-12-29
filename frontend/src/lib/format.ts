/** Turns API values into the text a driver reads. Times are in the browser's own zone. */

const LOCALE = 'en-US'

const wholeNumber = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 })
const oneDecimal = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1 })
const twoDecimals = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})
const exactDepth = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 3,
})

const dayAndTime = new Intl.DateTimeFormat(LOCALE, {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
})
const shortDayAndTime = new Intl.DateTimeFormat(LOCALE, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

/** One decimal below 100 miles, so a short stretch is not rounded away. */
export function formatMiles(miles: number): string {
  return (miles < 100 ? oneDecimal : wholeNumber).format(miles)
}

export function formatPounds(pounds: number): string {
  return `${wholeNumber.format(pounds)}\u00a0lb` // The space keeps "lb" on the same line.
}

export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  return hours > 0 ? `${hours} h ${minutes % 60} min` : `${minutes} min`
}

export function formatDateTime(iso: string): string {
  return dayAndTime.format(new Date(iso))
}

export function formatShortTime(iso: string): string {
  return shortDayAndTime.format(new Date(iso))
}

export function formatAverageRisk(risk: number | null): string {
  return risk === null ? 'Unknown' : `${twoDecimals.format(risk)} of 4`
}

/** Keeps one decimal, so wind just under a limit does not look like it is over. */
export function formatWind(mph: number | null): string {
  return mph === null ? '–' : oneDecimal.format(mph)
}

/**
 * Rain or snow, exactly as the API gives it. Rounding 0.098 to 0.10 would show a
 * value from the Moderate band beside a level of Low.
 */
export function formatDepth(inchesPerHour: number | null): string {
  if (inchesPerHour === null) return '–'
  return inchesPerHour === 0 ? '0' : exactDepth.format(inchesPerHour)
}

/** "I 80" is written "I-80" on signs. Other road names are left as they are. */
export function formatRoads(roads: string[]): string {
  const names = roads.map((road) => road.replace(/^I (?=\d)/, 'I-'))
  return new Intl.ListFormat(LOCALE).format(names)
}

/** The name of the browser's time zone, such as "Central Standard Time". */
export function timeZoneName(date = new Date()): string {
  const parts = new Intl.DateTimeFormat(LOCALE, { timeZoneName: 'long' }).formatToParts(date)
  return parts.find((part) => part.type === 'timeZoneName')?.value ?? 'your local time'
}
