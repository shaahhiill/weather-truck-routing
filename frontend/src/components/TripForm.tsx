import { useId, type FormEvent, type ReactNode } from 'react'
import type { FieldErrors } from '../api/types'
import { timeZoneName } from '../lib/format'
import { exampleDraft, INTERVALS, toLocalInput, type TripDraft } from '../lib/trip'
import { PlaceSearch } from './PlaceSearch'

interface Props {
  draft: TripDraft
  errors: FieldErrors
  isLoading: boolean
  onChange: (draft: TripDraft) => void
  onSubmit: () => void
}

export function TripForm({ draft, errors, isLoading, onChange, onSubmit }: Props) {
  const id = useId()
  const update = (changes: Partial<TripDraft>) => onChange({ ...draft, ...changes })

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    onSubmit()
  }

  return (
    <form className="trip-form" onSubmit={handleSubmit} noValidate>
      <PlaceSearch
        label="From"
        value={draft.origin}
        error={errors.origin}
        onChange={(origin) => update({ origin })}
      />
      <PlaceSearch
        label="To"
        value={draft.destination}
        error={errors.destination}
        onChange={(destination) => update({ destination })}
      />

      <Field id={`${id}-departure`} label="Departure" error={errors.departure} hint={timeZoneName()}>
        <input
          id={`${id}-departure`}
          type="datetime-local"
          min={toLocalInput(new Date())}
          value={draft.departure}
          aria-invalid={errors.departure ? true : undefined}
          aria-describedby={`${id}-departure-hint`}
          onChange={(event) => update({ departure: event.target.value })}
        />
      </Field>

      <Field id={`${id}-load`} label="Load weight (lb)" error={errors.load_lb} hint="0 to 80,000">
        <input
          id={`${id}-load`}
          type="number"
          inputMode="numeric"
          min={0}
          max={80_000}
          step={1}
          value={draft.load}
          aria-invalid={errors.load_lb ? true : undefined}
          aria-describedby={`${id}-load-hint`}
          onChange={(event) => update({ load: event.target.value })}
        />
      </Field>

      <fieldset className="interval">
        <legend>Check the weather every</legend>
        <div className="interval-options">
          {INTERVALS.map((miles) => (
            <label key={miles}>
              <input
                type="radio"
                name={`${id}-interval`}
                checked={draft.interval === miles}
                onChange={() => update({ interval: miles })}
              />
              <span>{miles} miles</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="form-actions">
        <button type="submit" className="button button-primary" disabled={isLoading}>
          {isLoading ? 'Finding routes…' : 'Find routes'}
        </button>
        <button
          type="button"
          className="button"
          disabled={isLoading}
          onClick={() => onChange(exampleDraft())}
        >
          Fill in an example
        </button>
      </div>
    </form>
  )
}

interface FieldProps {
  id: string
  label: string
  hint: string
  error: string | undefined
  children: ReactNode
}

/** A label, an input, and one line below it for either a hint or an error. */
function Field({ id, label, hint, error, children }: FieldProps) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children}
      <p id={`${id}-hint`} className={error ? 'hint hint-error' : 'hint'}>
        {error ?? hint}
      </p>
    </div>
  )
}
