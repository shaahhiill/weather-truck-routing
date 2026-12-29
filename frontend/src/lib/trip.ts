import type { FieldErrors, IntervalMiles, Place, TripRequest } from '../api/types'

/** What the form holds while it is being filled in. */
export interface TripDraft {
  origin: PlaceDraft
  destination: PlaceDraft
  /** Local time, as a `datetime-local` input gives it. */
  departure: string
  load: string
  interval: IntervalMiles
}

/** Typed text, and the place it stands for once one is chosen from the list. */
export interface PlaceDraft {
  text: string
  place: Place | null
}

export const INTERVALS: readonly IntervalMiles[] = [10, 25, 50]
const MAX_LOAD_LB = 80_000
const MINUTE = 60_000
const HOUR = 60 * MINUTE

export function emptyDraft(): TripDraft {
  return {
    origin: { text: '', place: null },
    destination: { text: '', place: null },
    departure: nextFullHour(),
    load: '',
    interval: 25,
  }
}

export function exampleDraft(): TripDraft {
  const chicago = { name: 'Chicago, Illinois', lat: 41.8756, lon: -87.6244 }
  const denver = { name: 'Denver, Colorado', lat: 39.7392, lon: -104.9849 }
  return {
    origin: { text: chicago.name, place: chicago },
    destination: { text: denver.name, place: denver },
    departure: nextFullHour(),
    load: '42000',
    interval: 10,
  }
}

/** Rounded in local time, because some time zones are half an hour off from UTC. */
function nextFullHour(): string {
  const date = new Date(Date.now() + HOUR)
  date.setMinutes(0, 0, 0)
  return toLocalInput(date)
}

/** Formats a date the way a `datetime-local` input needs it, in local time. */
export function toLocalInput(date: Date): string {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * MINUTE)
  return local.toISOString().slice(0, 16)
}

/** Checks the form before sending. The API checks everything again. */
export function readDraft(draft: TripDraft): { trip: TripRequest } | { errors: FieldErrors } {
  const errors: FieldErrors = {}
  const origin = draft.origin.place
  const destination = draft.destination.place
  const departure = new Date(draft.departure)
  const load = Number(draft.load)

  if (!origin) errors.origin = 'Choose a starting place from the list.'
  if (!destination) errors.destination = 'Choose a destination from the list.'
  if (Number.isNaN(departure.getTime())) {
    errors.departure = 'Enter a departure date and time.'
  } else if (departure.getTime() < Date.now() - MINUTE) {
    errors.departure = 'Choose a departure time that is not in the past.'
  }
  if (draft.load.trim() === '' || !Number.isInteger(load) || load < 0 || load > MAX_LOAD_LB) {
    errors.load_lb = 'Enter a whole number from 0 to 80,000 lb.'
  }

  if (!origin || !destination || Object.keys(errors).length > 0) return { errors }
  return {
    trip: {
      origin,
      destination,
      departure: departure.toISOString(),
      load_lb: load,
      interval_miles: draft.interval,
    },
  }
}
