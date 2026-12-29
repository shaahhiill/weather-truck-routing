/**
 * The weather heatmap as numbers: which forecast places affect each pixel, and
 * the colour of each pixel at a moment in time. It knows nothing about the map.
 *
 * The slow part, finding the nearest places, runs once per trip in createField.
 * drawField runs for every frame and only blends numbers.
 */
import type { Heatmap, Route } from '../api/types'
import { LEVEL_COLORS, LEVELS, NO_FORECAST_COLOR } from '../lib/risk'
import { LOW_LIMITS, NO_FORECAST, overallLevel, rainLevel, snowLevel, windLevel } from './riskRules'

export type View = 'risk' | 'wind' | 'rain' | 'snow'

/** Pixels along the longer side. The map smooths the picture as it scales it up. */
const LONG_SIDE = 320
const NEIGHBOURS = 8

/** Full strength up to 25 miles from a route, fading to nothing at 45. */
const FULL_MILES = 25
const FADE_MILES = 45

const EARTH_MILES = 24_901
const ALPHA_LOW_MIN = 0.12
const ALPHA_LOW_MAX = 0.4
const ALPHA_ABOVE_LOW = 0.68
const ALPHA_NO_FORECAST = 0.45

export interface Field {
  width: number
  height: number
  /** Corners for the map: north-west, north-east, south-east, south-west. */
  corners: [Corner, Corner, Corner, Corner]
  /** Position in the picture of each pixel that is near a route. */
  pixels: Uint32Array
  /** How strongly each of those pixels shows, from 0 to 1. */
  strength: Float32Array
  /** For each pixel, its NEIGHBOURS nearest places and how much each one counts. */
  places: Uint16Array
  weights: Float32Array
  wind: Float32Array
  rain: Float32Array
  snow: Float32Array
  hours: number
}

type Corner = [lon: number, lat: number]

/** Web Mercator, from 0 to 1. The map uses it, so the picture must be spaced the same way. */
export function mercatorX(lon: number): number {
  return (lon + 180) / 360
}
export function mercatorY(lat: number): number {
  const radians = (lat * Math.PI) / 180
  return (1 - Math.log(Math.tan(radians) + 1 / Math.cos(radians)) / Math.PI) / 2
}
function latitudeAt(y: number): number {
  return (Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180) / Math.PI
}
/** How many miles one Mercator unit covers at this height on the map. */
function milesPerUnit(y: number): number {
  return EARTH_MILES * Math.cos((latitudeAt(y) * Math.PI) / 180)
}

export function createField(heatmap: Heatmap, routes: Route[]): Field {
  const road = routes.flatMap(sampleRoad)
  const margin = FADE_MILES / milesPerUnit(road[0]?.y ?? 0.5)
  const west = Math.min(...road.map((p) => p.x)) - margin
  const east = Math.max(...road.map((p) => p.x)) + margin
  const north = Math.min(...road.map((p) => p.y)) - margin
  const south = Math.max(...road.map((p) => p.y)) + margin

  const pixelSize = Math.max(east - west, south - north) / LONG_SIDE
  const width = Math.ceil((east - west) / pixelSize)
  const height = Math.ceil((south - north) / pixelSize)

  const xs = Float64Array.from(heatmap.places, ([, lon]) => mercatorX(lon))
  const ys = Float64Array.from(heatmap.places, ([lat]) => mercatorY(lat))

  const pixels: number[] = []
  const strength: number[] = []
  const places: number[] = []
  const weights: number[] = []
  for (let row = 0; row < height; row++) {
    const y = north + (row + 0.5) * pixelSize
    const scale = milesPerUnit(y)
    for (let column = 0; column < width; column++) {
      const x = west + (column + 0.5) * pixelSize
      const miles = distanceToRoad(x, y, road) * scale
      if (miles >= FADE_MILES) continue
      pixels.push(row * width + column)
      strength.push(Math.min(1, (FADE_MILES - miles) / (FADE_MILES - FULL_MILES)))
      addNearestPlaces(x, y, xs, ys, pixelSize, places, weights)
    }
  }

  const right = west + width * pixelSize
  const bottom = north + height * pixelSize
  const corner = (x: number, y: number): Corner => [x * 360 - 180, latitudeAt(y)]
  return {
    width,
    height,
    corners: [corner(west, north), corner(right, north), corner(right, bottom), corner(west, bottom)],
    pixels: Uint32Array.from(pixels),
    strength: Float32Array.from(strength),
    places: Uint16Array.from(places),
    weights: Float32Array.from(weights),
    wind: flatten(heatmap.wind_mph, heatmap.hours),
    rain: flatten(heatmap.rain_in_hr, heatmap.hours),
    snow: flatten(heatmap.snow_in_hr, heatmap.hours),
    hours: heatmap.hours,
  }
}

