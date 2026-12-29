import { useEffect, useRef, useState } from 'react'
import { ApiError, planTrip } from './api/client'
import type { FieldErrors, Plan } from './api/types'
import { Results, routeName, type Selection } from './components/Results'
import { TripForm } from './components/TripForm'
import type { View } from './heatmap/field'
import { ForecastBar } from './heatmap/ForecastBar'
import { createTimeline } from './heatmap/timeline'
import { formatDateTime, formatPounds } from './lib/format'
import { emptyDraft, readDraft, type TripDraft } from './lib/trip'
import { Legend } from './map/Legend'
import { RouteMap } from './map/RouteMap'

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

  const isLoading = status === 'loading'
  const selectedIndex = plan?.routes.findIndex((route) => route.id === selection?.routeId) ?? -1
  const selectedRoute = plan?.routes[selectedIndex]
  return (
    <div className="app">
      <main className="panel">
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

        {status === 'done' && plan && selection && (
          <Results plan={plan} selection={selection} onSelect={setSelection} />
        )}
      </main>

      <div className="map-area">
        <RouteMap
          plan={plan}
          selection={selection}
          onSelect={setSelection}
          timeline={timeline}
          view={view}
        />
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
    </div>
  )
}

function LoadingNote() {
  return (
    <div className="loading-note">
      <p>Finding routes and checking the weather along each one. Long trips can take 15 seconds.</p>
      <div className="skeleton" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
    </div>
  )
}
