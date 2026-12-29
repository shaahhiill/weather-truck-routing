import type { Route } from '../api/types'

export interface TruckPosition {
  lon: number
  lat: number
  mile: number
  hasArrived: boolean
}

/** Where the truck is on a route, a number of hours after it leaves. */
export function truckPosition(route: Route, departure: string, hours: number): TruckPosition {
  const seconds = Math.min(hours * 3600, route.travel_seconds)
  const { line, checkpoints } = route

  const next = findNext(line, (point) => point[2], seconds)
  const [lonA, latA, startSeconds] = line[next - 1] ?? [0, 0, 0]
  const [lonB, latB, endSeconds] = line[next] ?? [0, 0, 0]
  const along = share(startSeconds, endSeconds, seconds)

  // Miles come from the checkpoints, because the drawn line is simplified.
  const secondsAt = (eta: string) => (Date.parse(eta) - Date.parse(departure)) / 1000
  const nextStop = findNext(checkpoints, (checkpoint) => secondsAt(checkpoint.eta), seconds)
  const from = checkpoints[nextStop - 1]
  const to = checkpoints[nextStop]
  const mile =
    from && to
      ? from.mile + (to.mile - from.mile) * share(secondsAt(from.eta), secondsAt(to.eta), seconds)
      : 0

  return {
    lon: lonA + (lonB - lonA) * along,
    lat: latA + (latB - latA) * along,
    mile,
    hasArrived: hours * 3600 >= route.travel_seconds,
  }
}

/** Index of the first item later than a time, but always one that has an item before it. */
function findNext<T>(items: T[], timeOf: (item: T) => number, time: number): number {
  let low = 1
  let high = items.length - 1
  while (low < high) {
    const middle = (low + high) >> 1
    const item = items[middle]
    if (item !== undefined && timeOf(item) > time) high = middle
    else low = middle + 1
  }
  return low
}

function share(start: number, end: number, value: number): number {
  return end > start ? Math.min(1, (value - start) / (end - start)) : 1
}
