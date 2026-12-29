import { useEffect, useRef } from 'react'
import type { Plan } from '../api/types'
import { formatRoads } from '../lib/format'
import { CheckpointTable } from './CheckpointTable'
import { RouteCard } from './RouteCard'

/** A checkpoint is found by its route and its place in that route's list. */
export interface Selection {
  routeId: string
  checkpoint: number | null
}

interface Props {
  plan: Plan
  selection: Selection
  onSelect: (selection: Selection) => void
}

export function routeName(index: number): string {
  return `Route ${index + 1}`
}

export function Results({ plan, selection, onSelect }: Props) {
  const heading = useRef<HTMLHeadingElement>(null)
  // Take keyboard and screen reader users to the answer as soon as it arrives.
  useEffect(() => heading.current?.focus(), [plan])

  const { recommendation, routes } = plan
  const bestIndex = routes.findIndex((route) => route.id === recommendation.route_id)
  const best = routes[bestIndex]
  const selectedIndex = routes.findIndex((route) => route.id === selection.routeId)
  const selected = routes[selectedIndex]
  if (!best || !selected) return null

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

      {plan.notices.length > 0 && (
        <ul className="notices" aria-label="Notices">
          {plan.notices.map((notice) => (
            <li key={notice}>{notice}</li>
          ))}
        </ul>
      )}

      <section aria-labelledby="routes-heading">
        <h2 id="routes-heading">{routes.length === 1 ? 'Route' : 'Compare routes'}</h2>
        <div className="route-cards">
          {routes.map((route, index) => (
            <RouteCard
              key={route.id}
              route={route}
              name={routeName(index)}
              badge={
                index !== bestIndex ? null : recommendation.do_not_depart ? 'Least bad' : 'Recommended'
              }
              isSelected={route.id === selection.routeId}
              onSelect={() => onSelect({ routeId: route.id, checkpoint: null })}
            />
          ))}
        </div>
      </section>

      <CheckpointTable
        route={selected}
        routeName={routeName(selectedIndex)}
        selectedIndex={selection.checkpoint}
        onSelect={(checkpoint) => onSelect({ routeId: selected.id, checkpoint })}
      />
    </div>
  )
}
