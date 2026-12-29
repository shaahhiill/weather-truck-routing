import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { Plan, Route } from '../api/types'
import { formatDateTime, formatMiles, timeZoneName } from '../lib/format'
import type { View } from './field'
import { TIMELINE_HOURS, type Timeline } from './timeline'
import { truckPosition } from './truck'

const VIEWS: { view: View; name: string }[] = [
  { view: 'risk', name: 'Overall risk' },
  { view: 'wind', name: 'Wind' },
  { view: 'rain', name: 'Rain' },
  { view: 'snow', name: 'Snow' },
]

const HOURS_PER_SECOND = 3
const STEP_HOURS = 0.1
const TICKS = [0, 12, 24, 36, 48]

interface Props {
  plan: Plan
  route: Route
  routeName: string
  timeline: Timeline
  view: View
  onViewChange: (view: View) => void
}

/** The heatmap's controls: what to show, when, and a play button. */
export function ForecastBar({ plan, route, routeName, timeline, view, onViewChange }: Props) {
  const hours = useSyncExternalStore(timeline.subscribe, timeline.get)
  const [isPlaying, setIsPlaying] = useState(false)
  const previousFrame = useRef(0)

  useEffect(() => {
    if (!isPlaying) return
    let frame = requestAnimationFrame(function start(now) {
      previousFrame.current = now
      frame = requestAnimationFrame(advance)
    })
    function advance(now: number) {
      const elapsed = (now - previousFrame.current) / 1000
      previousFrame.current = now
      timeline.set(timeline.get() + elapsed * HOURS_PER_SECOND)
      if (timeline.get() >= TIMELINE_HOURS) setIsPlaying(false)
      else frame = requestAnimationFrame(advance)
    }
    return () => cancelAnimationFrame(frame)
  }, [isPlaying, timeline])

  function togglePlay() {
    if (!isPlaying && timeline.get() >= TIMELINE_HOURS) timeline.set(0)
    setIsPlaying(!isPlaying)
  }

  const time = new Date(Date.parse(plan.departure) + hours * 3_600_000).toISOString()
  const truck = truckPosition(route, plan.departure, hours)
  const truckText = truck.hasArrived
    ? `${routeName}: arrived`
    : `${routeName}: truck at mile ${formatMiles(Math.floor(truck.mile))}`

  return (
    <section className="forecast-bar" aria-label="Weather forecast on the map">
      <div className="forecast-top">
        <button
          type="button"
          className="play-button"
          aria-label={isPlaying ? 'Pause' : 'Play'}
          onClick={togglePlay}
        >
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d={isPlaying ? 'M4 3h3v10H4zM9 3h3v10H9z' : 'M4 2.5v11l9.5-5.5z'} />
          </svg>
        </button>
        <p className="forecast-time">
          <strong title={timeZoneName(new Date(time))}>{formatDateTime(time)}</strong>
          <span>{truckText}</span>
        </p>
        <fieldset className="views">
          <legend className="visually-hidden">Show on the map</legend>
          {VIEWS.map((option) => (
            <label key={option.view}>
              <input
                type="radio"
                name="heatmap-view"
                checked={option.view === view}
                onChange={() => onViewChange(option.view)}
              />
              <span>{option.name}</span>
            </label>
          ))}
        </fieldset>
      </div>
      <input
        type="range"
        className="time-slider"
        min={0}
        max={TIMELINE_HOURS}
        step={STEP_HOURS}
        value={hours}
        aria-label="Hours after departure"
        aria-valuetext={`${formatDateTime(time)}. ${truckText}`}
        style={{ backgroundSize: `${(hours / TIMELINE_HOURS) * 100}% 100%` }}
        onPointerDown={() => setIsPlaying(false)}
        onChange={(event) => timeline.set(Number(event.target.value))}
      />
      <div className="ticks" aria-hidden="true">
        {TICKS.map((tick) => (
          <span key={tick}>{tick === 0 ? 'Departure' : `${tick} h`}</span>
        ))}
      </div>
    </section>
  )
}
