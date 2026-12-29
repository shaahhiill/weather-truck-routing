import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { ApiError, planTrip } from './api/client'
import type { FieldErrors, Plan } from './api/types'
import { Recommendation } from './components/Recommendation'
import { RouteDetails, routeName, type Selection } from './components/RouteDetails'
import { TripForm } from './components/TripForm'
import type { View } from './heatmap/field'
import { ForecastBar } from './heatmap/ForecastBar'
import { createTimeline } from './heatmap/timeline'
import { formatDateTime, formatPounds } from './lib/format'
import { SIDE_BY_SIDE } from './lib/layout'
import { emptyDraft, readDraft, type TripDraft } from './lib/trip'
import { Legend } from './map/Legend'

// The map library is most of the download, so the form does not wait for it.
const RouteMap = lazy(() => import('./map/RouteMap'))

const SLOW_AFTER_MS = 16_000

type Status = 'idle' | 'loading' | 'error' | 'done'

export function App() {
  const [draft, setDraft] = useState<TripDraft>(emptyDraft)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [status, setStatus] = useState<Status>('idle')
  const [errorMessage, setErrorMessage] = useState('')
  const [plan, setPlan] = useState<Plan | null>(null)
  const [selection, setSelection] = useState<Selection | null>(null)
  const [isEditing, setIsEditing] = useState(true)
  const [timeline] = useState(createTimeline)
  const [view, setView] = useState<View>('risk')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])

  async function submit() {
    const result = readDraft(draft)
    if ('errors' in result) {
      setFieldErrors(result.errors)
      return
    }

    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setFieldErrors({})
    // Clear the last trip, so its routes are not mistaken for the new one's.
    setPlan(null)
    setSelection(null)
    setStatus('loading')
    try {
      const newPlan = await planTrip(result.trip, controller.signal)
      timeline.set(0)
      setPlan(newPlan)
      setSelection({ routeId: newPlan.recommendation.route_id, checkpoint: null })
      setIsEditing(false)
      setStatus('done')
    } catch (error) {
      if (controller.signal.aborted) return
      const problem = error instanceof ApiError ? error : new ApiError('Something went wrong.')
      setErrorMessage(problem.message)
      setFieldErrors(problem.fields)
      setStatus('error')
    }
  }

  // On a phone the checkpoint list is below the map, so bring the map back into view.
  const mapArea = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const isStacked = !window.matchMedia(SIDE_BY_SIDE).matches
    if (isStacked && selection?.checkpoint != null) {
      mapArea.current?.scrollIntoView({ block: 'nearest' })
    }
  }, [selection])

  const isLoading = status === 'loading'
  const selectedIndex = plan?.routes.findIndex((route) => route.id === selection?.routeId) ?? -1
  const selectedRoute = plan?.routes[selectedIndex]
  return (
    <main className="app">
      <div className="panel panel-trip">
        <header className="panel-header">
          <h1>Truck route weather</h1>
        </header>

        {isEditing ? (
          <TripForm
            draft={draft}
            errors={fieldErrors}
            isLoading={isLoading}
            onChange={setDraft}
            onSubmit={() => void submit()}
          />
        ) : (
          plan && (
            <section className="trip-summary" aria-label="Your trip">
              <p>
                <strong>
                  {draft.origin.text} to {draft.destination.text}
                </strong>
                <br />
                Leaves {formatDateTime(plan.departure)} with {formatPounds(plan.load_lb)}
              </p>
              <button type="button" className="button" onClick={() => setIsEditing(true)}>
                Edit trip
              </button>
            </section>
          )
        )}

        <div aria-live="polite">
          {isLoading && <LoadingNote />}
          {status === 'error' && (
            <div className="error-note" role="alert">
              <h2>No routes yet</h2>
              <p>{errorMessage}</p>
            </div>
          )}
          {status === 'idle' && (
            <p className="empty-note">
              Enter a trip to compare up to three routes by the weather the truck will meet on each
              one.
            </p>
          )}
        </div>

        {plan && <Recommendation plan={plan} />}
      </div>

      <div className="map-area" ref={mapArea}>
        <Suspense>
          <RouteMap
            plan={plan}
            selection={selection}
            onSelect={setSelection}
            timeline={timeline}
            view={view}
          />
        </Suspense>
        <Legend view={view} />
        {plan && selectedRoute && (
          <ForecastBar
            // A new trip starts with the slider stopped.
            key={plan.departure}
            plan={plan}
            route={selectedRoute}
            routeName={routeName(selectedIndex)}
            timeline={timeline}
            view={view}
            onViewChange={setView}
          />
        )}
      </div>

      {plan && selection && (
        <div className="panel panel-details">
          <RouteDetails plan={plan} selection={selection} onSelect={setSelection} />
        </div>
      )}
    </main>
  )
}

function LoadingNote() {
  const [isSlow, setIsSlow] = useState(false)
  useEffect(() => {
    const timer = window.setTimeout(() => setIsSlow(true), SLOW_AFTER_MS)
    return () => window.clearTimeout(timer)
  }, [])

  return (
    <div className="loading-note">
      <p>
        {isSlow
          ? 'Still working. The free weather service limits requests each minute, so this can take about a minute.'
          : 'Finding routes and checking the weather along each one. Long trips can take 15 seconds.'}
      </p>
      <div className="skeleton" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
    </div>
  )
}
