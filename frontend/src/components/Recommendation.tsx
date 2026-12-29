import { useEffect, useRef } from 'react'
import type { Plan } from '../api/types'
import { formatRoads } from '../lib/format'
import { routeName } from './RouteDetails'

/** Which route to take and why, with anything else the driver must know. */
export function Recommendation({ plan }: { plan: Plan }) {
  const heading = useRef<HTMLHeadingElement>(null)
  // Take keyboard and screen reader users to the answer as soon as it arrives.
  useEffect(() => heading.current?.focus(), [plan])

  const { recommendation, routes, notices } = plan
  const bestIndex = routes.findIndex((route) => route.id === recommendation.route_id)
  const best = routes[bestIndex]
  if (!best) return null

  return (
    <div className="results">
      <section
        className={recommendation.do_not_depart ? 'recommendation is-unsafe' : 'recommendation'}
      >
        <h2 ref={heading} tabIndex={-1}>
          {recommendation.do_not_depart
            ? 'Do not travel on any route'
            : `Take ${routeName(bestIndex)}`}
        </h2>
        {!recommendation.do_not_depart && (
          <p className="recommended-roads">{formatRoads(best.main_roads)}</p>
        )}
        <p>{recommendation.reason}</p>
        {recommendation.forecast_note && <p>{recommendation.forecast_note}</p>}
      </section>

      {notices.length > 0 && (
        <ul className="notices" aria-label="Notices">
          {notices.map((notice) => (
            <li key={notice}>{notice}</li>
          ))}
        </ul>
      )}
    </div>
  )
}
