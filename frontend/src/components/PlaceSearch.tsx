import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { ApiError, searchPlaces } from '../api/client'
import type { Place } from '../api/types'
import type { PlaceDraft } from '../lib/trip'

const TYPING_PAUSE_MS = 250
const MIN_QUERY_LENGTH = 2

interface Props {
  label: string
  value: PlaceDraft
  error: string | undefined
  onChange: (value: PlaceDraft) => void
}

/** A text box that suggests places. Arrow keys move, Enter picks, Escape closes. */
export function PlaceSearch({ label, value, error, onChange }: Props) {
  const id = useId()
  const [suggestions, setSuggestions] = useState<Place[]>([])
  const [active, setActive] = useState(0)
  const [isOpen, setIsOpen] = useState(false)
  const [message, setMessage] = useState('')
  const pending = useRef<{ timer: number; controller: AbortController } | null>(null)

  function cancelSearch() {
    if (!pending.current) return
    window.clearTimeout(pending.current.timer)
    pending.current.controller.abort()
    pending.current = null
  }
  useEffect(() => cancelSearch, [])

  /** Search once typing pauses, dropping any search that is still running. */
  function searchSoon(text: string) {
    cancelSearch()
    setMessage('')
    if (text.trim().length < MIN_QUERY_LENGTH) {
      setSuggestions([])
      return
    }
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      searchPlaces(text, controller.signal)
        .then((places) => {
          setSuggestions(places)
          setActive(0)
          setMessage(places.length === 0 ? 'No matching places in the United States.' : '')
        })
        .catch((problem: unknown) => {
          if (controller.signal.aborted) return
          setSuggestions([])
          setMessage(problem instanceof ApiError ? problem.message : 'Place search failed.')
        })
    }, TYPING_PAUSE_MS)
    pending.current = { timer, controller }
  }

  function choose(place: Place) {
    cancelSearch()
    onChange({ text: place.name, place })
    setSuggestions([])
    setIsOpen(false)
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (!isListOpen) return
    const last = suggestions.length - 1
    if (event.key === 'ArrowDown') setActive(active === last ? 0 : active + 1)
    else if (event.key === 'ArrowUp') setActive(active === 0 ? last : active - 1)
    else if (event.key === 'Escape') setIsOpen(false)
    else if (event.key === 'Enter' && suggestions[active]) choose(suggestions[active])
    else return
    event.preventDefault()
  }

  const isListOpen = isOpen && suggestions.length > 0
  const hint = error ?? message

  return (
    <div className="field place-search">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        placeholder="City or address"
        aria-expanded={isListOpen}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={isListOpen ? `${id}-${active}` : undefined}
        aria-invalid={error ? true : undefined}
        aria-describedby={`${id}-hint`}
        value={value.text}
        onChange={(event) => {
          onChange({ text: event.target.value, place: null })
          setIsOpen(true)
          searchSoon(event.target.value)
        }}
        onFocus={() => setIsOpen(true)}
        onBlur={() => setIsOpen(false)}
        onKeyDown={handleKeyDown}
      />
      <ul id={`${id}-list`} role="listbox" aria-label={label} hidden={!isListOpen}>
        {suggestions.map((place, index) => (
          <li
            key={place.name}
            id={`${id}-${index}`}
            role="option"
            aria-selected={index === active}
            // Pressing must not take focus from the input, or the list would close first.
            onMouseDown={(event) => event.preventDefault()}
            onMouseEnter={() => setActive(index)}
            onClick={() => choose(place)}
          >
            {place.name}
          </li>
        ))}
      </ul>
      <p id={`${id}-hint`} className={error ? 'hint hint-error' : 'hint'} aria-live="polite">
        {hint}
      </p>
    </div>
  )
}
