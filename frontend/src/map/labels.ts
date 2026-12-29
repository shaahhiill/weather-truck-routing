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

/** Names need more room than lines, so distance to another name counts for less. */
const NAME_SPACING = 3

export interface LabelPlacement {
  position: Position
  /** Below the road when the nearest other route is above it, and the other way round. */
  isBelow: boolean
}

/**
 * Where to put each route's name: far from every other route, so it is not on a
 * stretch of road they share, and far from the names already placed.
 */
export function placeLabels(routes: Route[]): LabelPlacement[] {
  const samples = routes.map(sample)
  const placed: Position[] = []
  return samples.map((candidates, index) => {
    const others = samples.filter((_, other) => other !== index).flat()
    let best: Position = candidates[0] ?? [0, 0]
    let bestScore = -1
    for (const candidate of candidates) {
      const toRoad = distance(candidate, nearest(candidate, others))
      const toName = distance(candidate, nearest(candidate, placed)) / NAME_SPACING
      const score = Math.min(toRoad, toName)
      if (score > bestScore) {
        best = candidate
        bestScore = score
      }
    }
    placed.push(best)
    const neighbour = nearest(best, others)
    return { position: best, isBelow: neighbour !== null && neighbour[1] > best[1] }
  })
}

function nearest(from: Position, points: Position[]): Position | null {
  let closest: Position | null = null
  for (const point of points) {
    if (distance(from, point) < distance(from, closest)) closest = point
  }
  return closest
}

/** In degrees, which is enough to compare. Nothing to measure to counts as very far. */
function distance([lon, lat]: Position, to: Position | null): number {
  return to ? Math.hypot(to[0] - lon, to[1] - lat) : Infinity
}
