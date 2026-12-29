/**
 * The slider's time, in hours from departure. It changes up to 60 times a second,
 * so it lives outside React: only the slider and the map listen to it, and the
 * rest of the page is not drawn again.
 */
export interface Timeline {
  get: () => number
  set: (hours: number) => void
  subscribe: (listener: () => void) => () => void
}

export const TIMELINE_HOURS = 48

export function createTimeline(): Timeline {
  let hours = 0
  const listeners = new Set<() => void>()
  return {
    get: () => hours,
    set: (next) => {
      hours = Math.min(Math.max(next, 0), TIMELINE_HOURS)
      listeners.forEach((listener) => listener())
    },
    subscribe: (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
  }
}
