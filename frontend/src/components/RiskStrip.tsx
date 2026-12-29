import type { Route } from '../api/types'
import { formatMiles } from '../lib/format'
import { levelColor, levelName, riskStretches } from '../lib/risk'

/** The road from start to finish, coloured by the risk when the truck gets there. */
export function RiskStrip({ route }: { route: Route }) {
  const stretches = riskStretches(route)
  const description = stretches
    .map(({ level, start, end }) => `${levelName(level)} from mile ${formatMiles(start)} to ${formatMiles(end)}`)
    .join(', ')

  return (
    <div className="risk-strip" role="img" aria-label={`Risk along the route: ${description}.`}>
      {stretches.map(({ level, start, end }) => (
        <span
          key={start}
          title={`${levelName(level)}, mile ${formatMiles(start)} to ${formatMiles(end)}`}
          style={{ flexGrow: end - start, backgroundColor: levelColor(level) }}
        />
      ))}
    </div>
  )
}
