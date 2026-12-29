import { useEffect, useRef } from 'react'
import type { Route } from '../api/types'
import { formatDepth, formatMiles, formatShortTime, formatWind, timeZoneName } from '../lib/format'
import { SIDE_BY_SIDE } from '../lib/layout'
import { LevelTag } from './LevelTag'

interface Props {
  route: Route
  routeName: string
  selectedIndex: number | null
  onSelect: (index: number) => void
}

export function CheckpointTable({ route, routeName, selectedIndex, onSelect }: Props) {
  const selectedRow = useRef<HTMLTableRowElement>(null)

  // Keep the row in view when a checkpoint is picked on the map beside it. When the
  // map is above the list instead, scrolling would hide the map being used.
  useEffect(() => {
    const isStacked = !window.matchMedia(SIDE_BY_SIDE).matches
    if (selectedIndex !== null && !isStacked) {
      selectedRow.current?.scrollIntoView({ block: 'nearest' })
    }
  }, [selectedIndex, route.id])

  return (
    <section aria-labelledby="checkpoints-heading">
      <h2 id="checkpoints-heading">Checkpoints on {routeName}</h2>
      <p className="section-note">
        Weather at the time the truck arrives, in {timeZoneName(new Date(route.arrival))}. Choose a
        mile to see it on the map.
      </p>
      <table className="checkpoints">
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">ETA</th>
            <th scope="col">
              Wind <small>mph</small>
            </th>
            <th scope="col">
              Rain <small>in/hr</small>
            </th>
            <th scope="col">
              Snow <small>in/hr</small>
            </th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((checkpoint, index) => {
            const isSelected = index === selectedIndex
            return (
              <tr
                key={checkpoint.mile}
                ref={isSelected ? selectedRow : undefined}
                className={isSelected ? 'is-selected' : undefined}
              >
                <th scope="row">
                  <button type="button" aria-pressed={isSelected} onClick={() => onSelect(index)}>
                    {formatMiles(checkpoint.mile)}
                  </button>
                </th>
                <td>{formatShortTime(checkpoint.eta)}</td>
                <td>{formatWind(checkpoint.wind_mph)}</td>
                <td>{formatDepth(checkpoint.rain_in_hr)}</td>
                <td>{formatDepth(checkpoint.snow_in_hr)}</td>
                <td>
                  <LevelTag level={checkpoint.level} />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </section>
  )
}
