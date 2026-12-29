import type { Route } from '../api/types'

const SAMPLES = 80

type Position = [lon: number, lat: number]

/** Evenly spaced points from the middle part of a route, away from its shared ends. */
function sample(route: Route): Position[] {
  return Array.from({ length: SAMPLES }, (_, index) => {
    const share = 0.1 + (0.8 * index) / (SAMPLES - 1)
    const [lon, lat] = route.line[Math.round(share * (route.line.length - 1))] ?? [0, 0]
    return [lon, lat]
  })
}

/**
 * Where to put a route's name: the point furthest from every other route, so the
 * name is not on a stretch of road that several routes share.
 */
export function labelPosition(route: Route, routes: Route[]): Position {
  const others = routes.filter((other) => other !== route).flatMap(sample)
  let best: Position = [0, 0]
  let bestDistance = -1
  for (const [lon, lat] of sample(route)) {
    const distance = Math.min(...others.map(([x, y]) => Math.hypot(x - lon, y - lat)))
    if (distance > bestDistance) {
      best = [lon, lat]
      bestDistance = distance
    }
  }
  return best
}
