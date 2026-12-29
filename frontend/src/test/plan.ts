import type { Checkpoint, Level, Plan, Route } from '../api/types'

/** Made-up data for tests only. */
function checkpoint(mile: number, level: Level | null, changes: Partial<Checkpoint> = {}): Checkpoint {
  return {
    mile,
    lat: 41,
    lon: -90 - mile / 50,
    eta: new Date(Date.UTC(2027, 0, 4, 12, mile)).toISOString(),
    wind_mph: level === null ? null : 10,
    gust_mph: level === null ? null : 15,
    rain_in_hr: level === null ? null : 0,
    snow_in_hr: level === null ? null : 0,
    level,
    causes: [],
    raised_by_load: false,
    ...changes,
  }
}

function route(id: string, changes: Partial<Route> = {}): Route {
  return {
    id,
    length_miles: 40,
    travel_seconds: 2400,
    arrival: '2027-01-04T12:40:00Z',
    main_roads: ['I 80', 'US 6'],
    miles_by_level: { low: 40, moderate: 0, high: 0, severe: 0, no_travel: 0 },
    unknown_miles: 0,
    average_risk: 0,
    worst_level: 'low',
    checkpoints: [checkpoint(0, 'low'), checkpoint(25, 'low'), checkpoint(40, 'low')],
    line: [
      [-90, 41, 0],
      [-90.4, 41, 1200],
      [-90.8, 41, 2400],
    ],
    segments: [
      [0, 1],
      [1, 2],
      [2, 2],
    ],
    ...changes,
  }
}

export const PLAN: Plan = {
  departure: '2027-01-04T12:00:00Z',
  load_lb: 45_000,
  interval_miles: 25,
  source: 'valhalla',
  notices: [],
  recommendation: {
    route_id: 'route-1',
    ranked_ids: ['route-1', 'route-2'],
    do_not_depart: false,
    reason: 'This route has fewer Severe miles than the next best: 0.0 mi against 20.0 mi.',
    forecast_note: null,
  },
  routes: [
    route('route-1'),
    route('route-2', {
      miles_by_level: { low: 12.5, moderate: 0, high: 0, severe: 20, no_travel: 0 },
      unknown_miles: 7.5,
      average_risk: 1.85,
      worst_level: 'severe',
      checkpoints: [
        checkpoint(0, 'low'),
        checkpoint(25, 'severe', { wind_mph: 38.4, causes: ['wind'], raised_by_load: true }),
        checkpoint(40, null),
      ],
    }),
  ],
  heatmap: {
    start: '2027-01-04T12:00:00Z',
    hours: 3,
    places: [
      [41, -90],
      [41, -90.8],
    ],
    wind_mph: [
      [10, 30, 50],
      [20, 20, null],
    ],
    rain_in_hr: [
      [0, 0.1, 0.3],
      [0, 0, 0],
    ],
    snow_in_hr: [
      [0, 0, 0],
      [0, 0.5, 0],
    ],
  },
}
