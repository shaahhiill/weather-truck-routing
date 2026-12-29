import type { Level } from '../api/types'
import { levelColor, levelName } from '../lib/risk'

/** A colour swatch that always comes with the level's name. */
export function LevelTag({ level }: { level: Level | null }) {
  return (
    <span className="level-tag">
      <span className="swatch" style={{ backgroundColor: levelColor(level) }} />
      {levelName(level)}
    </span>
  )
}