interface MercatorPoint {
  x: number
  y: number
}

/** Up to 150 points along a route: close enough together to measure distance from it. */
function sampleRoad(route: Route): MercatorPoint[] {
  const step = Math.max(1, Math.floor(route.line.length / 150))
  return route.line
    .filter((_, index) => index % step === 0 || index === route.line.length - 1)
    .map(([lon, lat]) => ({ x: mercatorX(lon), y: mercatorY(lat) }))
}

function distanceToRoad(x: number, y: number, road: MercatorPoint[]): number {
  let nearest = Infinity
  for (const point of road) {
    const squared = (point.x - x) ** 2 + (point.y - y) ** 2
    if (squared < nearest) nearest = squared
  }
  return Math.sqrt(nearest)
}

/**
 * Adds the nearest places to a pixel, closer ones counting more.
 *
 * The weight is 1/distance, less whatever makes it reach zero at the first place
 * left out. A place therefore fades in and out as pixels move past it, instead of
 * leaving a visible edge. (This is a form of Franke-Little weighting.)
 */
function addNearestPlaces(
  x: number,
  y: number,
  xs: Float64Array,
  ys: Float64Array,
  pixelSize: number,
  places: number[],
  weights: number[],
): void {
  // Finds one more place than is used, to know where the weights should reach zero.
  const wanted = NEIGHBOURS + 1
  const near: number[] = []
  const squares: number[] = []
  for (let place = 0; place < xs.length; place++) {
    const squared = ((xs[place] ?? 0) - x) ** 2 + ((ys[place] ?? 0) - y) ** 2
    if (near.length === wanted && squared >= (squares[wanted - 1] ?? 0)) continue
    let slot = Math.min(near.length, wanted - 1)
    while (slot > 0 && (squares[slot - 1] ?? 0) > squared) {
      near[slot] = near[slot - 1] ?? 0
      squares[slot] = squares[slot - 1] ?? 0
      slot--
    }
    near[slot] = place
    squares[slot] = squared
  }

  // The pixel a place falls in shows exactly that place, so it matches the checkpoint.
  const isOnPlace = (squares[0] ?? Infinity) <= pixelSize ** 2 / 2
  const reach = squares[NEIGHBOURS]
  const atReach = reach === undefined ? 0 : 1 / Math.sqrt(reach)
  const raw = squares
    .slice(0, NEIGHBOURS)
    .map((squared, index) => (isOnPlace ? Number(index === 0) : 1 / Math.sqrt(squared) - atReach))
  const total = raw.reduce((sum, weight) => sum + weight, 0)
  for (let slot = 0; slot < NEIGHBOURS; slot++) {
    places.push(near[slot] ?? near[0] ?? 0)
    weights.push((raw[slot] ?? 0) / total)
  }
}

/** One long list, place by place, with NaN where there is no forecast. */
function flatten(series: (number | null)[][], hours: number): Float32Array {
  const flat = new Float32Array(series.length * hours)
  series.forEach((values, place) => {
    values.forEach((value, hour) => (flat[place * hours + hour] = value ?? NaN))
  })
  return flat
}

/**
 * Every place's value at a moment between two hours. On a whole hour these are the
 * forecast's own numbers, which are the ones the checkpoints use.
 */
