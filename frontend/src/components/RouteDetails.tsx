import type { Plan } from '../api/types'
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

/** A card for every route, and the checkpoints of the selected one. */
export function RouteDetails({ plan, selection, onSelect }: Props) {
  const { recommendation, routes } = plan
  const selectedIndex = routes.findIndex((route) => route.id === selection.routeId)
  const selected = routes[selectedIndex]
  if (!selected) return null

  const bestBadge = recommendation.do_not_depart ? 'Least bad' : 'Recommended'
  return (
    <div className="results">
      <section aria-labelledby="routes-heading">
        <h2 id="routes-heading">{routes.length === 1 ? 'Route' : 'Compare routes'}</h2>
        <div className="route-cards">
          {routes.map((route, index) => (
            <RouteCard
              key={route.id}
              route={route}
              name={routeName(index)}
              badge={route.id === recommendation.route_id ? bestBadge : null}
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
