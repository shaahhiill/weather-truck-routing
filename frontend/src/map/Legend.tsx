import { LevelTag } from '../components/LevelTag'
import type { View } from '../heatmap/field'
import { LEVELS } from '../lib/risk'

/** The range each level covers when the map shows one condition. */
const RANGES: Record<Exclude<View, 'risk'>, { unit: string; values: string[] }> = {
  wind: { unit: 'mph', values: ['under 25', '25 to 35', '35 to 45', '45 to 55', '55 and over'] },
  rain: {
    unit: 'in/hr',
    values: ['under 0.10', '0.10 to 0.25', '0.25 to 0.50', '0.50 to 1.00', 'over 1.00'],
  },
  snow: { unit: 'in/hr', values: ['under 0.5', '0.5 to 1', '1 to 2', '2 to 3', 'over 3'] },
}

export function Legend({ view }: { view: View }) {
  const ranges = view === 'risk' ? null : RANGES[view]
  return (
    <ul className="legend" aria-label="Risk levels">
      {LEVELS.map((level, index) => (
        <li key={level}>
          <LevelTag level={level} />
          {ranges && (
            <small>
              {ranges.values[index]} {ranges.unit}
            </small>
          )}
        </li>
      ))}
      <li>
        <LevelTag level={null} />
      </li>
    </ul>
  )
}