export function valuesAt(series: Float32Array, hours: number, time: number): Float32Array {
  const clamped = Math.min(Math.max(time, 0), hours - 1)
  const hour = Math.floor(clamped)
  const share = clamped - hour
  const values = new Float32Array(series.length / hours)
  for (let place = 0; place < values.length; place++) {
    const now = series[place * hours + hour] ?? NaN
    if (share === 0) {
      values[place] = now
    } else {
      const next = series[place * hours + hour + 1] ?? NaN
      values[place] = now + (next - now) * share
    }
  }
  return values
}

/** Colours as the 32-bit numbers a canvas stores, without their transparency. */
const COLORS = Uint32Array.from([NO_FORECAST_COLOR, ...LEVELS.map((level) => LEVEL_COLORS[level])], toPixel)

function toPixel(hex: string): number {
  const rgb = parseInt(hex.slice(1), 16)
  // Canvas bytes run red, green, blue, alpha, which reads backwards as one number.
  return ((rgb & 0xff) << 16) | (rgb & 0xff00) | (rgb >> 16)
}

/** Fills `output` with the picture for a time, counted in hours from the heatmap's start. */
export function drawField(
  field: Field,
  view: View,
  loadLb: number,
  time: number,
  output: Uint32Array,
): void {
  const wind = valuesAt(field.wind, field.hours, time)
  const rain = valuesAt(field.rain, field.hours, time)
  const snow = valuesAt(field.snow, field.hours, time)

  for (let pixel = 0; pixel < field.pixels.length; pixel++) {
    // This loop runs for every pixel of every frame, so it does all three at once.
    let windSum = 0
    let rainSum = 0
    let snowSum = 0
    let windKnown = 0
    let rainKnown = 0
    let snowKnown = 0
    const first = pixel * NEIGHBOURS
    for (let slot = first; slot < first + NEIGHBOURS; slot++) {
      const place = field.places[slot] ?? 0
      const weight = field.weights[slot] ?? 0
      const windThere = wind[place] ?? NaN
      const rainThere = rain[place] ?? NaN
      const snowThere = snow[place] ?? NaN
      // Only NaN, a missing forecast, is not equal to itself.
      if (windThere === windThere) {
        windSum += windThere * weight
        windKnown += weight
      }
      if (rainThere === rainThere) {
        rainSum += rainThere * weight
        rainKnown += weight
      }
      if (snowThere === snowThere) {
        snowSum += snowThere * weight
        snowKnown += weight
      }
    }
    const windHere = average(windSum, windKnown)
    const rainHere = average(rainSum, rainKnown)
    const snowHere = average(snowSum, snowKnown)

    let level: number
    let shareOfLow: number // How close a Low value is to Moderate.
    if (view === 'wind') {
      level = windLevel(windHere)
      shareOfLow = windHere / LOW_LIMITS.wind
    } else if (view === 'rain') {
      level = rainLevel(rainHere)
      shareOfLow = rainHere / LOW_LIMITS.rain
    } else if (view === 'snow') {
      level = snowLevel(snowHere)
      shareOfLow = snowHere / LOW_LIMITS.snow
    } else {
      level = overallLevel(windHere, rainHere, snowHere, loadLb)
      shareOfLow = Math.max(
        windHere / LOW_LIMITS.wind,
        rainHere / LOW_LIMITS.rain,
        snowHere / LOW_LIMITS.snow,
      )
    }

    let alpha = ALPHA_ABOVE_LOW
    if (level === NO_FORECAST) alpha = ALPHA_NO_FORECAST
    else if (level === 0) alpha = ALPHA_LOW_MIN + (ALPHA_LOW_MAX - ALPHA_LOW_MIN) * shareOfLow
    const opacity = Math.round(alpha * (field.strength[pixel] ?? 0) * 255)
    output[field.pixels[pixel] ?? 0] = ((COLORS[level + 1] ?? 0) | (opacity << 24)) >>> 0
  }
}

/** The weighted average, or NaN if most of the weight has no forecast. */
function average(sum: number, known: number): number {
  return known >= 0.5 ? sum / known : NaN
}
