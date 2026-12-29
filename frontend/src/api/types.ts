/** The shapes sent and returned by the API. Field names match the Python code. */

/** `null` means there is no forecast. It must never be shown as Low. */
export type Level = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'

export type Cause = 'wind' | 'rain' | 'snow'

export type IntervalMiles = 10 | 25 | 50

export interface Place {
  name: string
  lat: number
  lon: number
}

export interface TripRequest {
  origin: Place
  destination: Place
  /** UTC, in ISO 8601 form. */
  departure: string
  load_lb: number
  interval_miles: IntervalMiles
}

export interface Checkpoint {
  mile: number
  lat: number
  lon: number
  eta: string
  wind_mph: number | null
  gust_mph: number | null
  rain_in_hr: number | null
  snow_in_hr: number | null
  level: Level | null
  causes: Cause[]
  raised_by_load: boolean
}

export interface Route {
  id: string
  length_miles: number
  travel_seconds: number
  arrival: string
  main_roads: string[]
  miles_by_level: Record<Level, number>
  unknown_miles: number
  average_risk: number | null
  worst_level: Level | null
  checkpoints: Checkpoint[]
  /** Points to draw: longitude, latitude, and seconds from departure. */
  line: [lon: number, lat: number, seconds: number][]
  /** First and last index in `line` of the stretch each checkpoint speaks for. */
  segments: [first: number, last: number][]
}

export interface Recommendation {
  route_id: string
  ranked_ids: string[]
  do_not_depart: boolean
  reason: string
  forecast_note: string | null
}

/** Hourly forecast for every place near the routes: one list per place. */
export interface Heatmap {
  /** The whole hour at or before departure. */
  start: string
  hours: number
  places: [lat: number, lon: number][]
  wind_mph: (number | null)[][]
  rain_in_hr: (number | null)[][]
  snow_in_hr: (number | null)[][]
}

export interface Plan {
  departure: string
  load_lb: number
  interval_miles: number
  source: 'valhalla' | 'osrm'
  notices: string[]
  recommendation: Recommendation
  routes: Route[]
  heatmap: Heatmap
}

export type TripField = keyof TripRequest
export type FieldErrors = Partial<Record<TripField, string>>
