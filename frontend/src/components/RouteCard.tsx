import type { ReactNode } from 'react'
import type { Level, Route } from '../api/types'
import {
  formatAverageRisk,
  formatDateTime,
  formatDuration,
  formatMiles,
  formatRoads,
} from '../lib/format'
import { LEVELS } from '../lib/risk'
import { LevelTag } from './LevelTag'
import { RiskStrip } from './RiskStrip'

interface Props {
  route: Route
  name: string
  /** Such as "Recommended". Only the best route has one. */
  badge: string | null
  isSelected: boolean
  onSelect: () => void
}

export function RouteCard({ route, name, badge, isSelected, onSelect }: Props) {
  return (
    <article className={isSelected ? 'route-card is-selected' : 'route-card'}>
      <header>
        <h3>
          {/* The button's hit area covers the whole card. */}
          <button type="button" aria-pressed={isSelected} onClick={onSelect}>
            {name}
          </button>
        </h3>
        {badge && <span className="badge">{badge}</span>}
        <p className="roads">{formatRoads(route.main_roads)}</p>
      </header>

      <RiskStrip route={route} />

      <dl className="route-facts">
        <Fact label="Travel time">{formatDuration(route.travel_seconds)}</Fact>
        <Fact label="Distance">{formatMiles(route.length_miles)} mi</Fact>
        <Fact label="Arrives">{formatDateTime(route.arrival)}</Fact>
        <Fact label="Average risk">{formatAverageRisk(route.average_risk)}</Fact>
        <Fact label="Worst level">
          <LevelTag level={route.worst_level} />
        </Fact>
      </dl>

      <dl className="level-miles" aria-label="Miles at each level">
        {LEVELS.map((level) => (
          <LevelMiles key={level} level={level} miles={route.miles_by_level[level]} />
        ))}
        {route.unknown_miles > 0 && <LevelMiles level={null} miles={route.unknown_miles} />}
      </dl>
    </article>
  )
}

function LevelMiles({ level, miles }: { level: Level | null; miles: number }) {
  return (
    <div>
      <dt>
        <LevelTag level={level} />
      </dt>
      <dd>{formatMiles(miles)} mi</dd>
    </div>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}
