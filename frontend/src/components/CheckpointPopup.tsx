import type { Checkpoint } from '../api/types'
import { formatDateTime, formatDepth, formatMiles, formatWind } from '../lib/format'
import { describeCause } from '../lib/risk'
import { LevelTag } from './LevelTag'

/** What the map shows when a checkpoint is chosen. */
export function CheckpointPopup({ checkpoint, routeName }: { checkpoint: Checkpoint; routeName: string }) {
  const cause = describeCause(checkpoint)
  return (
    <div className="checkpoint-popup">
      <h3>
        {routeName}, mile {formatMiles(checkpoint.mile)}
      </h3>
      <p className="popup-level">
        <LevelTag level={checkpoint.level} />
      </p>
      {cause && <p>{cause}</p>}
      {checkpoint.level === null && <p>This does not mean it is safe.</p>}
      <dl>
        <dt>Arrives</dt>
        <dd>{formatDateTime(checkpoint.eta)}</dd>
        <dt>Wind</dt>
        <dd>{formatWind(checkpoint.wind_mph)} mph</dd>
        <dt>Gusts</dt>
        <dd>{formatWind(checkpoint.gust_mph)} mph</dd>
        <dt>Rain</dt>
        <dd>{formatDepth(checkpoint.rain_in_hr)} in/hr</dd>
        <dt>Snow</dt>
        <dd>{formatDepth(checkpoint.snow_in_hr)} in/hr</dd>
      </dl>
    </div>
  )
}
