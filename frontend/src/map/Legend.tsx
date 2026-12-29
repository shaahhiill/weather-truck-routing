import { LevelTag } from '../components/LevelTag'
import { LEVELS } from '../lib/risk'

export function Legend() {
  return (
    <ul className="legend" aria-label="Risk levels">
      {LEVELS.map((level) => (
        <li key={level}>
          <LevelTag level={level} />
        </li>
      ))}
      <li>
        <LevelTag level={null} />
      </li>
    </ul>
  )
}
