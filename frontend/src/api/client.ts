import type { FieldErrors, Place, Plan, TripRequest } from './types'

/** A failed request, with a message that is ready to show to the driver. */
export class ApiError extends Error {
  readonly fields: FieldErrors

  constructor(message: string, fields: FieldErrors = {}) {
    super(message)
    this.name = 'ApiError'
    this.fields = fields
  }
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, options)
  } catch (error) {
    // A cancelled request is not a failure, so the caller sees it unchanged.
    if (options.signal?.aborted) throw error
    throw new ApiError('Could not reach the route service. Check your connection and try again.')
  }

  // The hosting platform can answer with a page of HTML when it fails.
  const body = (await response.json().catch(() => null)) as unknown
  if (!response.ok || body === null) {
    const { message, fields } = (body ?? {}) as { message?: string; fields?: FieldErrors }
    throw new ApiError(message ?? 'Something went wrong. Try again in a few minutes.', fields)
  }
  return body as T
}

export async function searchPlaces(query: string, signal: AbortSignal): Promise<Place[]> {
  const path = `/api/geocode?q=${encodeURIComponent(query)}`
  const { places } = await request<{ places: Place[] }>(path, { signal })
  return places
}

export function planTrip(trip: TripRequest, signal: AbortSignal): Promise<Plan> {
  return request<Plan>('/api/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(trip),
    signal,
  })
}
